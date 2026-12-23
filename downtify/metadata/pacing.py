"""Requests to one service, spaced out process-wide."""

from __future__ import annotations

import threading
import time


class Pace:
    """:meth:`wait` returns when it is the caller's turn: turns are at
    least *seconds* apart, in the order they were asked for."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            turn = max(now, self._next)
            self._next = turn + self.seconds
        if turn > now:
            time.sleep(turn - now)
