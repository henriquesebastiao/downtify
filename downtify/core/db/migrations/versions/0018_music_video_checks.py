"""What a check of the saved music videos found, and what an admin kept.

Mirrors the columns :class:`downtify.downloads.music_video.MusicVideos`
adds to ``music_videos`` on SQLite (``_SAVED_COLUMNS``).
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    ALTER TABLE music_videos
        ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE music_videos
        ADD COLUMN IF NOT EXISTS video_title TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE music_videos
        ADD COLUMN IF NOT EXISTS kept INTEGER NOT NULL DEFAULT 0
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
