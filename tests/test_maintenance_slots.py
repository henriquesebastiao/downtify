"""Download slots kept for maintenance downloads
(downtify/maintenance/slots.py, Settings > Downloads > "Slots for
maintenance"): the setting, the pool the Low-bitrate report and the
YouTube upgrade take a slot from, slskd's own limit for them, and the
YouTube upgrade working on several songs at once in those slots.
"""

from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

import pytest

from downtify.maintenance import slots
from downtify.services import state as app_state
from downtify.services.settings import DEFAULT_SETTINGS, load_settings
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

    runner, store, upgrade = make_runner(files, dedicated=lambda: 2, slot=slot)

    async def go():
        assert runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 5)

    asyncio.run(go())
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
        files, dedicated=lambda: 3, slot=slot
    )

    async def go():
        runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 5)

    asyncio.run(go())
    assert sorted(upgrade.files) == files
    assert upgrade.most == 1


def test_a_paused_queue_still_holds_it(make_runner):
    paused = [True]
    runner, _store, upgrade = make_runner(
        ['a.mp3', 'b.mp3'],
        dedicated=lambda: 2,
        slot=lambda: None,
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

    asyncio.run(go())
    assert sorted(upgrade.files) == ['a.mp3', 'b.mp3']


def test_the_library_upgrade_still_holds_it(make_runner):
    busy = [True]
    runner, _store, upgrade = make_runner(
        ['a.mp3'],
        dedicated=lambda: 2,
        slot=lambda: None,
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

    asyncio.run(go())
    assert upgrade.files == ['a.mp3']


def test_stop_ends_every_worker(make_runner):
    runner, store, upgrade = make_runner(
        [f'{n}.mp3' for n in 'abcdef'],
        dedicated=lambda: 2,
        slot=lambda: None,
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

    asyncio.run(go())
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
        slot=lambda: None,
        upgrade=Gone(),
    )

    async def go():
        runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 2)

    asyncio.run(go())
    assert runner.last_stop['reason'] == 'slskd_unreachable'
    assert store.counts() == {'waiting': 4}


def test_a_limit_counts_every_worker(make_runner):
    runner, store, upgrade = make_runner(
        [f'{n}.mp3' for n in 'abcdef'],
        dedicated=lambda: 3,
        slot=lambda: None,
    )

    async def go():
        runner.start(ADMIN, limit=4)
        await asyncio.wait_for(runner.task, 5)

    asyncio.run(go())
    assert len(upgrade.files) == 4
    assert store.counts() == {'upgraded': 4, 'waiting': 2}


def test_without_own_slots_it_stays_one_at_a_time(make_runner):
    runner, _store, upgrade = make_runner(
        ['a.mp3', 'b.mp3', 'c.mp3'],
        dedicated=lambda: 0,
        downloads_busy=lambda: False,
    )

    async def go():
        runner.start(ADMIN)
        await asyncio.wait_for(runner.task, 5)

    asyncio.run(go())
    assert upgrade.files == ['a.mp3', 'b.mp3', 'c.mp3']
    assert upgrade.most == 1
