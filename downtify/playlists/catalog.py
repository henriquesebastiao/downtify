"""Playlist membership catalog (tracks per playlist, survives path moves)."""

from __future__ import annotations

import re
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.core.db.batching import in_short_transactions
from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database
from downtify.library.cache_keys import file_content_key
from downtify.library.paths import locate_library_file
from downtify.library.track_index import (
    is_spotify_id,
    normalize_spotify_track_id,
    read_monitor_rows,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm_path(filename: str) -> str:
    return str(filename or '').strip().replace('\\', '/')


def _catalog_track_id(song: dict[str, Any]) -> Optional[str]:
    """Stable playlist membership key; never put Deezer in TrackIndex.

    The legacy column name is ``track_spotify_id``, but its TEXT key can
    also hold the Deezer resolver's explicitly namespaced track identity.
    """
    spotify_id = normalize_spotify_track_id(song)
    if spotify_id:
        return spotify_id
    track_id = str(song.get('song_id') or '')
    if (
        song.get('source') == 'deezer'
        and track_id.startswith('deezer-')
        and track_id.removeprefix('deezer-').isascii()
        and track_id.removeprefix('deezer-').isdigit()
    ):
        return track_id
    if song.get('source') == 'musicbrainz' and _MB_TRACK_ID.fullmatch(
        track_id
    ):
        # A MusicBrainz recording (a ListenBrainz playlist's song):
        # namespaced like Deezer's, never a Spotify id.
        return track_id
    return None


_MB_TRACK_ID = re.compile(
    r'mb-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
)


def _chunked(values: list[str], size: int):
    for index in range(0, len(values), size):
        chunk = values[index : index + size]
        if chunk:
            yield chunk


def _text_order(dialect: Dialect) -> str:
    """ORDER BY suffix for text columns that sorts bytewise, like SQLite.

    PostgreSQL sorts by the database collation (case and punctuation
    aware); the ``"C"`` collation is PostgreSQL-only, so SQLite gets none.
    """
    return ' COLLATE "C"' if dialect is Dialect.POSTGRES else ''


class PlaylistCatalog:  # noqa: PLR0904
    """Maps playlist names to ordered track identities and library paths."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        self._path = str(self.db.path) if self.db.path is not None else None
        self._init_db()

    def _connect(self) -> AbstractContextManager[Connection]:
        return self.db.connect()

    def _init_db(self) -> None:
        if self.db.dialect is not Dialect.SQLITE:
            # The migrations already created the final schema.
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlists (
                    name TEXT PRIMARY KEY,
                    spotify_id TEXT,
                    updated_at TEXT NOT NULL
                )
            """)
            columns = {
                row[1] for row in conn.execute('PRAGMA table_info(playlists)')
            }
            if 'user_id' not in columns:
                # Who downloaded it (``0``: before accounts could own
                # anything - admins only, like everywhere else).
                conn.execute(
                    'ALTER TABLE playlists ADD COLUMN user_id INTEGER '
                    'NOT NULL DEFAULT 0'
                )
            conn.execute("""
                CREATE TABLE IF NOT EXISTS manual_playlist_owners (
                    name_key TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    user_id INTEGER NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_tracks (
                    playlist_name TEXT NOT NULL,
                    track_spotify_id TEXT NOT NULL,
                    content_key TEXT,
                    filename TEXT NOT NULL,
                    track_order INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (playlist_name, track_spotify_id),
                    FOREIGN KEY (playlist_name) REFERENCES playlists(name)
                        ON DELETE CASCADE
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_playlist_tracks_content_key
                ON playlist_tracks (content_key)
                WHERE content_key IS NOT NULL
            """)

    def ensure_playlist(
        self,
        name: str,
        *,
        spotify_id: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> None:
        """Make sure the playlist row exists. *user_id* claims ownership
        when the row is created - or when nobody claimed it yet
        (``0``); re-saving someone else's playlist never steals it."""

        pl_name = str(name or '').strip()
        if not pl_name:
            return
        sid = str(spotify_id or '').strip() or None
        owner = int(user_id or 0)
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO playlists (name, spotify_id, updated_at,
                                          user_id)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(name) DO UPDATE SET
                   spotify_id=COALESCE(excluded.spotify_id,
                                       playlists.spotify_id),
                   updated_at=excluded.updated_at,
                   user_id=CASE WHEN playlists.user_id = 0
                       THEN excluded.user_id ELSE playlists.user_id END""",
                (pl_name, sid, _now_iso(), owner),
            )

    def upsert_track(
        self,
        playlist_name: str,
        song: dict[str, Any],
        filename: str,
        full_path: Path,
        *,
        track_order: int = 0,
    ) -> None:
        pl_name = str(playlist_name or '').strip()
        tid = _catalog_track_id(song)
        name = _norm_path(filename)
        if not pl_name or not tid or not name:
            return
        ck = file_content_key(full_path)
        self.ensure_playlist(pl_name, spotify_id=None)
        self._write_member(pl_name, tid, ck, name, int(track_order))

    def _write_member(
        self,
        pl_name: str,
        tid: str,
        ck: Optional[str],
        name: str,
        track_order: int,
    ) -> None:
        """Insert or replace one ``playlist_tracks`` row (the playlist row
        must exist already)."""

        with self._connect() as conn:
            conn.execute(
                """INSERT INTO playlist_tracks
                   (playlist_name, track_spotify_id, content_key, filename, track_order)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(playlist_name, track_spotify_id) DO UPDATE SET
                   content_key=excluded.content_key,
                   filename=excluded.filename,
                   track_order=excluded.track_order""",
                (pl_name, tid, ck, name, int(track_order)),
            )

    def replace_playlist_tracks(
        self,
        playlist_name: str,
        rows: list[tuple[dict[str, Any], str, Path]],
        *,
        spotify_id: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> None:
        """Replace all tracks for a playlist (batch download).

        *user_id* claims the playlist when the row is created; sweeps
        re-saving someone else's playlist never steal it.
        """

        pl_name = str(playlist_name or '').strip()
        if not pl_name:
            return
        self.ensure_playlist(pl_name, spotify_id=spotify_id, user_id=user_id)
        with self._connect() as conn:
            conn.execute(
                'DELETE FROM playlist_tracks WHERE playlist_name = ?',
                (pl_name,),
            )
        for index, (song, filename, full_path) in enumerate(rows):
            self.upsert_track(
                pl_name, song, filename, full_path, track_order=index
            )

    def backfill_from_monitor_db(
        self,
        monitor_db_path: Path | Database,
        *,
        download_dir: Path,
        slskd_dir: Optional[Path] = None,
    ) -> int:
        """Import playlist membership from monitor history (older downloads).

        ``monitor_db_path`` is either the monitor's ``Database`` (any
        backend) or a legacy SQLite file path.

        Runs on every start, so it only writes what differs: a track the
        catalog already has with the same file (name and content key)
        is left alone, and one it has under another file keeps its place
        in the playlist (``track_order``, set by the watch's last sweep).
        A track the catalog lacks goes after the playlist's last one, in
        download order. Returns how many tracks were added or changed.

        Only a Spotify watch's id becomes the playlist's ``spotify_id``:
        a YouTube Music or Deezer watch has none here, as the watch
        sweeps record it. One an older version stored stays (it is what
        the playlist's favorite is keyed by); the batch reports skip it.
        """

        rows = read_monitor_rows(
            self.db,
            monitor_db_path,
            """SELECT p.name, p.spotify_id, dt.track_spotify_id, dt.filename
               FROM downloaded_tracks dt
               JOIN monitored_playlists p ON p.id = dt.playlist_id
               WHERE dt.filename IS NOT NULL AND dt.filename != ''
               ORDER BY dt.downloaded_at""",
        )
        if not rows:
            return 0

        # What the catalog holds now, read once instead of per row.
        with self._connect() as conn:
            playlists = {
                str(r['name']): r['spotify_id']
                for r in conn.execute('SELECT name, spotify_id FROM playlists')
            }
            members: dict[tuple[str, str], tuple[str, Optional[str], int]] = {}
            next_order: dict[str, int] = {}
            for r in conn.execute(
                """SELECT playlist_name, track_spotify_id, content_key,
                          filename, track_order
                   FROM playlist_tracks"""
            ):
                pl = str(r['playlist_name'])
                order = int(r['track_order'])
                members[(pl, str(r['track_spotify_id']))] = (
                    _norm_path(str(r['filename'])),
                    r['content_key'],
                    order,
                )
                next_order[pl] = max(next_order.get(pl, 0), order + 1)

        linked = 0
        # A few commits instead of three per row (downtify/core/db/batching.py).
        for row in in_short_transactions(self.db, rows):
            pl_name = str(row[0] or '').strip()
            source_id = str(row[1] or '').strip()
            spotify_id = source_id if is_spotify_id(source_id) else None
            tid = _catalog_track_id({'song_id': str(row[2] or '').strip()})
            filename = _norm_path(str(row[3] or ''))
            if not pl_name or not tid or not filename:
                continue
            full = locate_library_file(filename, download_dir, slskd_dir)
            if full is None:
                continue
            if pl_name not in playlists or (
                spotify_id is not None and playlists[pl_name] != spotify_id
            ):
                self.ensure_playlist(pl_name, spotify_id=spotify_id)
                playlists[pl_name] = spotify_id or playlists.get(pl_name)
            ck = file_content_key(full)
            current = members.get((pl_name, tid))
            if current is not None and current[:2] == (filename, ck):
                continue
            if current is not None:
                order = current[2]
            else:
                order = next_order.get(pl_name, 0)
                next_order[pl_name] = order + 1
            self._write_member(pl_name, tid, ck, filename, order)
            members[(pl_name, tid)] = (filename, ck, order)
            linked += 1
        return linked

    def list_playlist_names(self) -> list[str]:
        order = _text_order(self.db.dialect)
        with self._connect() as conn:
            rows = conn.execute(
                f'SELECT name FROM playlists ORDER BY name{order}'
            ).fetchall()
        return [str(row['name']) for row in rows]

    def playlist_owner_map(self) -> dict[str, int]:
        """``{name: user_id}`` for downloaded playlists (one query)."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT name, user_id FROM playlists'
            ).fetchall()
        return {str(row['name']): int(row['user_id'] or 0) for row in rows}

    def list_playlists_with_spotify_id(self) -> list[dict[str, Any]]:
        """Playlists in the catalog that have a linked Spotify playlist id."""

        order = _text_order(self.db.dialect)
        with self._connect() as conn:
            rows = conn.execute(
                f"""SELECT p.name, p.spotify_id,
                          (SELECT COUNT(*) FROM playlist_tracks pt
                           WHERE pt.playlist_name = p.name) AS track_count
                   FROM playlists p
                   WHERE p.spotify_id IS NOT NULL AND TRIM(p.spotify_id) != ''
                   ORDER BY p.name{order}"""
            ).fetchall()
        return [
            {
                'name': str(row['name']),
                'spotify_id': str(row['spotify_id']),
                'track_count': int(row['track_count'] or 0),
            }
            for row in rows
        ]

    def list_tracks(self, playlist_name: str) -> list[dict[str, Any]]:
        pl_name = str(playlist_name or '').strip()
        if not pl_name:
            return []
        order = _text_order(self.db.dialect)
        with self._connect() as conn:
            rows = conn.execute(
                f"""SELECT track_spotify_id, content_key, filename, track_order
                   FROM playlist_tracks
                   WHERE playlist_name = ?
                   ORDER BY track_order ASC, track_spotify_id{order} ASC""",
                (pl_name,),
            ).fetchall()
        return [
            {
                'track_spotify_id': str(row['track_spotify_id']),
                'content_key': row['content_key'],
                'filename': _norm_path(str(row['filename'])),
                'track_order': int(row['track_order']),
            }
            for row in rows
        ]

    def songs_not_listed(
        self, playlist_name: str, songs: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Those of *songs* the playlist has no row for, leaving out the
        ones that never get one (a YouTube Music video)."""

        held = {
            row['track_spotify_id'] for row in self.list_tracks(playlist_name)
        }
        absent = []
        for song in songs:
            track_id = _catalog_track_id(song)
            if track_id and track_id not in held:
                absent.append(song)
        return absent

    def playlists_for_track(self, spotify_track_id: str) -> list[str]:
        """Playlist names that catalog this Spotify track ID."""

        tid = str(spotify_track_id or '').strip()
        if not tid:
            return []
        order = _text_order(self.db.dialect)
        with self._connect() as conn:
            rows = conn.execute(
                f"""SELECT DISTINCT playlist_name{order} AS playlist_name
                   FROM playlist_tracks
                   WHERE track_spotify_id = ?
                   ORDER BY playlist_name""",
                (tid,),
            ).fetchall()
        return [str(row['playlist_name']) for row in rows]

    def spotify_id_for_playlist(self, playlist_name: str) -> Optional[str]:
        pl_name = str(playlist_name or '').strip()
        if not pl_name:
            return None
        with self._connect() as conn:
            row = conn.execute(
                'SELECT spotify_id FROM playlists WHERE name = ?',
                (pl_name,),
            ).fetchone()
        if row is None or not row['spotify_id']:
            return None
        return str(row['spotify_id'])

    def update_filename_by_content_key(
        self, content_key: str, filename: str
    ) -> list[str]:
        """Update rows for *content_key*; return affected playlist names."""

        ck = str(content_key or '').strip()
        name = _norm_path(filename)
        if not ck or not name:
            return []
        with self._connect() as conn:
            conn.execute(
                """UPDATE playlist_tracks SET filename = ?
                   WHERE content_key = ? AND filename != ?""",
                (name, ck, name),
            )
            rows = conn.execute(
                """SELECT DISTINCT playlist_name FROM playlist_tracks
                   WHERE content_key = ?""",
                (ck,),
            ).fetchall()
        return [str(row['playlist_name']) for row in rows]

    def playlists_by_content_keys(
        self, content_keys: list[str]
    ) -> dict[str, list[str]]:
        keys = [str(k).strip() for k in content_keys if str(k).strip()]
        if not keys:
            return {}
        result: dict[str, list[str]] = {k: [] for k in keys}
        order = _text_order(self.db.dialect)
        with self._connect() as conn:
            for chunk in _chunked(keys, 400):
                placeholders = ','.join('?' * len(chunk))
                rows = conn.execute(
                    f"""SELECT content_key, playlist_name FROM playlist_tracks
                        WHERE content_key IN ({placeholders})
                        ORDER BY playlist_name{order}""",
                    chunk,
                ).fetchall()
                for row in rows:
                    ck = str(row['content_key'])
                    pl = str(row['playlist_name'])
                    if pl not in result[ck]:
                        result[ck].append(pl)
        return result

    def playlists_by_filenames(
        self, filenames: list[str]
    ) -> dict[str, list[str]]:
        names = [_norm_path(n) for n in filenames if _norm_path(n)]
        if not names:
            return {}
        result: dict[str, list[str]] = {n: [] for n in names}
        order = _text_order(self.db.dialect)
        with self._connect() as conn:
            for chunk in _chunked(names, 400):
                placeholders = ','.join('?' * len(chunk))
                rows = conn.execute(
                    f"""SELECT filename, playlist_name FROM playlist_tracks
                        WHERE filename IN ({placeholders})
                        ORDER BY playlist_name{order}""",
                    chunk,
                ).fetchall()
                for row in rows:
                    fn = _norm_path(str(row['filename']))
                    pl = str(row['playlist_name'])
                    if pl not in result[fn]:
                        result[fn].append(pl)
        return result

    def set_content_key(
        self,
        playlist_name: str,
        track_spotify_id: str,
        content_key: str,
    ) -> None:
        pl_name = str(playlist_name or '').strip()
        tid = str(track_spotify_id or '').strip()
        ck = str(content_key or '').strip()
        if not pl_name or not tid or not ck:
            return
        with self._connect() as conn:
            conn.execute(
                """UPDATE playlist_tracks SET content_key = ?
                   WHERE playlist_name = ? AND track_spotify_id = ?""",
                (ck, pl_name, tid),
            )

    def remove_track(self, playlist_name: str, track_spotify_id: str) -> bool:
        pl_name = str(playlist_name or '').strip()
        tid = str(track_spotify_id or '').strip()
        if not pl_name or not tid:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                """DELETE FROM playlist_tracks
                   WHERE playlist_name = ? AND track_spotify_id = ?""",
                (pl_name, tid),
            )
            return cur.rowcount > 0

    def reassign_legacy(self, user_id: int) -> int:
        """Give pre-feature playlists (``user_id`` ``0``) to *user_id*.

        Runs once on the first start with ownership; later system rows
        keep ``0`` (admins-only), so this must not run again.
        """

        if not user_id:
            return 0
        with self._connect() as conn:
            cur = conn.execute(
                'UPDATE playlists SET user_id = ? WHERE user_id = 0',
                (int(user_id),),
            )
            return cur.rowcount

    def delete_playlist(self, playlist_name: str) -> list[str]:
        """Remove playlist and all track rows; return registered filenames."""

        pl_name = str(playlist_name or '').strip()
        if not pl_name:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT filename FROM playlist_tracks
                   WHERE playlist_name = ?""",
                (pl_name,),
            ).fetchall()
            filenames = list(
                dict.fromkeys(
                    _norm_path(str(row['filename']))
                    for row in rows
                    if row['filename']
                )
            )
            # Children first. PostgreSQL's ON DELETE CASCADE would do this
            # too, but SQLite does not enforce foreign keys here.
            conn.execute(
                'DELETE FROM playlist_tracks WHERE playlist_name = ?',
                (pl_name,),
            )
            conn.execute('DELETE FROM playlists WHERE name = ?', (pl_name,))
        return filenames

    def rename_playlist(self, playlist_name: str, new_name: str) -> bool:
        """Move a playlist and its track rows to *new_name* (its source
        renamed it). ``False`` when there is nothing to move, or a
        playlist called *new_name* already exists."""

        old = str(playlist_name or '').strip()
        new = str(new_name or '').strip()
        if not old or not new or old == new:
            return False
        with self._connect() as conn:
            if conn.execute(
                'SELECT 1 FROM playlists WHERE name = ?', (new,)
            ).fetchone():
                return False
            # A new row first, then the tracks, then the old row: the
            # tracks' foreign key always has a playlist to point at.
            cur = conn.execute(
                """INSERT INTO playlists (name, spotify_id, updated_at,
                                          user_id)
                   SELECT ?, spotify_id, ?, user_id FROM playlists
                   WHERE name = ?""",
                (new, _now_iso(), old),
            )
            if not cur.rowcount:
                return False
            conn.execute(
                'UPDATE playlist_tracks SET playlist_name = ? '
                'WHERE playlist_name = ?',
                (new, old),
            )
            conn.execute('DELETE FROM playlists WHERE name = ?', (old,))
        return True

    def remove_tracks_for_filename(
        self, filename: str, playlist_name: Optional[str] = None
    ) -> list[str]:
        """Delete rows pointing at *filename* - only *playlist_name*'s
        when given (a song hidden from it); return affected playlist
        names."""

        name = _norm_path(filename)
        if not name:
            return []
        where = 'filename = ?'
        params: tuple[str, ...] = (name,)
        if playlist_name is not None:
            where += ' AND playlist_name = ?'
            params = (name, str(playlist_name))
        with self._connect() as conn:
            rows = conn.execute(
                f'SELECT DISTINCT playlist_name FROM playlist_tracks '
                f'WHERE {where}',
                params,
            ).fetchall()
            conn.execute(f'DELETE FROM playlist_tracks WHERE {where}', params)
        return [str(row['playlist_name']) for row in rows]

    def all_track_rows(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT playlist_name, track_spotify_id, content_key,
                          filename, track_order
                   FROM playlist_tracks"""
            ).fetchall()
        return [
            {
                'playlist_name': str(row['playlist_name']),
                'track_spotify_id': str(row['track_spotify_id']),
                'content_key': row['content_key'],
                'filename': _norm_path(str(row['filename'])),
                'track_order': int(row['track_order'] or 0),
            }
            for row in rows
        ]


def filenames_outside_playlist(
    catalog: PlaylistCatalog, name: str
) -> set[str]:
    with catalog.db.connect() as conn:
        rows = conn.execute(
            """SELECT DISTINCT filename FROM playlist_tracks
               WHERE playlist_name <> ? AND filename IS NOT NULL""",
            (name,),
        )
        return {_norm_path(row['filename']) for row in rows}


class ManualPlaylistOwners:
    """Who created each Library playlist (M3U files carry no owner).

    A user opens their own manual playlists only; unclaimed
    (pre-feature) ones are admins-only, like everywhere else.
    """

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        self._path = str(self.db.path) if self.db.path is not None else None
        self._init_db()

    def _connect(self) -> AbstractContextManager[Connection]:
        return self.db.connect()

    def _init_db(self) -> None:
        if self.db.dialect is not Dialect.SQLITE:
            # The migrations already created the final schema.
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS manual_playlist_owners (
                    name_key TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    user_id INTEGER NOT NULL
                )
            """)

    @staticmethod
    def _key(name: str) -> str:
        return str(name or '').strip().casefold()

    def set_owner(self, name: str, user_id: int) -> None:
        """Claim a Library-created playlist for *user_id*."""

        key = self._key(name)
        if not key or not user_id:
            return
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO manual_playlist_owners
                   (name_key, name, user_id)
                   VALUES (?, ?, ?)
                   ON CONFLICT(name_key) DO UPDATE SET
                   name=excluded.name, user_id=excluded.user_id""",
                (key, str(name or '').strip(), int(user_id)),
            )

    def claim_owner(self, name: str, user_id: int) -> bool:
        """Claim an unowned playlist without replacing an existing owner."""

        key = self._key(name)
        if not key or not user_id:
            return False
        with self._connect() as conn:
            cursor = conn.execute(
                """INSERT INTO manual_playlist_owners
                   (name_key, name, user_id) VALUES (?, ?, ?)
                   ON CONFLICT DO NOTHING""",
                (key, str(name or '').strip(), int(user_id)),
            )
        return cursor.rowcount == 1

    def owner(self, name: str) -> Optional[int]:
        """The owner's user id, or ``None`` when nobody claimed it."""

        key = self._key(name)
        if not key:
            return None
        with self._connect() as conn:
            row = conn.execute(
                'SELECT user_id FROM manual_playlist_owners WHERE name_key '
                '= ?',
                (key,),
            ).fetchone()
        if row is None:
            return None
        return int(row['user_id'] or 0) or None

    def forget_owner(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                'DELETE FROM manual_playlist_owners WHERE name_key = ?',
                (self._key(name),),
            )

    def rename_owner(self, name: str, new_name: str) -> None:
        """Move a manual playlist's owner to its new name (if any)."""

        owner = self.owner(name)
        self.forget_owner(name)
        if owner is not None:
            self.set_owner(new_name, owner)

    def owner_map(self) -> dict[str, int]:
        """``{casefolded name: user_id}`` (one query)."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT name_key, user_id FROM manual_playlist_owners'
            ).fetchall()
        return {str(row['name_key']): int(row['user_id'] or 0) for row in rows}

    def remove_user(self, user_id: int) -> None:
        """Release a deleted account's playlists (files stay put)."""

        with self._connect() as conn:
            conn.execute(
                'DELETE FROM manual_playlist_owners WHERE user_id = ?',
                (int(user_id),),
            )
