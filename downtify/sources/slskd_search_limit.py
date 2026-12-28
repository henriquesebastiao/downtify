"""Keep slskd's searches below what the Soulseek server puts up with.

The Soulseek server cuts off an account that searches too much, for about
half an hour by what other clients report (sldl's documentation: 34
searches per 220 seconds are safe, more can mean a 30 minute ban). One
song can take eight searches or more, and several songs download side by
side, so a batch of new artist watches goes far past that.

Every search Downtify asks slskd for - downloads, watches and the
maintenance jobs - takes a turn from the one :data:`limit` here first.
At most ``slskd.search_limit`` (0 = no limit) start within any
:data:`WINDOW_SECONDS`; the others wait for their turn, and that wait
doesn't count as the download's own time
(:func:`downtify.sources.slskd.wait_for_search_turn`).

The count lives in memory: it starts over with Downtify, and searches
made in slskd itself or by another program aren't in it.

slskd itself has no such quota. It takes one new search at a time: one
that arrives while another is still being started is refused with HTTP
429, and without a ``Retry-After`` (``SearchesController.Post``, slskd
0.26). :data:`gate` is for that. Downtify's own searches are handed over
one by one, so they can't get in each other's way, and a refusal (another
program's search, or a slskd too busy to start one quickly) holds back
every Downtify search for a while that doubles each time. When it is
over, one search tries and the others wait for how that goes. A search
refused too often raises :class:`SlskdBusyError`: nobody was asked, so it
is neither "found nothing" nor an outage
(:mod:`downtify.sources.slskd_outage`).
"""

from __future__ import annotations

import random
import threading
from collections import deque
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, NamedTuple, Optional

#: The span the limit is for.
WINDOW_SECONDS = 220.0
#: The default for ``slskd.search_limit``.
DEFAULT_LIMIT = 34
#: The most ``slskd.search_limit`` can be set to.
MAX_LIMIT = 1000

#: The defaults for ``slskd.busy_retries``, ``slskd.busy_wait_seconds``
#: and ``slskd.busy_wait_max_seconds``.
DEFAULT_BUSY_RETRIES = 8
DEFAULT_BUSY_WAIT_SECONDS = 1
DEFAULT_BUSY_WAIT_MAX_SECONDS = 60
#: The longest ``Retry-After`` that is believed.
MAX_RETRY_AFTER_SECONDS = 3600.0


class SlskdBusyError(RuntimeError):
    """slskd kept refusing a search as one too many (HTTP 429). The song
    was not searched for, so nothing is known about it."""


class BusyPolicy(NamedTuple):
    """How to go about a slskd that refuses searches as too many."""

    #: Refusals a search puts up with before it gives up.
    retries: int = DEFAULT_BUSY_RETRIES
    #: The wait after the first refusal, doubled after each further one.
    wait: float = DEFAULT_BUSY_WAIT_SECONDS
    #: The longest such wait. A longer ``Retry-After`` still counts.
    longest: float = DEFAULT_BUSY_WAIT_MAX_SECONDS


class SearchLimit:
    """Counts the searches started within the last *window* seconds."""

    def __init__(self, window: float = WINDOW_SECONDS) -> None:
        self._window = window
        self._lock = threading.Lock()
        self._started: deque[float] = deque(maxlen=MAX_LIMIT)

    def take(self, limit: int, now: float) -> float:
        """Take a turn at *now* (a monotonic time): ``0`` when the search
        may start, otherwise the seconds until it is worth asking again
        (nothing is counted then)."""

        with self._lock:
            while self._started and self._started[0] <= now - self._window:
                self._started.popleft()
            if 0 < limit <= len(self._started):
                # The one whose leaving makes room: the oldest, unless the
                # limit was lowered meanwhile.
                return self._started[-limit] + self._window - now
            self._started.append(now)
            return 0.0

    def give_back(self) -> None:
        """The turn taken last was not used: slskd refused the search."""

        with self._lock:
            if self._started:
                self._started.pop()

    def reset(self) -> None:
        with self._lock:
            self._started.clear()


class SearchGate:
    """What slskd's refusals mean for every search of this process."""

    def __init__(self) -> None:
        #: Held while a search is handed to slskd, so there is only ever
        #: one. Not held during the waits.
        self.posting = threading.Lock()
        self._lock = threading.Lock()
        self._closed_until = 0.0
        self._in_a_row = 0
        self._refusals = 0

    @property
    def refusals(self) -> int:
        """All refusals so far. A search compares it with the number when
        it began, so the refusals of the one that tried count for all
        that waited with it."""

        return self._refusals

    def wait_left(self, now: float) -> float:
        """Seconds until a search may be tried again, ``0`` = now."""

        with self._lock:
            return max(0.0, self._closed_until - now)

    def refused(
        self, now: float, policy: BusyPolicy, retry_after: Optional[float]
    ) -> float:
        """slskd refused a search at *now*: hold all of them back, for
        the seconds returned."""

        with self._lock:
            # Bounded: 2**1100 is no float.
            doubled = policy.wait * 2 ** min(self._in_a_row, 20)
            # Jitter: another program may be backing off in step with us.
            wait = min(policy.longest, doubled) * random.uniform(0.5, 1.0)
            wait = max(wait, min(retry_after or 0.0, MAX_RETRY_AFTER_SECONDS))
            self._in_a_row += 1
            self._refusals += 1
            self._closed_until = max(self._closed_until, now + wait)
            return self._closed_until - now

    def accepted(self) -> int:
        """slskd took a search; how many it had refused before it."""

        with self._lock:
            refused, self._in_a_row = self._in_a_row, 0
            self._closed_until = 0.0
            return refused

    def reset(self) -> None:
        with self._lock:
            self._closed_until = 0.0
            self._in_a_row = 0
            self._refusals = 0


#: The one count of this process.
limit = SearchLimit()
#: The one gate of this process.
gate = SearchGate()


def retry_after_seconds(value: Optional[str]) -> Optional[float]:
    """A ``Retry-After`` header in seconds: a number or an HTTP date;
    ``None`` when there is none to make sense of."""

    text = str(value or '').strip()
    if not text:
        return None
    if text.isascii() and text.isdigit():
        return float(text)
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def _whole(raw: Any, default: int, low: int, high: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError, OverflowError):
        value = default
    return min(high, max(low, value))


def busy_policy(slskd_settings: dict[str, Any]) -> BusyPolicy:
    """``slskd.busy_retries`` (0 = give up at the first refusal),
    ``slskd.busy_wait_seconds`` and ``slskd.busy_wait_max_seconds``, the
    last never below the one before it."""

    wait = _whole(
        slskd_settings.get('busy_wait_seconds'),
        DEFAULT_BUSY_WAIT_SECONDS,
        1,
        60,
    )
    longest = _whole(
        slskd_settings.get('busy_wait_max_seconds'),
        DEFAULT_BUSY_WAIT_MAX_SECONDS,
        1,
        600,
    )
    return BusyPolicy(
        retries=_whole(
            slskd_settings.get('busy_retries'), DEFAULT_BUSY_RETRIES, 0, 20
        ),
        wait=wait,
        longest=max(wait, longest),
    )


def limit_of(slskd_settings: dict[str, Any]) -> int:
    """``slskd.search_limit`` as a whole number, 0 = no limit."""

    raw = slskd_settings.get('search_limit')
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return DEFAULT_LIMIT
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = DEFAULT_LIMIT
    return min(MAX_LIMIT, max(0, value))
