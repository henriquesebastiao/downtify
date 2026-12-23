"""Discover, the Finder and Charts without Deezer.

Those three read Deezer's keyless public API, which Deezer is closing
(:mod:`downtify.metadata.deezer_access`). While it is closed, this module
answers in its place, in the shapes of the :mod:`downtify.metadata.deezer`
functions it stands in for, so the pages and the apps work as before:

* **YouTube Music** (:mod:`downtify.sources.providers`, no key): search, an
  artist's page, similar artists, their releases, an album's tracks, the
  artists and playlists of its charts.
* **Apple's public chart feed** (no key): the most played songs and albums
  of a country.

An id says whose it is: Deezer's are digits, YouTube Music's never are
(:func:`is_youtube_artist`, :func:`is_youtube_album`). The fields that hold
one keep their names (``deezer_id``, ``deezer_artist_id``,
``deezer_album_id``): to a page they are only what the Finder opens next.

What YouTube Music doesn't have stays empty: an album's label, genres and
exact release date, and fan counts of albums.

Every function raises :class:`ValueError` when the service can't be asked,
like the Deezer ones, so an outage is never taken for "none" and cached.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional

import httpx
from loguru import logger

from downtify.discovery.discover import album_key
from downtify.downloads.naming import file_name_key, title_key
from downtify.metadata import deezer_access
from downtify.sources import providers

_APPLE_CHART_URL = (
    'https://rss.marketingtools.apple.com/api/v2/{country}/music/'
    'most-played/{limit}/{kind}.json'
)
_TIMEOUT = 10
_DEFAULT_COUNTRY = 'us'
_WORKERS = 6
_CHART_TTL = 3600.0
_CHART_CACHE_SIZE = 32
#: The size Apple's chart covers are asked at (the feed names a 100 px one).
_APPLE_COVER = '1000x1000bb'

_ARTIST_ID = re.compile(r'^UC[\w-]{10,60}$')
_ALBUM_ID = re.compile(r'^MPREb_[\w-]{4,60}$')
_COUNTRY = re.compile(r'^[a-z]{2}$')
_COUNT = re.compile(r'(\d[\d.,]*)\s*([KMB])?', re.IGNORECASE)
_MULTIPLIER = {'': 1, 'K': 10**3, 'M': 10**6, 'B': 10**9}

#: Every id the Finder's routes take: Deezer's or YouTube Music's.
ANY_ARTIST_ID = r'^(\d+|UC[\w-]{10,60})$'
ANY_ALBUM_ID = r'^(\d+|MPREb_[\w-]{4,60})$'


def is_youtube_artist(value: Any) -> bool:
    return bool(_ARTIST_ID.match(str(value or '')))


def is_youtube_album(value: Any) -> bool:
    return bool(_ALBUM_ID.match(str(value or '')))


def or_fallback(ask: Callable[[], Any], instead: Callable[[], Any]) -> Any:
    """*ask* Deezer; *instead* once it counts as closed."""

    try:
        return ask()
    except deezer_access.DeezerClosed:
        return instead()


# ── YouTube Music ───────────────────────────────────────────────────────


def _ytm(method: str, *args: Any, **kwargs: Any) -> Any:
    try:
        return getattr(providers._ytm(), method)(*args, **kwargs)
    except Exception as exc:
        logger.opt(exception=True).debug('YouTube Music {} failed', method)
        raise ValueError('Could not reach YouTube Music') from exc


def _rows(values: Any) -> list[dict[str, Any]]:
    return [row for row in values or [] if isinstance(row, dict)]


def _search(query: str, kind: str, limit: int) -> list[dict[str, Any]]:
    return _rows(_ytm('search', query, filter=kind, limit=limit))[:limit]


def _count(text: Any) -> int:
    """``'2.38M'`` or ``'2.38M subscribers'`` as a number, else ``0``."""

    match = _COUNT.match(str(text or '').strip())
    if match is None:
        return 0
    try:
        number = float(match[1].replace(',', ''))
    except ValueError:
        return 0
    return int(number * _MULTIPLIER[(match[2] or '').upper()])


def _first_artist_id(row: dict[str, Any]) -> str:
    for artist in _rows(row.get('artists')):
        if is_youtube_artist(artist.get('id')):
            return str(artist['id'])
    return ''


def _song(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    song = providers._result_to_song(row)
    if not song:
        return None
    return _song_ids(song, _first_artist_id(row))


def _song_ids(song: dict[str, Any], artist_id: str) -> dict[str, Any]:
    album = str(song.get('album_url') or '').rsplit('/', 1)[-1]
    return {
        **song,
        'download_by_metadata': True,
        'deezer_artist_id': artist_id,
        'deezer_album_id': album if is_youtube_album(album) else '',
    }


def _album_row(summary: dict[str, Any], artist_id: str = '') -> dict[str, Any]:
    return {
        **summary,
        'artist_id': artist_id,
        'release_date': '',
        'track_count': None,
        'fans': 0,
    }


def _artist_row(summary: dict[str, Any], fans: int = 0) -> dict[str, Any]:
    return {**summary, 'fans': fans, 'album_count': 0}


def search(query: str, limit: int = 25) -> dict[str, list[dict[str, Any]]]:
    """:func:`downtify.metadata.deezer.finder_search`."""

    text = query.strip()
    if not text:
        return {'songs': [], 'albums': [], 'artists': []}
    size = max(1, min(limit, 50))

    def extra(kind: str) -> list[dict[str, Any]]:
        try:
            return _search(text, kind, size)
        except ValueError:
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        songs = pool.submit(_search, text, 'songs', size)
        albums = pool.submit(extra, 'albums')
        artists = pool.submit(extra, 'artists')
        song_rows = songs.result()
    return {
        'songs': [song for song in map(_song, song_rows) if song],
        'albums': [
            _album_row(summary, _first_artist_id(row))
            for row in albums.result()
            if (summary := providers._album_summary(row))
        ],
        'artists': [
            _artist_row(summary)
            for row in artists.result()
            if (summary := providers._artist_summary(row))
        ],
    }


def lookup_artist_id(name: str) -> Optional[str]:
    """:func:`downtify.metadata.deezer.lookup_artist_id`: the channel of
    the artist called exactly *name*, or ``None``."""

    found = _exact_artist(name)
    return found['artist_id'] if found else None


def artist_picture(name: str) -> Optional[str]:
    """:func:`downtify.metadata.deezer.exact_artist_picture`."""

    found = _exact_artist(name)
    return (found or {}).get('cover_url') or None


def _exact_artist(name: str) -> Optional[dict[str, Any]]:
    wanted = file_name_key(name.strip())
    if not wanted:
        return None
    for row in _search(name.strip(), 'artists', 20):
        summary = providers._artist_summary(row)
        if (
            summary
            and is_youtube_artist(summary['artist_id'])
            and file_name_key(str(summary['name'])) == wanted
        ):
            return summary
    return None


def related_artists(artist_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """:func:`downtify.metadata.deezer.related_artists`."""

    page = _ytm('get_artist', artist_id)
    return [
        {
            'deezer_id': row['artist_id'],
            'name': row['name'],
            'picture_url': row['cover_url'],
            'fans': 0,
        }
        for row in providers.similar_from_artist_page(page)
        if row['name'] and is_youtube_artist(row['artist_id'])
    ][:limit]


def artist(artist_id: str) -> dict[str, Any]:
    """:func:`downtify.metadata.deezer.finder_artist`, with a plain-text
    ``bio_html`` (YouTube Music's description, in its own language)."""

    page = _ytm('get_artist', artist_id)
    thumbs = _rows(page.get('thumbnails'))
    cover = thumbs[-1].get('url', '') if thumbs else ''
    return {
        'artist_id': artist_id,
        'name': str(page.get('name') or '').strip() or artist_id,
        'cover_url': providers._upgrade_thumbnail(cover) if cover else '',
        'fans': _count(page.get('subscribers')),
        'album_count': 0,
        'url': f'https://music.youtube.com/channel/{artist_id}',
        'source': 'youtube',
        'bio_html': str(page.get('description') or '').strip(),
        'social': {},
        'related': [
            _artist_row(row)
            for row in providers.similar_from_artist_page(page)
        ],
        'top_songs': [
            _song_ids(song, artist_id)
            for song in providers.top_songs_from_artist_page(page)
        ],
    }


def artist_songs(artist_id: str) -> dict[str, Any]:
    """:func:`downtify.metadata.deezer.finder_artist_songs`: the artist's
    whole "Top songs" list."""

    songs = providers.artist_full_top_songs_from_channel_id(artist_id)
    if not songs:
        # Nothing, or a failure it only logged: the page itself tells.
        songs = artist(artist_id)['top_songs']
    return [_song_ids(song, artist_id) for song in songs]


def artist_albums(artist_id: str) -> list[dict[str, Any]]:
    """:func:`downtify.metadata.deezer.finder_artist_albums`: every
    release, most recent first."""

    page = _ytm('get_artist', artist_id)
    rows = [
        _album_row(row, artist_id)
        for row in providers.albums_from_artist_page(artist_id, page)
    ]
    return sorted(rows, key=lambda row: row['year'] or '', reverse=True)


def discover_albums(artist_id: str) -> list[dict[str, Any]]:
    """:func:`downtify.metadata.deezer.artist_discography` for Discover's
    shelves, which take the album with the most ``fans`` first: here the
    order of YouTube Music's own popularity sort."""

    rows = providers.artist_top_albums_from_channel_id(artist_id)
    if not rows:
        return artist_albums(artist_id)
    return [
        {**_album_row(row, artist_id), 'fans': len(rows) - place}
        for place, row in enumerate(rows)
    ]


def album(album_id: str) -> dict[str, Any]:
    """:func:`downtify.metadata.deezer.finder_album`."""

    songs = providers.album_tracks_from_browse_id(album_id)
    if not songs:
        raise ValueError('YouTube Music did not send this album')
    meta = _ytm('get_album', album_id)
    credited = _rows(meta.get('artists'))
    first = _first_artist_id(meta)
    tracks = [_song_ids(song, first) for song in songs]
    for track in tracks:
        track['deezer_album_id'] = album_id
    year = str(meta.get('year') or songs[0].get('year') or '')
    return {
        'album_id': album_id,
        'name': str(meta.get('title') or songs[0].get('album_name') or ''),
        'artist': ', '.join(str(a['name']) for a in credited if a.get('name')),
        'artist_id': first,
        'cover_url': songs[0].get('cover_url') or '',
        'release_date': '',
        'year': year,
        'label': '',
        'genres': [],
        'duration': sum(int(song.get('duration') or 0) for song in songs),
        'track_count': len(songs),
        'fans': 0,
        'release_type': str(meta.get('type') or ''),
        'explicit': any(song.get('explicit') for song in songs),
        'upc': '',
        'url': f'https://music.youtube.com/browse/{album_id}',
        'contributors': [
            {
                'artist_id': str(a.get('id') or ''),
                'name': a['name'],
                'role': '',
            }
            for a in credited
            if a.get('name')
        ],
        'source': 'youtube',
        'tracks': tracks,
    }


def search_albums_by(artist_name: str, title: str) -> list[dict[str, Any]]:
    """:func:`downtify.metadata.deezer.search_albums_by`. Each row's
    ``artist`` is the first credited one, which is what is compared."""

    found = []
    for row in _search(f'{artist_name} {title}', 'albums', 10):
        summary = providers._album_summary(row)
        if summary:
            item = _album_row(summary, _first_artist_id(row))
            item['artist'] = (summary['artists'] or [''])[0]
            found.append(item)
    return found


# ── Charts ──────────────────────────────────────────────────────────────


def _apple_chart(country: str, kind: str, limit: int) -> list[dict[str, Any]]:
    url = _APPLE_CHART_URL.format(country=country, kind=kind, limit=limit)
    try:
        resp = httpx.get(url, timeout=_TIMEOUT, follow_redirects=True)
        resp.raise_for_status()
        feed = resp.json()['feed']
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise ValueError('Could not load the charts from Apple') from exc
    return _rows(feed.get('results') if isinstance(feed, dict) else None)


def _apple_cover(row: dict[str, Any]) -> str:
    return re.sub(
        r'/\d+x\d+bb(?=\.\w+$)',
        f'/{_APPLE_COVER}',
        str(row.get('artworkUrl100') or ''),
    )


def _apple_common(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    name = str(row.get('name') or '').strip()
    artist_name = str(row.get('artistName') or '').strip()
    if not name or not artist_name or not row.get('id'):
        return None
    return {
        'name': name,
        'artist': artist_name,
        'cover_url': _apple_cover(row),
        'url': str(row.get('url') or ''),
        'source': 'applemusic',
    }


def _apple_song(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    """A song of Apple's chart, as YouTube Music has it: the feed names
    its artists in one text and has no album or length. A song YouTube
    Music doesn't list by that title and artist keeps what the feed has."""

    common = _apple_common(row)
    if common is None:
        return None
    wanted, credited = title_key(common['name']), common['artist'].casefold()
    try:
        found = _search(f'{common["artist"]} {common["name"]}', 'songs', 10)
    except ValueError:
        found = []
    for song in map(_song, found):
        if (
            song
            and title_key(song['name']) == wanted
            and song['artists']
            and song['artists'][0].casefold() in credited
        ):
            return song
    released = str(row.get('releaseDate') or '')
    return {
        **common,
        'song_id': f'applemusic-{row["id"]}',
        'artists': [common['artist']],
        'album_name': '',
        'duration': 0,
        'preview_url': '',
        # The feed's own spelling.
        'explicit': str(row.get('contentAdvisoryRating') or '')
        .lower()
        .startswith('expli'),
        'year': released[:4],
        'release_date': released,
        'download_by_metadata': True,
    }


def _apple_album(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    """An album of Apple's chart as YouTube Music's, which is what its
    card opens and downloads; ``None`` when it has none by exactly that
    name and artist."""

    common = _apple_common(row)
    if common is None:
        return None
    # Apple adds what kind of release it is to the title.
    title = re.sub(r'\s+-\s+(?:Single|EP)$', '', common['name'])
    lead = re.split(r',\s|\s&\s', common['artist'])[0]
    wanted = {album_key(common['artist'], title), album_key(lead, title)}
    try:
        found = search_albums_by(common['artist'], title)
    except ValueError:
        return None
    for album_row in found:
        if album_key(album_row['artist'], album_row['name']) in wanted:
            return {
                'album_id': album_row['album_id'],
                'name': title,
                'artist': common['artist'],
                'cover_url': common['cover_url'],
                'url': album_row['url'],
                'source': 'youtube',
            }
    return None


def _youtube_charts(country: str) -> dict[str, list[dict[str, Any]]]:
    """The artists and playlists of YouTube Music's charts."""

    try:
        charts = _ytm('get_charts', country.upper())
    except ValueError:
        # Not every country has one: the worldwide chart.
        charts = _ytm('get_charts')
    artists = [
        summary
        for row in _rows(charts.get('artists'))
        if (
            summary := providers._artist_summary({
                **row,
                'artist': row.get('title'),
            })
        )
        and summary['name']
    ]
    playlists = []
    for part in ('videos', 'genres', 'languages'):
        for row in _rows(charts.get(part)):
            playlist_id = str(row.get('playlistId') or '')
            title = str(row.get('title') or '').strip()
            if not playlist_id or not title:
                continue
            thumbs = _rows(row.get('thumbnails'))
            playlists.append({
                'playlist_id': playlist_id,
                'name': title,
                'owner': 'YouTube Music',
                'cover_url': str(thumbs[-1].get('url') or '')
                if thumbs
                else '',
                'url': (
                    f'https://music.youtube.com/playlist?list={playlist_id}'
                ),
                'source': 'youtube',
            })
    return {'artists': artists, 'playlists': playlists}


_chart_cache: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}


def chart(limit: int = 25, country: str = '') -> dict[str, Any]:
    """:func:`_read_chart`, asked at most once an hour per country: the
    feeds change once a day, and each row takes a search."""

    key = (country.strip().lower(), limit)
    cached = _chart_cache.get(key)
    if cached and time.monotonic() - cached[0] < _CHART_TTL:
        return cached[1]
    found = _read_chart(limit, country)
    if len(_chart_cache) >= _CHART_CACHE_SIZE:
        _chart_cache.clear()
    _chart_cache[key] = (time.monotonic(), found)
    return found


def _read_chart(limit: int, country: str) -> dict[str, Any]:
    """:func:`downtify.metadata.deezer.fetch_chart` for *country* (two
    letters; the United States when it isn't one Apple has a chart for).

    Apple's songs and albums, YouTube Music's artists and playlists. Only
    the songs are required: without them it raises :class:`ValueError`.
    ``source`` and ``country`` say whose chart it is, for the page's title.
    """

    size = max(1, min(limit, 50))
    wanted = country.strip().lower()
    if not _COUNTRY.match(wanted):
        wanted = _DEFAULT_COUNTRY

    def extra(ask: Callable[[], Any], none: Any) -> Any:
        try:
            return ask()
        except ValueError:
            return none

    def songs_of(place: str) -> list[dict[str, Any]]:
        return _apple_chart(place, 'songs', size)

    try:
        songs = songs_of(wanted)
    except ValueError:
        if wanted == _DEFAULT_COUNTRY:
            raise
        wanted = _DEFAULT_COUNTRY
        songs = songs_of(wanted)
    with ThreadPoolExecutor(max_workers=2) as pool:
        albums = pool.submit(
            extra, lambda: _apple_chart(wanted, 'albums', size), []
        )
        others = pool.submit(
            extra,
            lambda: _youtube_charts(wanted),
            {'artists': [], 'playlists': []},
        )
        album_rows, rest = albums.result(), others.result()
    with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
        matched = pool.map(_apple_album, album_rows)
        tracks = [song for song in pool.map(_apple_song, songs) if song]
    return {
        'source': 'applemusic',
        'country': wanted.upper(),
        'tracks': tracks,
        'albums': [row for row in matched if row],
        'artists': rest['artists'][:size],
        'playlists': rest['playlists'][:size],
    }


# ── Discover ────────────────────────────────────────────────────────────

#: Set before an artist's key (or a Spotify album's id) in Discover's
#: caches, so answers with YouTube Music's ids and Deezer's never mix, and
#: Deezer's are still there if it opens again.
_CACHE_PREFIX = 'youtube:'


class YouTubeCaches:
    """A :class:`downtify.discovery.discover.DiscoverStore` whose artist
    and album caches are kept apart from Deezer's. Everything else (listens,
    the block list) is the store's own."""

    def __init__(self, store: Any) -> None:
        self._store = store

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)

    def cached_related(self, key: str) -> Any:
        return self._store.cached_related(_CACHE_PREFIX + key)

    def save_related(self, key: str, *args: Any, **kwargs: Any) -> None:
        self._store.save_related(_CACHE_PREFIX + key, *args, **kwargs)

    def cached_deezer(self, key: str, part: str) -> Any:
        return self._store.cached_deezer(_CACHE_PREFIX + key, part)

    def save_deezer(self, key: str, *args: Any, **kwargs: Any) -> None:
        self._store.save_deezer(_CACHE_PREFIX + key, *args, **kwargs)

    def cached_album_match(self, spotify_id: str) -> Any:
        return self._store.cached_album_match(_CACHE_PREFIX + spotify_id)

    def save_album_match(
        self, spotify_id: str, *args: Any, **kwargs: Any
    ) -> None:
        self._store.save_album_match(
            _CACHE_PREFIX + spotify_id, *args, **kwargs
        )


_RELATED = {'lookup_id': lookup_artist_id, 'fetch_related': related_artists}
#: What each Discover answer asks instead of Deezer. There is no
#: counterpart to Deezer's "100% <artist>" playlists; Spotify's "This Is"
#: still fills that shelf.
_INSTEAD: dict[str, dict[str, Callable[..., Any]]] = {
    'recommendations': _RELATED,
    'collections': _RELATED,
    'deezer_collections': {
        **_RELATED,
        'fetch_albums': discover_albums,
        'fetch_playlist': lambda _name: None,
    },
    'spotify_collections': {**_RELATED, 'find_album': search_albums_by},
}


def discover(
    answer: Callable[..., dict[str, Any]],
    store: Any,
    *args: Any,
    **kwargs: Any,
) -> dict[str, Any]:
    """One of :mod:`downtify.discovery.discover`'s answers, from Deezer or,
    while Deezer is closed, from YouTube Music."""

    if not deezer_access.closed():
        found = answer(store, *args, **kwargs)
        # Those take a refusal as "some of it failed": ask again when it
        # turned out to be Deezer closing.
        if not (found.get('partial') and deezer_access.closed()):
            return found
    found = answer(
        YouTubeCaches(store), *args, **_INSTEAD[answer.__name__], **kwargs
    )
    for shelf in ('albums', 'more_albums'):
        for item in found.get(shelf) or []:
            album_id = item.get('deezer_album_id')
            if is_youtube_album(album_id):
                item['source'] = 'youtube'
                item['url'] = f'https://music.youtube.com/browse/{album_id}'
    return found


__all__ = [
    'ANY_ALBUM_ID',
    'ANY_ARTIST_ID',
    'YouTubeCaches',
    'album',
    'artist',
    'artist_albums',
    'artist_picture',
    'artist_songs',
    'chart',
    'discover',
    'is_youtube_album',
    'is_youtube_artist',
    'or_fallback',
    'search',
]
