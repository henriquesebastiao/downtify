"""A song's other music videos, beside the one it plays: the live video
the official one took the place of (``music_video_add_official``), or one
added by hand - several of one kind too.

Mirrors the ``music_video_extras`` table of
:class:`downtify.downloads.music_video.MusicVideos` on SQLite.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS music_video_extras (
        file TEXT NOT NULL,
        kind TEXT NOT NULL,
        video TEXT NOT NULL,
        video_id TEXT NOT NULL DEFAULT '',
        added_at TEXT NOT NULL,
        crop TEXT NOT NULL DEFAULT '',
        video_title TEXT NOT NULL DEFAULT '',
        kept INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (file, video)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS music_video_extras_video_id
        ON music_video_extras (video_id)
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
