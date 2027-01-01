"""Playlist Monitor: the collaborators of a watched playlist.

Mirrors the ``collaborators`` column of
:class:`downtify.monitor.core.PlaylistMonitorDB`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    ALTER TABLE monitored_playlists
        ADD COLUMN IF NOT EXISTS collaborators TEXT
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
