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
arrives clears them, and an admin can (:func:`rows` and :func:`forget`,
the list in the slskd settings).

Kept in ``<data>/slskd_peers.json`` (a note beside the databases: no
schema change, safe to lose), so the times are wall-clock ones.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, NamedTuple, Optional

from loguru import logger

FILE_NAME = 'slskd_peers.json'
#: Stalls this close together are one: a user who drops out takes all the
#: songs asked of them along.
SAME_TIME_SECONDS = 3600
#: How long a user goes last after one, two, and three or more stalls.
LAST_FOR = (30 * 60, 3 * 3600, 24 * 3600)
#: A user who didn't stall for this long starts over.
FORGET_SECONDS = 7 * 24 * 3600


class _Stalls(NamedTuple):
    """One user's stalls; times in seconds since 1970, UTC."""

    count: int
    #: When the last one began, and when it was last seen.
    began: float
    last: float

    @property
    def wait(self) -> int:
        return LAST_FOR[min(self.count, len(LAST_FOR)) - 1]

    @property
    def until(self) -> float:
        return self.last + self.wait

    def goes_last(self, now: float) -> bool:
        # A longer wait than they were given means the clock was set back.
        return 0 < self.until - now <= self.wait


_LOCK = threading.Lock()
_STALLED: dict[str, _Stalls] = {}
_path: Optional[Path] = None
#: What else is remembered about a user, dropped along with their stalls.
_ALSO_FORGET: list[Callable[[str], bool]] = []


def also_forget(drop: Callable[[str], bool]) -> None:
    """Have *drop* called with each user :func:`forget` clears; it says
    whether there was anything to drop."""

    _ALSO_FORGET.append(drop)


def _iso(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat()


def _read(path: Path) -> dict[str, _Stalls]:
    try:
        users = json.loads(path.read_text('utf-8'))['users']
        return {
            name: _Stalls(
                max(1, int(row['stalls'])),
                datetime.fromisoformat(row['began']).timestamp(),
                datetime.fromisoformat(row['last']).timestamp(),
            )
            for name, row in users.items()
        }
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        logger.opt(exception=True).debug(
            'Could not read which Soulseek users go last; starting over'
        )
        return {}


def configure(path: Optional[Path]) -> None:
    """Keep the record in *path* and read what it holds (``None``: in
    memory only, starting empty)."""

    global _path  # noqa: PLW0603
    with _LOCK:
        _path = Path(path) if path else None
        _STALLED.clear()
        if _path is not None:
            _STALLED.update(_read(_path))


def _save() -> None:
    """Write the record (the lock is held)."""

    if _path is None:
        return
    users = {
        name: {
            'stalls': entry.count,
            'began': _iso(entry.began),
            'last': _iso(entry.last),
        }
        for name, entry in _STALLED.items()
    }
    try:
        _path.parent.mkdir(parents=True, exist_ok=True)
        tmp = _path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'users': users}), 'utf-8')
        tmp.replace(_path)
    except OSError:
        logger.opt(exception=True).debug(
            'Could not save which Soulseek users go last'
        )


def stalled(username: str, *, now: Optional[float] = None) -> None:
    """*username* kept a transfer queued or stalled for too long."""

    now = time.time() if now is None else now
    with _LOCK:
        for name in [
            n
            for n, entry in _STALLED.items()
            if abs(now - entry.began) > FORGET_SECONDS
        ]:
            del _STALLED[name]
        entry = _STALLED.get(username)
        if entry is None:
            entry = _Stalls(1, now, now)
        elif abs(now - entry.began) > SAME_TIME_SECONDS:
            entry = _Stalls(entry.count + 1, now, now)
        _STALLED[username] = entry._replace(last=now)
        _save()


def _drop(username: str) -> bool:
    with _LOCK:
        known = _STALLED.pop(username, None) is not None
        if known:
            _save()
    return known


def delivered(username: str) -> None:
    """A file from *username* arrived: whatever it was is over."""

    _drop(username)


def excused(username: str) -> None:
    """*username* had a reason to keep transfers waiting: a question of
    theirs wants a reply (``downtify/sources/slskd_contacts.py``)."""

    _drop(username)


def goes_last(username: str, *, now: Optional[float] = None) -> bool:
    """Whether others with an equally good file are asked first."""

    now = time.time() if now is None else now
    with _LOCK:
        entry = _STALLED.get(username)
    return entry is not None and entry.goes_last(now)


def rows(*, now: Optional[float] = None) -> list[dict[str, Any]]:
    """Who goes last now, the latest stall first: ``username``,
    ``stalls``, ``last_stall`` and ``goes_last_until`` (ISO, UTC)."""

    now = time.time() if now is None else now
    with _LOCK:
        found = [
            (name, entry)
            for name, entry in _STALLED.items()
            if entry.goes_last(now)
        ]
    found.sort(key=lambda item: item[1].last, reverse=True)
    return [
        {
            'username': name,
            'stalls': entry.count,
            'last_stall': _iso(entry.last),
            'goes_last_until': _iso(entry.until),
        }
        for name, entry in found
    ]


def forget(username: str) -> bool:
    """Give *username* a fresh start: their stalls, and whatever else is
    held against them (:func:`also_forget`). Whether there was any."""

    known = _drop(username)
    # Each is called, whatever the others said.
    others = [drop(username) for drop in _ALSO_FORGET]
    return known or any(others)


def forget_all() -> int:
    """:func:`forget` everyone who ever stalled; returns how many."""

    with _LOCK:
        names = list(_STALLED)
    return sum(forget(name) for name in names)
