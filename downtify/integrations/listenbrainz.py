"""Send each account's plays to ListenBrainz.

Every play Downtify counts (:class:`downtify.player.play_history.PlayHistory`
- the web player, the mobile apps and Subsonic apps connected to
Downtify) can also go to the account's own ListenBrainz profile, once
its owner saves a **user token** in Settings > Apps > ListenBrainz.
Each account has its own token, switch and queue: one person's plays
never go to someone else's profile.

**Navidrome sends my plays already** (``navidrome_sends``) is a second,
per-account answer: with it on, Downtify sends nothing, because the
person said Navidrome's own ListenBrainz scrobbling covers them. Plays
made in Downtify never go through Navidrome, so they are not sent by
either then - the settings card says so.

A play is queued (:meth:`ListenBrainz.note_play`) and a background
thread sends the queue, up to :data:`BATCH` listens a request. The
queue is kept in the account's entry of ``<data>/listenbrainz.json``,
so plays made while ListenBrainz (or the internet) is away are sent
later, oldest first, up to :data:`MAX_PENDING` kept. A refused token
(HTTP 401) stops sending for the account until a token is saved
again; a listen ListenBrainz calls invalid (HTTP 400) is dropped alone;
anything else waits :data:`RETRY_SECONDS` and tries again.

A play counts with its title and artist (no title, no listen), its
album and length when known, and when it was played - plays the apps
send late keep their own time.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import httpx
from loguru import logger

#: The official ListenBrainz API. A self-hosted server that speaks the
#: same API (ListenBrainz itself, Maloja, Koito...) can be set instead.
DEFAULT_SERVER = 'https://api.listenbrainz.org'
#: Listens sent in one request (ListenBrainz takes up to 1000).
BATCH = 100
#: Listens kept waiting per account; the oldest go first past this.
MAX_PENDING = 5000
#: Waits after a failed send, longer each time in a row.
RETRY_SECONDS = (60, 300, 900, 3600)
#: How long a request may take.
TIMEOUT_SECONDS = 20
#: Longest token kept (ListenBrainz tokens are 36-character UUIDs).
MAX_TOKEN_LENGTH = 200
#: Longest text ListenBrainz is sent (it refuses huge fields).
MAX_TEXT = 500
#: The client name ListenBrainz shows next to each listen.
CLIENT_NAME = 'Downtify'

_TOKEN_RE = re.compile(r'^[A-Za-z0-9_.:-]+$')


class ListenBrainzError(Exception):
    """ListenBrainz couldn't be asked, or answered with an error."""


class InvalidToken(ListenBrainzError):
    """ListenBrainz refused the token."""


def clean_token(value: Any) -> str:
    """*value* as a token, ``''`` when it can't be one."""

    if not isinstance(value, str):
        return ''
    token = value.strip()
    if len(token) > MAX_TOKEN_LENGTH or not _TOKEN_RE.match(token):
        return ''
    return token


def clean_server(value: Any) -> str:
    """*value* as a server address (``http(s)://host[/path]``, no
    trailing slash), ``''`` for the default or when it can't be one."""

    if not isinstance(value, str):
        return ''
    server = value.strip().rstrip('/')
    if not server or server == DEFAULT_SERVER:
        return ''
    if not re.match(r'^https?://[^\s/?#]+(/[^\s?#]*)?$', server):
        return ''
    return server[:300]


def _short(value: Any) -> str:
    return str(value or '').strip()[:MAX_TEXT]


def listen_from(
    play: dict[str, Any],
    when: Optional[datetime] = None,
    version: str = '',
) -> Optional[dict[str, Any]]:
    """One ListenBrainz listen for *play* (a
    :func:`downtify.player.play_history.play_row`) played at *when*
    (now when ``None``); ``None`` without a title or an artist."""

    title = _short(play.get('title'))
    artist = _short(play.get('artist'))
    if not title or not artist:
        return None
    moment = when or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    info: dict[str, Any] = {
        'media_player': CLIENT_NAME,
        'submission_client': CLIENT_NAME,
    }
    if version:
        info['submission_client_version'] = version
    seconds = int(play.get('seconds') or 0)
    if seconds > 0:
        info['duration_ms'] = seconds * 1000
    meta: dict[str, Any] = {
        'artist_name': artist,
        'track_name': title,
        'additional_info': info,
    }
    album = _short(play.get('album'))
    if album:
        meta['release_name'] = album
    return {
        'listened_at': int(moment.timestamp()),
        'track_metadata': meta,
    }


# ── Talking to ListenBrainz ─────────────────────────────────────────────


def _request(
    method: str,
    server: str,
    path: str,
    token: str,
    body: Optional[dict[str, Any]] = None,
    client: Optional[httpx.Client] = None,
) -> httpx.Response:
    url = (server or DEFAULT_SERVER) + path
    headers = {'Authorization': f'Token {token}'}
    try:
        if client is not None:
            return client.request(method, url, headers=headers, json=body)
        with httpx.Client(timeout=TIMEOUT_SECONDS) as own:
            return own.request(method, url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise ListenBrainzError(
            f'Could not reach ListenBrainz: {exc}'
        ) from exc


def check_token(
    token: str, server: str = '', client: Optional[httpx.Client] = None
) -> str:
    """The ListenBrainz username *token* belongs to. Raises
    :class:`InvalidToken` when it is refused, :class:`ListenBrainzError`
    when ListenBrainz can't be asked."""

    res = _request('GET', server, '/1/validate-token', token, client=client)
    if res.status_code == 401:
        raise InvalidToken('ListenBrainz refused the token')
    if res.status_code >= 400:
        raise ListenBrainzError(f'ListenBrainz answered {res.status_code}')
    try:
        data = res.json()
    except ValueError as exc:
        raise ListenBrainzError('ListenBrainz sent something else') from exc
    if not data.get('valid'):
        raise InvalidToken('ListenBrainz refused the token')
    return str(data.get('user_name') or '')


def submit(
    token: str,
    listens: list[dict[str, Any]],
    server: str = '',
    client: Optional[httpx.Client] = None,
) -> None:
    """Send *listens* (one request). Raises :class:`InvalidToken` on a
    401, :class:`ListenBrainzError` otherwise (``status`` set when
    ListenBrainz answered)."""

    body = {
        'listen_type': 'single' if len(listens) == 1 else 'import',
        'payload': listens,
    }
    res = _request(
        'POST', server, '/1/submit-listens', token, body, client=client
    )
    if res.status_code == 401:
        raise InvalidToken('ListenBrainz refused the token')
    if res.status_code >= 400:
        error = ListenBrainzError(f'ListenBrainz answered {res.status_code}')
        error.status = res.status_code  # type: ignore[attr-defined]
        raise error


# ── The accounts and their queues ───────────────────────────────────────


def _blank() -> dict[str, Any]:
    return {
        'token': '',
        'server': '',
        'enabled': False,
        'navidrome_sends': False,
        'user_name': '',
        'refused': False,
        'sent': 0,
        'last_sent': '',
        'last_error': '',
        'pending': [],
    }


def _now_stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class ListenBrainz:
    """Each account's token, switches and listens waiting to be sent,
    in one JSON file; :meth:`start` sends them in the background."""

    def __init__(
        self,
        path: str | Path,
        *,
        version: str = '',
        sender: Optional[Callable[..., None]] = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.path = Path(path)
        self.version = version
        self._submit = sender or submit
        self._clock = clock
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._failures: dict[str, int] = {}
        self._wait_until: dict[str, float] = {}
        self._data = self._load()

    # Storage

    def _load(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return {'accounts': {}}
        except (OSError, ValueError):
            logger.warning('ListenBrainz: could not read {}', self.path)
            return {'accounts': {}}
        accounts = raw.get('accounts') if isinstance(raw, dict) else None
        if not isinstance(accounts, dict):
            return {'accounts': {}}
        clean: dict[str, Any] = {}
        for key, entry in accounts.items():
            if not str(key).isdigit() or not isinstance(entry, dict):
                continue
            merged = {**_blank(), **entry}
            if not isinstance(merged['pending'], list):
                merged['pending'] = []
            clean[str(key)] = merged
        return {'accounts': clean}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self._data), encoding='utf-8')
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, self.path)

    def _account(self, user_id: int) -> dict[str, Any]:
        return self._data['accounts'].setdefault(str(int(user_id)), _blank())

    # What the settings card shows

    def status(self, user_id: int) -> dict[str, Any]:
        """The account's settings and state; the token only as its
        last four characters."""

        with self._lock:
            entry = self._data['accounts'].get(str(int(user_id))) or _blank()
            token = entry['token']
            return {
                'enabled': bool(entry['enabled']),
                'navidrome_sends': bool(entry['navidrome_sends']),
                'token_set': bool(token),
                'token_hint': token[-4:] if token else '',
                'server': entry['server'],
                'default_server': DEFAULT_SERVER,
                'user_name': entry['user_name'],
                'refused': bool(entry['refused']),
                'sending': self._sends(entry),
                'sent': int(entry['sent'] or 0),
                'last_sent': entry['last_sent'],
                'last_error': entry['last_error'],
                'pending': len(entry['pending']),
            }

    @staticmethod
    def _sends(entry: dict[str, Any]) -> bool:
        return bool(
            entry['enabled']
            and entry['token']
            and not entry['navidrome_sends']
            and not entry['refused']
        )

    # Changing the settings

    def set_token(
        self, user_id: int, token: str, user_name: str = '', server: str = ''
    ) -> None:
        """Save a checked *token* (``''`` removes it and the queue)."""

        with self._lock:
            entry = self._account(user_id)
            entry['token'] = token
            entry['user_name'] = user_name if token else ''
            entry['server'] = server
            entry['refused'] = False
            entry['last_error'] = ''
            if not token:
                entry['pending'] = []
                entry['enabled'] = False
            elif not entry['enabled']:
                # Saving a token is asking for plays to be sent.
                entry['enabled'] = True
            self._failures.pop(str(int(user_id)), None)
            self._wait_until.pop(str(int(user_id)), None)
            self._save()
        self._wake.set()

    def set_switches(
        self,
        user_id: int,
        *,
        enabled: Optional[bool] = None,
        navidrome_sends: Optional[bool] = None,
    ) -> None:
        with self._lock:
            entry = self._account(user_id)
            if enabled is not None:
                entry['enabled'] = bool(enabled)
            if navidrome_sends is not None:
                entry['navidrome_sends'] = bool(navidrome_sends)
            if not self._sends(entry):
                # Plays waiting when sending stops are not sent later:
                # the person chose not to send them.
                entry['pending'] = []
            self._save()
        self._wake.set()

    def remove_user(self, user_id: int) -> None:
        """Forget a deleted account's token and queue."""

        with self._lock:
            if self._data['accounts'].pop(str(int(user_id)), None):
                self._save()

    # Plays

    def note_play(
        self,
        user_id: int,
        play: dict[str, Any],
        when: Optional[datetime] = None,
    ) -> bool:
        """Queue one play the account just made; ``False`` when the
        account doesn't send (or the play has no title)."""

        listen = listen_from(play, when, self.version)
        if listen is None:
            return False
        with self._lock:
            entry = self._data['accounts'].get(str(int(user_id)))
            if entry is None or not self._sends(entry):
                return False
            pending = entry['pending']
            pending.append(listen)
            if len(pending) > MAX_PENDING:
                del pending[: len(pending) - MAX_PENDING]
            self._save()
        self._wake.set()
        return True

    def send_pending(self, client: Optional[httpx.Client] = None) -> int:
        """Send what every account has waiting (whose wait after a
        failure is over); how many listens went."""

        sent = 0
        with self._lock:
            keys = [
                key
                for key, entry in self._data['accounts'].items()
                if entry['pending'] and self._sends(entry)
            ]
        for key in keys:
            if self._clock() < self._wait_until.get(key, 0.0):
                continue
            sent += self._send_account(key, client)
        return sent

    def _send_account(self, key: str, client: Optional[httpx.Client]) -> int:
        sent = 0
        while True:
            if self._clock() < self._wait_until.get(key, 0.0):
                return sent
            with self._lock:
                entry = self._data['accounts'].get(key)
                if not entry or not self._sends(entry):
                    return sent
                batch = list(entry['pending'][:BATCH])
                token, server = entry['token'], entry['server']
            if not batch:
                return sent
            try:
                self._submit(token, batch, server, client=client)
            except InvalidToken:
                self._note_refused(key)
                return sent
            except ListenBrainzError as exc:
                status = getattr(exc, 'status', 0)
                if status == 400 and len(batch) > 1:
                    # One bad listen spoils the request: send them one
                    # by one so only that one is dropped.
                    sent += self._send_one_by_one(key, batch, client)
                    continue
                if status == 400:
                    logger.warning(
                        'ListenBrainz refused a listen of {} by {}; dropped',
                        batch[0]['track_metadata'].get('track_name'),
                        batch[0]['track_metadata'].get('artist_name'),
                    )
                    self._drop(key, batch, counted=False)
                    continue
                self._note_failure(key, str(exc))
                return sent
            self._drop(key, batch, counted=True)
            sent += len(batch)

    def _send_one_by_one(
        self,
        key: str,
        batch: list[dict[str, Any]],
        client: Optional[httpx.Client],
    ) -> int:
        sent = 0
        for listen in batch:
            with self._lock:
                entry = self._data['accounts'].get(key)
                if not entry or not self._sends(entry):
                    return sent
                token, server = entry['token'], entry['server']
            try:
                self._submit(token, [listen], server, client=client)
            except InvalidToken:
                self._note_refused(key)
                return sent
            except ListenBrainzError as exc:
                if getattr(exc, 'status', 0) != 400:
                    self._note_failure(key, str(exc))
                    return sent
                self._drop(key, [listen], counted=False)
                continue
            self._drop(key, [listen], counted=True)
            sent += 1
        return sent

    def _drop(
        self, key: str, listens: list[dict[str, Any]], *, counted: bool
    ) -> None:
        with self._lock:
            entry = self._data['accounts'].get(key)
            if not entry:
                return
            for listen in listens:
                try:
                    entry['pending'].remove(listen)
                except ValueError:
                    pass
            if counted:
                entry['sent'] = int(entry['sent'] or 0) + len(listens)
                entry['last_sent'] = _now_stamp()
                entry['last_error'] = ''
            self._failures.pop(key, None)
            self._wait_until.pop(key, None)
            self._save()

    def _note_refused(self, key: str) -> None:
        with self._lock:
            entry = self._data['accounts'].get(key)
            if entry:
                entry['refused'] = True
                entry['last_error'] = 'ListenBrainz refused the token'
                self._save()
        logger.warning(
            'ListenBrainz refused the token of user {}; not sending until '
            'a new one is saved',
            key,
        )

    def _note_failure(self, key: str, error: str) -> None:
        count = self._failures.get(key, 0)
        wait = RETRY_SECONDS[min(count, len(RETRY_SECONDS) - 1)]
        self._failures[key] = count + 1
        self._wait_until[key] = self._clock() + wait
        with self._lock:
            entry = self._data['accounts'].get(key)
            if entry:
                entry['last_error'] = error
                self._save()
        logger.info(
            'ListenBrainz: {}; trying again in {} s (user {})',
            error,
            wait,
            key,
        )

    # The background sender

    def start(self) -> None:
        """Send waiting listens in a daemon thread, now and whenever a
        play comes in (and every minute, for retries)."""

        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name='listenbrainz', daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def _run(self) -> None:
        with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
            while not self._stop.is_set():
                self._wake.clear()
                try:
                    self.send_pending(client)
                except Exception:
                    logger.opt(exception=True).warning(
                        'ListenBrainz: sending failed'
                    )
                self._wake.wait(60)
