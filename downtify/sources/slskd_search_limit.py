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
"""

from __future__ import annotations

import threading
from collections import deque
from typing import Any

#: The span the limit is for.
WINDOW_SECONDS = 220.0
#: The default for ``slskd.search_limit``.
DEFAULT_LIMIT = 34
#: The most ``slskd.search_limit`` can be set to.
MAX_LIMIT = 1000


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

    def reset(self) -> None:
        with self._lock:
            self._started.clear()


#: The one count of this process.
limit = SearchLimit()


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
