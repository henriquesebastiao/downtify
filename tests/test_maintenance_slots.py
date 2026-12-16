"""Download slots kept for maintenance downloads
(downtify/maintenance/slots.py, Settings > Downloads > "Slots for
maintenance"): the setting, the pool the Low-bitrate report and the
YouTube upgrade take a slot from, slskd's own limit for them, and the
YouTube upgrade working on several songs at once in those slots.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from downtify.downloads.queue import queue_pause
from downtify.maintenance import slots
from downtify.services import state as app_state
from downtify.services.settings import (
    DEFAULT_SETTINGS,
    effective_slskd_settings,
    load_settings,
)
from downtify.sources import slskd
from downtify.upgrade import youtube_upgrade as yu
from downtify.upgrade.youtube_store import YoutubeUpgradeStore
from downtify.web.routes import settings as settings_routes

ADMIN = 7


# ── The setting ─────────────────────────────────────────────────────────


def test_off_by_default():
    assert DEFAULT_SETTINGS['maintenance_download_slots'] == 0
    assert slots.dedicated({}) == 0
    assert slots.build({}) is None


@pytest.mark.parametrize(
    ('raw', 'want'),
    [(0, 0), (3, 3), ('2', 2), (8, 8), (50, 8), (-4, 0), ('x', 0), (None, 0)],
)
def test_the_setting_is_clamped(raw, want):
    assert slots.clamp(raw) == want
    assert slots.dedicated({slots.SETTING: raw}) == want


def test_a_saved_file_is_clamped(tmp_path):
    path = tmp_path / 'settings.json'
    path.write_text(
        json.dumps({'maintenance_download_slots': 99}), encoding='utf-8'
    )
    assert load_settings(path)['maintenance_download_slots'] == 8


class _Request:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def test_saving_builds_the_pool_at_once(monkeypatch):
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setitem(
        app_state.state.settings, 'maintenance_download_slots', 0
    )
    monkeypatch.setattr(app_state.state, 'maintenance_semaphore', None)

    async def save(value):
        return await settings_routes.update_settings_endpoint(
            _Request({'maintenance_download_slots': value})
        )

    async def go():
        saved = await save(20)
        pool = app_state.state.maintenance_semaphore
        assert saved['maintenance_download_slots'] == 8
        assert pool is not None
        assert pool._value == 8
        again = await save(8)  # same number: the pool is kept
        assert again['maintenance_download_slots'] == 8
        assert app_state.state.maintenance_semaphore is pool
        await save(0)
        assert app_state.state.maintenance_semaphore is None

    asyncio.run(go())


# ── Which slots a maintenance download waits for ───────────────────────


def test_shared_slots_while_off(monkeypatch):
    shared = asyncio.Semaphore(8)
    own = asyncio.Semaphore(2)
    monkeypatch.setattr(
        app_state,
        'state',
        SimpleNamespace(
            settings={'maintenance_download_slots': 0},
            download_semaphore=shared,
            maintenance_semaphore=own,
        ),
    )
    assert slots.semaphore() is shared


def test_own_slots_when_on(monkeypatch):
    shared = asyncio.Semaphore(8)
    own = asyncio.Semaphore(2)
    monkeypatch.setattr(
        app_state,
        'state',
        SimpleNamespace(
            settings={'maintenance_download_slots': 2},
            download_semaphore=shared,
            maintenance_semaphore=own,
        ),
    )
    assert slots.semaphore() is own


def test_slskd_keeps_its_own_limit_for_maintenance():
    shared_only = {'max_parallel_downloads': 3}
    assert slskd._slskd_semaphore(
        shared_only, maintenance=True
    ) is slskd._slskd_semaphore(shared_only)

    settings = {'max_parallel_downloads': 3, 'maintenance_download_slots': 2}
    normal = slskd._slskd_semaphore(settings)
    own = slskd._slskd_semaphore(settings, maintenance=True)
    assert own is not normal
    # Every normal slot taken: a maintenance search still gets one.
    taken = [normal.acquire(blocking=False) for _ in range(3)]
    assert all(taken)
    assert normal.acquire(blocking=False) is False
    assert own.acquire(blocking=False) is True
    assert own.acquire(blocking=False) is True
    assert own.acquire(blocking=False) is False
    for _ in range(3):
        normal.release()
    own.release()
    own.release()
    assert isinstance(own, threading.Semaphore)


# ── Focus: every slot for the running job ───────────────────────────────


@pytest.fixture
def focus():
    """Focus can be switched; off again afterwards."""

    yield queue_pause
    queue_pause.resume()
    queue_pause.focus_off()


@pytest.fixture
def make_pools(monkeypatch, focus):
    def make(parallel=2, maintenance=0):
        settings = {
            'max_parallel_downloads': parallel,
            'maintenance_download_slots': maintenance,
        }
        fake = SimpleNamespace(
            settings=settings,
            download_semaphore=asyncio.Semaphore(parallel),
            maintenance_semaphore=slots.build(settings),
        )
        monkeypatch.setattr(app_state, 'state', fake)
        return fake

    return make


def _run(coro):
    """Run *coro*; a wait that never ends fails the test."""

    asyncio.run(asyncio.wait_for(coro, 20))


async def _settle():
    for _ in range(10):
        await asyncio.sleep(0)


async def _free(limit=50, **kwargs):
    """How many turns can be taken now; all given back."""

    async with contextlib.AsyncExitStack() as stack:
        for taken in range(limit):
            turn = asyncio.ensure_future(
                stack.enter_async_context(slots.turn(**kwargs))
            )
            await _settle()
            if not turn.done():
                turn.cancel()
                await asyncio.gather(turn, return_exceptions=True)
                return taken
        return limit


def _hold(**kwargs):
    """A task holding one turn until its event is set."""

    entered, leave = asyncio.Event(), asyncio.Event()

    async def hold():
        async with slots.turn(**kwargs):
            entered.set()
            await leave.wait()

    return asyncio.ensure_future(hold()), entered, leave


def test_a_turn_uses_the_slots_it_always_did(make_pools):
    async def go():
        state = make_pools(2, 0)
        async with slots.turn():
            assert state.download_semaphore._value == 1
        assert state.download_semaphore._value == 2
        state = make_pools(2, 3)
        async with slots.turn():
            assert state.maintenance_semaphore._value == 2
            assert state.download_semaphore._value == 2
        # A fix by hand keeps the normal slots.
        async with slots.turn(hand_fix=True):
            assert state.maintenance_semaphore._value == 3
            assert state.download_semaphore._value == 1
        state.download_semaphore = None
        async with slots.turn(hand_fix=True):
            pass

    _run(go())


@pytest.mark.parametrize('hand_fix', [False, True])
def test_waiting_turn_moves_to_the_new_pool(make_pools, focus, hand_fix):
    async def go():
        state = make_pools(2)
        for _ in range(2):
            await state.download_semaphore.acquire()
        task, entered, leave = _hold(hand_fix=hand_fix)
        await _settle()
        assert not entered.is_set()
        focus.focus_on()
        slots.refresh()
        await asyncio.wait_for(entered.wait(), 1)
        leave.set()
        await task
        assert state.download_semaphore._value == 0
        for _ in range(2):
            state.download_semaphore.release()
        assert await _free() == 2

    _run(go())


def test_held_slot_goes_back_to_its_own_pool(make_pools, focus):
    async def go():
        state = make_pools(2, 1)
        task, entered, leave = _hold()
        await entered.wait()
        assert state.maintenance_semaphore._value == 0
        focus.focus_on()
        slots.refresh()
        assert await _free() == 3
        leave.set()
        await task
        assert state.maintenance_semaphore._value == 1
        assert await _free() == 3

        # And the other way: taken during Focus, given back after it.
        task, entered, leave = _hold()
        await entered.wait()
        focus.focus_off()
        slots.refresh()
        leave.set()
        await task
        assert await _free() == 1
        assert state.maintenance_semaphore._value == 1
        assert state.download_semaphore._value == 2

    _run(go())


def test_focus_off_and_on_again_never_doubles_the_slots(make_pools, focus):
    async def go():
        make_pools(2, 1)
        focus.focus_on()
        slots.refresh()
        task, entered, leave = _hold()
        await entered.wait()
        focus.focus_off()
        slots.refresh()
        focus.focus_on()
        slots.refresh()
        assert await _free() == 2
        leave.set()
        await task
        assert await _free() == 3

    _run(go())


def test_cancelled_turn_leaks_no_slot(make_pools, focus):
    async def go():
        state = make_pools(1, 0)
        await state.download_semaphore.acquire()
        waiting, entered, _leave = _hold()
        await _settle()
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        state.download_semaphore.release()
        await _settle()
        assert not entered.is_set()
        assert await _free() == 1

        # Cancelled in the very moment its slot comes free.
        for steps in range(6):
            await state.download_semaphore.acquire()
            waiting, _entered, _leave = _hold()
            await _settle()
            state.download_semaphore.release()
            for _ in range(steps):
                await asyncio.sleep(0)
            waiting.cancel()
            await asyncio.gather(waiting, return_exceptions=True)
            await _settle()
            assert state.download_semaphore._value == 1
            assert await _free() == 1

        # And while it moves to another pool.
        await state.download_semaphore.acquire()
        waiting, _entered, _leave = _hold()
        await _settle()
        focus.focus_on()
        slots.refresh()
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        state.download_semaphore.release()
        await _settle()
        assert state.download_semaphore._value == 1
        assert await _free() == 1

    _run(go())


def test_a_refresh_that_changes_nothing_keeps_the_place_in_line(
    make_pools, focus
):
    async def go():
        state = make_pools(1)
        shared = state.download_semaphore
        await shared.acquire()
        task, entered, leave = _hold()
        await _settle()
        behind = asyncio.ensure_future(shared.acquire())
        await _settle()
        slots.refresh()
        await _settle()
        shared.release()
        await asyncio.wait_for(entered.wait(), 1)
        assert not behind.done()
        leave.set()
        await task
        await behind

    _run(go())


def test_slskd_maintenance_limit_follows_focus(focus):
    settings = {'max_parallel_downloads': 3, 'maintenance_download_slots': 2}
    assert slskd._maintenance_limit(settings) == 2
    focus.focus_on()
    assert slskd._maintenance_limit(settings) == 5
    assert slskd._maintenance_limit({'max_parallel_downloads': 3}) == 3
    # More than slskd's own ceiling of 8 for one kind of download.
    most = {'max_parallel_downloads': 8, 'maintenance_download_slots': 8}
    assert slskd._maintenance_limit(most) == 16
    own = slskd._slskd_semaphore(settings, maintenance=True)
    assert own._value == 5
    assert own is not slskd._slskd_semaphore(settings)
    focus.focus_off()
    assert slskd._maintenance_limit(settings) == 2
    assert slskd._maintenance_limit({'max_parallel_downloads': 3}) == 0


def test_slskd_threads_share_one_new_limit(monkeypatch):
    """Two that find the limit changed must not each make their own."""

    real = threading.Semaphore

    def slow(value):
        time.sleep(0.05)
        return real(value)

    monkeypatch.setattr(slskd, '_MAINTENANCE_SEM', None)
    monkeypatch.setattr(slskd, '_SLSKD_SEM', None)
    settings = {'max_parallel_downloads': 3, 'maintenance_download_slots': 2}
    with ThreadPoolExecutor(6) as pool:
        pool.submit(int).result()
        monkeypatch.setattr(slskd.threading, 'Semaphore', slow)
        for maintenance in (True, False):
            start = threading.Barrier(6)

            def get(which=maintenance, start=start):
                start.wait(5)
                return slskd._slskd_semaphore(settings, maintenance=which)

            got = [f.result() for f in [pool.submit(get) for _ in range(6)]]
            assert len({id(sem) for sem in got}) == 1
        monkeypatch.undo()


def test_saving_the_same_parallel_limit_keeps_the_slots(monkeypatch):
    """A new pool would let downloads start beside the ones running."""

    state = app_state.state
    monkeypatch.setattr(state, 'settings_path', None)
    monkeypatch.setattr(
        state, 'settings', {**state.settings, 'max_parallel_downloads': 2}
    )

    async def save(value):
        await settings_routes.update_settings_endpoint(
            _Request({'max_parallel_downloads': value})
        )

    async def go():
        shared = asyncio.Semaphore(2)
        monkeypatch.setattr(state, 'download_semaphore', shared)
        await shared.acquire()
        await save(2)
        assert state.download_semaphore is shared
        await save(4)
        assert state.download_semaphore is not shared
        assert state.download_semaphore._value == 4

    _run(go())


@pytest.mark.parametrize(
    ('key', 'value', 'want'),
    [('max_parallel_downloads', 4, 5), ('maintenance_download_slots', 3, 5)],
)
def test_a_new_slot_setting_resizes_the_focus_pool(
    monkeypatch, focus, key, value, want
):
    state = app_state.state
    monkeypatch.setattr(state, 'settings_path', None)
    monkeypatch.setattr(
        state,
        'settings',
        {
            **state.settings,
            'max_parallel_downloads': 2,
            'maintenance_download_slots': 1,
        },
    )

    async def go():
        monkeypatch.setattr(state, 'download_semaphore', asyncio.Semaphore(2))
        monkeypatch.setattr(
            state, 'maintenance_semaphore', asyncio.Semaphore(1)
        )
        focus.focus_on()
        slots.refresh()
        held = [_hold() for _ in range(3)]
        for _task, entered, _leave in held:
            await entered.wait()
        waiting, entered, leave = _hold()
        await _settle()
        assert not entered.is_set()
        await settings_routes.update_settings_endpoint(_Request({key: value}))
        # The one waiting gets a slot of the bigger pool at once.
        await asyncio.wait_for(entered.wait(), 1)
        for _task, _entered, let_go in [*held, (waiting, entered, leave)]:
            let_go.set()
        await asyncio.gather(waiting, *(task for task, _e, _l in held))
        assert await _free() == want

    _run(go())


# ── The YouTube upgrade in its own slots ────────────────────────────────


def _entry(file: str) -> dict:
    return {
        'file': file,
        'title': file,
        'artist': 'Artist',
        'album': 'Album',
        'duration': 200.0,
        'bitrate': 320_000,
        'codec': 'mp3',
        'size': 1000,
        'content_key': f'key-{file}',
    }


class FakeUpgrade:
    def __init__(self):
        self.files: list[str] = []
        self.active = 0
        self.most = 0

    async def __call__(self, row, **_kwargs):
        self.active += 1
        self.most = max(self.most, self.active)
        try:
            await asyncio.sleep(0.02)
            self.files.append(row['file'])
            return yu.Outcome('upgraded', new_file='new/' + row['file'])
        finally:
            self.active -= 1


@pytest.fixture
def make_runner(tmp_path):
    def make(files, **kwargs):
        store = YoutubeUpgradeStore(tmp_path / 'library.db')
        library = {f: _entry(f) for f in files}
        upgrade = FakeUpgrade()
        options = dict(
            store=lambda: store,
            entries=lambda: library,
            providers=lambda entries: {f: 'youtube' for f in entries},
            settings=lambda: {'enabled': True},
            resolve=lambda file: None,
            upgrade=upgrade,
            can_analyse=lambda: False,
            announce=lambda: None,
            spawn=lambda coro, name: asyncio.get_running_loop().create_task(
                coro
            ),
            downloads_busy=lambda: True,  # your downloads never stop
            downloads_paused=lambda: False,
            library_busy=lambda: False,
            pause=0,
            poll=0.01,
        )
        options.update(kwargs)
        return yu.Runner(**options), store, upgrade

    return make


def test_next_waiting_skips_files_being_worked_on(tmp_path):
    store = YoutubeUpgradeStore(tmp_path / 'library.db')
    store.upsert_found([
        {'file': f, 'content_key': f, 'source': 'youtube'}
        for f in ('a.mp3', 'b.mp3')
    ])
    assert store.next_waiting()['file'] == 'a.mp3'
    assert store.next_waiting({'a.mp3'})['file'] == 'b.mp3'
    assert store.next_waiting({'a.mp3', 'b.mp3'}) is None


def test_with_own_slots_it_upgrades_side_by_side_without_waiting(
    make_runner,
):
    files = [f'{n}.mp3' for n in 'abcde']
    pool: list[asyncio.Semaphore] = []

    def slot():
        if not pool:
            pool.append(asyncio.Semaphore(2))
        return pool[0]

    runner, store, upgrade = make_runner(files, dedicated=lambda: 2, turn=slot)

    async def go():
        assert runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 5)

    _run(go())
    # Busy downloads didn't hold it; two at a time, each file once.
    assert sorted(upgrade.files) == files
    assert upgrade.most == 2
    assert store.counts() == {'upgraded': 5}
    assert runner.working == []
    assert runner.current is None


def test_the_pool_bounds_it_even_with_more_workers(make_runner):
    files = [f'{n}.mp3' for n in 'abcd']
    pool: list[asyncio.Semaphore] = []

    def slot():
        if not pool:
            pool.append(asyncio.Semaphore(1))
        return pool[0]

    runner, _store, upgrade = make_runner(
        files, dedicated=lambda: 3, turn=slot
    )

    async def go():
        runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 5)

    _run(go())
    assert sorted(upgrade.files) == files
    assert upgrade.most == 1


def test_a_paused_queue_still_holds_it(make_runner):
    paused = [True]
    runner, _store, upgrade = make_runner(
        ['a.mp3', 'b.mp3'],
        dedicated=lambda: 2,
        turn=contextlib.nullcontext,
        downloads_paused=lambda: paused[0],
    )

    async def go():
        runner.start(ADMIN)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if runner.downloads_paused:
                break
        assert runner.downloads_paused
        assert upgrade.files == []
        paused[0] = False
        await asyncio.wait_for(runner.task, 5)

    _run(go())
    assert sorted(upgrade.files) == ['a.mp3', 'b.mp3']


def test_the_library_upgrade_still_holds_it(make_runner):
    busy = [True]
    runner, _store, upgrade = make_runner(
        ['a.mp3'],
        dedicated=lambda: 2,
        turn=contextlib.nullcontext,
        library_busy=lambda: busy[0],
    )

    async def go():
        runner.start(ADMIN)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if runner.waiting_for_downloads:
                break
        assert upgrade.files == []
        busy[0] = False
        await asyncio.wait_for(runner.task, 5)

    _run(go())
    assert upgrade.files == ['a.mp3']


def test_stop_ends_every_worker(make_runner):
    runner, store, upgrade = make_runner(
        [f'{n}.mp3' for n in 'abcdef'],
        dedicated=lambda: 2,
        turn=contextlib.nullcontext,
        pause=60,
    )

    async def go():
        runner.start(ADMIN)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if len(upgrade.files) >= 2:
                break
        runner.stop()
        await asyncio.wait_for(runner.task, 2)

    _run(go())
    assert len(upgrade.files) == 2
    assert store.counts() == {'upgraded': 2, 'waiting': 4}


def test_slskd_going_away_stops_every_worker(make_runner):
    class Gone(FakeUpgrade):
        async def __call__(self, row, **_kwargs):
            self.files.append(row['file'])
            return yu.Outcome('stopped', 'slskd_unreachable')

    runner, store, _ = make_runner(
        [f'{n}.mp3' for n in 'abcd'],
        dedicated=lambda: 2,
        turn=contextlib.nullcontext,
        upgrade=Gone(),
    )

    async def go():
        runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 2)

    _run(go())
    assert runner.last_stop['reason'] == 'slskd_unreachable'
    assert store.counts() == {'waiting': 4}


def test_a_limit_counts_every_worker(make_runner):
    runner, store, upgrade = make_runner(
        [f'{n}.mp3' for n in 'abcdef'],
        dedicated=lambda: 3,
        turn=contextlib.nullcontext,
    )

    async def go():
        runner.start(ADMIN, limit=4)
        await asyncio.wait_for(runner.task, 5)

    _run(go())
    assert len(upgrade.files) == 4
    assert store.counts() == {'upgraded': 4, 'waiting': 2}


class Gated(FakeUpgrade):
    """Each song lasts until :attr:`leave` lets one go."""

    def __init__(self):
        super().__init__()
        self.leave = asyncio.Semaphore(0)
        self.started: list[str] = []
        self.outcome = None

    async def __call__(self, row, **_kwargs):
        self.started.append(row['file'])
        self.active += 1
        self.most = max(self.most, self.active)
        try:
            await self.leave.acquire()
            self.files.append(row['file'])
            return self.outcome or yu.Outcome(
                'upgraded', new_file='new/' + row['file']
            )
        finally:
            self.active -= 1

    async def reaches(self, active, files=None):
        """Wait for *active* songs at once (and *files* finished)."""

        async def look():
            while self.active != active or (
                files is not None and len(self.files) != files
            ):
                await asyncio.sleep(0.005)

        await asyncio.wait_for(look(), 5)


def _focus_runner(make_runner, count, upgrade, **kwargs):
    """A run as the app makes it: the real width and the real slots."""

    files = [f'{n:02}.mp3' for n in range(count)]
    runner, store, _ = make_runner(
        files,
        upgrade=upgrade,
        dedicated=yu._default_dedicated,
        turn=slots.turn,
        downloads_busy=lambda: queue_pause.focused,
        downloads_paused=yu._default_downloads_paused,
        **kwargs,
    )
    return runner, store, files


def _switch(focus, on):
    focus.focus_on() if on else focus.focus_off()
    slots.refresh()


def test_width_grows_and_shrinks_mid_run(make_runner, make_pools, focus):
    async def go():
        make_pools(3, 0)
        upgrade = Gated()
        runner, store, files = _focus_runner(make_runner, 12, upgrade)
        runner.start(ADMIN)
        await upgrade.reaches(1)
        _switch(focus, True)
        # The song being worked on ends first, then every slot is used.
        upgrade.leave.release()
        await upgrade.reaches(3, files=1)
        for _ in range(4):
            upgrade.leave.release()
        await upgrade.reaches(3, files=5)
        assert upgrade.most == 3
        _switch(focus, False)
        # No new song starts beside the ones still going.
        for left in (2, 1):
            upgrade.leave.release()
            await upgrade.reaches(left)
        upgrade.leave.release()
        upgrade.most = 0
        for done in range(8, 12):
            await upgrade.reaches(1, files=done)
            upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)
        assert upgrade.most == 1
        assert sorted(upgrade.started) == files  # each exactly once
        assert store.counts() == {'upgraded': 12}

    _run(go())


def test_focus_wakes_a_run_waiting_for_busy_downloads(
    make_runner, make_pools, focus
):
    """Downloads Focus holds look busy for as long as it lasts."""

    async def go():
        make_pools(3, 0)
        upgrade = Gated()
        runner, _store, _files = _focus_runner(make_runner, 3, upgrade)
        runner._downloads_busy = lambda: True
        runner.start(ADMIN)
        while not runner.waiting_for_downloads:
            await asyncio.sleep(0.005)
        assert upgrade.started == []
        _switch(focus, True)
        await upgrade.reaches(3)
        assert not runner.waiting_for_downloads
        for _ in range(3):
            upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)

    _run(go())


@pytest.mark.parametrize('why', ['paused', 'library'])
def test_focus_still_waits_for_a_pause_and_the_library_upgrade(
    make_runner, make_pools, focus, why
):
    async def go():
        make_pools(2, 0)
        upgrade = Gated()
        library = [why == 'library']
        runner, _store, _files = _focus_runner(
            make_runner, 2, upgrade, library_busy=lambda: library[0]
        )
        if why == 'paused':
            focus.pause()
        _switch(focus, True)
        runner.start(ADMIN)
        for _ in range(10):
            await asyncio.sleep(0.01)
        assert runner.waiting_for_downloads
        assert runner.downloads_paused is (why == 'paused')
        assert upgrade.started == []
        library[0] = False
        focus.resume()
        await upgrade.reaches(2)
        for _ in range(2):
            upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)

    _run(go())


@pytest.mark.parametrize('why', ['paused', 'library'])
def test_a_pause_while_it_waits_for_a_slot_is_seen(
    make_runner, make_pools, focus, why
):
    async def go():
        state = make_pools(2, 1)
        fix, entered, leave = _hold()
        await entered.wait()
        upgrade = Gated()
        library = [False]
        runner, _store, _files = _focus_runner(
            make_runner, 1, upgrade, library_busy=lambda: library[0]
        )
        runner.start(ADMIN)
        while not slots._waiting:
            await asyncio.sleep(0.005)
        if why == 'paused':
            focus.pause()
        library[0] = why == 'library'
        leave.set()
        await fix
        while not (runner.waiting_for_downloads or upgrade.started):
            await asyncio.sleep(0.005)
        assert upgrade.started == []
        # It waits without the slot.
        assert state.maintenance_semaphore._value == 1
        library[0] = False
        focus.resume()
        await upgrade.reaches(1)
        upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)

    _run(go())


def test_own_slots_grow_to_every_slot_and_back(make_runner, make_pools, focus):
    async def go():
        make_pools(3, 1)
        upgrade = Gated()
        runner, store, files = _focus_runner(make_runner, 9, upgrade)
        runner.start(ADMIN)
        await upgrade.reaches(1)
        _switch(focus, True)
        # Grows beside the song still going.
        await upgrade.reaches(4, files=0)
        _switch(focus, False)
        # The four still going end; only one of them is followed by more.
        for _ in range(4):
            upgrade.leave.release()
        await upgrade.reaches(1, files=4)
        assert upgrade.most == 4
        upgrade.most = 0
        for done in range(4, 9):
            await upgrade.reaches(1, files=done)
            upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)
        assert upgrade.most == 1
        assert sorted(upgrade.started) == files
        assert store.counts() == {'upgraded': 9}

    _run(go())


def test_limit_holds_across_a_width_change(make_runner, make_pools, focus):
    async def go():
        make_pools(3, 0)
        upgrade = Gated()
        runner, store, _files = _focus_runner(make_runner, 12, upgrade)
        runner.start(ADMIN, limit=5)
        await upgrade.reaches(1)
        _switch(focus, True)
        upgrade.leave.release()
        await upgrade.reaches(3)
        _switch(focus, False)
        for _ in range(20):
            upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)
        assert len(upgrade.started) == 5
        assert store.counts() == {'upgraded': 5, 'waiting': 7}

    _run(go())


def test_stop_ends_the_workers_focus_added(make_runner, make_pools, focus):
    class UntilStop(Gated):
        async def __call__(self, row, *, stop, **_kwargs):
            self.started.append(row['file'])
            self.active += 1
            try:
                while not stop():
                    await asyncio.sleep(0.005)
                return yu.Outcome('stopped', yu.STOP_ASKED)
            finally:
                self.active -= 1

    async def go():
        state = make_pools(3, 1)
        upgrade = UntilStop()
        runner, store, _files = _focus_runner(make_runner, 9, upgrade)
        runner.start(ADMIN)
        await upgrade.reaches(1)
        _switch(focus, True)
        await upgrade.reaches(4)
        runner.stop()
        await asyncio.wait_for(runner.task, 2)
        assert store.counts() == {'waiting': 9}
        assert await _free() == 4
        assert state.maintenance_semaphore._value == 1

    _run(go())


def test_a_shutdown_ends_the_workers_focus_added(
    make_runner, make_pools, focus
):
    async def go():
        make_pools(3, 1)
        upgrade = Gated()
        runner, _store, _files = _focus_runner(make_runner, 9, upgrade)
        runner.start(ADMIN)
        await upgrade.reaches(1)
        _switch(focus, True)
        await upgrade.reaches(4)
        runner.task.cancel()
        await asyncio.gather(runner.task, return_exceptions=True)
        assert upgrade.active == 0
        assert await _free() == 4
        assert asyncio.all_tasks() == {asyncio.current_task()}

    _run(go())


@contextlib.asynccontextmanager
async def _worker_waiting_for_a_slot(make_runner, make_pools, focus):
    """A run in Focus with one worker still waiting for a slot ("Replace
    audio" has it), while downloads Focus holds have every shared one."""

    state = make_pools(3, 0)
    upgrade = Gated()

    async def download():
        async with state.download_semaphore:
            await asyncio.Event().wait()

    downloads = [asyncio.ensure_future(download()) for _ in range(6)]
    focus.focus_on()
    slots.refresh()
    fix, entered, _leave = _hold(hand_fix=True)
    await entered.wait()
    runner, store, files = _focus_runner(make_runner, 12, upgrade)
    runner.start(ADMIN)
    await upgrade.reaches(2)
    await _settle()
    try:
        yield runner, store, upgrade
    finally:
        for task in (*downloads, fix):
            task.cancel()
        await asyncio.gather(*downloads, fix, return_exceptions=True)


def test_focus_off_lets_go_of_a_worker_waiting_for_a_slot(
    make_runner, make_pools, focus
):
    """It would wait behind every normal download, and the run with it."""

    async def go():
        async with _worker_waiting_for_a_slot(
            make_runner, make_pools, focus
        ) as (runner, store, upgrade):
            _switch(focus, False)
            upgrade.leave.release()
            upgrade.leave.release()
            # One at a time again, on no slot at all.
            for done in range(2, 12):
                await upgrade.reaches(1, files=done)
                upgrade.leave.release()
            await asyncio.wait_for(runner.task, 5)
            assert runner.run_report()['state'] == 'done'
            assert store.counts() == {'upgraded': 12}

    _run(go())


@pytest.mark.parametrize('focus_ends', [False, True])
def test_stop_lets_go_of_a_worker_waiting_for_a_slot(
    make_runner, make_pools, focus, focus_ends
):
    async def go():
        async with _worker_waiting_for_a_slot(
            make_runner, make_pools, focus
        ) as (runner, store, upgrade):
            runner._poll = 60  # Stop doesn't wait for the next look
            if focus_ends:
                _switch(focus, False)
            runner.stop()
            upgrade.leave.release()
            upgrade.leave.release()
            await asyncio.wait_for(runner.task, 5)
            assert runner.run_report()['state'] == 'stopped'
            assert store.counts() == {'upgraded': 2, 'waiting': 10}

    _run(go())


def test_slskd_going_away_lets_go_of_a_worker_waiting_for_a_slot(
    make_runner, make_pools, focus
):
    async def go():
        async with _worker_waiting_for_a_slot(
            make_runner, make_pools, focus
        ) as (runner, _store, upgrade):
            runner._poll = 60
            upgrade.outcome = yu.Outcome('stopped', 'slskd_unreachable')
            upgrade.leave.release()
            upgrade.leave.release()
            await asyncio.wait_for(runner.task, 5)
            assert runner.run_report()['state'] == 'failed'
            assert runner.last_stop['reason'] == 'slskd_unreachable'

    _run(go())


def test_slskd_going_away_ends_a_run_with_workers_waiting_out_a_pause(
    make_runner, make_pools, focus
):
    async def go():
        make_pools(1, 1)
        upgrade = Gated()
        runner, _store, _files = _focus_runner(make_runner, 4, upgrade)
        runner.start(ADMIN)
        await upgrade.reaches(1)
        focus.pause()
        _switch(focus, True)  # one more worker, held by the pause
        while not runner.waiting_for_downloads:
            await asyncio.sleep(0.005)
        upgrade.outcome = yu.Outcome('stopped', 'slskd_unreachable')
        upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)
        assert runner.run_report()['state'] == 'failed'
        assert not runner.waiting_for_downloads

    _run(go())


@pytest.mark.parametrize('maintenance', [0, 2])
def test_the_width_is_never_more_than_slskd_takes(
    make_runner, make_pools, focus, maintenance
):
    """slskd takes 8 downloads of each kind at once. More workers would
    only wait for it."""

    async def go():
        state = make_pools(30, maintenance)
        _switch(focus, True)
        assert slots.total(state.settings) == 30 + maintenance
        assert yu._default_dedicated() == 8 + maintenance
        # The settings slskd itself is given.
        own = slskd._slskd_semaphore(
            effective_slskd_settings(state.settings), maintenance=True
        )
        assert own._value == 8 + maintenance
        upgrade = Gated()
        runner, store, files = _focus_runner(make_runner, 25, upgrade)
        runner.start(ADMIN)
        await upgrade.reaches(8 + maintenance)
        for _ in files:
            upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)
        assert upgrade.most == 8 + maintenance
        assert store.counts() == {'upgraded': 25}

    _run(go())


def test_the_analysis_goes_on_across_a_width_change(
    make_runner, make_pools, focus, monkeypatch
):
    """Every untracked file is analysed once, whoever does it."""

    monkeypatch.setattr(yu, 'ANALYSE_BATCH', 1)
    untracked = [{'file': f'u{n}.mp3'} for n in range(6)]
    monkeypatch.setattr(yu, 'untracked_lossy', lambda *_a: list(untracked))
    seen = []
    monkeypatch.setattr(
        yu,
        'analyse_untracked',
        lambda batch, store, **_k: seen.extend(i['file'] for i in batch),
    )

    async def go():
        make_pools(2, 0)
        upgrade = Gated()
        runner, _store, _files = _focus_runner(
            make_runner, 4, upgrade, can_analyse=lambda: True
        )
        runner.start(ADMIN)
        await upgrade.reaches(1)
        _switch(focus, True)
        upgrade.leave.release()
        await upgrade.reaches(2)
        _switch(focus, False)
        for _ in range(3):
            upgrade.leave.release()
        await asyncio.wait_for(runner.task, 5)
        assert sorted(seen) == [i['file'] for i in untracked]
        assert runner.analysing == {'done': 6, 'total': 6}
        assert len(upgrade.started) == 4

    _run(go())


def test_without_own_slots_it_stays_one_at_a_time(make_runner):
    runner, _store, upgrade = make_runner(
        ['a.mp3', 'b.mp3', 'c.mp3'],
        dedicated=lambda: 0,
        downloads_busy=lambda: False,
    )

    async def go():
        runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 5)

    _run(go())
    assert upgrade.files == ['a.mp3', 'b.mp3', 'c.mp3']
    assert upgrade.most == 1


def test_a_recheck_side_by_side_takes_only_its_songs(make_runner):
    from downtify.upgrade.youtube_store import RecheckFilter  # noqa: PLC0415

    files = [f'{n}.mp3' for n in 'abcde']
    pool: list[asyncio.Semaphore] = []

    def slot():
        if not pool:
            pool.append(asyncio.Semaphore(2))
        return pool[0]

    runner, store, upgrade = make_runner(files, dedicated=lambda: 2, turn=slot)
    store.upsert_found([
        {'file': f, 'content_key': f, 'source': 'youtube'} for f in files
    ])
    for file in files[:3]:
        store.finish(file, 'failed', 'no_results')
    recheck = RecheckFilter(before='9999')

    async def go():
        assert runner.start(ADMIN, recheck=recheck)
        await asyncio.wait_for(runner.task, 5)

    _run(go())
    # Two at a time, each picked song once; the waiting ones stay.
    assert sorted(upgrade.files) == files[:3]
    assert upgrade.most == 2
    assert store.counts() == {'upgraded': 3, 'waiting': 2}
