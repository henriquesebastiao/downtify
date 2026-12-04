"""The editions found per library album, and the albums an admin isn't
interested in completing (the Doctor's Incomplete albums, issue #724).

Mirrors :class:`downtify.library.album_editions.AlbumEditions` and
:class:`downtify.doctor.incomplete_albums.IgnoredAlbums`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS album_editions (
        album_key TEXT PRIMARY KEY,
        artist TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        checked_at BIGINT NOT NULL,
        expires_at BIGINT NOT NULL,
        candidates INTEGER NOT NULL,
        more INTEGER NOT NULL,
        editions TEXT NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_album_editions_checked
    ON album_editions (checked_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS albums_ignored (
        artist_key TEXT NOT NULL,
        title_key TEXT NOT NULL,
        artist TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        ignored_at TEXT NOT NULL,
        PRIMARY KEY (artist_key, title_key)
    )
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
