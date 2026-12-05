"""How far each Playlist Monitor watch has got: the progress rings.

A watch's songs are split three ways, so the Monitor page can draw one
ring per watch and one for the whole tab:

``done``     in the library
``failed``   tried and failed (``watch_failures``): no source had them.
             The watch tries them again later (see
             :mod:`downtify.monitor.retry_backoff`)
``to_go``    not tried yet: still in line

``total`` is their sum. For an artist watch it counts the tracks of the
releases the watch downloads (``wanted`` in :func:`downtify.monitor.
artist_catalogue.catalogue_view`), out now - an announced release isn't
counted until its day. A release whose tracklist hasn't been read yet
can't be counted: ``unread`` says how many there are, so the ring can
say its total may grow. For a playlist it counts the playlist's tracks
at its last check.

``repeats`` is how many songs the watch downloaded more than once (its
``watch_events``): a few are normal (a file deleted and fetched again),
many on one watch is a sign it keeps fetching the same songs.

Pure functions; ``GET /api/monitor/progress`` (``downtify/web/routes/
monitor.py``) reads the database and the library.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

#: Release states that need nothing more downloaded right now.
_NOTHING_TO_DO = frozenset({'complete', 'upcoming'})


def _split(done: int, failing: int, total: int, unread: int = 0) -> dict:
    """``{done, failed, to_go, total, unread}``, every part kept within
    *total*: the failures are only of what isn't done."""

    total = max(0, int(total))
    done = max(0, min(int(done), total))
    failed = max(0, min(int(failing), total - done))
    return {
        'done': done,
        'failed': failed,
        'to_go': total - done - failed,
        'total': total,
        'unread': max(0, int(unread)),
    }


def artist_progress(
    releases: Iterable[dict[str, Any]], failing: int = 0
) -> dict[str, int]:
    """An artist watch's progress, from its catalogue view (*releases*,
    as ``catalogue_view`` lists them) and how many of its tracks are
    failing (*failing*)."""

    done = total = unread = 0
    for release in releases:
        if not release.get('wanted'):
            continue
        state = release.get('state')
        if state == 'upcoming':
            continue
        size = int(release.get('total') or 0)
        have = int(release.get('have') or 0)
        if not size:
            if state not in _NOTHING_TO_DO:
                unread += 1
            continue
        total += size
        done += min(have, size)
    return _split(done, failing, total, unread)


def playlist_progress(
    track_count: int, held: int, failing: int = 0
) -> dict[str, int]:
    """A watched playlist's progress: *track_count* tracks at its last
    check, *held* of them downloaded (or linked) by the watch, *failing*
    of them failing."""

    return _split(held, failing, max(int(track_count), int(held)))


def add_up(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    """The rings of several watches as one."""

    keys = ('done', 'failed', 'to_go', 'total', 'unread', 'repeats')
    found = dict.fromkeys(keys, 0)
    for row in rows:
        for key in keys:
            found[key] += int(row.get(key) or 0)
    return found


def repeats_by_watch(
    repeats: dict[tuple[int, str], int], watch_keys: dict[int, str]
) -> dict[int, int]:
    """``{watch id: songs downloaded more than once}`` for the watches'
    current targets (*watch_keys*, ``{id: spotify_id}``): what a
    retargeted watch fetched for its old target is history."""

    return {
        watch_id: int(repeats.get((watch_id, key), 0))
        for watch_id, key in watch_keys.items()
    }


def held_by_watch(
    associations: Iterable[dict[str, Any]],
) -> dict[int, int]:
    """``{watch id: tracks it holds}`` from the ``downloaded_tracks``
    rows."""

    found: dict[int, int] = {}
    for row in associations:
        watch_id = int(row['playlist_id'])
        found[watch_id] = found.get(watch_id, 0) + 1
    return found


def progress_row(
    watch_id: int,
    kind: str,
    part: dict[str, int],
    repeats: Optional[int] = 0,
) -> dict[str, Any]:
    return {'id': watch_id, 'kind': kind, **part, 'repeats': int(repeats or 0)}
