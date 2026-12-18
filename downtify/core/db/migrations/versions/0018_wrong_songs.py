"""What the Wrong songs checker knows about each YouTube download.

Mirrors the ``wrong_songs`` table of
:class:`downtify.upgrade.wrong_songs_store.WrongSongsStore`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection
from downtify.upgrade.wrong_songs_store import DDL, INDEX, INDEX_KEY


def up(conn: Connection) -> None:
    for stmt in (DDL, INDEX, INDEX_KEY):
        conn.execute(stmt)
