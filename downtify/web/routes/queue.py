"""HTTP routes: queue.

* ``GET  /api/queue``, ``DELETE /api/queue``, ``DELETE /api/queue/item``
  and ``DELETE /api/queue/completed`` (drop finished jobs only)
* ``GET  /api/queue/missing``, ``DELETE /api/queue/missing`` (``{song_ids}``:
  off the list, a watch goes on trying them) and ``POST
  /api/queue/missing/restore``
* ``GET  /api/queue/state``, ``POST /api/queue/pause`` and ``POST
  /api/queue/resume`` (``{paused, focus, state, active}``: a paused queue
  starts nothing new and lets running downloads finish - ``state`` is
  ``running``, ``pausing`` while some still run, then ``paused``; the
  switch and the unfinished jobs survive a restart, see
  :mod:`downtify.downloads.queue`. ``focus``: Focus mode holds normal
  downloads, ``paused`` is true then too; resuming turns it off, see
  :mod:`downtify.maintenance.focus`)
"""

from __future__ import annotations

import asyncio
from typing import (
    Any,
)

from fastapi import (
    APIRouter,
    Body,
    Depends,
    Query,
    Request,
)
from loguru import logger

from downtify.downloads.queue import (
    queue_pause,
)
from downtify.downloads.still_missing import still_missing
from downtify.maintenance import focus as focus_module
from downtify.monitor.core import (
    KIND_PODCAST,
)
from downtify.services import downloads as download_service
from downtify.services.state import state
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


def _queue_job_visible(job: dict[str, Any], request: Request) -> bool:
    """Whether the queue *job* is *request*'s own (admins see every job).

    A shared job is visible to every account waiting on it; an ownerless
    job (a system retry with no waiter yet) is admin-only.
    """

    if deps.request_is_admin(request):
        return True
    return deps.request_user_id(request) in download_service.job_users(job)


@router.get('/api/queue')
def get_queue(request: Request) -> list[dict[str, Any]]:
    """The download queue: everyone's for an admin, one's own otherwise.

    Every row carries ``position``: the 1-based place among the still
    waiting jobs (``queued`` + ``downloading``) in the order shown, or
    ``None`` once finished. An admin's positions are global, a user's
    count their own slice. ``user_ids`` is the sorted waiter list; a
    shared job shows the same row (and the same position) to everyone
    waiting on it.
    """

    rows: list[dict[str, Any]] = []
    position = 0
    for job in state.download_jobs.values():
        if not _queue_job_visible(job, request):
            continue
        row = dict(job)
        row.pop(download_service.SAVED_FAILED, None)
        if job.get('status') in {'queued', 'downloading'}:
            position += 1
            row['position'] = position
        else:
            row['position'] = None
        row['user_ids'] = sorted(download_service.job_users(job))
        rows.append(row)
    return rows


@router.get('/api/queue/missing')
async def queue_still_missing(request: Request) -> dict[str, Any]:
    """Every song that failed to download and hasn't come in since:
    the watches' failing songs and the saved failed queue jobs, merged
    (see :mod:`downtify.downloads.still_missing`). Saved, so it survives a reload
    or a restart. One's own (every one for an admin)."""

    return await asyncio.to_thread(_still_missing_for, request)


@router.delete('/api/queue/missing')
async def remove_still_missing(
    request: Request, song_ids: list[str] = Body(embed=True)
) -> dict[str, int]:
    """Take *song_ids* off the "Still missing" list. A failed queue job
    is forgotten. A watch goes on trying its song as seldom as before,
    without listing it again. One's own (every one for an admin)."""

    return await asyncio.to_thread(_remove_missing, request, song_ids)


@router.post('/api/queue/missing/restore')
async def restore_still_missing(request: Request) -> dict[str, int]:
    """List the watches' removed songs again."""

    def restore() -> int:
        db = state.monitor_db
        if db is None:
            return 0
        return db.history.restore_failures(_own_watches(request))

    return {'restored': await asyncio.to_thread(restore)}


def _own_watches(request: Request) -> dict[int, dict[str, Any]]:
    """The watches whose missing songs *request* sees, by id."""

    db = state.monitor_db
    if db is None:
        return {}
    owner = (
        None
        if deps.request_is_admin(request)
        else deps.request_user_id(request)
    )
    return {
        watch.id: {'id': watch.id, 'name': watch.name, 'kind': watch.kind}
        for watch in db.list_playlists(owner)
        if watch.kind != KIND_PODCAST
    }


def _own_failed_jobs(request: Request) -> list[Any]:
    """The saved failed queue jobs *request* sees."""

    store = state.pending_downloads
    if store is None:
        return []
    admin = deps.request_is_admin(request)
    user_id = deps.request_user_id(request)
    try:
        return [
            row
            for row in store.failed_rows()
            if admin or (user_id and user_id in row.user_ids)
        ]
    except Exception:
        logger.exception('Could not read the saved failed downloads')
        return []


def _remove_missing(request: Request, song_ids: list[str]) -> dict[str, int]:
    wanted = {str(sid) for sid in song_ids if sid}
    listed = {s['song_id'] for s in _still_missing_for(request)['songs']}
    jobs = {row.song_id for row in _own_failed_jobs(request)} & wanted
    for song_id in jobs:
        job = state.download_jobs.get(song_id)
        if job is not None and job.get('status') == 'error':
            del state.download_jobs[song_id]
    download_service.drop_failed(jobs)
    db = state.monitor_db
    if db is not None:
        db.history.dismiss_failures(_own_watches(request), wanted)
    return {'removed': len(wanted & listed)}


def _still_missing_for(request: Request) -> dict[str, Any]:
    watches = _own_watches(request)
    watch_rows: list[dict[str, Any]] = []
    db = state.monitor_db
    if db is not None:
        watch_rows = db.history.all_failures(watches)
    queue_rows = _own_failed_jobs(request)
    running: set[str] = set()
    for song_id in {row.song_id for row in queue_rows}:
        job = state.download_jobs.get(song_id)
        if job is not None and job.get('status') in {'queued', 'downloading'}:
            running.add(song_id)
    downloaded: set[str] = set()
    if db is not None:
        ids = {str(r['track_id']) for r in watch_rows}
        ids |= {row.song_id for row in queue_rows}
        downloaded = db.history.downloaded_track_ids(ids)
    removed = {str(r['track_id']) for r in watch_rows if r.get('dismissed_at')}
    songs = still_missing(
        [r for r in watch_rows if not r.get('dismissed_at')],
        watches,
        queue_rows,
        downloaded=downloaded,
        running=running,
    )
    return {
        'songs': songs,
        'total': len(songs),
        # Taken off the list by hand and still missing.
        'removed': len(removed - downloaded),
    }


@router.delete('/api/queue')
def clear_queue(request: Request) -> dict:
    """Clear the queue. A job that hasn't started yet never starts;
    downloads already running finish."""

    if deps.request_is_admin(request):
        state.download_jobs.clear()
        download_service.drop_pending()
        download_service.drop_failed()
        return {'cleared': True}
    removed = [
        key
        for key, job in list(state.download_jobs.items())
        if _queue_job_visible(job, request)
    ]
    for song_id in removed:
        del state.download_jobs[song_id]
    download_service.drop_pending(removed)
    download_service.drop_failed(removed)
    return {'cleared': True}


@router.delete('/api/queue/completed')
def clear_completed_queue(request: Request) -> dict:
    """Remove finished jobs so a new playlist queue is easier to read."""
    removed = [
        song_id
        for song_id, job in list(state.download_jobs.items())
        if job.get('status') == 'done' and _queue_job_visible(job, request)
    ]
    for song_id in removed:
        del state.download_jobs[song_id]
    return {'removed': len(removed)}


@router.delete('/api/queue/item')
def remove_queue_item(request: Request, song_id: str = Query(...)) -> dict:
    job = state.download_jobs.get(song_id)
    if job is not None and _queue_job_visible(job, request):
        del state.download_jobs[song_id]
        download_service.drop_pending([song_id])
        download_service.drop_failed([song_id])
        return {'removed': True}
    return {'removed': False}


@router.get('/api/queue/state')
def get_queue_state(request: Request) -> dict[str, Any]:
    """Whether the queue is paused: ``{paused, focus, state, active}``.

    ``paused`` is true while normal downloads wait for any reason;
    ``focus`` says Focus holds them (maintenance downloads go on and,
    unless the queue is really paused too, aren't in ``active``).

    ``state`` is ``running``, ``pausing`` (paused, ``active`` downloads
    still finishing) or ``paused``; ``active`` counts the downloads
    running right now, everyone's. Each change is also a ``queue_state``
    WebSocket frame.
    """

    return {
        **download_service.global_queue_status(),
        'monitors_paused': queue_pause.blocked,
        'global_pause_supported': True,
        'can_control': deps.request_is_admin(request)
        and getattr(getattr(request.state, 'principal', None), 'kind', '')
        != 'device',
    }


@router.post('/api/queue/pause')
async def pause_queue() -> dict[str, Any]:
    """Start no new download until resumed; running ones finish. Focus
    stays on, and downloads stay paused after it."""

    download_service.admin_took_over()
    focus_module.focus.keep_paused_after()
    return await download_service.set_queue_paused(True)


@router.post('/api/queue/resume')
async def resume_queue() -> dict[str, Any]:
    """Carry on with the waiting jobs, with the current settings. Focus
    holds them too, so this also turns it off."""

    download_service.admin_took_over()
    # At once: a pause pressed while this waits for Focus must win.
    focus_module.focus.resume_downloads()
    await focus_module.focus.turn_off('downloads_resumed')
    return await download_service.queue_pause_changed()
