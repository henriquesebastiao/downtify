"""When a catalogued release was announced as new, so a release that
never completes is announced once rather than on every sweep.

Mirrors :class:`downtify.monitor.artist_catalogue.ArtistCatalogue`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    ALTER TABLE artist_catalogue
        ADD COLUMN IF NOT EXISTS announced_at TEXT NOT NULL DEFAULT ''
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
