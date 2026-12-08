"""Who besides its owner may see a playlist, and who may edit its songs.

Every playlist is private to its owner (and admins) until the owner
shares it: with named users (``shared``) or with everyone on the server
(``public``). A viewer can play it, follow a public one so it stays in
their sidebar, and save a copy. Some of the named users of a Library
playlist can also be its editors: they add and remove its songs, while
renaming, sharing and deleting stay with the owner. The owner is whoever
the playlist catalog or the Library-playlist owners table says (see
``downtify.playlists.catalog``); this module only records the sharing, by
casefolded playlist name like those tables.
"""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database
from downtify.core.db.dialect import column_names

PRIVATE = 'private'
SHARED = 'shared'
PUBLIC = 'public'
VISIBILITIES = (PRIVATE, SHARED, PUBLIC)

#: The tables keyed by playlist name, in the order they are rewritten.
_TABLES = (
    'playlist_shares',
    'playlist_share_users',
    'playlist_follows',
    'playlist_editors',
    'playlist_favorites',
)

#: Primary key of each table in ``_TABLES`` (used by ``restore``).
_PRIMARY_KEYS = {
    'playlist_shares': ('name_key',),
    'playlist_share_users': ('name_key', 'user_id'),
    'playlist_follows': ('user_id', 'name_key'),
    'playlist_editors': ('name_key', 'user_id'),
    'playlist_favorites': ('user_id', 'name_key'),
}

#: The column besides ``name_key`` that makes up each table's key, if any.
_OTHER_KEY = {
    'playlist_shares': None,
    'playlist_share_users': 'user_id',
    'playlist_follows': 'user_id',
    'playlist_editors': 'user_id',
    'playlist_favorites': 'user_id',
}


def share_key(name: str) -> str:
    return str(name or '').strip().casefold()


@dataclass(frozen=True)
class ShareView:
    """What one user is shown of other people's playlists."""

    #: Casefolded names of every public playlist.
    public: frozenset[str] = frozenset()
    #: ``{name: seen}`` for playlists shared with this user by name.
    to_me: dict[str, bool] = field(default_factory=dict)
    #: Public playlists this user follows.
    followed: frozenset[str] = frozenset()


class PlaylistShares:
    """Visibility, the share list, editors and follows, in the library
    database."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        if isinstance(path_or_db, Database):
            self._path = str(self.db.path) if self.db.path else None
        else:
            self._path = str(path_or_db)
        self._init_db()

    def _connect(self) -> AbstractContextManager[Connection]:
        return self.db.connect()

    def _init_db(self) -> None:
        # On PostgreSQL the library migrations already created the schema.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_shares (
                    name_key TEXT PRIMARY KEY,
                    visibility TEXT NOT NULL DEFAULT 'private'
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_share_users (
                    name_key TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    seen INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (name_key, user_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_follows (
                    user_id INTEGER NOT NULL,
                    name_key TEXT NOT NULL,
                    PRIMARY KEY (user_id, name_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_editors (
                    name_key TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    PRIMARY KEY (name_key, user_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_display_names (
                    identity TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_favorites (
                    user_id INTEGER NOT NULL,
                    name_key TEXT NOT NULL,
                    PRIMARY KEY (user_id, name_key)
                )
            """)

    def favorites(self, user_id: int) -> frozenset[str]:
        """Favorites are personal preferences, never permission grants."""
        with self._connect() as conn:
            return frozenset(
                str(row['name_key'])
                for row in conn.execute(
                    'SELECT name_key FROM playlist_favorites WHERE user_id = ?',
                    (int(user_id),),
                )
            )

    def set_favorite(self, user_id: int, name: str, favorite: bool) -> None:
        key = share_key(name)
        if not key or not user_id:
            raise ValueError('A user and playlist are required')
        with self._connect() as conn:
            if favorite:
                conn.execute(
                    'INSERT INTO playlist_favorites '
                    '(user_id, name_key) VALUES (?, ?) '
                    'ON CONFLICT DO NOTHING',
                    (int(user_id), key),
                )
            else:
                conn.execute(
                    'DELETE FROM playlist_favorites WHERE user_id = ? '
                    'AND name_key = ?',
                    (int(user_id), key),
                )

    def display_names(self) -> dict[str, str]:
        with self._connect() as conn:
            return {
                str(row['identity']): str(row['display_name'])
                for row in conn.execute('SELECT * FROM playlist_display_names')
            }

    def set_display_name(self, identity: str, display_name: str) -> None:
        with self._connect() as conn:
            if display_name:
                conn.execute(
                    'INSERT INTO playlist_display_names (identity, display_name) '
                    'VALUES (?, ?) ON CONFLICT(identity) DO UPDATE SET '
                    'display_name = excluded.display_name',
                    (identity, display_name),
                )
            else:
                conn.execute(
                    'DELETE FROM playlist_display_names WHERE identity = ?',
                    (identity,),
                )

    # Reading

    def visibility(self, name: str) -> str:
        with self._connect() as conn:
            row = conn.execute(
                'SELECT visibility FROM playlist_shares WHERE name_key = ?',
                (share_key(name),),
            ).fetchone()
        return row['visibility'] if row else PRIVATE

    def visibility_map(self) -> dict[str, str]:
        """``{name key: visibility}`` for playlists that aren't private."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT name_key, visibility FROM playlist_shares '
                'WHERE visibility != ?',
                (PRIVATE,),
            ).fetchall()
        return {str(row['name_key']): str(row['visibility']) for row in rows}

    def shared_users(self) -> dict[str, list[int]]:
        """``{name key: [user ids]}`` for playlists shared by name."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT name_key, user_id FROM playlist_share_users '
                'ORDER BY user_id'
            ).fetchall()
        shared: dict[str, list[int]] = {}
        for row in rows:
            shared.setdefault(str(row['name_key']), []).append(
                int(row['user_id'])
            )
        return shared

    def editors(self) -> dict[str, list[int]]:
        """``{name key: [user ids]}``: who may add and remove the songs of
        a playlist shared with them by name."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT name_key, user_id FROM playlist_editors '
                'ORDER BY user_id'
            ).fetchall()
        editors: dict[str, list[int]] = {}
        for row in rows:
            editors.setdefault(str(row['name_key']), []).append(
                int(row['user_id'])
            )
        return editors

    def view_for(self, user_id: int) -> ShareView:
        """Public playlists, those shared with *user_id*, and the public
        ones they follow (a playlist that stopped being public is no
        longer followed)."""

        with self._connect() as conn:
            public = {
                str(row['name_key'])
                for row in conn.execute(
                    'SELECT name_key FROM playlist_shares '
                    'WHERE visibility = ?',
                    (PUBLIC,),
                )
            }
            shared = {
                str(row['name_key']): bool(row['seen'])
                for row in conn.execute(
                    'SELECT u.name_key, u.seen FROM playlist_share_users u '
                    'JOIN playlist_shares s ON s.name_key = u.name_key '
                    'WHERE u.user_id = ? AND s.visibility = ?',
                    (int(user_id), SHARED),
                )
            }
            followed = {
                str(row['name_key'])
                for row in conn.execute(
                    'SELECT name_key FROM playlist_follows WHERE user_id = ?',
                    (int(user_id),),
                )
            }
        return ShareView(
            frozenset(public), shared, frozenset(followed & public)
        )

    # Changing

    def set_visibility(
        self,
        name: str,
        visibility: str,
        user_ids: Iterable[int] = (),
        editors: Optional[Iterable[int]] = None,
    ) -> None:
        """Make *name* ``private``, ``public`` or ``shared`` with exactly
        *user_ids*. Users already on the list keep whether they opened it;
        anyone new has not. Following only makes sense while public.

        *editors* replaces who of *user_ids* may also edit its songs
        (``None`` keeps them); only users on the list can be editors, so
        dropping someone from it, or the playlist leaving ``shared``, ends
        their editing too."""

        key = share_key(name)
        if not key or visibility not in VISIBILITIES:
            raise ValueError('Unknown visibility')
        wanted = (
            {int(uid) for uid in user_ids if int(uid) > 0}
            if visibility == SHARED
            else set()
        )
        with self._connect() as conn:
            if visibility == PRIVATE:
                conn.execute(
                    'DELETE FROM playlist_shares WHERE name_key = ?', (key,)
                )
            else:
                conn.execute(
                    'INSERT INTO playlist_shares (name_key, visibility) '
                    'VALUES (?, ?) ON CONFLICT(name_key) DO UPDATE SET '
                    'visibility = excluded.visibility',
                    (key, visibility),
                )
            have = {
                int(row['user_id'])
                for row in conn.execute(
                    'SELECT user_id FROM playlist_share_users '
                    'WHERE name_key = ?',
                    (key,),
                )
            }
            for uid in have - wanted:
                conn.execute(
                    'DELETE FROM playlist_share_users '
                    'WHERE name_key = ? AND user_id = ?',
                    (key, uid),
                )
            for uid in wanted - have:
                conn.execute(
                    'INSERT INTO playlist_share_users '
                    '(name_key, user_id, seen) VALUES (?, ?, 0)',
                    (key, uid),
                )
            if editors is None:
                editors = [
                    int(row['user_id'])
                    for row in conn.execute(
                        'SELECT user_id FROM playlist_editors '
                        'WHERE name_key = ?',
                        (key,),
                    )
                ]
            conn.execute(
                'DELETE FROM playlist_editors WHERE name_key = ?', (key,)
            )
            conn.executemany(
                'INSERT INTO playlist_editors (name_key, user_id) '
                'VALUES (?, ?)',
                [
                    (key, uid)
                    for uid in sorted({int(uid) for uid in editors} & wanted)
                ],
            )
            if visibility != PUBLIC:
                conn.execute(
                    'DELETE FROM playlist_follows WHERE name_key = ?', (key,)
                )

    def follow(self, user_id: int, name: str, followed: bool = True) -> None:
        key = share_key(name)
        if not key or not user_id:
            return
        with self._connect() as conn:
            if followed:
                conn.execute(
                    'INSERT INTO playlist_follows '
                    '(user_id, name_key) VALUES (?, ?) '
                    'ON CONFLICT DO NOTHING',
                    (int(user_id), key),
                )
            else:
                conn.execute(
                    'DELETE FROM playlist_follows '
                    'WHERE user_id = ? AND name_key = ?',
                    (int(user_id), key),
                )

    def mark_seen(self, name: str, user_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                'UPDATE playlist_share_users SET seen = 1 '
                'WHERE name_key = ? AND user_id = ?',
                (share_key(name), int(user_id)),
            )

    def rename(self, name: str, new_name: str) -> None:
        """Carry the sharing over when its playlist is renamed."""

        old, new = share_key(name), share_key(new_name)
        if not old or not new or old == new:
            return
        with self._connect() as conn:
            for table in _TABLES:
                # Same effect as ``UPDATE OR REPLACE``: rows already under
                # the new name that would collide with a moved row go.
                other = _OTHER_KEY[table]
                if other is None:
                    conn.execute(
                        f'DELETE FROM {table} WHERE name_key = ?', (new,)
                    )
                else:
                    conn.execute(
                        f'DELETE FROM {table} WHERE name_key = ? '
                        f'AND {other} IN (SELECT {other} FROM {table} '
                        'WHERE name_key = ?)',
                        (new, old),
                    )
                conn.execute(
                    f'UPDATE {table} SET name_key = ? WHERE name_key = ?',
                    (new, old),
                )

    def forget(self, name: str) -> None:
        """Drop all sharing of a playlist that is gone or detached from
        its owner."""

        key = share_key(name)
        with self._connect() as conn:
            for table in _TABLES:
                conn.execute(f'DELETE FROM {table} WHERE name_key = ?', (key,))

    def snapshot(self, name: str) -> dict[str, list[tuple]]:
        """Capture rows removed by :meth:`forget` for a failed create rollback."""

        key = share_key(name)
        with self._connect() as conn:
            return {
                table: [
                    tuple(row)
                    for row in conn.execute(
                        f'SELECT * FROM {table} WHERE name_key = ?', (key,)
                    ).fetchall()
                ]
                for table in _TABLES
            }

    def restore(self, name: str, snapshot: dict[str, list[tuple]]) -> None:
        """Restore a snapshot captured before a failed creation attempt."""

        with self._connect() as conn:
            for table in _TABLES:
                rows = snapshot.get(table, [])
                if not rows:
                    continue
                columns = column_names(conn, table)
                marks = ', '.join('?' for _ in columns)
                pk = _PRIMARY_KEYS[table]
                changed = [col for col in columns if col not in pk]
                if changed:
                    sets = ', '.join(
                        f'{col} = excluded.{col}' for col in changed
                    )
                    action = f'DO UPDATE SET {sets}'
                else:
                    action = 'DO NOTHING'
                conn.executemany(
                    f'INSERT INTO {table} '
                    f'({", ".join(columns)}) VALUES ({marks}) '
                    f'ON CONFLICT ({", ".join(pk)}) {action}',
                    rows,
                )

    def remove_user(self, user_id: int) -> None:
        """A deleted account's follows, and being on anyone's list."""

        with self._connect() as conn:
            conn.execute(
                'DELETE FROM playlist_editors WHERE user_id = ?',
                (int(user_id),),
            )
            conn.execute(
                'DELETE FROM playlist_favorites WHERE user_id = ?',
                (int(user_id),),
            )
            conn.execute(
                'DELETE FROM playlist_follows WHERE user_id = ?',
                (int(user_id),),
            )
            conn.execute(
                'DELETE FROM playlist_share_users WHERE user_id = ?',
                (int(user_id),),
            )
