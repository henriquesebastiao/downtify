"""Song problem reports from paired apps, seen and closed by admins."""

from __future__ import annotations

import contextlib
import re
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database
from downtify.core.db.dialect import insert_returning_id

MAX_NOTE_LENGTH = 2000
MAX_OPEN_REPORTS_PER_USER = 200
MAX_DISMISSED_RETENTION = 5000
_REPORT_REASONS = {'wrong_song', 'wrong_lyrics', 'wrong_cover', 'other'}
_REPORT_STATES = {'open', 'resolved', 'dismissed'}


class TooManyOpenReports(Exception):
    """Raised when a user already has the maximum open reports."""


class ReportNotFound(Exception):
    """Raised when a report id does not exist."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_note(note: str) -> str:
    """Strip, drop control characters, collapse to one line, clamp."""

    text = str(note or '').strip()
    text = re.sub(r'[\r\n\t]+', ' ', text)
    text = ''.join(
        c
        for c in text
        if ord(c) >= 32
        and ord(c) != 127
        and unicodedata.category(c) not in {'Cc', 'Cf', 'Cs'}
    )
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:MAX_NOTE_LENGTH]


class Reports:
    """``song_reports`` rows in ``downtify_library.db``."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        self._lock = threading.Lock()
        self._init_db()

    def _connect(
        self,
    ) -> contextlib.AbstractContextManager[Connection]:
        return self.db.connect()

    def _init_db(self) -> None:
        # PostgreSQL gets its schema from the migrations.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS song_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_id TEXT NOT NULL,
                    file TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    artist TEXT NOT NULL DEFAULT '',
                    album TEXT NOT NULL DEFAULT '',
                    reason TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    state TEXT NOT NULL DEFAULT 'open',
                    user_id INTEGER NOT NULL DEFAULT 0,
                    username TEXT NOT NULL DEFAULT '',
                    device_id TEXT NOT NULL DEFAULT '',
                    device_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    resolved_at TEXT,
                    resolved_by INTEGER,
                    resolved_by_name TEXT NOT NULL DEFAULT ''
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_song_reports_state_id
                ON song_reports (state, id)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_song_reports_user_state
                ON song_reports (user_id, state)
            """)

    @staticmethod
    def _valid_reason(reason: str) -> str:
        reason = str(reason or '').strip().lower()
        if reason not in _REPORT_REASONS:
            raise ValueError(f'invalid reason: {reason!r}')
        return reason

    @staticmethod
    def _valid_state(state: str) -> str:
        state = str(state or '').strip().lower()
        if state not in _REPORT_STATES:
            raise ValueError(f'invalid state: {state!r}')
        return state

    def create(
        self,
        track_id: str,
        file: str,
        title: str,
        artist: str,
        album: str,
        reason: str,
        note: str,
        user_id: int,
        username: str,
        device_id: str,
        device_name: str,
    ) -> dict[str, Any]:
        """Insert a report, or return the existing open duplicate.

        A duplicate is the same (user_id, track_id, reason) while state
        is ``open``. Snapshots artist/title/album/file at insert.
        """

        track_id = str(track_id or '').strip()
        reason = self._valid_reason(reason)
        note = _sanitize_note(note)
        user_id = int(user_id or 0)
        username = str(username or '').strip()
        device_id = str(device_id or '').strip()
        device_name = str(device_name or '').strip()

        def _insert(conn: Connection) -> dict[str, Any]:
            existing = conn.execute(
                'SELECT id, state FROM song_reports '
                'WHERE user_id = ? AND track_id = ? AND reason = ? '
                "AND state = 'open'",
                (user_id, track_id, reason),
            ).fetchone()
            if existing is not None:
                return {
                    'id': int(existing['id']),
                    'state': str(existing['state']),
                    'duplicate': True,
                }
            count_row = conn.execute(
                'SELECT COUNT(*) AS n FROM song_reports '
                'WHERE user_id = ? AND state = ?',
                (user_id, 'open'),
            ).fetchone()
            if int(count_row['n']) >= MAX_OPEN_REPORTS_PER_USER:
                raise TooManyOpenReports()
            new_id = insert_returning_id(
                conn,
                """INSERT INTO song_reports
                   (track_id, file, title, artist, album, reason, note,
                    state, user_id, username, device_id, device_name,
                    created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?)""",
                (
                    track_id,
                    str(file or '').strip(),
                    str(title or '').strip(),
                    str(artist or '').strip(),
                    str(album or '').strip(),
                    reason,
                    note,
                    user_id,
                    username,
                    device_id,
                    device_name,
                    _now_iso(),
                ),
            )
            return {'id': new_id, 'state': 'open', 'duplicate': False}

        with self._lock:
            return self.db.run(_insert, lock=True)

    def entries(
        self,
        limit: int,
        before: Optional[int] = None,
        state: Optional[str] = None,
    ) -> dict[str, Any]:
        """Cursor-paginated reports, newest first.

        ``before`` is an id; returns ``{entries: [...], next: <id|None>}``.
        """

        limit = max(1, min(int(limit), 200))
        params: list[Any] = []
        where = []
        if state is not None:
            where.append('state = ?')
            params.append(self._valid_state(state))
        if before is not None:
            where.append('id < ?')
            params.append(int(before))
        sql_where = f"WHERE {' AND '.join(where)}" if where else ''
        order_by = 'id' if self.db.dialect is not Dialect.SQLITE else 'rowid'

        def _fetch(conn: Connection) -> dict[str, Any]:
            rows = conn.execute(
                f'SELECT * FROM song_reports {sql_where} '
                f'ORDER BY {order_by} DESC LIMIT ?',
                (*params, limit + 1),
            ).fetchall()
            entries = [dict(row) for row in rows[:limit]]
            next_cursor = None
            if len(rows) > limit:
                next_cursor = int(rows[limit - 1]['id'])
            return {'entries': entries, 'next': next_cursor}

        return self.db.run(_fetch)

    def close(
        self,
        report_id: int,
        state: str,
        resolver_id: int,
        resolver_name: str,
    ) -> dict[str, Any]:
        """Resolve or dismiss a report.

        Returns a marker ``{'already_closed': True}`` when the report is
        not open; returns the closed row otherwise.

        After dismissing, the oldest dismissed reports beyond
        ``MAX_DISMISSED_RETENTION`` are deleted to cap table growth.
        """

        state = self._valid_state(state)
        resolver_id = int(resolver_id or 0)
        resolver_name = str(resolver_name or '').strip()

        def _update(conn: Connection) -> dict[str, Any]:
            row = conn.execute(
                'SELECT * FROM song_reports WHERE id = ?', (int(report_id),)
            ).fetchone()
            if row is None:
                raise ReportNotFound()
            if str(row['state']) != 'open':
                return {'already_closed': True}
            conn.execute(
                """UPDATE song_reports
                   SET state = ?, resolved_at = ?, resolved_by = ?,
                       resolved_by_name = ?
                   WHERE id = ?""",
                (state, _now_iso(), resolver_id, resolver_name, int(report_id)),
            )
            updated = conn.execute(
                'SELECT * FROM song_reports WHERE id = ?', (int(report_id),)
            ).fetchone()
            assert updated is not None
            if state == 'dismissed':
                self._trim_dismissed(conn)
            return dict(updated)

        return self.db.run(_update, lock=True)

    def open_count_for_user(self, user_id: int) -> int:
        """How many open reports *user_id* has."""

        def _count(conn: Connection) -> int:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM song_reports '
                'WHERE user_id = ? AND state = ?',
                (int(user_id or 0), 'open'),
            ).fetchone()
            return int(row['n'])

        return self.db.run(_count)

    def _trim_dismissed(self, conn: Connection) -> None:
        """Keep at most ``MAX_DISMISSED_RETENTION`` dismissed reports."""

        total_row = conn.execute(
            'SELECT COUNT(*) AS n FROM song_reports WHERE state = ?',
            ('dismissed',),
        ).fetchone()
        excess = int(total_row['n']) - MAX_DISMISSED_RETENTION
        if excess <= 0:
            return
        if self.db.dialect is Dialect.POSTGRES:
            conn.execute(
                """DELETE FROM song_reports
                   WHERE id IN (
                       SELECT sr.id FROM song_reports sr
                       WHERE sr.state = 'dismissed'
                       ORDER BY sr.id ASC
                       LIMIT ?
                   )""",
                (excess,),
            )
        else:
            conn.execute(
                """DELETE FROM song_reports
                   WHERE id IN (
                       SELECT id FROM song_reports
                       WHERE state = 'dismissed'
                       ORDER BY id ASC
                       LIMIT ?
                   )""",
                (excess,),
            )

    def delete_all_for_user(self, user_id: int) -> int:
        """Delete every report for *user_id*."""

        def _delete(conn: Connection) -> int:
            cur = conn.execute(
                'DELETE FROM song_reports WHERE user_id = ?',
                (int(user_id or 0),),
            )
            return int(cur.rowcount)

        return self.db.run(_delete, lock=True)
