"""YouTube upgrade: the rules a song was last tried with.

Mirrors the ``settings`` column of
:class:`downtify.upgrade.youtube_store.YoutubeUpgradeStore`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    ALTER TABLE youtube_upgrade_files
        ADD COLUMN IF NOT EXISTS settings TEXT NOT NULL DEFAULT ''
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
