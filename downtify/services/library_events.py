"""Telling connected clients that the library changed (debounced ``library_changed`` WebSocket message)."""

from __future__ import annotations

import asyncio
from typing import (
    Optional,
)

from downtify.library.paths_cache import (
    add_invalidation_listener,
)
from downtify.services import state as app_state
from downtify.services.state import state

_LIBRARY_ANNOUNCE_DELAY = 2.0


# The pending "library changed" broadcast, if one is scheduled.
_library_announce: dict[str, Optional[asyncio.TimerHandle]] = {'timer': None}


def _broadcast_library_changed() -> None:
    _library_announce['timer'] = None
    app_state.spawn_task(
        state.connections.broadcast({'type': 'library_changed'}),
        name='library-changed',
    )


def _schedule_library_changed() -> None:
    loop = state.loop
    if loop is None or _library_announce['timer'] is not None:
        return
    _library_announce['timer'] = loop.call_later(
        _LIBRARY_ANNOUNCE_DELAY, _broadcast_library_changed
    )


def announce_library_changed() -> None:
    """Tell connected clients (the apps) the library changed, so they
    sync - at most once every couple of seconds, however many files a
    batch download adds. Safe from any thread."""

    loop = state.loop
    if loop is None:
        return
    loop.call_soon_threadsafe(_schedule_library_changed)


add_invalidation_listener(announce_library_changed)
