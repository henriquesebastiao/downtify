"""ListenBrainz discovery watches: what happens to songs that leave them.

Mirrors :class:`downtify.monitor.discovery_rotation.DiscoveryRotation`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS discovery_options (
        playlist_id BIGINT PRIMARY KEY
            REFERENCES monitored_playlists(id) ON DELETE CASCADE,
        mode TEXT NOT NULL DEFAULT 'keep',
        weeks BIGINT NOT NULL DEFAULT 4
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS discovery_left (
        playlist_id BIGINT NOT NULL
            REFERENCES monitored_playlists(id) ON DELETE CASCADE,
        track_id TEXT NOT NULL,
        filename TEXT NOT NULL DEFAULT '',
        left_at TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'out',
        reason TEXT NOT NULL DEFAULT '',
        decided_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (playlist_id, track_id)
    )
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
