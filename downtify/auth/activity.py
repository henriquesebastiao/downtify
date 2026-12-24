"""What users do on the server: the activity log and who's playing what.

Admins see both in Settings > Activity (``GET /api/activity``,
``GET /api/activity/now``), much like a Jellyfin dashboard:

* :class:`ActivityLog` - a history kept in ``<data>/downtify_activity.db``:
  sign-ins (and failed ones), sign-outs, songs started, downloads asked
  for, likes, deleted files, tracks whose audio was replaced, apps paired and unpaired, accounts created,
  changed and deleted, settings saved. Entries older than
  :data:`RETENTION_DAYS` are dropped.
* :class:`NowPlaying` - kept in memory: what each browser tab and app is
  playing right now, from the reports players send to
  ``POST /api/activity/playback`` while they play. A player that stops
  reporting drops off after :data:`NOW_PLAYING_TIMEOUT` seconds. A
  player may add its queue to the report; :meth:`NowPlaying.sessions`
  hands a user their own players, so another device can continue where
  one of them is (``GET /api/playback/sessions``).
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
from contextlib import AbstractContextManager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database

#: How long entries are kept.
RETENTION_DAYS = 90
#: A player that hasn't reported for this long isn't playing any more.
NOW_PLAYING_TIMEOUT = 90
#: Longest page of entries one request gets.
MAX_PAGE = 200
#: Most songs of a player's queue kept (around the one playing).
MAX_QUEUE = 500
#: Songs kept before the one playing when a queue is cut to MAX_QUEUE.
QUEUE_HISTORY = 50

#: What entries record (``kind``).
KINDS = (
    'login',
    'login_failed',
    'logout',
    'playback',
    'download',
    'like',
    'unlike',
    'delete',
    'audio_replaced',
    'album_compilation',
    'lyrics_offset',
    'library_hidden',
    'library_shown',
    'device_paired',
    'device_unpaired',
    'user_created',
    'user_updated',
    'user_deleted',
    'password_changed',
    'settings_changed',
)

_PRUNE_EVERY = 500


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clip(value: Any, length: int) -> str:
    return str(value or '')[:length]


def describe_user_agent(user_agent: str) -> str:
    """``Firefox on Linux``-style label for a browser, or ``''``."""

    ua = user_agent or ''
    browser = ''
    for name, pattern in (
        ('Edge', r'Edg/'),
        ('Opera', r'OPR/'),
        ('Firefox', r'Firefox/'),
        ('Chrome', r'Chrome/'),
        ('Safari', r'Safari/'),
    ):
        if re.search(pattern, ua):
            browser = name
            break
    system = ''
    for name, pattern in (
        ('Android', r'Android'),
        ('iOS', r'iPhone|iPad'),
        ('Windows', r'Windows'),
        ('macOS', r'Mac OS X'),
        ('Linux', r'Linux'),
    ):
        if re.search(pattern, ua):
            system = name
            break
    if browser and system:
        return f'{browser} on {system}'
    return browser or system


def track_label(track: dict[str, Any]) -> str:
    """``Artist - Title`` (or whichever of the two is known)."""

    title = str(track.get('title') or '').strip()
    artist = str(track.get('artist') or '').strip()
    if title and artist:
        return f'{artist} - {title}'
    return title or artist or str(track.get('file') or '').strip()


class ActivityLog:
    """The history of what users did, newest first."""

    def __init__(self, db_path: str | Path | Database) -> None:
        self.db = as_database(db_path, 'activity')
        self._path = None if self.db.path is None else str(self.db.path)
        self._lock = threading.Lock()
        self._since_prune = 0
        if self.db.dialect is Dialect.SQLITE:
            self._init_db()
        self.prune()

    def _init_db(self) -> None:
        # SQLite only: on PostgreSQL the migration made this schema.
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    at TEXT NOT NULL,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    username TEXT NOT NULL DEFAULT '',
                    kind TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    detail_json TEXT NOT NULL DEFAULT '{}',
                    client TEXT NOT NULL DEFAULT '',
                    ip TEXT NOT NULL DEFAULT ''
                )
            """)
            conn.execute(
                'CREATE INDEX IF NOT EXISTS activity_user '
                'ON activity (user_id, id)'
            )

    def _connect(self) -> AbstractContextManager[Connection]:
        return self.db.connect()

    def record(
        self,
        kind: str,
        *,
        user_id: int = 0,
        username: str = '',
        summary: str = '',
        detail: Optional[dict[str, Any]] = None,
        client: str = '',
        ip: str = '',
    ) -> None:
        """Add an entry. *summary* is the one line shown for it (a song,
        a file, a username); *detail* anything else worth keeping."""

        with self._connect() as conn:
            conn.execute(
                'INSERT INTO activity (at, user_id, username, kind, '
                'summary, detail_json, client, ip) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    _now().isoformat(),
                    int(user_id or 0),
                    _clip(username, 64),
                    _clip(kind, 32),
                    _clip(summary, 300),
                    json.dumps(detail or {})[:4000],
                    _clip(client, 100),
                    _clip(ip, 64),
                ),
            )
        with self._lock:
            self._since_prune += 1
            due = self._since_prune >= _PRUNE_EVERY
            if due:
                self._since_prune = 0
        if due:
            self.prune()

    def entries(
        self,
        *,
        limit: int = 100,
        before: int = 0,
        user_id: int = 0,
        kinds: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """A page of entries, newest first: ``{entries, next}`` - pass
        ``next`` as *before* for the page after (``0`` at the end)."""

        limit = max(1, min(int(limit), MAX_PAGE))
        where = ['1 = 1']
        args: list[Any] = []
        if before:
            where.append('id < ?')
            args.append(int(before))
        if user_id:
            where.append('user_id = ?')
            args.append(int(user_id))
        if kinds:
            where.append(f'kind IN ({", ".join("?" for _ in kinds)})')
            args.extend(kinds)
        with self._connect() as conn:
            rows = conn.execute(
                f'SELECT * FROM activity WHERE {" AND ".join(where)} '
                'ORDER BY id DESC LIMIT ?',
                (*args, limit + 1),
            ).fetchall()
        entries = [self._entry(row) for row in rows[:limit]]
        more = len(rows) > limit
        return {
            'entries': entries,
            'next': entries[-1]['id'] if more and entries else 0,
        }

    @staticmethod
    def _entry(row: Any) -> dict[str, Any]:
        try:
            detail = json.loads(row['detail_json'])
        except ValueError:
            detail = {}
        return {
            'id': int(row['id']),
            'at': row['at'],
            'user_id': int(row['user_id']),
            'username': row['username'],
            'kind': row['kind'],
            'summary': row['summary'],
            'detail': detail,
            'client': row['client'],
            'ip': row['ip'],
        }

    def prune(self, days: int = RETENTION_DAYS) -> int:
        cutoff = (_now() - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            return conn.execute(
                'DELETE FROM activity WHERE at < ?', (cutoff,)
            ).rowcount


class NowPlaying:
    """What each player is playing, from its reports. In memory only."""

    def __init__(self, timeout: float = NOW_PLAYING_TIMEOUT) -> None:
        self._timeout = timeout
        self._lock = threading.Lock()
        # (user_id, player key) -> entry
        self._players: dict[tuple[int, str], dict[str, Any]] = {}

    def report(
        self,
        *,
        user_id: int,
        username: str,
        player: str,
        client: str,
        state: str,
        track: dict[str, Any],
        position: float = 0.0,
        ip: str = '',
        queue: Optional[dict[str, Any]] = None,
        volume: Optional[float] = None,
    ) -> bool:
        """Note a player's report; whether it started a new song (the
        caller logs that). *state* ``stopped`` removes the player.
        *queue* (from :func:`clean_queue`) replaces the player's queue;
        ``None`` keeps the one it sent last. *volume* (from
        :func:`clean_volume`) is the player's own level; ``None`` (an
        older client) keeps the last one."""

        key = (int(user_id), player)
        now = time.monotonic()
        with self._lock:
            self._drop_stale(now)
            if state == 'stopped':
                self._players.pop(key, None)
                return False
            previous = self._players.get(key)
            song = str(track.get('track_id') or track.get('file') or '')
            started = previous is None or previous['song'] != song
            if queue is None and previous is not None:
                queue = previous['queue']
            if volume is None and previous is not None:
                volume = previous.get('volume')
            self._players[key] = {
                'user_id': int(user_id),
                'username': username,
                'client': client,
                'ip': ip,
                'song': song,
                'track': track,
                'paused': state == 'paused',
                'position': max(0.0, float(position or 0)),
                'queue': queue,
                'volume': volume,
                'seen': now,
                'started_at': (
                    _now().isoformat() if started else previous['started_at']
                ),
            }
        return started and state == 'playing'

    def _drop_stale(self, now: float) -> None:
        for key, entry in list(self._players.items()):
            if now - entry['seen'] > self._timeout:
                del self._players[key]

    def forget_user(self, user_id: int) -> None:
        with self._lock:
            for key in [k for k in self._players if k[0] == user_id]:
                del self._players[key]

    def active(self) -> list[dict[str, Any]]:
        """Players heard from lately, playing ones first."""

        now = time.monotonic()
        with self._lock:
            self._drop_stale(now)
            entries = [
                {
                    'user_id': e['user_id'],
                    'username': e['username'],
                    'client': e['client'],
                    'ip': e['ip'],
                    'track': e['track'],
                    'paused': e['paused'],
                    'position': e['position'],
                    'started_at': e['started_at'],
                    'seconds_ago': int(now - e['seen']),
                }
                for e in self._players.values()
            ]
        return sorted(
            entries, key=lambda e: (e['paused'], e['username'].lower())
        )

    def sessions(self, user_id: int) -> list[dict[str, Any]]:
        """*user_id*'s own players heard from lately, latest first, with
        their queue: what "Continue here" offers. ``position`` is where
        the player should be now (the one reported, plus the time since
        while playing); ``id`` is what ``POST /api/playback/transfer``
        takes, ``player`` the id the player reports itself as."""

        now = time.monotonic()
        user_id = int(user_id)
        with self._lock:
            self._drop_stale(now)
            found = [
                (key, entry)
                for key, entry in self._players.items()
                if key[0] == user_id
            ]
            found.sort(key=lambda item: item[1]['seen'], reverse=True)
            return [_session(key[1], entry, now) for key, entry in found]

    def session(self, user_id: int, key: str) -> Optional[dict[str, Any]]:
        """One of :meth:`sessions` (the player known as *key*), or
        ``None`` when *user_id* has no such player (any more)."""

        now = time.monotonic()
        with self._lock:
            self._drop_stale(now)
            entry = self._players.get((int(user_id), key))
            if entry is None:
                return None
            return _session(key, entry, now)


def clean_track(value: Any) -> dict[str, Any]:
    """The track a player reports, reduced to what's shown."""

    if not isinstance(value, dict):
        return {}
    track: dict[str, Any] = {
        key: _clip(value.get(key), 300)
        for key in ('title', 'artist', 'album', 'file', 'track_id', 'cover')
        if value.get(key)
    }
    try:
        duration = float(value.get('duration') or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration > 0:
        track['duration'] = round(duration, 1)
    return track


def _session(key: str, entry: dict[str, Any], now: float) -> dict[str, Any]:
    elapsed = now - entry['seen']
    position = entry['position']
    if not entry['paused']:
        position += elapsed
        duration = entry['track'].get('duration') or 0
        if duration:
            position = min(position, duration)
    queue = entry['queue']
    # Copies: the caller may fill in ids without touching what's kept.
    if queue and queue['items']:
        queue = {
            'items': [dict(item) for item in queue['items']],
            'index': queue['index'],
        }
    else:
        queue = None
    session = {
        'id': key,
        'player': key.split(':', 1)[-1],
        'client': entry['client'],
        'track': dict(entry['track']),
        'paused': entry['paused'],
        'position': round(position, 1),
        'queue': queue,
        'started_at': entry['started_at'],
        'seconds_ago': int(elapsed),
    }
    if entry.get('volume') is not None:
        session['volume'] = entry['volume']
    return session


def clean_volume(value: Any) -> Optional[float]:
    """The volume a player reports: a number from 0 (silent) to 1 (full),
    kept to four decimals (it is a gain: at a low level a hundredth is a
    big step of the slider); ``None`` for anything else (a client that
    does not say)."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return round(min(1.0, max(0.0, float(value))), 4)


def clean_queue(value: Any) -> Optional[dict[str, Any]]:
    """The queue a player reports, ``{items, index}``: its songs (as
    :func:`clean_track` keeps them, those without ``file`` or
    ``track_id`` dropped) and which one plays. A long queue is cut to
    :data:`MAX_QUEUE` songs around that one. ``None`` when the report
    has none (the player keeps the queue it sent before); an empty
    ``items`` clears it."""

    if not isinstance(value, dict) or not isinstance(value.get('items'), list):
        return None
    try:
        index = int(value.get('index', -1))
    except (TypeError, ValueError):
        index = -1
    items: list[dict[str, Any]] = []
    for position, raw in enumerate(value['items']):
        track = clean_track(raw)
        if track.get('file') or track.get('track_id'):
            items.append(track)
        elif position < index:
            index -= 1
    if not 0 <= index < len(items):
        index = 0 if items else -1
    if len(items) > MAX_QUEUE:
        start = max(0, min(index - QUEUE_HISTORY, len(items) - MAX_QUEUE))
        items = items[start : start + MAX_QUEUE]
        index -= start
    return {'items': items, 'index': index}
