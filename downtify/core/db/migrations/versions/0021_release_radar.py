"""When a catalogued release was first listed and how often its songs are
played, for the Release Radar playlist.

Mirrors :class:`downtify.monitor.artist_catalogue.ArtistCatalogue`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection
from downtify.monitor.artist_catalogue import seed_first_listed

DDL: list[str] = [
    """
    ALTER TABLE artist_catalogue
        ADD COLUMN IF NOT EXISTS first_listed_at TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE artist_catalogue
        ADD COLUMN IF NOT EXISTS plays TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE artist_catalogue
        ADD COLUMN IF NOT EXISTS plays_read_at TEXT NOT NULL DEFAULT ''
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
    seed_first_listed(conn)
