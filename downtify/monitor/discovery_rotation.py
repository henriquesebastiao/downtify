"""What happens to songs that leave a watched playlist.

Written for the ListenBrainz discovery watches described below; every
other playlist watch has the same choice (its page on the web app).

A watch of "my Weekly Exploration" (:mod:`downtify.metadata.listenbrainz_playlists`)
reads a new playlist every week, so its playlist always holds this
week's songs and last week's drop out of it. Their files stay in the
library; each watch decides what then happens to them (``mode``):

* ``keep`` (:data:`MODE_KEEP`, the default) - nothing: every song
  stays, and the library grows by about 50 songs a week.
* ``unless_kept`` (:data:`MODE_UNLESS_KEPT`) - after ``weeks`` out of
  the playlist, a song goes to the music trash unless it was kept:
  liked, starred or rated, played at least :data:`KEEP_PLAYS` times,
  or added to another playlist.
* ``unless_played`` (:data:`MODE_UNLESS_PLAYED`) - the same, but one
  play is enough to keep it.

Whatever the mode, a song is only ever removed when this watch
downloaded it itself: a song the library already had (and the watch
only linked), a song another account owns, and one any other playlist
or watch holds are kept for good. Plays and stars come from Downtify
(its play history and likes) and, when Navidrome is set up, from the
Navidrome account Downtify signs in with - plays made in Symfonium and
other Navidrome apps count there. When Navidrome can't say (away, or
the song isn't in it yet) the song waits for the next run instead.

This module keeps, per watch, the mode, the weeks and when each song
left the playlist (``discovery_left``), and decides (:func:`decide`).
:mod:`downtify.services.discovery_cleanup` gathers the facts and moves
songs to the trash.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Callable, Collection, Optional

from downtify.core.db.config import Dialect

if TYPE_CHECKING:
    from downtify.core.db.core import Connection

MODE_KEEP = 'keep'
MODE_UNLESS_KEPT = 'unless_kept'
MODE_UNLESS_PLAYED = 'unless_played'
MODES = (MODE_KEEP, MODE_UNLESS_KEPT, MODE_UNLESS_PLAYED)
#: Weeks a song stays after it left the playlist, by default.
DEFAULT_WEEKS = 4
MIN_WEEKS = 1
MAX_WEEKS = 52
#: Plays that keep a song in ``unless_kept``.
KEEP_PLAYS = 3

#: What :func:`decide` says.
KEEP = 'keep'
TRASH = 'trash'
WAIT = 'wait'

SQLITE_DDL = """
    CREATE TABLE IF NOT EXISTS discovery_options (
        playlist_id INTEGER PRIMARY KEY,
        mode TEXT NOT NULL DEFAULT 'keep',
        weeks INTEGER NOT NULL DEFAULT 4,
        FOREIGN KEY (playlist_id)
            REFERENCES monitored_playlists(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS discovery_left (
        playlist_id INTEGER NOT NULL,
        track_id TEXT NOT NULL,
        filename TEXT NOT NULL DEFAULT '',
        left_at TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'out',
        reason TEXT NOT NULL DEFAULT '',
        decided_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (playlist_id, track_id),
        FOREIGN KEY (playlist_id)
            REFERENCES monitored_playlists(id) ON DELETE CASCADE
    );
"""

#: Row states: out of the playlist and waiting, kept for good, or sent
#: to the music trash.
STATE_OUT = 'out'
STATE_KEPT = 'kept'
STATE_TRASHED = 'trashed'


def _now() -> datetime:
    return datetime.now(timezone.utc)


def clean_mode(value: Any) -> str:
    text = str(value or '').strip().lower()
    return text if text in MODES else ''


def clean_weeks(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    try:
        weeks = int(value)
    except (TypeError, ValueError):
        return None
    return weeks if MIN_WEEKS <= weeks <= MAX_WEEKS else None


@dataclass
class SongFacts:
    """What is known about one song that left the playlist."""

    #: This watch fetched the audio itself (not only linked a song the
    #: library had).
    downloaded_here: bool
    liked: bool = False
    #: Another playlist, watch or account holds the file.
    held_elsewhere: bool = False
    #: Plays in Downtify (its players and Subsonic apps).
    downtify_plays: int = 0
    #: ``{plays, starred, rating}`` from Navidrome; ``None`` when
    #: Navidrome isn't set up, :data:`UNKNOWN` when it couldn't say.
    navidrome: Optional[dict[str, Any]] = None


#: Navidrome is set up but couldn't tell about the song this time.
UNKNOWN: dict[str, Any] = {'unknown': True}


def decide(mode: str, facts: SongFacts) -> tuple[str, str]:
    """``(KEEP | TRASH | WAIT, reason)`` for a song whose weeks out of
    the playlist are over."""

    if mode not in {MODE_UNLESS_KEPT, MODE_UNLESS_PLAYED}:
        return KEEP, 'keep_all'
    if not facts.downloaded_here:
        return KEEP, 'not_downloaded_here'
    if facts.liked:
        return KEEP, 'liked'
    if facts.held_elsewhere:
        return KEEP, 'elsewhere'
    navidrome = facts.navidrome
    if navidrome is UNKNOWN or (navidrome and navidrome.get('unknown')):
        return WAIT, 'navidrome_unknown'
    navidrome = navidrome or {}
    if navidrome.get('starred'):
        return KEEP, 'starred'
    if int(navidrome.get('rating') or 0) > 0:
        return KEEP, 'rated'
    plays = max(
        int(facts.downtify_plays or 0), int(navidrome.get('plays') or 0)
    )
    needed = 1 if mode == MODE_UNLESS_PLAYED else KEEP_PLAYS
    if plays >= needed:
        return KEEP, 'played'
    return TRASH, 'not_kept'


class DiscoveryRotation:
    """Each discovery watch's choice and the songs that left it."""

    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect
        with self._connect() as conn:
            if getattr(conn, 'dialect', Dialect.SQLITE) is Dialect.SQLITE:
                conn.executescript(SQLITE_DDL)

    # The watch's choice

    def options(self, playlist_id: int) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                'SELECT mode, weeks FROM discovery_options '
                'WHERE playlist_id = ?',
                (int(playlist_id),),
            ).fetchone()
        if row is None:
            return {'mode': MODE_KEEP, 'weeks': DEFAULT_WEEKS}
        return {
            'mode': clean_mode(row['mode']) or MODE_KEEP,
            'weeks': clean_weeks(row['weeks']) or DEFAULT_WEEKS,
        }

    def set_options(
        self,
        playlist_id: int,
        *,
        mode: Optional[str] = None,
        weeks: Optional[int] = None,
    ) -> dict[str, Any]:
        current = self.options(playlist_id)
        mode = clean_mode(mode) or current['mode']
        weeks = clean_weeks(weeks) or current['weeks']
        with self._connect() as conn:
            conn.execute(
                'INSERT INTO discovery_options (playlist_id, mode, weeks) '
                'VALUES (?, ?, ?) ON CONFLICT (playlist_id) DO UPDATE SET '
                'mode = excluded.mode, weeks = excluded.weeks',
                (int(playlist_id), mode, weeks),
            )
        return {'mode': mode, 'weeks': weeks}

    # Songs leaving and coming back

    def note_check(
        self,
        playlist_id: int,
        current: Collection[str],
        known: dict[str, Optional[str]],
        now: Optional[datetime] = None,
    ) -> int:
        """After a check: songs of *known* (track id → file) not in
        *current* left the playlist now (unless they already had); a
        song back in the playlist is no longer out. How many left now."""

        stamp = (now or _now()).isoformat()
        current = set(current)
        with self._connect() as conn:
            if current:
                marks = ','.join('?' * len(current))
                conn.execute(
                    f'DELETE FROM discovery_left WHERE playlist_id = ? '
                    f"AND state IN ('out', 'trashed') AND track_id IN ({marks})",
                    (int(playlist_id), *current),
                )
            left = 0
            noted = {
                row['track_id']
                for row in conn.execute(
                    'SELECT track_id FROM discovery_left '
                    'WHERE playlist_id = ?',
                    (int(playlist_id),),
                )
            }
            for track_id, filename in known.items():
                if track_id in current or track_id in noted or not filename:
                    continue
                cur = conn.execute(
                    'INSERT INTO discovery_left '
                    '(playlist_id, track_id, filename, left_at) '
                    'VALUES (?, ?, ?, ?) '
                    'ON CONFLICT (playlist_id, track_id) DO NOTHING',
                    (int(playlist_id), track_id, filename, stamp),
                )
                left += max(0, cur.rowcount or 0)
        return left

    def due(
        self, playlist_id: int, weeks: int, now: Optional[datetime] = None
    ) -> list[dict[str, Any]]:
        """Songs out for at least *weeks* and not decided yet."""

        cutoff = ((now or _now()) - timedelta(weeks=weeks)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT track_id, filename, left_at FROM discovery_left '
                "WHERE playlist_id = ? AND state = 'out' AND left_at <= ? "
                'ORDER BY left_at, track_id',
                (int(playlist_id), cutoff),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark(
        self,
        playlist_id: int,
        track_ids: Collection[str],
        state: str,
        reason: str = '',
    ) -> None:
        if not track_ids:
            return
        stamp = _now().isoformat()
        with self._connect() as conn:
            conn.executemany(
                'UPDATE discovery_left SET state = ?, reason = ?, '
                'decided_at = ? WHERE playlist_id = ? AND track_id = ?',
                [
                    (state, reason, stamp, int(playlist_id), track_id)
                    for track_id in track_ids
                ],
            )

    def summary(self, playlist_id: int) -> dict[str, int]:
        """``{out, kept, trashed}`` counts for the watch."""

        counts = {STATE_OUT: 0, STATE_KEPT: 0, STATE_TRASHED: 0}
        with self._connect() as conn:
            for row in conn.execute(
                'SELECT state, COUNT(*) AS n FROM discovery_left '
                'WHERE playlist_id = ? GROUP BY state',
                (int(playlist_id),),
            ):
                counts[row['state']] = int(row['n'])
        return counts

    def downloaded_here(self, playlist_id: int, track_id: str) -> bool:
        """Whether the watch fetched *track_id*'s audio itself."""

        with self._connect() as conn:
            row = conn.execute(
                'SELECT 1 FROM watch_events WHERE playlist_id = ? '
                "AND track_id = ? AND outcome = 'downloaded' LIMIT 1",
                (int(playlist_id), track_id),
            ).fetchone()
        return row is not None
