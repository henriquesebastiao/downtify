"""Music videos on the search page (issue #680, follow-up): video
results matched to library songs, previews, and saving a video picked
by hand. Offline: YouTube Music and yt-dlp are replaced by fakes."""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from downtify.auth.core import CLIENT, classify
from downtify.downloads import music_video
from downtify.downloads.music_video import (
    OFFICIAL_TYPE,
    MusicVideos,
    pick_song,
    song_title_of,
    video_result,
)
from downtify.library import library_only
from downtify.library.catalog import LibraryContext, resolve_library_video
from downtify.player import stream
from downtify.services import downloads as download_service
from downtify.services import library as library_service
from downtify.services import state as app_state
from downtify.sources import providers
from downtify.web import deps
from downtify.web.routes import downloads as downloads_routes


def _row(title: str, **values: Any) -> dict[str, Any]:
    row = {
        'videoId': values.pop('vid', 'abcdefghijk'),
        'title': title,
        'artists': [{'name': values.pop('artist', 'Nora Vale')}],
        'duration': values.pop('duration', '3:25'),
        'views': '1.2M',
    }
    row.update(values)
    return row


# ── Results ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('title', 'expected'),
    [
        ('Night Drive (Official Music Video)', 'Night Drive'),
        ('Nora Vale - Night Drive (Official Video)', 'Night Drive'),
        ('nora vale - Night Drive', 'Night Drive'),
        # Only the song's own artist is taken for a prefix.
        ('Harbor - Night Drive', 'Harbor - Night Drive'),
        ('Night Drive', 'Night Drive'),
    ],
)
def test_song_title_of(title, expected):
    assert song_title_of(title, ['Nora Vale']) == expected


def test_a_fans_upload_names_the_songs_artist():
    card = video_result(
        _row(
            'A-ha - Take On Me (Live At Oslo) | 아하',
            artist='deformography77',
        )
    )
    assert card['artists'] == ['deformography77']
    assert card['song_artists'] == ['A-ha']
    assert card['song_title'] == 'Take On Me (Live At Oslo)'
    # An official video is its own artist's, whatever its title says.
    official = video_result(
        _row('Take On Me - 2017', artist='a-ha', videoType=OFFICIAL_TYPE)
    )
    assert official['song_artists'] == ['a-ha']
    assert official['song_title'] == 'Take On Me - 2017'
    plain = video_result(_row('Night Drive', artist='Someone'))
    assert plain['song_artists'] == ['Someone']


def test_video_result():
    card = video_result(
        _row(
            'Night Drive (Official Video)',
            videoType=OFFICIAL_TYPE,
            thumbnails=[
                {'url': 'https://i.ytimg.com/small.jpg', 'width': 120},
                {'url': 'https://i.ytimg.com/big.jpg', 'width': 800},
                {'url': 'https://i.ytimg.com/mid.jpg', 'width': 400},
            ],
        )
    )
    assert card == {
        'video_id': 'abcdefghijk',
        'title': 'Night Drive (Official Video)',
        'song_title': 'Night Drive',
        'artists': ['Nora Vale'],
        'song_artists': ['Nora Vale'],
        'duration': '3:25',
        'duration_seconds': 205,
        'thumbnail_url': 'https://i.ytimg.com/big.jpg',
        'official': True,
        'views': '1.2M',
        'url': 'https://www.youtube.com/watch?v=abcdefghijk',
    }


def test_video_result_falls_back_and_refuses():
    card = video_result(_row('Night Drive'))
    assert card['thumbnail_url'] == (
        'https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg'
    )
    assert card['official'] is False
    assert video_result(_row('x', vid='not an id')) is None
    assert video_result({'title': 'no id'}) is None
    assert video_result('nope') is None


def test_search_videos_keeps_each_video_once(monkeypatch):
    asked: list[Any] = []

    def fake(query: str, limit: int = 20) -> list[Any]:
        asked.append((query, limit))
        return [
            _row('A', vid='aaaaaaaaaaa'),
            _row('A again', vid='aaaaaaaaaaa'),
            {'title': 'no id'},
            _row('B', vid='bbbbbbbbbbb'),
            _row('C', vid='ccccccccccc'),
        ]

    monkeypatch.setattr(providers, 'search_music_videos', fake)
    found = music_video.search_videos('night drive', limit=2)
    assert [c['video_id'] for c in found] == ['aaaaaaaaaaa', 'bbbbbbbbbbb']
    assert asked == [('night drive', 10)]
    assert music_video.search_videos('  ') == []


def _song(name: str, artist: str, seconds: int, sid: str) -> dict[str, Any]:
    return {
        'song_id': sid,
        'name': name,
        'artists': [artist],
        'duration': seconds,
    }


def test_pick_song_takes_the_same_song_closest_in_length():
    rows = [
        _song('Night Drive', 'Someone Else', 200, 'other'),
        _song('Night Drive (Live)', 'Nora Vale', 205, 'live'),
        _song('Night Drive', 'Nora Vale', 260, 'long'),
        _song('Night Drive', 'Nora Vale', 202, 'right'),
    ]
    picked = pick_song(
        rows,
        title='Night Drive',
        artists=['Nora Vale'],
        duration=230,
        titles_match=providers.titles_match,
        artists_overlap=providers.artists_overlap,
    )
    assert picked['song_id'] == 'right'
    assert (
        pick_song(
            rows[:2],
            title='Night Drive',
            artists=['Nora Vale'],
            duration=230,
            titles_match=providers.titles_match,
            artists_overlap=providers.artists_overlap,
        )
        is None
    )


# ── Saving a video picked by hand ────────────────────────────────────


class _FakeYDL:
    urls: list[str] = []
    fail = False

    def __init__(self, opts: dict[str, Any]) -> None:
        self.opts = opts

    def __enter__(self) -> _FakeYDL:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def download(self, urls: list[str]) -> None:
        _FakeYDL.urls.extend(urls)
        if _FakeYDL.fail:
            raise RuntimeError('Video unavailable')
        out = Path(self.opts['outtmpl'].replace('%(ext)s', 'mp4'))
        out.write_bytes(urls[0].encode())


def _downloader() -> MagicMock:
    downloader = MagicMock()
    downloader._ydl_options.side_effect = lambda out, hook: (
        {'outtmpl': out, 'format': 'bestaudio/best'},
        True,
    )
    downloader._private_cookiefile.return_value = MagicMock(
        __enter__=lambda self: None, __exit__=lambda *a: None
    )
    return downloader


@pytest.fixture
def song_folder(tmp_path, monkeypatch):
    music = tmp_path / 'music'
    music.mkdir()
    (music / 'a.mp3').write_bytes(b'audio')
    store = MusicVideos(tmp_path / 'lib.db')
    ctx = LibraryContext(download_dir=music, slskd_dir=None)
    _FakeYDL.urls = []
    _FakeYDL.fail = False
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(music_video, 'detect_crop', lambda path: None)
    return music, store, ctx


def _choose(music: Path, store: MusicVideos, ctx: Any, video_id: str) -> Any:
    return music_video.fetch_chosen(
        video_id=video_id,
        song={'name': 'Night Drive'},
        stored='a.mp3',
        full=music / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(music)),
        resolve_video=lambda video: resolve_library_video(video, ctx),
    )


def test_a_chosen_video_replaces_the_previous_one(song_folder):
    music, store, ctx = song_folder
    (music / 'a-video.mkv').write_bytes(b'old')
    store.set('a.mp3', 'a-video.mkv', 'oldoldoldol')

    video = _choose(music, store, ctx, 'newnewnewne')

    assert video == 'a-video.mp4'
    assert not (music / 'a-video.mkv').exists()
    assert (music / 'a-video.mp4').read_bytes().endswith(b'newnewnewne')
    assert store.get('a.mp3') == 'a-video.mp4'
    assert store.video_id('a.mp3') == 'newnewnewne'
    assert store.crop('a.mp3') == 'full'
    assert sorted(p.name for p in music.iterdir()) == [
        'a-video.mp4',
        'a.mp3',
    ]

    # The same video again: nothing is downloaded.
    assert _choose(music, store, ctx, 'newnewnewne') == 'a-video.mp4'
    assert len(_FakeYDL.urls) == 1


def test_a_failed_download_keeps_the_previous_video(song_folder):
    music, store, ctx = song_folder
    (music / 'a-video.mp4').write_bytes(b'old')
    store.set('a.mp3', 'a-video.mp4', 'oldoldoldol')
    _FakeYDL.fail = True

    with pytest.raises(RuntimeError):
        _choose(music, store, ctx, 'newnewnewne')

    assert (music / 'a-video.mp4').read_bytes() == b'old'
    assert store.video_id('a.mp3') == 'oldoldoldol'


def test_a_chosen_video_for_a_song_without_one(song_folder):
    music, store, ctx = song_folder
    assert store.video_id('a.mp3') is None
    assert _choose(music, store, ctx, 'newnewnewne') == 'a-video.mp4'
    with pytest.raises(ValueError, match='Not a YouTube video id'):
        _choose(music, store, ctx, '../etc')


def test_submit_chosen_runs_each_song_and_video_once(monkeypatch):
    pool = ThreadPoolExecutor(max_workers=1)
    monkeypatch.setattr(music_video, '_EXECUTOR', pool)
    gate = threading.Event()
    runs: list[str] = []

    def job() -> str:
        gate.wait(5)
        runs.append('ran')
        return 'a-video.mp4'

    first = music_video.submit_chosen('a.mp3', 'vvvvvvvvvvv', job)
    second = music_video.submit_chosen('a.mp3', 'vvvvvvvvvvv', job)
    other = music_video.submit_chosen('a.mp3', 'wwwwwwwwwww', job)
    assert first is second
    assert other is not first
    gate.set()
    assert first.result(5) == 'a-video.mp4'
    other.result(5)
    assert runs == ['ran', 'ran']
    pool.shutdown()


def test_a_song_row_with_a_chosen_video_schedules_it(monkeypatch, tmp_path):
    submitted: list[Any] = []
    monkeypatch.setattr(
        music_video,
        'executor',
        lambda: MagicMock(submit=lambda *a: submitted.append(a)),
    )
    monkeypatch.setattr(
        app_state.state, 'music_videos', MusicVideos(tmp_path / 'lib.db')
    )
    monkeypatch.setattr(
        app_state.state, 'settings', {'download_music_videos': False}
    )
    song = {'name': 'Night Drive', 'music_video_id': 'vvvvvvvvvvv'}
    assert download_service.schedule_music_video(song, 'a.mp3') is True
    assert (
        download_service.schedule_music_video(
            {**song, 'music_video_id': 'bad'}, 'a.mp3'
        )
        is False
    )
    assert len(submitted) == 1


# ── API ──────────────────────────────────────────────────────────────


def _request(admin: bool = False) -> Request:
    principal = SimpleNamespace(is_admin=admin, user_id=2)
    return Request({
        'type': 'http',
        'headers': [],
        'state': {'principal': principal},
    })


class _Matcher:
    def __init__(self, rows: dict[str, dict[str, Any]]) -> None:
        self.rows = rows
        self.asked: list[dict[str, Any]] = []

    def match(self, song: dict[str, Any]) -> Any:
        self.asked.append(song)
        for key, row in self.rows.items():
            if key in {song.get('youtube_id'), song.get('artist')}:
                return row, 'song_key'
        return None


def test_search_matches_each_video_to_its_library_song(monkeypatch, tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('b.mp3', 'b-video.mp4', 'bbbbbbbbbbb')
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    monkeypatch.setattr(
        music_video,
        'search_videos',
        lambda query, limit: [
            video_result(_row('A', vid='aaaaaaaaaaa', artist='Guest')),
            video_result(_row('B', vid='bbbbbbbbbbb')),
            video_result(_row('C', vid='ccccccccccc', artist='Nobody')),
        ],
    )
    matcher = _Matcher({
        # Downloaded from the video itself.
        'aaaaaaaaaaa': {'file': 'a.mp3', 'title': 'A', 'artist': 'Guest'},
        # By title and artist.
        'Nora Vale': {'file': 'b.mp3', 'title': 'B', 'artist': 'Nora Vale'},
    })
    monkeypatch.setattr(
        library_service, 'library_matcher', lambda request, songs: matcher
    )
    found = asyncio.run(
        downloads_routes.search_music_videos(
            _request(), query='night', limit=12
        )
    )
    assert [card['library'] for card in found] == [
        {
            'file': 'a.mp3',
            'title': 'A',
            'artist': 'Guest',
            'has_video': False,
            'saved': False,
        },
        {
            'file': 'b.mp3',
            'title': 'B',
            'artist': 'Nora Vale',
            'has_video': True,
            'saved': True,
        },
        None,
    ]
    assert (
        asyncio.run(
            downloads_routes.search_music_videos(
                _request(), query=' ', limit=12
            )
        )
        == []
    )


def test_song_of_a_video(monkeypatch):
    seen: list[Any] = []

    def fake(title: str, artists: list[str], duration: Any) -> Any:
        seen.append((title, artists, duration))
        return {'song_id': 'sssssssssss', 'name': title} if artists else None

    monkeypatch.setattr(music_video, 'find_song', fake)
    row = asyncio.run(
        downloads_routes.music_video_song(
            title='Night Drive',
            artist=['Nora Vale', ' '],
            duration=205,
            video_id='vvvvvvvvvvv',
        )
    )
    assert row['download_by_metadata'] is True
    assert row['music_video_id'] == 'vvvvvvvvvvv'
    assert seen[0] == ('Night Drive', ['Nora Vale'], 205)
    with pytest.raises(HTTPException) as err:
        asyncio.run(
            downloads_routes.music_video_song(
                title='Night Drive', artist=[], duration=0, video_id=''
            )
        )
    assert err.value.status_code == 404


@pytest.fixture
def download_route(monkeypatch, tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    monkeypatch.setattr(app_state.state, 'downloader', MagicMock())
    entries = [{'file': 'a.mp3', 'title': 'Night Drive', 'artist': 'Nora'}]
    monkeypatch.setattr(
        downloads_routes.access,
        'entries_for_request',
        lambda request: entries,
    )

    async def nothing(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(
        downloads_routes.quota, 'ensure_storage_quota', nothing
    )
    monkeypatch.setattr(
        downloads_routes.activity_service, 'log_activity', nothing
    )
    saved: list[Any] = []

    async def save(
        entry: dict[str, Any], video_id: str, *, target: str = ''
    ) -> str:
        saved.append((entry['file'], video_id))
        return 'a-video.mp4'

    monkeypatch.setattr(download_service, 'save_chosen_music_video', save)

    def post(payload: dict[str, Any], admin: bool = False) -> Any:
        async def body(_request: Any) -> dict[str, Any]:
            return payload

        monkeypatch.setattr(deps, 'json_object', body)
        return asyncio.run(
            downloads_routes.download_music_video(_request(admin))
        )

    return store, saved, post


def test_download_saves_the_video_for_a_visible_song(download_route):
    _store, saved, post = download_route
    answer = post({'video_id': 'vvvvvvvvvvv', 'file': 'a.mp3'})
    assert answer == {
        'file': 'a.mp3',
        'video': 'a-video.mp4',
        'video_id': 'vvvvvvvvvvv',
        'target': '',
    }
    assert saved == [('a.mp3', 'vvvvvvvvvvv')]


@pytest.mark.parametrize(
    ('payload', 'status'),
    [
        ({'video_id': 'bad', 'file': 'a.mp3'}, 400),
        ({'video_id': 'vvvvvvvvvvv', 'file': 'hidden.mp3'}, 404),
        ({'video_id': 'vvvvvvvvvvv'}, 404),
    ],
)
def test_download_refuses(download_route, payload, status):
    _store, saved, post = download_route
    with pytest.raises(HTTPException) as err:
        post(payload)
    assert err.value.status_code == status
    assert saved == []


def test_only_an_admin_replaces_a_songs_video(download_route):
    store, saved, post = download_route
    store.set('a.mp3', 'a-video.mp4', 'oldoldoldol')
    with pytest.raises(HTTPException) as err:
        post({'video_id': 'vvvvvvvvvvv', 'file': 'a.mp3'})
    assert err.value.status_code == 403
    # The video it already has: nothing to replace.
    post({'video_id': 'oldoldoldol', 'file': 'a.mp3'})
    post({'video_id': 'vvvvvvvvvvv', 'file': 'a.mp3'}, admin=True)
    assert saved == [
        ('a.mp3', 'oldoldoldol'),
        ('a.mp3', 'vvvvvvvvvvv'),
    ]


def test_preview_refuses_a_malformed_id():
    with pytest.raises(HTTPException) as err:
        asyncio.run(
            downloads_routes.preview_music_video(
                _request(), video_id='../x', duration=0
            )
        )
    assert err.value.status_code == 400


def test_preview_cache_fetches_a_small_muxed_video(tmp_path, monkeypatch):
    cache = stream.video_preview_cache_from_env(tmp_path)
    seen: list[dict[str, Any]] = []

    class _YDL(_FakeYDL):
        def __init__(self, opts: dict[str, Any]) -> None:
            super().__init__(opts)
            seen.append(opts)

    monkeypatch.setattr(stream.yt_dlp, 'YoutubeDL', _YDL)
    (tmp_path / 'video_preview_cache').mkdir()
    cache._fetch('vvvvvvvvvvv', '')
    assert seen[0]['format'] == stream.PREVIEW_VIDEO_FORMAT
    assert seen[0]['format'].startswith('18/')
    assert seen[0]['merge_output_format'] == 'mp4'
    path = cache.cached_path('vvvvvvvvvvv')
    assert path is not None
    assert path.parent == tmp_path / 'video_preview_cache'
    assert stream.media_type_for(path, video=True) == 'video/mp4'
    # The audio cache is untouched.
    assert stream.media_type_for(path) == 'audio/mp4'
    assert stream.stream_cache_from_env(tmp_path)._format == (
        stream.AUDIO_FORMAT
    )
    # The picture of a merge still under way is never served.
    path.unlink()
    (path.parent / 'vvvvvvvvvvv.f134.mp4').write_bytes(b'picture')
    (path.parent / 'vvvvvvvvvvv.mp4.part').write_bytes(b'half')
    assert cache.cached_path('vvvvvvvvvvv') is None


def test_music_video_search_routes():
    for path in (
        '/api/music-video/search',
        '/api/music-video/preview',
        '/api/music-video/song',
    ):
        assert classify('GET', path) == CLIENT
        assert library_only.remote_route(path, 'GET')
    assert classify('POST', '/api/music-video/download') == CLIENT
    assert library_only.remote_route('/api/music-video/download', 'POST')
    # Watching a saved video stays local.
    assert not library_only.remote_route('/api/music-video', 'GET')
