from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from starlette.requests import Request

from downtify.downloads.queue import QueuePause, queue_pause
from downtify.monitor import core as monitor
from downtify.player import podcasts
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.upgrade import runner as library_upgrade
from downtify.web import app as web_app
from downtify.web import deps
from downtify.web.routes import queue as queue_routes


@pytest.fixture(autouse=True)
def unpause():
    queue_pause.resume()
    queue_pause.focus_off()
    yield
    queue_pause.resume()
    queue_pause.focus_off()


@pytest.mark.asyncio
async def test_global_pause_uses_upgrade_native_pause_and_reports_draining(
    monkeypatch,
):
    runner = Mock()
    runner.busy.return_value = True
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'pending_downloads', None)

    async def broadcast():
        pass

    monkeypatch.setattr(download_service, '_broadcast_queue_state', broadcast)
    status = await download_service.set_queue_paused(True)
    runner.pause.assert_called_once()
    assert status['state'] == 'pausing'
    assert status['active'] == 1
    runner.busy.return_value = False
    assert download_service.global_queue_status()['state'] == 'paused'
    await download_service.set_queue_paused(False)
    runner.resume.assert_not_called()


def test_upgrade_cannot_start_during_global_pause():
    queue_pause.pause()
    runner = object.__new__(library_upgrade.LibraryUpgradeRunner)
    with pytest.raises(RuntimeError, match='global queue'):
        runner.start(('audio',))


def test_running_upgrade_is_preserved_paused_after_restart():
    queue_pause.pause()
    runner = object.__new__(library_upgrade.LibraryUpgradeRunner)
    runner.db = Mock()
    runner.db.latest_run.return_value = {
        'id': 7,
        'state': library_upgrade.STATE_RUNNING,
    }
    runner.resume_after_restart()
    runner.db.requeue_running.assert_called_once_with(7)
    runner.db.set_state.assert_called_once_with(
        7, library_upgrade.STATE_PAUSED
    )


@pytest.mark.asyncio
async def test_running_context_cannot_start_a_download_after_pause():
    pause = QueuePause()
    pause.pause()
    entered = asyncio.Event()

    async def download():
        async with pause.running():
            entered.set()

    task = asyncio.create_task(download())
    try:
        await asyncio.sleep(0)
        assert not entered.is_set()
        assert pause.active == 0
        pause.resume()
        await asyncio.wait_for(task, 1)
        assert entered.is_set()
        assert pause.active == 0
    finally:
        pause.resume()
        task.cancel()


@pytest.mark.asyncio
async def test_paused_monitor_sweep_does_not_read_or_check_watches(
    monkeypatch,
):
    read = asyncio.Event()

    async def fake_to_thread(*args, **kwargs):
        read.set()
        return []

    monkeypatch.setattr(monitor.asyncio, 'to_thread', fake_to_thread)
    queue_pause.pause()
    task = asyncio.create_task(
        monitor.monitor_loop(
            SimpleNamespace(list_playlists=Mock()),
            lambda: None,
            Mock(),
            asyncio.get_running_loop(),
        )
    )
    try:
        await asyncio.sleep(0)
        assert not read.is_set()
        queue_pause.resume()
        await asyncio.wait_for(read.wait(), 1)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


def test_queue_state_advertises_global_scope_and_separate_admin_permission(
    monkeypatch,
):
    request = Request({'type': 'http', 'headers': []})
    monkeypatch.setattr(deps, 'request_is_admin', lambda _: False)
    status = queue_routes.get_queue_state(request)
    assert status['global_pause_supported']
    assert not status['can_control']
    queue_pause.pause()
    assert queue_routes.get_queue_state(request)['monitors_paused']
    monkeypatch.setattr(deps, 'request_is_admin', lambda _: True)
    assert queue_routes.get_queue_state(request)['can_control']


def test_paused_podcast_sync_does_not_fetch_a_feed(monkeypatch, tmp_path):
    fetch = Mock()
    monkeypatch.setattr(podcasts, 'fetch_feed', fetch)
    assert (
        podcasts.sync_show(
            Mock(),
            {'feed_url': 'https://example.test/feed'},
            tmp_path,
            should_continue=lambda: False,
        )
        == 0
    )
    fetch.assert_not_called()


def test_podcast_pause_finishes_current_episode_without_starting_next(
    monkeypatch, tmp_path
):
    feed = SimpleNamespace(
        episodes=[], description='', author='', artwork_url=''
    )
    monkeypatch.setattr(podcasts, 'fetch_feed', lambda _: feed)
    rows = [
        {
            key: ''
            for key in (
                'guid',
                'title',
                'description',
                'published_at',
                'duration_seconds',
                'season_number',
                'episode_number',
                'enclosure_url',
                'enclosure_type',
            )
        }
        for _ in range(2)
    ]
    for i, row in enumerate(rows):
        row['id'] = i + 1
    monkeypatch.setattr(podcasts, 'episode_plan', lambda *args: (rows, []))
    monkeypatch.setattr(podcasts, 'best_cover_bytes', lambda _: None)
    monkeypatch.setattr(podcasts, 'EpisodeInfo', lambda **kwargs: object())
    allowed = [True]

    def download(*args, **kwargs):
        allowed[0] = False
        return 'podcasts/episode.mp3'

    download = Mock(side_effect=download)
    monkeypatch.setattr(podcasts, 'download_episode', download)
    store = Mock()
    show = {
        'id': 1,
        'feed_url': 'https://example.test/feed',
        'name': 'Test',
        'description': '',
        'author': '',
        'artwork_url': '',
        'folder_name': 'Test',
    }
    assert (
        podcasts.sync_show(
            store,
            show,
            tmp_path,
            should_continue=lambda: allowed[0],
        )
        == 1
    )
    download.assert_called_once()
    store.mark_downloaded.assert_called_once_with(1, 'podcasts/episode.mp3')


def test_admin_device_is_not_advertised_as_web_control(monkeypatch):
    request = Request({
        'type': 'http',
        'headers': [],
        'state': {'principal': SimpleNamespace(kind='device')},
    })
    monkeypatch.setattr(deps, 'request_is_admin', lambda request: True)
    assert not queue_routes.get_queue_state(request)['can_control']


# ── Focus: normal downloads wait, maintenance goes on ───────────────────


async def _waits(wait) -> asyncio.Task:
    """A task for *wait*, checked to still be waiting after 50 ms."""

    task = asyncio.create_task(wait)
    await asyncio.sleep(0.05)
    assert not task.done()
    return task


@pytest.mark.asyncio
async def test_focus_holds_normal_but_not_maintenance():
    pause = QueuePause()
    pause.focus_on()
    waiting = await _waits(pause.wait())
    await asyncio.wait_for(pause.wait(maintenance=True), 1)
    async with pause.running(maintenance=True):
        pass
    pause.focus_off()
    await asyncio.wait_for(waiting, 1)


@pytest.mark.asyncio
async def test_a_pause_still_holds_maintenance():
    pause = QueuePause()
    pause.pause()
    waiting = await _waits(pause.wait(maintenance=True))
    # Focus coming and going changes nothing for it.
    pause.focus_on()
    pause.focus_off()
    await asyncio.sleep(0.05)
    assert not waiting.done()
    pause.resume()
    await asyncio.wait_for(waiting, 1)


@pytest.mark.asyncio
async def test_resume_during_focus_keeps_downloads_waiting():
    pause = QueuePause()
    pause.pause()
    pause.focus_on()
    normal = await _waits(pause.wait())
    maintenance = await _waits(pause.wait(maintenance=True))
    pause.resume()
    await asyncio.wait_for(maintenance, 1)
    await asyncio.sleep(0.05)
    assert not normal.done()
    assert pause.paused is False
    assert pause.blocked is True
    pause.focus_off()
    await asyncio.wait_for(normal, 1)


@pytest.mark.asyncio
async def test_focus_end_keeps_the_pause():
    pause = QueuePause()
    pause.pause()
    pause.focus_on()
    waiting = await _waits(pause.wait())
    pause.focus_off()
    await asyncio.sleep(0.05)
    assert not waiting.done()
    assert pause.paused is True
    pause.resume()
    await asyncio.wait_for(waiting, 1)


@pytest.mark.asyncio
async def test_wait_focus_ignores_the_ordinary_pause():
    pause = QueuePause()
    pause.pause()
    await asyncio.wait_for(pause.wait_focus(), 1)
    pause.focus_on()
    waiting = await _waits(pause.wait_focus())
    pause.focus_off()
    await asyncio.wait_for(waiting, 1)


@pytest.mark.asyncio
async def test_status_counts_only_normal_downloads_in_focus():
    pause = QueuePause()
    drained = []

    async def on_drained():
        drained.append(pause.status())

    pause.on_drained = on_drained
    async with pause.running(maintenance=True):
        async with pause.running():
            assert pause.status() == {
                'paused': False,
                'focus': False,
                'holds': [],
                'user_paused': False,
                'state': 'running',
                'active': 2,
                'memory': 'normal',
            }
            pause.focus_on()
            assert pause.status() == {
                'paused': True,
                'focus': True,
                'holds': [],
                'user_paused': False,
                'state': 'pausing',
                'active': 1,
                'memory': 'normal',
            }
            # Really paused, both must end first.
            pause.pause()
            assert pause.status()['active'] == 2
            pause.resume()
        # The last normal download ended: announced, once.
        assert [(s['state'], s['active']) for s in drained] == [('paused', 0)]
        pause.pause()
        assert pause.status()['state'] == 'pausing'
        pause.resume()
    assert len(drained) == 1


@pytest.mark.asyncio
async def test_a_pause_is_announced_when_the_last_maintenance_one_ends():
    pause = QueuePause()
    drained = []

    async def on_drained():
        drained.append(pause.state)

    pause.on_drained = on_drained
    pause.pause()
    pause.resume()
    async with pause.running(maintenance=True):
        pause.pause()
    assert drained == ['paused']


@pytest.mark.asyncio
async def test_flags_flipped_from_a_thread_never_lose_a_waiter():
    """A flag released just as a coroutine registers its waiter must
    still wake it."""

    pause = QueuePause()
    stop = threading.Event()

    def flip():
        while not stop.is_set():
            pause.focus_on()
            pause.focus_off()
            pause.pause()
            pause.resume()

    async def work(maintenance):
        for _ in range(300):
            async with pause.running(maintenance=maintenance):
                await asyncio.sleep(0)

    thread = threading.Thread(target=flip)
    thread.start()
    tasks = [asyncio.create_task(work(bool(n % 2))) for n in range(8)]
    try:
        # The flipping ends with both flags released: all must finish.
        await asyncio.sleep(0.3)
        stop.set()
        await asyncio.to_thread(thread.join)
        await asyncio.wait_for(asyncio.gather(*tasks), 20)
    finally:
        stop.set()
        thread.join()
        for task in tasks:
            task.cancel()
    assert pause.active == 0


@pytest.mark.asyncio
async def test_a_release_while_a_waiter_registers_is_not_missed():
    """The exact gap: the flag is released after the coroutine saw it
    set and before its waiter is on the list."""

    pause = QueuePause()
    pause.focus_on()
    loop = asyncio.get_running_loop()
    create = loop.create_future
    released = []

    def create_future():
        if not released:
            released.append(threading.Thread(target=pause.focus_off))
            released[0].start()
            # Long enough for an unguarded release to slip through.
            released[0].join(0.1)
        return create()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(loop, 'create_future', create_future)
        waiting = asyncio.create_task(pause.wait())
        await asyncio.sleep(0)
    await asyncio.wait_for(waiting, 1)
    assert released


def test_upgrade_is_not_counted_as_active_in_focus(monkeypatch):
    runner = Mock()
    runner.busy.return_value = True
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    queue_pause.focus_on()
    status = download_service.global_queue_status()
    assert (status['state'], status['active']) == ('paused', 0)
    queue_pause.pause()
    status = download_service.global_queue_status()
    assert (status['state'], status['active']) == ('pausing', 1)


def test_waiting_songs_hold_the_library_refresh_only_while_they_may_start(
    monkeypatch,
):
    """Held songs may wait for hours: the library list is read anyway."""

    jobs = {'a': {'status': 'queued'}}
    monkeypatch.setattr(app_state.state, 'download_jobs', jobs)
    assert web_app._downloads_using_disk()
    for hold, release in (
        (queue_pause.focus_on, queue_pause.focus_off),
        (queue_pause.pause, queue_pause.resume),
    ):
        hold()
        assert not web_app._downloads_using_disk()
        jobs['b'] = {'status': 'downloading'}
        assert web_app._downloads_using_disk()
        del jobs['b']
        release()
    assert web_app._downloads_using_disk()


def test_queue_state_says_focus_holds_the_monitors(monkeypatch):
    request = Request({'type': 'http', 'headers': []})
    monkeypatch.setattr(deps, 'request_is_admin', lambda _: True)
    assert queue_routes.get_queue_state(request)['focus'] is False
    queue_pause.focus_on()
    status = queue_routes.get_queue_state(request)
    assert status['focus']
    assert status['paused']
    assert status['monitors_paused']


@pytest.mark.asyncio
async def test_reconcile_loop_waits_for_a_pause_but_not_for_focus():
    asked = asyncio.Event()

    def get_downloader():
        asked.set()

    queue_pause.pause()
    queue_pause.focus_on()
    task = asyncio.create_task(monitor.reconcile_loop(Mock(), get_downloader))
    try:
        await asyncio.sleep(0.05)
        assert not asked.is_set()
        queue_pause.resume()
        await asyncio.wait_for(asked.wait(), 1)
    finally:
        task.cancel()


@pytest.mark.asyncio
async def test_podcast_sync_stops_after_its_episode_in_focus(monkeypatch):
    seen = []

    def sync_show(*_args, should_continue, **_kwargs):
        seen.append(should_continue())
        queue_pause.focus_on()
        seen.append(should_continue())
        return 0

    monkeypatch.setattr(monitor, 'sync_show', sync_show)
    await monitor.check_podcast_watch(
        Mock(), Mock(), Mock(), Mock(), Mock(), asyncio.get_running_loop()
    )
    assert seen == [True, False]
