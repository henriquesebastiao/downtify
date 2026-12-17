"""A watch's downloads get their music video too (Download music videos).

Only the download queue used to queue a finished song's video
(``services.downloads.schedule_music_video``): a playlist or artist watch
downloaded the song and left it without one. All offline - the playlist,
the discography, the downloader and the video thread are faked; the
video hook is the one the app hands every watch
(``services.library.library_stores``).
"""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

from downtify.downloads import music_video
from downtify.downloads.music_video import MusicVideos
from downtify.monitor import core as monitor
from downtify.services import library as library_service
from downtify.services import state as app_state
from tests.test_artist_watch_duplicates import (
    CHANNEL_ID,
    _album,
    _FakeDownloader,
    _patch,
    _track,
)
from tests.test_monitor_library import _Downloader, _sweep


@pytest.fixture
def queued(tmp_path, monkeypatch):
    """What reaches the music video thread, as ``(title, song file)``,
    with **Download music videos** on."""

    jobs: list[tuple[str, str]] = []
    monkeypatch.setattr(
        music_video,
        'executor',
        lambda: MagicMock(
            submit=lambda _job, song, stored: jobs.append((
                song['name'],
                stored,
            ))
        ),
    )
    monkeypatch.setattr(
        app_state.state, 'music_videos', MusicVideos(tmp_path / 'lib.db')
    )
    monkeypatch.setattr(
        app_state.state,
        'settings',
        {'download_music_videos': True, 'generate_m3u': False},
    )
    return jobs


def _stores() -> monitor.LibraryStores:
    """A watch's stores with the app's own music video hook, and nothing
    else of the app's state."""

    return monitor.LibraryStores(
        listing=list, music_video=library_service.library_stores().music_video
    )


def _check_playlist(monkeypatch, tmp_path, downloader, library=None):
    count, _db, _playlist = _sweep(
        monkeypatch,
        tmp_path,
        downloader,
        app_state.state.settings,
        library or _stores(),
    )
    return count


def _check_artist(monkeypatch, tmp_path):
    album = _album('MPREb_a', 'Album')
    tracks = [
        _track('one', 'One', 'Album', 1, duration=200),
        _track('two', 'Two', 'Album', 2, duration=210),
    ]
    _patch(monkeypatch, [album], {'MPREb_a': tracks})
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(
        CHANNEL_ID, 'Drake', 'url', 60, monitor.KIND_ARTIST
    )

    async def scenario():
        async def broadcast(_message):
            return None

        return await monitor.check_artist(
            watch,
            db,
            _FakeDownloader(tmp_path / 'downloads'),
            broadcast,
            asyncio.get_running_loop(),
            settings=app_state.state.settings,
            library=_stores(),
        )

    return asyncio.run(scenario())


def test_a_playlist_watch_queues_the_video_of_each_song(
    monkeypatch, tmp_path, queued
):
    downloader = _Downloader(tmp_path / 'downloads')

    assert _check_playlist(monkeypatch, tmp_path, downloader) == 2

    assert sorted(queued) == [
        ('Alpha', 'Road Trip/Alpha.mp3'),
        ('Beta', 'Road Trip/Beta.mp3'),
    ]


def test_an_artist_watch_queues_the_video_of_each_song(
    monkeypatch, tmp_path, queued
):
    assert _check_artist(monkeypatch, tmp_path) == 2

    assert sorted(queued) == [
        ('One', 'Drake/one.mp3'),
        ('Two', 'Drake/two.mp3'),
    ]


def test_a_watch_queues_no_video_with_the_setting_off(
    monkeypatch, tmp_path, queued
):
    app_state.state.settings['download_music_videos'] = False
    downloader = _Downloader(tmp_path / 'downloads')

    assert _check_playlist(monkeypatch, tmp_path, downloader) == 2
    assert _check_artist(monkeypatch, tmp_path) == 2

    assert queued == []


class _AlreadyThere(_Downloader):
    """Finds every song on disk, as with *Overwrite existing files* off."""

    def download(self, song, cb, subdir=None):
        name = super().download(song, cb, subdir)
        cb(100.0, 'Already downloaded')
        return name


def test_a_song_found_already_downloaded_gets_no_video(
    monkeypatch, tmp_path, queued
):
    """Turning the setting on doesn't go back over songs the library
    already has: a watch that only links a file leaves it as it is."""

    downloader = _AlreadyThere(tmp_path / 'downloads')

    assert _check_playlist(monkeypatch, tmp_path, downloader) == 2

    assert queued == []


def test_a_video_that_cannot_be_queued_does_not_fail_the_song(
    monkeypatch, tmp_path
):
    def broken(_song, _stored):
        raise RuntimeError('no video thread')

    downloader = _Downloader(tmp_path / 'downloads')
    library = monitor.LibraryStores(listing=list, music_video=broken)

    count, db, playlist = _sweep(
        monkeypatch, tmp_path, downloader, {'generate_m3u': False}, library
    )

    assert count == 2
    assert sorted(
        name for name in db.get_track_filenames(playlist.id).values() if name
    ) == ['Road Trip/Alpha.mp3', 'Road Trip/Beta.mp3']
