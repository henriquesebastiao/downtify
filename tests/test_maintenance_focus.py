"""Focus mode (downtify/maintenance/focus.py): normal downloads wait while
the maintenance queue works, and it ends by itself."""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from loguru import logger

from downtify.auth.core import ADMIN, rule_for
from downtify.downloads import disk_guard
from downtify.downloads.disk_guard import GB, DiskGuard, Low
from downtify.downloads.queue import PendingDownloads, queue_pause
from downtify.integrations import notifications
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import focus as focus_module
from downtify.maintenance import slots
from downtify.maintenance.focus import KEY, Focus
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.services import usage as usage_service
from downtify.sources import slskd_outage
from downtify.web import deps
from downtify.web.admin_access import admin_user
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import queue as queue_routes


class FakeCoordinator:
    """What Focus asks the coordinator, without jobs."""

    def __init__(self):
        self.paused = False
        self.waiting = False
        self.running = False
        self.paused_title: str | None = None
        self.ended: list[str] = []
        self.touched = 0
        self.pause_changes = 0

    def idle(self) -> bool:
        return not self.waiting and not self.running

    def working(self) -> bool:
        return self.running

    def paused_job(self):
        return self.paused_title if self.running else None

    def take_ended(self) -> list[str]:
        ended, self.ended = self.ended, []
        return ended

    def touch(self) -> None:
        self.touched += 1

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        self.pause_changes += 1

    def finish(self, *states: str) -> None:
        self.running = False
        self.ended += states


class Store:
    """The saved rows, with writes that can be made to fail."""

    def __init__(self, real: PendingDownloads):
        self.real = real
        self.fail_focus = False
        self.fail_pause = False
        self.writes: list[tuple[str, str]] = []

    def state_value(self, key):
        return self.real.state_value(key)

    def set_state_value(self, key, value):
        if self.fail_focus:
            raise OSError('disk')
        self.writes.append((key, value))
        self.real.set_state_value(key, value)

    def paused(self):
        return self.real.paused()

    def set_paused(self, value):
        if self.fail_pause:
            raise OSError('disk')
        self.writes.append(('paused', '1' if value else '0'))
        self.real.set_paused(value)

    def row(self) -> dict:
        return json.loads(self.real.state_value(KEY) or '{}')


class Rig:
    def __init__(self, store: Store):
        self.store = store
        self.now = 1000.0
        self.sent: list[tuple[str, str, str]] = []
        self.frames: list[dict] = []
        self.coord = FakeCoordinator()
        self.focus = self.start()

    def start(self) -> Focus:
        """Focus as a (re)started Downtify has it."""

        self.focus = Focus(clock=lambda: self.now)
        self.focus.restore()
        focus_module.focus = self.focus
        return self.focus

    def restart(self) -> Focus:
        queue_pause.focus_off()
        queue_pause.resume()
        if self.store.paused():
            queue_pause.pause()
        return self.start()

    async def at(self, seconds: float) -> None:
        """One tick *seconds* after the last."""

        self.now += seconds
        await self.focus.tick(self.coord)

    async def run_one_job(self) -> None:
        self.coord.running = True
        await self.at(3)
        self.coord.finish('done')
        await self.at(3)


@pytest.fixture
def rig(monkeypatch, tmp_path):
    state = app_state.state
    store = Store(PendingDownloads(tmp_path / 'library.db'))
    monkeypatch.setattr(state, 'pending_downloads', store)
    monkeypatch.setattr(state, 'upgrade_runner', None)
    monkeypatch.setattr(
        state, 'settings', {'min_free_space_gb': 5, 'slskd': {}}
    )
    monkeypatch.setattr(disk_guard, 'guard', DiskGuard())
    monkeypatch.setattr(slskd_outage, 'watch', slskd_outage.OutageWatch())
    monkeypatch.setattr(doctor_routes, '_state', {})
    monkeypatch.setattr(focus_module, 'focus', focus_module.focus)
    queue_pause.resume()
    queue_pause.focus_off()
    rig = Rig(store)
    monkeypatch.setattr(coordinator_module, 'coordinator', rig.coord)
    monkeypatch.setattr(
        notifications, 'emit', lambda *args: rig.sent.append(args)
    )

    async def broadcast(message):
        rig.frames.append(message)

    monkeypatch.setattr(state.connections, 'broadcast', broadcast)
    yield rig
    queue_pause.resume()
    queue_pause.focus_off()


# ── On and off ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_on_holds_downloads_tells_everyone_and_is_saved(
    rig, monkeypatch
):
    refreshed = []
    monkeypatch.setattr(
        slots, 'refresh', lambda: refreshed.append(queue_pause.focused)
    )
    view = await rig.focus.turn_on()
    assert view == rig.focus.view()
    assert view.pop('since')
    assert view == {
        'on': True,
        'done': 0,
        'failed': 0,
        'waiting_for_job': True,
        'downloads_stay_paused': False,
    }
    assert queue_pause.focused
    assert not queue_pause.paused
    assert rig.store.row()['on'] is True
    await asyncio.sleep(0)
    assert rig.frames[-1]['type'] == 'queue_state'
    assert rig.frames[-1]['focus'] is True
    assert rig.sent == [
        (
            'maintenance',
            'Focus mode is on',
            'Normal downloads and watch checks wait until the queue is empty.',
        )
    ]

    # A second press changes nothing.
    since = rig.focus.view()['since']
    await rig.focus.turn_on()
    assert rig.focus.view()['since'] == since
    assert len(rig.sent) == 1

    view = await rig.focus.turn_off('admin')
    assert view == {
        'on': False,
        'since': None,
        'done': 0,
        'failed': 0,
        'waiting_for_job': False,
        'downloads_stay_paused': False,
    }
    assert not queue_pause.blocked
    assert rig.store.row()['on'] is False
    await asyncio.sleep(0)
    assert rig.frames[-1]['focus'] is False
    assert len(rig.sent) == 1  # nothing by hand
    assert refreshed == [True, False]


@pytest.mark.asyncio
async def test_failed_save_leaves_focus_off(rig):
    rig.store.fail_focus = True
    queue_pause.pause()
    with pytest.raises(focus_module.NotSaved):
        await rig.focus.turn_on()
    assert not rig.focus.view()['on']
    assert not queue_pause.focused
    assert queue_pause.paused
    assert rig.sent == []


@pytest.mark.asyncio
async def test_a_failed_second_save_does_not_leave_on_in_the_database(
    rig, monkeypatch
):
    """The user pauses downloads while the first save runs: the second one
    fails, and the row must not bring Focus on at the next start."""

    write = rig.store.set_state_value

    def once(key, value):
        write(key, value)
        queue_pause.pause()
        rig.store.fail_focus = True

    monkeypatch.setattr(rig.store, 'set_state_value', once)
    with pytest.raises(focus_module.NotSaved):
        await rig.focus.turn_on()
    assert rig.store.row()['on'] is True
    monkeypatch.setattr(rig.store, 'set_state_value', write)
    rig.store.fail_focus = False
    await rig.at(3)
    assert rig.store.row()['on'] is False


@pytest.mark.asyncio
async def test_a_save_that_failed_at_the_end_is_tried_again(rig):
    await rig.focus.turn_on()
    rig.store.fail_focus = True
    await rig.focus.turn_off('admin')
    assert not queue_pause.blocked
    assert rig.store.row()['on'] is True
    rig.store.fail_focus = False
    await rig.at(3)
    assert rig.store.row()['on'] is False


@pytest.mark.asyncio
async def test_clicks_and_the_tick_never_cross(rig):
    await rig.focus.turn_on()
    await asyncio.gather(
        rig.focus.turn_off('admin'),
        rig.focus.turn_on(),
        rig.focus.tick(rig.coord),
        rig.focus.turn_off('admin'),
    )
    assert not queue_pause.focused
    assert rig.store.row()['on'] is False


@pytest.mark.asyncio
async def test_a_stalled_client_holds_nobody_up(rig, monkeypatch):
    async def stalled(_message):
        await asyncio.Event().wait()

    await download_service.set_queue_paused(True)
    monkeypatch.setattr(app_state.state.connections, 'broadcast', stalled)
    async with asyncio.timeout(5):
        await rig.focus.turn_on()
        await rig.focus.turn_off('admin')
        await rig.focus.turn_on()
        await rig.run_one_job()
        await rig.at(15)
    assert not rig.focus.view()['on']
    assert queue_pause.paused


@pytest.mark.parametrize('what', ['fail_focus', 'fail_pause'])
@pytest.mark.asyncio
async def test_a_save_that_keeps_failing_is_logged_once(rig, what):
    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    levels = []
    sink = logger.add(
        lambda m: (
            levels.append((
                m.record['level'].name,
                m.record['exception'] is not None,
            ))
            if 'could not' in m.record['message'].lower()
            else None
        ),
        level='DEBUG',
    )
    try:
        for _ in range(2):
            levels.clear()
            setattr(rig.store, what, True)
            await rig.focus.turn_off('admin')
            for _ in range(3):
                await rig.at(3)
            assert levels[0] == ('ERROR', True)
            assert len(levels) >= 4
            assert set(levels[1:]) == {('DEBUG', False)}
            # A save that works starts it over.
            setattr(rig.store, what, False)
            await rig.at(3)
            await rig.focus.turn_on()
    finally:
        logger.remove(sink)


# ── The end ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_empty_queue_waits_for_a_first_job(rig):
    await rig.focus.turn_on()
    for _ in range(60):
        await rig.at(60)
    view = rig.focus.view()
    assert view['on'] is True
    assert view['waiting_for_job'] is True


@pytest.mark.asyncio
async def test_ends_by_itself_after_the_last_job(rig):
    await rig.focus.turn_on()
    await rig.run_one_job()
    assert rig.focus.view()['waiting_for_job'] is False
    await rig.at(14)
    assert rig.focus.view()['on'] is True
    await rig.at(1)
    assert rig.focus.view()['on'] is False
    assert not queue_pause.blocked
    assert rig.sent[-1] == (
        'maintenance',
        'Focus finished: 1 job done',
        'Downloads have resumed.',
    )


@pytest.mark.asyncio
async def test_the_title_counts_done_and_failed_apart(rig):
    await rig.focus.turn_on()
    rig.coord.finish('done', 'failed', 'done', 'stopped', 'skipped')
    await rig.at(3)
    assert (rig.focus.view()['done'], rig.focus.view()['failed']) == (2, 1)
    await rig.at(15)
    assert rig.sent[-1][1] == 'Focus finished: 2 jobs done, 1 failed'


@pytest.mark.parametrize(
    ('ended', 'title'),
    [
        (['stopped'], 'Focus finished'),
        (['skipped', 'stopped'], 'Focus finished'),
        (['failed'], 'Focus finished: 0 jobs done, 1 failed'),
    ],
)
@pytest.mark.asyncio
async def test_the_title_with_no_job_done(rig, ended, title):
    await rig.focus.turn_on()
    rig.coord.finish(*ended)
    await rig.at(3)
    await rig.at(15)
    assert rig.sent[-1][1] == title


@pytest.mark.asyncio
async def test_jobs_that_ended_before_focus_do_not_count(rig):
    rig.coord.finish('done')
    await rig.focus.turn_on()
    await rig.at(3)
    assert rig.focus.view()['done'] == 0
    assert rig.focus.view()['waiting_for_job'] is True


@pytest.mark.asyncio
async def test_a_follow_up_job_keeps_focus_on(rig):
    await rig.focus.turn_on()
    await rig.run_one_job()
    await rig.at(10)
    rig.coord.running = True
    await rig.at(3)
    rig.coord.finish('done')
    await rig.at(3)
    await rig.at(14)
    assert rig.focus.view()['on'] is True
    await rig.at(1)
    assert rig.focus.view()['on'] is False
    assert rig.sent[-1][1] == 'Focus finished: 2 jobs done'


@pytest.mark.asyncio
async def test_memory_hold_keeps_focus_on(rig):
    await rig.focus.turn_on()
    await rig.run_one_job()
    rig.coord.waiting = True
    for _ in range(60):
        await rig.at(60)
    assert rig.focus.view()['on'] is True


@pytest.mark.asyncio
async def test_focus_keeps_the_readings_fresh(rig):
    """An idle coordinator reads its jobs only every 30 s: longer than the
    15 s the end waits, so a follow-up job could be missed."""

    await rig.at(3)
    assert rig.coord.touched == 0
    await rig.focus.turn_on()
    await rig.at(3)
    assert rig.coord.touched == 1


@pytest.mark.asyncio
async def test_job_left_paused_ends_focus(rig):
    await rig.focus.turn_on()
    rig.coord.running = True
    await rig.at(3)
    # While downloads are paused too, the job waits for the user.
    queue_pause.pause()
    rig.coord.paused_title = 'Library upgrade'
    for _ in range(20):
        await rig.at(60)
    assert rig.focus.view()['on'] is True
    queue_pause.resume()
    await rig.at(3)
    await rig.at(599)
    assert rig.focus.view()['on'] is True
    await rig.at(1)
    assert rig.focus.view()['on'] is False
    assert not queue_pause.blocked
    assert rig.sent[-1] == (
        'maintenance',
        'Focus mode turned off',
        'Library upgrade has been paused for 10 minutes, so downloads have '
        'resumed.',
    )


@pytest.mark.asyncio
async def test_job_resumed_in_time_starts_the_count_over(rig):
    await rig.focus.turn_on()
    rig.coord.running = True
    rig.coord.paused_title = 'Library upgrade'
    await rig.at(3)
    await rig.at(500)
    rig.coord.paused_title = None
    await rig.at(3)
    rig.coord.paused_title = 'Library upgrade'
    await rig.at(3)
    await rig.at(500)
    assert rig.focus.view()['on'] is True


@pytest.mark.asyncio
async def test_job_left_paused_never_says_resumed_when_it_is_not(rig):
    queue_pause.pause()
    await rig.focus.turn_on()
    rig.coord.running = True
    rig.coord.paused_title = 'Library upgrade'
    await rig.at(3)
    await rig.at(600)
    assert queue_pause.paused
    assert rig.sent[-1][2] == (
        'Library upgrade has been paused for 10 minutes. Downloads stay '
        'paused, as they were.'
    )


# ── The job queue's own pause ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_pausing_the_job_queue_ends_focus(rig):
    await rig.focus.turn_on()
    body = maintenance_routes.PauseBody(paused=True)
    assert await maintenance_routes.maintenance_pause(body) == {'paused': True}
    assert rig.coord.paused
    assert not rig.focus.view()['on']
    assert not queue_pause.blocked
    assert len(rig.sent) == 1


@pytest.mark.asyncio
async def test_turning_focus_on_resumes_the_job_queue(rig):
    rig.coord.paused = True
    await rig.focus.turn_on()
    assert not rig.coord.paused


@pytest.mark.asyncio
async def test_a_pause_pressed_while_focus_turns_on_is_not_lost(rig):
    body = maintenance_routes.PauseBody(paused=True)
    await asyncio.gather(
        rig.focus.turn_on(), maintenance_routes.maintenance_pause(body)
    )
    assert rig.coord.paused
    assert not queue_pause.blocked


@pytest.mark.parametrize('last', [True, False])
@pytest.mark.asyncio
async def test_the_last_click_on_the_job_queue_wins(rig, monkeypatch, last):
    async with _tick_held(rig, monkeypatch, 'counts') as go:
        answers = await _clicks(
            go,
            *(
                maintenance_routes.maintenance_pause(
                    maintenance_routes.PauseBody(paused=paused)
                )
                for paused in (not last, last)
            ),
        )
    assert rig.coord.paused is last
    assert answers[-1] == {'paused': last}
    assert not rig.focus.view()['on']


@pytest.mark.asyncio
async def test_focus_resumes_only_a_pause_from_before_its_click(
    rig, monkeypatch
):
    """Paused, Focus on, resumed and paused again while it was saving."""

    rig.coord.set_paused(True)
    write = rig.store.set_state_value

    def clicks(key, value):
        rig.coord.set_paused(False)
        rig.coord.set_paused(True)
        write(key, value)

    monkeypatch.setattr(rig.store, 'set_state_value', clicks)
    await rig.focus.turn_on()
    assert rig.coord.paused


@pytest.mark.asyncio
async def test_a_job_queue_paused_before_a_crash_ends_focus(rig):
    """The server stopped between pausing the job queue and ending Focus:
    downloads would wait for as long as the job queue stays paused."""

    await rig.focus.turn_on()
    rig.coord.paused = True
    rig.restart()
    await rig.at(3)
    assert not rig.focus.view()['on']
    assert not queue_pause.blocked


# ── A pause of the user's ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_user_pause_before_focus_comes_back(rig):
    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    assert queue_pause.paused is False
    assert queue_pause.blocked is True
    assert rig.focus.view()['downloads_stay_paused'] is True
    await rig.run_one_job()
    await rig.at(15)
    assert not rig.focus.view()['on']
    assert queue_pause.paused is True
    assert rig.store.paused()
    assert rig.store.row()['restore_pause'] is False
    assert rig.sent[-1][2] == 'Downloads stay paused, as they were.'


@pytest.mark.asyncio
async def test_user_pause_comes_back_without_pausing_an_upgrade(
    rig, monkeypatch
):
    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    runner = Mock()
    runner.busy.return_value = True
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    await rig.focus.turn_off('admin')
    assert queue_pause.paused
    runner.pause.assert_not_called()
    await download_service.set_queue_paused(True)
    runner.pause.assert_called_once_with()


@pytest.mark.asyncio
async def test_user_pause_during_focus_stays(rig):
    await rig.focus.turn_on()
    status = await queue_routes.pause_queue()
    assert status['paused']
    assert status['focus']
    assert rig.focus.view()['on'] is True
    assert queue_pause.paused
    assert rig.focus.view()['downloads_stay_paused'] is True
    await rig.run_one_job()
    assert rig.store.row()['restore_pause'] is True
    await rig.at(15)
    assert not rig.focus.view()['on']
    assert queue_pause.paused


@pytest.mark.asyncio
async def test_user_resume_during_focus_ends_it(rig):
    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    await queue_routes.pause_queue()
    status = await queue_routes.resume_queue()
    assert status['paused'] is False
    assert status['focus'] is False
    assert not rig.focus.view()['on']
    assert not queue_pause.blocked
    assert not rig.store.paused()
    assert rig.store.row()['restore_pause'] is False


@pytest.mark.parametrize('guard', ['disk', 'doctor', 'slskd'])
@pytest.mark.asyncio
async def test_user_pause_survives_disk_and_doctor_resumes(
    rig, monkeypatch, guard
):
    """A feature paused downloads during Focus and lets go after it: the
    user's own pause from before stays."""

    free = {'gb': 50.0}
    monkeypatch.setattr(
        disk_guard, 'lowest', lambda _p: Low('/d', int(free['gb'] * GB))
    )
    monkeypatch.setattr(slskd_outage, 'CHECK_SECONDS', 0)
    monkeypatch.setattr(download_service, '_slskd_is_back', lambda _s: True)
    app_state.state.settings['slskd'] = {'enabled': True}
    monkeypatch.setattr(
        app_state, 'spawn_task', lambda coro, name='': coro.close()
    )

    async def holds():
        if guard == 'disk':
            free['gb'] = 1.0
            assert await usage_service.disk_guard_tick() == 'pause'
        elif guard == 'doctor':
            await doctor_routes._hold_queue({})
        else:
            await download_service._pause_for_slskd_outage()

    async def lets_go():
        if guard == 'disk':
            free['gb'] = 50.0
            await usage_service.disk_guard_tick()
        elif guard == 'doctor':
            await doctor_routes._release_queue()
        else:
            await download_service.watch_slskd_outage()

    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    await holds()
    assert queue_pause.paused
    await rig.focus.turn_off('admin')
    assert queue_pause.paused
    await lets_go()
    assert queue_pause.paused
    assert rig.store.paused()


@pytest.mark.asyncio
async def test_a_feature_pause_alone_outlives_focus_and_still_resumes(rig):
    await rig.focus.turn_on()
    await doctor_routes._hold_queue({})
    await rig.focus.turn_off('admin')
    assert queue_pause.paused
    await doctor_routes._release_queue()
    assert not queue_pause.blocked


@pytest.mark.asyncio
async def test_disk_guard_pause_is_not_taken_over(rig, monkeypatch):
    monkeypatch.setattr(disk_guard, 'lowest', lambda _p: Low('/d', GB))
    await usage_service.disk_guard_tick()
    assert download_service.paused_by_feature()
    await rig.focus.turn_on()
    assert queue_pause.paused is True
    await rig.focus.turn_off('admin')
    # Still the guard's: it resumes when there is room.
    monkeypatch.setattr(disk_guard, 'lowest', lambda _p: Low('/d', 50 * GB))
    await usage_service.disk_guard_tick()
    assert not queue_pause.blocked


@pytest.mark.asyncio
async def test_a_pause_on_a_low_disk_is_not_taken_over(rig, monkeypatch):
    """The user paused while space is low: the guard only warned, or
    stands back because the user decided."""

    monkeypatch.setattr(disk_guard, 'lowest', lambda _p: Low('/d', GB))
    await queue_routes.pause_queue()
    await usage_service.disk_guard_tick()
    assert download_service.paused_by_feature()
    await queue_routes.resume_queue()
    await queue_routes.pause_queue()
    assert download_service.paused_by_feature()
    await rig.focus.turn_on()
    assert queue_pause.paused is True


@pytest.mark.asyncio
async def test_a_feature_owns_its_pause_before_it_is_saved(rig, monkeypatch):
    """Focus turned on while the Doctor or the slskd guard is saving its
    pause must not take it for the user's."""

    seen = []
    save = rig.store.set_paused

    def probe(value):
        if value:
            seen.append(download_service.paused_by_feature())
        save(value)

    monkeypatch.setattr(rig.store, 'set_paused', probe)
    await doctor_routes._hold_queue({})
    await doctor_routes._release_queue()
    monkeypatch.setattr(
        app_state, 'spawn_task', lambda coro, name='': coro.close()
    )
    await download_service._pause_for_slskd_outage()
    assert seen == [True, True]


@pytest.mark.parametrize('focused', [False, True])
@pytest.mark.parametrize('guard', ['disk', 'slskd'])
@pytest.mark.asyncio
async def test_a_guard_says_downloads_wait_for_focus(
    rig, monkeypatch, guard, focused
):
    monkeypatch.setattr(slskd_outage, 'CHECK_SECONDS', 0)
    monkeypatch.setattr(download_service, '_slskd_is_back', lambda _s: True)
    app_state.state.settings['slskd'] = {'enabled': True}
    if focused:
        await rig.focus.turn_on()
    if guard == 'disk':
        for free in (1, 50):
            monkeypatch.setattr(
                disk_guard, 'lowest', lambda _p, gb=free: Low('/d', gb * GB)
            )
            await usage_service.disk_guard_tick()
    else:
        monkeypatch.setattr(
            app_state, 'spawn_task', lambda coro, name='': coro.close()
        )
        await download_service._pause_for_slskd_outage()
        await download_service.watch_slskd_outage()
    assert not queue_pause.paused
    waits = ' Downloads resume when Focus mode ends, unless you paused them.'
    assert rig.sent[-1] == (
        (
            'disk_space',
            'room again',
            '50.0 GB free in /d.'
            + (waits if focused else ' Downloads resumed.'),
        )
        if guard == 'disk'
        else (
            'slskd_outage',
            'slskd is back' if focused else 'downloads resumed',
            'slskd is logged in to Soulseek again.'
            + (waits if focused else ''),
        )
    )


# ── The last click wins ─────────────────────────────────────────────────


@contextlib.asynccontextmanager
async def _tick_held(rig, monkeypatch, where):
    """A tick that holds the Focus lock while it saves, after the user's
    pause was taken over. *where*: it ``counts`` a job, or ``ends`` Focus
    and is putting the pause back."""

    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    name = 'set_state_value'
    if where == 'ends':
        await rig.run_one_job()
        rig.now += 15
        name = 'set_paused'
    else:
        rig.coord.running = True
    write = getattr(rig.store, name)
    entered, go = threading.Event(), threading.Event()

    def slow(*args):
        entered.set()
        assert go.wait(5)
        write(*args)

    monkeypatch.setattr(rig.store, name, slow)
    tick = asyncio.create_task(rig.focus.tick(rig.coord))
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        yield go
    finally:
        go.set()
        await tick


async def _clicks(go, *clicks):
    """Start each click in turn, all while the lock is held."""

    tasks = []
    for click in clicks:
        tasks.append(asyncio.create_task(click))
        for _ in range(5):
            await asyncio.sleep(0)
    go.set()
    return await asyncio.gather(*tasks)


@pytest.mark.parametrize('where', ['counts', 'ends'])
@pytest.mark.asyncio
async def test_a_pause_pressed_right_after_resume_wins(
    rig, monkeypatch, where
):
    async with _tick_held(rig, monkeypatch, where) as go:
        answers = await _clicks(
            go, queue_routes.resume_queue(), queue_routes.pause_queue()
        )
    assert not rig.focus.view()['on']
    assert queue_pause.paused
    assert rig.store.paused()
    assert rig.store.row()['restore_pause'] is False
    assert answers[0]['paused'] is True  # what is true by then


@pytest.mark.parametrize('where', ['counts', 'ends'])
@pytest.mark.asyncio
async def test_a_resume_pressed_right_after_pause_wins(
    rig, monkeypatch, where
):
    async with _tick_held(rig, monkeypatch, where) as go:
        await _clicks(
            go, queue_routes.pause_queue(), queue_routes.resume_queue()
        )
    assert not rig.focus.view()['on']
    assert not queue_pause.blocked
    assert not rig.store.paused()
    assert rig.store.row()['restore_pause'] is False


@pytest.mark.parametrize('where', ['counts', 'ends'])
@pytest.mark.asyncio
async def test_resume_takes_effect_before_it_waits(rig, monkeypatch, where):
    """Focus ending by itself in between must not pause downloads again."""

    async with _tick_held(rig, monkeypatch, where) as go:
        resume = asyncio.create_task(queue_routes.resume_queue())
        for _ in range(5):
            await asyncio.sleep(0)
        assert not queue_pause.paused
        assert queue_pause.focused  # nothing starts yet
        go.set()
        assert (await resume)['paused'] is False
    assert not queue_pause.blocked


@pytest.mark.asyncio
async def test_a_pause_after_resume_wins_while_focus_turns_on(
    rig, monkeypatch
):
    await download_service.set_queue_paused(True)
    write = rig.store.set_state_value
    entered, go = threading.Event(), threading.Event()

    def slow(*args):
        entered.set()
        assert go.wait(5)
        write(*args)

    monkeypatch.setattr(rig.store, 'set_state_value', slow)
    on = asyncio.create_task(rig.focus.turn_on())
    assert await asyncio.to_thread(entered.wait, 5)
    await _clicks(go, queue_routes.resume_queue(), queue_routes.pause_queue())
    await on
    assert not rig.focus.view()['on']
    assert queue_pause.paused
    assert rig.store.paused()


@pytest.mark.asyncio
async def test_a_resume_while_focus_turns_on_forgets_an_owed_pause(
    rig, monkeypatch
):
    """A put-back pause that could not be saved is still owed, and the
    disk guard holds downloads too: the user's pause doesn't show."""

    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    rig.store.fail_pause = True
    await rig.focus.turn_off('admin')
    assert rig.store.row()['restore_pause'] is True
    monkeypatch.setattr(disk_guard, 'lowest', lambda _p: Low('/d', GB))
    await usage_service.disk_guard_tick()
    assert download_service.paused_by_feature()

    write = rig.store.set_state_value
    entered, go = threading.Event(), threading.Event()

    def slow(*args):
        entered.set()
        assert go.wait(5)
        write(*args)

    monkeypatch.setattr(rig.store, 'set_state_value', slow)
    on = asyncio.create_task(rig.focus.turn_on())
    assert await asyncio.to_thread(entered.wait, 5)
    await _clicks(go, queue_routes.resume_queue())
    await on
    assert not rig.focus.view()['on']
    assert not queue_pause.blocked
    assert rig.store.row()['restore_pause'] is False


@pytest.mark.asyncio
async def test_a_resume_whose_save_fails_is_not_undone_by_a_restart(
    rig, monkeypatch
):
    """The put-back fails to save and the user resumes meanwhile: the row
    must not owe a pause."""

    async with _tick_held(rig, monkeypatch, 'ends') as go:
        monkeypatch.setattr(rig.store, 'fail_pause', True)
        await _clicks(go, queue_routes.resume_queue())
    assert not queue_pause.paused
    assert rig.store.row()['restore_pause'] is False


# ── Restarts ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_restart_keeps_focus_and_its_counts(rig):
    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    await rig.run_one_job()
    rig.coord.running = True
    await rig.at(3)
    before = rig.focus.view()
    sent = list(rig.sent)

    rig.restart()
    assert rig.focus.view() == before
    assert before['done'] == 1
    assert before['downloads_stay_paused'] is True
    assert queue_pause.focused
    assert not queue_pause.paused
    assert rig.sent == sent
    rig.coord.finish('done')
    await rig.at(3)
    await rig.at(15)
    assert queue_pause.paused
    assert rig.sent[-1][1] == 'Focus finished: 2 jobs done'


@pytest.mark.parametrize(
    'value', ['', 'x', '[]', '{"on": "yes"}', '{"on": false}']
)
def test_unreadable_state_means_off(rig, value):
    rig.store.real.set_state_value(KEY, value)
    rig.restart()
    assert not rig.focus.view()['on']
    assert not queue_pause.blocked


def test_odd_counts_are_read_as_none(rig):
    rig.store.real.set_state_value(
        KEY, '{"on": true, "done": "x", "failed": null, "since": 4}'
    )
    rig.restart()
    view = rig.focus.view()
    assert view['on'] is True
    assert (view['done'], view['failed'], view['since']) == (0, 0, None)


@pytest.mark.asyncio
async def test_the_row_is_saved_before_the_pause_is_taken_over(rig):
    await download_service.set_queue_paused(True)
    rig.store.writes.clear()
    await rig.focus.turn_on()
    key, value = rig.store.writes[0]
    assert key == KEY
    assert json.loads(value)['restore_pause'] is True
    assert rig.store.writes[1] == ('paused', '0')
    rig.store.writes.clear()
    await rig.focus.turn_off('admin')
    assert rig.store.writes[0] == ('paused', '1')
    assert rig.store.writes[-1][0] == KEY


@pytest.mark.asyncio
async def test_user_pause_whose_save_failed_comes_back_after_a_restart(rig):
    """``set_queue_paused`` only logs a failed save: the Focus row keeps
    the pause until it is saved."""

    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    rig.store.fail_pause = True
    await rig.focus.turn_off('admin')
    assert queue_pause.paused
    assert not rig.store.paused()
    assert rig.store.row()['on'] is False
    assert rig.store.row()['restore_pause'] is True

    rig.restart()
    assert queue_pause.paused
    assert not queue_pause.focused
    rig.store.fail_pause = False
    await rig.at(3)
    assert rig.store.paused()
    assert rig.store.row()['restore_pause'] is False


@pytest.mark.asyncio
async def test_resume_forgets_a_pause_that_was_not_saved(rig):
    await download_service.set_queue_paused(True)
    await rig.focus.turn_on()
    rig.store.fail_pause = True
    await rig.focus.turn_off('admin')
    await queue_routes.resume_queue()
    assert rig.store.row()['restore_pause'] is False
    rig.restart()
    assert not queue_pause.blocked


# ── Routes ──────────────────────────────────────────────────────────────


def test_focus_route_is_admin_only():
    assert rule_for('POST', '/api/maintenance/focus') == ADMIN


@pytest.fixture
def client(rig):
    app = FastAPI()
    app.include_router(maintenance_routes.router)
    app.include_router(queue_routes.router)
    app.dependency_overrides[admin_user] = lambda: None
    app.dependency_overrides[deps.library_only_guard] = lambda: None
    return TestClient(app)


def test_focus_route_switches_it(rig, client):
    response = client.post('/api/maintenance/focus', json={'on': True})
    assert response.status_code == 200
    assert response.json() == rig.focus.view()
    assert queue_pause.focused
    response = client.post('/api/maintenance/focus', json={'on': False})
    assert response.json()['on'] is False
    assert not queue_pause.blocked


def test_focus_route_answers_500_when_it_cannot_be_saved(rig, client):
    rig.store.fail_focus = True
    response = client.post('/api/maintenance/focus', json={'on': True})
    assert response.status_code == 500
    assert response.json() == {'detail': 'Could not save Focus mode'}
    assert not queue_pause.focused


def test_focus_cannot_be_turned_on_without_the_coordinator(
    rig, client, monkeypatch
):
    monkeypatch.setattr(coordinator_module, 'coordinator', None)
    response = client.post('/api/maintenance/focus', json={'on': True})
    assert response.status_code == 503
    assert not queue_pause.focused
    response = client.post('/api/maintenance/focus', json={'on': False})
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_the_loop_ticks_focus_even_when_a_tick_fails(rig, monkeypatch):
    ticks = []

    def broken():
        raise RuntimeError('no')

    rig.coord.tick = broken

    async def tick(coord):
        ticks.append(coord)
        if len(ticks) == 1:
            raise RuntimeError('no')

    monkeypatch.setattr(rig.focus, 'tick', tick)
    monkeypatch.setattr(maintenance_routes, 'LOOP_SECONDS', 0)
    monkeypatch.setattr(maintenance_routes, 'refresh_song_count', lambda: None)
    loop = asyncio.create_task(maintenance_routes.maintenance_loop())
    try:
        async with asyncio.timeout(5):
            while len(ticks) < 2:
                await asyncio.sleep(0)
    finally:
        loop.cancel()
        maintenance_routes.gate.set_loop(None)
    assert ticks[0] is rig.coord
