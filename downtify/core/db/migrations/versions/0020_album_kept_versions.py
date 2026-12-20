"""Songs an admin keeps in the library's own version (Complete album).

Mirrors :class:`downtify.library.kept_versions.KeptVersions`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS album_kept_versions (
        file TEXT PRIMARY KEY,
        artist TEXT NOT NULL DEFAULT '',
        album TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        kept_at INTEGER NOT NULL
    )
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
