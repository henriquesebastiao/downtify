"""Waiting as long as Spotify asks when it says "too many requests".

A "Check all" reads many watches back to back, and Spotify answers a
burst like that with HTTP 429 and a ``Retry-After`` header. Each request
used to retry on its own after a second or two, ignoring the header, so
the rest of the run kept hitting Spotify while it was throttled and the
remaining watches failed.

:func:`get` is ``httpx.get`` for Spotify's hosts with one shared gate:

* a 429 holds back **every** Spotify request (all threads) for as long as
  ``Retry-After`` says (or a growing pause when it says nothing), then
  the request is tried again;
* a wait longer than :data:`MAX_WAIT_SECONDS` is not slept through: the
  request fails at once with :class:`SpotifyRateLimited`, as does any
  other request until that time, and a later check picks it up.
"""

from __future__ import annotations

import email.utils
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import httpx
from loguru import logger

#: Longest pause slept through inside one request; Spotify can ask for
#: hours, which fails the request instead of holding a download slot.
MAX_WAIT_SECONDS = 120.0
#: Pause after a 429 without a usable ``Retry-After``; doubles each time.
DEFAULT_WAIT_SECONDS = 5.0
#: Tries of one request (the first and the retries after a 429).
ATTEMPTS = 4

_lock = threading.Lock()
_resume_at = 0.0
_misses = 0
_limited = 0

_clock: Callable[[], float] = time.monotonic
_sleep: Callable[[float], None] = time.sleep


class SpotifyRateLimited(httpx.HTTPError):
    """Spotify asked Downtify to wait longer than it waits in a request."""

    def __init__(self, seconds: float) -> None:
        minutes = max(1, round(seconds / 60))
        super().__init__(
            'Spotify is limiting requests; trying again in about '
            f'{minutes} minute{"s" if minutes != 1 else ""}'
        )
        self.seconds = seconds


def retry_after_seconds(
    value: Optional[str], now: Optional[datetime] = None
) -> Optional[float]:
    """Seconds a ``Retry-After`` value asks for (a number or an HTTP
    date), ``None`` when it is missing or unreadable."""

    text = (value or '').strip()
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(
        0.0, (when - (now or datetime.now(timezone.utc))).total_seconds()
    )


def held_for() -> float:
    """Seconds Spotify requests are still held back (``0``: none)."""

    with _lock:
        return max(0.0, _resume_at - _clock())


def _hold(seconds: float) -> None:
    global _resume_at  # noqa: PLW0603
    with _lock:
        _resume_at = max(_resume_at, _clock() + seconds)


def _wait_turn() -> None:
    wait = held_for()
    if wait > MAX_WAIT_SECONDS:
        raise SpotifyRateLimited(wait)
    if wait > 0:
        _sleep(wait)


def _note_ok() -> None:
    global _misses  # noqa: PLW0603
    with _lock:
        _misses = 0


def limited_count() -> int:
    """How many times Spotify has said "too many requests" so far: a
    change across a read means the read may have come back incomplete."""

    with _lock:
        return _limited


def _pause_for(response: httpx.Response) -> float:
    global _misses, _limited  # noqa: PLW0603
    asked = retry_after_seconds(response.headers.get('Retry-After'))
    with _lock:
        _limited += 1
        _misses += 1
        misses = _misses
    if asked is not None:
        return asked
    return DEFAULT_WAIT_SECONDS * 2 ** min(misses - 1, 5)


def get(url: str, **kwargs: Any) -> httpx.Response:
    """``httpx.get`` that waits out Spotify's rate limit (see module)."""

    response: Optional[httpx.Response] = None
    for attempt in range(ATTEMPTS):
        _wait_turn()
        response = httpx.get(url, **kwargs)
        if response.status_code != httpx.codes.TOO_MANY_REQUESTS:
            _note_ok()
            return response
        pause = _pause_for(response)
        _hold(pause)
        logger.warning(
            'Spotify is limiting requests; holding Spotify requests for '
            '{:.0f}s (try {}/{})',
            pause,
            attempt + 1,
            ATTEMPTS,
        )
        if pause > MAX_WAIT_SECONDS:
            raise SpotifyRateLimited(pause)
    assert response is not None
    return response


def reset() -> None:
    """Forget any hold (tests)."""

    global _resume_at, _misses, _limited  # noqa: PLW0603
    with _lock:
        _resume_at = 0.0
        _misses = 0
        _limited = 0
