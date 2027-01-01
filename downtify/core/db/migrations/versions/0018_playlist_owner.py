"""Playlist Monitor: who made a watched playlist.

Mirrors the ``owner`` column of
:class:`downtify.monitor.core.PlaylistMonitorDB`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    ALTER TABLE monitored_playlists
        ADD COLUMN IF NOT EXISTS owner TEXT
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
