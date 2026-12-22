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

Plays made in Navidrome come in through :meth:`PlayHistory.import_plays`
(:mod:`downtify.integrations.navidrome_plays`).

The rows are private to their account. :meth:`PlayHistory.clear` (the
Stats page's **Clear statistics**) and :meth:`PlayHistory.remove_user`
(a deleted account) delete them; nothing else does - a row is about 200
bytes, and yearly stats need the whole year (**Your year in music**,
:mod:`downtify.player.year_recap`, also needs every artist's first play
ever).

Stored in ``downtify_library.db`` (``play_history``), or in PostgreSQL
when the server uses it (migration ``0009_play_history``).
"""

from __future__ import annotations

import math
from contextlib import AbstractContextManager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger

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
#: How close a play from another player is to one counted here when both
#: are the same one (they count at different points of the song).
SAME_PLAY_SECONDS = 120
#: Entries in each top list.
TOP_LIMIT = 10
#: Genres listed by name; the rest are added up as ``other``.
GENRE_LIMIT = 12
#: How much of a stored timestamp a time bucket of :meth:`PlayHistory.summary`
#: keeps: the UTC hour (``'2026-12-02T10'``), or the minute
#: (``'2026-12-02T10:05'``) for a viewer whose days don't start on a UTC
#: hour (UTC+5:30, say).
HOUR = 13
MINUTE = 16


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
        #: Called with ``(user_id, play, when)`` after each play is
        #: added (not for a repeated ``play_id``): sending plays to
        #: ListenBrainz (:mod:`downtify.integrations.listenbrainz`).
        self.listeners: list[
            Callable[[int, dict[str, Any], Optional[datetime]], Any]
        ] = []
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
            added = cur.rowcount > 0
        if added:
            self._tell_listeners(uid, play, when)
        return added

    def play_ids(
        self, user_id: int, prefix: str, since: Optional[str] = None
    ) -> set[str]:
        """The ``play_id``s of *user_id*'s plays from *since* (a
        :func:`stamp`; ``None``: all) that start with *prefix*."""

        where, params = self._range(user_id, since, None)
        with self._connect() as conn:
            rows = conn.execute(
                f'SELECT play_id FROM play_history WHERE {where} '
                'AND substr(play_id, 1, ?) = ?',
                (*params, len(prefix), prefix),
            ).fetchall()
        return {str(row['play_id']) for row in rows}

    def import_plays(
        self,
        user_id: int,
        plays: list[tuple[dict[str, Any], datetime, str]],
        prefix: str,
    ) -> int:
        """Add plays another player counted, each a :func:`play_row`, when
        it was played and its ``play_id`` (all starting with *prefix*);
        how many were added. :attr:`listeners` aren't told: that player
        may send its plays on itself.

        Left out: a ``play_id`` already there, the same song at the same
        second (its id changed), and one Downtify counted itself within
        :data:`SAME_PLAY_SECONDS` - an app that reports to both."""

        uid = int(user_id or 0)
        wanted = [play for play in plays if play[0].get('artist_key')]
        if not uid or not wanted:
            return 0
        margin = timedelta(seconds=SAME_PLAY_SECONDS)
        first = stamp(min(when for _play, when, _id in wanted) - margin)
        last = stamp(max(when for _play, when, _id in wanted) + margin)
        marks = ', '.join('?' * (3 + len(_COLUMNS)))
        with self._connect() as conn:
            own: dict[str, list[datetime]] = {}
            seen: set[tuple[str, str]] = set()
            for row in conn.execute(
                'SELECT track_key, played_at, play_id FROM play_history '
                "WHERE user_id = ? AND track_key <> '' "
                'AND played_at >= ? AND played_at <= ?',
                (uid, first, last),
            ).fetchall():
                key, played = str(row['track_key']), str(row['played_at'])
                seen.add((key, played))
                if not str(row['play_id'] or '').startswith(prefix):
                    own.setdefault(key, []).append(
                        datetime.fromisoformat(played)
                    )
            added = 0
            for play, when, play_id in wanted:
                key, played = play['track_key'], stamp(when)
                if key and (
                    (key, played) in seen
                    or any(abs(at - when) <= margin for at in own.get(key, []))
                ):
                    continue
                seen.add((key, played))
                added += conn.execute(
                    'INSERT INTO play_history (user_id, played_at, play_id, '
                    + ', '.join(_COLUMNS)
                    + f') VALUES ({marks}) '
                    'ON CONFLICT (user_id, play_id) DO NOTHING',
                    (
                        uid,
                        played,
                        clean_play_id(play_id),
                        *(play[column] for column in _COLUMNS),
                    ),
                ).rowcount
        return added

    def _tell_listeners(
        self, user_id: int, play: dict[str, Any], when: Optional[datetime]
    ) -> None:
        for listener in self.listeners:
            try:
                listener(user_id, play, when)
            except Exception:
                logger.opt(exception=True).warning(
                    'A play listener failed for user {}', user_id
                )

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

    @staticmethod
    def _range(
        user_id: int, since: Optional[str], until: Optional[str]
    ) -> tuple[str, list[Any]]:
        """The ``WHERE`` clause (and its parameters) of *user_id*'s plays
        from *since* up to, not including, *until* (either ``None``: no
        bound) - both :func:`stamp` texts."""

        where = 'user_id = ?'
        params: list[Any] = [int(user_id)]
        if since:
            where += ' AND played_at >= ?'
            params.append(since)
        if until:
            where += ' AND played_at < ?'
            params.append(until)
        return where, params

    def first_played(self, user_id: int) -> Optional[str]:
        """When *user_id*'s earliest recorded play was, or ``None``."""

        with self._connect() as conn:
            row = conn.execute(
                'SELECT MIN(played_at) AS first FROM play_history '
                'WHERE user_id = ?',
                (int(user_id),),
            ).fetchone()
        return str(row['first']) if row and row['first'] else None

    def song_plays(self, user_id: int) -> dict[str, tuple[int, str]]:
        """``{track_key: (plays, last played)}`` of every song *user_id*
        played - the play counts Subsonic apps show
        (:mod:`downtify.subsonic`)."""

        with self._connect() as conn:
            rows = conn.execute(
                'SELECT track_key, COUNT(*) AS plays, '
                'MAX(played_at) AS last FROM play_history '
                "WHERE user_id = ? AND track_key != '' GROUP BY track_key",
                (int(user_id),),
            ).fetchall()
        return {
            str(row['track_key']): (int(row['plays']), str(row['last']))
            for row in rows
        }

    def summary(
        self,
        user_id: int,
        since: Optional[str] = None,
        limit: int = TOP_LIMIT,
        *,
        until: Optional[str] = None,
        bucket: int = HOUR,
    ) -> dict[str, Any]:
        """*user_id*'s plays from *since* up to *until* (:func:`stamp`
        texts; ``None``: no bound), added up in the database - a fixed
        handful of queries, however many plays there are.

        ``{plays, seconds, tracks, artists, albums, top_artists,
        top_albums, top_tracks, genres, no_genre, other_genres, hours}``:
        the totals (``tracks``, ``artists`` and ``albums`` count different
        ones), the *limit* most played artists, albums and songs (most
        plays first, then the longest listened, then by key), plays per
        genre (case folded) and ``hours``, plays and seconds per UTC hour
        (``'2026-12-02T10'``; per minute, ``'2026-12-02T10:05'``, with
        *bucket* :data:`MINUTE`), oldest first, for the caller to bucket
        by day, week or month.
        """

        where, params = self._range(user_id, since, until)
        limit = max(1, int(limit))
        width = MINUTE if bucket == MINUTE else HOUR
        with self._connect() as conn:
            totals = conn.execute(
                'SELECT COUNT(*) AS plays, COALESCE(SUM(seconds), 0) AS '
                "seconds, COUNT(DISTINCT NULLIF(track_key, '')) AS tracks, "
                "COUNT(DISTINCT NULLIF(artist_key, '')) AS artists, "
                "COUNT(DISTINCT NULLIF(album_key, '')) AS albums "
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
                f'SELECT substr(played_at, 1, {width}) AS played_hour, '
                'COUNT(*) AS plays, '
                'COALESCE(SUM(seconds), 0) AS seconds FROM play_history '
                f'WHERE {where} GROUP BY substr(played_at, 1, {width}) '
                f'ORDER BY substr(played_at, 1, {width})',
                params,
            ).fetchall()
        return {
            'plays': int(totals['plays'] or 0),
            'seconds': int(totals['seconds'] or 0),
            'tracks': int(totals['tracks'] or 0),
            'artists': int(totals['artists'] or 0),
            'albums': int(totals['albums'] or 0),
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
        limit: Optional[int],
        having: Optional[tuple[str, list[Any]]] = None,
    ) -> list[dict[str, Any]]:
        """The *limit* (``None``: all) most played groups by *key*, only
        those matching *having* (a ``HAVING`` condition and its
        parameters) when given; each row names itself with the largest
        (byte order) spelling of each column in *names*, so the answer
        is the same on both backends."""

        shown = ', '.join(
            f'MAX({self._sorted(column)}) AS {label}'
            for label, column in names.items()
        )
        condition, condition_params = having or ('', [])
        rows = conn.execute(
            f'SELECT {shown}, COUNT(*) AS plays, '
            'COALESCE(SUM(seconds), 0) AS seconds FROM play_history '
            f"WHERE {where} AND {key} <> '' GROUP BY {key} "
            + (f'HAVING {condition} ' if condition else '')
            + 'ORDER BY COUNT(*) DESC, COALESCE(SUM(seconds), 0) DESC, '
            f'{self._sorted(key)}' + (' LIMIT ?' if limit else ''),
            [*params, *condition_params, *([limit] if limit else [])],
        ).fetchall()
        return [
            {
                **{label: str(row[label] or '') for label in names},
                'plays': int(row['plays']),
                'seconds': int(row['seconds']),
            }
            for row in rows
        ]

    def first_play(
        self,
        user_id: int,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """*user_id*'s earliest play from *since* up to *until* (as
        :meth:`summary` takes them): ``{title, artist, album,
        played_at}``, or ``None`` when there is none."""

        where, params = self._range(user_id, since, until)
        with self._connect() as conn:
            row = conn.execute(
                'SELECT title, artist, album, played_at FROM play_history '
                f'WHERE {where} ORDER BY played_at, id LIMIT 1',
                params,
            ).fetchone()
        if row is None:
            return None
        return {
            'title': str(row['title'] or ''),
            'artist': str(row['artist'] or ''),
            'album': str(row['album'] or ''),
            'played_at': str(row['played_at']),
        }

    def new_artists(
        self,
        user_id: int,
        since: str,
        until: Optional[str] = None,
        limit: int = TOP_LIMIT,
    ) -> dict[str, Any]:
        """The artists *user_id* first played ever from *since* up to
        *until*: ``{count, top}`` - how many, and the *limit* of them
        played most in that time (ranked and shaped like
        :meth:`summary`'s ``top_artists``).

        An artist's first play is the earliest of all the account's
        plays of it, however far back: one query groups every play
        before *until* by artist and keeps those whose ``MIN(played_at)``
        is *since* or later - all their plays are then in the range, so
        an artist played the year before is never new.
        """

        where, params = self._range(user_id, None, until)
        with self._connect() as conn:
            rows = self._top(
                conn,
                where,
                params,
                'artist_key',
                {'name': 'artist'},
                None,
                having=('MIN(played_at) >= ?', [since]),
            )
        return {'count': len(rows), 'top': rows[: max(1, int(limit))]}

    def repeats(
        self,
        user_id: int,
        since: Optional[str] = None,
        until: Optional[str] = None,
        *,
        least: int = 1,
        bucket: int = HOUR,
    ) -> list[dict[str, Any]]:
        """The songs played at least *least* times from *since* up to
        *until*, per time bucket (as :meth:`summary`'s ``hours``):
        ``{key, title, artist, hour, plays}`` - for the most plays of one
        song in a day."""

        where, params = self._range(user_id, since, until)
        width = MINUTE if bucket == MINUTE else HOUR
        with self._connect() as conn:
            rows = conn.execute(
                f'SELECT track_key, MAX({self._sorted("title")}) AS title, '
                f'MAX({self._sorted("artist")}) AS artist, '
                f'substr(played_at, 1, {width}) AS played_hour, '
                f'COUNT(*) AS plays FROM play_history WHERE {where} '
                'AND track_key IN (SELECT track_key FROM play_history '
                f"WHERE {where} AND track_key <> '' GROUP BY track_key "
                'HAVING COUNT(*) >= ?) '
                f'GROUP BY track_key, substr(played_at, 1, {width})',
                [*params, *params, int(least)],
            ).fetchall()
        return [
            {
                'key': str(row['track_key']),
                'title': str(row['title'] or ''),
                'artist': str(row['artist'] or ''),
                'hour': str(row['played_hour']),
                'plays': int(row['plays']),
            }
            for row in rows
        ]

    def play_years(self, user_id: int, offset_minutes: int = 0) -> list[int]:
        """The years *user_id* has plays in, oldest first, in the
        viewer's days (UTC + *offset_minutes*), in one query.

        A play's year is its UTC year, except within *offset_minutes* of
        the UTC new year: a play at 23:30 UTC on 31 December is already
        the next year east of UTC+0:30, one at 00:30 UTC on 1 January
        still the year before west of UTC-0:30.
        """

        offset = timedelta(minutes=int(offset_minutes))
        # Where the viewer's year starts, as the month-to-second part of
        # a UTC stamp (``'12-31T23:00:00'`` for UTC+1).
        start = (datetime(2001, 1, 1, tzinfo=timezone.utc) - offset).strftime(
            '%m-%dT%H:%M:%S'
        )
        # Nothing sorts before '' or after '13': a bound that never hits.
        late = start if offset > timedelta(0) else '13'
        early = start if offset < timedelta(0) else ''
        rest = self._sorted('substr(played_at, 6, 14)')
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT DISTINCT CAST(substr(played_at, 1, 4) AS INTEGER) '
                f'+ CASE WHEN {rest} >= ? THEN 1 WHEN {rest} < ? THEN -1 '
                'ELSE 0 END AS year FROM play_history WHERE user_id = ?',
                (late, early, int(user_id)),
            ).fetchall()
        return sorted(int(row['year']) for row in rows)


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
