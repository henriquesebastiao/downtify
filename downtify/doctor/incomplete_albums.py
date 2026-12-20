"""Incomplete albums: every library album missing songs (issue #724).

Importing playlists leaves albums with a song or two. **Complete album**
on an album's page (:mod:`downtify.library.album_completion`) offers one
album's missing songs; the Doctor's **Incomplete albums** section runs
the same steps for the whole library:

1. **Scope.** Every library album as the Library groups it, or only
   those with at least 2 or 3 songs (a one-song album is usually a
   playlist's song, not an album the user started). Compilations
   ("Various Artists") are left out unless asked for; albums the admin
   said they aren't interested in (:class:`IgnoredAlbums`) are skipped
   and only counted.
2. **Each album** goes through
   :func:`~downtify.library.album_completion.completion_for`, the core of
   the per-album route: the same lookup (Deezer, YouTube Music when Deezer
   lists nothing), the same ranking, the same "on this album" ownership.
   Its verdict is the best edition's: *complete* when the library has
   every song of it, *incomplete* when it lacks some, *to check* when
   all it lacks is there in another version (the song at its place under
   its title, in another length: the audio of its video, a single edit -
   nothing to download, but worth comparing), *not found* when no
   catalogue lists the album. A file an admin kept in its own version
   after comparing (:class:`~downtify.library.kept_versions.KeptVersions`)
   counts as the album's song. At most
   :data:`~downtify.library.album_completion.SCAN_CANDIDATES` editions are
   read per album, and the answers are kept for weeks
   (:class:`~downtify.library.album_editions.AlbumEditions`), so the next
   check only asks about new albums and expired answers.
3. **Failures.** An album whose lookup fails (Deezer unreachable and
   YouTube Music with nothing) is reported as *couldn't check* and isn't
   kept; the check goes on. After :data:`FAIL_STREAK` failures in a row
   the catalogues are taken for down and the check ends with
   :class:`CataloguesUnreachable` rather than keep asking.

4. **What a download would only duplicate.** Each album's tracks are
   marked against the whole library
   (:func:`~downtify.library.album_completion.mark_held`): a song the
   library already holds elsewhere (``held``), one whose number the
   album's own files hold with another song (``taken``), and an edition
   whose track list is another release's (``tracklist_differs``). They
   stay counted as missing, since the album lacks them, but
   ``to_download`` - what **Download** fetches - leaves them out.

:func:`missing_songs` turns an album's kept editions back into the songs
to queue (the edition's track numbers, the album's own title, album
artist and year), working out again what the library has by then and
leaving out what it would only duplicate - a song another picked album
queued a moment before included.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable, Collection, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database
from downtify.library.album_completion import (
    SCAN_CANDIDATES,
    Lookup,
    LookupFailed,
    album_summary,
    completion_for,
    library_albums,
    mark_held,
    rank_editions,
)
from downtify.library.album_editions import AlbumEditions
from downtify.library.songs import LibrarySongs

#: Albums looked up at once. Deezer's own throttle
#: (:func:`downtify.metadata.deezer._throttle`) still paces every request.
SCAN_WORKERS = 3
#: Lookups failing in a row before the catalogues are taken for down.
FAIL_STREAK = 5
#: Incomplete albums a check lists (its counts cover all of them).
LIST_MAX = 500
#: Albums a check names as "couldn't check" (the count covers all).
FAILED_EXAMPLES = 50
#: The "at least N songs" choices.
MIN_SONGS = (1, 2, 3)

COMPLETE = 'complete'
INCOMPLETE = 'incomplete'
TO_CHECK = 'to_check'
NOT_FOUND = 'not_found'
FAILED = 'failed'


class CataloguesUnreachable(RuntimeError):
    """:data:`FAIL_STREAK` lookups in a row failed."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def identity(artist: Any, title: Any) -> str:
    """An album's key as the Library groups it: album artist and title,
    case aside (see :func:`~downtify.library.album_completion.album_rows`)."""

    return '\x1f'.join((
        str(artist or '').strip().casefold(),
        str(title or '').strip().casefold(),
    ))


# ---------------------------------------------------------------------------
# Not interested
# ---------------------------------------------------------------------------


class IgnoredAlbums:
    """Albums an admin isn't interested in completing: the check skips
    them until **List them again**. Kept with the Doctor's other
    decisions (:class:`~downtify.doctor.duplicate_merge.KeptApart`)."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'doctor_dupes')
        if self.db.dialect is Dialect.SQLITE:
            # On PostgreSQL migration 0011 created it.
            with self.db.connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS albums_ignored (
                        artist_key TEXT NOT NULL,
                        title_key TEXT NOT NULL,
                        artist TEXT NOT NULL DEFAULT '',
                        title TEXT NOT NULL DEFAULT '',
                        ignored_at TEXT NOT NULL,
                        PRIMARY KEY (artist_key, title_key)
                    )
                """)

    def ignore(self, albums: Iterable[tuple[str, str]]) -> int:
        """Record *albums* (``(artist, title)``); returns the new ones."""

        rows = {}
        for artist, title in albums:
            key = identity(artist, title)
            artist_key, title_key = key.split('\x1f')
            if artist_key and title_key:
                rows[key] = (
                    artist_key,
                    title_key,
                    str(artist).strip()[:500],
                    str(title).strip()[:500],
                    _now(),
                )
        if not rows:
            return 0
        with self.db.connect() as conn:
            return conn.executemany(
                'INSERT INTO albums_ignored VALUES (?, ?, ?, ?, ?) '
                'ON CONFLICT DO NOTHING',
                list(rows.values()),
            ).rowcount

    def keys(self) -> set[str]:
        with self.db.connect() as conn:
            return {
                f'{row["artist_key"]}\x1f{row["title_key"]}'
                for row in conn.execute(
                    'SELECT artist_key, title_key FROM albums_ignored'
                ).fetchall()
            }

    def forget(self) -> int:
        """List every album again; returns how many were ignored."""

        with self.db.connect() as conn:
            return conn.execute('DELETE FROM albums_ignored').rowcount


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Scope:
    """Which albums a check looks at."""

    #: Albums with fewer songs in the library are left out.
    min_songs: int = 1
    #: Compilations ("Various Artists") too.
    compilations: bool = False

    def takes(self, rows: list[dict[str, Any]]) -> bool:
        if len(rows) < self.min_songs:
            return False
        return self.compilations or not album_summary(rows)['compilation']


class _Counted:
    """A :class:`Lookup` that counts the requests it makes."""

    def __init__(self, lookup: Lookup) -> None:
        self.calls = 0
        self._lock = threading.Lock()
        self.lookup = replace(
            lookup,
            search_deezer=self._wrap(lookup.search_deezer),
            read_deezer=self._wrap(lookup.read_deezer),
            search_youtube=self._wrap(lookup.search_youtube),
            read_youtube=self._wrap(lookup.read_youtube),
        )

    def _wrap(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        def counted(*args: Any, **kwargs: Any) -> Any:
            with self._lock:
                self.calls += 1
            return fn(*args, **kwargs)

        return counted


def _cover_file(rows: list[dict[str, Any]]) -> str:
    for row in rows:
        if row.get('has_cover'):
            return str(row.get('file') or '')
    return ''


def verdict_of(
    rows: list[dict[str, Any]], completion: dict[str, Any]
) -> dict[str, Any]:
    """The check's row for the album *rows* make up, from its
    :func:`~downtify.library.album_completion.completion_for` answer:
    the best edition's ``owned`` / ``total`` / ``missing`` songs, counted
    as the Complete album dialog counts them, and ``other_version``: the
    songs the album has in another version, neither owned nor missing
    (their files in ``other_files``, their places in ``other_at``). An
    album that lacks nothing else is :data:`TO_CHECK`, not incomplete."""

    album = completion['album']
    row: dict[str, Any] = {
        'key': identity(album['artist'], album['title']),
        'artist': album['artist'],
        'title': album['title'],
        'year': album['year'],
        'songs': album['track_count'],
        'cover_file': _cover_file(rows),
    }
    candidates = completion['candidates']
    if not candidates:
        return {**row, 'verdict': NOT_FOUND}
    best = candidates[0]
    tracks = best['tracks']
    owned = sum(1 for track in tracks if track.get('owned'))
    total = len(tracks)
    # Songs the album has at their place in another version: not there
    # as the edition has them, and not missing either.
    other_at = [
        index
        for index, track in enumerate(tracks)
        if track.get('other_version')
    ]
    missing = total - owned - len(other_at)
    held = sum(1 for track in tracks if track.get('in_library'))
    taken = sum(1 for track in tracks if track.get('place_taken'))
    differs = bool(best.get('tracklist_differs'))
    if missing:
        verdict = INCOMPLETE
    elif other_at:
        verdict = TO_CHECK
    else:
        verdict = COMPLETE
    return {
        **row,
        'verdict': verdict,
        'owned': owned,
        'total': total,
        'missing': missing,
        # Of the missing: in the library elsewhere, at a number the
        # album's files hold with another song, and what Download
        # fetches (nothing from an edition that is another release).
        'held': held,
        'taken': taken,
        'tracklist_differs': differs,
        'to_download': 0 if differs else missing - held - taken,
        'other_version': len(other_at),
        'other_at': other_at,
        'other_files': [
            str(tracks[index]['other_version']['library_file'])
            for index in other_at
        ],
        'kept': sum(1 for track in tracks if track.get('kept_version')),
        'editions': len(candidates),
        'edition': {
            key: best.get(key) or ''
            for key in (
                'source',
                'id',
                'title',
                'year',
                'cover_url',
                'url',
                'release_type',
            )
        },
        # The songs this check found missing, by place on the edition
        # (what a download skips when the library has them by then).
        'missing_at': [
            index
            for index, track in enumerate(tracks)
            if not track.get('owned') and not track.get('other_version')
        ],
    }


def sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    """Closest to complete first: fewest songs missing, then the most of
    the album already there."""

    total = int(row.get('total') or 0)
    owned = int(row.get('owned') or 0)
    return (
        int(row.get('missing') or 0),
        -(owned / total if total else 0.0),
        str(row.get('artist') or '').casefold(),
        str(row.get('title') or '').casefold(),
    )


def _by_name(row: dict[str, Any]) -> tuple[str, str]:
    return (
        str(row.get('artist') or '').casefold(),
        str(row.get('title') or '').casefold(),
    )


def check_albums(
    entries: Iterable[dict[str, Any]],
    *,
    scope: Scope,
    ignored: Collection[str] = (),
    kept_versions: Collection[str] = (),
    lookup: Optional[Lookup] = None,
    store: Optional[AlbumEditions] = None,
    progress: Callable[[int, int], None] = lambda done, total: None,
    should_stop: Callable[[], bool] = lambda: False,
    workers: int = SCAN_WORKERS,
    fail_streak: int = FAIL_STREAK,
) -> dict[str, Any]:
    """Check every library album in *scope* (see the module docstring).

    ``{scope, albums, to_check, counts, failed, lookups, cancelled}``:
    ``albums`` are the incomplete ones, closest to complete first (at most
    :data:`LIST_MAX`, each with ``missing_at``); ``to_check`` every album
    with songs in another version - incomplete or not - by artist and
    title (at most :data:`LIST_MAX`); ``counts`` how many albums the
    library has, how many were in scope, and how many of those were
    incomplete, to check, complete, not found, couldn't be checked,
    ignored, or left unchecked by **Stop**, how many had songs in another
    version (``other_versions``) and how many songs counted as the
    album's because an admin kept them (``kept``); ``lookups`` how many
    albums needed the catalogues, how many came from the kept answers and
    how many requests the check made. *kept_versions* are the files kept
    in their own version.

    Raises :class:`CataloguesUnreachable` after *fail_streak* failed
    lookups in a row.
    """

    lookup = lookup or Lookup()
    entries = list(entries)
    library = LibrarySongs(entries)
    albums = library_albums(entries)
    in_scope = [rows for rows in albums if scope.takes(rows)]
    wanted: list[list[dict[str, Any]]] = []
    skipped = 0
    for rows in in_scope:
        summary = album_summary(rows)
        if identity(summary['artist'], summary['title']) in ignored:
            skipped += 1
        else:
            wanted.append(rows)
    wanted.sort(key=lambda rows: identity(*_names(rows)))
    total = len(wanted)
    lock = threading.Lock()
    run = {'done': 0, 'streak': 0, 'down': False}
    progress(0, total)

    def one(rows: list[dict[str, Any]]) -> Optional[tuple[dict, int]]:
        if run['down'] or should_stop():
            return None
        counted = _Counted(lookup)
        ok = True
        try:
            verdict = verdict_of(
                rows,
                completion_for(
                    rows,
                    lookup=counted.lookup,
                    store=store,
                    limit=SCAN_CANDIDATES,
                    kept=kept_versions,
                    library=library,
                ),
            )
        except Exception as exc:
            if not isinstance(exc, LookupFailed):
                logger.opt(exception=True).warning(
                    'doctor: checking album {!r} failed', _names(rows)
                )
            artist, title = _names(rows)
            verdict = {'artist': artist, 'title': title, 'verdict': FAILED}
            ok = False
        with lock:
            run['done'] += 1
            run['streak'] = 0 if ok else run['streak'] + 1
            if run['streak'] >= fail_streak:
                run['down'] = True
            progress(run['done'], total)
        return verdict, counted.calls

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = [r for r in pool.map(one, wanted) if r is not None]
    if run['down']:
        raise CataloguesUnreachable(
            f'{fail_streak} album lookups failed in a row'
        )
    return _check_result(
        albums=len(albums),
        in_scope=len(in_scope),
        scope=scope,
        skipped=skipped,
        total=total,
        results=results,
    )


def _check_result(
    *,
    albums: int,
    in_scope: int,
    scope: Scope,
    skipped: int,
    total: int,
    results: list[tuple[dict[str, Any], int]],
) -> dict[str, Any]:
    """What :func:`check_albums` answers, from each checked album's
    ``(verdict, requests)``."""

    verdicts = [verdict for verdict, _calls in results]
    by = {
        kind: [v for v in verdicts if v['verdict'] == kind]
        for kind in (INCOMPLETE, TO_CHECK, COMPLETE, NOT_FOUND, FAILED)
    }
    incomplete = sorted(by[INCOMPLETE], key=sort_key)
    others = sorted(
        (v for v in verdicts if v.get('other_version')), key=_by_name
    )
    asked = [calls for _verdict, calls in results if calls]
    return {
        'scope': {
            'min_songs': scope.min_songs,
            'compilations': scope.compilations,
        },
        'albums': incomplete[:LIST_MAX],
        'to_check': others[:LIST_MAX],
        'counts': {
            'albums': albums,
            'in_scope': in_scope,
            'incomplete': len(incomplete),
            'to_check': len(by[TO_CHECK]),
            'other_versions': len(others),
            'kept': sum(int(v.get('kept') or 0) for v in verdicts),
            'complete': len(by[COMPLETE]),
            'not_found': len(by[NOT_FOUND]),
            'failed': len(by[FAILED]),
            'ignored': skipped,
            'left': total - len(results),
        },
        'failed': [
            {'artist': v['artist'], 'title': v['title']}
            for v in by[FAILED][:FAILED_EXAMPLES]
        ],
        'lookups': {
            'looked_up': len(asked),
            'kept': sum(
                1
                for verdict, calls in results
                if not calls and verdict['verdict'] != FAILED
            ),
            'requests': sum(asked),
        },
        'cancelled': len(results) < total,
    }


def _path_key(file: Any) -> str:
    return str(file or '').replace('\\', '/').strip().strip('/')


def _kept_update(
    row: dict[str, Any], wanted: Collection[str]
) -> Optional[dict[str, Any]]:
    """What becomes of an album's row once *wanted* files count as its
    songs; ``None`` when none of its songs in another version is one."""

    pairs = list(zip(row.get('other_files') or [], row.get('other_at') or []))
    left = [(file, at) for file, at in pairs if _path_key(file) not in wanted]
    gone = len(pairs) - len(left)
    if not gone:
        return None
    update: dict[str, Any] = {
        'other_files': [file for file, _at in left],
        'other_at': [at for _file, at in left],
        'other_version': len(left),
        'owned': int(row.get('owned') or 0) + gone,
        'kept': int(row.get('kept') or 0) + gone,
    }
    if row.get('verdict') == TO_CHECK and not left:
        update['verdict'] = COMPLETE
    return update


def settled_kept(
    result: dict[str, Any], files: Collection[str]
) -> dict[str, Any]:
    """*result* as :func:`settle_kept` makes it, in a copy; *result*
    itself when none of *files* is one of its songs in another version.
    The check's own result stays as it was, so a song offered for
    comparing again (``KeptVersions.forget``) comes back."""

    wanted = {_path_key(file) for file in files} - {''}
    found = result or {}
    rows = [*(found.get('albums') or []), *(found.get('to_check') or [])]
    if not wanted or not any(
        _path_key(file) in wanted
        for row in rows
        for file in row.get('other_files') or []
    ):
        return result
    copied = copy.deepcopy(result)
    settle_kept(copied, wanted)
    return copied


def settle_kept(result: dict[str, Any], files: Collection[str]) -> int:
    """Count the songs kept in their own version since the check (*files*,
    as :class:`~downtify.library.kept_versions.KeptVersions` keeps them)
    as the albums' songs in its *result*, in place, the way the next
    check will: an album with nothing else to compare leaves
    ``to_check``, and one that lacked nothing else is complete. Returns
    how many songs changed."""

    wanted = {_path_key(file) for file in files} - {''}
    if not wanted or not result:
        return 0
    # An album with songs both missing and in another version is on both
    # lists - the same row, or (read back from disk) two alike.
    rows_of: dict[str, list[dict[str, Any]]] = {}
    for row in [
        *(result.get('albums') or []),
        *(result.get('to_check') or []),
    ]:
        rows = rows_of.setdefault(row['key'], [])
        if all(other is not row for other in rows):
            rows.append(row)
    changed = completed = 0
    for rows in rows_of.values():
        update = _kept_update(rows[0], wanted)
        if update is None:
            continue
        changed += update['kept'] - int(rows[0].get('kept') or 0)
        completed += int(update.get('verdict') == COMPLETE)
        for row in rows:
            row.update(update)
    if not changed:
        return 0
    before = result.get('to_check') or []
    result['to_check'] = [row for row in before if row.get('other_version')]
    counts = result.setdefault('counts', {})
    counts['other_versions'] = max(
        0,
        int(counts.get('other_versions') or 0)
        - (len(before) - len(result['to_check'])),
    )
    counts['to_check'] = max(0, int(counts.get('to_check') or 0) - completed)
    counts['complete'] = int(counts.get('complete') or 0) + completed
    counts['kept'] = int(counts.get('kept') or 0) + changed
    return changed


def _names(rows: list[dict[str, Any]]) -> tuple[str, str]:
    summary = album_summary(rows)
    return summary['artist'], summary['title']


# ---------------------------------------------------------------------------
# Downloading what an album is missing
# ---------------------------------------------------------------------------


class EditionUnknown(LookupError):
    """The album's kept editions don't include the one asked for."""


def missing_songs(
    rows: list[dict[str, Any]],
    editions: list[dict[str, Any]],
    source: str,
    edition_id: str,
    kept: Collection[str] = (),
    *,
    library: Optional[LibrarySongs] = None,
) -> tuple[list[dict[str, Any]], list[int], list[int]]:
    """The songs of edition *source* / *edition_id* the album *rows* make
    up lacks now, ready to queue - tagged as the album's (title, album
    artist, compilation flag, year) with the edition's track numbers, as
    the Complete album dialog sends them - the places on the edition of
    the songs the library has (*kept*: the files kept in their own
    version count), and of those left out because a download would only
    duplicate them (see the module docstring). A song the album has in
    another version is in none of them.

    *library*: every file the caller may see (the album's own when not
    given). Each song returned is added to it, so a song a later album
    of the same download lacks too is left out there.

    Raises :class:`EditionUnknown` when *editions* has no such edition.
    """

    library = library if library is not None else LibrarySongs(rows)
    ranked = mark_held(
        rank_editions(editions, rows, album_summary(rows), kept),
        rows,
        library,
    )
    edition = next(
        (
            e
            for e in ranked
            if e['source'] == source and str(e['id']) == str(edition_id)
        ),
        None,
    )
    if edition is None:
        raise EditionUnknown(f'{source}:{edition_id}')
    songs: list[dict[str, Any]] = []
    owned: list[int] = []
    held: list[int] = []
    differs = bool(edition.get('tracklist_differs'))
    for index, track in enumerate(edition['tracks']):
        if track.get('owned'):
            owned.append(index)
            continue
        if track.get('other_version'):
            # Downloaded, it would sit next to the file it is a version
            # of, as a second track of that number.
            continue
        if (
            differs
            or track.get('in_library')
            or track.get('place_taken')
            # Queued a moment ago, for this album or another.
            or library.holding(track)
        ):
            held.append(index)
            continue
        song = {
            key: value
            for key, value in track.items()
            if key not in _NOT_QUEUED
        }
        song['downtify_track_order'] = index
        songs.append(song)
        library.add(f'{_QUEUED}{source}:{edition_id}:{index}', track)
    return songs, owned, held


#: Track fields that describe the library, not the song to download.
_NOT_QUEUED = frozenset({
    'owned',
    'library_file',
    'in_library',
    'place_taken',
})
#: The name a song queued by :func:`missing_songs` is remembered under.
_QUEUED = 'queued:'
