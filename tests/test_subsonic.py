"""The Subsonic API (issue #792): app passwords, the library index, the
wire format and the /rest routes. Offline: the library is a few fake
files fed to the sync feed, YouTube Music is stubbed."""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from downtify.auth.core import AuthStore
from downtify.core import paths as core_paths
from downtify.library.sync import public_row
from downtify.services import state as app_state
from downtify.services import subsonic as subsonic_service
from downtify.subsonic import protocol
from downtify.subsonic.credentials import (
    SubsonicCredentials,
    decode_password,
)
from downtify.subsonic.index import (
    ALBUM_PREFIX,
    ARTIST_PREFIX,
    LibraryIndex,
    artist_id_for,
    index_letter,
    sort_name,
)
from downtify.subsonic.store import SubsonicStore
from downtify.subsonic.views import Viewer, online_song
from downtify.web import app as web_app
from downtify.web.routes import subsonic as subsonic_routes


def _row(song_id: str, file: str, **kw: Any) -> dict[str, Any]:
    entry = {
        'file': file,
        'title': kw.pop('title', Path(file).stem),
        'artist': kw.pop('artist', 'Portishead'),
        'album': kw.pop('album', 'Dummy'),
        'track_number': kw.pop('track_number', 1),
        'year': kw.pop('year', '1994'),
        'genre': kw.pop('genre', 'Trip hop'),
        'duration': 200.0,
        'codec': 'mp3',
        'bitrate': 320000,
        'has_cover': kw.pop('has_cover', True),
        'added': kw.pop('added', 1_700_000_000),
        'size': 1000,
        **kw,
    }
    return {'id': song_id, **public_row(entry)}


# ── App passwords ───────────────────────────────────────────────────────


@pytest.fixture
def credentials(tmp_path):
    store = AuthStore(tmp_path / 'auth.db', tmp_path / '.auth_secret')
    return SubsonicCredentials(store, tmp_path / '.subsonic_secret')


def test_app_password_works_three_ways(credentials):
    store = credentials.store
    admin = store.users.by_username('admin')
    device, password = credentials.create(admin['id'], 'Symfonium')
    assert device['platform'] == 'Subsonic'
    assert len(password) == 24

    found = credentials.check_password('ADMIN', password)
    assert found['user_id'] == admin['id']
    assert found['device_id'] == device['id']
    salt = 'c19b2d'
    token = hashlib.md5((password + salt).encode()).hexdigest()
    assert credentials.check_token('admin', token, salt)['username'] == (
        'admin'
    )
    assert credentials.check_api_key(password)['user_id'] == admin['id']

    assert credentials.check_password('admin', 'downtify') is None
    assert credentials.check_token('admin', token, 'other') is None
    assert credentials.check_api_key('nope') is None
    assert credentials.check_password('someone', password) is None


def test_revoking_the_device_stops_the_password(credentials):
    admin = credentials.store.users.by_username('admin')
    device, password = credentials.create(admin['id'], 'DSub')
    assert credentials.check_password('admin', password)
    credentials.store.revoke_device(device['id'])
    assert credentials.check_password('admin', password) is None
    assert credentials.check_api_key(password) is None


def test_the_database_alone_does_not_give_the_password_away(credentials):
    admin = credentials.store.users.by_username('admin')
    _device, password = credentials.create(admin['id'], 'Feishin')
    with credentials.store.db.connect() as conn:
        row = conn.execute('SELECT * FROM subsonic_passwords').fetchone()
    assert password not in str(dict(row))


def test_decode_password():
    assert decode_password('sesame') == 'sesame'
    assert decode_password('enc:736573616d65') == 'sesame'
    assert not decode_password('enc:zz')


# ── Stars, ratings and the play queue ───────────────────────────────────


def test_store_stars_ratings_and_queue(tmp_path):
    store = SubsonicStore(tmp_path / 'lib.db')
    store.star(1, 'album', 'al-x')
    first = store.annotations(1)[('album', 'al-x')]['starred']
    store.star(1, 'album', 'al-x')
    assert store.annotations(1)[('album', 'al-x')]['starred'] == first
    store.set_rating(1, 'album', 'al-x', 4)
    store.unstar(1, 'album', 'al-x')
    assert store.annotations(1)[('album', 'al-x')] == {
        'starred': '',
        'rating': 4,
    }
    store.set_rating(1, 'album', 'al-x', 0)
    assert store.annotations(1) == {}
    assert store.annotations(2) == {}

    store.save_queue(1, ['t1', 't2'], 't2', 1500, 'DSub')
    saved = store.queue(1)
    assert saved['ids'] == ['t1', 't2']
    assert saved['current'] == 't2'
    assert saved['position_ms'] == 1500
    store.save_queue(1, [])
    assert store.queue(1) is None


# ── The index ───────────────────────────────────────────────────────────


def _index() -> LibraryIndex:
    return LibraryIndex([
        _row('t1', 'a/Roads.mp3', track_number=2),
        _row('t2', 'a/Numb.mp3', track_number=1),
        _row(
            't3',
            'b/Song.mp3',
            artist='The Beatles',
            album='Help!',
            genre='Rock; Pop',
            year='1965',
        ),
        _row('t4', 'c/Loose.mp3', artist='Nora Vale, Kenji Aoki', album=''),
    ])


def test_index_groups_like_the_library():
    index = _index()
    portishead = artist_id_for('Portishead')
    assert portishead in index.artists
    album = index.artists[portishead].albums[0]
    assert album.id.startswith(ALBUM_PREFIX)
    assert [s['id'] for s in album.songs] == ['t2', 't1']
    assert album.year == 1994
    # A song without an album gets an unknown album of its artist.
    loose = index.albums[index.album_of['t4']]
    assert loose.name == '[Unknown album]'
    # A guest has no artist page but can be opened.
    kenji = artist_id_for('Kenji Aoki')
    assert kenji not in index.artists
    assert index.artist(kenji).albums == [loose]
    assert [g['value'] for g in index.genres()] == ['Pop', 'Rock', 'Trip hop']


def test_sorting_and_letters_skip_articles():
    assert sort_name('The Beatles') == 'beatles'
    assert index_letter('The Beatles') == 'B'
    assert index_letter('2Pac') == '#'


def test_search_matches_every_word_and_lists_all_for_empty():
    index = _index()
    _artists, _albums, songs = index.search('portishead roads')
    assert [s['id'] for s in songs] == ['t1']
    artists, albums, songs = index.search('""')
    assert len(songs) == 4
    assert len(albums) == 3


def test_views_fill_the_subsonic_objects():
    index = _index()
    viewer = Viewer(
        index,
        liked={'a/Roads.mp3': '2026-12-01T10:00:00+00:00'},
        plays={'portishead|roads': (3, '2026-12-02T10:00:00+00:00')},
    )
    song = viewer.song(index.songs['t1'])
    assert song['isDir'] is False
    assert song['bitRate'] == 320
    assert song['suffix'] == 'mp3'
    assert song['contentType'] == 'audio/mpeg'
    assert song['starred'] == '2026-12-01T10:00:00Z'
    assert song['playCount'] == 3
    assert song['albumId'] == index.album_of['t1']
    assert song['artistId'].startswith(ARTIST_PREFIX)
    album = viewer.album(index.albums[index.album_of['t1']], with_songs=True)
    assert album['songCount'] == 2
    assert album['playCount'] == 3
    assert [s['id'] for s in album['song']] == ['t2', 't1']


def test_online_song():
    child = online_song({
        'song_id': 'dQw4w9WgXcQ',
        'name': 'Never Gonna Give You Up',
        'artists': ['Rick Astley'],
        'duration': 213,
    })
    assert child['id'] == 'yt-dQw4w9WgXcQ'
    assert child['coverArt'] == 'yt-dQw4w9WgXcQ'
    assert online_song({'song_id': '', 'name': 'x'}) is None


# ── Wire format ─────────────────────────────────────────────────────────


def test_xml_and_json_rendering():
    document = protocol.envelope({
        'album': {
            'id': 'al-1',
            'starred': None,
            'isDir': True,
            'song': [{'id': 't1'}, {'id': 't2'}],
        },
        'lyrics': {'artist': 'A & B', 'value': 'la <la>'},
    })
    body, media = protocol.render(document)
    assert media.startswith('text/xml')
    root = ET.fromstring(body)
    ns = {'s': protocol.XML_NAMESPACE}
    assert root.get('status') == 'ok'
    assert root.get('openSubsonic') == 'true'
    album = root.find('s:album', ns)
    assert album.get('isDir') == 'true'
    assert album.get('starred') is None
    assert [s.get('id') for s in album.findall('s:song', ns)] == ['t1', 't2']
    assert root.find('s:lyrics', ns).text == 'la <la>'

    body, media = protocol.render(document, 'json')
    assert media == 'application/json'
    assert b'"subsonic-response"' in body
    body, _media = protocol.render(document, 'jsonp', 'cb')
    assert body.startswith(b'cb(')
    body, _media = protocol.render(document, 'jsonp', 'alert(1)//')
    assert body.startswith(b'callback(')


def test_lrc_lines():
    lines = subsonic_routes._lrc_lines(
        '[ar:X]\n[offset:500]\n[00:01.50][00:03.00]Hello\n[00:02.2]World'
    )
    assert lines == [
        {'start': 1000, 'value': 'Hello'},
        {'start': 1700, 'value': 'World'},
        {'start': 2500, 'value': 'Hello'},
    ]


# ── Over HTTP ───────────────────────────────────────────────────────────


@pytest.fixture
def app_dirs(tmp_path, monkeypatch):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>')
    downloads = tmp_path / 'downloads'
    data = tmp_path / 'data'
    downloads.mkdir()
    data.mkdir()
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', downloads)
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', data)
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    # No event loop of an earlier test's app: the WebSocket announcements
    # (likes, library changed) are skipped instead of scheduled on it.
    monkeypatch.setattr(app_state.state, 'loop', None)
    for name in (
        'auth',
        'activity',
        'identity',
        'downloader',
        'settings',
        'library_sync',
        'transcoder',
        'cover_thumbs',
        'likes',
        'discover',
        'metadata_cache',
        'track_index',
        'playlist_catalog',
        'play_history',
        'subsonic',
        'subsonic_credentials',
    ):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name, None)
        )
    monkeypatch.setattr(subsonic_service, '_last_refresh', 0.0)
    subsonic_service._indexes.clear()
    # Never YouTube Music for real.
    monkeypatch.setattr(
        subsonic_routes.providers, 'search_songs', lambda q, limit: []
    )
    return downloads, data


def _entry(file: str, **kw: Any) -> dict[str, Any]:
    entry = {
        'file': file,
        'title': kw.pop('title', Path(file).stem),
        'artist': kw.pop('artist', 'Portishead'),
        'album': kw.pop('album', 'Dummy'),
        'album_artist': '',
        'track_number': kw.pop('track_number', 1),
        'year': '1994',
        'genre': 'Trip hop',
        'duration': 200.0,
        'codec': 'mp3',
        'bitrate': 320000,
        'sample_rate': 44100,
        'channels': 2,
        'has_cover': False,
        'added': 1_700_000_000,
        'size': 4,
        'playlists': [],
    }
    entry.update(kw)
    return entry


@pytest.fixture
def library(app_dirs, monkeypatch):
    downloads, _data = app_dirs
    entries = [
        _entry('Portishead/Dummy/Roads.mp3', track_number=2),
        _entry('Portishead/Dummy/Numb.mp3', track_number=1),
        _entry('Orsa/Lights/Lights.mp3', artist='Orsa', album='Lights'),
    ]
    for entry in entries:
        path = downloads / entry['file']
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'ID3x')
    monkeypatch.setattr(
        subsonic_service, 'list_library_entries', lambda _ctx: entries
    )
    return entries


@pytest.fixture
def client(app_dirs):
    _downloads, data = app_dirs
    app = web_app.build_app()
    web_app._open_library_stores(data / 'downtify_monitor.db')
    return TestClient(app)


@pytest.fixture
def password(client):
    client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    made = client.post('/api/auth/subsonic', json={'name': 'Symfonium'})
    assert made.status_code == 200, made.text
    body = made.json()
    assert body['username'] == 'admin'
    client.cookies.clear()
    return body['password']


def _get(
    client, method: str, password: str, *, ok: bool = True, **params: Any
) -> dict:
    query = {
        'u': 'admin',
        'p': password,
        'v': '1.16.1',
        'c': 'test',
        'f': 'json',
        **params,
    }
    response = client.get(f'/rest/{method}', params=query)
    assert response.status_code == 200, response.text
    body = response.json()['subsonic-response']
    if ok:
        assert body['status'] == 'ok', (method, body.get('error'))
    return body


def test_extensions_need_no_sign_in(client):
    response = client.get('/rest/getOpenSubsonicExtensions.view?f=json')
    body = response.json()['subsonic-response']
    assert body['status'] == 'ok'
    names = {e['name'] for e in body['openSubsonicExtensions']}
    assert {'apiKeyAuthentication', 'formPost', 'songLyrics'} <= names


def test_ping_signs_in_every_way(client, password):
    assert _get(client, 'ping', password)['status'] == 'ok'
    salt = 'abc123'
    token = hashlib.md5((password + salt).encode()).hexdigest()
    body = client.get(
        '/rest/ping.view',
        params={'u': 'admin', 't': token, 's': salt, 'v': '1.13.0', 'c': 'x'},
    )
    root = ET.fromstring(body.content)
    assert root.get('status') == 'ok'
    hexed = 'enc:' + password.encode().hex()
    assert _get(client, 'ping', hexed)['status'] == 'ok'
    by_key = client.get(
        '/rest/tokenInfo', params={'apiKey': password, 'f': 'json'}
    ).json()['subsonic-response']
    assert by_key['tokenInfo']['username'] == 'admin'
    posted = client.post(
        '/rest/ping',
        data={'u': 'admin', 'p': password, 'f': 'json', 'c': 'x'},
    ).json()['subsonic-response']
    assert posted['status'] == 'ok'


def test_wrong_or_conflicting_credentials(client, password):
    wrong = _get(client, 'ping', 'downtify', ok=False)
    assert wrong['status'] == 'failed'
    assert wrong['error']['code'] == protocol.WRONG_CREDENTIALS
    both = client.get(
        '/rest/ping',
        params={'apiKey': password, 'u': 'admin', 'f': 'json'},
    ).json()['subsonic-response']
    assert both['error']['code'] == protocol.CONFLICTING_AUTH
    bad_key = client.get(
        '/rest/ping', params={'apiKey': 'nope', 'f': 'json'}
    ).json()['subsonic-response']
    assert bad_key['error']['code'] == protocol.INVALID_API_KEY
    none = client.get('/rest/ping', params={'f': 'json'}).json()
    assert none['subsonic-response']['error']['code'] == (
        protocol.MISSING_PARAMETER
    )


def test_turned_off(client, password):
    app_state.state.settings[subsonic_service.ENABLED_SETTING] = False
    try:
        body = _get(client, 'ping', password, ok=False)
        assert body['error']['code'] == protocol.NOT_AUTHORIZED
    finally:
        app_state.state.settings.pop(subsonic_service.ENABLED_SETTING)


def test_browse_the_library(client, password, library):
    artists = _get(client, 'getArtists', password)['artists']
    letters = {i['name']: i['artist'] for i in artists['index']}
    assert {a['name'] for a in letters['P']} == {'Portishead'}
    portishead = letters['P'][0]

    artist = _get(client, 'getArtist', password, id=portishead['id'])
    album = artist['artist']['album'][0]
    assert album['name'] == 'Dummy'
    assert album['songCount'] == 2

    full = _get(client, 'getAlbum', password, id=album['id'])['album']
    assert [s['title'] for s in full['song']] == ['Numb', 'Roads']
    song = full['song'][1]
    assert _get(client, 'getSong', password, id=song['id'])['song'][
        'title'
    ] == ('Roads')

    folder = _get(client, 'getMusicDirectory', password, id=album['id'])
    assert len(folder['directory']['child']) == 2
    newest = _get(client, 'getAlbumList2', password, type='newest', size=5)
    assert len(newest['albumList2']['album']) == 2
    found = _get(client, 'search3', password, query='roads')
    assert [s['title'] for s in found['searchResult3']['song']] == ['Roads']
    every = _get(client, 'search3', password, query='""', songCount=500)
    assert len(every['searchResult3']['song']) == 3
    genres = _get(client, 'getGenres', password)['genres']['genre']
    assert genres == [{'value': 'Trip hop', 'songCount': 3, 'albumCount': 2}]

    streamed = client.get(
        '/rest/stream',
        params={'u': 'admin', 'p': password, 'id': song['id'], 'c': 'x'},
    )
    assert streamed.status_code == 200
    assert streamed.content == b'ID3x'
    assert streamed.headers['content-type'] == 'audio/mpeg'

    missing = _get(client, 'getAlbum', password, id='al-nope', ok=False)
    assert missing['error']['code'] == protocol.NOT_FOUND


def test_star_is_a_like_and_scrobble_counts(client, password, library):
    album = _get(client, 'getAlbumList2', password, type='alphabeticalByName')
    dummy = next(
        a for a in album['albumList2']['album'] if a['name'] == 'Dummy'
    )
    songs = _get(client, 'getAlbum', password, id=dummy['id'])['album']['song']
    roads = next(s for s in songs if s['title'] == 'Roads')

    assert _get(client, 'star', password, id=roads['id'])['status'] == 'ok'
    _get(client, 'star', password, albumId=dummy['id'])
    starred = _get(client, 'getStarred2', password)['starred2']
    assert [s['id'] for s in starred['song']] == [roads['id']]
    assert [a['id'] for a in starred['album']] == [dummy['id']]
    assert app_state.state.likes.paths() == ['Portishead/Dummy/Roads.mp3']

    _get(client, 'unstar', password, id=roads['id'])
    assert app_state.state.likes.paths() == []

    _get(client, 'scrobble', password, id=roads['id'], time=1_764_000_000_000)
    again = _get(client, 'getSong', password, id=roads['id'])['song']
    assert again['playCount'] == 1
    frequent = _get(client, 'getAlbumList2', password, type='frequent')
    assert [a['id'] for a in frequent['albumList2']['album']] == [dummy['id']]

    _get(client, 'scrobble', password, id=roads['id'], submission='false')
    playing = _get(client, 'getNowPlaying', password)['nowPlaying']['entry']
    assert playing[0]['id'] == roads['id']
    assert playing[0]['username'] == 'admin'


def test_playlists(client, password, library):
    songs = _get(client, 'search3', password, query='""')['searchResult3'][
        'song'
    ]
    ids = [s['id'] for s in songs]
    made = client.get(
        '/rest/createPlaylist',
        params=[
            ('u', 'admin'),
            ('p', password),
            ('f', 'json'),
            ('c', 'x'),
            ('name', 'Road trip'),
            ('songId', ids[0]),
            ('songId', ids[1]),
        ],
    ).json()['subsonic-response']
    assert made['status'] == 'ok', made
    playlist = made['playlist']
    assert playlist['name'] == 'Road trip'
    assert [s['id'] for s in playlist['entry']] == ids[:2]
    assert playlist['readonly'] is False

    _get(
        client,
        'updatePlaylist',
        password,
        playlistId=playlist['id'],
        songIndexToRemove=0,
        songIdToAdd=ids[2],
    )
    got = _get(client, 'getPlaylist', password, id=playlist['id'])
    assert [s['id'] for s in got['playlist']['entry']] == [ids[1], ids[2]]
    listed = _get(client, 'getPlaylists', password)['playlists']['playlist']
    assert playlist['id'] in {p['id'] for p in listed}

    assert _get(client, 'deletePlaylist', password, id=playlist['id'])[
        'status'
    ] == ('ok')
    gone = _get(client, 'getPlaylist', password, id=playlist['id'], ok=False)
    assert gone['error']['code'] == protocol.NOT_FOUND


def test_play_queue_and_user(client, password, library):
    songs = _get(client, 'search3', password, query='""')['searchResult3'][
        'song'
    ]
    _get(
        client,
        'savePlayQueue',
        password,
        id=songs[0]['id'],
        current=songs[0]['id'],
        position=4200,
    )
    queue = _get(client, 'getPlayQueue', password)['playQueue']
    assert queue['current'] == songs[0]['id']
    assert queue['position'] == 4200
    assert queue['changedBy'] == 'test'
    user = _get(client, 'getUser', password, username='admin')['user']
    assert user['adminRole'] is True
    assert user['streamRole'] is True


def test_online_results_play_and_download(
    client, password, library, monkeypatch
):
    found = [
        {
            'song_id': 'dQw4w9WgXcQ',
            'name': 'Glory Box',
            'artists': ['Portishead'],
            'album_name': 'Dummy',
            'duration': 300,
            'cover_url': '',
        },
        {
            # Already in the library: left out.
            'song_id': 'aaaaaaaaaaa',
            'name': 'Roads',
            'artists': ['Portishead'],
            'duration': 300,
        },
    ]
    monkeypatch.setattr(
        subsonic_routes.providers, 'search_songs', lambda q, limit: found
    )
    result = _get(client, 'search3', password, query='portishead')
    songs = result['searchResult3']['song']
    assert [s['id'] for s in songs][-1] == 'yt-dQw4w9WgXcQ'
    assert sum(s['id'].startswith('yt-') for s in songs) == 1
    assert _get(client, 'getSong', password, id='yt-dQw4w9WgXcQ')['song'][
        'title'
    ] == ('Glory Box')

    # Turned off: library only.
    app_state.state.settings[subsonic_service.ONLINE_SETTING] = False
    try:
        result = _get(client, 'search3', password, query='portishead')
        assert not any(
            s['id'].startswith('yt-') for s in result['searchResult3']['song']
        )
    finally:
        app_state.state.settings.pop(subsonic_service.ONLINE_SETTING)
