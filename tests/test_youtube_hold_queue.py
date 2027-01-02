"""Songs that need YouTube while it is held are parked, not failed."""

from __future__ import annotations

import asyncio
import inspect
from unittest.mock import Mock

import pytest

from downtify.downloads.queue import PendingDownloads
from downtify.monitor import core as monitor
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.sources.ytdlp import youtube_hold
from downtify.sources.ytdlp.youtube_hold import YouTubeHeldError

_SONG = {'name': 'Song', 'artists': ['Artist'], 'song_id': 'sp1'}


class _HeldDownloader:
    overwrite_existing_files = True

    @staticmethod
    def download(song, progress, subdir=None):
        raise YouTubeHeldError()


@pytest.fixture
def emitted(monkeypatch, tmp_path):
    youtube_hold.hold.reset()
    sent: list[tuple] = []

    async def _noop_broadcast(*_args, **_kwargs):
        return None

    store = PendingDownloads(tmp_path / 'queue.db')
    monkeypatch.setattr(app_state.state, 'downloader', _HeldDownloader())
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)
    monkeypatch.setattr(app_state.state, 'loop', None)
    monkeypatch.setattr(app_state.state, 'pending_downloads', store)
    monkeypatch.setattr(
        app_state.state.connections, 'broadcast', _noop_broadcast
    )
    monkeypatch.setattr(
        app_state.state.connections, 'broadcast_job', _noop_broadcast
    )
    monkeypatch.setattr(
        download_service.notifications,
        'emit',
        lambda *args, **kwargs: sent.append(args),
    )
    app_state.state.download_jobs.clear()
    # Songs only park while YouTube is held.
    youtube_hold.hold.update(True, True, 'signed_out')
    yield sent
    app_state.state.download_jobs.clear()
    youtube_hold.hold.reset()


def test_held_job_is_parked_not_failed(emitted):
    store = app_state.state.pending_downloads
    result = asyncio.run(download_service.run_download(dict(_SONG), 'sp1'))
    assert result is None
    job = app_state.state.download_jobs['sp1']
    assert job['status'] == 'waiting_youtube'
    assert 'Waiting for YouTube cookies' in job['message']
    assert store.failed_rows() == []
    assert [row.song_id for row in store.rows()] == ['sp1']
    assert not [e for e in emitted if e[0] == 'download_failed']
    assert youtube_hold.hold.parked_count == 1


def test_parked_job_frees_its_slot(emitted, monkeypatch):
    monkeypatch.setattr(
        app_state.state, 'download_semaphore', asyncio.Semaphore(1)
    )

    class _Second:
        overwrite_existing_files = True

        @staticmethod
        def download(song, progress, subdir=None):
            if song['song_id'] == 'sp1':
                raise YouTubeHeldError()
            return 'Artist - Other.mp3'

    monkeypatch.setattr(app_state.state, 'downloader', _Second())

    async def both():
        sem = asyncio.Semaphore(1)
        app_state.state.download_semaphore = sem
        first = await download_service.run_download(dict(_SONG), 'sp1')
        second = await asyncio.wait_for(
            download_service.run_download(
                {**_SONG, 'name': 'Other', 'song_id': 'sp2'}, 'sp2'
            ),
            5,
        )
        return first, second, sem.locked()

    first, second, locked = asyncio.run(both())
    assert first is None
    assert second == 'Artist - Other.mp3'
    assert locked is False


def test_parked_rows_survive_restart(emitted):
    store = app_state.state.pending_downloads
    asyncio.run(download_service.run_download(dict(_SONG), 'sp1'))
    # A restart reads the saved queue: the parked song is still there,
    # as an ordinary queued song.
    assert [row.song_id for row in store.rows()] == ['sp1']
    assert store.failed_rows() == []


def test_parked_job_can_be_run_again(emitted):
    asyncio.run(download_service.run_download(dict(_SONG), 'sp1'))
    [(song_id, rerun)] = youtube_hold.hold.take_parked()
    assert song_id == 'sp1'
    assert rerun['song']['name'] == 'Song'
    assert rerun['pending_saved'] is True


def test_queue_status_reports_hold(emitted):
    youtube_hold.hold.update(True, True, 'signed_out')
    youtube_hold.hold.announced = True
    youtube_hold.hold.park('sp1', {})
    assert download_service.global_queue_status()['youtube_hold'] == {
        'held': True,
        'checking': False,
        'parked': 1,
    }


def test_queue_status_says_when_the_hold_only_waits_for_a_check(emitted):
    youtube_hold.hold.update(True, True, 'unknown', waiting_first_check=True)
    status = download_service.global_queue_status()['youtube_hold']
    assert status['held'] is True
    assert status['checking'] is True


def test_watch_check_does_not_record_held_failure():
    db = Mock()
    monitor._record_failure(db, 1, dict(_SONG), YouTubeHeldError())
    db.history.record_failure.assert_not_called()
    monitor._record_failure(db, 1, dict(_SONG), RuntimeError('boom'))
    db.history.record_failure.assert_called_once()


def test_watch_sweep_catches_the_held_error_before_failures():
    text = inspect.getsource(monitor)
    # Both watch download loops pass a held song over quietly.
    assert text.count('except YouTubeHeldError') == 2


def test_parked_playlist_row_refreshes_its_playlist_later(emitted):
    asyncio.run(
        download_service.run_download(
            dict(_SONG), 'sp1', refresh_playlists=False
        )
    )
    ((_, rerun),) = youtube_hold.hold.take_parked()
    # The batch closed long ago: the re-run must refresh the playlist.
    assert rerun['refresh_playlists'] is True
