"""Which Soulseek users kept a transfer waiting lately.

A user who leaves a transfer queued or stalled costs a song its full
**Queued timeout**, and the next song used to walk into the same one. So
a user who just did is asked after the others with an equally good file
(same quality band and format, see
:func:`downtify.sources.quality_ladder.order_for_step`).

It is never more than that. Anyone can lose their connection for an
evening, so nobody is skipped: a user who alone has a song, or has the
better file, is asked as always. Once is soon forgotten; only someone who
keeps doing it goes last for longer (:data:`LAST_FOR`). A file that
arrives clears them. Kept in memory: a restart forgets it.
"""

from __future__ import annotations

import threading
import time
from typing import Optional

#: Stalls this close together are one: a user who drops out takes all the
#: songs asked of them along.
SAME_TIME_SECONDS = 3600
#: How long a user goes last after one, two, and three or more stalls.
LAST_FOR = (30 * 60, 3 * 3600, 24 * 3600)
#: A user who didn't stall for this long starts over.
FORGET_SECONDS = 7 * 24 * 3600

_LOCK = threading.Lock()
#: ``{user: (stalls, when the last one began, goes last until)}``
_STALLED: dict[str, tuple[int, float, float]] = {}


def stalled(username: str, *, now: Optional[float] = None) -> None:
    """*username* kept a transfer queued or stalled for too long."""

    now = time.monotonic() if now is None else now
    with _LOCK:
        for name in [
            n
            for n, (_, began, _) in _STALLED.items()
            if now - began > FORGET_SECONDS
        ]:
            del _STALLED[name]
        times, began, _ = _STALLED.get(username, (0, 0.0, 0.0))
        if not times or now - began > SAME_TIME_SECONDS:
            times, began = times + 1, now
        wait = LAST_FOR[min(times, len(LAST_FOR)) - 1]
        _STALLED[username] = (times, began, now + wait)


def delivered(username: str) -> None:
    """A file from *username* arrived: whatever it was is over."""

    with _LOCK:
        _STALLED.pop(username, None)


def goes_last(username: str, *, now: Optional[float] = None) -> bool:
    """Whether others with an equally good file are asked first."""

    now = time.monotonic() if now is None else now
    with _LOCK:
        entry = _STALLED.get(username)
    return entry is not None and now < entry[2]


def forget_all() -> None:
    with _LOCK:
        _STALLED.clear()
