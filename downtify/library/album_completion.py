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
   key alone decides. A song still not found is looked for among the
   album's files that are none of the edition's other songs, by title
   alone (:func:`_spelling_key`): the same words, however they are
   ordered, repeated and bracketed - ``Angel (Live) [1998 Remaster]
   (Live; 1998 Remaster)`` in a tag is the catalogue's ``Angel (Live;
   1998 Remaster)`` - whoever is credited first, and as written when the
   title has no letter or digit (``#``). A word on one side only
   (``Live``, ``Remix``) still makes it another recording - except in
   the file at the song's own track number
   (:meth:`_AlbumSongs.version_at_its_place`): catalogues don't name a
   version alike, so ``Bella Ciao`` at 15 is the tag's ``Bella Ciao
   (Versione italiana)`` at 15 when the lengths agree. Last, a file
   at the song's own track number whose length is within
   :data:`SAME_PLACE_SECONDS` counts under a title that is the song's
   before any brackets, a letter or two off (:func:`_near_titles`):
   ``Reven Hill`` for ``Raven Hill``, or ``Gedenket der Toten (Bonus
   Track)`` for the ``Gedenket Der Toten (Hellenische Version)`` the
   catalogue names that bonus track by - its place and length already
   say which recording it is. Only the files the caller may see count
   (``allowed_keys``), like every library listing.

   A song not found, whose title the album does have at the song's own
   track number (spelled alike, or with guests credited on one side
   only), is there **in another version**
   (:meth:`_AlbumSongs.other_version`): the audio of its video, a single
   edit, a download cut short. Its track stays not ``owned`` and says so
   in ``other_version`` (the file and its length), so that the file can
   be compared and replaced instead of the song being downloaded next to
   it. A file an admin kept after comparing
   (:class:`downtify.library.kept_versions.KeptVersions`, ``kept``) is
   the album's song: ``owned``, marked ``kept_version``.
3. **The pick.** The edition holding most of the album's songs comes
   first; on a tie, the one whose length is closest to the album's (so
   the standard edition beats the deluxe one), then the catalogue's own
   order.
4. **Joining the album.** The tracks come ready to queue: album title,
   album artist and year are the library album's, the track numbers the
   edition's, so a download lands in the album (and its folder, with
   *Organize by artist/album*) instead of starting a second one.
5. **What a download would only duplicate.** A song the album lacks may
   still be in the library: on another album, a single, a greatest hits,
   another folder of the same album, or twice on the edition. Such a
   track carries ``in_library`` - the file holding it, found the way
   an artist watch finds songs (:meth:`LibrarySongs.holding
   <downtify.library.songs.LibrarySongs.holding>`) across every file the
   caller may see - and is not ticked at first. So does a track whose
   number is held by one of the album's files that is none of the
   edition's songs (``place_taken``): the same song under a title too far
   off to match (``04:00`` for ``4am``), or another edition's track; a
   download would put a second song at that number. Not when the edition
   repeats its numbers (several discs: the files carry no disc). When at
   least :data:`TAKEN_PLACES_MIN` of an edition's missing songs, and at
   least half of them, sit at taken places, the edition's track list is
   another release's than the album's files (``tracklist_differs``) and
   nothing of it is downloaded in bulk.

The editions found are kept for :data:`CACHE_SECONDS` per album, so
opening the dialog again doesn't ask Deezer again, and for weeks in
:class:`downtify.library.album_editions.AlbumEditions` when the caller
passes it (``store``); what the library has is worked out on every
request. An album here is the Library's (:func:`_kept_key`): ``Schock``
and ``Schock (Live)`` each keep their own answer.

The Doctor's **Incomplete albums** check
(:mod:`downtify.doctor.incomplete_albums`) runs the same steps for every
library album through :func:`completion_for` - the core of
:func:`complete_album` - reading at most :data:`SCAN_CANDIDATES` editions
per album.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Collection, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Optional

from loguru import logger

from downtify.discovery.discover import album_key
from downtify.library.album_editions import AlbumEditions
from downtify.library.catalog import (
    LibraryContext,
    album_owner_of,
    fold_text,
    listing_for_request,
)
from downtify.library.songs import LibrarySongs, song_identity
from downtify.metadata import deezer
from downtify.sources import providers

#: Most editions offered for one album.
CANDIDATES_MAX = 5

#: At least this many of an edition's missing songs at numbers the
#: album's other files hold (and at least half of them) make its track
#: list another release's (see the module docstring, 5.).
TAKEN_PLACES_MIN = 2

#: Most editions read per album by the Doctor's library-wide check: the
#: catalogue lists the best matches first, and each read is a request.
SCAN_CANDIDATES = 3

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

#: How far (seconds) a file at a song's own track number may be from its
#: length to count under a title that only resembles the song's
#: (:func:`_near_titles`): the length is what says it is the same
#: recording, so it must agree as closely as across catalogues
#: (:data:`~downtify.library.songs.SAME_SONG_SECONDS`).
SAME_PLACE_SECONDS = 3.0

#: How alike two titles before their brackets must be
#: (:class:`difflib.SequenceMatcher` ratio) at the same place and length:
#: a letter or two off in ten (``reven hill`` / ``raven hill`` is 0.9).
NEAR_TITLE_RATIO = 0.85

#: Shorter titles before their brackets must be the same: a letter is
#: too much of ``Fire``.
NEAR_TITLE_MIN = 6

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


def _same_album_key(entry: dict[str, Any]) -> tuple[str, str]:
    return (
        album_owner_of(entry).casefold(),
        str(entry.get('album') or '').strip().casefold(),
    )


def album_rows(
    entries: Iterable[dict[str, Any]], artist: str, title: str
) -> list[dict[str, Any]]:
    """The listing rows of the album *artist* - *title*, grouped the way
    the Library groups albums (album artist as listed, then title, case
    aside - see ``_group_albums`` in :mod:`downtify.library.catalog`)."""

    wanted = (
        str(artist or '').strip().casefold(),
        str(title or '').strip().casefold(),
    )
    return [entry for entry in entries if _same_album_key(entry) == wanted]


def library_albums(
    entries: Iterable[dict[str, Any]],
) -> list[list[dict[str, Any]]]:
    """Every album's listing rows, grouped as :func:`album_rows` finds
    one album (tracks without an album tag are no album)."""

    albums: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for entry in entries:
        key = _same_album_key(entry)
        if key[1]:
            albums.setdefault(key, []).append(entry)
    return list(albums.values())


def album_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The album *rows* make up, as the Library shows it: album artist,
    title, year (and release date), whether it is a compilation and how
    many tracks it has."""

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
    artist: str, title: str, lookup: Lookup, limit: int
) -> tuple[list[dict[str, Any]], bool, bool]:
    """Deezer's editions of the album (at most *limit*), whether some
    couldn't be read and whether it lists more than *limit*. Raises
    :class:`ValueError` when Deezer can't be searched, or none of the
    editions it lists could be read."""

    wanted = album_key(artist, title)
    listed = list(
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
    )
    ids = listed[:limit]
    if not ids:
        return [], False, False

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
    return editions, len(editions) < len(ids), len(listed) > len(ids)


def _youtube_editions(
    artist: str, title: str, lookup: Lookup, limit: int
) -> tuple[list[dict[str, Any]], bool]:
    """YouTube Music's editions of the album (at most *limit*; ``[]``
    when it has none or can't be reached - its search doesn't tell the
    two apart) and whether it lists more."""

    wanted = album_key(artist, title)

    def same_album(row: Any) -> bool:
        if not isinstance(row, dict) or not row.get('album_id'):
            return False
        names = [*(row.get('artists') or []), row.get('artist')]
        name = str(row.get('name') or '')
        return any(album_key(str(by or ''), name) == wanted for by in names)

    rows = [
        row
        for row in lookup.search_youtube(f'{artist} {title}')
        if same_album(row)
    ]
    editions: list[dict[str, Any]] = []
    read = 0
    for row in rows:
        if len(editions) >= limit:
            break
        read += 1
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
    return editions, read < len(rows)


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


def _kept_key(artist: str, title: str) -> str:
    """What the editions found for the album *artist* - *title* are kept
    by: the album as the Library groups it (:func:`album_rows`), not
    :func:`album_key` alone. ``Schock`` and ``Schock (Live)`` are one
    album by that key - which is what lets a deluxe edition be found -
    but each is searched for under its own title, and the catalogue's
    answer for one is not the other's."""

    return f'{album_key(artist, title)}|{str(title or "").strip().casefold()}'


def find_editions(
    artist: str,
    title: str,
    lookup: Optional[Lookup] = None,
    *,
    store: Optional[AlbumEditions] = None,
    limit: int = CANDIDATES_MAX,
) -> tuple[list[dict[str, Any]], bool]:
    """``(editions, partial)`` of the album *artist* - *title*: Deezer's,
    else YouTube Music's, at most *limit*. *partial* when some couldn't
    be read (Deezer unreachable while YouTube Music answered, an
    edition's track list failing). A complete answer is cached for
    :data:`CACHE_SECONDS` (when it read every edition the dialog would)
    and kept in *store* for weeks.

    Raises :class:`LookupFailed` when Deezer can't be asked and YouTube
    Music has nothing either."""

    lookup = lookup or Lookup()
    key = _kept_key(artist, title)
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None and now - hit[0] < CACHE_SECONDS:
            return hit[1], False
    if store is not None:
        kept = store.get(key, candidates=limit)
        if kept is not None:
            return kept, False
    failed = False
    more = False
    try:
        editions, partial, more = _deezer_editions(
            artist, title, lookup, limit
        )
    except ValueError:
        logger.opt(exception=True).info(
            'Complete album: Deezer lookup failed for {!r} - {!r}',
            artist,
            title,
        )
        editions, partial, failed = [], True, True
    if not editions:
        editions, more = _youtube_editions(artist, title, lookup, limit)
        if failed and not editions:
            raise LookupFailed(
                'Could not reach Deezer to look this album up. '
                'Try again in a moment.'
            )
    editions = _distinct(editions)
    if not partial:
        if limit >= CANDIDATES_MAX or not more:
            with _cache_lock:
                if len(_cache) >= _CACHE_MAX:
                    _cache.clear()
                _cache[key] = (now, editions)
        if store is not None:
            store.put(
                key,
                editions,
                candidates=limit,
                more=more,
                artist=artist,
                title=title,
            )
    return editions, partial


def kept_editions(
    artist: str, title: str, store: Optional[AlbumEditions] = None
) -> Optional[list[dict[str, Any]]]:
    """The editions found lately for the album *artist* - *title* (in
    memory, else in *store*), without asking a catalogue; ``None`` when
    there are none."""

    key = _kept_key(artist, title)
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]
    if store is None:
        return None
    return store.get(key, candidates=1)


# ── What the library has, and the pick ──────────────────────────────────


def _length(value: Any) -> float:
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


def _spelling_key(title: Any) -> str:
    """*title* as the album's own files compare it once the song key has
    found nothing: its words, whatever their order, repetition and
    brackets, and without the word saying it is remastered. Two
    catalogues spell one recording ``Angel (Live at Brixton) [1998
    Remaster]`` and ``Angel (Live at Brixton; 1998 Remaster)``, and a tag
    can hold both at once; the song key drops a whole bracket naming a
    remaster, so it tells those apart. A title without a letter or digit
    (``#``, ``...``) is compared as written. ``''`` for no title."""

    text = ' '.join(str(title or '').split())
    return ' '.join(sorted(_title_words(text))) or text.casefold()


def _title_words(title: Any) -> frozenset[str]:
    """The words of *title* as :func:`_spelling_key` compares them."""

    spaced = ''.join(
        ch if ch.isalnum() else ' ' for ch in fold_text(str(title or ''))
    )
    return frozenset(
        word for word in spaced.split() if not word.startswith('remaster')
    )


def _key_of(file: Any) -> str:
    """A library path as :class:`~downtify.library.kept_versions.KeptVersions`
    keeps it."""

    return str(file or '').replace('\\', '/').strip().strip('/')


def _number(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


_BRACKETED = re.compile(r'[(\[][^)\]]*[)\]]')


def _base_title(title: Any) -> str:
    """*title* before its brackets, folded and with only letters and
    digits: ``Gedenket der Toten (Bonus Track)`` is ``gedenket der
    toten``. ``''`` when nothing is left."""

    text = _BRACKETED.sub(' ', fold_text(str(title or '')))
    return ' '.join(
        ''.join(ch if ch.isalnum() else ' ' for ch in text).split()
    )


def _near_titles(one: str, other: str) -> bool:
    """Whether two titles before their brackets (:func:`_base_title`)
    name one song at the same place and length: the same, or - both at
    least :data:`NEAR_TITLE_MIN` long - with the same digits and a letter
    or two off (:data:`NEAR_TITLE_RATIO`); ``Part 1`` is not ``Part 2``."""

    if not one or not other:
        return False
    if one == other:
        return True
    if min(len(one), len(other)) < NEAR_TITLE_MIN:
        return False
    digits = [ch for ch in one if ch.isdigit()]
    if digits != [ch for ch in other if ch.isdigit()]:
        return False
    return SequenceMatcher(None, one, other).ratio() >= NEAR_TITLE_RATIO


def _closest(
    files: Iterable[tuple[str, float]],
    length: float,
    taken: Collection[str] = (),
) -> Optional[str]:
    """Of *files* (``(file, length)``) not in *taken*, the one closest
    to *length* and no further off than :data:`ALBUM_SONG_SECONDS`; an
    unknown length on either side leaves the choice to the title."""

    close = [
        (abs(other - length) if length > 0 and other > 0 else 0.0, file)
        for file, other in files
        if file not in taken
        and (
            length <= 0
            or other <= 0
            or abs(other - length) <= ALBUM_SONG_SECONDS
        )
    ]
    return min(close)[1] if close else None


class _AlbumSongs:
    """The album's own files by song (see the module docstring, 2.)."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._songs = LibrarySongs(rows)
        self._by_key: dict[str, list[tuple[str, float]]] = {}
        self._by_spelling: dict[str, list[tuple[str, float]]] = {}
        self._by_place: dict[int, list[tuple[str, float, frozenset[str]]]] = {}
        # A file at its track number, under its title's spelling and its
        # song key (both, see other_version).
        self._at_place: dict[tuple[int, str], list[tuple[str, float]]] = {}
        # By track number: the file, its length and its title before any
        # brackets (see same_at_its_place).
        self._by_number: dict[int, list[tuple[str, float, str]]] = {}
        for row in rows:
            file = str(row.get('file') or '').replace('\\', '/')
            if not file:
                continue
            held = (file, _length(row.get('duration')))
            place = _number(row.get('track_number'))
            words = _title_words(row.get('title'))
            if place and words:
                self._by_place.setdefault(place, []).append((*held, words))
            if place:
                self._by_number.setdefault(place, []).append((
                    *held,
                    _base_title(row.get('title')),
                ))
            key = song_identity({
                'artists': row.get('artist'),
                'name': row.get('title'),
            })
            if key:
                self._by_key.setdefault(key, []).append(held)
                self._at_place.setdefault((place, key), []).append(held)
            spelling = _spelling_key(row.get('title'))
            if spelling:
                self._by_spelling.setdefault(spelling, []).append(held)
                self._at_place.setdefault((place, spelling), []).append(held)

    def file_for(self, song: dict[str, Any]) -> Optional[str]:
        """The album's file holding *song*, else ``None``."""

        found = self._songs.find(song)
        if found:
            return found
        # On this album a looser length will do, and an unknown one
        # leaves the song key alone to decide; the closest length wins.
        return _closest(
            self._by_key.get(song_identity(song), ()),
            _length(song.get('duration')),
        )

    def other_version(
        self, song: dict[str, Any], taken: Collection[str]
    ) -> Optional[tuple[str, float]]:
        """The album's file - with its length - that sits at *song*'s own
        track number under *song*'s title and is none of *taken*, else
        ``None``. Asked for a song no file was found for, so its length
        is further off than :data:`ALBUM_SONG_SECONDS`: the song in
        another version (the audio of its video, a single edit, a cut-off
        download), not a song the album lacks. The title is its spelling
        (:func:`_spelling_key`) or the song key, which leaves out the
        guests a tag credits and a catalogue doesn't (``Song (feat. A &
        B)`` is ``Song``) but keeps ``Live``, ``Remix`` and the like:
        those name another recording, which the album lacks. The closest
        in length when there are two."""

        place = _number(song.get('track_number'))
        if not place:
            return None
        length = _length(song.get('duration'))
        names = {_spelling_key(song.get('name')), song_identity(song)} - {''}
        held = [
            (abs(other - length), file, other)
            for name in names
            for file, other in self._at_place.get((place, name), ())
            if file not in taken
        ]
        return min(held)[1:] if held else None

    def spelled_alike(
        self, song: dict[str, Any], taken: Collection[str]
    ) -> Optional[str]:
        """The album's file holding *song* under another spelling of its
        title or with another artist credited first
        (:func:`_spelling_key`), else ``None``. Never one of *taken*, the
        files that are the edition's other songs."""

        return _closest(
            self._by_spelling.get(_spelling_key(song.get('name')), ()),
            _length(song.get('duration')),
            taken,
        )

    def version_at_its_place(
        self, song: dict[str, Any], taken: Collection[str]
    ) -> Optional[str]:
        """The album's file at *song*'s own track number whose title is
        the song's with words added or left out, else ``None``: two
        catalogues don't name a version alike (``Bella Ciao`` and ``Bella
        Ciao (Versione italiana)``, ``Flag of Hate (EP Version)`` and
        ``Flag of Hate``). Never one of *taken*."""

        words = _title_words(song.get('name'))
        if not words:
            return None
        return _closest(
            (
                (file, length)
                for file, length, other in self._by_place.get(
                    _number(song.get('track_number')), ()
                )
                if words <= other or other <= words
            ),
            _length(song.get('duration')),
            taken,
        )

    def same_at_its_place(
        self, song: dict[str, Any], taken: Collection[str]
    ) -> Optional[str]:
        """The album's file at *song*'s own track number, within
        :data:`SAME_PLACE_SECONDS` of its length, whose title resembles
        the song's (:func:`_near_titles`), else ``None``: a typo in the
        tag, or a bracket only one side has. Both lengths must be known.
        Never one of *taken*."""

        length = _length(song.get('duration'))
        number = _number(song.get('track_number'))
        if length <= 0 or not number:
            return None
        title = _base_title(song.get('name'))
        close = [
            (abs(other - length), file)
            for file, other, name in self._by_number.get(number, ())
            if file not in taken
            and other > 0
            and abs(other - length) <= SAME_PLACE_SECONDS
            and _near_titles(title, name)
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
    kept: Collection[str] = (),
) -> list[dict[str, Any]]:
    """*editions*, each with ``owned_count`` and its tracks marked
    ``owned`` (with the ``library_file`` holding them), best pick first
    (see the module docstring, 3.). A track the album has in another
    version carries ``other_version`` (``{library_file, duration}``)
    instead - unless its file is one of *kept*, the files an admin kept
    as the album's song: then it is ``owned`` and ``kept_version``. The
    tracks carry the fields that make them the album's (4.)."""

    songs = _AlbumSongs(rows)
    joining = _joining_fields(album)
    ranked: list[dict[str, Any]] = []
    for edition in editions:
        found = [songs.file_for(song) for song in edition['tracks']]
        files = {file for file in found if file}
        # Spelled differently in the tag, then a version only one side
        # names, then a near title at the song's place and length; only
        # a file that is none of the edition's other songs.
        for alike in (
            songs.spelled_alike,
            songs.version_at_its_place,
            songs.same_at_its_place,
        ):
            for index, song in enumerate(edition['tracks']):
                if not found[index]:
                    found[index] = alike(song, files)
                    if found[index]:
                        files.add(found[index])
        tracks: list[dict[str, Any]] = []
        # Files that are a missing song in another version: one each.
        others: set[str] = set()
        for song, file in zip(edition['tracks'], found):
            track = {**song, **joining, 'owned': bool(file)}
            if file:
                track['library_file'] = file
            else:
                other = songs.other_version(song, files | others)
                if other:
                    others.add(other[0])
                    if _key_of(other[0]) in kept:
                        # Compared and kept: the album's song.
                        track['owned'] = True
                        track['library_file'] = other[0]
                        track['kept_version'] = True
                    else:
                        track['other_version'] = {
                            'library_file': other[0],
                            'duration': other[1],
                        }
            tracks.append(track)
        ranked.append({
            **edition,
            'owned_count': len({
                t['library_file'] for t in tracks if t.get('owned')
            }),
            'tracks': tracks,
        })
    count = len(rows)
    return sorted(
        ranked,
        key=lambda e: (-e['owned_count'], abs(e['track_count'] - count)),
    )


def mark_held(
    candidates: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    library: Optional[LibrarySongs] = None,
) -> list[dict[str, Any]]:
    """*candidates* (:func:`rank_editions` for the album *rows* make
    up) with the songs a download would only duplicate marked
    ``in_library`` or ``place_taken``, and ``tracklist_differs`` on an
    edition that is another release (see the module docstring, 5.).
    *library*: every file the caller may see; the album's own files when
    not given."""

    held = library if library is not None else LibrarySongs(rows)
    return [_marked(edition, rows, held) for edition in candidates]


def _marked(
    edition: dict[str, Any],
    rows: list[dict[str, Any]],
    library: LibrarySongs,
) -> dict[str, Any]:
    tracks = edition['tracks']
    places = [_position(track.get('track_number')) for track in tracks]
    free = _free_places(tracks, rows, places)
    marked: list[dict[str, Any]] = []
    gaps = taken = 0
    for track, place in zip(tracks, places):
        # A song the album has in another version is not missing.
        if track.get('owned') or track.get('other_version'):
            marked.append(track)
            continue
        gaps += 1
        holder = library.holding(track)
        if holder:
            marked.append({**track, 'in_library': holder})
        elif place in free:
            marked.append({**track, 'place_taken': free[place]})
            taken += 1
        else:
            marked.append(track)
    edition = {**edition, 'tracks': marked}
    if taken >= TAKEN_PLACES_MIN and taken * 2 >= gaps:
        edition['tracklist_differs'] = True
    return edition


def _free_places(
    tracks: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    places: list[int],
) -> dict[int, str]:
    """The album's files that are none of the edition's songs, by
    track number; none when the edition repeats its numbers."""

    numbered = [place for place in places if place]
    if len(numbered) != len(set(numbered)):
        return {}
    used = {
        track.get('library_file') for track in tracks if track.get('owned')
    }
    used |= {
        track['other_version'].get('library_file')
        for track in tracks
        if track.get('other_version')
    }
    free: dict[int, str] = {}
    for row in rows:
        file = str(row.get('file') or '')
        place = _position(row.get('track_number'))
        if file and place and file not in used:
            free.setdefault(place, file)
    return free


def _position(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def completion_for(
    rows: list[dict[str, Any]],
    *,
    lookup: Optional[Lookup] = None,
    store: Optional[AlbumEditions] = None,
    limit: int = CANDIDATES_MAX,
    kept: Collection[str] = (),
    library: Optional[LibrarySongs] = None,
) -> dict[str, Any]:
    """``{album, candidates, partial}`` for the library album *rows*
    make up (:func:`album_rows`): the album, then its editions best pick
    first (``[]`` when no catalogue lists it), their tracks marked by
    :func:`mark_held` against *library*. What :func:`complete_album`
    answers, and what the Doctor's check decides each album by. *kept*:
    the files kept in their own version (see :func:`rank_editions`).

    Raises :class:`LookupFailed` when no catalogue could be asked.
    """

    album = album_summary(rows)
    editions, partial = find_editions(
        album['artist'], album['title'], lookup, store=store, limit=limit
    )
    return {
        'album': {
            key: album[key]
            for key in ('artist', 'title', 'year', 'track_count')
        },
        'candidates': mark_held(
            rank_editions(editions, rows, album, kept), rows, library
        ),
        'partial': partial,
    }


def describe_other_versions(
    completion: dict[str, Any],
    rows: list[dict[str, Any]],
    source_of: Callable[[str], Optional[dict[str, Any]]] = lambda file: None,
) -> dict[str, Any]:
    """*completion* with what the Compare view shows of each library file
    that holds a song in another version, added to its track's
    ``other_version``: ``title``, ``codec``, ``bitrate`` and
    ``sample_rate`` as the library reads them, and ``source`` - where Downtify got the audio,
    from *source_of* (``{kind, id, url}``: ``kind`` ``youtube`` with the
    video id, or ``link`` with the URL it came from), ``None`` when
    unknown."""

    by_file = {
        _key_of(row.get('file')): row for row in rows if row.get('file')
    }
    for candidate in completion.get('candidates') or []:
        for track in candidate.get('tracks') or []:
            other = track.get('other_version')
            if not other:
                continue
            row = by_file.get(_key_of(other.get('library_file'))) or {}
            for field in ('title', 'codec', 'bitrate', 'sample_rate'):
                other[field] = row.get(field) or None
            try:
                other['source'] = source_of(str(other['library_file']))
            except Exception:
                logger.opt(exception=True).debug(
                    'Complete album: no source for {!r}',
                    other.get('library_file'),
                )
                other['source'] = None
    return completion


def complete_album(
    ctx: LibraryContext,
    artist: str,
    title: str,
    *,
    allowed_keys: Optional[Collection[str]] = None,
    lookup: Optional[Lookup] = None,
    store: Optional[AlbumEditions] = None,
    kept: Collection[str] = (),
    source_of: Callable[[str], Optional[dict[str, Any]]] = lambda file: None,
) -> dict[str, Any]:
    """``{album, candidates, partial}`` for ``GET
    /api/library/albums/complete`` (see :func:`completion_for`), each
    song in another version described for comparing
    (:func:`describe_other_versions`).

    Raises :class:`AlbumNotInLibrary` when the caller's library has no
    such album, :class:`LookupFailed` when no catalogue could be asked.
    """

    listing = listing_for_request(ctx, allowed_keys=allowed_keys)
    rows = album_rows(listing, artist, title)
    if not rows:
        raise AlbumNotInLibrary(f'{artist} - {title}')
    return describe_other_versions(
        completion_for(
            rows,
            lookup=lookup,
            store=store,
            kept=kept,
            library=LibrarySongs(listing),
        ),
        rows,
        source_of,
    )
