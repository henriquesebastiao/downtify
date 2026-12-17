"""Pausing and resuming the download queue, and keeping it across
restarts (``downtify/downloads/queue.py`` and its use in ``api.py``)."""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from starlette.requests import Request

from downtify.auth.core import ADMIN, CLIENT, ROLE_ADMIN, Principal, classify
from downtify.downloads import queue as queue_module
from downtify.downloads.queue import (
    STATE_PAUSED,
    STATE_PAUSING,
    STATE_RUNNING,
    PendingDownload,
    PendingDownloads,
    QueuePause,
    queue_pause,
)
from downtify.monitor import core as monitor
from downtify.services import batches, playlist_sync
from downtify.services import downloads as download_service
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.web.routes import downloads as downloads_routes
from downtify.web.routes import library_tools as library_tools_routes
from downtify.web.routes import low_bitrate as low_bitrate_routes
from downtify.web.routes import queue as queue_routes


class _Downloader:
    """Blocks in ``download`` until the test lets it finish."""

    def __init__(self) -> None:
        self.started: list[str] = []
        self.release = threading.Event()
        self.overwrite_existing_files = True

    def download(self, song, progress, subdir=None):
        self.started.append(song['song_id'])
        self.release.wait(5)


@pytest.fixture
def queue(monkeypatch, tmp_path):
    """A clean queue, a fake downloader and a saved-queue store."""

    downloader = _Downloader()
    connections = MagicMock()
    connections.broadcast = AsyncMock()
    connections.broadcast_job = AsyncMock()
    store = PendingDownloads(tmp_path / 'library.db')
    monkeypatch.setattr(app_state.state, 'downloader', downloader)
    monkeypatch.setattr(app_state.state, 'connections', connections)
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)
    monkeypatch.setattr(app_state.state, 'loop', None)
    monkeypatch.setattr(app_state.state, 'pending_downloads', store)
    monkeypatch.setattr(
        app_state.state, 'settings', dict(app_settings.DEFAULT_SETTINGS)
    )
    app_state.state.download_jobs.clear()
    queue_pause.resume()
    queue_pause.focus_off()
    yield downloader, connections, store
    downloader.release.set()
    queue_pause.resume()
    queue_pause.focus_off()
    app_state.state.download_jobs.clear()


def _song(song_id: str) -> dict[str, Any]:
    return {'song_id': song_id, 'name': song_id, 'artists': ['Artist']}


async def _until(check, timeout: float = 5.0) -> None:
    async def _poll() -> None:
        while not check():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(_poll(), timeout)


def _admin_request() -> Request:
    principal = Principal('session', 'admin', '', 1, 'admin', ROLE_ADMIN)
    return Request({
        'type': 'http',
        'headers': [],
        'state': {'principal': principal},
    })


def _states(connections: MagicMock) -> list[str]:
    return [
        call.args[0]['state']
        for call in connections.broadcast.call_args_list
        if call.args and call.args[0].get('type') == 'queue_state'
    ]


# ── the switch ──────────────────────────────────────────────────────────


def test_wait_returns_at_once_while_running():
    pause = QueuePause()

    asyncio.run(asyncio.wait_for(pause.wait(), 1))

    assert pause.state == STATE_RUNNING


def test_wait_holds_until_resumed():
    pause = QueuePause()
    pause.pause()

    async def scenario() -> bool:
        waiter = asyncio.create_task(pause.wait())
        await asyncio.sleep(0.05)
        held = not waiter.done()
        pause.resume()
        await asyncio.wait_for(waiter, 1)
        return held

    assert asyncio.run(scenario()) is True


def test_state_drains_from_pausing_to_paused():
    pause = QueuePause()
    drained = AsyncMock()
    pause.on_drained = drained

    async def scenario() -> list[str]:
        seen = []
        async with pause.running():
            pause.pause()
            seen.append(pause.state)
        seen.append(pause.state)
        return seen

    assert asyncio.run(scenario()) == [STATE_PAUSING, STATE_PAUSED]
    drained.assert_awaited_once()
    assert pause.status() == {
        'paused': True,
        'focus': False,
        'holds': [],
        'user_paused': True,
        'state': STATE_PAUSED,
        'active': 0,
        'memory': 'normal',
    }


def test_running_queue_never_announces_a_drain():
    pause = QueuePause()
    drained = AsyncMock()
    pause.on_drained = drained

    async def scenario() -> None:
        async with pause.running():
            pass

    asyncio.run(scenario())

    drained.assert_not_awaited()


def test_resume_spaces_starts_and_defers_background_work(monkeypatch):
    pause = QueuePause()
    now = 100.0
    waits = []

    async def advance(seconds):
        nonlocal now
        waits.append(seconds)
        now += seconds

    monkeypatch.setattr(queue_module, 'monotonic', lambda: now)
    monkeypatch.setattr(asyncio, 'sleep', advance)

    async def scenario():
        pause.pause()
        pause.resume(slots=3)
        await pause.wait_for_start()
        assert not waits
        pause.resume(slots=3)  # A duplicate request cannot bypass the ramp.
        await pause.wait_for_start()
        await pause.wait_for_start()
        assert waits == [1, 1]
        await pause.wait(after_resume=monitor._WATCH_RESUME_DELAY)
        assert now == 108
        await pause.wait_for_start()
        await pause.wait_for_start()
        assert now == 108
        await pause.wait(after_resume=monitor._RECONCILE_RESUME_DELAY)
        assert now == 115
        pause.pause()
        pause.resume(slots=30)
        for _ in range(30):
            await pause.wait_for_start()
        assert now == 144

    asyncio.run(scenario())


def test_ramp_queues_a_single_timer_and_starts_in_order(monkeypatch):
    pause = QueuePause()
    now = 100.0
    timers = []
    started = []
    yield_once = asyncio.sleep

    async def sleep(seconds):
        nonlocal now
        timers.append(seconds)
        await yield_once(0)
        now += seconds

    async def start(index):
        await pause.wait_for_start()
        started.append(index)

    async def scenario():
        pause.pause()
        pause.resume(slots=5)
        await asyncio.gather(*(start(i) for i in range(5)))

    monkeypatch.setattr(queue_module, 'monotonic', lambda: now)
    monkeypatch.setattr(asyncio, 'sleep', sleep)
    asyncio.run(scenario())
    assert started == list(range(5))
    assert timers == [1] * 4


def test_pause_again_during_stagger_rechecks_job(queue, monkeypatch):
    sleeping = asyncio.Event()

    async def pause_again(_seconds):
        queue_pause.pause()
        sleeping.set()

    async def scenario():
        song = _song('waiting')
        sid = download_service.register_job(song)
        job = app_state.state.download_jobs[sid]
        queue_pause.pause()
        queue_pause.resume(slots=3)
        await queue_pause.wait_for_start()
        monkeypatch.setattr(asyncio, 'sleep', pause_again)
        task = asyncio.create_task(download_service.queue_turn(sid, job, song))
        await asyncio.wait_for(sleeping.wait(), 1)
        assert not task.done()
        queue_routes.remove_queue_item(_admin_request(), song_id=sid)
        queue_pause.resume(slots=3)
        assert not await asyncio.wait_for(task, 1)

    asyncio.run(scenario())


# ── the saved queue ─────────────────────────────────────────────────────


def test_saved_rows_keep_queue_order_and_merge_waiters(tmp_path: Path):
    store = PendingDownloads(tmp_path / 'library.db')

    store.add([
        PendingDownload('a', _song('a'), {'playlist_name': 'Mix'}, [1]),
        PendingDownload('b', _song('b'), {}, [2]),
    ])
    # Asked for again by someone else: same place, same options.
    store.add([PendingDownload('a', _song('a'), {'playlist_name': 'X'}, [3])])

    rows = store.rows()
    assert [row.song_id for row in rows] == ['a', 'b']
    assert rows[0].options == {'playlist_name': 'Mix'}
    assert rows[0].user_ids == [1, 3]
    assert rows[0].song == _song('a')


def test_forgotten_and_cleared_rows_are_gone(tmp_path: Path):
    store = PendingDownloads(tmp_path / 'library.db')
    store.add([PendingDownload(sid, _song(sid)) for sid in 'abc'])

    store.forget(['b'])
    assert [row.song_id for row in store.rows()] == ['a', 'c']

    store.clear()
    assert store.rows() == []


def test_pause_switch_is_saved(tmp_path: Path):
    db = tmp_path / 'library.db'
    assert PendingDownloads(db).paused() is False

    PendingDownloads(db).set_paused(True)
    assert PendingDownloads(db).paused() is True

    PendingDownloads(db).set_paused(False)
    assert PendingDownloads(db).paused() is False


# ── downloads under a paused queue ──────────────────────────────────────


def test_paused_queue_starts_nothing_until_resumed(queue):
    downloader, connections, store = queue

    async def scenario() -> None:
        await queue_routes.pause_queue()
        song_id = download_service.register_job(
            _song('s1'), status='downloading'
        )
        task = asyncio.create_task(
            download_service.run_download(_song('s1'), song_id)
        )
        await _until(lambda: bool(store.rows()))
        await asyncio.sleep(0.05)

        assert downloader.started == []
        # A single download registers as downloading; paused, it waits.
        assert app_state.state.download_jobs[song_id]['status'] == 'queued'

        downloader.release.set()
        await queue_routes.resume_queue()
        await asyncio.wait_for(task, 5)

    asyncio.run(scenario())

    assert downloader.started == ['s1']
    assert app_state.state.download_jobs['s1']['status'] == 'done'
    assert store.rows() == []
    assert _states(connections) == [STATE_PAUSED, STATE_RUNNING]


def test_running_download_finishes_then_queue_reads_paused(queue):
    downloader, connections, _store = queue

    async def scenario() -> list[str]:
        song_id = download_service.register_job(_song('s1'), status='queued')
        task = asyncio.create_task(
            download_service.run_download(_song('s1'), song_id)
        )
        await _until(lambda: downloader.started == ['s1'])

        pausing = await queue_routes.pause_queue()
        downloader.release.set()
        await asyncio.wait_for(task, 5)
        return [pausing['state'], queue_pause.status()['state']]

    assert asyncio.run(scenario()) == [STATE_PAUSING, STATE_PAUSED]
    assert app_state.state.download_jobs['s1']['status'] == 'done'
    # Pausing, then the frame the last finished download sends.
    assert _states(connections) == [STATE_PAUSING, STATE_PAUSED]


def test_focus_holds_a_queued_download(queue):
    downloader, _connections, _store = queue

    async def scenario() -> None:
        queue_pause.focus_on()
        song_id = download_service.register_job(_song('s1'))
        task = asyncio.create_task(
            download_service.run_download(_song('s1'), song_id)
        )
        await asyncio.sleep(0.05)
        assert downloader.started == []
        assert app_state.state.download_jobs[song_id]['status'] == 'queued'
        downloader.release.set()
        queue_pause.focus_off()
        await asyncio.wait_for(task, 5)

    asyncio.run(scenario())

    assert downloader.started == ['s1']


def test_queue_turn_of_a_maintenance_download(queue):
    """Focus lets it through as it is; an ordinary pause holds it."""

    async def scenario() -> None:
        song_id = download_service.register_job(_song('s1'))
        job = app_state.state.download_jobs[song_id]
        job['status'] = 'downloading'
        queue_pause.focus_on()
        assert await asyncio.wait_for(
            download_service.queue_turn(
                song_id, job, _song('s1'), maintenance=True
            ),
            1,
        )
        assert job['status'] == 'downloading'
        queue_pause.pause()
        held = asyncio.create_task(
            download_service.queue_turn(
                song_id, job, _song('s1'), maintenance=True
            )
        )
        await asyncio.sleep(0.05)
        assert not held.done()
        assert job['status'] == 'queued'
        queue_pause.resume()
        assert await asyncio.wait_for(held, 1)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    'kind', ['low_bitrate', 'audio_replace'], ids=lambda kind: kind
)
def test_maintenance_downloads_run_in_focus(queue, monkeypatch, kind):
    """A Low-bitrate Replace and Replace audio go on in Focus, and are
    counted apart from the normal downloads."""

    seen: list[dict[str, Any]] = []

    def fetch(*_args, **_kwargs):
        seen.append(queue_pause.status())
        queue_pause.pause()
        seen.append(queue_pause.status())
        queue_pause.resume()
        raise RuntimeError('seen enough')

    async def scenario() -> None:
        queue_pause.focus_on()
        song_id = download_service.register_job(_song('s1'))
        if kind == 'low_bitrate':
            monkeypatch.setattr(app_state, 'library_context', lambda: None)
            monkeypatch.setattr(
                low_bitrate_routes, 'resolve_library_file', fetch
            )
            monkeypatch.setitem(low_bitrate_routes._replacements, 'a.mp3', {})
            run = low_bitrate_routes._run(
                song_id, _song('s1'), 'a.mp3', {}, {}, 0
            )
        else:
            monkeypatch.setattr(
                library_tools_routes.audio_replace, 'replace_audio', fetch
            )
            run = library_tools_routes._run_replacement(
                song_id, _song('s1'), 'a.mp3', Path('a.mp3'), 'video'
            )
        await asyncio.wait_for(run, 5)

    asyncio.run(scenario())

    assert [(s['state'], s['active']) for s in seen] == [
        (STATE_PAUSED, 0),
        (STATE_PAUSING, 1),
    ]


def test_job_removed_while_paused_never_starts(queue):
    downloader, _connections, store = queue

    async def scenario():
        await queue_routes.pause_queue()
        song_id = download_service.register_job(_song('s1'), status='queued')
        task = asyncio.create_task(
            download_service.run_download(_song('s1'), song_id)
        )
        await _until(lambda: bool(store.rows()))

        queue_routes.remove_queue_item(_admin_request(), song_id='s1')
        assert store.rows() == []

        await queue_routes.resume_queue()
        return await asyncio.wait_for(task, 5)

    assert asyncio.run(scenario()) is None
    assert downloader.started == []


def test_clearing_completed_during_delay_forgets_saved_row(queue, monkeypatch):
    downloader, _, store = queue
    downloader.release.set()

    async def clear_during_delay(_seconds):
        assert queue_routes.clear_completed_queue(_admin_request()) == {
            'removed': 1
        }

    song = _song('finished')
    sid = download_service.register_job(song)
    monkeypatch.setattr(asyncio, 'sleep', clear_during_delay)
    asyncio.run(download_service.run_download(song, sid, delay_seconds=1))
    assert not store.rows()


def test_shutdown_keeps_the_saved_job(queue):
    _downloader, _connections, store = queue

    async def scenario() -> None:
        await queue_routes.pause_queue()
        song_id = download_service.register_job(_song('s1'), status='queued')
        task = asyncio.create_task(
            download_service.run_download(_song('s1'), song_id)
        )
        await _until(lambda: bool(store.rows()))
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert [row.song_id for row in store.rows()] == ['s1']
    assert store.paused() is True


def test_clearing_the_queue_forgets_saved_jobs(queue):
    _downloader, _connections, store = queue
    store.add([PendingDownload(sid, _song(sid)) for sid in ('a', 'b')])
    for sid in ('a', 'b'):
        download_service.register_job(_song(sid), status='queued')

    queue_routes.clear_queue(_admin_request())

    assert store.rows() == []


# ── after a restart ─────────────────────────────────────────────────────


def test_restored_playlists_share_workers_and_refresh_once(queue, monkeypatch):
    _, _, store = queue
    store.set_paused(True)
    store.add([
        PendingDownload(str(i), _song(str(i)), {'playlist_name': str(i % 20)})
        for i in range(100)
    ])
    seen = []
    release = asyncio.Event()
    refresh = AsyncMock()

    async def run(_song, sid, **_options):
        seen.append(sid)
        await release.wait()
        if int(sid) % 20 == 1:
            raise RuntimeError('unavailable')
        return sid

    monkeypatch.setattr(download_service, 'run_download', run)
    monkeypatch.setattr(
        playlist_sync, 'schedule_playlist_refresh_after_download', refresh
    )
    monkeypatch.setitem(app_state.state.settings, 'max_parallel_downloads', 2)

    async def scenario():
        before = asyncio.all_tasks()
        assert await download_service.restore_download_queue() == 100
        await asyncio.sleep(0)
        assert not seen
        assert len(asyncio.all_tasks() - before) <= 3
        queue_pause.resume()
        await _until(lambda: len(seen) >= 2)
        assert seen == ['0', '1']
        assert len(asyncio.all_tasks() - before) <= 3
        queue_routes.remove_queue_item(_admin_request(), song_id='70')
        download_service.register_job(_song('70'))
        release.set()
        await asyncio.wait_for(
            asyncio.gather(*(asyncio.all_tasks() - before)), 5
        )
        assert seen == [str(i) for i in range(100) if i != 70]
        assert refresh.await_count == 19
        assert {
            next(iter(call.args[0])) for call in refresh.await_args_list
        } == {str(i) for i in range(20) if i != 1}

    asyncio.run(scenario())


def test_large_batch_saves_all_but_only_starts_available_workers(
    queue, monkeypatch
):
    downloader, _, store = queue
    songs = [_song(str(i)) for i in range(40)]
    ids = [download_service.register_job(song) for song in songs]
    monkeypatch.setitem(app_state.state.settings, 'max_parallel_downloads', 2)
    monkeypatch.setattr(
        app_state.state, 'download_semaphore', asyncio.Semaphore(2)
    )

    async def scenario():
        queue_pause.pause()
        before = asyncio.all_tasks()
        batch = asyncio.create_task(
            batches.process_batch(songs, ids, '', False)
        )
        await _until(lambda: len(store.rows()) == len(ids))
        assert not downloader.started
        queue_pause.resume()
        await _until(lambda: len(downloader.started) == 2)
        assert len(asyncio.all_tasks() - before) <= 3
        queue_routes.remove_queue_item(_admin_request(), song_id='30')
        downloader.release.set()
        await asyncio.wait_for(batch, 5)
        assert sorted(downloader.started) == sorted(set(ids) - {'30'})
        assert not store.rows()

    asyncio.run(scenario())


def test_restart_restores_the_paused_queue(queue, monkeypatch):
    downloader, _connections, store = queue
    queue_pause.resume()
    store.set_paused(True)
    store.add([
        PendingDownload(
            's1',
            _song('s1'),
            {'subdir': 'Mix', 'track_order': 4, 'playlist_name': 'Mix'},
            [7],
        )
    ])
    seen: dict[str, Any] = {}
    real_run = download_service.run_download

    async def spy(song, song_id, **kwargs):
        seen.update(kwargs)
        return await real_run(song, song_id, **kwargs)

    monkeypatch.setattr(download_service, 'run_download', spy)
    monkeypatch.setattr(
        playlist_sync, 'schedule_playlist_refresh_after_download', AsyncMock()
    )

    async def scenario() -> int:
        restored = await download_service.restore_download_queue()
        await asyncio.sleep(0.05)
        assert queue_pause.state == STATE_PAUSED
        assert downloader.started == []
        assert app_state.state.download_jobs['s1']['status'] == 'queued'
        assert app_state.state.download_jobs['s1']['user_ids'] == {7}

        downloader.release.set()
        await queue_routes.resume_queue()
        await _until(lambda: not store.rows())
        return restored

    assert asyncio.run(scenario()) == 1
    assert downloader.started == ['s1']
    assert seen['subdir'] == 'Mix'
    assert seen['track_order'] == 4
    assert seen['playlist_name'] == 'Mix'
    assert seen['user_id'] == 7
    # A playlist's rows refresh it once at the end, as a batch does.
    assert seen['refresh_playlists'] is False


def test_library_only_mode_keeps_saved_jobs_for_later(queue, monkeypatch):
    downloader, _connections, store = queue
    store.add([PendingDownload('s1', _song('s1'))])
    monkeypatch.setitem(app_state.state.settings, 'library_only', True)

    assert asyncio.run(download_service.restore_download_queue()) == 0
    assert [row.song_id for row in store.rows()] == ['s1']
    assert app_state.state.download_jobs == {}
    assert downloader.started == []


# ── failed jobs across restarts (issue #678) ────────────────────────────


class _FailingDownloader(_Downloader):
    def download(self, song, progress, subdir=None):
        self.started.append(song['song_id'])
        raise RuntimeError('no audio here')


def test_failed_rows_round_trip_and_merge_waiters(tmp_path: Path):
    store = PendingDownloads(tmp_path / 'library.db')
    store.save_failed(
        PendingDownload('a', _song('a'), {'subdir': 'x'}, [1]), 'boom'
    )
    store.save_failed(PendingDownload('b', _song('b')), 'nope')
    store.save_failed(PendingDownload('a', _song('a'), {}, [2]), 'again')

    rows = store.failed_rows()

    # A job failing again moves to the end, with both waiters.
    assert [row.song_id for row in rows] == ['b', 'a']
    assert rows[1].message == 'again'
    assert rows[1].user_ids == [1, 2]
    assert rows[1].song == _song('a')
    # Failures are kept apart from the jobs still to run.
    assert store.rows() == []

    store.forget_failed(['b'])
    assert [row.song_id for row in store.failed_rows()] == ['a']
    store.clear_failed()
    assert store.failed_rows() == []


def test_failed_rows_are_capped(tmp_path: Path, monkeypatch):
    monkeypatch.setattr('downtify.downloads.queue.FAILED_LIMIT', 2)
    store = PendingDownloads(tmp_path / 'library.db')
    for sid in ('a', 'b', 'c'):
        store.save_failed(PendingDownload(sid, _song(sid)), 'x')
    assert [row.song_id for row in store.failed_rows()] == ['b', 'c']


def test_a_failed_download_is_saved_with_why(queue, monkeypatch):
    _downloader, _connections, store = queue
    monkeypatch.setattr(app_state.state, 'downloader', _FailingDownloader())
    song_id = download_service.register_job(
        _song('s1'), status='queued', user_id=4
    )

    with pytest.raises(RuntimeError):
        asyncio.run(
            download_service.run_download(
                _song('s1'), song_id, user_id=4, playlist_name='Mix'
            )
        )

    assert store.rows() == []
    [failed] = store.failed_rows()
    assert failed.song_id == 's1'
    assert failed.user_ids == [4]
    assert failed.options['playlist_name'] == 'Mix'
    assert 'no audio here' in failed.message


def test_restart_brings_failed_jobs_back_without_running_them(queue):
    downloader, _connections, store = queue
    store.save_failed(
        PendingDownload('f1', _song('f1'), {}, [3, 5]), 'Error: x'
    )

    assert asyncio.run(download_service.restore_download_queue()) == 0
    job = app_state.state.download_jobs['f1']
    assert job['status'] == 'error'
    assert job['message'] == 'Error: x'
    assert job['user_ids'] == {3, 5}
    assert downloader.started == []
    # The internal mark never reaches the queue's readers.
    [row] = queue_routes.get_queue(_admin_request())
    assert 'saved_failed' not in row


def test_retrying_a_restored_failure_forgets_it(queue):
    downloader, _connections, store = queue
    store.save_failed(PendingDownload('f1', _song('f1')), 'Error: x')
    asyncio.run(download_service.restore_download_queue())
    downloader.release.set()

    song_id = download_service.register_job(_song('f1'), status='queued')
    asyncio.run(download_service.run_download(_song('f1'), song_id))

    assert downloader.started == ['f1']
    assert store.failed_rows() == []


def test_clearing_or_removing_forgets_saved_failures(queue):
    _downloader, _connections, store = queue
    for sid in ('a', 'b'):
        store.save_failed(PendingDownload(sid, _song(sid)), 'x')
    asyncio.run(download_service.restore_download_queue())

    queue_routes.remove_queue_item(_admin_request(), song_id='a')
    assert [row.song_id for row in store.failed_rows()] == ['b']
    queue_routes.clear_queue(_admin_request())
    assert store.failed_rows() == []


def test_library_only_mode_still_shows_saved_failures(queue, monkeypatch):
    _downloader, _connections, store = queue
    store.save_failed(PendingDownload('f1', _song('f1')), 'x')
    monkeypatch.setitem(app_state.state.settings, 'library_only', True)

    asyncio.run(download_service.restore_download_queue())

    assert app_state.state.download_jobs['f1']['status'] == 'error'


def test_a_single_download_waits_as_queued_until_it_has_a_slot(
    queue, monkeypatch
):
    """``POST /api/download/url`` (a retry) waits in Waiting, not In
    progress, while every slot is taken (issue #678)."""

    downloader, _connections, _store = queue

    async def scenario() -> None:
        monkeypatch.setattr(
            app_state.state, 'download_semaphore', asyncio.Semaphore(1)
        )
        first = download_service.register_job(_song('busy'), status='queued')
        busy = asyncio.create_task(
            download_service.run_download(_song('busy'), first)
        )
        await _until(lambda: downloader.started == ['busy'])
        request = _admin_request()
        retry = asyncio.create_task(
            downloads_routes.download_endpoint(
                request, url='x', client_hints=None
            )
        )
        await _until(lambda: 'next' in app_state.state.download_jobs)
        assert app_state.state.download_jobs['next']['status'] == 'queued'
        downloader.release.set()
        await busy
        await retry
        assert app_state.state.download_jobs['next']['status'] == 'done'

    monkeypatch.setattr(
        download_service,
        'song_from_download_request',
        lambda url, hints: _song('next'),
    )
    asyncio.run(scenario())


# ── Playlist Monitor ────────────────────────────────────────────────────


def test_monitor_sweep_waits_while_paused(monkeypatch, tmp_path):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist('pl1', 'My Playlist', 'url', 60)
    tracks = [{'song_id': 'a', 'name': 'A', 'artists': ['Artist']}]
    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda _sid: tracks
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda _tid: {})
    calls: list[str] = []

    class _Downloader:
        organize_by_artist = False
        organize_by_album = False
        download_dir = tmp_path

        @staticmethod
        def download(song, progress_cb=None, subdir=None):
            calls.append(song['song_id'])
            return f'{song["song_id"]}.mp3'

    async def _broadcast(_msg):
        return None

    async def scenario() -> int:
        queue_pause.pause()
        sweep = asyncio.create_task(
            monitor.check_playlist(
                watch,
                db,
                _Downloader(),
                _broadcast,
                asyncio.get_running_loop(),
                settings={'generate_m3u': False},
            )
        )
        await asyncio.sleep(0.1)
        assert calls == []
        queue_pause.resume()
        return await asyncio.wait_for(sweep, 5)

    try:
        assert asyncio.run(scenario()) == 1
    finally:
        queue_pause.resume()
    assert calls == ['a']


# ── access ──────────────────────────────────────────────────────────────


def test_anyone_reads_the_state_only_admins_switch_it():
    assert classify('GET', '/api/queue/state') == CLIENT
    assert classify('POST', '/api/queue/pause') == ADMIN
    assert classify('POST', '/api/queue/resume') == ADMIN


def test_focus_waiting_download_does_not_hold_up_maintenance(queue):
    """A normal download held by Focus must not keep the start gate
    shut: the maintenance downloads Focus is for still start."""

    downloader, _connections, _store = queue

    async def scenario() -> None:
        queue_pause.focus_on()
        song_id = download_service.register_job(_song('s1'))
        normal = asyncio.create_task(
            download_service.run_download(_song('s1'), song_id)
        )
        await asyncio.sleep(0.05)
        assert downloader.started == []

        other = download_service.register_job(_song('m1'))
        job = app_state.state.download_jobs[other]
        assert await asyncio.wait_for(
            download_service.queue_turn(
                other, job, _song('m1'), maintenance=True
            ),
            1,
        )

        downloader.release.set()
        queue_pause.focus_off()
        await asyncio.wait_for(normal, 5)

    asyncio.run(scenario())

    assert downloader.started == ['s1']


def test_ramp_lets_a_paused_waiter_step_aside(monkeypatch):
    """A start held by a pause leaves the gate to one that may run."""

    pause = QueuePause()

    async def scenario() -> None:
        pause.focus_on()
        held = asyncio.create_task(pause.wait_for_start())
        await asyncio.sleep(0)
        await asyncio.wait_for(pause.wait_for_start(maintenance=True), 1)
        assert not held.done()
        pause.focus_off()
        await asyncio.wait_for(held, 1)

    asyncio.run(scenario())


def test_restart_with_a_running_queue_staggers_its_starts(queue, monkeypatch):
    """Coming back up with a saved, unpaused queue spreads the first
    starts like a Resume, and gives watch checks the same head start."""

    _, _, store = queue
    store.add([PendingDownload(str(i), _song(str(i)), {}) for i in range(3)])
    now = 100.0
    monkeypatch.setattr(queue_module, 'monotonic', lambda: now)
    monkeypatch.setattr(download_service, '_run_restored_queue', AsyncMock())

    async def scenario() -> None:
        nonlocal now
        assert await download_service.restore_download_queue() == 3
        await asyncio.wait_for(queue_pause.wait_for_start(), 1)
        second = asyncio.create_task(queue_pause.wait_for_start())
        watch = asyncio.create_task(
            queue_pause.wait(after_resume=monitor._WATCH_RESUME_DELAY)
        )
        await asyncio.sleep(0.05)
        assert not second.done()
        assert not watch.done()
        now += 1
        await asyncio.wait_for(second, 2)
        now += 7
        await asyncio.wait_for(watch, 9)

    asyncio.run(scenario())


def test_restart_with_a_paused_queue_leaves_the_ramp_to_resume(queue):
    _, _, store = queue
    store.set_paused(True)
    store.add([PendingDownload('s1', _song('s1'), {})])

    async def scenario() -> None:
        await download_service.restore_download_queue()
        assert queue_pause._ramp_until == 0.0

    asyncio.run(scenario())
