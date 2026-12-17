"""What became of each file that came from YouTube.

"Upgrade YouTube downloads" swaps such files for real slskd copies. This
table is its memory: one row per library file with the outcome, so a
restart resumes where it stopped and songs that were upgraded, judged
fine or can't be found aren't tried again and again.

Statuses (:data:`STATUSES`): ``waiting`` (to do), ``upgraded``,
``failed`` (``reason`` says why; the file stays as its YouTube copy and
is only tried again when a person presses Try again, :meth:`mark_retry`),
``fine`` (the file is good as it is) and ``missing`` (the file is gone).
Sources: the file came from ``youtube-music`` or ``youtube``, or was
found by quality analysis (``analysed``).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database

#: Every status a file can have.
STATUSES = ('waiting', 'upgraded', 'failed', 'fine', 'missing')
#: Reasons trying again can't fix, so "Try again all" skips them.
NO_RETRY_REASONS = ('no_tags', 'not_better')
#: Reasons that mean "no acceptable slskd copy" (a verdict on what slskd
#: offered, under the rules of the day). Only these keep the ``settings``
#: the file was judged by; a failed search or transfer says nothing about
#: the copies.
NO_COPY_REASONS = (
    'no_results',
    'no_match',
    'weak_match',
    'low_confidence',
    'quality_filtered',
    'not_better',
    'copy_is_transcode',
    'tag_mismatch',
    'length_mismatch',
    'unreadable',
)

_COLUMNS = (
    'file, content_key, source, status, reason, detail, real_kbps, '
    'tried_at, new_file, settings'
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class RecheckFilter:
    """Which "no acceptable slskd copy" songs a Recheck tries.

    *before*: only songs last tried before this UTC instant, written as
    :func:`_now` writes ``tried_at`` (so the text compares as the time
    does). A song tried by the recheck gets a fresh date and drops out,
    so a stopped or restarted recheck carries on with the songs left.
    *differs_from*: only songs judged by remembered rules (see
    :mod:`downtify.upgrade.copy_rules`) other than these; songs with no
    remembered rules are left out then."""

    before: str
    differs_from: Optional[str] = None


def _row(raw: Any) -> dict[str, Any]:
    return dict(raw)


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
        # On PostgreSQL migrations 0010 and 0016 made them.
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
                    new_file TEXT NOT NULL DEFAULT '',
                    settings TEXT NOT NULL DEFAULT ''
                )
            """)
            columns = {
                r['name']
                for r in conn.execute(
                    'PRAGMA table_info(youtube_upgrade_files)'
                )
            }
            if 'settings' not in columns:
                # A table from before the rules were remembered.
                conn.execute(
                    'ALTER TABLE youtube_upgrade_files ADD COLUMN '
                    "settings TEXT NOT NULL DEFAULT ''"
                )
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
                    'SELECT status FROM youtube_upgrade_files WHERE file = ?',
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
                    conn.execute(
                        'UPDATE youtube_upgrade_files SET content_key = ?, '
                        'source = ?, real_kbps = ?, status = ?, reason = ?, '
                        "detail = ?, new_file = '', settings = '' "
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

    def next_waiting(
        self, exclude: Iterable[str] = ()
    ) -> Optional[dict[str, Any]]:
        """The next ``waiting`` file (a failed one waits again only after
        :meth:`mark_retry`). Files that came from YouTube go before
        analysed ones. *exclude*: files being worked on already (several
        at once with "Slots for maintenance")."""

        skip = sorted(set(exclude))
        not_in = (
            f' AND file NOT IN ({", ".join("?" for _ in skip)})'
            if skip
            else ''
        )
        with self.db.connect() as conn:
            raw = conn.execute(
                f'SELECT {_COLUMNS} FROM youtube_upgrade_files '
                f"WHERE status = 'waiting'{not_in} "
                "ORDER BY CASE WHEN source = 'analysed' THEN 1 ELSE 0 END, "
                'file LIMIT 1',
                skip,
            ).fetchone()
        return _row(raw) if raw is not None else None

    def _recheck_where(self, flt: RecheckFilter) -> tuple[str, list[Any]]:
        """The ``WHERE`` of :meth:`next_recheck` and :meth:`count_recheck`
        and its parameters."""

        reasons = ', '.join('?' for _ in NO_COPY_REASONS)
        # ``tried_at`` is ISO text: compared byte by byte, not by the
        # PostgreSQL collation's rules.
        collate = ' COLLATE "C"' if self.db.dialect is Dialect.POSTGRES else ''
        where = (
            f"status = 'failed' AND reason IN ({reasons}) "
            f'AND tried_at{collate} < ?'
        )
        params: list[Any] = [*NO_COPY_REASONS, flt.before]
        if flt.differs_from is not None:
            where += " AND settings <> '' AND settings <> ?"
            params.append(flt.differs_from)
        return where, params

    def next_recheck(
        self, flt: RecheckFilter, exclude: Iterable[str] = ()
    ) -> Optional[dict[str, Any]]:
        """The next song a Recheck with *flt* tries: ``failed`` with no
        acceptable slskd copy (:data:`NO_COPY_REASONS`), as *flt* picks;
        in the order of :meth:`next_waiting`. *exclude*: files being
        worked on already."""

        where, params = self._recheck_where(flt)
        skip = sorted(set(exclude))
        if skip:
            where += f' AND file NOT IN ({", ".join("?" for _ in skip)})'
            params.extend(skip)
        with self.db.connect() as conn:
            raw = conn.execute(
                f'SELECT {_COLUMNS} FROM youtube_upgrade_files '
                f'WHERE {where} '
                "ORDER BY CASE WHEN source = 'analysed' THEN 1 ELSE 0 END, "
                'file LIMIT 1',
                params,
            ).fetchone()
        return _row(raw) if raw is not None else None

    def count_recheck(self, flt: RecheckFilter) -> int:
        """How many songs a Recheck with *flt* would try (still)."""

        where, params = self._recheck_where(flt)
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM youtube_upgrade_files '
                f'WHERE {where}',
                params,
            ).fetchone()
        return int(row['n'] or 0)

    def no_copy_counts(self, current: str) -> dict[str, int]:
        """The songs with no acceptable slskd copy: ``total``, how many
        were judged by rules other than *current* (``different``) and how
        many have no remembered rules (``unknown``: tried before the
        rules were remembered)."""

        reasons = ', '.join('?' for _ in NO_COPY_REASONS)
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS total, '
                "COALESCE(SUM(CASE WHEN settings = '' THEN 1 ELSE 0 END), 0) "
                'AS unknown, '
                "COALESCE(SUM(CASE WHEN settings <> '' AND settings <> ? "
                'THEN 1 ELSE 0 END), 0) AS different '
                'FROM youtube_upgrade_files '
                f"WHERE status = 'failed' AND reason IN ({reasons})",
                (current, *NO_COPY_REASONS),
            ).fetchone()
        return {
            'total': int(row['total'] or 0),
            'different': int(row['different'] or 0),
            'unknown': int(row['unknown'] or 0),
        }

    def finish(
        self,
        file: str,
        status: str,
        reason: str = '',
        detail: str = '',
        new_file: str = '',
        settings: str = '',
    ) -> int:
        """Record *file*'s outcome; how many rows were updated (0 when
        the file isn't known). *settings* (see
        :mod:`downtify.upgrade.copy_rules`) is always written, so any
        outcome without it clears what an earlier try left."""

        with self.db.connect() as conn:
            return conn.execute(
                'UPDATE youtube_upgrade_files SET status = ?, reason = ?, '
                'detail = ?, new_file = ?, settings = ?, tried_at = ? '
                'WHERE file = ?',
                (
                    status,
                    str(reason or '')[:60],
                    str(detail or '')[:300],
                    str(new_file or ''),
                    str(settings or ''),
                    _now(),
                    file,
                ),
            ).rowcount

    def counts(self) -> dict[str, int]:
        """How many files have each status (only :data:`STATUSES`)."""

        with self.db.connect() as conn:
            return {
                r['status']: r['n']
                for r in conn.execute(
                    'SELECT status, COUNT(*) AS n FROM youtube_upgrade_files '
                    'GROUP BY status'
                )
                if r['status'] in STATUSES
            }

    def count_no_copy(self) -> int:
        """How many songs had no acceptable slskd copy (``failed`` for one
        of :data:`NO_COPY_REASONS`): what the section header counts. A
        failed search or download is left out, as Recheck leaves it."""

        reasons = ', '.join('?' for _ in NO_COPY_REASONS)
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM youtube_upgrade_files '
                f"WHERE status = 'failed' AND reason IN ({reasons})",
                NO_COPY_REASONS,
            ).fetchone()
        return int(row['n'] or 0)

    def count(self, status: str) -> int:
        """How many files have *status* (one indexed count)."""

        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM youtube_upgrade_files '
                'WHERE status = ?',
                (status,),
            ).fetchone()
        return int(row['n'] or 0)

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

    def rows(
        self, status: str, limit: int = 200, reason: Optional[str] = None
    ) -> list[dict[str, Any]]:
        """Files with *status* (and *reason*, when given), by name;
        ``upgraded`` ones newest first (the page's "Recently upgraded")."""

        order = 'tried_at DESC, file' if status == 'upgraded' else 'file'
        where = 'status = ?'
        params: list[Any] = [status]
        if reason is not None:
            where += ' AND reason = ?'
            params.append(reason)
        params.append(int(limit))
        with self.db.connect() as conn:
            return [
                _row(r)
                for r in conn.execute(
                    f'SELECT {_COLUMNS} FROM youtube_upgrade_files '
                    f'WHERE {where} ORDER BY {order} LIMIT ?',
                    params,
                )
            ]

    def mark_retry(self, reasons: Optional[list[str]] = None) -> int:
        """A person pressed Try again: failed files wait again (and are
        taken by the next run, nightly too). Those failed for ``reasons``,
        or with no list every one except the reasons trying again can't
        fix (:data:`NO_RETRY_REASONS`). How many."""

        again = (
            "UPDATE youtube_upgrade_files SET status = 'waiting', "
            "reason = '', detail = '', settings = '' "
            "WHERE status = 'failed' AND reason "
        )
        with self.db.connect() as conn:
            if reasons is None:
                skip = ', '.join('?' for _ in NO_RETRY_REASONS)
                return conn.execute(
                    f'{again}NOT IN ({skip})', NO_RETRY_REASONS
                ).rowcount
            if not reasons:
                return 0
            marks = ', '.join('?' for _ in reasons)
            return conn.execute(
                f'{again}IN ({marks})', tuple(reasons)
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
                'SELECT status, tried_at FROM youtube_upgrade_files '
                'WHERE file = ?',
                (old_file,),
            ).fetchone()
            if source is None:
                return
            target = conn.execute(
                'SELECT status, tried_at FROM youtube_upgrade_files '
                'WHERE file = ?',
                (new_file,),
            ).fetchone()
            if target is not None and not _better(source, target):
                conn.execute(
                    'DELETE FROM youtube_upgrade_files WHERE file = ?',
                    (old_file,),
                )
                return
            if target is not None:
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
