"""The Wrong songs section of the Maintenance page (admins).

YouTube downloads that are probably the wrong audio, for the admin to
listen to and decide on (:mod:`downtify.upgrade.wrong_songs`).

``GET /api/library/wrong-songs``
    The runs (check, listen, replace), the list counts and the reasons.
``POST /api/library/wrong-songs/check``
    Check the library's YouTube downloads; takes its turn on the
    Maintenance board (202 while waiting).
``POST /api/library/wrong-songs/stop``
    ``{"which": "check"}``: stop after the file in hand.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable

from fastapi import APIRouter, Body, Depends
from fastapi.responses import JSONResponse

from downtify.integrations.notifications import Task
from downtify.maintenance import gate, jobs
from downtify.services import state as app_state
from downtify.upgrade import wrong_songs as ws
from downtify.web.admin_access import admin_user

router = APIRouter(
    prefix='/api/library/wrong-songs', dependencies=[Depends(admin_user)]
)


def _store_status() -> dict[str, Any]:
    store = app_state.state.wrong_songs
    if store is None:
        return {'counts': {}, 'reason_counts': {}, 'ever_checked': False}
    return {
        'counts': store.counts(),
        'reason_counts': store.reason_counts(),
        'ever_checked': store.last_checked_at() is not None,
        'last_checked_at': store.last_checked_at(),
    }


def _status() -> dict[str, Any]:
    return {'check': ws.check_runner().status(), **_store_status()}


@router.get('')
async def wrong_songs_status() -> dict[str, Any]:
    return await asyncio.to_thread(_status)


async def _board(kind: str, user_id: int) -> Any:
    out = await gate.run(kind, options={'user_id': user_id})
    if isinstance(out, JSONResponse):
        body = json.loads(out.body)
        return JSONResponse(
            status_code=202, content={**body, 'started': False}
        )
    return {'started': bool(out), **await asyncio.to_thread(_status)}


@router.post('/check')
async def wrong_songs_check(user_id: int = Depends(admin_user)) -> Any:
    """Check the library's YouTube downloads (one at a time, at an easy
    pace). Waits its turn behind other library jobs (202)."""

    if ws.check_runner().running:
        return {'started': False, **await asyncio.to_thread(_status)}
    return await _board('wrong_songs_check', user_id)


@router.post('/stop')
async def wrong_songs_stop(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, Any]:
    which = str((payload or {}).get('which') or 'check')
    runners = {'check': ws.check_runner}
    if which in runners:
        runners[which]().stop()
    return await asyncio.to_thread(_status)


def _build_check(options: dict[str, Any]) -> Callable[[], Any]:
    user_id = int(options.get('user_id') or 0)
    return lambda: ws.check_runner().start(user_id)


jobs.register(
    jobs.JobSpec(
        'wrong_songs_check',
        'Check YouTube downloads for wrong songs',
        'Maintenance',
        'wrong_songs',
        ws.CheckRunner.title,
        build=_build_check,
        on_loop=False,
        section='wrong-songs',
    )
)


def tasks() -> list[Task]:
    """The Wrong songs runs as notification tasks."""

    found = [ws.check_task(ws.check_runner())]
    return [task for task in found if task is not None]


def suspects_count() -> Any:
    """The Maintenance header count: songs to review (None before any
    check)."""

    store = app_state.state.wrong_songs
    if store is None or store.last_checked_at() is None:
        return None
    return store.counts()['suspect']
