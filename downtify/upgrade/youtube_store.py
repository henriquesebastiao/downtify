"""What became of each file that came from YouTube.

"Upgrade YouTube downloads" swaps such files for real slskd copies. This
table is its memory: one row per library file with the outcome, so a
restart resumes where it stopped and songs that were upgraded, judged
fine or can't be found aren't tried again and again.

Statuses: ``waiting`` (to do), ``upgraded``, ``failed`` (``reason`` says
why; it comes back only after :meth:`mark_retry`), ``review`` (a person
decides, ``review`` holds the candidates as JSON), ``fine`` (the file is
good as it is) and ``missing`` (the file is gone). Sources: the file came
from ``youtube-music`` or ``youtube``, or was found by quality analysis
(``analysed``).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from downtify.core import paths
from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database

#: Reasons a settings change can't fix, so "retry" skips them by default
#: (``rejected``: a person turned the copy down in review).
NO_RETRY_REASONS = ('no_tags', 'not_better', 'rejected')

_COLUMNS = (
    'file, content_key, source, status, reason, detail, real_kbps, '
    'tried_at, retry, new_file, review'
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row(raw: Any) -> dict[str, Any]:
    row = dict(raw)
    text = row.get('review')
    try:
        row['review'] = json.loads(text) if text else None
    except ValueError:
        row['review'] = None
    return row


def staging_dir() -> Path:
    """Where a copy kept for review waits: outside every library folder,
    so it never shows up as a duplicate song while a person decides."""

    return paths.DATABASE_DIR / 'youtube-upgrade' / 'staging'


def is_staged(path: Path) -> bool:
    try:
        root = staging_dir().resolve()
        return (
            not path.is_symlink()
            and path.resolve().is_relative_to(root)
            and path.resolve() != root
        )
    except OSError:
        return False


def drop_staged(path: Path) -> bool:
    """Delete a copy kept for review, only when it is in the staging
    folder (never a library file). Whether it was deleted."""

    if not is_staged(path):
        return False
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        logger.warning('YouTube upgrade: kept copy {} not deleted', path.name)
        return False
    return True


def _kept_path(review: Any) -> str:
    if isinstance(review, str):
        try:
            review = json.loads(review)
        except ValueError:
            return ''
    if not isinstance(review, dict):
        return ''
    return str(review.get('downloaded_path') or '')


def _drop_replaced_copy(old_review: Any, new_review: Any = None) -> None:
    """A review row is overwritten or dropped: the copy it kept goes
    (only from the staging folder), unless the new review keeps it."""

    kept = _kept_path(old_review)
    if kept and kept != _kept_path(new_review):
        drop_staged(Path(kept))


def _better(one: Any, other: Any) -> bool:
    """Whether row *one* is the outcome to keep over *other*:
    ``upgraded`` wins, then the one tried last."""

    def rank(row: Any) -> tuple[int, str]:
        return (int(row['status'] == 'upgraded'), str(row['tried_at'] or ''))

    return rank(one) > rank(other)


class YoutubeUpgradeStore:
    """The ``youtube_upgrade_files`` and ``youtube_upgrade_state`` tables
    of ``downtify_library.db``."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        if self.db.dialect is Dialect.SQLITE:
            self._init_db()

    def _init_db(self) -> None:
        # On PostgreSQL migration 0010 created them.
        with self.db.connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS youtube_upgrade_files (
                    file TEXT PRIMARY KEY,
                    content_key TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'youtube',
                    status TEXT NOT NULL DEFAULT 'waiting',
                    reason TEXT NOT NULL DEFAULT '',
                    detail TEXT NOT NULL DEFAULT '',
                    real_kbps INTEGER,
                    tried_at TEXT,
                    retry INTEGER NOT NULL DEFAULT 0,
                    new_file TEXT NOT NULL DEFAULT '',
                    review TEXT
                )
            """)
            conn.execute(
                'CREATE INDEX IF NOT EXISTS idx_youtube_upgrade_status '
                'ON youtube_upgrade_files (status)'
            )
            conn.execute("""
                CREATE TABLE IF NOT EXISTS youtube_upgrade_state (
                    id INTEGER PRIMARY KEY,
                    running INTEGER NOT NULL DEFAULT 0,
                    nightly INTEGER NOT NULL DEFAULT 0,
                    user_id INTEGER,
                    started_at TEXT
                )
            """)

    # --- files --------------------------------------------------------

    def upsert_found(self, rows: list[dict[str, Any]]) -> int:
        """Add the files not known yet (``waiting``, or the row's own
        ``status``); return how many were new. A known file keeps its
        outcome; only a still-waiting one refreshes its key and source,
        and a ``missing`` one that is found again starts over (``waiting``
        or the row's own ``status``)."""

        added = 0
        with self.db.connect() as conn:
            for item in rows:
                file = str(item['file'])
                key = str(item.get('content_key') or '')
                source = str(item.get('source') or 'youtube')
                kbps = item.get('real_kbps')
                known = conn.execute(
                    'SELECT status, review FROM youtube_upgrade_files '
                    'WHERE file = ?',
                    (file,),
                ).fetchone()
                if known is None:
                    conn.execute(
                        'INSERT INTO youtube_upgrade_files '
                        '(file, content_key, source, status, reason, '
                        'detail, real_kbps) VALUES (?, ?, ?, ?, ?, ?, ?)',
                        (
                            file,
                            key,
                            source,
                            str(item.get('status') or 'waiting'),
                            str(item.get('reason') or ''),
                            str(item.get('detail') or '')[:300],
                            kbps,
                        ),
                    )
                    added += 1
                elif known['status'] == 'missing':
                    _drop_replaced_copy(known['review'])
                    conn.execute(
                        'UPDATE youtube_upgrade_files SET content_key = ?, '
                        'source = ?, real_kbps = ?, status = ?, reason = ?, '
                        "detail = ?, retry = 0, new_file = '', review = NULL "
                        'WHERE file = ?',
                        (
                            key,
                            source,
                            kbps,
                            str(item.get('status') or 'waiting'),
                            str(item.get('reason') or ''),
                            str(item.get('detail') or '')[:300],
                            file,
                        ),
                    )
                elif known['status'] == 'waiting':
                    conn.execute(
                        'UPDATE youtube_upgrade_files SET content_key = ?, '
                        'source = ?, real_kbps = ? WHERE file = ?',
                        (key, source, kbps, file),
                    )
        return added

    def next_waiting(self) -> Optional[dict[str, Any]]:
        """The next file to work on: waiting, or failed and marked for a
        retry. Files that came from YouTube go before analysed ones."""

        with self.db.connect() as conn:
            raw = conn.execute(
                f'SELECT {_COLUMNS} FROM youtube_upgrade_files '
                "WHERE status = 'waiting' "
                "OR (status = 'failed' AND retry = 1) "
                "ORDER BY CASE WHEN source = 'analysed' THEN 1 ELSE 0 END, "
                'file LIMIT 1'
            ).fetchone()
        return _row(raw) if raw is not None else None

    def finish(
        self,
        file: str,
        status: str,
        reason: str = '',
        detail: str = '',
        new_file: str = '',
        review: Any = None,
    ) -> int:
        """Record *file*'s outcome; how many rows were updated (0 when
        the file isn't known). A copy the row kept for review that the
        new outcome doesn't keep is deleted from the staging folder."""

        with self.db.connect() as conn:
            before = conn.execute(
                'SELECT review FROM youtube_upgrade_files WHERE file = ?',
                (file,),
            ).fetchone()
            if before is not None:
                _drop_replaced_copy(before['review'], review)
            return conn.execute(
                'UPDATE youtube_upgrade_files SET status = ?, reason = ?, '
                'detail = ?, new_file = ?, review = ?, tried_at = ?, '
                'retry = 0 WHERE file = ?',
                (
                    status,
                    str(reason or '')[:60],
                    str(detail or '')[:300],
                    str(new_file or ''),
                    json.dumps(review) if review is not None else None,
                    _now(),
                    file,
                ),
            ).rowcount

    def counts(self) -> dict[str, int]:
        with self.db.connect() as conn:
            return {
                r['status']: r['n']
                for r in conn.execute(
                    'SELECT status, COUNT(*) AS n FROM youtube_upgrade_files '
                    'GROUP BY status'
                )
            }

    def reasons(self) -> list[dict[str, Any]]:
        """Why files failed, most frequent first."""

        with self.db.connect() as conn:
            return [
                {'reason': r['reason'], 'count': r['n']}
                for r in conn.execute(
                    'SELECT reason, COUNT(*) AS n FROM youtube_upgrade_files '
                    "WHERE status = 'failed' GROUP BY reason "
                    'ORDER BY n DESC, reason'
                )
            ]

    def get(self, file: str) -> Optional[dict[str, Any]]:
        """One file's row, ``None`` when it isn't known."""

        with self.db.connect() as conn:
            raw = conn.execute(
                f'SELECT {_COLUMNS} FROM youtube_upgrade_files WHERE file = ?',
                (file,),
            ).fetchone()
        return _row(raw) if raw is not None else None

    def rows(self, status: str, limit: int = 200) -> list[dict[str, Any]]:
        """Files with *status*, by name; ``upgraded`` ones newest first
        (the page's "Recently upgraded")."""

        order = 'tried_at DESC, file' if status == 'upgraded' else 'file'
        with self.db.connect() as conn:
            return [
                _row(r)
                for r in conn.execute(
                    f'SELECT {_COLUMNS} FROM youtube_upgrade_files '
                    f'WHERE status = ? ORDER BY {order} LIMIT ?',
                    (status, int(limit)),
                )
            ]

    def mark_retry(self, reasons: Optional[list[str]] = None) -> int:
        """Let failed files be tried again: those failed for ``reasons``,
        or with no list every one except the reasons a settings change
        can't fix (:data:`NO_RETRY_REASONS`)."""

        with self.db.connect() as conn:
            if reasons is None:
                skip = ', '.join('?' for _ in NO_RETRY_REASONS)
                return conn.execute(
                    'UPDATE youtube_upgrade_files SET retry = 1 '
                    f"WHERE status = 'failed' AND reason NOT IN ({skip})",
                    NO_RETRY_REASONS,
                ).rowcount
            if not reasons:
                return 0
            marks = ', '.join('?' for _ in reasons)
            return conn.execute(
                'UPDATE youtube_upgrade_files SET retry = 1 '
                f"WHERE status = 'failed' AND reason IN ({marks})",
                tuple(reasons),
            ).rowcount

    def analysed_keys(self) -> set[str]:
        """Content keys of the files quality analysis already judged."""

        with self.db.connect() as conn:
            return {
                r['content_key']
                for r in conn.execute(
                    'SELECT content_key FROM youtube_upgrade_files '
                    "WHERE source = 'analysed' AND content_key <> '' "
                    "AND status <> 'missing'"
                )
            }

    def upgraded_files(self) -> set[str]:
        with self.db.connect() as conn:
            return {
                r['file']
                for r in conn.execute(
                    'SELECT file FROM youtube_upgrade_files '
                    "WHERE status = 'upgraded'"
                )
            }

    def rename(self, old_file: str, new_file: str) -> None:
        """A library file was renamed or merged: its outcome moves along.
        If the new name already has a row, the better outcome stays:
        ``upgraded`` over anything else, then the one tried last."""

        if old_file == new_file:
            return
        with self.db.connect() as conn:
            source = conn.execute(
                'SELECT status, tried_at, review FROM youtube_upgrade_files '
                'WHERE file = ?',
                (old_file,),
            ).fetchone()
            if source is None:
                return
            target = conn.execute(
                'SELECT status, tried_at, review FROM youtube_upgrade_files '
                'WHERE file = ?',
                (new_file,),
            ).fetchone()
            if target is not None and not _better(source, target):
                _drop_replaced_copy(source['review'], target['review'])
                conn.execute(
                    'DELETE FROM youtube_upgrade_files WHERE file = ?',
                    (old_file,),
                )
                return
            if target is not None:
                _drop_replaced_copy(target['review'], source['review'])
                conn.execute(
                    'DELETE FROM youtube_upgrade_files WHERE file = ?',
                    (new_file,),
                )
            conn.execute(
                'UPDATE youtube_upgrade_files SET file = ? WHERE file = ?',
                (new_file, old_file),
            )

    def rekey(self, old_key: str, new_key: str, stored_path: str = '') -> int:
        """A file was rewritten (its content key changed) and maybe moved
        to *stored_path*: its row follows, as ``file_providers`` does.
        How many rows moved."""

        old = str(old_key or '').strip()
        new = str(new_key or '').strip()
        path = str(stored_path or '').strip().replace('\\', '/')
        if not old or not new or old == new:
            return 0
        with self.db.connect() as conn:
            files = [
                r['file']
                for r in conn.execute(
                    'SELECT file FROM youtube_upgrade_files '
                    'WHERE content_key = ?',
                    (old,),
                )
            ]
        for file in files:
            target = path or file
            self.rename(file, target)
            with self.db.connect() as conn:
                conn.execute(
                    'UPDATE youtube_upgrade_files SET content_key = ? '
                    'WHERE file = ? AND content_key = ?',
                    (new, target, old),
                )
        return len(files)

    # --- run state ----------------------------------------------------

    def get_state(self) -> dict[str, Any]:
        with self.db.connect() as conn:
            raw = conn.execute(
                'SELECT running, nightly, user_id, started_at '
                'FROM youtube_upgrade_state WHERE id = 1'
            ).fetchone()
        if raw is None:
            return {
                'running': 0,
                'nightly': 0,
                'user_id': None,
                'started_at': None,
            }
        return dict(raw)

    def set_state(self, **fields: Any) -> None:
        allowed = ('running', 'nightly', 'user_id', 'started_at')
        unknown = set(fields) - set(allowed)
        if unknown:
            raise ValueError(f'unknown state field: {sorted(unknown)}')
        state = self.get_state()
        state.update(fields)
        with self.db.connect() as conn:
            conn.execute('DELETE FROM youtube_upgrade_state WHERE id = 1')
            conn.execute(
                'INSERT INTO youtube_upgrade_state '
                '(id, running, nightly, user_id, started_at) '
                'VALUES (1, ?, ?, ?, ?)',
                (
                    int(state['running']),
                    int(state['nightly']),
                    state['user_id'],
                    state['started_at'],
                ),
            )
