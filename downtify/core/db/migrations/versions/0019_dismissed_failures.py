"""Failing watch songs removed from the Queue's "Still missing" list.

Mirrors the ``dismissed_at`` column of ``watch_failures``
(:class:`downtify.monitor.watch_history.WatchHistoryStore`).
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    ALTER TABLE watch_failures
        ADD COLUMN IF NOT EXISTS dismissed_at TEXT NOT NULL DEFAULT ''
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
