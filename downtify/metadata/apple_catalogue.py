"""Songs and albums from Apple Music's catalogue, in Deezer's place.

Once Deezer has closed its keyless public API
(:mod:`downtify.metadata.deezer_access`), this answers what only Deezer
did: an album's whole track list, a recording's ISRC, a song's 30 s clip
and its album, and what a watched artist has released. Nothing here is
asked while Deezer answers.

It reads the catalogue Apple Music's web player reads, with the public
token :mod:`downtify.metadata.apple_music` already uses for artist
biographies: no account and no key, but not an official service either.
One request brings an album with its tracks, each track with every
credited artist and its ISRC.

The player searches on another host than it reads albums from
(:data:`_SEARCH_API`); a search on the latter is refused most of the time.
Apple answers bursts with HTTP 429 (seen at three requests a second, never
at one), so requests leave a second apart, process-wide (:data:`_pace`).

Every function raises :class:`ValueError` when Apple Music couldn't be
asked, so an empty answer always means "it has none".
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Iterable
from typing import Any, Optional

import httpx
from loguru import logger

from downtify.discovery.discover import album_key
from downtify.downloads.naming import file_name_key, title_key
from downtify.metadata import apple_music
from downtify.metadata.pacing import Pace
from downtify.sources import providers
from downtify.tagging.album_artist import album_artist_fields

SOURCE = 'applemusic'

_API = 'https://amp-api.music.apple.com'
_SEARCH_API = 'https://amp-api-edge.music.apple.com'
_CATALOG = '/v1/catalog/us'
_ORIGIN = 'https://music.apple.com'
_TIMEOUT = 15
_pace = Pace(1.0)
#: Waits (seconds) before asking again after a 429.
_RETRY_WAITS = (3.0, 10.0)
#: Rows of a search: the right one is among the first.
_SONG_ROWS = 15
_ALBUM_ROWS = 10
#: What an album is asked with: its artists and its tracks with theirs.
_WITH_TRACKS = 'artists,tracks'
_ARTIST_ROWS = 25

# Apple adds what kind of release it is to the title.
_RELEASE_SUFFIX = re.compile(r'\s+-\s+(Single|EP)$')
# Apple only flags compilations; the title tells the rest. MusicBrainz's
# names for them (``musicbrainz.KINDS``), which a watch chooses by.
_KIND_WORDS = {
    'soundtrack': re.compile(r'\b(?:soundtrack|o\.?s\.?t)\b', re.IGNORECASE),
    'live': re.compile(
        r'[(\[]live\b|- live\b|^live (?:at|from|in|on)\b|'
        r'\blive (?:at|from|in concert)\b',
        re.IGNORECASE,
    ),
    'remix': re.compile(
        r'\b(?:remix(?:e[ds])?|rmx|mash-?up|club mix|lo-?fi|slowed|reverb|'
        r'sped[ -]?up|nightcore|8d|jhankar)\b',
        re.IGNORECASE,
    ),
}


def _ask(url: str, params: dict[str, Any]) -> httpx.Response:
    token = apple_music._current_token()
    _pace.wait()
    return httpx.get(
        # Not params=: that would drop the offset a next page's link has.
        httpx.URL(url).copy_merge_params(params),
        headers={
            'Authorization': f'Bearer {token}',
            'Origin': _ORIGIN,
            'Referer': f'{_ORIGIN}/',
        },
        timeout=_TIMEOUT,
    )


def _get(url: str, **params: Any) -> dict[str, Any]:
    try:
        resp = _ask(url, params)
        if resp.status_code == httpx.codes.UNAUTHORIZED:
            # Apple changed the public token before it ran out.
            apple_music.forget_token()
            resp = _ask(url, params)
        for wait in _RETRY_WAITS:
            if resp.status_code != httpx.codes.TOO_MANY_REQUESTS:
                break
            time.sleep(wait)
            resp = _ask(url, params)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.opt(exception=True).debug('Apple Music failed: {}', url)
        raise ValueError('Could not reach Apple Music') from exc
    if not isinstance(data, dict):
        raise ValueError('Apple Music sent an unexpected answer')
    return data


def _search(**params: Any) -> dict[str, Any]:
    found = _get(f'{_SEARCH_API}{_CATALOG}/search', **params).get('results')
    return found if isinstance(found, dict) else {}


# ── Reading a row ───────────────────────────────────────────────────────


def _rows(value: Any) -> list[dict[str, Any]]:
    data = value.get('data') if isinstance(value, dict) else None
    return [
        row
        for row in data or []
        if isinstance(row, dict) and isinstance(row.get('attributes'), dict)
    ]


def _related(item: dict[str, Any], name: str) -> list[dict[str, Any]]:
    return _rows((item.get('relationships') or {}).get(name))


def _artists(item: dict[str, Any]) -> list[str]:
    """Every credited artist, the main one first; Apple's one text for all
    of them ("A, B & C") when it sent no list."""

    names = [
        str(row['attributes'].get('name') or '').strip()
        for row in _related(item, 'artists')
    ]
    names = list(dict.fromkeys(name for name in names if name))
    text = str(item['attributes'].get('artistName') or '').strip()
    return names or ([text] if text else [])


def _cover(attributes: dict[str, Any]) -> str:
    """The artwork at the size covers are saved at."""

    artwork = attributes.get('artwork')
    if not isinstance(artwork, dict):
        return ''
    try:
        largest = int(artwork.get('width') or 0)
    except (TypeError, ValueError):
        return ''
    size = str(min(providers.cover_resolution(), largest))
    url = str(artwork.get('url') or '')
    if not largest or '{w}' not in url:
        return ''
    return url.replace('{w}', size).replace('{h}', size)


def _preview(attributes: dict[str, Any]) -> str:
    for row in attributes.get('previews') or []:
        url = str(row.get('url') or '') if isinstance(row, dict) else ''
        if url.startswith('https://'):
            return url
    return ''


def _date(attributes: dict[str, Any]) -> str:
    return str(attributes.get('releaseDate') or '').strip()


def _song(item: dict[str, Any]) -> Optional[dict[str, Any]]:
    """A song in Downtify's shape. It has no link Downtify can download
    from, so it is matched by its metadata like a chart row."""

    attributes = item['attributes']
    name = str(attributes.get('name') or '').strip()
    artists = _artists(item)
    if not item.get('id') or not name or not artists:
        return None
    released = _date(attributes)
    return {
        'song_id': f'{SOURCE}-{item["id"]}',
        'name': name,
        'artists': artists,
        'album_name': _RELEASE_SUFFIX.sub(
            '', str(attributes.get('albumName') or '').strip()
        ),
        'cover_url': _cover(attributes),
        'duration': round(int(attributes.get('durationInMillis') or 0) / 1000),
        'url': str(attributes.get('url') or ''),
        'preview_url': _preview(attributes),
        'explicit': attributes.get('contentRating') == 'explicit',
        'year': released[:4],
        'release_date': released,
        'track_number': int(attributes.get('trackNumber') or 0),
        'isrc': str(attributes.get('isrc') or ''),
        'source': SOURCE,
        'download_by_metadata': True,
    }


def _release_type(attributes: dict[str, Any]) -> tuple[str, str]:
    """``(name, type)``: Apple says "Single" or "EP" in the title."""

    title = str(attributes.get('name') or '').strip()
    suffix = _RELEASE_SUFFIX.search(title)
    if suffix:
        return title[: suffix.start()], suffix[1]
    return title, 'Single' if attributes.get('isSingle') else 'Album'


def _every_track(item: dict[str, Any]) -> list[dict[str, Any]]:
    """An album's track rows; a very long one comes in pages. Its music
    videos are left out."""

    tracks = (item.get('relationships') or {}).get('tracks')
    rows = _rows(tracks)
    following = tracks.get('next') if isinstance(tracks, dict) else None
    while following:
        page = _get(f'{_API}{following}', include='artists')
        rows += _rows(page)
        following = page.get('next')
    return [row for row in rows if row.get('type') == 'songs']


def _album(item: dict[str, Any]) -> Optional[dict[str, Any]]:
    """An album with its tracks, in the shape of
    :func:`downtify.metadata.deezer.finder_album`. A track's number is its
    place on the album, as for the other catalogues."""

    attributes = item['attributes']
    name, release_type = _release_type(attributes)
    artists = _artists(item)
    songs = [song for song in map(_song, _every_track(item)) if song]
    if not name or not artists or not songs:
        return None
    released = _date(attributes)
    owner = album_artist_fields(artists[0])
    return {
        'album_id': str(item['id']),
        'name': name,
        'artist': str(attributes.get('artistName') or '') or artists[0],
        'artists': artists,
        'cover_url': _cover(attributes),
        'year': released[:4],
        'release_date': released,
        'release_type': release_type,
        'url': str(attributes.get('url') or ''),
        'source': SOURCE,
        'tracks': [
            {
                **song,
                **owner,
                'album_name': name,
                'year': released[:4],
                'release_date': released,
                'track_number': number,
                'album_track_total': len(songs),
            }
            for number, song in enumerate(songs, start=1)
        ],
    }


# ── Asking ──────────────────────────────────────────────────────────────


def search_songs(artist: str, title: str) -> list[dict[str, Any]]:
    """Apple Music's first hits for *title* by *artist*, unchecked."""

    data = _search(
        **{
            'term': f'{artist} {title}'.strip(),
            'types': 'songs',
            'limit': _SONG_ROWS,
            'include[songs]': 'artists',
        },
    )
    return [song for song in map(_song, _rows(data.get('songs'))) if song]


def search_albums_by(artist: str, title: str) -> list[dict[str, Any]]:
    """The editions of the album *title* by *artist*, each with its
    tracks: the same album by :func:`~downtify.discovery.discover.album_key`
    for one of the artists it is credited to (a film's album is often
    filed under its composer and its singers)."""

    data = _search(
        **{
            'term': f'{artist} {title}'.strip(),
            'types': 'albums',
            'limit': _ALBUM_ROWS,
            'include[albums]': _WITH_TRACKS,
            'include[songs]': 'artists',
        },
    )
    wanted = album_key(artist, title)
    found = []
    for item in _rows(data.get('albums')):
        name, _type = _release_type(item['attributes'])
        credited = {*_artists(item), item['attributes'].get('artistName')}
        if any(album_key(str(by or ''), name) == wanted for by in credited):
            album = _album(item)
            if album:
                found.append(album)
    return found


def album(album_id: str) -> Optional[dict[str, Any]]:
    """The album *album_id* with its tracks, or ``None`` when Apple Music
    has no song on it."""

    rows = _rows(
        _get(f'{_API}{_CATALOG}/albums/{album_id}', include=_WITH_TRACKS)
    )
    return _album(rows[0]) if rows else None


# ── A watched artist ────────────────────────────────────────────────────


def find_artist_id(name: str, titles: Iterable[str]) -> str:
    """The Apple Music artist called *name* with the most releases among
    *titles*, or ``""`` when none has any, or two as many.

    Apple has many artists of one name (23 called DIVINE) and doesn't list
    the best known one first, so the name alone isn't enough. One request
    brings each namesake with some of its releases."""

    wanted = file_name_key(name)
    known = {title_key(title) for title in titles} - {''}
    if not wanted or not known:
        return ''
    data = _search(
        **{
            'term': name,
            'types': 'artists',
            'limit': _ARTIST_ROWS,
            'include[artists]': 'albums',
        },
    )
    shared = Counter({
        str(row['id']): len(
            known
            & {
                title_key(_release_type(item['attributes'])[0])
                for item in _related(row, 'albums')
            }
        )
        for row in _rows(data.get('artists'))
        if file_name_key(str(row['attributes'].get('name') or '')) == wanted
    })
    best = [*shared.most_common(2), ('', 0), ('', 0)]
    return best[0][0] if best[0][1] > best[1][1] else ''


def release_kinds(attributes: dict[str, Any]) -> list[str]:
    """What a release is besides an album, EP or single, as MusicBrainz
    names it (``compilation``, ``soundtrack``, ``live``, ``remix``)."""

    title = str(attributes.get('name') or '')
    kinds = [kind for kind, word in _KIND_WORDS.items() if word.search(title)]
    return (
        ['compilation', *kinds] if attributes.get('isCompilation') else kinds
    )


def _release(item: dict[str, Any]) -> dict[str, Any]:
    attributes = item['attributes']
    name, release_type = _release_type(attributes)
    released = _date(attributes)
    return {
        'album_id': str(item['id']),
        'name': name,
        'artist': _artists(item)[0],
        'cover_url': _cover(attributes),
        'year': released[:4],
        'release_date': released,
        'explicit': attributes.get('contentRating') == 'explicit',
        'url': str(attributes.get('url') or ''),
        'source': SOURCE,
        'release_type': release_type,
        'kinds': release_kinds(attributes),
    }


def artist_releases(artist_id: str) -> list[dict[str, Any]]:
    """The releases the artist *artist_id* is the main artist of, as
    :func:`downtify.metadata.deezer.artist_page_from_id` lists them, with
    their :func:`release_kinds`. One they are only a guest on names
    another artist first. Apple lists a clean edition beside the explicit
    one; only the latter is kept."""

    rows: list[dict[str, Any]] = []
    following = f'{_CATALOG}/artists/{artist_id}/albums'
    while following:
        page = _get(f'{_API}{following}', limit=100, include='artists')
        rows += _rows(page)
        following = page.get('next') or ''
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for item in rows:
        owners = _related(item, 'artists')
        if not owners or str(owners[0]['id']) != str(artist_id):
            continue
        release = _release(item)
        key = (file_name_key(release['name']), release['release_type'])
        if key not in found or (
            release['explicit'] and not found[key]['explicit']
        ):
            found[key] = release
    return [release for release in found.values() if release['name']]


def _by(song: dict[str, Any], artist: str) -> bool:
    wanted = file_name_key(artist)
    return bool(wanted) and any(
        file_name_key(name) == wanted for name in song['artists']
    )


def find_track_preview(
    artist: str, title: str, duration: Optional[float] = None
) -> str:
    """:func:`downtify.metadata.deezer.find_track_preview`: the clip of
    *artist*'s *title*, the closest to *duration*, or ``""``."""

    wanted = title_key(title)
    if not wanted or not file_name_key(artist):
        return ''
    matches = [
        song
        for song in search_songs(artist, title)
        if song['preview_url']
        and _by(song, artist)
        and title_key(song['name']) == wanted
    ]
    if duration:
        matches.sort(key=lambda song: abs(song['duration'] - duration))
    return matches[0]['preview_url'] if matches else ''


def find_track(title: str, artist: str) -> Optional[dict[str, Any]]:
    """:func:`downtify.metadata.deezer.find_track`: the song named exactly
    *title* by *artist*, with its album and number, or ``None`` (also when
    Apple Music can't be asked)."""

    wanted = file_name_key(title)
    if not wanted or not file_name_key(artist):
        return None
    try:
        songs = search_songs(artist, title)
    except ValueError:
        return None
    for song in songs:
        if file_name_key(song['name']) == wanted and _by(song, artist):
            return song
    return None


__all__ = [
    'SOURCE',
    'album',
    'artist_releases',
    'find_artist_id',
    'find_track',
    'find_track_preview',
    'release_kinds',
    'search_albums_by',
    'search_songs',
]
