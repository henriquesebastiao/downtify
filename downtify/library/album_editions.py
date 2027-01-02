"""The editions found for each library album, kept between Doctor checks.

**Incomplete albums** in the Doctor (issue #724) looks every library
album up on Deezer or YouTube Music
(:func:`downtify.library.album_completion.find_editions`); one-song
albums from imported playlists can make that thousands of lookups. What a
lookup found - each edition with its track list - is kept here per album
(by its album artist and title, see ``_kept_key`` in
:mod:`downtify.library.album_completion`), so the next check only looks
up albums that are new or whose answer has expired:

* an album a catalogue lists for :data:`FOUND_DAYS`, since a released
  album's track list rarely changes;
* "no catalogue lists it" for :data:`NOT_FOUND_DAYS`, so it is asked
  again sooner (catalogues grow);
* an answer that came back incomplete (Deezer unreachable, an edition
  that couldn't be read) is never kept;
* an answer kept before a Deezer album was read past the 25 tracks its
  own answer embeds (:data:`READING` 2) is looked up again when it holds
  a Deezer edition of exactly 25 tracks: as likely the start of a longer
  album as a whole one.

Each row also says how many of the matching editions were read
(``candidates``) and whether there were more (``more``): a check reads
fewer editions than **Complete album** does, and the dialog looks the
album up again rather than show fewer editions than it would.

At most :data:`MAX_ALBUMS` albums are kept, the oldest answers going
first; the editions are stored as compressed JSON without the songs'
expiring preview links.
"""

from __future__ import annotations

import base64
import json
import time
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database

#: How long the editions of an album a catalogue lists are kept.
FOUND_DAYS = 30
#: How long "no catalogue lists this album" is kept.
NOT_FOUND_DAYS = 7
#: Most albums kept; the oldest answers go first.
MAX_ALBUMS = 20_000
#: Song fields not worth keeping: Deezer's preview links expire.
_DROPPED_FIELDS = ('preview_url',)
#: Albums saved between two checks of the size bound.
_PRUNE_EVERY = 200
#: Which reading of the catalogues an edition was kept by, stamped on it
#: (``reading``; none on the first). 2 reads a Deezer album past the
#: tracks its own answer embeds.
READING = 2
#: The first reading that kept every Deezer album whole, and how many
#: tracks the ones before it kept at most.
_WHOLE_DEEZER_ALBUMS = 2
_DEEZER_EMBEDDED_TRACKS = 25

_DAY = 86_400


def _pack(editions: list[dict[str, Any]]) -> str:
    slim = [
        {
            **edition,
            'reading': READING,
            'tracks': [
                {k: v for k, v in track.items() if k not in _DROPPED_FIELDS}
                for track in edition.get('tracks') or []
                if isinstance(track, dict)
            ],
        }
        for edition in editions
    ]
    raw = json.dumps(slim, separators=(',', ':'), ensure_ascii=False)
    return base64.b64encode(zlib.compress(raw.encode('utf-8'))).decode('ascii')


def _unpack(text: str) -> list[dict[str, Any]]:
    raw = zlib.decompress(base64.b64decode(text.encode('ascii')))
    value = json.loads(raw.decode('utf-8'))
    return [e for e in value if isinstance(e, dict)] if value else []


def _cut_short(edition: dict[str, Any]) -> bool:
    """Whether *edition* may be the first tracks of a longer album: a
    Deezer one of exactly as many as its answer embeds, kept before
    Downtify read on from there."""

    return (
        int(edition.get('reading') or 1) < _WHOLE_DEEZER_ALBUMS
        and edition.get('source') == 'deezer'
        and len(edition.get('tracks') or []) == _DEEZER_EMBEDDED_TRACKS
    )


class AlbumEditions:
    """The ``album_editions`` table of ``downtify_library.db``."""

    def __init__(
        self,
        path_or_db: str | Path | Database,
        *,
        clock: Callable[[], float] = time.time,
        max_albums: int = MAX_ALBUMS,
    ) -> None:
        self.db = as_database(path_or_db, 'library')
        self._clock = clock
        self.max_albums = max_albums
        self._saved = 0
        if self.db.dialect is Dialect.SQLITE:
            # On PostgreSQL migration 0011 created it.
            with self.db.connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS album_editions (
                        album_key TEXT PRIMARY KEY,
                        artist TEXT NOT NULL DEFAULT '',
                        title TEXT NOT NULL DEFAULT '',
                        checked_at INTEGER NOT NULL,
                        expires_at INTEGER NOT NULL,
                        candidates INTEGER NOT NULL,
                        more INTEGER NOT NULL,
                        editions TEXT NOT NULL
                    )
                """)
                conn.execute(
                    'CREATE INDEX IF NOT EXISTS idx_album_editions_checked '
                    'ON album_editions (checked_at)'
                )

    def get(
        self, key: str, *, candidates: int
    ) -> Optional[list[dict[str, Any]]]:
        """The editions kept for album *key* (``[]``: no catalogue lists
        it), or ``None`` when there is no answer still good for a lookup
        that reads *candidates* editions."""

        if not key:
            return None
        try:
            with self.db.connect() as conn:
                row = conn.execute(
                    'SELECT expires_at, candidates, more, editions '
                    'FROM album_editions WHERE album_key = ?',
                    (key,),
                ).fetchone()
            if row is None or int(row['expires_at']) <= self._clock():
                return None
            if row['more'] and int(row['candidates']) < candidates:
                # Fewer editions read than this lookup would.
                return None
            editions = _unpack(str(row['editions']))
            if any(_cut_short(edition) for edition in editions):
                return None
            return [
                {k: v for k, v in edition.items() if k != 'reading'}
                for edition in editions
            ]
        except Exception:
            logger.opt(exception=True).warning(
                'Album editions: reading {!r} failed', key
            )
            return None

    def put(
        self,
        key: str,
        editions: list[dict[str, Any]],
        *,
        candidates: int,
        more: bool,
        artist: str = '',
        title: str = '',
    ) -> None:
        """Keep the complete answer of a lookup of album *key*."""

        if not key:
            return
        now = int(self._clock())
        days = FOUND_DAYS if editions else NOT_FOUND_DAYS
        try:
            with self.db.connect() as conn:
                conn.execute(
                    'INSERT INTO album_editions (album_key, artist, title, '
                    'checked_at, expires_at, candidates, more, editions) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, ?) '
                    'ON CONFLICT(album_key) DO UPDATE SET '
                    'artist = excluded.artist, title = excluded.title, '
                    'checked_at = excluded.checked_at, '
                    'expires_at = excluded.expires_at, '
                    'candidates = excluded.candidates, '
                    'more = excluded.more, editions = excluded.editions',
                    (
                        key,
                        str(artist or '')[:500],
                        str(title or '')[:500],
                        now,
                        now + days * _DAY,
                        int(candidates),
                        1 if more else 0,
                        _pack(editions),
                    ),
                )
        except Exception:
            logger.opt(exception=True).warning(
                'Album editions: saving {!r} failed', key
            )
            return
        self._saved += 1
        if self._saved % _PRUNE_EVERY == 0:
            self.prune()

    def prune(self) -> int:
        """Drop expired answers, then the oldest beyond
        :attr:`max_albums`; returns how many went."""

        try:
            with self.db.connect() as conn:
                gone = conn.execute(
                    'DELETE FROM album_editions WHERE expires_at <= ?',
                    (int(self._clock()),),
                ).rowcount
                count = int(
                    conn.execute(
                        'SELECT COUNT(*) AS n FROM album_editions'
                    ).fetchone()['n']
                )
                extra = count - self.max_albums
                if extra > 0:
                    gone += conn.execute(
                        'DELETE FROM album_editions WHERE album_key IN '
                        '(SELECT album_key FROM album_editions '
                        'ORDER BY checked_at, album_key LIMIT ?)',
                        (extra,),
                    ).rowcount
        except Exception:
            logger.opt(exception=True).warning('Album editions: prune failed')
            return 0
        return max(0, gone)

    def count(self) -> int:
        with self.db.connect() as conn:
            return int(
                conn.execute(
                    'SELECT COUNT(*) AS n FROM album_editions'
                ).fetchone()['n']
            )

    def forget(self, key: str = '') -> int:
        """Forget album *key*'s answer, or every answer."""

        with self.db.connect() as conn:
            if key:
                return conn.execute(
                    'DELETE FROM album_editions WHERE album_key = ?', (key,)
                ).rowcount
            return conn.execute('DELETE FROM album_editions').rowcount
