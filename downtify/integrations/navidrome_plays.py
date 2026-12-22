"""Navidrome's own play history in Stats and Your year in music.

Someone who listens in a Navidrome client plays little in Downtify
itself, so their Stats page and **Your year in music** stay nearly empty.
Navidrome keeps every play with its time since 0.59 and answers them
from its own API since 0.64 (``GET /api/scrobble``, the signed-in
account's only); :class:`NavidromePlays` adds them to
:class:`downtify.player.play_history.PlayHistory`.

They are the plays of the login in Settings > Navidrome, which is one
person's: one account gets them, the admin who turned it on (off by
default). Another admin can't turn it on until they turn it off.

A sync reads the plays since the last one *and* the
:data:`LOOK_BACK_SECONDS` before it: a phone that was offline sends its
plays late, under the time they were made. A play is known by its time and
song (:func:`play_id_for`), so reading one again never adds it twice, and
one Downtify counted itself is left out
(:meth:`~downtify.player.play_history.PlayHistory.import_plays`).

**Clear statistics** sets a floor (:meth:`NavidromePlays.note_cleared`):
plays from before it are never read again, so what was cleared stays
cleared. The state is ``<data>/navidrome_plays.json``; it never holds the
login.

The request shapes follow Rewind (https://github.com/giomustcode/navidrome-rewind,
MIT, Copyright (c) 2026 Rewind contributors), whose story Your year in
music plays.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
from loguru import logger

from downtify.integrations.navidrome import (
    NavidromeClient,
    listening_client,
)
from downtify.library.catalog import album_artist_of
from downtify.player.play_history import PlayHistory, play_row, stamp

#: How often the plays are read.
SYNC_SECONDS = 30 * 60
#: Read again before the last sync, for plays sent late.
LOOK_BACK_SECONDS = 30 * 24 * 3600
#: Plays asked for at once.
PAGE = 5000
#: Songs asked for at once (their ids go in the address).
SONG_BATCH = 80
#: What a play from Navidrome's ``play_id`` starts with.
PLAY_ID_PREFIX = 'nd:'

#: Error codes the page has words for (``navidromePlays.errors``).
UNREACHABLE = 'unreachable'
LOGIN = 'login'
TOO_OLD = 'too_old'
BAD_ANSWER = 'bad_answer'
NOT_SET_UP = 'not_set_up'


class NavidromePlaysError(Exception):
    """Navidrome's plays can't be read; ``code`` says why."""

    def __init__(self, code: str, detail: str = '') -> None:
        super().__init__(detail or code)
        self.code = code


class AlreadyUsed(Exception):
    """Another account has the plays of this Navidrome login."""


def play_id_for(submitted: int, media_id: str) -> str:
    """A Navidrome play's ``play_id``: its time and song rather than
    Navidrome's row number, which starts over with a new database."""

    return f'{PLAY_ID_PREFIX}{submitted}:{media_id}'


def song_play(song: dict[str, Any]) -> dict[str, Any]:
    """The :func:`~downtify.player.play_history.play_row` of a Navidrome
    song, under the artist the Library files it under."""

    participants = song.get('participants')
    names = (
        participants.get('artist') if isinstance(participants, dict) else None
    )
    first = names[0] if isinstance(names, list) and names else None
    artist = first.get('name') if isinstance(first, dict) else None
    return play_row(
        artist=album_artist_of({
            'album_artist': song.get('albumArtist'),
            'artist': artist or song.get('artist'),
        }),
        title=song.get('title'),
        album=song.get('album'),
        genre=song.get('genre'),
        seconds=song.get('duration'),
    )


class NavidromeApi:
    """Navidrome's own API (not Subsonic's), signed in as *client*'s
    account."""

    def __init__(self, client: NavidromeClient, http: httpx.Client) -> None:
        self.base = client.base_url
        self.username = client.username
        self.password = client.password
        self.http = http
        self.token = ''

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self.http.request(
                method, f'{self.base}{path}', follow_redirects=True, **kwargs
            )
        except httpx.HTTPError as exc:
            raise NavidromePlaysError(UNREACHABLE, type(exc).__name__) from exc

    def login(self) -> None:
        resp = self._send(
            'POST',
            '/auth/login',
            json={'username': self.username, 'password': self.password},
        )
        if resp.status_code in {401, 403}:
            raise NavidromePlaysError(LOGIN)
        if resp.status_code >= 500 or resp.status_code == 429:
            raise NavidromePlaysError(UNREACHABLE, f'HTTP {resp.status_code}')
        try:
            token = resp.json().get('token')
        except (ValueError, AttributeError):
            token = None
        if resp.status_code != 200 or not token:
            raise NavidromePlaysError(BAD_ANSWER, 'no token')
        self.token = str(token)

    def _rows(self, path: str, params: Any) -> list[dict[str, Any]]:
        resp = self._send(
            'GET',
            path,
            params=params,
            headers={'x-nd-authorization': f'Bearer {self.token}'},
        )
        if resp.status_code == 404 and path == '/api/scrobble':
            raise NavidromePlaysError(TOO_OLD)
        if resp.status_code in {401, 403}:
            raise NavidromePlaysError(LOGIN)
        if resp.status_code != 200:
            raise NavidromePlaysError(UNREACHABLE, f'HTTP {resp.status_code}')
        # Navidrome refreshes the token with each answer.
        fresh = resp.headers.get('x-nd-authorization', '')
        if fresh:
            self.token = fresh.removeprefix('Bearer ').strip()
        try:
            rows = resp.json()
        except ValueError as exc:
            raise NavidromePlaysError(BAD_ANSWER, 'not JSON') from exc
        if rows is None:
            return []
        if not isinstance(rows, list):
            raise NavidromePlaysError(BAD_ANSWER, 'not a list')
        return [row for row in rows if isinstance(row, dict)]

    def scrobbles(self, since: int, until: int) -> list[tuple[int, str]]:
        """``(when, song id)`` of each play from *since* to *until* (both
        counted, Unix seconds), oldest first."""

        plays: list[tuple[int, str]] = []
        start = 0
        while True:
            rows = self._rows(
                '/api/scrobble',
                {
                    'from': since,
                    'to': until,
                    '_sort': 'submission_time',
                    '_order': 'ASC',
                    '_start': start,
                    '_end': start + PAGE,
                },
            )
            for row in rows:
                media_id = str(row.get('mediaFileId') or '')
                try:
                    when = int(row.get('submissionTime') or 0)
                except (TypeError, ValueError):
                    continue
                if media_id and since <= when <= until:
                    plays.append((when, media_id))
            if len(rows) < PAGE:
                return plays
            start += PAGE

    def songs(self, ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        """The songs Navidrome still knows among *ids*, by id."""

        wanted = list(dict.fromkeys(ids))
        found: dict[str, dict[str, Any]] = {}
        for at in range(0, len(wanted), SONG_BATCH):
            batch = wanted[at : at + SONG_BATCH]
            for song in self._rows(
                '/api/song',
                [
                    ('_start', 0),
                    ('_end', len(batch)),
                    *(('id', media_id) for media_id in batch),
                ],
            ):
                found[str(song.get('id') or '')] = song
        return found


def _blank() -> dict[str, Any]:
    return {
        'user_id': 0,
        'login': '',
        'synced_to': 0,
        'last_checked': None,
        'added': 0,
        'error': '',
        #: account id -> when it cleared its statistics (Unix seconds)
        'floors': {},
    }


class NavidromePlays:
    """Reads the plays in the background (:meth:`start`) for the account
    that turned it on."""

    def __init__(
        self,
        path: str | Path,
        history: PlayHistory,
        settings: Callable[[], dict[str, Any]],
        *,
        allowed: Callable[[int], bool] = bool,
        http: Callable[[], httpx.Client] = lambda: httpx.Client(timeout=60),
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(path)
        self.history = history
        self._settings = settings
        self._allowed = allowed
        self._http = http
        self._clock = clock
        #: Guards the state and every write to the play history.
        self._lock = threading.RLock()
        #: One sync at a time.
        self._syncing = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._data = self._load()

    # Storage

    def _load(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return _blank()
        except (OSError, ValueError):
            logger.warning('Navidrome plays: could not read {}', self.path)
            return _blank()
        if not isinstance(raw, dict):
            return _blank()
        data = {
            key: raw.get(key)
            if isinstance(raw.get(key), type(value))
            else value
            for key, value in _blank().items()
        }
        if isinstance(raw.get('last_checked'), str):
            data['last_checked'] = raw['last_checked']
        return data

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self._data), encoding='utf-8')
        os.replace(tmp, self.path)

    def _client(self) -> Optional[NavidromeClient]:
        return listening_client(self._settings() or {})

    # What the page shows and sets

    def status(self, user_id: int) -> dict[str, Any]:
        client = self._client()
        with self._lock:
            owner = self._data['user_id']
            mine = bool(owner) and owner == int(user_id)
            return {
                'configured': client is not None,
                'enabled': mine,
                'other_account': bool(owner) and not mine,
                'navidrome_user': client.username if client else '',
                'syncing': mine and self._syncing.locked(),
                'last_checked': self._data['last_checked'] if mine else None,
                'added': self._data['added'] if mine else 0,
                'error': self._data['error'] if mine else '',
            }

    def set_enabled(self, user_id: int, enabled: bool) -> None:
        """Turn it on or off for *user_id*. Off keeps the plays already
        added. :class:`AlreadyUsed` when another account has it on."""

        with self._lock:
            owner = self._data['user_id']
            if owner and owner != int(user_id):
                if not enabled:
                    return
                raise AlreadyUsed
            if enabled == bool(owner):
                return
            self._data = {
                **_blank(),
                'floors': self._data['floors'],
                'user_id': int(user_id) if enabled else 0,
            }
            self._save()
        if enabled:
            self._wake.set()

    def note_cleared(self, user_id: int) -> int:
        """**Clear statistics**: forget *user_id*'s plays, and never read
        the ones made until now again. How many there were."""

        with self._lock:
            self._data['floors'][str(int(user_id))] = int(self._clock()) + 1
            self._save()
            return self.history.clear(user_id)

    def remove_user(self, user_id: int) -> None:
        """A deleted account."""

        with self._lock:
            self._data['floors'].pop(str(int(user_id)), None)
            if self._data['user_id'] == int(user_id):
                self._data = {**_blank(), 'floors': self._data['floors']}
            self._save()

    # Reading

    def sync(self, *, wait: bool = True) -> int:
        """Read what is new; how many plays were added. ``0`` when off,
        or - without *wait* - when a sync is running already. What went
        wrong is kept for :meth:`status`, never raised."""

        if not self._syncing.acquire(blocking=wait):
            return 0
        try:
            return self._sync()
        finally:
            self._syncing.release()

    def _sync(self) -> int:
        with self._lock:
            user_id = self._data['user_id']
        if not user_id or not self._allowed(user_id):
            return 0
        added = 0
        error = ''
        try:
            added = self._read(user_id)
        except NavidromePlaysError as exc:
            error = exc.code
            logger.info('Navidrome plays: not read ({}: {})', exc.code, exc)
        with self._lock:
            if self._data['user_id'] != user_id:
                return added
            self._data['error'] = error
            self._data['last_checked'] = datetime.now(timezone.utc).isoformat(
                timespec='seconds'
            )
            self._save()
        if added:
            logger.info('Navidrome plays: {} added', added)
        return added

    def _read(self, user_id: int) -> int:
        client = self._client()
        if client is None:
            raise NavidromePlaysError(NOT_SET_UP)
        login = f'{client.username}@{client.base_url}'
        now = int(self._clock())
        with self._lock:
            # Another login: its plays from the start.
            last = (
                self._data['synced_to'] if self._data['login'] == login else 0
            )
            since = max(last - LOOK_BACK_SECONDS, self._floor(user_id), 0)
        known = self.history.play_ids(
            user_id,
            PLAY_ID_PREFIX,
            stamp(datetime.fromtimestamp(since, timezone.utc)),
        )
        with self._http() as http:
            api = NavidromeApi(client, http)
            api.login()
            plays = [
                (when, media_id)
                for when, media_id in api.scrobbles(since, now)
                if play_id_for(when, media_id) not in known
            ]
            songs = api.songs(media_id for _when, media_id in plays)
        rows = {media_id: song_play(song) for media_id, song in songs.items()}
        with self._lock:
            if self._data['user_id'] != user_id:
                return 0  # turned off meanwhile
            floor = self._floor(user_id)
            added = self.history.import_plays(
                user_id,
                [
                    (
                        rows[media_id],
                        datetime.fromtimestamp(when, timezone.utc),
                        play_id_for(when, media_id),
                    )
                    for when, media_id in plays
                    if media_id in rows and when >= floor
                ],
                PLAY_ID_PREFIX,
            )
            self._data['login'] = login
            self._data['synced_to'] = now
            self._data['added'] += added
            self._save()
        return added

    def _floor(self, user_id: int) -> int:
        return int(self._data['floors'].get(str(user_id)) or 0)

    # The background reader

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name='navidrome-plays', daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.sync()
            except Exception:
                logger.opt(exception=True).warning(
                    'Navidrome plays: reading failed'
                )
            self._wake.wait(SYNC_SECONDS)
