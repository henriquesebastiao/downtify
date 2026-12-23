"""Artist watches: the watched artist's Apple Music id.

Mirrors the ``apple_id`` column of
:class:`downtify.monitor.core.PlaylistMonitorDB`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    ALTER TABLE monitored_playlists
        ADD COLUMN IF NOT EXISTS apple_id TEXT NOT NULL DEFAULT ''
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
