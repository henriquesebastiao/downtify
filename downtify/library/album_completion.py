"""Complete an album: the songs a library album is missing (issue #724).

Importing playlists leaves albums with a song or two. **Complete album**
on an album's page looks the album up and offers the rest of it:

1. **Editions.** The album is looked up by album artist and title on
   Deezer (:func:`downtify.metadata.deezer.search_albums_by`, the search
   Discover matches albums with). A listing counts only when it is the
   same album by :func:`downtify.discovery.discover.album_key` - same
   artist, same title once edition suffixes like ``(Deluxe Edition)`` or
   ``[Remastered]`` are dropped - and each one's track list is read
   (:func:`downtify.metadata.deezer.album_release`). When Deezer lists
   none, or can't be reached, YouTube Music's album search is asked
   instead. At most :data:`CANDIDATES_MAX` editions, and two listings
   with the same track list are one.
2. **What the library has.** A song counts only when the library has it
   **on this album** - one of the album page's own files - never the copy
   on a greatest hits or a single. It is matched the way an artist watch
   matches songs (:class:`downtify.library.songs.LibrarySongs`): the same
   ISRC, or the same song key (:func:`downtify.library.songs.song_identity`)
   and a close length, so a live version or a remix is not the album's
   song. On the album itself the length may be off by up to
   :data:`ALBUM_SONG_SECONDS`, and when either length is unknown the song
   key alone decides. Only the files the caller may see count
   (``allowed_keys``), like every library listing.
3. **The pick.** The edition holding most of the album's songs comes
   first; on a tie, the one whose length is closest to the album's (so
   the standard edition beats the deluxe one), then the catalogue's own
   order.
4. **Joining the album.** The tracks come ready to queue: album title,
   album artist and year are the library album's, the track numbers the
   edition's, so a download lands in the album (and its folder, with
   *Organize by artist/album*) instead of starting a second one.

The editions found are kept for :data:`CACHE_SECONDS` per album, so
opening the dialog again doesn't ask Deezer again; what the library has
is worked out on every request.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Collection, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Optional

from loguru import logger

from downtify.discovery.discover import album_key
from downtify.library.catalog import (
    LibraryContext,
    album_owner_of,
    listing_for_request,
)
from downtify.library.songs import LibrarySongs, song_identity
from downtify.metadata import deezer
from downtify.sources import providers

#: Most editions offered for one album.
CANDIDATES_MAX = 5

#: How long the editions found for an album are kept (seconds).
CACHE_SECONDS = 600.0

#: Most albums kept in the cache at once.
_CACHE_MAX = 256

#: How far (seconds) a file's length may be from the edition's track on
#: the album itself. Wider than an artist watch's
#: :data:`~downtify.library.songs.SAME_SONG_SECONDS`, which compares songs
#: across releases: YouTube's audio of a song often runs a few seconds
#: longer than the catalogue says (seen live: 220 s for Deezer's 217 s
#: Portishead - Pedestal, right after Complete album downloaded it), while
#: another recording under the same title - a live take or an extended
#: mix tagged without saying so - is further off still.
ALBUM_SONG_SECONDS = 10.0

_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_cache_lock = threading.Lock()

SOURCE_DEEZER = 'deezer'
SOURCE_YOUTUBE = 'youtube'


class AlbumNotInLibrary(LookupError):
    """The caller's library has no album by that artist and title."""


class LookupFailed(ValueError):
    """No catalogue could be asked about the album."""


@dataclass
class Lookup:
    """How to look an album up - the real catalogues by default; tests
    pass their own."""

    search_deezer: Callable[[str, str], list[dict[str, Any]]] = (
        deezer.search_albums_by
    )
    read_deezer: Callable[[str], dict[str, Any]] = deezer.album_release
    search_youtube: Callable[..., list[dict[str, Any]]] = (
        providers.search_albums
    )
    read_youtube: Callable[[str], list[dict[str, Any]]] = (
        providers.album_tracks_from_browse_id
    )


def clear_cache() -> None:
    """Forget every edition looked up so far."""

    with _cache_lock:
        _cache.clear()


# ── The library album ───────────────────────────────────────────────────


def album_rows(
    entries: Iterable[dict[str, Any]], artist: str, title: str
) -> list[dict[str, Any]]:
    """The listing rows of the album *artist* - *title*, grouped the way
    the Library groups albums (album artist as listed, then title, case
    aside - see ``_group_albums`` in :mod:`downtify.library.catalog`)."""

    want_artist = str(artist or '').strip().casefold()
    want_title = str(title or '').strip().casefold()
    return [
        entry
        for entry in entries
        if str(entry.get('album') or '').strip().casefold() == want_title
        and album_owner_of(entry).casefold() == want_artist
    ]


def _album_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    first = rows[0]
    year = next((str(r.get('year') or '') for r in rows if r.get('year')), '')
    release_date = next(
        (
            str(r.get('release_date') or '')
            for r in rows
            if r.get('release_date')
        ),
        '',
    )
    return {
        'artist': album_owner_of(first),
        'title': str(first.get('album') or '').strip(),
        'year': year,
        'release_date': release_date or year,
        'compilation': any(bool(r.get('compilation')) for r in rows),
        'track_count': len(rows),
    }


# ── Editions ────────────────────────────────────────────────────────────


def _deezer_edition(album: dict[str, Any]) -> Optional[dict[str, Any]]:
    tracks = [t for t in album.get('tracks') or [] if isinstance(t, dict)]
    if not tracks:
        return None
    return {
        'source': SOURCE_DEEZER,
        'id': str(album.get('album_id') or ''),
        'url': str(album.get('url') or ''),
        'title': str(album.get('name') or ''),
        'artist': str(album.get('artist') or ''),
        'year': str(album.get('year') or ''),
        'cover_url': str(album.get('cover_url') or ''),
        'release_type': str(album.get('release_type') or ''),
        'track_count': len(tracks),
        'tracks': tracks,
    }


def _deezer_editions(
    artist: str, title: str, lookup: Lookup
) -> tuple[list[dict[str, Any]], bool]:
    """Deezer's editions of the album and whether some couldn't be read.
    Raises :class:`ValueError` when Deezer can't be searched, or none of
    the editions it lists could be read."""

    wanted = album_key(artist, title)
    ids = list(
        dict.fromkeys(
            str(row.get('album_id') or '')
            for row in lookup.search_deezer(artist, title)
            if isinstance(row, dict)
            and row.get('album_id')
            and album_key(
                str(row.get('artist') or ''), str(row.get('name') or '')
            )
            == wanted
        )
    )[:CANDIDATES_MAX]
    if not ids:
        return [], False

    def read(album_id: str) -> Optional[dict[str, Any]]:
        try:
            return _deezer_edition(lookup.read_deezer(album_id))
        except ValueError:
            logger.opt(exception=True).debug(
                'Complete album: Deezer album {} could not be read', album_id
            )
            return None

    with ThreadPoolExecutor(max_workers=len(ids)) as pool:
        read_back = list(pool.map(read, ids))
    editions = [edition for edition in read_back if edition]
    if not editions:
        raise LookupFailed('Deezer could not read the album')
    return editions, len(editions) < len(ids)


def _youtube_editions(
    artist: str, title: str, lookup: Lookup
) -> list[dict[str, Any]]:
    """YouTube Music's editions of the album (``[]`` when it has none or
    can't be reached - its search doesn't tell the two apart)."""

    wanted = album_key(artist, title)
    editions: list[dict[str, Any]] = []
    for row in lookup.search_youtube(f'{artist} {title}'):
        if len(editions) >= CANDIDATES_MAX:
            break
        if not isinstance(row, dict) or not row.get('album_id'):
            continue
        names = [*(row.get('artists') or []), row.get('artist')]
        name = str(row.get('name') or '')
        if not any(album_key(str(by or ''), name) == wanted for by in names):
            continue
        tracks = [
            t
            for t in lookup.read_youtube(str(row['album_id'])) or []
            if isinstance(t, dict)
        ]
        if not tracks:
            continue
        editions.append({
            'source': SOURCE_YOUTUBE,
            'id': str(row['album_id']),
            'url': str(row.get('url') or ''),
            'title': str(row.get('name') or ''),
            'artist': str(row.get('artist') or ''),
            'year': str(row.get('year') or ''),
            'cover_url': str(row.get('cover_url') or ''),
            'release_type': str(row.get('release_type') or ''),
            'track_count': len(tracks),
            'tracks': tracks,
        })
    return editions


def _distinct(editions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*editions* without a second listing of one release - the same title
    and track list (Deezer often lists a release under several ids)."""

    seen: set[tuple[str, ...]] = set()
    kept: list[dict[str, Any]] = []
    for edition in editions:
        identity = (
            str(edition['title']).casefold(),
            *(song_identity(song) for song in edition['tracks']),
        )
        if identity in seen:
            continue
        seen.add(identity)
        kept.append(edition)
    return kept


def find_editions(
    artist: str, title: str, lookup: Optional[Lookup] = None
) -> tuple[list[dict[str, Any]], bool]:
    """``(editions, partial)`` of the album *artist* - *title*: Deezer's,
    else YouTube Music's. *partial* when some couldn't be read (Deezer
    unreachable while YouTube Music answered, an edition's track list
    failing). A complete answer is cached for :data:`CACHE_SECONDS`.

    Raises :class:`LookupFailed` when Deezer can't be asked and YouTube
    Music has nothing either."""

    lookup = lookup or Lookup()
    key = album_key(artist, title)
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None and now - hit[0] < CACHE_SECONDS:
            return hit[1], False
    failed = False
    try:
        editions, partial = _deezer_editions(artist, title, lookup)
    except ValueError:
        logger.opt(exception=True).info(
            'Complete album: Deezer lookup failed for {!r} - {!r}',
            artist,
            title,
        )
        editions, partial, failed = [], True, True
    if not editions:
        editions = _youtube_editions(artist, title, lookup)
        if failed and not editions:
            raise LookupFailed(
                'Could not reach Deezer to look this album up. '
                'Try again in a moment.'
            )
    editions = _distinct(editions)
    if not partial:
        with _cache_lock:
            if len(_cache) >= _CACHE_MAX:
                _cache.clear()
            _cache[key] = (now, editions)
    return editions, partial


# ── What the library has, and the pick ──────────────────────────────────


def _length(value: Any) -> float:
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


class _AlbumSongs:
    """The album's own files by song (see the module docstring, 2.)."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._songs = LibrarySongs(rows)
        self._by_key: dict[str, list[tuple[str, float]]] = {}
        for row in rows:
            file = str(row.get('file') or '').replace('\\', '/')
            key = song_identity({
                'artists': row.get('artist'),
                'name': row.get('title'),
            })
            if file and key:
                self._by_key.setdefault(key, []).append((
                    file,
                    _length(row.get('duration')),
                ))

    def file_for(self, song: dict[str, Any]) -> Optional[str]:
        """The album's file holding *song*, else ``None``."""

        found = self._songs.find(song)
        if found:
            return found
        # On this album a looser length will do, and an unknown one
        # leaves the song key alone to decide; the closest length wins.
        length = _length(song.get('duration'))
        close = [
            (abs(other - length) if length > 0 and other > 0 else 0.0, file)
            for file, other in self._by_key.get(song_identity(song), ())
            if length <= 0
            or other <= 0
            or abs(other - length) <= ALBUM_SONG_SECONDS
        ]
        return min(close)[1] if close else None


def _joining_fields(album: dict[str, Any]) -> dict[str, Any]:
    """The song fields that make a download a track of *album*: its title,
    album artist and compilation flag as the Library groups it (a
    "Various Artists" album artist only with the flag, see
    :func:`~downtify.library.catalog.album_owner_of`), and its year when
    it has one - media servers can split an album by date."""

    fields: dict[str, Any] = {
        'album_name': album['title'],
        'album_artist': album['artist'],
        'compilation': album['compilation'],
    }
    if album['year']:
        fields.update(year=album['year'], release_date=album['release_date'])
    return fields


def rank_editions(
    editions: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    album: dict[str, Any],
) -> list[dict[str, Any]]:
    """*editions*, each with ``owned_count`` and its tracks marked
    ``owned`` (with the ``library_file`` holding them), best pick first
    (see the module docstring, 3.). The tracks carry the fields that make
    them the album's (4.)."""

    songs = _AlbumSongs(rows)
    joining = _joining_fields(album)
    ranked: list[dict[str, Any]] = []
    for edition in editions:
        tracks: list[dict[str, Any]] = []
        files: set[str] = set()
        for song in edition['tracks']:
            file = songs.file_for(song)
            track = {**song, **joining, 'owned': bool(file)}
            if file:
                track['library_file'] = file
                files.add(file)
            tracks.append(track)
        ranked.append({
            **edition,
            'owned_count': len(files),
            'tracks': tracks,
        })
    count = len(rows)
    return sorted(
        ranked,
        key=lambda e: (-e['owned_count'], abs(e['track_count'] - count)),
    )


def complete_album(
    ctx: LibraryContext,
    artist: str,
    title: str,
    *,
    allowed_keys: Optional[Collection[str]] = None,
    lookup: Optional[Lookup] = None,
) -> dict[str, Any]:
    """``{album, candidates, partial}`` for ``GET
    /api/library/albums/complete``: the library album, then its editions
    best pick first (``[]`` when no catalogue lists it).

    Raises :class:`AlbumNotInLibrary` when the caller's library has no
    such album, :class:`LookupFailed` when no catalogue could be asked.
    """

    rows = album_rows(
        listing_for_request(ctx, allowed_keys=allowed_keys), artist, title
    )
    if not rows:
        raise AlbumNotInLibrary(f'{artist} - {title}')
    album = _album_summary(rows)
    editions, partial = find_editions(album['artist'], album['title'], lookup)
    return {
        'album': {
            key: album[key]
            for key in ('artist', 'title', 'year', 'track_count')
        },
        'candidates': rank_editions(editions, rows, album),
        'partial': partial,
    }
