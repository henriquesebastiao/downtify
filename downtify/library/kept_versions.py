"""Songs an admin keeps in the library's own version (Complete album).

**Complete album** and the Doctor's **Incomplete albums** check
(:mod:`downtify.library.album_completion`) tell a song the album has *in
another version* - the audio of its video, a single edit, a download cut
short, at the song's own place under its own title - from a song the
album lacks. Such a song is neither owned nor missing: the album is
*to check*. After comparing the two, an admin either replaces the file's
audio (Replace audio) or keeps the file: **Keep mine**.

A kept file is recorded here, by library path, with the album and title
it was kept for (for the admin's sake; the path decides). From then on
the file counts as the album's song, so the album is complete and the
song is not offered again - until the admin forgets the choice, or the
file goes (a renamed or deleted file simply no longer matches).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from pathlib import Path

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database

#: Most characters kept of an album or title name.
_NAME_MAX = 500


def _key(file: str) -> str:
    return str(file or '').replace('\\', '/').strip().strip('/')


class KeptVersions:
    """The files kept as an album's song in their own version."""

    def __init__(
        self,
        path_or_db: str | Path | Database,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.db = as_database(path_or_db, 'library')
        self._clock = clock
        if self.db.dialect is Dialect.SQLITE:
            # On PostgreSQL migration 0020 created it.
            with self.db.connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS album_kept_versions (
                        file TEXT PRIMARY KEY,
                        artist TEXT NOT NULL DEFAULT '',
                        album TEXT NOT NULL DEFAULT '',
                        title TEXT NOT NULL DEFAULT '',
                        kept_at INTEGER NOT NULL
                    )
                """)

    def keep(
        self, file: str, *, artist: str = '', album: str = '', title: str = ''
    ) -> bool:
        """Keep *file* as the song *title* of *album* by *artist*; whether
        it wasn't kept yet. An empty path keeps nothing."""

        key = _key(file)
        if not key:
            return False
        with self.db.connect() as conn:
            return bool(
                conn.execute(
                    'INSERT INTO album_kept_versions VALUES (?, ?, ?, ?, ?) '
                    'ON CONFLICT DO NOTHING',
                    (
                        key,
                        str(artist or '').strip()[:_NAME_MAX],
                        str(album or '').strip()[:_NAME_MAX],
                        str(title or '').strip()[:_NAME_MAX],
                        int(self._clock()),
                    ),
                ).rowcount
            )

    def forget(self, files: Iterable[str]) -> int:
        """Offer *files* for comparing again; returns how many were kept."""

        keys = sorted({_key(file) for file in files} - {''})
        if not keys:
            return 0
        forgotten = 0
        with self.db.connect() as conn:
            for start in range(0, len(keys), 500):
                chunk = keys[start : start + 500]
                marks = ', '.join('?' for _ in chunk)
                forgotten += conn.execute(
                    f'DELETE FROM album_kept_versions WHERE file IN ({marks})',
                    tuple(chunk),
                ).rowcount
        return forgotten

    def forget_all(self) -> int:
        """Offer every kept file again; returns how many there were."""

        with self.db.connect() as conn:
            return conn.execute('DELETE FROM album_kept_versions').rowcount

    def files(self) -> frozenset[str]:
        """Every kept file's library path."""

        with self.db.connect() as conn:
            return frozenset(
                str(row['file'])
                for row in conn.execute(
                    'SELECT file FROM album_kept_versions'
                ).fetchall()
            )
