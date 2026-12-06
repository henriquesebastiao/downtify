"""Each account's own folder in the music folder (issue #695).

Mirrors :class:`downtify.library.user_folders.UserFolders`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS user_folders (
        user_id BIGINT PRIMARY KEY,
        folder TEXT NOT NULL UNIQUE
    )
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
