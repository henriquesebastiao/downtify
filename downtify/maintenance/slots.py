"""Download slots kept for maintenance downloads.

"Parallel downloads" (``max_parallel_downloads``) bounds the songs being
downloaded at once. Maintenance downloads also download songs: a
Low-bitrate report Replace and the "Upgrade YouTube downloads" run
("Replace audio" is a fix made by hand: it keeps the normal slots).
With ``maintenance_download_slots`` at 0 they share those slots with everything else, as they always did.
Above 0 they get that many slots of their own: normal downloads never
use them, and maintenance downloads use only them, so neither side
waits for the other.

While Focus is on, the maintenance job (and "Replace audio") gets a pool
of every slot, shared and dedicated together. The downloads Focus holds
keep their shared slots while they wait, so that pool never borrows from
the shared one.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from typing import Any, NamedTuple, Optional

from downtify.downloads.queue import queue_pause

#: The setting's name.
SETTING = 'maintenance_download_slots'
#: Most dedicated slots (the same ceiling slskd's own limit has).
MAX_SLOTS = 8


def clamp(value: Any) -> int:
    """The setting as a whole number from 0 (shared) to :data:`MAX_SLOTS`."""

    try:
        count = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(MAX_SLOTS, count))


def dedicated(settings: Optional[dict[str, Any]]) -> int:
    """How many slots maintenance downloads have to themselves (0: they
    share "Parallel downloads")."""

    return clamp((settings or {}).get(SETTING, 0))


def total(settings: Optional[dict[str, Any]]) -> int:
    """Every download slot: "Parallel downloads" and the dedicated ones."""

    from downtify.services.settings import (  # noqa: PLC0415
        clamp_parallel_downloads,
    )

    parallel = (settings or {}).get('max_parallel_downloads')
    return clamp_parallel_downloads(parallel) + dedicated(settings)


def current(settings: Optional[dict[str, Any]]) -> int:
    """The slots maintenance downloads have to themselves now: every one
    while Focus is on, else :func:`dedicated`."""

    return total(settings) if queue_pause.focused else dedicated(settings)


def build(settings: Optional[dict[str, Any]]) -> Optional[asyncio.Semaphore]:
    """The maintenance pool for *settings*; ``None`` when it is off."""

    count = dedicated(settings)
    return asyncio.Semaphore(count) if count else None


def semaphore() -> Optional[asyncio.Semaphore]:
    """The slots a maintenance download waits for: its own pool when the
    setting is on, otherwise the shared "Parallel downloads" slots."""

    from downtify.services import state as app_state  # noqa: PLC0415

    state = app_state.state
    if dedicated(state.settings) and state.maintenance_semaphore is not None:
        return state.maintenance_semaphore
    return state.download_semaphore


class _FocusPool(NamedTuple):
    slots: asyncio.Semaphore
    size: int
    loop: asyncio.AbstractEventLoop


#: Kept after Focus ends: the songs still in it count again when Focus
#: comes back, so switching it off and on never doubles the slots.
_focus_pool: Optional[_FocusPool] = None
#: One per waiting :func:`turn`, set by :func:`refresh`.
_waiting: list[asyncio.Future[None]] = []


def _focus_slots(settings: Optional[dict[str, Any]]) -> asyncio.Semaphore:
    """The pool of every slot, a new one when their number changed (the
    slots held in the old one go back to the old one)."""

    global _focus_pool
    size = total(settings)
    loop = asyncio.get_running_loop()
    pool = _focus_pool
    if pool is None or pool.size != size or pool.loop is not loop:
        pool = _focus_pool = _FocusPool(asyncio.Semaphore(size), size, loop)
    return pool.slots


def _pick(hand_fix: bool) -> Optional[asyncio.Semaphore]:
    from downtify.services import state as app_state  # noqa: PLC0415

    if queue_pause.focused:
        return _focus_slots(app_state.state.settings)
    return app_state.state.download_semaphore if hand_fix else semaphore()


def refresh() -> None:
    """Focus was switched or a slot setting changed: every :func:`turn`
    still waiting looks again at which pool it belongs to. Call it on the
    event loop."""

    from downtify.services import state as app_state  # noqa: PLC0415

    if queue_pause.focused:
        _focus_slots(app_state.state.settings)
    for waiter in _waiting:
        if not waiter.done():
            waiter.set_result(None)


async def _acquire(pool: asyncio.Semaphore, hand_fix: bool) -> bool:
    """Wait for a slot of *pool*; ``False`` when another pool became the
    right one first. A cancelled wait never keeps a slot."""

    loop = asyncio.get_running_loop()
    getting = loop.create_task(pool.acquire())
    try:
        while not getting.done():
            if _pick(hand_fix) is not pool:
                return False
            refreshed = loop.create_future()
            _waiting.append(refreshed)
            try:
                await asyncio.wait(
                    {getting, refreshed}, return_when=asyncio.FIRST_COMPLETED
                )
            finally:
                _waiting.remove(refreshed)
        return getting.result()
    except asyncio.CancelledError:
        if getting.done() and not getting.cancelled():
            if getting.exception() is None:
                pool.release()
        raise
    finally:
        # Does nothing once it is done; before that, the semaphore takes
        # back a slot it was about to hand over.
        getting.cancel()


@contextlib.asynccontextmanager
async def turn(*, hand_fix: bool = False) -> AsyncIterator[None]:
    """Hold one slot for a maintenance download: one of every slot while
    Focus is on, else one of :func:`semaphore` (the shared slots for a
    *hand_fix*, such as "Replace audio"). Still waiting when
    :func:`refresh` says the pool changed, it moves to the new one; a
    slot goes back to the pool it came from."""

    while True:
        pool = _pick(hand_fix)
        if pool is None or await _acquire(pool, hand_fix):
            break
    try:
        yield
    finally:
        if pool is not None:
            pool.release()
