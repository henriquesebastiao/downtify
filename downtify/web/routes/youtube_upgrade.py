"""Upgrade YouTube downloads API (admins). The logic is in
:mod:`downtify.upgrade.youtube_upgrade`.

``GET /api/library/youtube-upgrade``
    Where things stand: how many files are in each state, why files
    failed, whether a run is going (and on which file), the nightly
    switch, slskd and the music trash, and the analysis progress.
``GET /api/library/youtube-upgrade/files?status=``
    The files in one state.
``POST /start`` / ``POST /stop``
    Start a run in the background (needs slskd and the music trash) /
    stop it after the file being worked on.
``POST /retry {reasons?}``
    Let failed files be tried again (all but those a settings change
    can't fix, or those failed for *reasons*).
``POST /review/accept {file}`` / ``POST /review/reject {file}``
    A person decides on a file in review.
``PUT /nightly {on}``
    Run every night (as the admin who turned it on).
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from downtify.services import activity as activity_service
from downtify.services import state as app_state
from downtify.upgrade import youtube_upgrade as yu
from downtify.upgrade.low_bitrate import UpgradeError
from downtify.upgrade.youtube_store import YoutubeUpgradeStore
from downtify.web.admin_access import admin_user
from downtify.web.routes import low_bitrate as low_bitrate_routes

router = APIRouter(
    prefix='/api/library/youtube-upgrade', dependencies=[Depends(admin_user)]
)

STATUSES = ('waiting', 'upgraded', 'failed', 'review', 'fine', 'missing')


class Retry(BaseModel):
    reasons: Optional[list[str]] = Field(default=None, max_length=50)


class OneFile(BaseModel):
    file: str = Field(min_length=1, max_length=4096)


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
    """``{counts, reasons, running, current, nightly, slskd, trash,
    analysing: {done, total}, analysis_off, last_stop}``."""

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


@router.post('/start')
async def youtube_upgrade_start(request: Request) -> dict[str, Any]:
    """Start upgrading in the background (one file at a time)."""

    user_id = admin_user(request)
    _store()
    if not low_bitrate_routes._slskd_ready():
        raise HTTPException(409, detail={'code': 'slskd_off'})
    if not _trash_on():
        raise HTTPException(409, detail={'code': 'trash_off'})
    if not yu._music_policy_allows():
        raise HTTPException(409, detail={'code': 'library_only'})
    started = yu.runner().start(user_id)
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
    """Failed files are tried again on the next run: ``{marked}``."""

    marked = await asyncio.to_thread(_store().mark_retry, payload.reasons)
    return {'marked': marked}


def _outcome(outcome: yu.Outcome) -> dict[str, Any]:
    return {
        'status': outcome.status,
        'reason': outcome.reason,
        'detail': outcome.detail,
        'new_file': outcome.new_file,
    }


@router.post('/review/accept')
async def youtube_upgrade_accept(
    payload: OneFile, request: Request
) -> dict[str, Any]:
    """Take the candidate of a file in review (placed and published like
    an automatic upgrade): ``{status, reason, detail, new_file}``."""

    user_id = admin_user(request)
    store = _store()
    if not _trash_on():
        raise HTTPException(409, detail={'code': 'trash_off'})
    run = yu.runner()
    try:
        # The same one slskd slot as the run.
        async with run.slot:
            outcome = await yu.accept_review(
                payload.file,
                store,
                user_id,
                settings=low_bitrate_routes._settings(),
            )
    except UpgradeError as exc:
        raise HTTPException(404, detail={'code': exc.code}) from None
    if outcome.status == 'upgraded':
        run._announce()
    await activity_service.log_activity(
        request,
        'youtube_upgrade_accept',
        payload.file,
        {'file': payload.file, 'status': outcome.status},
    )
    return _outcome(outcome)


@router.post('/review/reject')
async def youtube_upgrade_reject(
    payload: OneFile, request: Request
) -> dict[str, Any]:
    """Turn a file's candidate down (the file stays as it is)."""

    store = _store()
    try:
        await asyncio.to_thread(
            yu.reject_review,
            payload.file,
            store,
            settings=low_bitrate_routes._settings(),
        )
    except UpgradeError as exc:
        raise HTTPException(404, detail={'code': exc.code}) from None
    await activity_service.log_activity(
        request, 'youtube_upgrade_reject', payload.file, {'file': payload.file}
    )
    return {'ok': True}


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
