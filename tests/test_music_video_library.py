"""The Library's Videos tab (issue #680, follow-up): every saved music
video, with a poster taken from the video itself. Offline; the ffmpeg
test is skipped where there is no ffmpeg (CI)."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from downtify.auth.core import CLIENT, classify
from downtify.downloads.music_video import MusicVideos
from downtify.library import library_only, video_posters
from downtify.library.catalog import LibraryContext
from downtify.library.video_posters import VideoPosters, poster_filter
from downtify.services import state as app_state
from downtify.web.routes import downloads as downloads_routes


def test_store_lists_every_video_newest_first(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-video.mp4', 'aaaaaaaaaaa')
    store.set('b.mp3', 'b-video.mkv')
    store.set_crop('a.mp3', 'full')
    rows = store.all()
    assert [row['file'] for row in rows] == ['b.mp3', 'a.mp3']
    assert rows[1] == {
        'file': 'a.mp3',
        'video': 'a-video.mp4',
        'video_id': 'aaaaaaaaaaa',
        'added_at': rows[1]['added_at'],
        'crop': 'full',
        # Not checked yet (Upgrade library > Check saved videos).
        'kind': '',
    }
    assert not rows[0]['video_id']


def test_poster_filter():
    assert poster_filter(None) == "thumbnail=60,scale='min(960,iw)':-2"
    assert poster_filter({
        'width': 464,
        'height': 360,
        'x': 88,
        'y': 0,
    }) == ("thumbnail=60,crop=464:360:88:0,scale='min(960,iw)':-2")
    # A box that says nothing is left out.
    assert 'crop' not in poster_filter({'width': 0, 'height': 360})


def test_posters_are_made_once_and_keep_the_length(tmp_path, monkeypatch):
    video = tmp_path / 'a-video.mp4'
    video.write_bytes(b'video')
    taken: list[Any] = []

    def take(src: Path, target: Path, duration: float, crop: Any) -> bool:
        taken.append((src, duration, crop))
        target.write_bytes(b'jpeg')
        return True

    monkeypatch.setattr(video_posters, '_take_frame', take)
    posters = VideoPosters(
        tmp_path / 'posters', probe=lambda path: (212.4, 1920, 1080)
    )
    assert posters.info(video) is None
    first = posters.poster(video, {'width': 10, 'height': 10})
    again = posters.poster(video)
    assert first == again
    assert first.read_bytes() == b'jpeg'
    assert len(taken) == 1
    assert taken[0][1] == 212.4
    assert posters.info(video) == {
        'duration': 212.4,
        'width': 1920,
        'height': 1080,
    }
    # A replaced video gets a poster of its own.
    video.write_bytes(b'another video')
    assert posters.info(video) is None
    posters.poster(video)
    assert len(taken) == 2


def test_warming_makes_the_missing_posters(tmp_path, monkeypatch):
    videos = []
    for name in ('a', 'b'):
        video = tmp_path / f'{name}-video.mp4'
        video.write_bytes(name.encode())
        videos.append((video, None))
    taken: list[Path] = []

    def take(src: Path, target: Path, *_a: Any) -> bool:
        taken.append(src)
        target.write_bytes(b'jpeg')
        return True

    monkeypatch.setattr(video_posters, '_take_frame', take)
    posters = VideoPosters(tmp_path / 'posters', probe=lambda p: (9, 1, 1))
    posters.poster(videos[0][0])
    assert posters.warm(videos) is True
    posters._warming.join(5)
    assert taken == [videos[0][0], videos[1][0]]
    assert posters.warm(videos) is False


def test_no_poster_when_ffmpeg_takes_none(tmp_path, monkeypatch):
    video = tmp_path / 'a-video.mp4'
    video.write_bytes(b'video')
    monkeypatch.setattr(video_posters, '_take_frame', lambda *a: False)
    posters = VideoPosters(tmp_path / 'posters', probe=lambda p: (0, 0, 0))
    assert posters.poster(video) is None
    assert posters.info(video) is None
    assert posters.poster(tmp_path / 'gone.mp4') is None


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_a_real_poster(tmp_path):
    from downtify.downloads.music_video import probe  # noqa: PLC0415

    video = tmp_path / 'clip.mp4'
    subprocess.run(
        [
            'ffmpeg',
            '-loglevel',
            'error',
            '-f',
            'lavfi',
            '-i',
            'testsrc=size=640x360:rate=10:duration=4',
            '-pix_fmt',
            'yuv420p',
            str(video),
        ],
        check=True,
    )
    posters = VideoPosters(tmp_path / 'posters', probe=probe)
    poster = posters.poster(
        video, {'width': 320, 'height': 360, 'x': 160, 'y': 0}
    )
    assert poster is not None
    assert poster.read_bytes()[:2] == b'\xff\xd8'
    info = posters.info(video)
    assert info['width'] == 640
    assert round(info['duration']) == 4
    assert json.loads(poster.with_suffix('.json').read_text()) == info


# ── API ──────────────────────────────────────────────────────────────


@pytest.fixture
def library(tmp_path, monkeypatch):
    music = tmp_path / 'music'
    music.mkdir()
    for name in ('a.mp3', 'a-video.mp4', 'b.mp3', 'b-video.mp4', 'c.mp3'):
        (music / name).write_bytes(b'x')
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-video.mp4', 'aaaaaaaaaaa')
    store.set('b.mp3', 'b-video.mp4')
    # A video whose file is gone, and one of a song hidden from you.
    store.set('c.mp3', 'c-video.mp4')
    store.set('hidden.mp3', 'a-video.mp4')
    ctx = LibraryContext(download_dir=music, slskd_dir=None)
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    posters = VideoPosters(
        tmp_path / 'posters', probe=lambda p: (200.0, 1280, 720)
    )
    monkeypatch.setattr(app_state.state, 'video_posters', posters)
    entries = [
        {'file': name, 'title': name[0].upper(), 'artist': 'Nora'}
        for name in ('a.mp3', 'b.mp3', 'c.mp3')
    ]
    monkeypatch.setattr(
        downloads_routes.access,
        'entries_for_request',
        lambda request: entries,
    )
    return music, store, posters


def _request() -> Request:
    return Request({'type': 'http', 'headers': []})


def test_the_videos_tab_lists_what_you_can_watch(library, monkeypatch):
    music, _store, posters = library
    warmed: list[Any] = []
    monkeypatch.setattr(posters, 'warm', warmed.append)
    monkeypatch.setattr(
        video_posters,
        '_take_frame',
        lambda src, target, *_a: target.write_bytes(b'jpeg') or True,
    )
    posters.poster(music / 'a-video.mp4')

    answer = asyncio.run(downloads_routes.list_music_videos(_request()))
    videos = answer['videos']
    assert [v['file'] for v in videos] == ['b.mp3', 'a.mp3']
    b, a = videos
    assert a['url'] == '/api/music-video/file?file=a.mp3'
    assert a['poster'] == '/api/music-video/poster?file=a.mp3&v=aaaaaaaaaaa'
    assert a['duration'] == 200.0
    assert (a['width'], a['height']) == (1280, 720)
    assert a['song'] == {'file': 'a.mp3', 'title': 'A', 'artist': 'Nora'}
    assert a['crop'] is None
    # Without a YouTube id, the date it was saved tells versions apart.
    assert b['poster'] == '/api/music-video/poster?' + urlencode({
        'file': 'b.mp3',
        'v': b['added_at'],
    })
    assert b['duration'] is None
    # Only b's poster is still to make.
    assert warmed == [[(music / 'b-video.mp4', None)]]


def test_the_poster_route(library, monkeypatch):
    _music, _store, _posters = library
    monkeypatch.setattr(
        video_posters,
        '_take_frame',
        lambda src, target, *_a: target.write_bytes(b'jpeg') or True,
    )
    response = asyncio.run(
        downloads_routes.music_video_poster(file='a.mp3', v='x')
    )
    assert response.media_type == 'image/jpeg'
    assert 'max-age' in response.headers['cache-control']
    for file in ('c.mp3', 'nothing.mp3', '../etc/passwd'):
        with pytest.raises(HTTPException) as err:
            asyncio.run(downloads_routes.music_video_poster(file=file, v=''))
        assert err.value.status_code == 404


def test_videos_tab_routes_are_local_and_for_clients():
    assert classify('GET', '/api/music-videos') == CLIENT
    assert classify('GET', '/api/music-video/poster') == CLIENT
    assert not library_only.remote_route('/api/music-videos', 'GET')
    assert not library_only.remote_route('/api/music-video/poster', 'GET')
