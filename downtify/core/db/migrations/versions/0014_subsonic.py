"""The Subsonic API (issue #792): app passwords, stars and ratings, and
each account's saved play queue.

``subsonic_passwords`` mirrors :class:`downtify.auth.core.AuthStore`
(also in the auth baseline, ``schema/auth.py``); the other two mirror
:class:`downtify.subsonic.store.SubsonicStore`.
"""

from __future__ import annotations

from downtify.core.db.core import Connection

DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS subsonic_passwords (
        device_id TEXT PRIMARY KEY,
        user_id BIGINT NOT NULL,
        secret_hash TEXT NOT NULL UNIQUE,
        secret_box TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_subsonic_passwords_user
    ON subsonic_passwords (user_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS subsonic_annotations (
        user_id BIGINT NOT NULL,
        kind TEXT NOT NULL,
        item_id TEXT NOT NULL,
        starred_at TEXT,
        rating BIGINT NOT NULL DEFAULT 0,
        PRIMARY KEY (user_id, kind, item_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS subsonic_play_queues (
        user_id BIGINT PRIMARY KEY,
        entries_json TEXT NOT NULL DEFAULT '[]',
        current TEXT NOT NULL DEFAULT '',
        position_ms BIGINT NOT NULL DEFAULT 0,
        changed_at TEXT NOT NULL,
        changed_by TEXT NOT NULL DEFAULT ''
    )
    """,
]


def up(conn: Connection) -> None:
    for stmt in DDL:
        conn.execute(stmt)
