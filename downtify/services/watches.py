"""Playlist Monitor helpers shared by the monitor and podcast routes."""

from __future__ import annotations

import asyncio

from fastapi import (
    HTTPException,
)
from loguru import logger

from downtify.monitor.core import (
    MonitoredPlaylist,
    PlaylistMonitorDB,
    check_watch,
)
from downtify.services import library as library_service
from downtify.services import state as app_state
from downtify.services.state import state


def require_monitor_db() -> PlaylistMonitorDB:
    if state.monitor_db is None:
        raise HTTPException(
            status_code=500, detail='Monitor database not ready'
        )
    return state.monitor_db


def start_initial_check(
    playlist: MonitoredPlaylist, db: PlaylistMonitorDB
) -> None:
    """Run a watch's first download pass now, in the background.

    Saves waiting up to a full monitor sweep for the initial backfill.
    """
    if state.downloader is None:
        return
    loop = state.loop or asyncio.get_running_loop()

    async def _initial_check() -> None:
        try:
            await check_watch(
                playlist,
                db,
                state.downloader,  # type: ignore[arg-type]
                state.connections.broadcast,
                loop,
                state.settings,
                library_service.library_stores(),
                state.podcasts,
            )
        except Exception:
            logger.exception('Initial check failed for watch {}', playlist.id)

    app_state.spawn_task(_initial_check(), name='monitor-initial-check')
