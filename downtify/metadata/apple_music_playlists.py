"""Public Apple Music playlists, read through Apple's catalog API.

The same anonymous web-player token :mod:`downtify.metadata.apple_music`
uses for artist bios (no Apple ID, no developer account) reads any
playlist the catalog serves: Apple's editorial playlists (``pl.<hex>``)
and the playlists listeners share publicly (``pl.u-<id>``). A playlist
in someone's library (``music.apple.com/library/playlist/p.<id>``) is
private and needs that listener's own token, so it isn't recognized.

The catalog is split into per-country storefronts, and a playlist is
only served by the storefront it belongs to, so the storefront of the
pasted link (``music.apple.com/fr/playlist/...``) is kept with the id.

Apple gives no audio Downtify can use: each song is matched on YouTube
by its metadata, like a Deezer playlist's (``source: 'applemusic'``).
Apple's own ISRC comes along, which the match and the library's
duplicate detection both use.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from loguru import logger

from downtify.metadata import apple_music
from downtify.sources import providers
from downtify.tagging.album_artist import album_artist_fields

#: The watch key (``spotify_id`` column) prefix of an Apple Music playlist.
KEY_PREFIX = 'applemusic:playlist:'
#: ``song_id`` prefix of an Apple Music song.
SONG_PREFIX = 'applemusic-'

_PLAYLIST_URL_RE = re.compile(
    r'music\.apple\.com/([a-z]{2})/playlist/(?:[^/?#]+/)?'
    r'(pl\.(?:u-)?[A-Za-z0-9]+)',
    re.IGNORECASE,
)
_PLAYLIST_ID_RE = re.compile(r'pl\.(?:u-)?[A-Za-z0-9]+')
_STOREFRONT_RE = re.compile(r'[a-z]{2}')
_HTTP_NOT_FOUND = 404
#: Asks for each song's own artists alongside it: ``artistName`` joins
#: them into one name ("A & B"), which no YouTube Music result carries
#: as such - every song by two artists would find no match.
_WITH_ARTISTS = {'include[songs]': 'artists'}
#: Pages followed at most (Apple sends 100 songs a page): a safety stop.
_MAX_PAGES = 100


def parse_playlist_url(url: str) -> Optional[tuple[str, str]]:
    """``(storefront, playlist_id)`` of an Apple Music playlist link,
    e.g. ``music.apple.com/us/playlist/todays-hits/pl.f4d1...``, or
    ``None``. The slug is optional, as in Apple's short links."""

    match = _PLAYLIST_URL_RE.search(str(url or ''))
    if not match:
        return None
    return match.group(1).lower(), match.group(2)


_LIBRARY_PLAYLIST_RE = re.compile(
    r'music\.apple\.com/(?:[a-z]{2}/)?library/playlist/', re.IGNORECASE
)


def is_library_playlist_url(url: str) -> bool:
    """Whether *url* is a playlist in someone's own library
    (``music.apple.com/library/playlist/p.…``): private, readable only
    with that listener's token, so it can't be watched. Sharing it from
    Apple Music gives a public ``pl.u-…`` link that can."""

    return bool(_LIBRARY_PLAYLIST_RE.search(str(url or '')))


def watch_id(storefront: str, playlist_id: str) -> str:
    """The id :func:`playlist_info_and_tracks` takes: ``us:pl.f4d1...``."""

    return f'{storefront}:{playlist_id}'


def split_watch_id(value: str) -> tuple[str, str]:
    """``(storefront, playlist_id)`` from a watch id or a watch key.

    Raises :class:`ValueError` when it names no playlist."""

    text = str(value or '').removeprefix(KEY_PREFIX)
    storefront, _sep, playlist_id = text.partition(':')
    if not _STOREFRONT_RE.fullmatch(storefront) or not (
        _PLAYLIST_ID_RE.fullmatch(playlist_id)
    ):
        raise ValueError(f'Not an Apple Music playlist: {value}')
    return storefront, playlist_id


def _get(path: str, **params: Any) -> dict[str, Any]:
    """A catalog GET as JSON, or :class:`ValueError` - a missing
    playlist says so in its message."""

    try:
        resp = apple_music.catalog_get(path, **params)
    except Exception as exc:
        logger.opt(exception=True).debug('Apple Music request failed')
        raise ValueError('Could not reach Apple Music') from exc
    if resp.status_code == _HTTP_NOT_FOUND:
        raise ValueError(
            'Apple Music has no such public playlist in this country'
        )
    try:
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.opt(exception=True).debug('Apple Music refused {}', path)
        raise ValueError('Apple Music refused the request') from exc
    if not isinstance(data, dict):
        raise ValueError('Apple Music sent an unexpected answer')
    return data


def _artwork_url(artwork: Any, size: int) -> str:
    """One of Apple's artwork templates (``.../{w}x{h}bb.jpg``) asked for
    at *size* px wide, never larger than the original; ``''`` when there
    is none."""

    if not isinstance(artwork, dict):
        return ''
    template = str(artwork.get('url') or '')
    try:
        width = int(artwork.get('width') or 0)
        height = int(artwork.get('height') or 0)
    except (TypeError, ValueError):
        return ''
    if not template or '{w}' not in template or width <= 0 or height <= 0:
        return ''
    wanted = min(size, width)
    return (
        template
        .replace('{w}', str(wanted))
        .replace('{h}', str(round(height * wanted / width)))
        .replace('{c}', 'bb')
        .replace('{f}', 'jpg')
    )


def _artists_of(row: dict[str, Any]) -> list[str]:
    """Each artist of a song, in Apple's order, from the ``artists``
    relationship asked for with :data:`_WITH_ARTISTS` (``[]`` without
    it): "Jok'air & Linema" is two artists, "Simon & Garfunkel" one."""

    related = (row.get('relationships') or {}).get('artists') or {}
    names: list[str] = []
    for item in related.get('data') or []:
        attrs = item.get('attributes') if isinstance(item, dict) else None
        name = str((attrs or {}).get('name') or '').strip()
        if name and name not in names:
            names.append(name)
    return names


def song_from_row(row: Any) -> Optional[dict[str, Any]]:
    """A catalog ``songs`` resource as a downloadable Downtify song, or
    ``None`` for anything else (a music video, a song this storefront no
    longer sells, which comes without attributes)."""

    if not isinstance(row, dict) or row.get('type') != 'songs':
        return None
    attrs = row.get('attributes')
    song_id = str(row.get('id') or '')
    if not isinstance(attrs, dict) or not song_id.isdigit():
        return None
    name = str(attrs.get('name') or '').strip()
    artist = str(attrs.get('artistName') or '').strip()
    if not name or not artist:
        return None
    release_date = str(attrs.get('releaseDate') or '').strip()
    previews = attrs.get('previews') or []
    preview = ''
    if previews and isinstance(previews[0], dict):
        preview = str(previews[0].get('url') or '')
    genres = [
        g
        for g in attrs.get('genreNames') or []
        if isinstance(g, str) and g != 'Music'
    ]
    song: dict[str, Any] = {
        'song_id': SONG_PREFIX + song_id,
        'name': name,
        'artists': _artists_of(row) or [artist],
        'album_name': str(attrs.get('albumName') or '').strip(),
        'cover_url': _artwork_url(
            attrs.get('artwork'), providers.cover_resolution()
        ),
        'duration': int(attrs.get('durationInMillis') or 0) // 1000,
        'url': str(attrs.get('url') or ''),
        'preview_url': preview if preview.startswith('https://') else '',
        'explicit': attrs.get('contentRating') == 'explicit',
        'year': release_date[:4] if release_date[:4].isdigit() else '',
        'release_date': release_date,
        'isrc': str(attrs.get('isrc') or '').strip().upper(),
        'genre': genres[0] if genres else '',
        'source': 'applemusic',
    }
    track_number = attrs.get('trackNumber')
    if isinstance(track_number, int) and track_number > 0:
        song['track_number'] = track_number
    song.update(album_artist_fields(attrs.get('albumArtistName')))
    return song


def _playlist(value: str) -> tuple[str, dict[str, Any]]:
    storefront, playlist_id = split_watch_id(value)
    data = _get(
        f'/v1/catalog/{storefront}/playlists/{playlist_id}', **_WITH_ARTISTS
    )
    rows = data.get('data') or []
    if not rows or not isinstance(rows[0], dict):
        raise ValueError(
            'Apple Music has no such public playlist in this country'
        )
    return storefront, rows[0]


def playlist_info_and_tracks(
    value: str,
) -> tuple[str, list[dict[str, Any]]]:
    """``(name, songs)`` of a public Apple Music playlist, every page of
    it. *value* is a watch id (``us:pl.f4d1...``) or a watch key.

    Raises :class:`ValueError` when the playlist can't be read.
    """

    storefront, playlist = _playlist(value)
    attrs = playlist.get('attributes') or {}
    name = str(attrs.get('name') or '').strip()
    tracks = (playlist.get('relationships') or {}).get('tracks') or {}
    rows = list(tracks.get('data') or [])
    next_path = tracks.get('next')
    pages = 0
    while isinstance(next_path, str) and next_path and pages < _MAX_PAGES:
        if not next_path.startswith(f'/v1/catalog/{storefront}/'):
            break
        page = _get(next_path, **_WITH_ARTISTS)
        rows.extend(page.get('data') or [])
        next_path = page.get('next')
        pages += 1
    songs = [song for song in map(song_from_row, rows) if song is not None]
    return name or split_watch_id(value)[1], songs


def playlist_cover_url(value: str) -> str:
    """The playlist's own picture at its full size (at most
    :data:`downtify.metadata.apple_music.ARTWORK_MAX_PX`), or ``''``.

    Raises :class:`ValueError` when the playlist can't be read."""

    _storefront, playlist = _playlist(value)
    attrs = playlist.get('attributes') or {}
    return _artwork_url(attrs.get('artwork'), apple_music.ARTWORK_MAX_PX)
