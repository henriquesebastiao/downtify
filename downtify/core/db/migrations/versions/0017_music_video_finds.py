"""Music videos a library upgrade looked up, waiting to be picked.

Mirrors the ``music_video_finds`` table of
:class:`downtify.downloads.music_video.MusicVideos`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS music_video_finds (
        file TEXT PRIMARY KEY,
        video_id TEXT NOT NULL,
        video_title TEXT NOT NULL DEFAULT '',
        video_artist TEXT NOT NULL DEFAULT '',
        seconds INTEGER NOT NULL DEFAULT 0,
        official INTEGER NOT NULL DEFAULT 0,
        song_title TEXT NOT NULL DEFAULT '',
        song_artist TEXT NOT NULL DEFAULT '',
        found_at TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'video'
    )
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
