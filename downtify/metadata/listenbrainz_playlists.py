"""Playlists from ListenBrainz, to watch like any other playlist.

ListenBrainz makes playlists *for* each listener from their listening
history: **Weekly Exploration** (songs new to them, every Monday),
**Weekly Jams** (songs they like, every Monday) and **Daily Jams**
(every day, for listeners who follow ``troi-bot``). Each one is a new
playlist with a new id, so a watch of "my Weekly Exploration" reads
whichever is newest (:func:`latest_created_for`), keyed by the listener
and the kind (:func:`recommendation_key`) rather than by one id. A
plain playlist link (``listenbrainz.org/playlist/<id>``) is watched as
it is, like a Spotify or Deezer playlist.

Songs come as Downtify songs of source ``musicbrainz`` (``mb-`` plus
the recording's MusicBrainz id, the same id a MusicBrainz artist watch
gives them), with the title, artists, album and length ListenBrainz
lists and the release's cover from the Cover Art Archive.

Every request is public and needs no token; one is sent when given, so
a private playlist can be read too.
"""

from __future__ import annotations

import re
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional
from urllib.parse import unquote, urlparse

import httpx
from loguru import logger

from downtify import __version__

API = 'https://api.listenbrainz.org'
COVER_ART = 'https://coverartarchive.org'
_TIMEOUT = 20

#: The playlists ListenBrainz makes for each listener that can be
#: watched, by their ``source_patch``, with their usual name.
KINDS: dict[str, str] = {
    'weekly-exploration': 'Weekly Exploration',
    'weekly-jams': 'Weekly Jams',
    'daily-jams': 'Daily Jams',
}
#: The watch key (``spotify_id`` column) prefix of a playlist watch on
#: ListenBrainz, before the playlist's id or ``<kind>:<user>``.
KEY_PREFIX = 'listenbrainz:'

_UUID = r'[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}'
_USER = r'[A-Za-z0-9_.@+-]{1,64}'
_HOSTS = {'listenbrainz.org', 'www.listenbrainz.org', 'beta.listenbrainz.org'}

_cover_lock = threading.Lock()
_covers: dict[str, str] = {}
_MAX_COVERS = 5000
_COVER_WORKERS = 8


class ListenBrainzPlaylistError(ValueError):
    """The playlist can't be read (gone, private, ListenBrainz away)."""


# ── Links and keys ──────────────────────────────────────────────────────


def recommendation_url(user: str, kind: str) -> str:
    """The link a "newest of *kind* for *user*" watch is saved with."""

    return f'https://listenbrainz.org/user/{user}/recommendations/#{kind}'


def recommendation_key(user: str, kind: str) -> str:
    """The watch key of "the newest *kind* made for *user*"."""

    return f'{KEY_PREFIX}{kind}:{user}'


def playlist_key(playlist_id: str) -> str:
    """The watch key of one fixed ListenBrainz playlist."""

    return KEY_PREFIX + playlist_id.lower()


def parse_url(url: str) -> Optional[tuple[str, str]]:
    """``('playlist', <id>)`` for a ListenBrainz playlist link,
    ``('recommendations', '<kind>:<user>')`` for a link made by
    :func:`recommendation_url`, else ``None``."""

    try:
        parts = urlparse(str(url or '').strip())
    except ValueError:
        return None
    if parts.scheme not in {'http', 'https'} or parts.hostname not in _HOSTS:
        return None
    path = unquote(parts.path or '')
    found = re.fullmatch(rf'/playlist/({_UUID})/?', path)
    if found:
        return 'playlist', found.group(1).lower()
    found = re.fullmatch(rf'/user/({_USER})/recommendations/?', path)
    kind = (parts.fragment or '').strip().lower()
    if found and kind in KINDS:
        return 'recommendations', f'{kind}:{found.group(1)}'
    return None


def split_key(key: str) -> tuple[str, str]:
    """``(kind, user)`` of a recommendation watch key, or ``('', id)``
    for a fixed playlist's (the bare id, prefix removed)."""

    rest = str(key or '').removeprefix(KEY_PREFIX)
    kind, sep, user = rest.partition(':')
    if sep and kind in KINDS and user:
        return kind, user
    return '', rest


# ── Reading ─────────────────────────────────────────────────────────────


def _get(path: str, token: str = '', **params: Any) -> dict[str, Any]:
    headers = {'User-Agent': f'Downtify/{__version__}'}
    if token:
        headers['Authorization'] = f'Token {token}'
    try:
        resp = httpx.get(
            API + path, params=params, headers=headers, timeout=_TIMEOUT
        )
    except httpx.HTTPError as exc:
        raise ListenBrainzPlaylistError(
            f'Could not reach ListenBrainz: {exc}'
        ) from exc
    if resp.status_code == 404:
        raise ListenBrainzPlaylistError('ListenBrainz has no such playlist')
    if resp.status_code in {401, 403}:
        raise ListenBrainzPlaylistError('That playlist is private')
    if resp.status_code >= 400:
        raise ListenBrainzPlaylistError(
            f'ListenBrainz answered {resp.status_code}'
        )
    try:
        data = resp.json()
    except ValueError as exc:
        raise ListenBrainzPlaylistError(
            'ListenBrainz sent something else'
        ) from exc
    if not isinstance(data, dict):
        raise ListenBrainzPlaylistError('ListenBrainz sent something else')
    return data


def _playlist_ext(playlist: dict[str, Any]) -> dict[str, Any]:
    ext = (playlist.get('extension') or {}).get(
        'https://musicbrainz.org/doc/jspf#playlist'
    )
    return ext if isinstance(ext, dict) else {}


def kind_of(playlist: dict[str, Any]) -> str:
    """The :data:`KINDS` entry of a playlist made for someone, from its
    algorithm (else its title), or ``''``."""

    meta = _playlist_ext(playlist).get('additional_metadata') or {}
    algorithm = (
        meta.get('algorithm_metadata') if isinstance(meta, dict) else {}
    )
    patch = str((algorithm or {}).get('source_patch') or '').lower()
    if patch in KINDS:
        return patch
    title = str(playlist.get('title') or '').lower()
    for kind, name in KINDS.items():
        if title.startswith(name.lower()):
            return kind
    return ''


def id_of(playlist: dict[str, Any]) -> str:
    """A JSPF playlist's id (the end of its ``identifier`` link)."""

    found = re.search(_UUID, str(playlist.get('identifier') or ''))
    return found.group(0).lower() if found else ''


def latest_created_for(user: str, kind: str, token: str = '') -> str:
    """The id of the newest *kind* playlist ListenBrainz made for
    *user*. Raises :class:`ListenBrainzPlaylistError` when there is
    none (yet)."""

    data = _get(
        f'/1/user/{user}/playlists/createdfor', token, count=100, offset=0
    )
    best: tuple[str, str] = ('', '')
    for row in data.get('playlists') or []:
        playlist = row.get('playlist') if isinstance(row, dict) else None
        if not isinstance(playlist, dict) or kind_of(playlist) != kind:
            continue
        when = str(playlist.get('date') or '')
        playlist_id = id_of(playlist)
        if playlist_id and when >= best[0]:
            best = (when, playlist_id)
    if not best[1]:
        raise ListenBrainzPlaylistError(
            f'ListenBrainz has no {KINDS.get(kind, kind)} for {user} yet'
        )
    return best[1]


def _recording_id(track: dict[str, Any]) -> str:
    identifiers = track.get('identifier')
    if isinstance(identifiers, str):
        identifiers = [identifiers]
    for value in identifiers or []:
        found = re.search(rf'recording/({_UUID})', str(value))
        if found:
            return found.group(1).lower()
    return ''


def _artists(track: dict[str, Any]) -> list[str]:
    ext = (track.get('extension') or {}).get(
        'https://musicbrainz.org/doc/jspf#track'
    )
    meta = (ext or {}).get('additional_metadata') or {}
    names = [
        str(row.get('artist_credit_name') or '').strip()
        for row in meta.get('artists') or []
        if isinstance(row, dict)
    ]
    names = [name for name in names if name]
    if names:
        return names
    creator = str(track.get('creator') or '').strip()
    return [creator] if creator else []


def cover_url(release_id: str, image_id: Any) -> str:
    """The Cover Art Archive image's own address (500 px), resolved once
    and remembered: the archive redirects, and the cover download
    doesn't follow redirects. ``''`` without one."""

    if not release_id:
        return ''
    key = f'{release_id}:{image_id or "front"}'
    with _cover_lock:
        if key in _covers:
            return _covers[key]
    name = f'{image_id}-500.jpg' if image_id else 'front-500'
    url = ''
    try:
        resp = httpx.head(
            f'{COVER_ART}/release/{release_id}/{name}',
            headers={'User-Agent': f'Downtify/{__version__}'},
            follow_redirects=True,
            timeout=_TIMEOUT,
        )
        if resp.status_code == 200:
            url = str(resp.url)
    except httpx.HTTPError:
        logger.opt(exception=True).debug('Cover Art Archive unreachable')
        return ''
    with _cover_lock:
        if len(_covers) >= _MAX_COVERS:
            _covers.clear()
        _covers[key] = url
    return url


def _cover_of(meta: dict[str, Any]) -> tuple[str, Any]:
    return str(meta.get('caa_release_mbid') or ''), meta.get('caa_id')


def _track_cover(track: dict[str, Any]) -> tuple[str, Any]:
    ext = (track.get('extension') or {}).get(
        'https://musicbrainz.org/doc/jspf#track'
    )
    return _cover_of((ext or {}).get('additional_metadata') or {})


def song_from_track(
    track: dict[str, Any], *, with_cover: bool = True
) -> Optional[dict[str, Any]]:
    """One JSPF track as a downloadable Downtify song, or ``None``
    without a title, an artist or a MusicBrainz recording id."""

    recording = _recording_id(track)
    title = str(track.get('title') or '').strip()
    artists = _artists(track)
    if not recording or not title or not artists:
        return None
    ext = (track.get('extension') or {}).get(
        'https://musicbrainz.org/doc/jspf#track'
    )
    meta = (ext or {}).get('additional_metadata') or {}
    try:
        duration = round(int(track.get('duration') or 0) / 1000)
    except (TypeError, ValueError):
        duration = 0
    cover = ''
    if with_cover:
        cover = cover_url(*_cover_of(meta))
    return {
        'song_id': f'mb-{recording}',
        'name': title,
        'artists': artists,
        'album_name': str(track.get('album') or '').strip(),
        'cover_url': cover,
        'duration': duration,
        'url': f'https://musicbrainz.org/recording/{recording}',
        'source': 'musicbrainz',
    }


def playlist_from_id(
    playlist_id: str, token: str = '', *, with_covers: bool = True
) -> tuple[str, list[dict[str, Any]]]:
    """``(name, songs)`` of one ListenBrainz playlist."""

    data = _get(f'/1/playlist/{playlist_id}', token)
    playlist = data.get('playlist') if isinstance(data, dict) else None
    if not isinstance(playlist, dict):
        raise ListenBrainzPlaylistError('ListenBrainz sent no playlist')
    name = str(playlist.get('title') or '').strip() or playlist_id
    songs = []
    covers = []
    for track in playlist.get('track') or []:
        if isinstance(track, dict):
            song = song_from_track(track, with_cover=False)
            if song is not None:
                songs.append(song)
                covers.append(_track_cover(track))
    if with_covers and songs:
        # One look-up per cover, a few at once: one after the other, a
        # weekly playlist's 50 took most of a minute.
        with ThreadPoolExecutor(max_workers=_COVER_WORKERS) as pool:
            found = pool.map(lambda c: cover_url(*c), covers)
            for song, url in zip(songs, found):
                song['cover_url'] = url
    return name, songs


def read_watch(
    key: str, token: str = ''
) -> tuple[str, list[dict[str, Any]], str]:
    """``(name, songs, playlist_id)`` of what a ListenBrainz watch key
    names now: the newest playlist of its kind for a recommendation
    watch (named by the kind alone, so a new week isn't a rename), else
    the fixed playlist."""

    kind, rest = split_key(key)
    if kind:
        playlist_id = latest_created_for(rest, kind, token)
        _name, songs = playlist_from_id(playlist_id, token)
        return '', songs, playlist_id
    name, songs = playlist_from_id(rest, token)
    return name, songs, rest


def watch_name(key: str, fallback: str = '') -> str:
    """The name a new ListenBrainz watch gets."""

    kind, user = split_key(key)
    if kind:
        return f'{KINDS[kind]} ({user})'
    return fallback
