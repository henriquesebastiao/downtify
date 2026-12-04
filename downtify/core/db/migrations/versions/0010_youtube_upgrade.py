"""What became of each file that came from YouTube.

Mirrors :class:`downtify.upgrade.youtube_store.YoutubeUpgradeStore`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS youtube_upgrade_files (
        file TEXT PRIMARY KEY,
        content_key TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT 'youtube',
        status TEXT NOT NULL DEFAULT 'waiting',
        reason TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        real_kbps INTEGER,
        tried_at TEXT,
        retry INTEGER NOT NULL DEFAULT 0,
        new_file TEXT NOT NULL DEFAULT '',
        review TEXT
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_youtube_upgrade_status
    ON youtube_upgrade_files (status)
    """,
    """
    CREATE TABLE IF NOT EXISTS youtube_upgrade_state (
        id INTEGER PRIMARY KEY,
        running INTEGER NOT NULL DEFAULT 0,
        nightly INTEGER NOT NULL DEFAULT 0,
        user_id INTEGER,
        started_at TEXT
    )
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
