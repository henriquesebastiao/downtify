"""Public Apple Music playlists reuse the incremental monitor, offline."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from downtify.metadata import apple_music
from downtify.metadata import apple_music_playlists as amp
from downtify.monitor import core as monitor
from downtify.playlists.catalog import PlaylistCatalog
from downtify.web.routes import monitor as monitor_routes

PID = 'pl.f4d106fed2bd41149aaacabb233eb5eb'
URL = f'https://music.apple.com/fr/playlist/todays-hits/{PID}?l=en-GB'
KEY = f'applemusic:playlist:fr:{PID}'


def _song_row(song_id: str, name: str, **attrs: Any) -> dict[str, Any]:
    return {
        'id': song_id,
        'type': 'songs',
        'attributes': {
            'name': name,
            'artistName': 'Tate McRae',
            'albumArtistName': 'Tate McRae',
            'albumName': 'Housewife - Single',
            'artwork': {
                'url': 'https://is1.example/{w}x{h}bb.jpg',
                'width': 3000,
                'height': 3000,
            },
            'durationInMillis': 208810,
            'releaseDate': '2026-10-15',
            'trackNumber': 1,
            'isrc': 'usrc12601916',
            'genreNames': ['Pop', 'Music'],
            'contentRating': 'explicit',
            'previews': [{'url': 'https://audio.example/p.m4a'}],
            'url': f'https://music.apple.com/us/album/x/1?i={song_id}',
            **attrs,
        },
    }


class _Resp:
    def __init__(self, payload: Any, status: int = 200) -> None:
        self.payload = payload
        self.status_code = status

    def json(self) -> Any:
        return self.payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


@pytest.mark.parametrize(
    ('url', 'expected'),
    [
        (URL, ('fr', PID)),
        (f'https://music.apple.com/us/playlist/{PID}', ('us', PID)),
        (
            'https://music.apple.com/US/playlist/mine/pl.u-AbC123',
            ('us', 'pl.u-AbC123'),
        ),
        ('https://music.apple.com/library/playlist/p.AbC123', None),
        ('https://music.apple.com/us/album/x/123', None),
        ('https://www.deezer.com/playlist/123', None),
    ],
)
def test_parse_playlist_url(url, expected):
    assert amp.parse_playlist_url(url) == expected


def test_watch_key_and_source():
    assert monitor.parse_playlist_url(URL) == ('applemusic', f'fr:{PID}')
    assert monitor.watch_source(URL) == 'applemusic'
    assert monitor.playlist_watch_key('applemusic', f'fr:{PID}') == KEY
    assert monitor.playlist_watch_key('applemusic', KEY) == KEY
    assert amp.split_watch_id(KEY) == ('fr', PID)
    with pytest.raises(ValueError, match='Not an Apple Music playlist'):
        amp.split_watch_id('applemusic:playlist:nope')


def test_song_from_row(monkeypatch):
    monkeypatch.setattr(amp.providers, 'cover_resolution', lambda: 1200)
    song = amp.song_from_row(_song_row('6822497774', 'Housewife'))
    assert song == {
        'song_id': 'applemusic-6822497774',
        'name': 'Housewife',
        'artists': ['Tate McRae'],
        'album_name': 'Housewife - Single',
        'cover_url': 'https://is1.example/1200x1200bb.jpg',
        'duration': 208,
        'url': 'https://music.apple.com/us/album/x/1?i=6822497774',
        'preview_url': 'https://audio.example/p.m4a',
        'explicit': True,
        'year': '2026',
        'release_date': '2026-10-15',
        'isrc': 'USRC12601916',
        'genre': 'Pop',
        'source': 'applemusic',
        'track_number': 1,
        'album_artist': 'Tate McRae',
    }


@pytest.mark.parametrize(
    'row',
    [
        {'id': '1', 'type': 'music-videos', 'attributes': {'name': 'x'}},
        {'id': '1', 'type': 'songs'},
        _song_row('1', ''),
        _song_row('not-a-number', 'Song'),
    ],
)
def test_song_from_row_skips_what_cannot_download(row):
    assert amp.song_from_row(row) is None


def test_playlist_follows_every_page(monkeypatch):
    calls = []
    pages = {
        f'/v1/catalog/fr/playlists/{PID}': {
            'data': [
                {
                    'attributes': {'name': 'Today’s Hits'},
                    'relationships': {
                        'tracks': {
                            'data': [_song_row('1', 'One')],
                            'next': f'/v1/catalog/fr/playlists/{PID}'
                            '/tracks?offset=100',
                        }
                    },
                }
            ]
        },
        f'/v1/catalog/fr/playlists/{PID}/tracks?offset=100': {
            'data': [
                _song_row('2', 'Two'),
                {'id': '3', 'type': 'music-videos'},
            ],
        },
    }

    def get(path: str, **_params: Any) -> _Resp:
        calls.append(path)
        return _Resp(pages[path])

    monkeypatch.setattr(apple_music, 'catalog_get', get)
    name, songs = monitor.fetch_playlist('applemusic', KEY)
    assert name == 'Today’s Hits'
    assert [s['song_id'] for s in songs] == ['applemusic-1', 'applemusic-2']
    assert len(calls) == 2
    assert monitor.fetch_playlist_named('applemusic', KEY)[0] == (
        'Today’s Hits'
    )


def test_missing_playlist_reads_as_error(monkeypatch):
    monkeypatch.setattr(
        apple_music, 'catalog_get', lambda *_a, **_k: _Resp({}, 404)
    )
    with pytest.raises(ValueError, match='no such public playlist'):
        monitor.fetch_playlist('applemusic', KEY)


def test_playlist_cover_at_full_size(monkeypatch):
    payload = {
        'data': [
            {
                'attributes': {
                    'name': 'X',
                    'artwork': {
                        'url': 'https://is1.example/{w}x{h}SC.jpg',
                        'width': 1080,
                        'height': 1080,
                    },
                }
            }
        ]
    }
    monkeypatch.setattr(
        apple_music, 'catalog_get', lambda *_a, **_k: _Resp(payload)
    )
    assert monitor.fetch_playlist_cover_url('applemusic', KEY) == (
        'https://is1.example/1080x1080SC.jpg'
    )


def test_catalog_get_refreshes_a_revoked_token(monkeypatch):
    tokens = iter(['old', 'new'])
    monkeypatch.setattr(apple_music, '_scrape_web_token', lambda: next(tokens))
    monkeypatch.setitem(apple_music._token_cache, 'token', '')
    monkeypatch.setitem(apple_music._token_cache, 'exp', 0.0)
    seen = []

    def get(_url: str, **kwargs: Any) -> MagicMock:
        auth = kwargs['headers']['Authorization']
        seen.append(auth)
        return MagicMock(status_code=401 if auth == 'Bearer old' else 200)

    monkeypatch.setattr(apple_music.httpx, 'get', get)
    assert apple_music.catalog_get('/v1/x').status_code == 200
    assert seen == ['Bearer old', 'Bearer new']


def test_resolve_watch_target(monkeypatch):
    monkeypatch.setattr(
        amp, 'playlist_info_and_tracks', lambda _v: ('Today’s Hits', [])
    )
    assert asyncio.run(monitor_routes._resolve_watch_target(URL)) == (
        'playlist',
        KEY,
        'Today’s Hits',
    )


class _Downloader:
    organize_by_artist = False
    organize_by_album = False
    overwrite_existing_files = False
    slskd_settings: dict = {}

    def __init__(self, root: Path) -> None:
        self.download_dir = root
        self.calls: list[str] = []

    def download(self, song: dict, _callback: Any, subdir: str = '') -> str:
        self.calls.append(song['song_id'])
        filename = f'{subdir}/{song["name"]}.mp3'
        path = self.download_dir / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture')
        return filename

    @staticmethod
    def existing_filename_for(_song: dict, subdir: str = '') -> None:
        return None


def test_sweep_downloads_only_additions(monkeypatch, tmp_path):
    songs = [
        {
            'song_id': 'applemusic-1',
            'source': 'applemusic',
            'name': 'Alpha',
            'artists': ['Example'],
        }
    ]
    monkeypatch.setattr(
        amp, 'playlist_info_and_tracks', lambda _v: ('Hits', list(songs))
    )
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(KEY, 'Hits', URL, user_id=1)
    assert watch.source == 'applemusic'
    downloader = _Downloader(tmp_path / 'downloads')
    catalog = PlaylistCatalog(tmp_path / 'library.db')

    async def sweep() -> int:
        async def broadcast(_message: dict) -> None:
            pass

        return await monitor.check_playlist(
            watch,
            db,
            downloader,
            broadcast,
            asyncio.get_running_loop(),
            {'generate_m3u': False},
            monitor.LibraryStores(playlist_catalog=catalog),
        )

    assert asyncio.run(sweep()) == 1
    assert asyncio.run(sweep()) == 0
    songs.append({
        'song_id': 'applemusic-2',
        'source': 'applemusic',
        'name': 'Beta',
        'artists': ['Example'],
    })
    assert asyncio.run(sweep()) == 1
    assert downloader.calls == ['applemusic-1', 'applemusic-2']
    assert catalog.spotify_id_for_playlist('Hits') is None
    assert len(catalog.list_tracks('Hits')) == 2


@pytest.mark.parametrize(
    'url',
    [
        'https://music.apple.com/library/playlist/p.WmzVpJ9i6o1epXg',
        'https://music.apple.com/fr/library/playlist/p.WmzVpJ9i6o1epXg',
    ],
)
def test_library_playlist_says_to_share_it(url):
    assert amp.is_library_playlist_url(url)
    assert monitor.parse_playlist_url(url) is None
    with pytest.raises(HTTPException) as error:
        asyncio.run(monitor_routes._resolve_watch_target(url))
    assert error.value.status_code == 400
    assert 'pl.u-' in error.value.detail


def test_public_link_is_not_a_library_link():
    assert not amp.is_library_playlist_url(URL)


def test_song_takes_each_artist_from_apple(monkeypatch):
    monkeypatch.setattr(amp.providers, 'cover_resolution', lambda: 600)
    row = _song_row('7', 'Nouméa', artistName="Jok'air & Linema")
    row['relationships'] = {
        'artists': {
            'data': [
                {'attributes': {'name': "Jok'air"}},
                {'attributes': {'name': 'Linema'}},
            ]
        }
    }
    assert amp.song_from_row(row)['artists'] == ["Jok'air", 'Linema']
    # Without the relationship, Apple's own joined name is kept.
    row.pop('relationships')
    assert amp.song_from_row(row)['artists'] == ["Jok'air & Linema"]


def test_every_request_asks_for_artists(monkeypatch):
    seen = []
    first = f'/v1/catalog/fr/playlists/{PID}'
    second = f'{first}/tracks?offset=100'
    pages = {
        first: {
            'data': [
                {
                    'attributes': {'name': 'X'},
                    'relationships': {'tracks': {'data': [], 'next': second}},
                }
            ]
        },
        second: {'data': []},
    }

    def get(path: str, **params: Any) -> _Resp:
        seen.append(params)
        return _Resp(pages[path])

    monkeypatch.setattr(apple_music, 'catalog_get', get)
    monitor.fetch_playlist('applemusic', KEY)
    assert seen == [{'include[songs]': 'artists'}] * 2


def test_catalog_get_keeps_the_page_offset(monkeypatch):
    monkeypatch.setattr(apple_music, '_current_token', lambda: 't')
    urls = []

    def get(url: Any, **_kwargs: Any) -> MagicMock:
        urls.append(str(url))
        return MagicMock(status_code=200)

    monkeypatch.setattr(apple_music.httpx, 'get', get)
    apple_music.catalog_get(
        '/v1/catalog/us/playlists/pl.x/tracks?offset=100',
        **{'include[songs]': 'artists'},
    )
    assert 'offset=100' in urls[0]
    assert 'include%5Bsongs%5D=artists' in urls[0]
