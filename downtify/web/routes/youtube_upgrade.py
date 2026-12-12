"""Upgrade YouTube downloads API (admins). The logic is in
:mod:`downtify.upgrade.youtube_upgrade`.

``GET /api/library/youtube-upgrade``
    Where things stand: how many files are in each state, why files
    failed, whether a run is going (on which file, or waiting for the
    downloads to finish), the nightly switch, slskd and the music trash,
    and the analysis progress.
``GET /api/library/youtube-upgrade/files?status=``
    The files in one state.
``POST /start`` / ``POST /stop``
    Start a run in the background (needs slskd and the music trash) /
    stop it after the file being worked on.
``POST /retry {reasons?}``
    Try again: failed files wait again (all but those trying again can't
    fix, or those failed for *reasons*). Nothing else retries them.
``PUT /nightly {on}``
    Run every night (as the admin who turned it on).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from downtify.maintenance import gate as maintenance_gate
from downtify.maintenance import jobs
from downtify.services import activity as activity_service
from downtify.services import state as app_state
from downtify.upgrade import youtube_upgrade as yu
from downtify.upgrade.youtube_store import STATUSES, YoutubeUpgradeStore
from downtify.web.admin_access import admin_user
from downtify.web.routes import low_bitrate as low_bitrate_routes

router = APIRouter(
    prefix='/api/library/youtube-upgrade', dependencies=[Depends(admin_user)]
)


class Retry(BaseModel):
    reasons: Optional[list[str]] = Field(default=None, max_length=50)


class Nightly(BaseModel):
    on: bool


def _store() -> YoutubeUpgradeStore:
    store = app_state.state.youtube_upgrade
    if store is None:
        raise HTTPException(503, detail={'code': 'not_ready'})
    return store


def _trash_on() -> bool:
    return app_state.state.library_trash is not None


def _status() -> dict[str, Any]:
    store = _store()
    state = store.get_state()
    return {
        'counts': store.counts(),
        'reasons': store.reasons(),
        'nightly': bool(state.get('nightly')),
        'slskd': low_bitrate_routes._slskd_ready(),
        'trash': _trash_on(),
        **yu.runner().status(),
    }


@router.get('')
async def youtube_upgrade_status() -> dict[str, Any]:
    """``{counts, reasons, running, current, waiting_for_downloads,
    nightly, slskd, trash, analysing: {done, total}, analysis_off,
    last_stop}``."""

    return await asyncio.to_thread(_status)


@router.get('/files')
async def youtube_upgrade_files(
    status: str = Query('waiting'),
    limit: int = Query(200, ge=1, le=1000),
) -> dict[str, Any]:
    if status not in STATUSES:
        raise HTTPException(400, detail={'code': 'bad_status'})
    rows = await asyncio.to_thread(_store().rows, status, limit)
    return {'status': status, 'files': rows}


def _refuse_now() -> None:
    """What a start needs: slskd, the music trash, music sources."""

    _store()
    if not low_bitrate_routes._slskd_ready():
        raise HTTPException(409, detail={'code': 'slskd_off'})
    if not _trash_on():
        raise HTTPException(409, detail={'code': 'trash_off'})
    if not yu._music_policy_allows():
        raise HTTPException(409, detail={'code': 'library_only'})


@router.post('/start')
async def youtube_upgrade_start(request: Request) -> Any:
    """Start upgrading in the background (one file at a time). When
    other library jobs run it waits its turn: a 202 with ``waiting``."""

    user_id = admin_user(request)
    _refuse_now()
    if yu.runner().running:
        return {'started': False, **await asyncio.to_thread(_status)}
    out = await maintenance_gate.run(
        'youtube_upgrade', options={'user_id': user_id}
    )
    if isinstance(out, JSONResponse):
        body = json.loads(out.body)
        return JSONResponse(
            status_code=202, content={**body, 'started': False}
        )
    started = bool(out)
    if started:
        await activity_service.log_activity(
            request, 'youtube_upgrade_start', 'Upgrade YouTube downloads'
        )
    return {'started': started, **await asyncio.to_thread(_status)}


@router.post('/stop')
async def youtube_upgrade_stop(request: Request) -> dict[str, Any]:
    """Stop after the file being worked on."""

    _store()
    was_running = yu.runner().running
    yu.runner().stop()
    if was_running:
        await activity_service.log_activity(
            request, 'youtube_upgrade_stop', 'Upgrade YouTube downloads'
        )
    return await asyncio.to_thread(_status)


@router.post('/retry')
async def youtube_upgrade_retry(payload: Retry) -> dict[str, Any]:
    """Failed files wait again, for the next run: ``{marked}``."""

    marked = await asyncio.to_thread(_store().mark_retry, payload.reasons)
    return {'marked': marked}


@router.put('/nightly')
async def youtube_upgrade_nightly(
    payload: Nightly, request: Request
) -> dict[str, Any]:
    """Turn the nightly run on or off; it runs as this admin."""

    user_id = admin_user(request)
    store = _store()
    await asyncio.to_thread(
        store.set_state, nightly=int(payload.on), user_id=user_id
    )
    await activity_service.log_activity(
        request,
        'youtube_upgrade_nightly',
        'on' if payload.on else 'off',
    )
    return await asyncio.to_thread(_status)


def _build_youtube_upgrade(options: dict[str, Any]) -> Callable[[], Any]:
    """A run for the admin in *options* (``user_id``, and for the nightly
    run ``limit`` and ``nightly``); refused while one is going, or when
    slskd, the trash or music sources went away meanwhile."""

    _refuse_now()
    if yu.runner().running:
        raise HTTPException(
            409,
            detail={
                'code': 'youtube_upgrade_busy',
                'message': 'An upgrade of YouTube downloads is already '
                'running',
            },
        )
    user_id = int(options.get('user_id') or 0)
    if not user_id:
        raise jobs.CannotRebuild('The saved run names no admin')
    limit = options.get('limit')
    nightly = bool(options.get('nightly'))
    return lambda: yu.runner().start(
        user_id, limit=int(limit) if limit else None, nightly=nightly
    )


jobs.register(
    jobs.JobSpec(
        'youtube_upgrade',
        'Upgrade YouTube downloads',
        'Maintenance',
        'youtube_upgrade',
        'Upgrade YouTube downloads',
        build=_build_youtube_upgrade,
        section='youtube-upgrade',
    )
)
