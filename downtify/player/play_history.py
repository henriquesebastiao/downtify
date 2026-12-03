"""Each account's play history, for the Stats page (issue #768).

Discover only keeps a count per artist (:mod:`downtify.discovery.discover`), which
can't say which songs, albums or genres someone played, or when. Every
listen the players report now also adds one small row here: when it was
played, the song's title, artist, album, genre and length, and the keys
that group it (:func:`downtify.library.catalog.song_key` for the song,
:func:`downtify.discovery.discover.artist_key` and :func:`downtify.discovery.discover.album_key`
for its artist and album) - the same keys the library already matches
songs by, so a song played from its library file and streamed before it
was downloaded add up as one.

A listen counts exactly when Discover counts it: the web player reports
it after half the song (or four minutes) has played, the apps send
``track_id`` with an optional ``played_at`` and ``play_id``. A
``play_id`` is recorded once per account, so a report sent twice (a retry
after a lost answer) never adds a second row. Songs streamed from outside
the library are reported to ``POST /api/stats/listens`` instead, which
records them here only: Discover keeps learning from library songs alone.

The rows are private to their account. :meth:`PlayHistory.clear` (the
Stats page's **Clear statistics**) and :meth:`PlayHistory.remove_user`
(a deleted account) delete them; nothing else does - a row is about 200
bytes, and yearly stats need the whole year.

Stored in ``downtify_library.db`` (``play_history``), or in PostgreSQL
when the server uses it (migration ``0009_play_history``).
"""

from __future__ import annotations

import math
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database
from downtify.discovery.discover import album_key, artist_key
from downtify.library.catalog import fold_text, song_key

#: Longest title, artist, album or genre kept (longer ones are cut).
MAX_TEXT_LENGTH = 300
#: Longest ``play_id`` kept - the same cut Discover makes.
MAX_PLAY_ID_LENGTH = 64
#: Longest song a play counts the length of (a longer one counts this).
MAX_PLAY_SECONDS = 6 * 3600
#: Entries in each top list.
TOP_LIMIT = 10
#: Genres listed by name; the rest are added up as ``other``.
GENRE_LIMIT = 12


def _now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(moment: Optional[datetime] = None) -> str:
    """*moment* (default now) as the UTC text rows are stored and compared
    by: ``2026-12-02T10:00:00+00:00``."""

    moment = moment or _now()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat(timespec='seconds')


def clean_text(value: Any) -> Optional[str]:
    """*value* on one line and cut to :data:`MAX_TEXT_LENGTH`, or ``None``
    when it isn't text."""

    if not isinstance(value, str):
        return None
    return ' '.join(value.split())[:MAX_TEXT_LENGTH]


def clean_seconds(value: Any) -> Optional[int]:
    """A song's length in whole seconds, at most :data:`MAX_PLAY_SECONDS`;
    ``None`` for anything that isn't a finite, non-negative number."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return min(int(round(value)), MAX_PLAY_SECONDS)


def clean_play_id(value: Any) -> str:
    """A report's ``play_id`` as Discover keeps it (``''`` for none)."""

    return str(value or '').strip()[:MAX_PLAY_ID_LENGTH]


def parse_played_at(value: Any) -> Optional[datetime]:
    """``played_at`` from a listen report: ``None`` (now) when missing,
    unreadable or in the future."""

    if not value:
        return None
    try:
        when = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return None if when > datetime.now(timezone.utc) else when


def first_genre(value: Any) -> str:
    """The first of the genres a tag lists (``'Rock; Pop'`` -> ``'Rock'``):
    a play counts under one genre, so the breakdown adds up to its plays."""

    text = clean_text(value) or ''
    return text.split(';')[0].strip()


def play_row(
    *,
    artist: Any,
    title: Any = '',
    album: Any = '',
    genre: Any = '',
    seconds: Any = 0,
) -> dict[str, Any]:
    """The columns of one play: the text cleaned up and bounded, and the
    keys that group it. A field of the wrong type counts as missing."""

    artist_text = clean_text(artist) or ''
    title_text = clean_text(title) or ''
    album_text = clean_text(album) or ''
    track = song_key(artist_text, title_text) if title_text else ''
    return {
        'title': title_text,
        'artist': artist_text,
        'album': album_text,
        'genre': first_genre(genre),
        'seconds': clean_seconds(seconds) or 0,
        'track_key': '' if not track or track.startswith('|') else track,
        'artist_key': artist_key(artist_text),
        'album_key': album_key(artist_text, album_text) if album_text else '',
    }


_COLUMNS = (
    'title',
    'artist',
    'album',
    'genre',
    'seconds',
    'track_key',
    'artist_key',
    'album_key',
)


class PlayHistory:
    """``play_history`` rows: one per counted play, per account."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        self._init_db()

    def _connect(self) -> AbstractContextManager[Connection]:
        return self.db.connect()

    def _init_db(self) -> None:
        # On PostgreSQL the 0009 migration already created the table.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS play_history (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    played_at TEXT NOT NULL,
                    play_id TEXT,
                    title TEXT NOT NULL DEFAULT '',
                    artist TEXT NOT NULL DEFAULT '',
                    album TEXT NOT NULL DEFAULT '',
                    genre TEXT NOT NULL DEFAULT '',
                    seconds INTEGER NOT NULL DEFAULT 0,
                    track_key TEXT NOT NULL DEFAULT '',
                    artist_key TEXT NOT NULL DEFAULT '',
                    album_key TEXT NOT NULL DEFAULT '',
                    UNIQUE (user_id, play_id)
                )
            """)
            conn.execute(
                'CREATE INDEX IF NOT EXISTS idx_play_history_user_time '
                'ON play_history (user_id, played_at)'
            )

    # Writing

    def record(
        self,
        user_id: int,
        play: dict[str, Any],
        when: Optional[datetime] = None,
        play_id: str = '',
    ) -> bool:
        """Add one play (a :func:`play_row`) for *user_id*. ``False`` when
        nothing was added: no account, no artist, or a *play_id* this
        account already reported."""

        uid = int(user_id or 0)
        if not uid or not play.get('artist_key'):
            return False
        with self._connect() as conn:
            cur = conn.execute(
                'INSERT INTO play_history (user_id, played_at, play_id, '
                + ', '.join(_COLUMNS)
                + ') VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) '
                'ON CONFLICT (user_id, play_id) DO NOTHING',
                (
                    uid,
                    stamp(when),
                    clean_play_id(play_id) or None,
                    *(play[column] for column in _COLUMNS),
                ),
            )
            return cur.rowcount > 0

    def clear(self, user_id: int) -> int:
        """Forget every play of *user_id*; how many there were."""

        with self._connect() as conn:
            return conn.execute(
                'DELETE FROM play_history WHERE user_id = ?', (int(user_id),)
            ).rowcount

    def remove_user(self, user_id: int) -> None:
        """Forget a deleted account's plays."""

        self.clear(user_id)

    # Reading

    def _sorted(self, column: str) -> str:
        """*column* sorted (and compared) byte by byte on both backends,
        so ties and display names come out the same."""

        if self.db.dialect is Dialect.SQLITE:
            return column
        return f'{column} COLLATE "C"'

    def first_played(self, user_id: int) -> Optional[str]:
        """When *user_id*'s earliest recorded play was, or ``None``."""

        with self._connect() as conn:
            row = conn.execute(
                'SELECT MIN(played_at) AS first FROM play_history '
                'WHERE user_id = ?',
                (int(user_id),),
            ).fetchone()
        return str(row['first']) if row and row['first'] else None

    def summary(
        self,
        user_id: int,
        since: Optional[str] = None,
        limit: int = TOP_LIMIT,
    ) -> dict[str, Any]:
        """*user_id*'s plays from *since* (a :func:`stamp`; ``None``: all
        of them), added up in the database - a fixed handful of queries,
        however many plays there are.

        ``{plays, seconds, tracks, artists, top_artists, top_albums,
        top_tracks, genres, no_genre, other_genres, hours}``: the totals
        (``tracks`` and ``artists`` count different ones), the *limit*
        most played artists, albums and songs (most plays first, then the
        longest listened, then by key), plays per genre (case folded) and
        ``hours``, plays and seconds per UTC hour (``'2026-12-02T10'``),
        oldest first, for the caller to bucket by day, week or month.
        """

        where = 'user_id = ?'
        params: list[Any] = [int(user_id)]
        if since:
            where += ' AND played_at >= ?'
            params.append(since)
        limit = max(1, int(limit))
        with self._connect() as conn:
            totals = conn.execute(
                'SELECT COUNT(*) AS plays, COALESCE(SUM(seconds), 0) AS '
                "seconds, COUNT(DISTINCT NULLIF(track_key, '')) AS tracks, "
                "COUNT(DISTINCT NULLIF(artist_key, '')) AS artists "
                f'FROM play_history WHERE {where}',
                params,
            ).fetchone()
            artists = self._top(
                conn,
                where,
                params,
                'artist_key',
                {'name': 'artist'},
                limit,
            )
            albums = self._top(
                conn,
                where,
                params,
                'album_key',
                {'name': 'album', 'artist': 'artist'},
                limit,
            )
            tracks = self._top(
                conn,
                where,
                params,
                'track_key',
                {'title': 'title', 'artist': 'artist', 'album': 'album'},
                limit,
            )
            genres = conn.execute(
                'SELECT genre, COUNT(*) AS plays, COALESCE(SUM(seconds), 0) '
                f'AS seconds FROM play_history WHERE {where} GROUP BY genre',
                params,
            ).fetchall()
            hours = conn.execute(
                'SELECT substr(played_at, 1, 13) AS played_hour, '
                'COUNT(*) AS plays, '
                'COALESCE(SUM(seconds), 0) AS seconds FROM play_history '
                f'WHERE {where} GROUP BY substr(played_at, 1, 13) '
                'ORDER BY substr(played_at, 1, 13)',
                params,
            ).fetchall()
        return {
            'plays': int(totals['plays'] or 0),
            'seconds': int(totals['seconds'] or 0),
            'tracks': int(totals['tracks'] or 0),
            'artists': int(totals['artists'] or 0),
            'top_artists': artists,
            'top_albums': albums,
            'top_tracks': tracks,
            **_genre_breakdown(genres),
            'hours': [
                {
                    'hour': str(row['played_hour']),
                    'plays': int(row['plays']),
                    'seconds': int(row['seconds']),
                }
                for row in hours
            ],
        }

    def _top(
        self,
        conn: Connection,
        where: str,
        params: list[Any],
        key: str,
        names: dict[str, str],
        limit: int,
    ) -> list[dict[str, Any]]:
        """The *limit* most played groups by *key*; each row names itself
        with the largest (byte order) spelling of each column in *names*,
        so the answer is the same on both backends."""

        shown = ', '.join(
            f'MAX({self._sorted(column)}) AS {label}'
            for label, column in names.items()
        )
        rows = conn.execute(
            f'SELECT {shown}, COUNT(*) AS plays, '
            'COALESCE(SUM(seconds), 0) AS seconds FROM play_history '
            f"WHERE {where} AND {key} <> '' GROUP BY {key} "
            'ORDER BY COUNT(*) DESC, COALESCE(SUM(seconds), 0) DESC, '
            f'{self._sorted(key)} LIMIT ?',
            [*params, limit],
        ).fetchall()
        return [
            {
                **{label: str(row[label] or '') for label in names},
                'plays': int(row['plays']),
                'seconds': int(row['seconds']),
            }
            for row in rows
        ]


def _genre_breakdown(rows: list[Any]) -> dict[str, Any]:
    """Plays per genre, spellings that differ only in case or accents
    merged under the most played one: ``{genres, other_genres,
    no_genre}`` - the :data:`GENRE_LIMIT` biggest by name, what the rest
    add up to, and the plays whose song has no genre."""

    merged: dict[str, dict[str, Any]] = {}
    no_genre = {'plays': 0, 'seconds': 0}
    for row in rows:
        name = str(row['genre'] or '').strip()
        plays = int(row['plays'] or 0)
        seconds = int(row['seconds'] or 0)
        if not name:
            no_genre['plays'] += plays
            no_genre['seconds'] += seconds
            continue
        key = fold_text(name)
        entry = merged.setdefault(
            key,
            {'name': name, 'plays': 0, 'seconds': 0, '_best': -1},
        )
        entry['plays'] += plays
        entry['seconds'] += seconds
        if plays > entry['_best'] or (
            plays == entry['_best'] and name < entry['name']
        ):
            entry['name'] = name
            entry['_best'] = plays
    ranked = sorted(
        merged.values(),
        key=lambda e: (-e['plays'], -e['seconds'], fold_text(e['name'])),
    )
    for entry in ranked:
        entry.pop('_best')
    rest = ranked[GENRE_LIMIT:]
    return {
        'genres': ranked[:GENRE_LIMIT],
        'other_genres': {
            'count': len(rest),
            'plays': sum(e['plays'] for e in rest),
            'seconds': sum(e['seconds'] for e in rest),
        },
        'no_genre': no_genre,
    }
