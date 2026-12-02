"""With *Overwrite existing files* off, batch/URL downloads skip tracks
that already exist on disk or in the track index."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from downtify.downloads.downloader import Downloader
from downtify.library.track_index import TrackIndex
from downtify.services import downloads as download_service
from downtify.services import state as app_state

SPOTIFY_ID = '4uLU6hMCjMI75M1A2tKUQC'


def _run_download(coro):
    loop = asyncio.new_event_loop()
    try:
        app_state.state.loop = loop
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def test_run_download_skips_when_matching_file_exists(tmp_path):
    download_dir = tmp_path / 'music'
    d = Downloader(
        download_dir,
        audio_format='mp3',
        audio_providers=['youtube'],
        overwrite_existing_files=False,
    )
    song = {'name': 'Track', 'artists': ['Artist']}
    target = download_dir / 'Artist - Track.mp3'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b'fake')

    d.download = MagicMock(side_effect=AssertionError('must not download'))

    prev_downloader = app_state.state.downloader
    prev_loop = app_state.state.loop
    prev_connections = app_state.state.connections
    try:
        app_state.state.downloader = d
        app_state.state.connections = MagicMock()
        app_state.state.connections.broadcast = AsyncMock()
        app_state.state.connections.broadcast_job = AsyncMock()
        song_id = download_service.register_job(song, status='queued')

        filename = _run_download(download_service.run_download(song, song_id))

        assert filename == 'Artist - Track.mp3'
        assert app_state.state.download_jobs[song_id]['status'] == 'done'
        assert (
            app_state.state.download_jobs[song_id]['message']
            == 'Already on disk'
        )
        d.download.assert_not_called()
    finally:
        app_state.state.download_jobs.clear()
        app_state.state.downloader = prev_downloader
        app_state.state.loop = prev_loop
        app_state.state.connections = prev_connections


def test_run_download_skips_via_global_library(tmp_path):
    download_dir = tmp_path / 'music'
    d = Downloader(
        download_dir,
        audio_format='mp3',
        audio_providers=['youtube'],
        overwrite_existing_files=False,
    )
    other = download_dir / 'Other Playlist' / 'Artist - Track.mp3'
    other.parent.mkdir(parents=True)
    other.write_bytes(b'x' * 100)

    library = TrackIndex(tmp_path / 'library.db')
    library.register(SPOTIFY_ID, 'Other Playlist/Artist - Track.mp3')

    d.download = MagicMock(side_effect=AssertionError('must not download'))

    prev_downloader = app_state.state.downloader
    prev_loop = app_state.state.loop
    prev_connections = app_state.state.connections
    prev_index = app_state.state.track_index
    try:
        app_state.state.downloader = d
        app_state.state.track_index = library
        app_state.state.connections = MagicMock()
        app_state.state.connections.broadcast = AsyncMock()
        app_state.state.connections.broadcast_job = AsyncMock()
        song = {
            'song_id': SPOTIFY_ID,
            'name': 'Track',
            'artists': ['Artist'],
        }
        song_id = download_service.register_job(song, status='queued')

        filename = _run_download(
            download_service.run_download(song, song_id, subdir='New Playlist')
        )

        assert filename == 'Other Playlist/Artist - Track.mp3'
        assert (
            app_state.state.download_jobs[song_id]['message']
            == 'Already in library'
        )
        d.download.assert_not_called()
    finally:
        app_state.state.download_jobs.clear()
        app_state.state.downloader = prev_downloader
        app_state.state.loop = prev_loop
        app_state.state.connections = prev_connections
        app_state.state.track_index = prev_index


def test_run_download_skips_in_playlist_subdir(tmp_path):
    download_dir = tmp_path / 'music'
    d = Downloader(
        download_dir,
        audio_format='mp3',
        audio_providers=['youtube'],
        overwrite_existing_files=False,
    )
    song = {'name': 'Track', 'artists': ['Artist']}
    pl_dir = download_dir / 'My Playlist'
    target = pl_dir / 'Artist - Track.mp3'
    pl_dir.mkdir(parents=True)
    target.write_bytes(b'fake')

    d.download = MagicMock(side_effect=AssertionError('must not download'))

    prev_downloader = app_state.state.downloader
    prev_loop = app_state.state.loop
    prev_connections = app_state.state.connections
    try:
        app_state.state.downloader = d
        app_state.state.connections = MagicMock()
        app_state.state.connections.broadcast = AsyncMock()
        app_state.state.connections.broadcast_job = AsyncMock()
        song_id = download_service.register_job(song, status='queued')

        filename = _run_download(
            download_service.run_download(song, song_id, subdir='My Playlist')
        )

        assert filename == 'My Playlist/Artist - Track.mp3'
        d.download.assert_not_called()
    finally:
        app_state.state.downloader = prev_downloader
        app_state.state.loop = prev_loop
        app_state.state.connections = prev_connections
        app_state.state.download_jobs.clear()


def test_run_download_redownloads_existing_file_when_overwrite_is_on(tmp_path):
    # main's default: Overwrite existing files is on, so the existing file
    # doesn't stop the download.
    download_dir = tmp_path / 'music'
    d = Downloader(download_dir, audio_format='mp3')
    target = download_dir / 'Artist - Track.mp3'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b'fake')
    d.download = MagicMock(return_value='Artist - Track.mp3')

    prev_downloader = app_state.state.downloader
    prev_loop = app_state.state.loop
    prev_connections = app_state.state.connections
    try:
        app_state.state.downloader = d
        app_state.state.connections = MagicMock()
        app_state.state.connections.broadcast = AsyncMock()
        app_state.state.connections.broadcast_job = AsyncMock()
        song = {'name': 'Track', 'artists': ['Artist']}
        song_id = download_service.register_job(song, status='queued')

        filename = _run_download(download_service.run_download(song, song_id))

        assert filename == 'Artist - Track.mp3'
        d.download.assert_called_once()
    finally:
        app_state.state.download_jobs.clear()
        app_state.state.downloader = prev_downloader
        app_state.state.loop = prev_loop
        app_state.state.connections = prev_connections
