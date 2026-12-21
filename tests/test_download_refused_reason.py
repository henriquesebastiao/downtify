"""A download the policy refused says why in the queue.

The download policy refuses a song on purpose - an admin's exclusion or
the attempt budget (``download_excluded``), the music trash
(``library_trash_excluded``), the same recording downloading already
(``download_already_active``). Artist watches used to send every refusal
as ``download_excluded`` with a ``failed`` status the queue doesn't know
(the row stayed "downloading", showing the raw code); playlist watches
and the queue sent the code inside a generic failure. Now each sends the
queue's ``error`` status with the code as ``message`` and ``reason``.
All offline: the downloaders are fakes that raise the refusal.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from downtify.downloads.policy import DownloadPolicyBlocked
from downtify.monitor import core as monitor
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from tests.test_artist_watch_duplicates import (
    CHANNEL_ID,
    _album,
    _FakeDownloader,
    _patch,
    _track,
)
from tests.test_monitor_library import _Downloader, _tracks, _watch

REASONS = [
    'download_excluded',
    'library_trash_excluded',
    'download_already_active',
]


class _RefusingArtistDownloader(_FakeDownloader):
    def __init__(self, root, reason):
        super().__init__(root)
        self.reason = reason

    def download(self, song, progress_cb=None, subdir=None):
        raise DownloadPolicyBlocked(self.reason)


class _RefusingPlaylistDownloader(_Downloader):
    def __init__(self, root, reason):
        super().__init__(root)
        self.reason = reason

    def download(self, song, cb, subdir=None):
        raise DownloadPolicyBlocked(self.reason)


def _last_frame(frames, name):
    """The last song event the queue got for the song called *name*."""

    return [f for f in frames if f.get('song', {}).get('name') == name][-1]


@pytest.mark.parametrize('reason', REASONS)
def test_an_artist_watch_says_why_a_song_was_refused(
    monkeypatch, tmp_path, reason
):
    album = _album('MPREb_a', 'Album')
    _patch(
        monkeypatch,
        [album],
        {'MPREb_a': [_track('one', 'One', 'Album', 1, duration=200)]},
    )
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(
        CHANNEL_ID, 'Drake', 'url', 60, monitor.KIND_ARTIST
    )
    frames: list[dict] = []

    async def scenario():
        async def broadcast(message):
            frames.append(message)

        return await monitor.check_artist(
            watch,
            db,
            _RefusingArtistDownloader(tmp_path / 'downloads', reason),
            broadcast,
            asyncio.get_running_loop(),
            settings={'generate_m3u': False},
        )

    asyncio.run(scenario())

    frame = _last_frame(frames, 'One')
    # `error`, as every other failed song: the queue's Failed state.
    assert frame['status'] == 'error'
    assert frame['message'] == reason
    assert frame['reason'] == reason
    assert frame['playlist_name'] == 'Drake'
    assert not any(f.get('status') == 'failed' for f in frames)


@pytest.mark.parametrize('reason', REASONS)
def test_a_playlist_watch_says_why_a_song_was_refused(
    monkeypatch, tmp_path, reason
):
    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda _id: _tracks()
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda _id: {})
    db, playlist = _watch(tmp_path)
    frames: list[dict] = []

    async def scenario():
        async def broadcast(message):
            frames.append(message)

        return await monitor.check_playlist(
            playlist,
            db,
            _RefusingPlaylistDownloader(tmp_path / 'downloads', reason),
            broadcast,
            asyncio.get_running_loop(),
            {'generate_m3u': False},
            monitor.LibraryStores(listing=list),
        )

    asyncio.run(scenario())

    for name in ('Alpha', 'Beta'):
        frame = _last_frame(frames, name)
        assert frame['status'] == 'error'
        assert frame['message'] == reason
        assert frame['reason'] == reason
        assert frame['playlist_name'] == 'Road Trip'
    # Still a failing song of the watch, waiting for its next try, with
    # the code the Watch page shows in words.
    assert {f['error'] for f in db.history.failures(playlist.id)} == {reason}


@pytest.fixture
def queue_state(monkeypatch):
    """The download queue's state, with a downloader that refuses every
    song as being in the music trash."""

    downloader = MagicMock()
    downloader.overwrite_existing_files = True
    downloader.download = MagicMock(
        side_effect=DownloadPolicyBlocked('library_trash_excluded')
    )
    connections = MagicMock()
    connections.broadcast = AsyncMock()
    connections.broadcast_job = AsyncMock()
    notified = MagicMock()
    monkeypatch.setattr(app_state.state, 'downloader', downloader)
    monkeypatch.setattr(app_state.state, 'connections', connections)
    monkeypatch.setattr(app_state.state, 'download_jobs', {})
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)
    monkeypatch.setattr(app_state.state, 'pending_downloads', None)
    monkeypatch.setattr(download_service.notifications, 'emit', notified)
    return connections, notified


def test_a_queued_download_says_why_it_was_refused(queue_state, monkeypatch):
    connections, notified = queue_state
    song = {'name': 'Silvera', 'artists': ['Gojira'], 'song_id': 'sp-1'}
    song_id = download_service.register_job(song, status='queued')

    async def scenario():
        monkeypatch.setattr(
            app_state.state, 'loop', asyncio.get_running_loop()
        )
        with pytest.raises(DownloadPolicyBlocked):
            await download_service.run_download(song, song_id)

    asyncio.run(scenario())

    job = app_state.state.download_jobs[song_id]
    # The code itself, not "Error: library_trash_excluded".
    assert job['status'] == 'error'
    assert job['message'] == 'library_trash_excluded'
    frame = connections.broadcast_job.await_args.args[1]
    assert frame['status'] == 'error'
    assert frame['message'] == 'library_trash_excluded'
    assert frame['reason'] == 'library_trash_excluded'
    # Kept out on purpose, not a failed download: nobody is notified.
    notified.assert_not_called()


def test_a_failed_download_still_notifies_and_has_no_reason(
    queue_state, monkeypatch
):
    connections, notified = queue_state
    app_state.state.downloader.download.side_effect = RuntimeError('boom')
    song = {'name': 'Skal', 'artists': ['Miracle Of Sound'], 'song_id': 's2'}
    song_id = download_service.register_job(song, status='queued')

    async def scenario():
        monkeypatch.setattr(
            app_state.state, 'loop', asyncio.get_running_loop()
        )
        with pytest.raises(RuntimeError):
            await download_service.run_download(song, song_id)

    asyncio.run(scenario())

    frame = connections.broadcast_job.await_args.args[1]
    assert frame['message'] == 'Error: boom'
    assert 'reason' not in frame
    notified.assert_called_once()
