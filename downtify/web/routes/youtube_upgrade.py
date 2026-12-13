"""Upgrade YouTube downloads API (admins). The logic is in
:mod:`downtify.upgrade.youtube_upgrade`.

``GET /api/library/youtube-upgrade``
    Where things stand: how many files are in each state, why files
    failed, whether a run is going (on which file, or waiting for the
    downloads to finish), the nightly switch, slskd and the music trash,
    and the analysis progress.
``GET /api/library/youtube-upgrade/files?status=&reason=``
    The files in one state (and failed for one reason), each with the
    rules it was judged by and whether they differ from today's.
``POST /start`` / ``POST /stop``
    Start a run in the background (needs slskd and the music trash) /
    stop it after the file being worked on.
``POST /retry {reasons?}``
    Try again: failed files wait again (all but those trying again can't
    fix, or those failed for *reasons*). Nothing else retries them.
``PUT /nightly {on}``
    Run every night (as the admin who turned it on).
``GET /recheck?which=&before=`` / ``POST /recheck {which, before?}``
    How many songs with no acceptable slskd copy a Recheck would try /
    start or queue it (``which``: ``all``, ``before`` a date, or judged
    by rules ``different`` from today's). Nothing else rechecks them.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from loguru import logger
from pydantic import BaseModel, Field

from downtify.maintenance import gate as maintenance_gate
from downtify.maintenance import jobs
from downtify.services import activity as activity_service
from downtify.services import state as app_state
from downtify.upgrade import copy_rules
from downtify.upgrade import youtube_upgrade as yu
from downtify.upgrade.youtube_store import (
    STATUSES,
    RecheckFilter,
    YoutubeUpgradeStore,
)
from downtify.web.admin_access import admin_user
from downtify.web.routes import low_bitrate as low_bitrate_routes
from downtify.web.routes.library_tools import _newest

router = APIRouter(
    prefix='/api/library/youtube-upgrade', dependencies=[Depends(admin_user)]
)


class Retry(BaseModel):
    reasons: Optional[list[str]] = Field(default=None, max_length=50)


class Nightly(BaseModel):
    on: bool


#: Which songs with no acceptable slskd copy a Recheck tries: all, those
#: tried before a date, or those judged by rules different from today's.
RECHECK_WHICH = ('all', 'before', 'different')


class Recheck(BaseModel):
    #: One of :data:`RECHECK_WHICH` (else ``400 bad_which``, as on GET).
    which: str = Field(max_length=20)
    #: For ``before``: an ISO date and time (the start of the chosen day
    #: where the user is, with its offset).
    before: Optional[str] = Field(default=None, max_length=64)


def _store() -> YoutubeUpgradeStore:
    store = app_state.state.youtube_upgrade
    if store is None:
        raise HTTPException(503, detail={'code': 'not_ready'})
    return store


def _trash_on() -> bool:
    return app_state.state.library_trash is not None


def _today() -> Optional[str]:
    """Today's rules for accepting a copy, as the store keeps them;
    ``None`` when the settings can't be read (the page still loads)."""

    try:
        return yu.runner().copy_rules_now()
    except Exception:
        logger.opt(exception=True).debug(
            'YouTube upgrade: copy rules not readable'
        )
        return None


def _status() -> dict[str, Any]:
    store = _store()
    state = store.get_state()
    today = _today()
    no_copy: dict[str, Any] = store.no_copy_counts(today or '')
    if today is None:
        no_copy['different'] = None
    return {
        'counts': store.counts(),
        'reasons': store.reasons(),
        'no_copy': no_copy,
        'settings': copy_rules.load(today or ''),
        'nightly': bool(state.get('nightly')),
        'slskd': low_bitrate_routes._slskd_ready(),
        'trash': _trash_on(),
        **yu.runner().status(),
    }


@router.get('')
async def youtube_upgrade_status() -> dict[str, Any]:
    """``{counts, reasons, no_copy: {total, different, unknown},
    settings, running, recheck, current, waiting_for_downloads, nightly,
    slskd, trash, analysing: {done, total}, analysis_off, last_stop}``.
    ``settings``: today's rules for accepting a copy; ``recheck``: the
    run going is a Recheck."""

    return await asyncio.to_thread(_status)


def _with_rules(rows: list[dict[str, Any]], today: Optional[str]) -> None:
    """Each row's ``settings`` as an object (``None``: not remembered)
    and ``differs``: whether they differ from *today*'s (``None`` when
    not remembered, or today's can't be read)."""

    for row in rows:
        text = str(row.get('settings') or '')
        row['settings'] = copy_rules.load(text)
        row['differs'] = (
            None if row['settings'] is None or today is None else text != today
        )


@router.get('/files')
async def youtube_upgrade_files(
    status: str = Query('waiting'),
    limit: int = Query(200, ge=1, le=1000),
    reason: Optional[str] = Query(None, max_length=60),
) -> dict[str, Any]:
    if status not in STATUSES:
        raise HTTPException(400, detail={'code': 'bad_status'})

    def read() -> list[dict[str, Any]]:
        rows = _store().rows(status, limit, reason or None)
        _with_rules(rows, _today())
        return rows

    rows = await asyncio.to_thread(read)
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
    rechecking = bool(yu.runner().status().get('recheck'))
    yu.runner().stop()
    if was_running:
        await activity_service.log_activity(
            request,
            'youtube_upgrade_stop',
            'Recheck songs with no slskd copy'
            if rechecking
            else 'Upgrade YouTube downloads',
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


def _recheck_before(which: str, before: Optional[str]) -> str:
    """The moment that fixes a Recheck's list: now, or the chosen date
    for ``before`` when it is earlier. In the store's own format, so it
    compares with ``tried_at`` as text. ``400 bad_date`` when ``before``
    needs a date and has none that can be read."""

    now = yu._now_iso()
    if which != 'before':
        return now
    try:
        when = datetime.fromisoformat(str(before or '').strip())
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        # Readable but out of range in UTC (year 1 with an offset).
        moment = when.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        raise HTTPException(400, detail={'code': 'bad_date'}) from None
    return min(now, moment)


def _recheck_filter(which: str, before: str) -> RecheckFilter:
    """A Recheck's filter; for ``different``, against the rules of now."""

    return RecheckFilter(
        before=before,
        differs_from=yu.runner().copy_rules_now()
        if which == 'different'
        else None,
    )


def _check_which(which: str) -> None:
    if which not in RECHECK_WHICH:
        raise HTTPException(400, detail={'code': 'bad_which'})


@router.get('/recheck')
async def youtube_upgrade_recheck_count(
    which: str = Query('all'),
    before: Optional[str] = Query(None, max_length=64),
) -> dict[str, Any]:
    """How many songs a Recheck would try now: ``{count}``."""

    _check_which(which)
    store = _store()
    moment = _recheck_before(which, before)

    def count() -> int:
        return store.count_recheck(_recheck_filter(which, moment))

    return {'count': await asyncio.to_thread(count)}


@router.post('/recheck')
async def youtube_upgrade_recheck(payload: Recheck, request: Request) -> Any:
    """Recheck the songs with no acceptable slskd copy that *payload*
    picks, as ``/start`` starts a run (a 202 with ``waiting`` while other
    library jobs run). The list is fixed now: only songs last tried
    before this moment (or the chosen date). ``409 nothing_to_recheck``
    when no song matches, ``409 recheck_running`` while a recheck runs."""

    user_id = admin_user(request)
    _check_which(payload.which)
    _refuse_now()
    if yu.runner().status().get('recheck'):
        # Only another recheck is refused: queueing behind an ordinary
        # run is fine. A second one would redo the first one's songs.
        raise HTTPException(409, detail={'code': 'recheck_running'})
    store = _store()
    before = _recheck_before(payload.which, payload.before)

    def count() -> int:
        return store.count_recheck(_recheck_filter(payload.which, before))

    if not await asyncio.to_thread(count):
        raise HTTPException(409, detail={'code': 'nothing_to_recheck'})
    out = await maintenance_gate.run(
        'youtube_recheck',
        options={
            'user_id': user_id,
            'which': payload.which,
            'before': before,
        },
    )
    if isinstance(out, JSONResponse):
        body = json.loads(out.body)
        return JSONResponse(
            status_code=202, content={**body, 'started': False}
        )
    started = bool(out)
    if started:
        await activity_service.log_activity(
            request,
            'youtube_upgrade_recheck',
            'Recheck songs with no slskd copy',
        )
    return {'started': started, **await asyncio.to_thread(_status)}


def _refuse_busy() -> None:
    if yu.runner().running:
        raise HTTPException(
            409,
            detail={
                'code': 'youtube_upgrade_busy',
                'message': 'An upgrade of YouTube downloads is already '
                'running',
            },
        )


def _build_youtube_upgrade(options: dict[str, Any]) -> Callable[[], Any]:
    """A run for the admin in *options* (``user_id``, and for the nightly
    run ``limit`` and ``nightly``); refused while one is going, or when
    slskd, the trash or music sources went away meanwhile."""

    _refuse_now()
    _refuse_busy()
    user_id = int(options.get('user_id') or 0)
    if not user_id:
        raise jobs.CannotRebuild('The saved run names no admin')
    limit = options.get('limit')
    nightly = bool(options.get('nightly'))
    return lambda: yu.runner().start(
        user_id, limit=int(limit) if limit else None, nightly=nightly
    )


def _build_youtube_recheck(options: dict[str, Any]) -> Callable[[], Any]:
    """A Recheck for the admin in *options* (``user_id``, ``which`` and
    ``before``, the moment fixed when it was queued). For ``different``
    the rules compared with are today's, read now that it starts."""

    _refuse_now()
    _refuse_busy()
    user_id = int(options.get('user_id') or 0)
    if not user_id:
        raise jobs.CannotRebuild('The saved recheck names no admin')
    which = str(options.get('which') or '')
    before = str(options.get('before') or '')
    if which not in RECHECK_WHICH or not before:
        raise jobs.CannotRebuild('The saved recheck has no filter')
    recheck = _recheck_filter(which, before)
    return lambda: yu.runner().start(user_id, recheck=recheck)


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
jobs.register(
    jobs.JobSpec(
        'youtube_recheck',
        'Recheck songs with no slskd copy',
        'Maintenance',
        'youtube_upgrade',
        'Recheck songs',
        build=_build_youtube_recheck,
        unique=True,
        # A Recheck asked for while one waits: its filter replaces the
        # waiting one's.
        merge=_newest,
        section='youtube-upgrade',
    )
)
