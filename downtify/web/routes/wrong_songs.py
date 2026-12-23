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
``POST /api/library/wrong-songs/listen``
    Ask AcoustID about the suspects (needs an AcoustID application key).
``POST /api/library/wrong-songs/replace``
    Replace the songs marked wrong (``{"files": [...]}``: only those,
    for Try again); slskd first, then YouTube without the rejected video.
``GET /api/library/wrong-songs/songs?tab=review|replace|correct``
    A page of one list.
``POST /api/library/wrong-songs/decide``
    ``{file, decision}``: ``correct``, ``wrong`` or ``undo``.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable, Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from downtify.integrations.notifications import Task
from downtify.maintenance import gate, jobs
from downtify.services import activity as activity_service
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


def _acoustid_key() -> str:
    from downtify.web.routes import acoustid as acoustid_routes  # noqa: PLC0415

    return acoustid_routes.current_key()


def _status() -> dict[str, Any]:
    return {
        'check': ws.check_runner().status(),
        'listen': ws.listen_runner().status(),
        'replace': ws.replace_runner().status(),
        'acoustid_ready': bool(_acoustid_key()),
        **_store_status(),
    }


@router.get('')
async def wrong_songs_status() -> dict[str, Any]:
    return await asyncio.to_thread(_status)


async def _board(kind: str, user_id: int, **extra: Any) -> Any:
    out = await gate.run(kind, options={'user_id': user_id, **extra})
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


@router.post('/listen')
async def wrong_songs_listen(user_id: int = Depends(admin_user)) -> Any:
    """Ask AcoustID about every suspect not asked yet."""

    if not await asyncio.to_thread(_acoustid_key):
        raise HTTPException(409, detail={'code': 'no_acoustid_key'})
    if ws.listen_runner().running:
        return {'started': False, **await asyncio.to_thread(_status)}
    return await _board('wrong_songs_listen', user_id)


class ReplaceRequest(BaseModel):
    #: Only these songs (Try again); none: every song marked wrong.
    files: Optional[list[str]] = Field(default=None, max_length=5000)


@router.post('/replace')
async def wrong_songs_replace(
    payload: ReplaceRequest = Body(default=ReplaceRequest()),
    user_id: int = Depends(admin_user),
) -> Any:
    """Replace the songs marked wrong, one at a time. Waits its turn
    behind other library jobs (202)."""

    if app_state.state.settings and app_state.state.settings.get(
        'library_only'
    ):
        raise HTTPException(409, detail={'code': 'library_only'})
    if ws.replace_runner().running:
        return {'started': False, **await asyncio.to_thread(_status)}
    extra = {'files': payload.files} if payload.files is not None else {}
    return await _board('wrong_songs_replace', user_id, **extra)


@router.post('/stop')
async def wrong_songs_stop(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, Any]:
    which = str((payload or {}).get('which') or 'check')
    runners = {
        'check': ws.check_runner,
        'listen': ws.listen_runner,
        'replace': ws.replace_runner,
    }
    if which in runners:
        runners[which]().stop()
    return await asyncio.to_thread(_status)


class Decision(BaseModel):
    file: str = Field(min_length=1, max_length=4096)
    decision: Literal['correct', 'wrong', 'undo']


def _page(tab: str, offset: int, limit: int) -> dict[str, Any]:
    store = app_state.state.wrong_songs
    if store is None:
        raise HTTPException(503, detail={'code': 'not_ready'})
    if tab not in {'review', 'replace', 'correct'}:
        raise HTTPException(400, detail={'code': 'bad_tab'})
    rows = store.page(tab, offset, limit)
    return {
        'rows': [ws.public_row(row) for row in rows],
        'counts': store.counts(),
    }


@router.get('/songs')
async def wrong_songs_songs(
    tab: str = Query('review', max_length=20),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    return await asyncio.to_thread(_page, tab, offset, limit)


@router.post('/decide')
async def wrong_songs_decide(
    payload: Decision,
    user_id: int = Depends(admin_user),
    request: Request = None,  # type: ignore[assignment]
) -> dict[str, Any]:
    """It's correct / It's wrong / Undo for one song."""

    row = await asyncio.to_thread(ws.decide, payload.file, payload.decision)
    if row is None:
        raise HTTPException(404, detail={'code': 'not_found'})
    if request is not None:
        await activity_service.log_activity(
            request,
            'wrong_songs_decide',
            f'{payload.decision}: {payload.file}',
        )
    store = app_state.state.wrong_songs
    counts = await asyncio.to_thread(store.counts) if store else {}
    return {'row': ws.public_row(row), 'counts': counts}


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


def _build_listen(options: dict[str, Any]) -> Callable[[], Any]:
    user_id = int(options.get('user_id') or 0)
    return lambda: ws.listen_runner().start(user_id)


jobs.register(
    jobs.JobSpec(
        'wrong_songs_listen',
        'Listen deeper for wrong songs',
        'Maintenance',
        'wrong_songs',
        ws.ListenRunner.title,
        build=_build_listen,
        on_loop=False,
        section='wrong-songs',
    )
)


def _merge_files(waiting: dict, new: dict) -> dict:
    """Two Replace requests in one run: every song when either asked for
    every song, else both lists."""

    if waiting.get('files') is None or new.get('files') is None:
        return {key: value for key, value in new.items() if key != 'files'}
    return {**new, 'files': sorted({*waiting['files'], *new['files']})}


def _build_replace(options: dict[str, Any]) -> Callable[[], Any]:
    user_id = int(options.get('user_id') or 0)
    files = options.get('files')
    files = [str(f) for f in files] if isinstance(files, list) else None
    return lambda: ws.replace_runner().start(user_id, files)


jobs.register(
    jobs.JobSpec(
        'wrong_songs_replace',
        'Replace wrong songs',
        'Maintenance',
        'wrong_songs',
        ws.ReplaceRunner.title,
        build=_build_replace,
        # Try again for other songs while a run waits: both lists go.
        merge=_merge_files,
        section='wrong-songs',
    )
)


def tasks() -> list[Task]:
    """The Wrong songs runs as notification tasks."""

    found = [
        ws.check_task(ws.check_runner()),
        ws.listen_task(ws.listen_runner()),
        ws.replace_task(ws.replace_runner()),
    ]
    return [task for task in found if task is not None]


def suspects_count() -> Any:
    """The Maintenance header count: songs to review (None before any
    check)."""

    store = app_state.state.wrong_songs
    if store is None or store.last_checked_at() is None:
        return None
    return store.counts()['suspect']
