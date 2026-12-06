"""What Subsonic apps keep on the server for each account.

* **Stars and ratings** of albums and artists (``star``/``unstar``,
  ``setRating``): Downtify has no likes of its own for those. A song's
  star is its like (:mod:`downtify.playlists.likes`), so a heart given in
  the web app shows as a star and back; only a song's rating lives here.
* **The play queue** an app saves to pick up on another device
  (``savePlayQueue``/``getPlayQueue``): one per account, the songs by id.

Albums and artists are named by the ids the Subsonic API gives them
(:mod:`downtify.subsonic.index`), which follow their tags: a star stays
while the album artist and title stay the same.

Stored in ``downtify_library.db`` (``subsonic_annotations``,
``subsonic_play_queues``), or in PostgreSQL (migration ``0014_subsonic``).
"""

from __future__ import annotations

import json
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database

#: What can be starred or rated here (a song's star is its like).
KINDS = frozenset({'song', 'album', 'artist'})
#: Most songs kept in a saved play queue.
MAX_QUEUE = 1000
#: Longest id kept (a song, album or artist id).
MAX_ID_LENGTH = 64


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class SubsonicStore:
    """Stars, ratings and saved play queues of Subsonic apps."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        self._init_db()

    def _connect(self) -> AbstractContextManager[Connection]:
        return self.db.connect()

    def _init_db(self) -> None:
        # PostgreSQL gets its schema from the migrations.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS subsonic_annotations (
                    user_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    starred_at TEXT,
                    rating INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, kind, item_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS subsonic_play_queues (
                    user_id INTEGER PRIMARY KEY,
                    entries_json TEXT NOT NULL DEFAULT '[]',
                    current TEXT NOT NULL DEFAULT '',
                    position_ms INTEGER NOT NULL DEFAULT 0,
                    changed_at TEXT NOT NULL,
                    changed_by TEXT NOT NULL DEFAULT ''
                )
            """)

    # Stars and ratings

    def _upsert(
        self,
        user_id: int,
        kind: str,
        item_id: str,
        *,
        starred_at: Optional[str] = None,
        rating: Optional[int] = None,
        unstar: bool = False,
    ) -> None:
        if kind not in KINDS or not item_id or len(item_id) > MAX_ID_LENGTH:
            return
        uid = int(user_id or 0)
        if not uid:
            return
        with self._connect() as conn:
            row = conn.execute(
                'SELECT starred_at, rating FROM subsonic_annotations '
                'WHERE user_id = ? AND kind = ? AND item_id = ?',
                (uid, kind, item_id),
            ).fetchone()
            starred = row['starred_at'] if row else None
            current = int(row['rating'] or 0) if row else 0
            if unstar:
                starred = None
            elif starred_at is not None and not starred:
                starred = starred_at
            if rating is not None:
                current = rating
            if not starred and not current:
                conn.execute(
                    'DELETE FROM subsonic_annotations '
                    'WHERE user_id = ? AND kind = ? AND item_id = ?',
                    (uid, kind, item_id),
                )
                return
            conn.execute(
                'INSERT INTO subsonic_annotations '
                '(user_id, kind, item_id, starred_at, rating) '
                'VALUES (?, ?, ?, ?, ?) '
                'ON CONFLICT (user_id, kind, item_id) DO UPDATE SET '
                'starred_at = excluded.starred_at, rating = excluded.rating',
                (uid, kind, item_id, starred, current),
            )

    def star(self, user_id: int, kind: str, item_id: str) -> None:
        """Star an album or artist (starring it again keeps the date)."""

        self._upsert(user_id, kind, item_id, starred_at=_now())

    def unstar(self, user_id: int, kind: str, item_id: str) -> None:
        self._upsert(user_id, kind, item_id, unstar=True)

    def set_rating(
        self, user_id: int, kind: str, item_id: str, rating: int
    ) -> None:
        """Rate 1-5 stars; ``0`` takes the rating away."""

        self._upsert(
            user_id, kind, item_id, rating=max(0, min(5, int(rating)))
        )

    def annotations(self, user_id: int) -> dict[tuple[str, str], dict]:
        """``{(kind, id): {starred, rating}}`` of everything *user_id*
        starred or rated."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT kind, item_id, starred_at, rating '
                'FROM subsonic_annotations WHERE user_id = ?',
                (int(user_id or 0),),
            ).fetchall()
        return {
            (str(row['kind']), str(row['item_id'])): {
                'starred': str(row['starred_at'] or ''),
                'rating': int(row['rating'] or 0),
            }
            for row in rows
        }

    # Play queue

    def save_queue(
        self,
        user_id: int,
        ids: list[str],
        current: str = '',
        position_ms: int = 0,
        changed_by: str = '',
    ) -> None:
        """Keep *user_id*'s play queue (an empty one forgets it)."""

        uid = int(user_id or 0)
        if not uid:
            return
        clean = [
            str(item)
            for item in ids
            if item and len(str(item)) <= MAX_ID_LENGTH
        ][:MAX_QUEUE]
        with self._connect() as conn:
            if not clean:
                conn.execute(
                    'DELETE FROM subsonic_play_queues WHERE user_id = ?',
                    (uid,),
                )
                return
            conn.execute(
                'INSERT INTO subsonic_play_queues '
                '(user_id, entries_json, current, position_ms, changed_at, '
                'changed_by) VALUES (?, ?, ?, ?, ?, ?) '
                'ON CONFLICT (user_id) DO UPDATE SET '
                'entries_json = excluded.entries_json, '
                'current = excluded.current, '
                'position_ms = excluded.position_ms, '
                'changed_at = excluded.changed_at, '
                'changed_by = excluded.changed_by',
                (
                    uid,
                    json.dumps(clean),
                    current if current in clean else clean[0],
                    max(0, int(position_ms or 0)),
                    _now(),
                    str(changed_by or '')[:100],
                ),
            )

    def queue(self, user_id: int) -> Optional[dict[str, Any]]:
        """*user_id*'s saved queue: ``{ids, current, position_ms,
        changed_at, changed_by}``, or ``None``."""

        with self._connect() as conn:
            row = conn.execute(
                'SELECT entries_json, current, position_ms, changed_at, '
                'changed_by FROM subsonic_play_queues WHERE user_id = ?',
                (int(user_id or 0),),
            ).fetchone()
        if row is None:
            return None
        try:
            ids = [str(item) for item in json.loads(row['entries_json'])]
        except (TypeError, ValueError):
            ids = []
        return {
            'ids': ids,
            'current': str(row['current'] or ''),
            'position_ms': int(row['position_ms'] or 0),
            'changed_at': str(row['changed_at'] or ''),
            'changed_by': str(row['changed_by'] or ''),
        }

    def remove_user(self, user_id: int) -> None:
        """Forget a deleted account's stars, ratings and queue."""

        uid = int(user_id or 0)
        with self._connect() as conn:
            conn.execute(
                'DELETE FROM subsonic_annotations WHERE user_id = ?', (uid,)
            )
            conn.execute(
                'DELETE FROM subsonic_play_queues WHERE user_id = ?', (uid,)
            )
