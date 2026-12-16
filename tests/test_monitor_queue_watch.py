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
