"""Download slots kept for maintenance downloads.

"Parallel downloads" (``max_parallel_downloads``) bounds the songs being
downloaded at once. Maintenance downloads also download songs: a
Low-bitrate report Replace and the "Upgrade YouTube downloads" run
("Replace audio" is a fix made by hand: it keeps the normal slots).
With ``maintenance_download_slots`` at 0 they share those slots with everything else, as they always did.
Above 0 they get that many slots of their own: normal downloads never
use them, and maintenance downloads use only them, so neither side
waits for the other.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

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
