"""What the Wrong songs checker knows about each YouTube download.

YouTube sometimes hands over the wrong audio for a song: the music video,
a remix, a live cut, or the clean edit with the swear words beeped out.
The checker (:mod:`downtify.upgrade.wrong_songs`) collects what it needs
to spot those - the video's own title and explicit flag, the length and
explicit flag the song really has - and the reasons it found. The admin
then listens and decides. This table is that memory, one row per library
file:

* ``suspect``: at least one reason; waits in "To review".
* ``fine``: checked, nothing found.
* ``correct``: the admin said the audio is right. Not asked again unless
  the file's audio changes (its :func:`audio_signature`).
* ``wrong``: the admin said it is wrong; waits in "To replace".
* ``replaced``: replaced with another copy that looks right.

A row follows its file when the file is rewritten or moved
(:meth:`WrongSongsStore.rekey`, :meth:`WrongSongsStore.rename`).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable, Optional

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database
from downtify.downloads.download_sources import same_audio

#: Every status a file can have.
STATUSES = ('suspect', 'fine', 'correct', 'wrong', 'replaced')
#: Decisions kept when the same audio is checked again.
DECIDED = ('correct', 'wrong')
#: Reasons, surest first: the order "To review" is sorted by.
REASONS = ('clean', 'other_recording', 'title_word', 'length', 'maybe_clean')
#: Which list each tab of the section shows.
TABS = {'review': 'suspect', 'replace': 'wrong', 'correct': 'correct'}

#: The facts the checks read, as stored (see the module docstring).
FACT_COLUMNS = (
    'content_key',
    'video_id',
    'plain_youtube',
    'video_title',
    'video_explicit',
    'file_seconds',
    'reference_seconds',
    'reference_explicit',
    'file_explicit',
    'title',
    'artist',
    'album',
)
_INTS = (
    'plain_youtube',
    'video_explicit',
    'reference_explicit',
    'file_explicit',
)
_FLOATS = ('file_seconds', 'reference_seconds')

DDL = """
    CREATE TABLE IF NOT EXISTS wrong_songs (
        file TEXT PRIMARY KEY,
        content_key TEXT NOT NULL DEFAULT '',
        video_id TEXT NOT NULL DEFAULT '',
        plain_youtube INTEGER NOT NULL DEFAULT 0,
        video_title TEXT NOT NULL DEFAULT '',
        video_explicit INTEGER NOT NULL DEFAULT -1,
        file_seconds REAL NOT NULL DEFAULT 0,
        reference_seconds REAL NOT NULL DEFAULT 0,
        reference_explicit INTEGER NOT NULL DEFAULT -1,
        file_explicit INTEGER NOT NULL DEFAULT -1,
        title TEXT NOT NULL DEFAULT '',
        artist TEXT NOT NULL DEFAULT '',
        album TEXT NOT NULL DEFAULT '',
        signature TEXT NOT NULL DEFAULT '',
        reasons TEXT NOT NULL DEFAULT '[]',
        notes TEXT NOT NULL DEFAULT '[]',
        acoustid TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'suspect',
        why TEXT NOT NULL DEFAULT '',
        checked_at REAL NOT NULL DEFAULT 0,
        decided_at REAL NOT NULL DEFAULT 0
    )
"""
INDEX = 'CREATE INDEX IF NOT EXISTS wrong_songs_status ON wrong_songs (status)'
INDEX_KEY = (
    'CREATE INDEX IF NOT EXISTS wrong_songs_content_key '
    'ON wrong_songs (content_key)'
)


def _key(file: str) -> str:
    return str(file or '').replace('\\', '/').strip('/')


def _loads(text: Any, default: Any) -> Any:
    try:
        return json.loads(text) if text else default
    except (TypeError, ValueError):
        return default


def _row(raw: Any) -> dict[str, Any]:
    row = dict(raw)
    row['reasons'] = list(_loads(row.get('reasons'), []))
    row['notes'] = list(_loads(row.get('notes'), []))
    row['signature'] = _loads(row.get('signature'), None)
    return row


def _sort_key(row: dict[str, Any]) -> tuple[int, float, str]:
    reasons = row['reasons']
    first = min(
        (REASONS.index(r) for r in reasons if r in REASONS),
        default=len(REASONS),
    )
    gap = 0.0
    if row['file_seconds'] and row['reference_seconds']:
        gap = abs(row['file_seconds'] - row['reference_seconds'])
    return (first, -gap, row['file'])


class WrongSongsStore:
    """The ``wrong_songs`` table of the library database."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        # On PostgreSQL migration 0018 made it.
        if self.db.dialect is Dialect.SQLITE:
            with self.db.connect() as conn:
                conn.execute(DDL)
                conn.execute(INDEX)
                conn.execute(INDEX_KEY)

    # -- facts and reasons ---------------------------------------------

    def upsert_facts(self, file: str, facts: dict[str, Any]) -> None:
        """Store what was learnt about *file*. A decision stays while the
        audio is the same; new audio (another signature) clears it."""

        file = _key(file)
        values: dict[str, Any] = {}
        for column in FACT_COLUMNS:
            if column not in facts:
                continue
            value = facts[column]
            if column in _INTS:
                value = int(value if value is not None else -1)
            elif column in _FLOATS:
                value = float(value or 0)
            else:
                value = str(value or '')
            values[column] = value
        signature = facts.get('signature')
        with self.db.connect() as conn:
            old = conn.execute(
                'SELECT status, signature FROM wrong_songs WHERE file = ?',
                (file,),
            ).fetchone()
            if old is None:
                columns = ['file', *values]
                params = [file, *values.values()]
                if signature:
                    columns.append('signature')
                    params.append(json.dumps(signature))
                marks = ', '.join('?' for _ in columns)
                conn.execute(
                    f'INSERT INTO wrong_songs ({", ".join(columns)}) '
                    f'VALUES ({marks})',
                    tuple(params),
                )
                return
            sets = dict(values)
            if signature:
                before = _loads(old['signature'], None)
                if before and not same_audio(before, signature):
                    # Other audio now: whatever was decided was about the
                    # old one.
                    sets.update(
                        status='suspect',
                        decided_at=0.0,
                        acoustid='',
                        notes='[]',
                        why='',
                    )
                sets['signature'] = json.dumps(signature)
            if not sets:
                return
            assigns = ', '.join(f'{column} = ?' for column in sets)
            conn.execute(
                f'UPDATE wrong_songs SET {assigns} WHERE file = ?',
                (*sets.values(), file),
            )

    def set_reasons(
        self,
        file: str,
        reasons: list[str],
        notes: Optional[list[str]] = None,
        *,
        checked: bool = True,
    ) -> Optional[str]:
        """Store the reasons found for *file*; returns its status:
        ``suspect`` with reasons, ``fine`` without, a decision unchanged.
        *checked* False: the check is not finished (it still needs a
        lookup), so the next check looks at the file again."""

        file = _key(file)
        with self.db.connect() as conn:
            old = conn.execute(
                'SELECT status, notes FROM wrong_songs WHERE file = ?',
                (file,),
            ).fetchone()
            if old is None:
                return None
            status = old['status']
            if status not in DECIDED:
                status = 'suspect' if reasons else 'fine'
            kept = notes if notes is not None else _loads(old['notes'], [])
            conn.execute(
                'UPDATE wrong_songs SET reasons = ?, notes = ?, status = ?, '
                'checked_at = ? WHERE file = ?',
                (
                    json.dumps(list(dict.fromkeys(reasons))),
                    json.dumps(list(dict.fromkeys(kept))),
                    status,
                    time.time() if checked else 0.0,
                    file,
                ),
            )
        return status

    def checked(self, file: str, signature: Optional[dict[str, Any]]) -> bool:
        """Whether *file* was checked with this very audio already."""

        row = self.get(file)
        if row is None or not row['checked_at']:
            return False
        if not signature or not row['signature']:
            return bool(row['checked_at'])
        return same_audio(row['signature'], signature)

    # -- decisions -----------------------------------------------------

    def decide(self, file: str, status: str) -> Optional[dict[str, Any]]:
        """``correct``, ``wrong``, or ``suspect`` (undo). The row, or
        ``None`` for a file the checker doesn't know."""

        if status not in {'correct', 'wrong', 'suspect'}:
            raise ValueError(f'Not a decision: {status}')
        file = _key(file)
        with self.db.connect() as conn:
            cursor = conn.execute(
                'UPDATE wrong_songs SET status = ?, decided_at = ?, why = '
                "'' WHERE file = ?",
                (status, time.time(), file),
            )
        if not cursor.rowcount:
            return None
        return self.get(file)

    def set_status(self, file: str, status: str) -> None:
        if status not in STATUSES:
            raise ValueError(f'Not a status: {status}')
        with self.db.connect() as conn:
            conn.execute(
                'UPDATE wrong_songs SET status = ? WHERE file = ?',
                (status, _key(file)),
            )

    def set_why(self, file: str, why: str) -> None:
        with self.db.connect() as conn:
            conn.execute(
                'UPDATE wrong_songs SET why = ? WHERE file = ?',
                (str(why or ''), _key(file)),
            )

    def set_acoustid(self, file: str, verdict: str) -> None:
        with self.db.connect() as conn:
            conn.execute(
                'UPDATE wrong_songs SET acoustid = ? WHERE file = ?',
                (str(verdict or ''), _key(file)),
            )

    # -- reading -------------------------------------------------------

    def get(self, file: str) -> Optional[dict[str, Any]]:
        with self.db.connect() as conn:
            raw = conn.execute(
                'SELECT * FROM wrong_songs WHERE file = ?', (_key(file),)
            ).fetchone()
        return _row(raw) if raw is not None else None

    def rows(self, status: str) -> list[dict[str, Any]]:
        """Every row with *status*, in the order its tab shows them."""

        with self.db.connect() as conn:
            raws = conn.execute(
                'SELECT * FROM wrong_songs WHERE status = ?', (status,)
            ).fetchall()
        rows = [_row(raw) for raw in raws]
        if status == 'suspect':
            rows.sort(key=_sort_key)
        else:
            rows.sort(key=lambda r: (-float(r['decided_at'] or 0), r['file']))
        return rows

    def page(self, tab: str, offset: int, limit: int) -> list[dict[str, Any]]:
        status = TABS.get(tab)
        if status is None:
            raise ValueError(f'Not a tab: {tab}')
        offset = max(0, int(offset))
        return self.rows(status)[offset : offset + max(0, int(limit))]

    def counts(self) -> dict[str, int]:
        found = dict.fromkeys(STATUSES, 0)
        with self.db.connect() as conn:
            for raw in conn.execute(
                'SELECT status, COUNT(*) AS n FROM wrong_songs GROUP BY status'
            ).fetchall():
                if raw['status'] in found:
                    found[raw['status']] = int(raw['n'])
        return found

    def reason_counts(self) -> dict[str, int]:
        """How many suspects have each reason."""

        found: dict[str, int] = {}
        with self.db.connect() as conn:
            raws = conn.execute(
                "SELECT reasons FROM wrong_songs WHERE status = 'suspect'"
            ).fetchall()
        for raw in raws:
            for reason in _loads(raw['reasons'], []):
                found[reason] = found.get(reason, 0) + 1
        return found

    def last_checked_at(self) -> Optional[float]:
        with self.db.connect() as conn:
            raw = conn.execute(
                'SELECT MAX(checked_at) AS at FROM wrong_songs'
            ).fetchone()
        at = float(raw['at'] or 0) if raw is not None else 0.0
        return at or None

    def known_files(self) -> set[str]:
        with self.db.connect() as conn:
            return {
                str(raw['file'])
                for raw in conn.execute('SELECT file FROM wrong_songs')
            }

    # -- files that move -----------------------------------------------

    def rename(self, old_file: str, new_file: str) -> None:
        """A file was renamed or merged into another: its row moves along,
        unless the new name has one already (that one is about the audio
        now there)."""

        old, new = _key(old_file), _key(new_file)
        if old == new:
            return
        with self.db.connect() as conn:
            target = conn.execute(
                'SELECT 1 FROM wrong_songs WHERE file = ?', (new,)
            ).fetchone()
            if target is not None:
                conn.execute('DELETE FROM wrong_songs WHERE file = ?', (old,))
                return
            conn.execute(
                'UPDATE wrong_songs SET file = ? WHERE file = ?', (new, old)
            )

    def rekey(
        self, old_key: str, new_key: str, stored_path: str = ''
    ) -> list[tuple[str, str]]:
        """A file was rewritten (its content key changed) and maybe moved
        to *stored_path*: its row follows. The ``(old_file, new_file)``
        pairs that moved."""

        old = str(old_key or '').strip()
        new = str(new_key or '').strip()
        path = _key(stored_path)
        if not old or not new or old == new:
            return []
        with self.db.connect() as conn:
            files = [
                str(raw['file'])
                for raw in conn.execute(
                    'SELECT file FROM wrong_songs WHERE content_key = ?',
                    (old,),
                )
            ]
        moved: list[tuple[str, str]] = []
        for file in files:
            target = path or file
            if target != file:
                self.rename(file, target)
                moved.append((file, target))
            with self.db.connect() as conn:
                conn.execute(
                    'UPDATE wrong_songs SET content_key = ? WHERE file = ?',
                    (new, target),
                )
        return moved

    def drop(self, content_key: str) -> int:
        """Forget the file with *content_key* (deleted from disk)."""

        key = str(content_key or '').strip()
        if not key:
            return 0
        with self.db.connect() as conn:
            cursor = conn.execute(
                'DELETE FROM wrong_songs WHERE content_key = ?', (key,)
            )
        return cursor.rowcount

    def drop_files(self, files: Iterable[str]) -> int:
        removed = 0
        for file in files:
            with self.db.connect() as conn:
                removed += conn.execute(
                    'DELETE FROM wrong_songs WHERE file = ?', (_key(file),)
                ).rowcount
        return removed
