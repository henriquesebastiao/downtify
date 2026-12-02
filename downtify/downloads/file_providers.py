"""Which audio provider fetched each library file.

A file carries no mark of where its audio came from - YouTube Music,
YouTube, Soulseek (slskd) or Deemix all end up as a tagged file in the
library - so the playlist page couldn't tell them apart. From now on the
provider is remembered when a download finishes (``Downloader.on_downloaded``
in ``downtify/web/app.py``), by the file's content key (name + size, which survives a
folder move) and its library path (which survives a rewrite in place).
Flows that rewrite or delete a file re-point or drop the row
(``api.rekey_file_owners`` / ``api.drop_file_owners``).

Files downloaded before this was kept have no row; :func:`guess_provider`
still recognises the ones whose path says it - slskd files left in
place (``slskd/...``) and files from extra music folders (``ext/...``).

A row also keeps when the file was downloaded (``recorded_at``) and,
for an slskd transfer copied into the library instead of left in place,
the absolute path of the transfer it was copied from (``source``): that
copy in slskd's folder is no library content of its own, which the
library usage page (``downtify/library/usage.py``) tells apart.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from downtify.core.db.config import (Dialect)
from downtify.core.db.core import (Database, as_database)
from downtify.library.paths import (EXTERNAL_LIBRARY_PREFIX, SLSKD_LIBRARY_PREFIX)

#: Not a download at all: a file from an extra music folder.
FOLDER = 'folder'


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm_path(path: object) -> str:
    return str(path or '').strip().replace('\\', '/')


def guess_provider(path: object) -> str:
    """The provider a library path gives away, or ``''``."""

    normal = _norm_path(path)
    if normal.startswith(SLSKD_LIBRARY_PREFIX):
        return 'slskd'
    if normal.startswith(EXTERNAL_LIBRARY_PREFIX):
        return FOLDER
    return ''


def _chunked(values: list[str], size: int = 400):
    for index in range(0, len(values), size):
        yield values[index : index + size]


def _details(row: Any) -> dict[str, str]:
    return {'provider': row['provider'], 'recorded_at': row['recorded_at']}


class FileProviders:
    """``content key -> provider`` (plus the path), in the library database."""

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
        # The Postgres schema is created by migrations; only SQLite needs DDL.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS file_providers (
                    content_key TEXT PRIMARY KEY,
                    path TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT ''
                )
            """)
            columns = {
                row['name']
                for row in conn.execute('PRAGMA table_info(file_providers)')
            }
            if 'source' not in columns:
                conn.execute(
                    'ALTER TABLE file_providers '
                    "ADD COLUMN source TEXT NOT NULL DEFAULT ''"
                )
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_file_providers_path
                ON file_providers (path)
            """)

    def record(
        self, content_key: str, path: str, provider: str, source: str = ''
    ) -> None:
        """Remember that *provider* fetched the file (the latest wins: a
        file downloaded again replaced the old one) and, when it is a
        copy, the absolute path of the transfer it was copied from."""

        key = str(content_key or '').strip()
        name = str(provider or '').strip()
        if not key or not name:
            return
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO file_providers
                   (content_key, path, provider, recorded_at, source)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(content_key) DO UPDATE SET
                   path = excluded.path,
                   provider = excluded.provider,
                   recorded_at = excluded.recorded_at,
                   source = excluded.source""",
                (
                    key,
                    _norm_path(path),
                    name,
                    _now_iso(),
                    str(source or '').strip(),
                ),
            )

    def lookup(self, keys_by_path: dict[str, str]) -> dict[str, str]:
        """``{path: provider}`` for the library files ``{path: content
        key}`` - by content key, else by path; files nobody recorded are
        left out."""

        return {
            path: row['provider']
            for path, row in self.recorded(keys_by_path).items()
        }

    def recorded(
        self, keys_by_path: dict[str, str]
    ) -> dict[str, dict[str, str]]:
        """``{path: {provider, recorded_at}}`` for the library files
        ``{path: content key}`` - by content key, else by path; files
        nobody recorded are left out."""

        wanted = {_norm_path(p): str(k or '') for p, k in keys_by_path.items()}
        wanted.pop('', None)
        if not wanted:
            return {}
        by_key: dict[str, dict[str, str]] = {}
        by_path: dict[str, dict[str, str]] = {}
        keys = sorted({k for k in wanted.values() if k})
        paths = sorted(wanted)
        with self._connect() as conn:
            for chunk in _chunked(keys):
                marks = ','.join('?' * len(chunk))
                for row in conn.execute(
                    'SELECT content_key, provider, recorded_at '
                    f'FROM file_providers WHERE content_key IN ({marks})',
                    chunk,
                ):
                    by_key[row['content_key']] = _details(row)
            for chunk in _chunked(paths):
                marks = ','.join('?' * len(chunk))
                for row in conn.execute(
                    'SELECT path, provider, recorded_at FROM file_providers '
                    f'WHERE path IN ({marks})',
                    chunk,
                ):
                    by_path.setdefault(row['path'], _details(row))
        found: dict[str, dict[str, str]] = {}
        for path, key in wanted.items():
            details = by_key.get(key) or by_path.get(path)
            if details:
                found[path] = details
        return found

    def sources(self) -> list[str]:
        """The absolute paths library files were copied from (slskd
        transfers not left in place), whether or not still on disk."""

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT source FROM file_providers WHERE source != ''"
            ).fetchall()
        return [str(row['source']) for row in rows]

    def rekey(self, old_key: str, new_key: str, stored_path: str = '') -> int:
        """Follow a file rewritten in place (upgrade, replaced audio)."""

        old = str(old_key or '').strip()
        new = str(new_key or '').strip()
        if not old or not new or old == new:
            return 0
        with self._connect() as conn:
            # SQLite's ``UPDATE OR REPLACE``, spelled portably: drop the row
            # already under the new key, but only when the old one exists.
            conn.execute(
                'DELETE FROM file_providers WHERE content_key = ? AND '
                'EXISTS (SELECT 1 FROM file_providers WHERE content_key = ?)',
                (new, old),
            )
            cur = conn.execute(
                'UPDATE file_providers SET content_key = ?, '
                "path = COALESCE(NULLIF(?, ''), path) WHERE content_key = ?",
                (new, _norm_path(stored_path), old),
            )
            return cur.rowcount

    def drop(self, content_key: str) -> None:
        """Forget a deleted file."""

        key = str(content_key or '').strip()
        if not key:
            return
        with self._connect() as conn:
            conn.execute(
                'DELETE FROM file_providers WHERE content_key = ?', (key,)
            )


def providers_for(
    store: FileProviders | None, keys_by_path: dict[str, str]
) -> dict[str, str]:
    """``{path: provider}`` for every file whose provider is known:
    recorded, else guessed from its path (see :func:`guess_provider`)."""

    recorded = store.lookup(keys_by_path) if store is not None else {}
    found: dict[str, str] = {}
    for path in keys_by_path:
        provider = recorded.get(_norm_path(path)) or guess_provider(path)
        if provider:
            found[path] = provider
    return found
