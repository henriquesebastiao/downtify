"""What only Deezer did, once it has closed its keyless public API: Apple
Music and Spotify answer instead, and what nothing can replace says so."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.discovery import artist_profile
from downtify.library import album_completion
from downtify.library.album_editions import AlbumEditions
from downtify.metadata import (
    apple_catalogue,
    deezer,
    deezer_access,
    isrc,
    pacing,
    spotify,
)
from downtify.metadata.deezer_access import DeezerClosed
from downtify.monitor import watch_reads
from downtify.services import state as app_state
from downtify.sources import deemix
from downtify.web import app as web_app
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import monitor as monitor_routes
from downtify.web.routes import search as search_routes

TRACK_ID = '4cOdK2wGLETKBW3PvgPWqT'
SONG = {
    'name': 'Tum Hi Ho',
    'artists': ['Arijit Singh'],
    'duration': 262,
}


@pytest.fixture(autouse=True)
def closed():
    deezer_access.note_shut()
    deezer_access.note_shut()
    # The hourly question is spent: every request below is refused.
    assert deezer_access.closed()


def refuse(*_args, **_kwargs):
    raise ValueError('offline')


def apple_song(name='Tum Hi Ho', artists=('Mithoon', 'Arijit Singh'), **more):
    return {
        'song_id': 'applemusic-1',
        'name': name,
        'artists': list(artists),
        'duration': 262,
        'isrc': 'INS181303031',
        'preview_url': 'https://audio.example/1.m4a',
        **more,
    }


# ── ISRC ────────────────────────────────────────────────────────────────


@pytest.fixture
def no_spotify(monkeypatch):
    monkeypatch.setattr(spotify, 'track_isrc', refuse)


def test_a_spotify_song_gets_spotifys_code(monkeypatch):
    asked = []

    def track_isrc(track_id):
        asked.append(track_id)
        return 'ins181303031', 261.5

    monkeypatch.setattr(spotify, 'track_isrc', track_isrc)
    monkeypatch.setattr(apple_catalogue, 'search_songs', refuse)
    assert isrc.for_song({**SONG, 'song_id': TRACK_ID}) == 'INS181303031'
    assert asked == [TRACK_ID]


def test_a_file_of_another_length_is_not_that_track(monkeypatch):
    monkeypatch.setattr(
        spotify, 'track_isrc', lambda _i: ('INS181303031', 200)
    )
    monkeypatch.setattr(apple_catalogue, 'search_songs', lambda *_a: [])
    assert not isrc.for_song({**SONG, 'song_id': TRACK_ID})


def test_other_songs_are_searched_on_apple_music(monkeypatch, no_spotify):
    rows = [
        apple_song(),
        apple_song('Tum Hi Ho (Remix)', isrc='INS189999999'),
        apple_song(artists=['Cover Band'], isrc='INS188888888'),
        apple_song(duration=290, isrc='INS187777777'),
    ]
    monkeypatch.setattr(apple_catalogue, 'search_songs', lambda *_a: rows)
    assert isrc.for_song(SONG) == 'INS181303031'
    assert isrc.for_song({**SONG, 'song_id': 'deezer-7'}) == 'INS181303031'
    # Two codes for one song: neither is certain.
    rows.append(apple_song(isrc='INS186666666'))
    assert not isrc.for_song(SONG)


def test_nothing_answering_writes_no_code(monkeypatch, no_spotify):
    monkeypatch.setattr(apple_catalogue, 'search_songs', refuse)
    assert not isrc.for_song(SONG)
    assert not isrc.for_song({**SONG, 'duration': 0})


def test_an_open_deezer_is_still_the_one_asked(monkeypatch, no_spotify):
    deezer_access.reset()
    monkeypatch.setattr(apple_catalogue, 'search_songs', refuse)
    row = {
        'id': 1,
        'title': 'Tum Hi Ho',
        'artist': {'name': 'Arijit Singh'},
        'duration': 262,
    }
    monkeypatch.setattr(
        deezer,
        '_get_json',
        lambda url, **_p: (
            {'data': [row]}
            if url.endswith('/search')
            else {'isrc': 'INS181303031'}
        ),
    )
    assert isrc.for_song(SONG) == 'INS181303031'


def test_spotifys_track_answer(monkeypatch):
    asked = {}

    def get(url, **kwargs):
        asked['url'] = url
        return httpx.Response(
            200,
            json={
                'duration': 213573,
                'external_id': [
                    {'type': 'upc', 'id': '1'},
                    {'type': 'isrc', 'id': 'GBARL9300135'},
                ],
            },
            request=httpx.Request('GET', url),
        )

    monkeypatch.setattr(spotify, '_anonymous_token', lambda: 'token')
    monkeypatch.setattr(spotify.spotify_throttle, 'get', get)
    monkeypatch.setattr(spotify, '_track_pace', pacing.Pace(0))
    assert spotify.track_isrc(TRACK_ID) == ('GBARL9300135', 213.573)
    # The id Spotify's own player uses for that track: 32 hex digits.
    assert asked['url'].endswith('/track/8a37517ba69f47c3aeeee164eecee933')
    for not_an_id in ('', 'deezer-1', 'applemusic-1', 'dQw4w9WgXcQ'):
        with pytest.raises(ValueError, match='Not a Spotify'):
            spotify.track_isrc(not_an_id)


def test_turns_are_spaced_out(monkeypatch):
    slept = []
    monkeypatch.setattr(pacing.time, 'monotonic', lambda: 100.0)
    monkeypatch.setattr(pacing.time, 'sleep', slept.append)
    pace = pacing.Pace(1.5)
    for _ in range(3):
        pace.wait()
    assert slept == [1.5, 3.0]


# ── Complete album ──────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _no_editions_kept():
    album_completion.clear_cache()
    yield
    album_completion.clear_cache()


def apple_album(number, *titles):
    tracks = [apple_song(title, ['Air']) for title in titles]
    return {
        'album_id': number,
        'name': 'Moon Safari',
        'artist': 'Air',
        'tracks': tracks,
    }


def lookup(monkeypatch, apple, youtube=()):
    asked = []

    def search_apple(artist, title):
        asked.append((artist, title))
        if isinstance(apple, Exception):
            raise apple
        return apple

    return asked, album_completion.Lookup(
        search_apple=search_apple,
        search_youtube=lambda _q: (
            [{'album_id': 'MPREb_1', 'name': 'Moon Safari', 'artist': 'Air'}]
            if youtube
            else []
        ),
        read_youtube=lambda _i: [{'name': t} for t in youtube],
    )


def test_apple_music_has_the_albums_track_list(monkeypatch, tmp_path):
    asked, catalogues = lookup(
        monkeypatch,
        [
            apple_album('1', 'La Femme', 'Sexy Boy'),
            apple_album('2', 'La Femme', 'Sexy Boy', 'Talisman'),
        ],
        youtube=['La Femme'],
    )
    store = AlbumEditions(tmp_path / 'library.db')

    editions, partial = album_completion.find_editions(
        'Air', 'Moon Safari', catalogues, store=store
    )

    assert [(e['source'], e['id'], e['track_count']) for e in editions] == [
        ('applemusic', '1', 2),
        ('applemusic', '2', 3),
    ]
    # A whole answer: kept for weeks, so the Doctor doesn't ask again.
    assert partial is False
    album_completion.clear_cache()
    album_completion.find_editions(
        'Air', 'Moon Safari', catalogues, store=store
    )
    assert asked == [('Air', 'Moon Safari')]


def test_youtube_music_when_apple_music_lacks_the_album(monkeypatch):
    _asked, catalogues = lookup(monkeypatch, [], youtube=['La Femme'])
    (edition,), partial = album_completion.find_editions(
        'Air', 'Moon Safari', catalogues
    )
    assert (edition['source'], partial) == ('youtube', False)


def test_apple_music_not_answering_is_not_an_answer(monkeypatch):
    offline = ValueError('Could not reach Apple Music')
    _asked, catalogues = lookup(monkeypatch, offline, youtube=['La Femme'])
    editions, partial = album_completion.find_editions(
        'Air', 'Moon Safari', catalogues
    )
    assert (len(editions), partial) == (1, True)
    _asked, catalogues = lookup(monkeypatch, offline)
    with pytest.raises(album_completion.LookupFailed, match='Apple Music'):
        album_completion.find_editions('Air', 'Moon Safari', catalogues)


def test_deezer_closing_while_an_album_is_read(monkeypatch):
    def read(_album_id):
        raise DeezerClosed()

    _asked, catalogues = lookup(monkeypatch, [apple_album('1', 'La Femme')])
    catalogues.search_deezer = lambda *_a: [
        {'album_id': '9', 'name': 'Moon Safari', 'artist': 'Air'}
    ]
    catalogues.read_deezer = read
    (edition,), partial = album_completion.find_editions(
        'Air', 'Moon Safari', catalogues
    )
    assert (edition['source'], partial) == ('applemusic', False)


# ── Clips, broken songs, artist profiles ────────────────────────────────


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(search_routes.router)
    return TestClient(app, raise_server_exceptions=False)


def test_a_clip_comes_from_apple_music(monkeypatch, client):
    monkeypatch.setattr(
        apple_catalogue,
        'find_track_preview',
        lambda artist, title, seconds: f'https://a/{artist}/{title}/{seconds}',
    )
    params = {'artist': 'Air', 'title': 'Roads', 'duration': 9}
    answer = client.get('/api/preview', params=params)
    assert answer.json() == {'preview_url': 'https://a/Air/Roads/9.0'}
    monkeypatch.setattr(apple_catalogue, 'find_track_preview', refuse)
    assert client.get('/api/preview', params=params).status_code == 503


def test_a_broken_song_is_looked_up_on_apple_music(monkeypatch):
    monkeypatch.setattr(
        apple_catalogue, 'find_track', lambda t, a: {'name': t, 'artist': a}
    )
    found = {'name': 'Roads', 'artist': 'Portishead'}
    assert doctor_routes._find_track('Roads', 'Portishead') == found
    deezer_access.reset()
    monkeypatch.setattr(deezer, 'find_track', lambda _t, _a: None)
    assert doctor_routes._find_track('Roads', 'Portishead') is None


def test_a_new_artist_still_gets_a_profile(monkeypatch):
    monkeypatch.setattr(
        artist_profile.apple_music, 'lookup_artist_id', lambda _n: '1'
    )
    monkeypatch.setattr(
        artist_profile.apple_music,
        'fetch_artist_full',
        lambda _i, _l: {
            'origin': 'Bristol',
            'born_or_formed': '1991',
            'genre': 'Electronic',
            'is_group': True,
            'banner_bg_color': '',
            'applemusic_id': 'portishead/1',
            'bio_html': 'A band.',
        },
    )
    monkeypatch.setattr(artist_profile, '_spotify_id_from_name', lambda _n: '')
    for known in ('', '35'):
        monkeypatch.setattr(deezer, 'fetch_artist_full', refuse)
        profile = {
            'platforms_id': {'deezer': known},
            'social': {},
            'related_artists': [],
            'bio': '',
        }
        artist_profile._fill_profile(
            profile, 'Portishead', 'en', 'auto', strict=True
        )
        assert (profile['bio'], profile['origin']) == ('A band.', 'Bristol')


def test_the_edit_window_says_why_deezer_has_no_biography(tmp_path):
    with pytest.raises(ValueError, match='closed its public API'):
        artist_profile.preview_bio(tmp_path, 'Portishead', 'en', 'deezer')


# ── Links, playlists, Deemix ────────────────────────────────────────────


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv('DOWNTIFY_DISABLE_AUTH', '1')
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path / 'data')
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', tmp_path / 'downloads')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(tmp_path))
    # build_app sets these on the shared state; put them back afterwards.
    for name in ('auth', 'activity', 'identity', 'downloader', 'settings'):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name)
        )
    return TestClient(web_app.build_app(), raise_server_exceptions=False)


@pytest.mark.parametrize('kind', ['track', 'album', 'playlist', 'artist'])
def test_a_deezer_link_says_it_no_longer_opens(app, kind):
    link = {'url': f'https://www.deezer.com/{kind}/3135556'}
    routes = ['/api/url/resolve', '/api/song/url']
    if kind == 'artist':
        routes.append('/api/artists/top_songs/url')
    for route in routes:
        answer = app.get(route, params=link)
        assert (route, answer.status_code) == (route, 410)
        assert answer.json() == {'detail': deezer_access.LINK_MESSAGE}
    if kind == 'playlist':
        with pytest.raises(DeezerClosed):
            asyncio.run(monitor_routes._resolve_watch_target(link['url']))


def test_a_watched_deezer_playlist_says_why_it_stopped():
    why = watch_reads.reason(str(DeezerClosed()))
    assert 'closed its public API' in why
    assert 'The songs you have stay' in why


class DeemixServer:
    def __init__(self, *rows):
        self.rows = list(rows)
        self.terms = []

    def request(self, _method, route, params):
        assert route == 'search'
        self.terms.append(params['term'])
        return {'data': self.rows}


def test_deemix_finds_the_recording_by_its_own_search():
    wanted = {'id': 777, 'title': 'Tum Hi Ho'}
    server = DeemixServer({'id': 1}, wanted)
    song = {**SONG, 'song_id': 'deezer-777'}
    assert deemix._catalog_track(server, song) == wanted
    assert server.terms == ['Arijit Singh Tum Hi Ho']
    # Another recording is never taken for it.
    assert deemix._catalog_track(DeemixServer({'id': 1}), song) is None
    assert deemix._catalog_track(server, {'song_id': 'deezer-777'}) is None
