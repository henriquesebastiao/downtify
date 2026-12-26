"""Persistent playlist batch jobs and completeness vs the library."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database
from downtify.core.db.dialect import insert_returning_id
from downtify.library import user_folders
from downtify.library.cache_keys import file_content_key
from downtify.library.paths import (
    extra_library_relative,
    locate_library_file,
    slskd_dir_from_downloader,
)
from downtify.library.track_index import (
    is_spotify_id,
    normalize_spotify_track_id,
    resolve_existing_download,
)

_BATCH_STATUSES = frozenset({'in_progress', 'incomplete', 'complete'})
#: What :meth:`Downloader.existing_filename_for` accepts as a match.
_AUDIO_EXTENSIONS = frozenset({'mp3', 'flac', 'ogg', 'opus', 'm4a'})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PlaylistBatchStore:
    """Store for playlist download batches (SQLite or PostgreSQL)."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        if isinstance(path_or_db, Database):
            self._path = str(self.db.path) if self.db.path else None
        else:
            self._path = str(path_or_db)
        self._init_db()

    def _connect(self):
        return self.db.connect()

    def _init_db(self) -> None:
        # On PostgreSQL the library migrations already created the final
        # table (identity ``id``, ``user_id``) and its index.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self.db.transaction(lock=True) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_batches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    spotify_playlist_id TEXT NOT NULL,
                    playlist_name TEXT NOT NULL,
                    playlist_url TEXT NOT NULL,
                    expected_count INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    succeeded_count INTEGER NOT NULL DEFAULT 0,
                    failed_count INTEGER NOT NULL DEFAULT 0
                )
            """)
            columns = {
                row[1]
                for row in conn.execute('PRAGMA table_info(playlist_batches)')
            }
            if 'user_id' not in columns:
                # Who queued it (``0``: before accounts could own
                # anything - admins only, like everywhere else).
                conn.execute(
                    'ALTER TABLE playlist_batches ADD COLUMN user_id INTEGER '
                    'NOT NULL DEFAULT 0'
                )
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_playlist_batches_spotify
                ON playlist_batches (spotify_playlist_id, id DESC)
            """)

    def start_batch(
        self,
        spotify_playlist_id: str,
        playlist_name: str,
        playlist_url: str,
        expected_count: int,
        *,
        user_id: int = 0,
    ) -> int:
        sid = str(spotify_playlist_id or '').strip()
        name = str(playlist_name or '').strip() or sid
        url = str(playlist_url or '').strip()
        expected = max(int(expected_count), 0)
        if not sid or not url:
            raise ValueError(
                'spotify_playlist_id and playlist_url are required'
            )
        with self._connect() as conn:
            return insert_returning_id(
                conn,
                """INSERT INTO playlist_batches
                   (spotify_playlist_id, playlist_name, playlist_url,
                    expected_count, started_at, status, user_id)
                   VALUES (?, ?, ?, ?, ?, 'in_progress', ?)""",
                (sid, name, url, expected, _now_iso(), int(user_id or 0)),
            )

    def update_batch_name(self, batch_id: int, playlist_name: str) -> None:
        name = str(playlist_name or '').strip()
        if not name:
            return
        with self._connect() as conn:
            conn.execute(
                """UPDATE playlist_batches SET playlist_name = ?
                   WHERE id = ?""",
                (name, int(batch_id)),
            )

    def finish_batch(
        self,
        batch_id: int,
        succeeded_count: int,
        failed_count: int,
        *,
        status: str,
    ) -> None:
        st = str(status or '').strip().lower()
        if st not in _BATCH_STATUSES:
            raise ValueError(f'invalid batch status: {status!r}')
        with self._connect() as conn:
            conn.execute(
                """UPDATE playlist_batches SET
                   succeeded_count = ?,
                   failed_count = ?,
                   status = ?,
                   finished_at = ?
                   WHERE id = ?""",
                (
                    max(int(succeeded_count), 0),
                    max(int(failed_count), 0),
                    st,
                    _now_iso(),
                    int(batch_id),
                ),
            )

    def mark_complete(self, batch_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """UPDATE playlist_batches SET
                   status = 'complete',
                   finished_at = COALESCE(finished_at, ?)
                   WHERE id = ?""",
                (_now_iso(), int(batch_id)),
            )

    @staticmethod
    def _latest_ids_clause(statuses: Optional[set[str]]) -> str:
        if statuses:
            marks = ','.join('?' * len(statuses))
            return (
                'SELECT spotify_playlist_id, MAX(id) AS max_id '
                'FROM playlist_batches '
                f'WHERE status IN ({marks}) GROUP BY spotify_playlist_id'
            )
        return (
            'SELECT spotify_playlist_id, MAX(id) AS max_id '
            'FROM playlist_batches GROUP BY spotify_playlist_id'
        )

    def _latest_batches(
        self, statuses: Optional[set[str]], user_id: Optional[int]
    ) -> list[dict[str, Any]]:
        clause = self._latest_ids_clause(statuses)
        args: list[Any] = list(statuses) if statuses else []
        owner = ''
        if user_id is not None:
            owner = 'AND b.user_id = ?'
            args.append(user_id)
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT b.* FROM playlist_batches b INNER JOIN ('
                + clause
                + f') latest ON b.id = latest.max_id WHERE 1 = 1 {owner} '
                'ORDER BY b.started_at DESC',
                args,
            ).fetchall()
        # Only Spotify playlists are tracked: rows an older version made
        # from a YouTube Music watch's channel id are left out.
        return [
            _row_to_dict(row)
            for row in rows
            if is_spotify_id(row['spotify_playlist_id'])
        ]

    def list_open_batches(
        self, user_id: Optional[int] = None
    ) -> list[dict[str, Any]]:
        """Latest open batch row per Spotify playlist id.

        With *user_id*: only theirs. Without it: everything (admins and
        internal flows).
        """

        return self._latest_batches({'in_progress', 'incomplete'}, user_id)

    def list_latest_batches(
        self, user_id: Optional[int] = None
    ) -> list[dict[str, Any]]:
        """Latest batch row per Spotify playlist id (any status)."""

        return self._latest_batches(None, user_id)

    def get_batch(self, batch_id: int) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                'SELECT * FROM playlist_batches WHERE id = ?',
                (int(batch_id),),
            ).fetchone()
        if row is None:
            return None
        return _row_to_dict(row)

    def reassign_legacy(self, user_id: int) -> int:
        """Give pre-feature batches (``user_id`` ``0``) to *user_id*.

        Runs once on the first start with ownership; later system rows
        keep ``0`` (admins-only), so this must not run again.
        """

        if not user_id:
            return 0
        with self._connect() as conn:
            cur = conn.execute(
                'UPDATE playlist_batches SET user_id = ? WHERE user_id = 0',
                (int(user_id),),
            )
            return cur.rowcount

    def drop_foreign_batches(self) -> int:
        """Delete the rows whose id is not a Spotify playlist's.

        Older versions registered every catalog playlist with a source
        id as a Spotify batch, YouTube Music artist watches (``UC...``
        channel ids) included: the Library listed them as empty
        "0 of 1" playlists linking to a Spotify page that does not
        exist. Returns how many rows went.
        """

        with self._connect() as conn:
            ids = [
                str(row['spotify_playlist_id'])
                for row in conn.execute(
                    'SELECT DISTINCT spotify_playlist_id FROM playlist_batches'
                ).fetchall()
            ]
        removed = 0
        for sid in ids:
            if is_spotify_id(sid):
                continue
            with self._connect() as conn:
                cur = conn.execute(
                    'DELETE FROM playlist_batches WHERE spotify_playlist_id '
                    '= ?',
                    (sid,),
                )
            removed += int(cur.rowcount or 0)
        return removed

    def delete_for_spotify_playlist(
        self, spotify_playlist_id: str, user_id: Optional[int] = None
    ) -> int:
        """Drop batch rows for a playlist (only *user_id*'s when given)."""

        sid = str(spotify_playlist_id or '').strip()
        if not sid:
            return 0
        with self._connect() as conn:
            if user_id is None:
                cur = conn.execute(
                    'DELETE FROM playlist_batches WHERE spotify_playlist_id '
                    '= ?',
                    (sid,),
                )
            else:
                cur = conn.execute(
                    'DELETE FROM playlist_batches WHERE spotify_playlist_id '
                    '= ? AND user_id = ?',
                    (sid, int(user_id)),
                )
        return int(cur.rowcount or 0)


def ensure_batch_records(
    store: PlaylistBatchStore,
    playlists: list[dict[str, Any]],
) -> int:
    """Register batch rows for known Spotify playlists not yet tracked.

    Rows an older version made for other sources go first (see
    :meth:`PlaylistBatchStore.drop_foreign_batches`), and an id that is
    not a Spotify playlist's is never registered.
    """

    dropped = store.drop_foreign_batches()
    if dropped:
        logger.info(
            'Playlist batches: removed {} row(s) of non-Spotify sources',
            dropped,
        )
    existing = {b['spotify_playlist_id'] for b in store.list_latest_batches()}
    created = 0
    for row in playlists:
        sid = str(row.get('spotify_id') or '').strip()
        if not is_spotify_id(sid) or sid in existing:
            continue
        name = str(row.get('name') or sid).strip() or sid
        url = str(row.get('url') or f'https://open.spotify.com/playlist/{sid}')
        expected = int(row.get('track_count') or row.get('expected') or 0)
        if expected <= 0:
            expected = 1
        batch_id = store.start_batch(sid, name, url, expected)
        store.finish_batch(batch_id, 0, 0, status='incomplete')
        existing.add(sid)
        created += 1
    return created


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {
        'id': int(row['id']),
        'spotify_playlist_id': str(row['spotify_playlist_id']),
        'playlist_name': str(row['playlist_name']),
        'playlist_url': str(row['playlist_url']),
        'expected_count': int(row['expected_count']),
        'started_at': str(row['started_at']),
        'finished_at': row['finished_at'],
        'status': str(row['status']),
        'succeeded_count': int(row['succeeded_count']),
        'failed_count': int(row['failed_count']),
    }


def _existing_content_key(
    filename: str, download_dir: Path, slskd_dir: Optional[Path]
) -> str:
    """The ownership key of an on-disk file (``''`` when it moved on)."""

    try:
        full = locate_library_file(filename, download_dir, slskd_dir)
        if full is None:
            return ''
        return file_content_key(full) or ''
    except Exception:
        return ''


def _norm_stored(name: str) -> str:
    return str(name or '').strip().replace('\\', '/')


def _case_folded(stem: str) -> str:
    """*stem* in casefold: ``Linkin Park/Meteora/Numb`` and ``LINKIN
    PARK/meteora/NUMB`` give the same key, as the downloader reuses a
    folder or file whose name differs only in case
    (``match_folder_case``)."""

    return _norm_stored(stem).casefold()


@dataclass(frozen=True)
class LibrarySnapshot:
    """The library as already known in memory, for checking thousands of
    playlist tracks without asking the disk (or a NAS) about each one.

    *track_files* is the track index (``{spotify_id: filename}``),
    *stored* the playable library paths from the listing snapshot.
    """

    track_files: dict[str, str]
    stored: frozenset[str]
    by_stem: dict[str, str]
    by_folded_stem: dict[str, str] = field(default_factory=dict)

    @classmethod
    def build(
        cls, track_files: dict[str, str], stored_paths: Collection[str]
    ) -> LibrarySnapshot:
        stored = frozenset(_norm_stored(p) for p in stored_paths if p)
        by_stem: dict[str, str] = {}
        by_folded_stem: dict[str, str] = {}
        for path in sorted(stored):
            stem, dot, ext = path.rpartition('.')
            if dot and ext.lower() in _AUDIO_EXTENSIONS:
                by_stem.setdefault(stem, path)
                by_folded_stem.setdefault(_case_folded(stem), path)
        return cls(
            track_files={
                tid: _norm_stored(name) for tid, name in track_files.items()
            },
            stored=stored,
            by_stem=by_stem,
            by_folded_stem=by_folded_stem,
        )

    def has(self, filename: str) -> bool:
        return _norm_stored(filename) in self.stored

    def file_for_stem(
        self, stem: str, *, any_case: bool = False
    ) -> Optional[str]:
        """The audio file at *stem* (a library path without extension).
        With *any_case*, also one whose folders or file name differ from
        *stem*'s only in case - where a download with
        ``match_folder_case`` on finds it."""

        found = self.by_stem.get(_norm_stored(stem))
        if found is None and any_case:
            found = self.by_folded_stem.get(_case_folded(stem))
        return found


def _file_on_disk(
    track: dict[str, Any],
    *,
    downloader: Any,
    track_index: Any,
    subdir: Optional[str],
    catalog_filenames: Optional[dict[str, str]],
    extra_dirs: Optional[Sequence[Path]] = None,
) -> Optional[str]:
    """The library file holding *track*, checked on disk - only one in
    the account's own folder when *track* names one (issue #695)."""

    own = user_folders.song_folder(track)
    hit = resolve_existing_download(
        downloader,
        track,
        subdir=subdir,
        # The index knows one copy, maybe someone else's.
        track_index=None if own else track_index,
        extra_dirs=extra_dirs,
    )
    if hit:
        return hit[0]
    tid = normalize_spotify_track_id(track)
    if tid and catalog_filenames:
        candidate = str(catalog_filenames.get(tid) or '').strip()
        if own and not user_folders.in_folder(candidate, own):
            return None
        if candidate and locate_library_file(
            candidate,
            Path(downloader.download_dir),
            slskd_dir_from_downloader(downloader),
            extra_dirs,
        ):
            return candidate
    return None


def _file_in_snapshot(
    track: dict[str, Any],
    snapshot: LibrarySnapshot,
    *,
    downloader: Any,
    subdir: Optional[str],
    catalog_filenames: Optional[dict[str, str]],
) -> Optional[str]:
    """The library file holding *track*, by the same rules as
    :func:`_file_on_disk` (index, expected name, catalog), in memory."""

    tid = normalize_spotify_track_id(track)
    own = user_folders.song_folder(track)
    canonical = snapshot.track_files.get(tid) if tid else None
    if own and not user_folders.in_folder(canonical, own):
        canonical = None
    if canonical and snapshot.has(canonical):
        return canonical
    found = snapshot.file_for_stem(
        downloader.expected_stem_for(track, subdir=subdir),
        any_case=bool(getattr(downloader, 'match_folder_case', True)),
    )
    if found:
        return found
    if tid and catalog_filenames:
        candidate = str(catalog_filenames.get(tid) or '').strip()
        if own and not user_folders.in_folder(candidate, own):
            return None
        if candidate and snapshot.has(candidate):
            return candidate
    return None


def split_tracks_by_library(
    tracks: list[dict[str, Any]],
    *,
    downloader: Any,
    track_index: Any,
    subdir: Optional[str] = None,
    catalog_filenames: Optional[dict[str, str]] = None,
    owned_keys: Optional[Collection[str]] = None,
    snapshot: Optional[LibrarySnapshot] = None,
    folder: Optional[str] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> tuple[int, list[dict[str, Any]]]:
    """Return ``(downloaded_count, missing_tracks)`` for *tracks*.

    With *owned_keys*: on-disk files nobody listed owns count as
    missing, so queuing them grants ownership through the usual dedup
    hit instead of skipping them silently.

    With *snapshot*: tracks are matched against it instead of the disk
    - no file system access and no track index writes, for summaries
    that check every tracked playlist at once. It may lag the disk by a
    listing refresh; callers that act on the result check the disk.

    With *folder* (the account's own, issue #695): only files in it
    count - a copy in someone else's folder is still missing for them.

    With *extra_dirs* (the Existing music folders): songs linked from
    them count, for everyone - nobody owns those files.
    """

    download_dir = Path(downloader.download_dir)
    slskd_dir = slskd_dir_from_downloader(downloader)
    owned = set(owned_keys) if owned_keys is not None else None
    downloaded = 0
    missing: list[dict[str, Any]] = []
    for track in tracks:
        if not track.get('song_id') and not normalize_spotify_track_id(track):
            continue
        checked = user_folders.with_folder(track, folder)
        if snapshot is not None:
            filename = _file_in_snapshot(
                checked,
                snapshot,
                downloader=downloader,
                subdir=subdir,
                catalog_filenames=catalog_filenames,
            )
        else:
            filename = _file_on_disk(
                checked,
                downloader=downloader,
                track_index=track_index,
                subdir=subdir,
                catalog_filenames=catalog_filenames,
                extra_dirs=extra_dirs,
            )
        if (
            filename is not None
            and owned is not None
            and extra_library_relative(filename) is None
        ):
            key = _existing_content_key(filename, download_dir, slskd_dir)
            if not key or key not in owned:
                filename = None
        if filename is not None:
            downloaded += 1
        else:
            missing.append(track)
    return downloaded, missing


def active_queue_count_for_playlist(
    spotify_playlist_id: str,
    download_jobs: dict[str, dict[str, Any]],
    user_id: Optional[int] = None,
) -> int:
    """Count in-flight queue jobs tied to a Spotify playlist id.

    With *user_id*: only the jobs they are waiting on (a shared job
    counts for every waiter).
    """

    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        return 0
    needle = f'/playlist/{sid}'
    count = 0
    for job in download_jobs.values():
        status = str(job.get('status') or '')
        if status in {'done', 'error'}:
            continue
        if user_id is not None:
            users = job.get('user_ids')
            if isinstance(users, set):
                if user_id not in users:
                    continue
            elif int(job.get('user_id') or 0) != user_id:
                continue
        song = job.get('song') or {}
        pl_url = str(song.get('downtify_playlist_url') or '')
        if needle in pl_url:
            count += 1
    return count
