"""Whether Deezer still lets Downtify use its public API.

Deezer said on its community forum (2026-12-19) that it closes
developers.deezer.com and ends *unauthenticated* access to the public
API (``api.deezer.com``) in January 2027, without a date or a
replacement. Downtify reads that API without a key for search, charts,
pasted links, artist watches, album tracklists, ISRC codes, artist
photos and star ratings, so on that day all of those start failing.

This module tells that apart from an ordinary hiccup, so each feature
can say "Deezer closed its public API" instead of looking empty or
failing over and over:

* :func:`shut_status` / :func:`shut_error` - an answer that says "you
  need to sign in": HTTP 401, 403 or 410, or Deezer's ``OAuthException``
  (codes 200 "permission" and 300 "token"). A keyless request never got
  one of those before.
* :func:`note_shut` - after :data:`STRIKES` of them in a row (with no
  real answer in between) Deezer counts as closed: one ``deezer``
  notification, :func:`status` says so (the page shows a notice) and
  :func:`before_request` stops asking Deezer.
* Once an hour (:data:`RETRY_SECONDS`) one request is let through to
  see whether Deezer answers again; :func:`note_ok` (any real answer)
  opens it again, with a second notification.

A network failure (Deezer can't be reached at all) changes nothing
here: that's the old "Could not reach Deezer", for an outage or a
missing connection as much as a shutdown.

The state lives in this process only: after a restart, the first two
refusals find it again.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any, Optional

from loguru import logger

#: The message every Deezer feature shows while it's closed.
MESSAGE = 'Deezer has closed its public API'
#: What opening a Deezer link says while it's closed (HTTP 410, see
#: ``downtify/web/app.py``): nothing else can tell what a Deezer id is.
LINK_MESSAGE = (
    'Deezer has closed its public API, so Deezer links no longer open. Use '
    'a Spotify or YouTube Music link instead, or search by name.'
)
#: Answers in a row that mean "sign in first" before Deezer counts as
#: closed: one alone could be a proxy or a passing block.
STRIKES = 2
#: While closed, how often one request is let through to see whether
#: Deezer answers again.
RETRY_SECONDS = 3600
#: HTTP statuses a keyless request never got before the shutdown.
SHUT_STATUSES = frozenset({401, 403, 410})
#: Deezer's own "sign in" error codes: 200 permission, 300 token.
SHUT_CODES = frozenset({200, 300})
SHUT_TYPE = 'OAuthException'
#: The notification event (``downtify.integrations.notifications``).
EVENT = 'deezer'


class DeezerClosed(ValueError):
    """Deezer no longer answers keyless requests (see the module doc).

    A :class:`ValueError`, like every other Deezer failure, so code that
    already copes with "Deezer did not answer" keeps working."""

    def __init__(self, message: str = MESSAGE) -> None:
        super().__init__(message)


_lock = threading.Lock()
_strikes = 0
_closed_since: Optional[float] = None
_last_try = 0.0
_clock = time.time


def shut_status(status_code: Any) -> bool:
    """Whether an HTTP status means "sign in first"."""

    return status_code in SHUT_STATUSES


def shut_error(error: Any) -> bool:
    """Whether an ``error`` object in a 200 reply means "sign in first"."""

    if not isinstance(error, dict):
        return False
    return error.get('type') == SHUT_TYPE or error.get('code') in SHUT_CODES


def closed() -> bool:
    """Whether Deezer counts as closed right now."""

    return _closed_since is not None


def _iso(moment: Optional[float]) -> Optional[str]:
    if moment is None:
        return None
    return datetime.fromtimestamp(moment, tz=timezone.utc).isoformat()


def status() -> dict[str, Any]:
    """What ``GET /api/deezer/status`` answers: ``closed``, ``since``
    (ISO time, or ``None``) and ``next_try`` (when Deezer is asked
    again, or ``None`` while it is open)."""

    with _lock:
        since = _closed_since
        next_try = _last_try + RETRY_SECONDS if since is not None else None
    return {
        'closed': since is not None,
        'since': _iso(since),
        'next_try': _iso(next_try),
    }


def before_request() -> None:
    """Raise :class:`DeezerClosed` instead of asking Deezer while it is
    closed, except for one request an hour (the one that finds out
    whether it answers again)."""

    global _last_try
    with _lock:
        if _closed_since is None:
            return
        now = _clock()
        if now - _last_try < RETRY_SECONDS:
            raise DeezerClosed()
        _last_try = now


def note_shut() -> bool:
    """Count an answer that means "sign in first"; whether Deezer now
    counts as closed (the caller then raises :class:`DeezerClosed`)."""

    global _strikes, _closed_since, _last_try
    with _lock:
        _strikes += 1
        if _closed_since is not None:
            return True
        if _strikes < STRIKES:
            return False
        _closed_since = _last_try = _clock()
    logger.warning(
        'Deezer refuses keyless requests: its public API counts as '
        'closed. Deezer features pause; asking again every {} minutes.',
        RETRY_SECONDS // 60,
    )
    _notify(
        'closed its public API',
        'Downtify uses YouTube Music, Apple Music and Spotify instead. '
        'Deezer links and playlists, the Deezer part of artist watches '
        'and star ratings are paused. Downtify asks Deezer again every '
        'hour.',
    )
    return True


def note_ok() -> None:
    """Count a real answer: Deezer is open (again)."""

    global _strikes, _closed_since
    if not _strikes and _closed_since is None:
        return
    with _lock:
        _strikes = 0
        reopened = _closed_since is not None
        _closed_since = None
    if reopened:
        logger.info('Deezer answers keyless requests again')
        _notify('answers again', 'Deezer features work again.')


def _notify(title: str, text: str) -> None:
    try:
        from downtify.integrations import notifications  # noqa: PLC0415

        notifications.emit(EVENT, title, text)
    except Exception:
        logger.opt(exception=True).debug('Deezer notification failed')


def reset() -> None:
    """Forget everything (tests)."""

    global _strikes, _closed_since, _last_try
    with _lock:
        _strikes = 0
        _closed_since = None
        _last_try = 0.0
