"""Global Spotify track id → library file mapping for cross-playlist deduplication."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.core.db.batching import in_short_transactions
from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database
from downtify.library.cache_keys import file_content_key
from downtify.library.paths import (
    extra_library_relative,
    locate_library_file,
    slskd_dir_from_downloader,
)

_SPOTIFY_TRACK_ID = re.compile(r'^[a-zA-Z0-9]{22}$')
_SPOTIFY_TRACK_URL = re.compile(
    r'(?:open\.spotify\.com|spotify\.com)/track/([a-zA-Z0-9]{22})'
)


def is_spotify_id(value: object) -> bool:
    """Whether *value* is a Spotify id (22 letters and digits).

    Tells a Spotify playlist apart from what other watches keep in the
    same ``spotify_id`` columns: a YouTube channel (``UC`` + 22) or
    playlist id, a Deezer number, a MusicBrainz UUID.
    """

    return bool(_SPOTIFY_TRACK_ID.fullmatch(str(value or '').strip()))


def normalize_spotify_track_id(song: dict[str, Any]) -> Optional[str]:
    """Return a 22-char Spotify track id when ``song`` has one, else ``None``."""

    raw = str(song.get('song_id') or '').strip()
    if not raw:
        url = str(song.get('url') or '').strip()
        if url:
            raw = url
        else:
            return None
    if raw.startswith('spotify:track:'):
        raw = raw.rsplit(':', 1)[-1]
    else:
        match = _SPOTIFY_TRACK_URL.search(raw)
        if match:
            raw = match.group(1)
    if _SPOTIFY_TRACK_ID.fullmatch(raw):
        return raw
    return None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TrackIndex:
    """Index: one canonical relative path per Spotify track id.

    Stored in the ``library`` database group (SQLite or PostgreSQL).
    """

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
        # PostgreSQL gets its schema from the migrations.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS library_tracks (
                    spotify_track_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    content_key TEXT,
                    registered_at TEXT NOT NULL
                )
            """)
            try:
                conn.execute(
                    'ALTER TABLE library_tracks ADD COLUMN content_key TEXT'
                )
            except Exception:
                pass
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_library_tracks_content_key
                ON library_tracks (content_key)
                WHERE content_key IS NOT NULL
            """)

    def lookup(self, spotify_track_id: str) -> Optional[str]:
        tid = str(spotify_track_id or '').strip()
        if not _SPOTIFY_TRACK_ID.fullmatch(tid):
            return None
        with self._connect() as conn:
            row = conn.execute(
                'SELECT filename FROM library_tracks WHERE spotify_track_id = ?',
                (tid,),
            ).fetchone()
        if row is None:
            return None
        return str(row['filename'])

    def lookup_song(self, song: dict[str, Any]) -> Optional[str]:
        tid = normalize_spotify_track_id(song)
        if not tid:
            return None
        return self.lookup(tid)

    def spotify_ids_by_filename(self) -> dict[str, str]:
        """``{filename: Spotify track id}`` for every indexed file (a
        backup records which track each library file was)."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT spotify_track_id, filename FROM library_tracks'
            ).fetchall()
        return {str(r['filename']): str(r['spotify_track_id']) for r in rows}

    def spotify_id_for_filename(self, filename: str) -> Optional[str]:
        """The Spotify track a library file was downloaded for, if known.

        The reverse of :meth:`lookup`: a library upgrade starts from a
        file on disk and needs the track it came from to re-fetch its
        metadata and cover.
        """

        name = str(filename or '').strip().replace('\\', '/')
        if not name:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """SELECT spotify_track_id FROM library_tracks
                   WHERE filename = ? LIMIT 1""",
                (name,),
            ).fetchone()
        return str(row['spotify_track_id']) if row is not None else None

    def register(
        self,
        spotify_track_id: str,
        filename: str,
        *,
        full_path: Optional[Path] = None,
    ) -> None:
        tid = str(spotify_track_id or '').strip()
        name = str(filename or '').strip().replace('\\', '/')
        if not _SPOTIFY_TRACK_ID.fullmatch(tid) or not name:
            return
        ck: Optional[str] = None
        if full_path is not None:
            ck = file_content_key(full_path)
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO library_tracks
                   (spotify_track_id, filename, content_key, registered_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(spotify_track_id) DO UPDATE SET
                   filename=excluded.filename,
                   content_key=COALESCE(excluded.content_key, library_tracks.content_key),
                   registered_at=excluded.registered_at""",
                (tid, name, ck, _now_iso()),
            )

    def register_song(
        self,
        song: dict[str, Any],
        filename: str,
        *,
        full_path: Optional[Path] = None,
    ) -> None:
        tid = normalize_spotify_track_id(song)
        if tid:
            self.register(tid, filename, full_path=full_path)

    def update_filename(
        self,
        spotify_track_id: str,
        filename: str,
        *,
        content_key: Optional[str] = None,
    ) -> bool:
        tid = str(spotify_track_id or '').strip()
        name = str(filename or '').strip().replace('\\', '/')
        if not _SPOTIFY_TRACK_ID.fullmatch(tid) or not name:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE library_tracks SET filename = ?,
                   content_key = COALESCE(?, content_key)
                   WHERE spotify_track_id = ? AND filename != ?""",
                (name, content_key, tid, name),
            )
            return cur.rowcount > 0

    def all_rows(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT spotify_track_id, filename, content_key
                   FROM library_tracks"""
            ).fetchall()
        return [
            {
                'spotify_track_id': str(row['spotify_track_id']),
                'filename': str(row['filename']).replace('\\', '/'),
                'content_key': row['content_key'],
            }
            for row in rows
        ]

    def set_content_key(self, spotify_track_id: str, content_key: str) -> bool:
        tid = str(spotify_track_id or '').strip()
        ck = str(content_key or '').strip()
        if not _SPOTIFY_TRACK_ID.fullmatch(tid) or not ck:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE library_tracks SET content_key = ?
                   WHERE spotify_track_id = ? AND COALESCE(content_key, '') = ''""",
                (ck, tid),
            )
            return cur.rowcount > 0

    def remove_by_filename(self, filename: str) -> bool:
        name = str(filename or '').strip().replace('\\', '/')
        if not name:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                'DELETE FROM library_tracks WHERE filename = ?', (name,)
            )
            return cur.rowcount > 0

    def list_filenames(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT filename FROM library_tracks'
            ).fetchall()
        # Sort in Python: PostgreSQL's collation order differs from SQLite's.
        rows = sorted(rows, key=lambda row: str(row['filename'] or ''))
        return [
            str(row['filename']).replace('\\', '/')
            for row in rows
            if row['filename']
        ]

    def filenames_by_spotify_id(self) -> dict[str, str]:
        """Every ``{spotify_track_id: filename}``, in one query - for
        checking many tracks at once instead of one :meth:`lookup` each."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT spotify_track_id, filename FROM library_tracks'
            ).fetchall()
        return {
            str(row['spotify_track_id']): str(row['filename']).replace(
                '\\', '/'
            )
            for row in rows
            if row['spotify_track_id'] and row['filename']
        }

    def forget(self, spotify_track_id: str) -> None:
        tid = str(spotify_track_id or '').strip()
        if not _SPOTIFY_TRACK_ID.fullmatch(tid):
            return
        with self._connect() as conn:
            conn.execute(
                'DELETE FROM library_tracks WHERE spotify_track_id = ?',
                (tid,),
            )

    def backfill_from_monitor_db(
        self, monitor_db_path: Path | Database
    ) -> int:
        """Import rows from monitored-playlist history (best-effort, idempotent).

        ``monitor_db_path`` is either the monitor's ``Database`` (any
        backend) or a legacy SQLite file path.
        """

        rows = read_monitor_rows(
            self.db,
            monitor_db_path,
            """SELECT track_spotify_id, filename
               FROM downloaded_tracks
               WHERE filename IS NOT NULL AND filename != ''""",
        )
        if not rows:
            return 0
        # Runs on every start: read the index once and write only the
        # rows whose file differs, instead of a lookup and a write per row.
        with self._connect() as conn:
            current = {
                str(r['spotify_track_id']): str(r['filename'])
                for r in conn.execute(
                    'SELECT spotify_track_id, filename FROM library_tracks'
                )
            }
        imported = 0
        # A few commits instead of one per row (downtify/core/db/batching.py).
        for track_id, filename in in_short_transactions(self.db, rows):
            tid = str(track_id or '').strip()
            name = str(filename or '').strip().replace('\\', '/')
            if not _SPOTIFY_TRACK_ID.fullmatch(tid) or not name:
                continue
            if current.get(tid) == name:
                continue
            self.register(tid, name)
            current[tid] = name
            imported += 1
        return imported


def read_monitor_rows(
    store: Database,
    source: Path | Database,
    sql: str,
) -> list[tuple[Any, ...]]:
    """Run a read-only monitor-history query and return plain tuples.

    A ``Database`` source is queried through its own connections on any
    backend. A file path is the legacy SQLite monitor history: it is read
    only when ``store`` is SQLite too (PostgreSQL stores never read it),
    and a missing file or a failed query yields no rows.
    """

    if isinstance(source, Database):
        try:
            with source.connect() as conn:
                return [tuple(row) for row in conn.execute(sql).fetchall()]
        except sqlite3.Error:
            return []
    if store.dialect is not Dialect.SQLITE:
        return []
    path = Path(source)
    if not path.is_file():
        return []
    try:
        with sqlite3.connect(str(path)) as src:
            return [tuple(row) for row in src.execute(sql).fetchall()]
    except sqlite3.Error:
        return []


def resolve_existing_download(
    downloader: Any,
    song: dict[str, Any],
    *,
    subdir: Optional[str] = None,
    track_index: Optional[TrackIndex] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> Optional[tuple[str, str]]:
    """Return ``(relative_filename, skip_message)`` when a file already exists.

    A song the index knows in an Existing music folder (``ext/…``) counts
    when *extra_dirs* names those folders. Without them it isn't found,
    but isn't taken for gone (and forgotten) either.
    """

    download_dir = Path(downloader.download_dir)
    slskd_dir = slskd_dir_from_downloader(downloader)

    if track_index is not None:
        tid = normalize_spotify_track_id(song)
        if tid:
            canonical = track_index.lookup(tid)
            if canonical:
                if locate_library_file(
                    canonical, download_dir, slskd_dir, extra_dirs
                ):
                    return canonical, 'Already in library'
                if (
                    extra_dirs is not None
                    or extra_library_relative(canonical) is None
                ):
                    track_index.forget(tid)

    local = downloader.existing_filename_for(song, subdir=subdir)
    if local and locate_library_file(local, download_dir, slskd_dir):
        if track_index is not None:
            full = locate_library_file(local, download_dir, slskd_dir)
            track_index.register_song(
                song, local, full_path=full if full is not None else None
            )
        return local, 'Already on disk'

    return None
