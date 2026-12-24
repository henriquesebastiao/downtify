"""Song problem reports from paired apps, seen and closed by admins.

Mirrors :class:`downtify.library.reports.Reports`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS song_reports (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        track_id TEXT NOT NULL,
        file TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        artist TEXT NOT NULL DEFAULT '',
        album TEXT NOT NULL DEFAULT '',
        reason TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'open',
        user_id BIGINT NOT NULL DEFAULT 0,
        username TEXT NOT NULL DEFAULT '',
        device_id TEXT NOT NULL DEFAULT '',
        device_name TEXT NOT NULL DEFAULT '',
        created_at TIMESTAMPTZ NOT NULL,
        resolved_at TIMESTAMPTZ,
        resolved_by BIGINT,
        resolved_by_name TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_song_reports_state_id
    ON song_reports (state, id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_song_reports_user_state
    ON song_reports (user_id, state)
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
