"""HTTP routes: the Subsonic API (``/rest/<method>``, issue #792).

Lets Subsonic and OpenSubsonic apps (Symfonium, Feishin, DSub,
Substreamer, Tempo, Amperfy, play:Sub...) browse and play the library,
star songs (a star is a like), keep playlists, scrobble plays to the
Stats page, and - while *Search YouTube Music too* is on - find songs
that aren't downloaded yet and play them straight away. Starring such a
song downloads it.

* Every method answers at ``/rest/<name>`` and ``/rest/<name>.view``,
  by GET or by a form POST (OpenSubsonic ``formPost``), in XML (the
  default), JSON (``f=json``) or JSONP (``f=jsonp&callback=``).
* An app signs in with the account's username and a Subsonic **app
  password** made in Settings > Apps (``u`` + ``p``, ``p=enc:<hex>``,
  or ``t`` + ``s``), or with the password alone as an OpenSubsonic
  ``apiKey`` - see :mod:`downtify.subsonic.credentials`. A Downtify
  account password doesn't work here.
* The account sees what it sees in the web app (what an admin hid is
  left out; with *Each user has their own library*, its own songs);
  only an admin's app password manages nothing more than a user's:
  accounts and settings stay in the web app.

The middleware lets ``/rest/`` through (``PUBLIC`` in
:data:`downtify.auth.core.RULES`): the credentials are Subsonic's own,
checked here, and errors are Subsonic errors (HTTP 200 with
``status="failed"``), which is what the apps expect.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from loguru import logger

from downtify.auth.core import (
    CLIENT,
    PUBLIC,
    Principal,
    RateLimiter,
    client_ip,
    open_principal,
)
from downtify.discovery.artist_photo_proxy import fetch_photo_at
from downtify.library import library_only
from downtify.library.catalog import song_key
from downtify.player import stream as stream_player
from downtify.player.transcode import (
    FORMATS,
    TranscodeError,
    normalize_bitrate,
    serve_original,
)
from downtify.playlists.likes import is_liked_playlist
from downtify.playlists.manual import (
    ManualPlaylistError,
    create_manual_playlist,
    edit_manual_playlist,
)
from downtify.services import activity as activity_service
from downtify.services import downloads as download_service
from downtify.services import ownership, quota
from downtify.services import state as app_state
from downtify.services import subsonic as service
from downtify.services.state import state
from downtify.sources import providers
from downtify.subsonic import protocol
from downtify.subsonic.credentials import (
    SubsonicCredentials,
    decode_password,
)
from downtify.subsonic.index import (
    ALBUM_PREFIX,
    ARTIST_PREFIX,
    IGNORED_ARTICLES,
    ONLINE_PREFIX,
    PLAYLIST_PREFIX,
    Album,
    LibraryIndex,
    genres_of,
    index_letter,
    playlist_id_for,
    sort_name,
    year_of,
)
from downtify.subsonic.protocol import SubsonicError, missing, not_found
from downtify.subsonic.views import (
    Viewer,
    content_type,
    iso,
    iso_from_epoch,
    online_song,
)
from downtify.tagging.lyrics import read_track_lyrics
from downtify.web import deps
from downtify.web.routes import files as files_routes
from downtify.web.routes import likes as likes_routes
from downtify.web.routes import playlists as playlists_routes

router = APIRouter()

#: Most items one list answer holds (``size``, ``count``...).
MAX_LIST = 500
#: The one music folder: the whole library.
MUSIC_FOLDER = {'id': 1, 'name': 'Music'}
#: Methods answered without signing in (OpenSubsonic says so).
_PUBLIC_METHODS = frozenset({'getOpenSubsonicExtensions'})
#: YouTube Music songs added to a search's first page of songs.
ONLINE_RESULTS = 10
#: Failed sign-ins per address before it waits (like the web sign-in).
_limiter = RateLimiter(limit=20, window=300.0)
_LRC_TIME = re.compile(r'\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]')
_LRC_OFFSET = re.compile(r'^\[offset:\s*([+-]?\d+)\s*\]', re.I)

Handler = Callable[['Call'], Awaitable[Any]]
_HANDLERS: dict[str, Handler] = {}


def method(*names: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        for name in names:
            _HANDLERS[name] = handler
        return handler

    return register


# ── Parameters and the call ─────────────────────────────────────────────


class Params:
    """A request's parameters: query string and, for a form POST, body.
    A name may repeat (``id=1&id=2``)."""

    def __init__(self, items: list[tuple[str, str]]) -> None:
        self._items = items

    def get(self, name: str, default: str = '') -> str:
        for key, value in self._items:
            if key == name:
                return value
        return default

    def all(self, name: str) -> list[str]:
        return [value for key, value in self._items if key == name and value]

    def has(self, name: str) -> bool:
        return any(key == name for key, _value in self._items)

    def required(self, name: str) -> str:
        value = self.get(name)
        if not value:
            raise missing(name)
        return value

    def int(self, name: str, default: int = 0) -> int:
        raw = self.get(name).strip()
        if not raw:
            return default
        try:
            return int(float(raw))
        except ValueError as exc:
            raise SubsonicError(
                protocol.GENERIC, f'Not a number: {name}'
            ) from exc

    def bool(self, name: str, default: bool = False) -> bool:
        raw = self.get(name).strip().lower()
        if not raw:
            return default
        return raw in {'true', '1', 'yes'}

    def size(self, name: str, default: int) -> int:
        return max(0, min(self.int(name, default), MAX_LIST))


@dataclass
class Call:
    request: Request
    params: Params
    principal: Principal
    #: The method called (``getArtistInfo2``).
    name: str = ''
    _index: Optional[LibraryIndex] = None
    _viewer: Optional[Viewer] = None

    @property
    def user_id(self) -> int:
        return self.principal.user_id

    @property
    def client(self) -> str:
        return self.params.get('c')[:100] or 'Subsonic app'

    async def index(self) -> LibraryIndex:
        if self._index is None:
            self._index = await asyncio.to_thread(
                service.library_index, self.request
            )
        return self._index

    async def viewer(self) -> Viewer:
        if self._viewer is None:
            index = await self.index()
            self._viewer = await asyncio.to_thread(
                service.viewer, self.request, index
            )
        return self._viewer

    async def song_row(self, song_id: str) -> dict[str, Any]:
        row = (await self.index()).songs.get(song_id)
        if row is None:
            raise not_found('Song')
        return row


async def _params(request: Request) -> Params:
    items = list(request.query_params.multi_items())
    if request.method == 'POST':
        kind = request.headers.get('content-type', '').split(';')[0]
        if kind.strip().lower() == 'application/x-www-form-urlencoded':
            body = await request.body()
            if len(body) > 1_000_000:
                raise SubsonicError(protocol.GENERIC, 'Request too large')
            items += parse_qsl(
                body.decode('utf-8', 'replace'), keep_blank_values=True
            )
    return Params(items)


def _answer(
    params: Params, document: dict[str, Any], status: int = 200
) -> Response:
    body, media = protocol.render(
        document, params.get('f', 'xml'), params.get('callback')
    )
    return Response(
        content=body,
        status_code=status,
        media_type=media,
        headers={'Cache-Control': 'no-store'},
    )


# ── Signing in ──────────────────────────────────────────────────────────


def _credentials() -> SubsonicCredentials:
    if state.subsonic_credentials is None:
        raise SubsonicError(protocol.GENERIC, 'Starting up')
    return state.subsonic_credentials


def _principal(found: dict[str, Any]) -> Principal:
    return Principal(
        'subsonic',
        CLIENT,
        found['device_id'],
        int(found['user_id']),
        found['username'],
        found['role'],
    )


def _sign_in(request: Request, params: Params) -> Principal:
    """Who the app is, from ``apiKey``, ``u`` + ``p`` or ``u`` + ``t`` +
    ``s``; a :class:`SubsonicError` otherwise."""

    store = state.auth
    if store is None:
        raise SubsonicError(protocol.GENERIC, 'Starting up')
    ip = client_ip(request.scope, deps.TRUSTED_PROXIES)
    api_key = params.get('apiKey')
    user = params.get('u')
    has_secret = any(params.has(k) for k in ('p', 't', 's'))
    if api_key and (user or has_secret):
        raise SubsonicError(
            protocol.CONFLICTING_AUTH,
            'Send either apiKey or a username and password, not both',
        )
    if not api_key and not user and store.auth_disabled:
        principal = open_principal(store)
        if principal is not None:
            return principal
    if not api_key and not user:
        raise missing('u')
    if _limiter.retry_after(ip):
        raise SubsonicError(
            protocol.WRONG_CREDENTIALS,
            'Too many failed sign-ins: try again in a few minutes',
        )
    credentials = _credentials()
    found: Optional[dict[str, Any]]
    if api_key:
        found = credentials.check_api_key(api_key, ip)
        if found is None:
            _limiter.fail(ip)
            raise SubsonicError(protocol.INVALID_API_KEY, 'Invalid API key')
        return _principal(found)
    if params.get('t') or params.get('s'):
        found = credentials.check_token(
            user, params.get('t'), params.get('s'), ip
        )
    elif params.has('p'):
        found = credentials.check_password(
            user, decode_password(params.get('p')), ip
        )
    else:
        raise missing('p')
    if found is None:
        if store.auth_disabled:
            principal = open_principal(store)
            if principal is not None:
                return principal
        _limiter.fail(ip)
        raise SubsonicError(
            protocol.WRONG_CREDENTIALS,
            'Wrong username or password. Use a Subsonic app password from '
            'Settings > Apps in Downtify, not your account password.',
        )
    _limiter.reset(ip)
    return _principal(found)


@router.api_route('/rest/{name}', methods=['GET', 'POST'])
async def subsonic_endpoint(name: str, request: Request) -> Response:
    """Every Subsonic method; see the module docstring."""

    params = Params(list(request.query_params.multi_items()))
    try:
        params = await _params(request)
        method_name = name[:-5] if name.endswith('.view') else name
        handler = _HANDLERS.get(method_name)
        if method_name in _PUBLIC_METHODS and handler is not None:
            anyone = Principal('public', PUBLIC)
            return await _respond(
                handler, request, params, anyone, method_name
            )
        if not service.enabled():
            raise SubsonicError(
                protocol.NOT_AUTHORIZED,
                'The Subsonic API is turned off on this server',
            )
        principal = await asyncio.to_thread(_sign_in, request, params)
        request.scope.setdefault('state', {})['principal'] = principal
        if handler is None:
            raise SubsonicError(
                protocol.GENERIC, f'Not supported: {method_name}'
            )
        return await _respond(handler, request, params, principal, method_name)
    except SubsonicError as exc:
        return _answer(params, protocol.envelope(error=exc))


async def _respond(
    handler: Handler,
    request: Request,
    params: Params,
    principal: Principal,
    name: str,
) -> Response:
    call = Call(request, params, principal, name)
    try:
        result = await handler(call)
    except SubsonicError:
        raise
    except HTTPException as exc:
        code = {
            404: protocol.NOT_FOUND,
            403: protocol.NOT_AUTHORIZED,
            401: protocol.NOT_AUTHORIZED,
        }.get(exc.status_code, protocol.GENERIC)
        raise SubsonicError(code, str(exc.detail)) from exc
    except Exception as exc:
        logger.exception('Subsonic {} failed', request.url.path)
        raise SubsonicError(protocol.GENERIC, 'Server error') from exc
    if isinstance(result, Response):
        return result
    return _answer(params, protocol.envelope(result))


# ── System ──────────────────────────────────────────────────────────────


@method('ping')
async def ping(call: Call) -> dict[str, Any]:
    return {}


@method('getLicense')
async def get_license(call: Call) -> dict[str, Any]:
    return {'license': {'valid': True}}


@method('getOpenSubsonicExtensions')
async def get_extensions(call: Call) -> dict[str, Any]:
    return {
        'openSubsonicExtensions': [
            {'name': 'apiKeyAuthentication', 'versions': [1]},
            {'name': 'formPost', 'versions': [1]},
            {'name': 'songLyrics', 'versions': [1]},
        ]
    }


@method('tokenInfo')
async def token_info(call: Call) -> dict[str, Any]:
    return {'tokenInfo': {'username': call.principal.username}}


async def _scan_status(call: Call) -> dict[str, Any]:
    index = await call.index()
    return {
        'scanStatus': {
            'scanning': False,
            'count': len(index.songs),
            'folderCount': 1,
        }
    }


@method('getScanStatus')
async def get_scan_status(call: Call) -> dict[str, Any]:
    return await _scan_status(call)


@method('startScan')
async def start_scan(call: Call) -> dict[str, Any]:
    await asyncio.to_thread(service.refresh, True)
    return await _scan_status(call)


# ── Browsing ────────────────────────────────────────────────────────────


@method('getMusicFolders')
async def get_music_folders(call: Call) -> dict[str, Any]:
    return {'musicFolders': {'musicFolder': [MUSIC_FOLDER]}}


def _letters(artists: list[Any], entry: Callable[[Any], dict]) -> list[dict]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for artist in artists:
        groups.setdefault(index_letter(artist.name), []).append(entry(artist))
    return [
        {'name': letter, 'artist': groups[letter]}
        for letter in sorted(groups, key=lambda k: (k == '#', k))
    ]


@method('getIndexes')
async def get_indexes(call: Call) -> dict[str, Any]:
    index = await call.index()
    viewer = await call.viewer()
    newest = max(
        (int(r.get('added') or 0) for r in index.songs.values()), default=0
    )
    last_modified = newest * 1000
    body: dict[str, Any] = {
        'ignoredArticles': ' '.join(IGNORED_ARTICLES),
        'lastModified': last_modified,
    }
    since = call.params.int('ifModifiedSince', 0)
    if not since or since < last_modified:
        body['index'] = _letters(index.sorted_artists(), viewer.artist_entry)
    return {'indexes': body}


@method('getArtists')
async def get_artists(call: Call) -> dict[str, Any]:
    index = await call.index()
    viewer = await call.viewer()
    return {
        'artists': {
            'ignoredArticles': ' '.join(IGNORED_ARTICLES),
            'index': _letters(index.sorted_artists(), viewer.artist),
        }
    }


@method('getMusicDirectory')
async def get_music_directory(call: Call) -> dict[str, Any]:
    item_id = call.params.required('id')
    index = await call.index()
    viewer = await call.viewer()
    if item_id.startswith(ARTIST_PREFIX):
        artist = index.artist(item_id)
        if artist is None:
            raise not_found('Artist')
        return {
            'directory': {
                'id': artist.id,
                'name': artist.name,
                'child': [viewer.album_dir(a) for a in artist.albums],
            }
        }
    album = index.albums.get(item_id)
    if album is None:
        raise not_found('Directory')
    out = viewer.album_dir(album)
    return {
        'directory': {
            'id': album.id,
            'parent': album.artist_id,
            'name': album.name,
            'playCount': out.get('playCount', 0),
            **({'starred': out['starred']} if 'starred' in out else {}),
            'child': viewer.songs(album.songs),
        }
    }


@method('getArtist')
async def get_artist(call: Call) -> dict[str, Any]:
    index = await call.index()
    artist = index.artist(call.params.required('id'))
    if artist is None:
        raise not_found('Artist')
    viewer = await call.viewer()
    return {'artist': viewer.artist(artist, with_albums=True)}


@method('getAlbum')
async def get_album(call: Call) -> dict[str, Any]:
    index = await call.index()
    album = index.albums.get(call.params.required('id'))
    if album is None:
        raise not_found('Album')
    viewer = await call.viewer()
    return {'album': viewer.album(album, with_songs=True)}


@method('getSong')
async def get_song(call: Call) -> dict[str, Any]:
    song_id = call.params.required('id')
    if song_id.startswith(ONLINE_PREFIX):
        found = service.online_song(song_id[len(ONLINE_PREFIX) :])
        child = online_song(found) if found else None
        if child is None:
            raise not_found('Song')
        return {'song': child}
    row = await call.song_row(song_id)
    viewer = await call.viewer()
    return {'song': viewer.song(row)}


@method('getGenres')
async def get_genres(call: Call) -> dict[str, Any]:
    index = await call.index()
    return {'genres': {'genre': index.genres()}}


@method('getArtistInfo', 'getArtistInfo2')
async def get_artist_info(call: Call) -> dict[str, Any]:
    index = await call.index()
    artist = index.artist(call.params.required('id'))
    if artist is None:
        raise not_found('Artist')
    key = 'artistInfo2' if call.name == 'getArtistInfo2' else 'artistInfo'
    related = [
        other
        for other in index.sorted_artists()
        if other.id != artist.id
        and set(_genres_of_artist(other)) & set(_genres_of_artist(artist))
    ]
    random.shuffle(related)
    count = call.params.size('count', 20)
    viewer = await call.viewer()
    entry = viewer.artist if key == 'artistInfo2' else viewer.artist_entry
    return {
        key: {
            'biography': '',
            'musicBrainzId': '',
            'similarArtist': [entry(a) for a in related[:count]],
        }
    }


def _genres_of_artist(artist: Any) -> list[str]:
    return [g.casefold() for album in artist.albums for g in album.genres]


@method('getAlbumInfo', 'getAlbumInfo2')
async def get_album_info(call: Call) -> dict[str, Any]:
    index = await call.index()
    if call.params.required('id') not in index.albums:
        raise not_found('Album')
    return {'albumInfo': {'notes': '', 'musicBrainzId': ''}}


@method('getSimilarSongs', 'getSimilarSongs2')
async def get_similar_songs(call: Call) -> dict[str, Any]:
    """Songs of the same artist and genres as a song, album or artist."""

    item_id = call.params.required('id')
    count = call.params.size('count', 50)
    index = await call.index()
    seeds: list[dict[str, Any]]
    if item_id in index.songs:
        seeds = [index.songs[item_id]]
    elif item_id in index.albums:
        seeds = index.albums[item_id].songs
    elif item_id.startswith(ARTIST_PREFIX):
        seeds = index.songs_of_artist(item_id)
    else:
        raise not_found('Song')
    if not seeds:
        raise not_found('Song')
    seed_ids = {row['id'] for row in seeds}
    artists = {index.albums[index.album_of[r['id']]].artist_id for r in seeds}
    genres = {g.casefold() for r in seeds for g in genres_of(r.get('genre'))}
    near, far = [], []
    for row in index.songs.values():
        if row['id'] in seed_ids:
            continue
        artist = index.albums[index.album_of[row['id']]].artist_id
        row_genres = {g.casefold() for g in genres_of(row.get('genre'))}
        if artist in artists:
            near.append(row)
        elif genres & row_genres:
            far.append(row)
    random.shuffle(near)
    random.shuffle(far)
    picked = (near[: count // 2] + far)[:count]
    if len(picked) < count:
        picked += [r for r in near[count // 2 :]][: count - len(picked)]
    random.shuffle(picked)
    viewer = await call.viewer()
    key = (
        'similarSongs2' if call.name == 'getSimilarSongs2' else 'similarSongs'
    )
    return {key: {'song': viewer.songs(picked)}}


@method('getTopSongs')
async def get_top_songs(call: Call) -> dict[str, Any]:
    """An artist's songs, the account's most played first."""

    name = call.params.required('artist').casefold().strip()
    count = call.params.size('count', 50)
    index = await call.index()
    viewer = await call.viewer()
    artist_ids = [
        artist_id
        for artist_id, artist_name in index.artist_names.items()
        if artist_name.casefold().strip() == name
    ]
    rows: dict[str, dict[str, Any]] = {}
    for artist_id in artist_ids:
        for row in index.songs_of_artist(artist_id):
            rows[row['id']] = row
    ranked = sorted(
        rows.values(),
        key=lambda r: (
            -viewer.song_plays(r)[0],
            sort_name(str(r.get('title') or '')),
        ),
    )
    return {'topSongs': {'song': viewer.songs(ranked[:count])}}


@method('getVideos')
async def get_videos(call: Call) -> dict[str, Any]:
    return {'videos': {}}


# ── Lists ───────────────────────────────────────────────────────────────


def _album_list(
    call: Call, index: LibraryIndex, viewer: Viewer
) -> list[Album]:
    kind = call.params.required('type')
    albums = list(index.albums.values())
    if kind == 'random':
        random.shuffle(albums)
    elif kind == 'newest':
        albums.sort(key=lambda a: -a.created)
    elif kind == 'alphabeticalByName':
        albums.sort(key=lambda a: sort_name(a.name))
    elif kind == 'alphabeticalByArtist':
        albums.sort(
            key=lambda a: (sort_name(a.artist), a.year, sort_name(a.name))
        )
    elif kind in {'frequent', 'recent'}:
        plays = {a.id: viewer._album_plays(a) for a in albums}
        albums = [a for a in albums if plays[a.id][0]]
        if kind == 'frequent':
            albums.sort(key=lambda a: -plays[a.id][0])
        else:
            albums.sort(key=lambda a: plays[a.id][1], reverse=True)
    elif kind == 'starred':
        albums = [
            a
            for a in albums
            if viewer.notes.get(('album', a.id), {}).get('starred')
        ]
        albums.sort(key=lambda a: sort_name(a.name))
    elif kind == 'highest':
        rated = {
            a.id: int(viewer.notes.get(('album', a.id), {}).get('rating') or 0)
            for a in albums
        }
        albums = [a for a in albums if rated[a.id]]
        albums.sort(key=lambda a: -rated[a.id])
    elif kind == 'byYear':
        start = call.params.int('fromYear', 0)
        end = call.params.int('toYear', 9999)
        low, high = min(start, end), max(start, end)
        albums = [a for a in albums if a.year and low <= a.year <= high]
        albums.sort(key=lambda a: a.year, reverse=start > end)
    elif kind == 'byGenre':
        genre = call.params.required('genre').casefold()
        albums = [
            a for a in albums if genre in {g.casefold() for g in a.genres}
        ]
        albums.sort(key=lambda a: sort_name(a.name))
    else:
        raise SubsonicError(protocol.GENERIC, f'Unknown list type: {kind}')
    size = call.params.size('size', 10)
    offset = max(0, call.params.int('offset', 0))
    return albums[offset : offset + size]


@method('getAlbumList')
async def get_album_list(call: Call) -> dict[str, Any]:
    index = await call.index()
    viewer = await call.viewer()
    albums = _album_list(call, index, viewer)
    return {'albumList': {'album': [viewer.album_dir(a) for a in albums]}}


@method('getAlbumList2')
async def get_album_list2(call: Call) -> dict[str, Any]:
    index = await call.index()
    viewer = await call.viewer()
    albums = _album_list(call, index, viewer)
    return {'albumList2': {'album': [viewer.album(a) for a in albums]}}


@method('getRandomSongs')
async def get_random_songs(call: Call) -> dict[str, Any]:
    index = await call.index()
    rows = list(index.songs.values())
    genre = call.params.get('genre').casefold()
    if genre:
        rows = [
            r
            for r in rows
            if genre in {g.casefold() for g in genres_of(r.get('genre'))}
        ]
    start = call.params.int('fromYear', 0)
    end = call.params.int('toYear', 0)
    if start or end:
        rows = [
            r
            for r in rows
            if year_of(r) and start <= year_of(r) <= (end or 9999)
        ]
    size = call.params.size('size', 10)
    picked = random.sample(rows, min(size, len(rows)))
    viewer = await call.viewer()
    return {'randomSongs': {'song': viewer.songs(picked)}}


@method('getSongsByGenre')
async def get_songs_by_genre(call: Call) -> dict[str, Any]:
    index = await call.index()
    rows = index.songs_in_genre(call.params.required('genre'))
    rows.sort(
        key=lambda r: (
            sort_name(str(r.get('artist') or '')),
            str(r.get('album') or ''),
            int(r.get('track_number') or 0),
        )
    )
    count = call.params.size('count', 10)
    offset = max(0, call.params.int('offset', 0))
    viewer = await call.viewer()
    return {
        'songsByGenre': {'song': viewer.songs(rows[offset : offset + count])}
    }


@method('getNowPlaying')
async def get_now_playing(call: Call) -> dict[str, Any]:
    index = await call.index()
    viewer = await call.viewer()
    now = datetime.now(timezone.utc).timestamp()
    entries = []
    for item in service.now_playing():
        row = index.songs.get(item['song_id'])
        if row is None:
            continue
        entries.append({
            **viewer.song(row),
            'username': item['username'],
            'minutesAgo': int((now - item['since']) // 60),
            'playerId': abs(hash(item['client'])) % 100000,
            'playerName': item['client'],
        })
    return {'nowPlaying': {'entry': entries}}


async def _starred(call: Call) -> dict[str, list[dict[str, Any]]]:
    index = await call.index()
    viewer = await call.viewer()
    songs = [
        row
        for row in index.songs.values()
        if str(row.get('file') or '') in viewer.liked
    ]
    songs.sort(key=lambda r: viewer.liked[str(r['file'])], reverse=True)
    albums = [
        a
        for a in index.albums.values()
        if viewer.notes.get(('album', a.id), {}).get('starred')
    ]
    artists = [
        a
        for a in index.sorted_artists()
        if viewer.notes.get(('artist', a.id), {}).get('starred')
    ]
    return {'songs': songs, 'albums': albums, 'artists': artists}


@method('getStarred')
async def get_starred(call: Call) -> dict[str, Any]:
    found = await _starred(call)
    viewer = await call.viewer()
    return {
        'starred': {
            'artist': [viewer.artist_entry(a) for a in found['artists']],
            'album': [viewer.album_dir(a) for a in found['albums']],
            'song': viewer.songs(found['songs']),
        }
    }


@method('getStarred2')
async def get_starred2(call: Call) -> dict[str, Any]:
    found = await _starred(call)
    viewer = await call.viewer()
    return {
        'starred2': {
            'artist': [viewer.artist(a) for a in found['artists']],
            'album': [viewer.album(a) for a in found['albums']],
            'song': viewer.songs(found['songs']),
        }
    }


# ── Searching ───────────────────────────────────────────────────────────


def _online_allowed() -> bool:
    return service.online_search_enabled() and not library_only.enabled(
        state.settings
    )


def _search_online(query: str, count: int) -> list[dict[str, Any]]:
    try:
        with library_only.policy.external(state.settings):
            found = providers.search_songs(query, limit=max(count, 10))
    except HTTPException:
        return []
    except Exception:
        logger.opt(exception=True).debug('Subsonic online search failed')
        return []
    service.remember_online(found)
    return found


def _online_children(
    index: LibraryIndex, library_songs: list[dict[str, Any]], query: str
) -> list[dict[str, Any]]:
    """Up to :data:`ONLINE_RESULTS` YouTube Music songs for *query* that
    the library doesn't have (by artist and title)."""

    known = {
        song_key(str(r.get('artist') or ''), str(r.get('title') or ''))
        for r in library_songs
    }
    artist_ids = set(index.artists)
    children = []
    for song in _search_online(query, ONLINE_RESULTS):
        child = online_song(song, artist_ids)
        if child is None:
            continue
        artists = song.get('artists') or ['']
        if song_key(str(artists[0]), child['title']) in known:
            continue
        children.append(child)
        if len(children) >= ONLINE_RESULTS:
            break
    return children


async def _search(call: Call, *, with_ids3: bool) -> dict[str, Any]:
    """``search2``/``search3``: the library's matches, page by page, and
    on the first page of songs (a query typed, not ``""``) the songs
    YouTube Music has that the library doesn't, after them."""

    query = call.params.get('query')
    index = await call.index()
    viewer = await call.viewer()
    artists, albums, songs = index.search(query)
    pages = {}
    for kind, found in (
        ('artist', artists),
        ('album', albums),
        ('song', songs),
    ):
        count = call.params.size(f'{kind}Count', 20)
        offset = max(0, call.params.int(f'{kind}Offset', 0))
        pages[kind] = found[offset : offset + count]
    song_page = viewer.songs(pages['song'])
    text = query.strip().strip('"').strip()
    if (
        text
        and call.params.int('songOffset', 0) <= 0
        and call.params.size('songCount', 20) > 0
        and _online_allowed()
    ):
        song_page += await asyncio.to_thread(
            _online_children, index, songs, text
        )
    artist_page, album_page = pages['artist'], pages['album']
    if with_ids3:
        return {
            'searchResult3': {
                'artist': [viewer.artist(a) for a in artist_page],
                'album': [viewer.album(a) for a in album_page],
                'song': song_page,
            }
        }
    return {
        'searchResult2': {
            'artist': [viewer.artist_entry(a) for a in artist_page],
            'album': [viewer.album_dir(a) for a in album_page],
            'song': song_page,
        }
    }


@method('search2')
async def search2(call: Call) -> dict[str, Any]:
    return await _search(call, with_ids3=False)


@method('search3')
async def search3(call: Call) -> dict[str, Any]:
    return await _search(call, with_ids3=True)


@method('search')
async def search_legacy(call: Call) -> dict[str, Any]:
    """The old ``search`` (``any``, ``title``, ``artist``, ``album``)."""

    words = ' '.join(
        call.params.get(name)
        for name in ('any', 'title', 'artist', 'album')
        if call.params.get(name)
    )
    index = await call.index()
    viewer = await call.viewer()
    _artists, _albums, songs = index.search(words)
    count = call.params.size('count', 20)
    offset = max(0, call.params.int('offset', 0))
    return {
        'searchResult': {
            'offset': offset,
            'totalHits': len(songs),
            'match': viewer.songs(songs[offset : offset + count]),
        }
    }


# ── Playlists ───────────────────────────────────────────────────────────


def _playlist(
    found: dict[str, Any],
    index: LibraryIndex,
    viewer: Viewer,
    *,
    entries: bool,
) -> dict[str, Any]:
    entry = found['entry']
    rows = [index.songs[i] for i in found['song_ids']]
    added = [int(r.get('added') or 0) for r in rows if r.get('added')]
    editable = bool(entry.get('manual')) and (
        bool(entry.get('mine', True)) or bool(entry.get('can_edit_tracks'))
    )
    out: dict[str, Any] = {
        'id': found['id'],
        'name': str(entry.get('display_name') or entry['name']),
        'comment': '',
        'owner': str(entry.get('owner') or ''),
        'public': entry.get('visibility') == 'public',
        'songCount': len(rows),
        'duration': int(sum(float(r.get('duration') or 0) for r in rows)),
        'created': iso_from_epoch(min(added) if added else 0),
        'changed': iso_from_epoch(max(added) if added else 0),
        'readonly': not editable,
    }
    if entry.get('cover') or any(r.get('has_cover') for r in rows):
        out['coverArt'] = found['id']
    if entries:
        out['entry'] = viewer.songs(rows)
    return out


@method('getPlaylists')
async def get_playlists(call: Call) -> dict[str, Any]:
    wanted = call.params.get('username')
    if wanted and wanted.casefold() != call.principal.username.casefold():
        if not call.principal.is_admin:
            raise SubsonicError(
                protocol.NOT_AUTHORIZED, 'Only your own playlists'
            )
    index = await call.index()
    viewer = await call.viewer()
    found = await asyncio.to_thread(service.playlists, call.request, index)
    return {
        'playlists': {
            'playlist': [
                _playlist(p, index, viewer, entries=False) for p in found
            ]
        }
    }


@method('getPlaylist')
async def get_playlist(call: Call) -> dict[str, Any]:
    index = await call.index()
    viewer = await call.viewer()
    found = await asyncio.to_thread(
        service.find_playlist, call.request, index, call.params.required('id')
    )
    return {'playlist': _playlist(found, index, viewer, entries=True)}


def _editable(found: dict[str, Any], *, manage: bool = False) -> dict:
    entry = found['entry']
    if not entry.get('manual') or is_liked_playlist(entry['name']):
        raise SubsonicError(
            protocol.NOT_AUTHORIZED,
            'Only a playlist made in the Library can be changed',
        )
    mine = bool(entry.get('mine', True))
    if manage and not mine:
        raise SubsonicError(
            protocol.NOT_AUTHORIZED, 'Only its owner can do that'
        )
    if not mine and not entry.get('can_edit_tracks'):
        raise SubsonicError(
            protocol.NOT_AUTHORIZED, 'Only an editor can change this playlist'
        )
    return entry


def _files_for(index: LibraryIndex, song_ids: list[str]) -> list[str]:
    files = []
    for song_id in song_ids:
        row = index.songs.get(song_id)
        if row is None:
            raise not_found(f'Song {song_id}')
        files.append(str(row['file']))
    return files


def _edit(name: str, **changes: Any) -> dict[str, Any]:
    try:
        return edit_manual_playlist(
            app_state.library_context(), name, allow_duplicates=True, **changes
        )
    except ManualPlaylistError as exc:
        raise SubsonicError(
            protocol.NOT_FOUND if exc.status_code == 404 else protocol.GENERIC,
            str(exc),
        ) from exc


async def _after_playlist_change(entry: dict[str, Any]) -> None:
    service.refresh(force=True)
    if entry.get('visibility', 'private') != 'private':
        await playlists_routes.announce_playlists_changed()


@method('createPlaylist')
async def create_playlist(call: Call) -> dict[str, Any]:
    """A new Library playlist (``name``), or - with ``playlistId`` - an
    existing one's songs replaced by ``songId``."""

    index = await call.index()
    song_ids = call.params.all('songId')
    files = _files_for(index, song_ids)
    playlist_id = call.params.get('playlistId')
    if playlist_id:
        found = await asyncio.to_thread(
            service.find_playlist, call.request, index, playlist_id
        )
        entry = _editable(found)
        current = [str(index.songs[i]['file']) for i in found['song_ids']]
        if current:
            await asyncio.to_thread(
                _edit, entry['name'], remove=list(dict.fromkeys(current))
            )
        if files:
            await asyncio.to_thread(_edit, entry['name'], add=files)
        name = entry['name']
    else:
        name = call.params.required('name').strip()
        try:
            result = await asyncio.to_thread(
                create_manual_playlist,
                app_state.library_context(),
                name,
                state.manual_playlist_owners,
                call.user_id,
                state.playlist_shares,
            )
        except ManualPlaylistError as exc:
            raise SubsonicError(protocol.GENERIC, str(exc)) from exc
        name = str(result.get('name') or name)
        if files:
            await asyncio.to_thread(_edit, name, add=files)
        entry = {'visibility': 'private'}
    await _after_playlist_change(entry)
    call._index = None
    call._viewer = None
    index = await call.index()
    viewer = await call.viewer()
    found = await asyncio.to_thread(
        service.find_playlist, call.request, index, playlist_id_for(name)
    )
    return {'playlist': _playlist(found, index, viewer, entries=True)}


@method('updatePlaylist')
async def update_playlist(call: Call) -> dict[str, Any]:
    index = await call.index()
    found = await asyncio.to_thread(
        service.find_playlist,
        call.request,
        index,
        call.params.required('playlistId'),
    )
    new_name = call.params.get('name').strip()
    entry = _editable(found, manage=bool(new_name))
    to_add = _files_for(index, call.params.all('songIdToAdd'))
    visible = [str(index.songs[i]['file']) for i in found['song_ids']]
    refs: list[tuple[str, int]] = []
    for raw in call.params.all('songIndexToRemove'):
        try:
            position = int(raw)
        except ValueError:
            continue
        if not 0 <= position < len(visible):
            continue
        file = visible[position]
        refs.append((file, visible[:position].count(file)))
    if refs:
        await asyncio.to_thread(_edit, entry['name'], remove_entries=refs)
    if to_add:
        await asyncio.to_thread(_edit, entry['name'], add=to_add)
    if new_name and new_name != entry['name']:
        renamed = Request(
            {**call.request.scope, 'method': 'POST'},
            _json_receive({'name': entry['name'], 'new_name': new_name}),
        )
        await playlists_routes.rename_library_playlist_endpoint(renamed)
    await _after_playlist_change(entry)
    return {}


def _json_receive(payload: dict[str, Any]) -> Callable[[], Awaitable[dict]]:
    body = json.dumps(payload).encode()
    sent = False

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if sent:
            return {'type': 'http.disconnect'}
        sent = True
        return {'type': 'http.request', 'body': body, 'more_body': False}

    return receive


@method('deletePlaylist')
async def delete_playlist(call: Call) -> dict[str, Any]:
    index = await call.index()
    found = await asyncio.to_thread(
        service.find_playlist, call.request, index, call.params.required('id')
    )
    entry = _editable(found, manage=True)
    await playlists_routes.delete_playlist_by_name(call.request, entry['name'])
    service.refresh(force=True)
    return {}


# ── Media ───────────────────────────────────────────────────────────────


def _transcode_target(
    call: Call, row: dict[str, Any]
) -> Optional[tuple[str, int]]:
    """``(format, kbps)`` to transcode to, or ``None`` for the file as
    it is: ``format=raw``, no limit asked, or a file that already fits."""

    fmt = call.params.get('format').strip().lower()
    max_kbps = max(0, call.params.int('maxBitRate', 0))
    if fmt == 'raw':
        return None
    if fmt == 'm4a':
        fmt = 'aac'
    if fmt and fmt not in FORMATS:
        # A format this server can't make (flac, wav...): the original.
        return None
    if not fmt and not max_kbps:
        return None
    kbps = normalize_bitrate(max_kbps) or 192
    if serve_original(
        str(row.get('codec') or ''), int(row.get('bitrate') or 0), kbps
    ):
        if (
            not fmt
            or Path(str(row['file'])).suffix.lower() == FORMATS[fmt].extension
        ):
            return None
    return fmt or 'mp3', kbps


@method('stream')
async def stream(call: Call) -> Response:
    song_id = call.params.required('id')
    if song_id.startswith(ONLINE_PREFIX):
        return await _stream_online(call, song_id[len(ONLINE_PREFIX) :])
    row = await call.song_row(song_id)
    full = await asyncio.to_thread(service.song_file, row)
    target = _transcode_target(call, row)
    headers = {'Cache-Control': 'private, max-age=604800'}
    if target is not None:
        transcoder = state.transcoder
        if transcoder is not None and transcoder.available:
            fmt, kbps = target
            try:
                path = await transcoder.get(full, fmt, kbps)
            except TranscodeError as exc:
                raise SubsonicError(protocol.GENERIC, str(exc)) from exc
            return FileResponse(
                path, media_type=FORMATS[fmt].media_type, headers=headers
            )
    return FileResponse(
        full, media_type=content_type(full.suffix), headers=headers
    )


async def _stream_online(call: Call, video_id: str) -> Response:
    """A song found online, fetched once into the stream cache and
    played from this server (like the web player's)."""

    if not _online_allowed():
        raise not_found('Song')
    try:
        video_id = stream_player.clean_video_id(video_id)
    except ValueError as exc:
        raise not_found('Song') from exc
    cache = state.stream_cache
    if cache is None:
        raise SubsonicError(protocol.GENERIC, 'Streaming is not ready yet')
    limit = app_state.max_track_duration_seconds()
    cookies = stream_player.resolve_cookies_file(state.cookies_store)
    was_cached = (
        await asyncio.to_thread(cache.cached_path, video_id) is not None
    )
    try:
        with library_only.policy.external(state.settings):
            path = await cache.get(
                video_id, cookies_file=cookies, max_seconds=limit
            )
    except HTTPException as exc:
        raise not_found('Song') from exc
    except Exception as exc:
        raise SubsonicError(
            protocol.GENERIC, f'YouTube could not provide the audio: {exc}'
        ) from exc
    if not was_cached:
        ownership.record_stream_fetch_traffic(path, call.user_id)
    return FileResponse(
        str(path), media_type=stream_player.media_type_for(path)
    )


@method('download')
async def download(call: Call) -> Response:
    row = await call.song_row(call.params.required('id'))
    full = await asyncio.to_thread(service.song_file, row)
    return FileResponse(
        full,
        media_type=content_type(full.suffix),
        filename=full.name,
    )


async def _cover_of_song(row: dict[str, Any], size: int) -> Response:
    return await asyncio.to_thread(
        files_routes.get_cover, str(row['file']), str(size) if size else ''
    )


@method('getCoverArt')
async def get_cover_art(call: Call) -> Response:
    item_id = call.params.required('id')
    size = max(0, call.params.int('size', 0))
    if item_id.startswith(ONLINE_PREFIX):
        return await _online_cover(item_id[len(ONLINE_PREFIX) :])
    index = await call.index()
    if item_id in index.songs:
        return await _cover_of_song(index.songs[item_id], size)
    if item_id.startswith(ALBUM_PREFIX):
        album = index.albums.get(item_id)
        if album is None or album.cover_song is None:
            raise not_found('Cover')
        return await _cover_of_song(album.cover_song, size)
    if item_id.startswith(ARTIST_PREFIX):
        artist = index.artist(item_id)
        for album in artist.albums if artist else []:
            if album.cover_song is not None:
                return await _cover_of_song(album.cover_song, size)
        raise not_found('Cover')
    if item_id.startswith(PLAYLIST_PREFIX):
        found = await asyncio.to_thread(
            service.find_playlist, call.request, index, item_id
        )
        cover = str(found['entry'].get('cover') or '')
        if cover:
            return await asyncio.to_thread(
                files_routes.get_playlist_cover, cover
            )
        for song_id in found['song_ids']:
            row = index.songs[song_id]
            if row.get('has_cover'):
                return await _cover_of_song(row, size)
    raise not_found('Cover')


async def _online_cover(video_id: str) -> Response:
    found = service.online_song(video_id)
    url = str((found or {}).get('cover_url') or '')
    if not url or not _online_allowed():
        raise not_found('Cover')
    try:
        data, mime = await asyncio.to_thread(fetch_photo_at, url)
    except Exception as exc:
        raise not_found('Cover') from exc
    return Response(
        content=data,
        media_type=mime,
        headers={'Cache-Control': 'private, max-age=86400'},
    )


def _lrc_lines(text: str) -> list[dict[str, Any]]:
    """``[{start, value}]`` (milliseconds) of LRC text, with its
    ``[offset:]`` folded in."""

    offset = 0
    lines: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        found = _LRC_OFFSET.match(line)
        if found:
            offset = int(found.group(1))
            continue
        times = list(_LRC_TIME.finditer(line))
        if not times:
            continue
        words = _LRC_TIME.sub('', line).strip()
        for stamp in times:
            minutes, seconds, fraction = stamp.groups()
            fraction = (fraction or '0').ljust(3, '0')[:3]
            start = (int(minutes) * 60 + int(seconds)) * 1000 + int(fraction)
            lines.append({'start': max(0, start - offset), 'value': words})
    lines.sort(key=lambda item: item['start'])
    return lines


async def _lyrics_of(row: dict[str, Any]) -> dict[str, str]:
    full = await asyncio.to_thread(service.song_file, row)
    return await asyncio.to_thread(read_track_lyrics, full)


@method('getLyrics')
async def get_lyrics(call: Call) -> dict[str, Any]:
    artist = call.params.get('artist').casefold().strip()
    title = call.params.get('title').casefold().strip()
    index = await call.index()
    for row in index.songs.values():
        if title and str(row.get('title') or '').casefold().strip() != title:
            continue
        if artist and artist not in str(row.get('artist') or '').casefold():
            continue
        lyrics = await _lyrics_of(row)
        text = lyrics.get('plain') or '\n'.join(
            line['value'] for line in _lrc_lines(lyrics.get('synced') or '')
        )
        if text:
            return {
                'lyrics': {
                    'artist': str(row.get('artist') or ''),
                    'title': str(row.get('title') or ''),
                    'value': text,
                }
            }
    return {'lyrics': {}}


@method('getLyricsBySongId')
async def get_lyrics_by_song_id(call: Call) -> dict[str, Any]:
    row = await call.song_row(call.params.required('id'))
    lyrics = await _lyrics_of(row)
    base = {
        'displayArtist': str(row.get('artist') or ''),
        'displayTitle': str(row.get('title') or ''),
        'lang': 'und',
        'offset': 0,
    }
    found = []
    synced = _lrc_lines(lyrics.get('synced') or '')
    if synced:
        found.append({**base, 'synced': True, 'line': synced})
    plain = lyrics.get('plain') or ''
    if plain.strip():
        found.append({
            **base,
            'synced': False,
            'line': [{'value': line} for line in plain.splitlines()],
        })
    return {'lyricsList': {'structuredLyrics': found}}


@method('getAvatar')
async def get_avatar(call: Call) -> dict[str, Any]:
    raise not_found('Avatar')


# ── Annotation ──────────────────────────────────────────────────────────


async def _download_online(call: Call, video_id: str) -> None:
    """Queue a song found online for download for this account; it is
    starred (liked) once it is in the library."""

    if not _online_allowed():
        raise not_found('Song')
    video_id = stream_player.clean_video_id(video_id)
    await quota.ensure_storage_quota(call.request)
    url = f'https://music.youtube.com/watch?v={video_id}'
    found = service.online_song(video_id)
    hints = (
        {
            'name': found.get('name'),
            'artists': found.get('artists'),
            'album_name': found.get('album_name'),
            'cover_url': found.get('cover_url'),
            'duration': found.get('duration'),
        }
        if found
        else None
    )
    song = await asyncio.to_thread(
        download_service.song_from_download_request, url, hints
    )
    user_id = call.user_id
    download_service.mark_queued_by(song, 'app')
    job_id = download_service.register_job(
        song, status='queued', user_id=user_id
    )
    await activity_service.log_activity(
        call.request,
        'download',
        activity_service.song_label(song) or url,
        {'url': url, 'via': 'subsonic'},
    )

    async def run() -> None:
        try:
            filename = await download_service.run_download(
                song, job_id, user_id=user_id
            )
        except Exception:
            logger.opt(exception=True).info(
                'Subsonic star: download of {} failed', video_id
            )
            return
        if filename:
            try:
                await likes_routes.apply_like(filename, True, user_id=user_id)
            except Exception:
                logger.opt(exception=True).debug(
                    'Subsonic star: could not like {}', filename
                )

    app_state.spawn_task(run(), name=f'subsonic-star-{video_id}')


async def _star(call: Call, starred: bool) -> dict[str, Any]:
    store = state.subsonic
    index = await call.index()
    for song_id in call.params.all('id'):
        if song_id.startswith(ONLINE_PREFIX):
            if starred:
                await _download_online(call, song_id[len(ONLINE_PREFIX) :])
            continue
        if song_id.startswith(ALBUM_PREFIX) and song_id in index.albums:
            kind, item = 'album', song_id
        elif song_id.startswith(ARTIST_PREFIX):
            kind, item = 'artist', song_id
        else:
            row = index.songs.get(song_id)
            if row is None:
                raise not_found('Song')
            await likes_routes.apply_like(
                str(row['file']), starred, user_id=call.user_id
            )
            continue
        _note_star(store, call.user_id, kind, item, starred)
    for album_id in call.params.all('albumId'):
        _note_star(store, call.user_id, 'album', album_id, starred)
    for artist_id in call.params.all('artistId'):
        _note_star(store, call.user_id, 'artist', artist_id, starred)
    return {}


def _note_star(
    store: Any, user_id: int, kind: str, item_id: str, starred: bool
) -> None:
    if store is None:
        raise SubsonicError(protocol.GENERIC, 'Starting up')
    if starred:
        store.star(user_id, kind, item_id)
    else:
        store.unstar(user_id, kind, item_id)


@method('star')
async def star(call: Call) -> dict[str, Any]:
    return await _star(call, True)


@method('unstar')
async def unstar(call: Call) -> dict[str, Any]:
    return await _star(call, False)


@method('setRating')
async def set_rating(call: Call) -> dict[str, Any]:
    item_id = call.params.required('id')
    rating = call.params.int('rating', -1)
    if not 0 <= rating <= 5:
        raise SubsonicError(protocol.GENERIC, 'rating must be 0 to 5')
    if state.subsonic is None:
        raise SubsonicError(protocol.GENERIC, 'Starting up')
    index = await call.index()
    if item_id in index.songs:
        kind = 'song'
    elif item_id in index.albums:
        kind = 'album'
    elif item_id.startswith(ARTIST_PREFIX):
        kind = 'artist'
    else:
        raise not_found('Item')
    await asyncio.to_thread(
        state.subsonic.set_rating, call.user_id, kind, item_id, rating
    )
    return {}


@method('scrobble')
async def scrobble(call: Call) -> dict[str, Any]:
    """A play (``submission=true``, the default) goes into the account's
    play history and Discover; ``submission=false`` says what is
    playing now (``getNowPlaying``)."""

    ids = call.params.all('id')
    if not ids:
        raise missing('id')
    times = call.params.all('time')
    submission = call.params.bool('submission', True)
    index = await call.index()
    for position, song_id in enumerate(ids):
        row = index.songs.get(song_id)
        online = None
        if row is None and song_id.startswith(ONLINE_PREFIX):
            online = service.online_song(song_id[len(ONLINE_PREFIX) :])
        if row is None and online is None:
            continue
        duration = float((row or online or {}).get('duration') or 0)
        if not submission:
            service.note_now_playing(
                call.request, song_id, call.client, duration
            )
            continue
        when = None
        if position < len(times):
            try:
                when = datetime.fromtimestamp(
                    int(times[position]) / 1000, timezone.utc
                )
            except (ValueError, OverflowError, OSError):
                when = None
        played = when or datetime.now(timezone.utc)
        play_id = f'subsonic:{song_id}:{int(played.timestamp())}'
        if row is not None:
            album = index.albums[index.album_of[song_id]]
            await asyncio.to_thread(
                service.record_play,
                call.request,
                title=str(row.get('title') or ''),
                artist=album.artist,
                album=str(row.get('album') or ''),
                genre=str(row.get('genre') or ''),
                duration=duration,
                when=when,
                play_id=play_id,
            )
        else:
            artists = online.get('artists') or ['']
            await asyncio.to_thread(
                service.record_play,
                call.request,
                title=str(online.get('name') or ''),
                artist=str(artists[0]),
                album=str(online.get('album_name') or ''),
                duration=duration,
                when=when,
                play_id=play_id,
                library=False,
            )
    return {}


# ── Users ───────────────────────────────────────────────────────────────


def _user(user: dict[str, Any]) -> dict[str, Any]:
    admin = user.get('role') == 'admin'
    return {
        'username': user['username'],
        'email': '',
        'scrobblingEnabled': True,
        'adminRole': admin,
        'settingsRole': admin,
        'downloadRole': True,
        'uploadRole': False,
        'playlistRole': True,
        'coverArtRole': admin,
        'commentRole': False,
        'podcastRole': False,
        'streamRole': True,
        'jukeboxRole': False,
        'shareRole': False,
        'videoConversionRole': False,
        'folder': [MUSIC_FOLDER['id']],
    }


@method('getUser')
async def get_user(call: Call) -> dict[str, Any]:
    wanted = call.params.get('username') or call.principal.username
    if (
        wanted.casefold() != call.principal.username.casefold()
        and not call.principal.is_admin
    ):
        raise SubsonicError(protocol.NOT_AUTHORIZED, 'Only your own account')
    user = state.auth.users.by_username(wanted) if state.auth else None
    if user is None:
        raise not_found('User')
    return {'user': _user(user)}


@method('getUsers')
async def get_users(call: Call) -> dict[str, Any]:
    if not call.principal.is_admin or state.auth is None:
        raise SubsonicError(protocol.NOT_AUTHORIZED, 'Admins only')
    users = await asyncio.to_thread(state.auth.users.list)
    return {'users': {'user': [_user(u) for u in users]}}


@method(
    'createUser',
    'updateUser',
    'deleteUser',
    'changePassword',
    'jukeboxControl',
)
async def not_here(call: Call) -> dict[str, Any]:
    raise SubsonicError(
        protocol.NOT_AUTHORIZED,
        'Manage accounts and passwords in the Downtify web app',
    )


# ── Play queue and bookmarks ────────────────────────────────────────────


@method('getPlayQueue')
async def get_play_queue(call: Call) -> dict[str, Any]:
    saved = (
        await asyncio.to_thread(state.subsonic.queue, call.user_id)
        if state.subsonic is not None
        else None
    )
    if not saved:
        return {}
    index = await call.index()
    viewer = await call.viewer()
    rows = [index.songs[i] for i in saved['ids'] if i in index.songs]
    if not rows:
        return {}
    current = (
        saved['current'] if saved['current'] in index.songs else rows[0]['id']
    )
    return {
        'playQueue': {
            'current': current,
            'position': saved['position_ms'],
            'username': call.principal.username,
            'changed': iso(saved['changed_at']),
            'changedBy': saved['changed_by'],
            'entry': viewer.songs(rows),
        }
    }


@method('savePlayQueue')
async def save_play_queue(call: Call) -> dict[str, Any]:
    if state.subsonic is None:
        raise SubsonicError(protocol.GENERIC, 'Starting up')
    ids = [i for i in call.params.all('id') if not i.startswith(ONLINE_PREFIX)]
    await asyncio.to_thread(
        state.subsonic.save_queue,
        call.user_id,
        ids,
        call.params.get('current'),
        max(0, call.params.int('position', 0)),
        call.client,
    )
    return {}


@method('getBookmarks')
async def get_bookmarks(call: Call) -> dict[str, Any]:
    return {'bookmarks': {}}


# ── What Downtify doesn't have through Subsonic ─────────────────────────


@method('getPodcasts')
async def get_podcasts(call: Call) -> dict[str, Any]:
    return {'podcasts': {}}


@method('getNewestPodcasts')
async def get_newest_podcasts(call: Call) -> dict[str, Any]:
    return {'newestPodcasts': {}}


@method('getInternetRadioStations')
async def get_radio_stations(call: Call) -> dict[str, Any]:
    return {'internetRadioStations': {}}


@method('getShares')
async def get_shares(call: Call) -> dict[str, Any]:
    return {'shares': {}}


@method('getChatMessages')
async def get_chat_messages(call: Call) -> dict[str, Any]:
    return {'chatMessages': {}}
