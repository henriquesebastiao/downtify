"""The queue says which watch is downloading each song."""

from __future__ import annotations

import asyncio
import contextlib
from types import SimpleNamespace

import pytest

from downtify.downloads.queue import queue_pause
from downtify.monitor import core as monitor
from downtify.monitor.core import MonitoredPlaylist, queue_watch, with_watch


def _watch(kind=monitor.KIND_PLAYLIST, name='2010s Mix'):
    return MonitoredPlaylist(
        id=7,
        spotify_id='abc',
        name=name,
        url='https://open.spotify.com/playlist/abc',
        interval_minutes=60,
        enabled=True,
        last_checked=None,
        last_track_count=0,
        created_at='2026-11-19T00:00:00',
        kind=kind,
    )


def _downloader(tmp_path, *, organize=False):
    return SimpleNamespace(
        download_dir=str(tmp_path),
        organize_by_artist=organize,
        organize_by_album=False,
    )


def test_song_events_name_the_watch_other_events_untouched(tmp_path):
    sent = []

    async def broadcast(message):
        sent.append(message)

    info = queue_watch(_watch(), _downloader(tmp_path))
    send = with_watch(broadcast, info)

    async def run():
        await send({'song': {'song_id': 's'}, 'progress': 10})
        await send({'type': 'monitor_status'})

    asyncio.run(run())

    assert sent[0]['watch'] == info
    assert info['id'] == 7
    assert info['kind'] == 'playlist'
    assert info['source'] == 'spotify'
    assert 'watch' not in sent[1]


def test_cover_file_is_where_the_playlist_cover_is_saved(tmp_path):
    flat = queue_watch(_watch(), _downloader(tmp_path))
    organized = queue_watch(_watch(), _downloader(tmp_path, organize=True))
    artist = queue_watch(
        _watch(monitor.KIND_ARTIST, 'Drake'), _downloader(tmp_path)
    )

    assert flat['cover_file'].endswith('2010s Mix.jpg')
    assert '/' in flat['cover_file']  # inside the playlist's own folder
    assert organized['cover_file'].endswith('2010s Mix.jpg')
    assert not artist['cover_file']


@pytest.fixture
def focus():
    queue_pause.resume()
    queue_pause.focus_on()
    yield
    queue_pause.focus_off()


def _spy_check(monkeypatch):
    fetched = []

    async def check_playlist(playlist, *_args, **_kwargs):
        fetched.append(playlist.id)
        return 1

    monkeypatch.setattr(monitor, 'check_playlist', check_playlist)
    return fetched


def test_watch_check_waits_for_focus(monkeypatch, tmp_path, focus):
    fetched = _spy_check(monkeypatch)

    async def run():
        check = asyncio.create_task(
            monitor.check_watch(
                _watch(), None, _downloader(tmp_path), None, None
            )
        )
        await asyncio.sleep(0.05)
        assert fetched == []
        queue_pause.focus_off()
        assert await asyncio.wait_for(check, 5) == 1

    asyncio.run(run())

    assert fetched == [7]


def test_a_check_waiting_its_turn_waits_for_focus(
    monkeypatch, tmp_path, focus
):
    """Asked for before Focus, lined up behind other checks: it must not
    start once its turn comes during Focus."""

    fetched = _spy_check(monkeypatch)

    async def run():
        queue_pause.focus_off()
        async with contextlib.AsyncExitStack() as turns:
            for _ in range(monitor.CHECKS_AT_ONCE):
                await turns.enter_async_context(monitor._check_turn())
            check = asyncio.create_task(
                monitor.check_watch(
                    _watch(), None, _downloader(tmp_path), None, None
                )
            )
            await asyncio.sleep(0.05)
            queue_pause.focus_on()
        await asyncio.sleep(0.05)
        assert fetched == []
        queue_pause.focus_off()
        await asyncio.wait_for(check, 5)

    asyncio.run(run())

    assert fetched == [7]


class _PlaylistDownloader:
    """Reports what the real downloader does, up to its last message."""

    overwrite_existing_files = True

    def __init__(self, root, last_message='Done'):
        self.download_dir = str(root)
        self.last_message = last_message

    def download(self, song, progress_cb=None, subdir=None):
        progress_cb(50.0, 'Downloading', 'youtube-music')
        progress_cb(100.0, self.last_message, 'youtube-music')
        return f'{song["song_id"]}.mp3'


def _check_playlist_events(monkeypatch, tmp_path, downloader, settings):
    """The queue events of a check that finds one new song."""

    monkeypatch.setattr(
        monitor.spotify,
        'playlist_tracks_from_id',
        lambda _id: [{'song_id': 'a', 'name': 'A', 'artists': ['Artist']}],
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda _id: {})
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist('abc', '2010s Mix', 'url', 60)
    sent = []

    async def check():
        async def broadcast(message):
            sent.append(message)

        await monitor.check_playlist(
            watch,
            db,
            downloader,
            broadcast,
            asyncio.get_running_loop(),
            settings=settings,
        )

    asyncio.run(check())
    return [m for m in sent if 'song' in m]


@pytest.mark.parametrize(
    ('last_message', 'reused'),
    [('Done', False), ('Already downloaded', True)],
)
def test_a_downloaded_playlist_song_ends_as_done(
    monkeypatch, tmp_path, last_message, reused
):
    """Progress events alone leave it at 100 % in progress (#872)."""

    events = _check_playlist_events(
        monkeypatch,
        tmp_path,
        _PlaylistDownloader(tmp_path, last_message),
        {'generate_m3u': False},
    )

    assert [m.get('status') for m in events].count('done') == 1
    done = events[-1]
    assert done['status'] == 'done'
    assert done['song']['song_id'] == 'a'
    assert done['filename'] == 'a.mp3'
    assert done['progress'] == 100
    assert done['message'] == last_message
    assert done['provider'] == 'youtube-music'
    assert done['reused'] is reused


def test_a_song_is_done_even_when_its_playlist_file_cannot_be_written(
    monkeypatch, tmp_path
):
    writes = iter([OSError('No space left on device'), None])

    def regenerate(*_args, **_kwargs):
        error = next(writes)
        if error is not None:
            raise error

    monkeypatch.setattr(monitor, '_download_cover_for_watch', lambda *_: False)
    monkeypatch.setattr(monitor, '_regenerate_m3u', regenerate)

    events = _check_playlist_events(
        monkeypatch, tmp_path, _PlaylistDownloader(tmp_path), None
    )

    assert events[-1]['status'] == 'done'
