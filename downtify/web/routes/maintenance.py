"""The Maintenance page's API (admins): what heavy library jobs are
running, waiting or interrupted, the memory they share, and a way to
start the ones that need no options. The turn-taking itself is in
:mod:`downtify.maintenance.coordinator`.

``GET /api/maintenance``
    The whole picture in one reading.
``POST /api/maintenance/start/{kind}``
    Start (or queue) a job that needs no options.
``DELETE /api/maintenance/runs/{run_id}``
    Drop a waiting or interrupted run from the lists.
``POST /api/maintenance/runs/{run_id}/move``
    Put a waiting run at a place in the line (body ``{"position": n}``).
``POST /api/maintenance/pause``
    Pause or resume the line (body ``{"paused": bool}``). Pausing it
    turns Focus off.
``POST /api/maintenance/focus``
    Turn Focus on or off (body ``{"on": bool}``), see
    :mod:`downtify.maintenance.focus`.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from pydantic import BaseModel

from downtify.core import paths
from downtify.discovery import artist_art_sharpen
from downtify.doctor import ai as doctor_ai
from downtify.integrations import notifications
from downtify.library.catalog import list_library_entries
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import focus as focus_module
from downtify.maintenance import gate, memory_guard
from downtify.maintenance import jobs as maintenance_jobs
from downtify.maintenance import slots as maintenance_slots
from downtify.maintenance.coordinator import (
    HEAVY_KINDS,
    Coordinator,
    _matching_kind,
)
from downtify.maintenance.memory import (
    SUSTAIN_SECONDS,
    MemoryReading,
    recommend_limit,
)
from downtify.playlists import cover_upgrade
from downtify.services import state as app_state
from downtify.upgrade import store as upgrade_store
from downtify.upgrade import youtube_upgrade
from downtify.web.admin_access import admin_user
from downtify.web.routes import artists as _artists_routes  # noqa: F401
from downtify.web.routes import covers as covers_routes
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import library_tools as library_tools_routes
from downtify.web.routes import navidrome_ratings as ratings_routes
from downtify.web.routes import notifications as notifications_routes

router = APIRouter(
    prefix='/api/maintenance', dependencies=[Depends(admin_user)]
)

FILE_NAME = 'maintenance.json'
LOOP_SECONDS = 3

#: Kinds that need no options: the page can start these itself. The
#: others have their own screen, where the options are chosen.
STARTABLE_NOW = (
    'doctor_health',
    'doctor_broken',
    'doctor_formats',
    'loudness',
    # With the saved options, as the repeat schedule runs them.
    'ratings',
    'artist_art_sharpen',
    'cover_upgrade',
)


def _can_start(kind: str) -> bool:
    """Whether the page can start *kind* itself. "Find formats to convert"
    with no formats saved has nothing to look for: its section, where
    they are picked, starts it."""

    if kind not in STARTABLE_NOW:
        return False
    if kind == 'doctor_formats':
        settings = doctor_routes._state_settings() or {}
        return bool(settings.get('avoid_formats'))
    return True


def _stop_doctor() -> None:
    doctor_routes._job['cancel'] = True


def _stop_upgrade() -> None:
    library_tools_routes._require_upgrade_runner().cancel()


def _stop_loudness() -> None:
    runner = app_state.state.loudness_analyzer
    if runner is not None:
        # Pausing ends the scan's turn; Resume carries on where it was.
        runner.pause()


def _stop_ratings() -> None:
    if ratings_routes._job:
        ratings_routes._job['cancel'] = True


def _stop_youtube_upgrade() -> None:
    youtube_upgrade.runner().stop()


#: How the queue board's Stop ends a running job of each kind: the same
#: call as the Stop (or Cancel, or Pause) of its own section. Each ends
#: after the item it is on and keeps what it finished. A kind not listed
#: has no stop: its row links to its section.
STOPS = {
    'doctor_health': _stop_doctor,
    'doctor_formats': _stop_doctor,
    'doctor_convert': _stop_doctor,
    'doctor_broken': _stop_doctor,
    'upgrade_run': _stop_upgrade,
    'loudness': _stop_loudness,
    'ratings': _stop_ratings,
    'youtube_upgrade': _stop_youtube_upgrade,
    'youtube_recheck': _stop_youtube_upgrade,
    'cover_upgrade': cover_upgrade.check.stop,
    'artist_art_sharpen': artist_art_sharpen.stop,
}


#: Where a running task of a source that is not a heavy kind is shown.
_SCREENS = {
    'ratings': 'Maintenance',
    'wanted': 'Monitor',
    'backup': 'Settings',
    'youtube_upgrade': 'Maintenance',
}

#: The Maintenance section of a running task that is not a heavy kind.
_SECTIONS = {
    'youtube_upgrade': 'youtube-upgrade',
}

#: The Maintenance page's sections that show a count in their header.
SECTION_IDS = ('library-upgrade', 'youtube-upgrade', 'low-bitrate', 'doctor')
#: How long the section counts are kept: the page asks every few seconds.
SECTION_COUNT_SECONDS = 5.0
_section_counts: Optional[dict[str, dict[str, Optional[int]]]] = None
_section_counts_at: Optional[float] = None


def configure() -> Coordinator:
    """Build the coordinator and load what it saved (at startup)."""

    coord = Coordinator(
        sources=notifications_routes.maintenance_tasks,
        settings=lambda: app_state.state.settings,
        emit=_emit,
        sustain_seconds=SUSTAIN_SECONDS,
    )
    coord.configure(paths.DATABASE_DIR / FILE_NAME)
    coordinator_module.coordinator = coord
    memory_guard.stats.configure(paths.DATABASE_DIR / memory_guard.FILE_NAME)
    memory_guard.guard = memory_guard.MemoryGuard(memory_guard.stats, _emit)
    return coord


def _emit(event: str, title: str, text: str) -> None:
    notifications.emit(event, title, text)


async def maintenance_loop() -> None:
    """Let the coordinator look every few seconds; never stops."""

    gate.set_loop(asyncio.get_running_loop())
    counting: Optional[asyncio.Future] = None
    while True:
        coord = coordinator_module.coordinator
        if coord is not None:
            try:
                if counting is None or counting.done():
                    # Apart from the tick: counting a big library is slow.
                    counting = asyncio.ensure_future(
                        asyncio.to_thread(refresh_song_count)
                    )
                await asyncio.to_thread(coord.tick)
            except Exception:
                logger.opt(exception=True).warning('maintenance: tick failed')
            try:
                await memory_guard_tick(coord)
            except Exception:
                logger.opt(exception=True).warning('memory guard: tick failed')
            try:
                await focus_module.focus.tick(coord)
            except Exception:
                logger.opt(exception=True).warning('focus: tick failed')
        await asyncio.sleep(LOOP_SECONDS)


async def memory_guard_tick(coord: Coordinator) -> None:
    """Hand the memory level to the download queue and the watch
    checks, and note what each kind of work uses
    (:mod:`downtify.maintenance.memory_guard`)."""

    # Imported here: the monitor and the download service import a lot.
    from downtify.downloads.queue import queue_pause  # noqa: PLC0415
    from downtify.monitor import core as monitor_core  # noqa: PLC0415
    from downtify.services import downloads as download_service  # noqa: PLC0415
    from downtify.services.settings import (  # noqa: PLC0415
        clamp_parallel_downloads,
    )

    guard = memory_guard.guard
    if guard is None:
        return
    settings = app_state.state.settings
    activity = memory_guard.Activity(
        downloads=queue_pause.running_total,
        slots=clamp_parallel_downloads(settings.get('max_parallel_downloads')),
        checks=monitor_core.checks_active(),
        jobs=coord.running_kinds(),
    )
    level, cap, save = guard.step(
        coord.memory_now(),
        activity,
        titles={kind: spec.title for kind, spec in HEAVY_KINDS.items()},
        manual_budget=bool(settings.get('memory_budget_gb')),
    )
    before = queue_pause.memory_level
    queue_pause.set_memory(level, cap)
    if level != before:
        logger.info('Memory guard: {} -> {}', before, level)
        await download_service.broadcast_queue_state()
    if save:
        await asyncio.to_thread(memory_guard.stats.save)


def _require() -> Coordinator:
    coord = coordinator_module.coordinator
    if coord is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return coord


def _hand_fix(kind: str) -> bool:
    """A fix asked for by hand (one per song or group, e.g. an AI helper
    merge): the page doesn't open its section for each of them."""

    spec = maintenance_jobs.get(kind)
    return bool(spec and spec.hand_fix)


def _kind_info(kind: str) -> dict[str, Any]:
    info = HEAVY_KINDS.get(kind)
    return {
        'title': info.title if info else kind,
        'screen': info.screen if info else 'Settings',
        'section': info.section if info else '',
    }


#: Songs in the library, counted by the loop and shown by the page: a
#: request never walks the library listing itself.
SONG_COUNT_SECONDS = 600
_songs_count = 0
_songs_at: Optional[float] = None


def refresh_song_count(now: Optional[float] = None) -> None:
    """Count the library again when the last count is old (worker thread)."""

    global _songs_count, _songs_at
    now = time.monotonic() if now is None else now
    if _songs_at is not None and now - _songs_at < SONG_COUNT_SECONDS:
        return
    _songs_at = now
    try:
        _songs_count = len(list_library_entries(app_state.library_context()))
    except Exception:
        logger.opt(exception=True).debug('maintenance: song count failed')


def _songs() -> int:
    return _songs_count


def song_count() -> Optional[int]:
    """Songs in the library at the last count; None before the first."""

    return None if _songs_at is None else _songs_count


def _library_upgrade_count() -> Optional[int]:
    """Songs the Library upgrade still has to do, by its latest run:

    - ready (scanned, not started): the songs the scan found something
      to improve on, the ``tracks`` of its stored summary;
    - running or paused: the songs still left, queued or being worked on
      (``library_upgrade_jobs`` has one row per song of a run, so this
      is one count grouped by status, on its ``(run_id, status)`` index);
    - scanning, done or cancelled, no run, or no runner store: None.
    """

    runner = getattr(app_state.state, 'upgrade_runner', None)
    db = getattr(runner, 'db', None)
    if db is None:
        return None
    run = db.latest_run()
    if run is None:
        return None
    state = run.get('state')
    if state == upgrade_store.STATE_READY:
        summary = run.get('summary') or {}
        if 'tracks' not in summary:
            return None
        return int(summary['tracks'] or 0)
    if state in {upgrade_store.STATE_RUNNING, upgrade_store.STATE_PAUSED}:
        counts = db.counts(int(run['id']))
        return int(counts['queued']) + int(counts['running'])
    return None


def _youtube_upgrade_count() -> Optional[int]:
    """Files the YouTube upgrade found no acceptable slskd copy for,
    the songs Recheck can look at again: a failed search or download is
    not counted (it is no verdict on slskd's copies).

    None until it has looked at any file (no rows at all), so a fresh
    server doesn't say "0 without a slskd copy"."""

    store = getattr(app_state.state, 'youtube_upgrade', None)
    if store is None:
        return None
    if not store.counts():
        return None
    return store.count_no_copy()


def _low_bitrate_count() -> Optional[int]:
    """Songs in the last low-bitrate report (kept in memory)."""

    from downtify.web.routes import low_bitrate  # noqa: PLC0415

    return low_bitrate.report_total()


def _doctor_count() -> Optional[int]:
    """Problems the Doctor's last health check found, from its stored
    result (kept in memory: None until a check has run since the server
    started). It is what the Doctor's own badges add up: slskd leftover
    files (unless slskd works in place), duplicate-song groups, playlist
    groups to merge, and Navidrome duplicate and orphan playlists. Songs
    that were relinked are good news, not problems, so they aren't
    counted. No new scan."""

    from downtify.web.routes import doctor  # noqa: PLC0415

    health = (doctor._last.get('health') or {}).get('result')
    if not health:
        return None
    slskd = health.get('slskd') or {}
    leftovers = (
        0 if slskd.get('in_place') else int(slskd.get('leftovers') or 0)
    )
    nd = health.get('navidrome') or {}
    return (
        leftovers
        + len((health.get('duplicates') or {}).get('groups') or [])
        + len((health.get('playlists') or {}).get('groups') or [])
        + len(nd.get('duplicates') or [])
        + len(nd.get('orphans') or [])
    )


def _safe_count(read: Any) -> Optional[int]:
    try:
        return read()
    except Exception:
        logger.opt(exception=True).debug('maintenance: section count failed')
        return None


def forget_section_counts() -> None:
    """Read the section counts again at the next request."""

    global _section_counts, _section_counts_at
    _section_counts = None
    _section_counts_at = None


def section_counts(
    now: Optional[float] = None,
) -> dict[str, dict[str, Optional[int]]]:
    """``{section: {count}}`` for the sections that show one; None is
    "not scanned yet" or "not known". Kept a few seconds: each count is
    one stored value (a database count or a memory read), never a walk of
    the library."""

    global _section_counts, _section_counts_at
    now = time.monotonic() if now is None else now
    if (
        _section_counts is not None
        and _section_counts_at is not None
        and now - _section_counts_at < SECTION_COUNT_SECONDS
    ):
        return _section_counts
    counts = {
        'library-upgrade': {'count': _safe_count(_library_upgrade_count)},
        'youtube-upgrade': {'count': _safe_count(_youtube_upgrade_count)},
        'low-bitrate': {'count': _safe_count(_low_bitrate_count)},
        'doctor': {'count': _safe_count(_doctor_count)},
    }
    _section_counts, _section_counts_at = counts, now
    return counts


def _view(
    coord: Coordinator,
    sections: Optional[dict[str, dict[str, Optional[int]]]] = None,
) -> dict[str, Any]:
    raw = coord.view()
    reading = raw['reading'] or MemoryReading(None, None, None, 'unknown')
    setting = app_state.state.settings.get('memory_budget_gb') or 0
    # Every download at once: the shared slots and any kept for
    # maintenance.
    parallel = int(
        app_state.state.settings.get('max_parallel_downloads') or 0
    ) + maintenance_slots.dedicated(app_state.state.settings)
    rec = recommend_limit(_songs(), parallel)
    highest = memory_guard.stats.highest()
    tasks = raw['tasks']
    # The queue's own runs, by the task each is joined to.
    owners = {
        r['task_key']: HEAVY_KINDS.get(r['kind'])
        for r in raw['running']
        if r.get('task_key')
    }
    run_ids = {
        r['task_key']: r['run_id'] for r in raw['running'] if r.get('task_key')
    }
    running = []
    for task in tasks:
        if task.state != 'running':
            continue
        kind = owners.get(task.key) or _matching_kind(task)
        running.append({
            'key': task.key,
            # The queue run behind it (None for jobs outside the queue):
            # the same run first shows as ``run:<id>``, then as its task.
            'run_id': run_ids.get(task.key),
            'kind': kind.kind if kind else task.kind,
            # One title per job: the board's, as in line and in Recent.
            'title': kind.title if kind else task.title,
            'done': task.done,
            'total': task.total,
            'step': task.step,
            'step_key': task.step_key,
            # Paused by hand: still holds the queue's turn, not working.
            'paused': task.step_key == 'paused',
            'eta_seconds': coord.eta_seconds(task.key, task.done, task.total)
            if kind
            else None,
            'heavy': kind is not None,
            'screen': kind.screen
            if kind
            else _SCREENS.get(task.kind, 'Settings'),
            'section': kind.section if kind else _SECTIONS.get(task.kind, ''),
            'hand_fix': _hand_fix(kind.kind if kind else task.kind),
            # The board can stop it (a queue run of a kind with a stop).
            'stoppable': bool(
                run_ids.get(task.key) and kind and kind.kind in STOPS
            ),
        })
    shown = {row['key'] for row in running}
    for run in raw['running']:
        # Started, but its task is not seen running (yet, or any more:
        # the next reading ends it). It still holds the queue's turn.
        if run.get('task_key') in shown:
            continue
        info = _kind_info(run['kind'])
        running.append({
            'key': f'run:{run["run_id"]}',
            'run_id': run['run_id'],
            'kind': run['kind'],
            'title': info['title'],
            'done': 0,
            'total': 0,
            'step': '',
            'step_key': '',
            'paused': False,
            'eta_seconds': None,
            'heavy': True,
            'screen': info['screen'],
            'section': info['section'],
            'hand_fix': _hand_fix(run['kind']),
            'stoppable': run['kind'] in STOPS,
        })
    return {
        'checked_at': raw['checked_at'],
        'memory': {
            'used': reading.used,
            'limit': reading.limit,
            'machine': reading.machine,
            'source': reading.source,
            'budget': raw['budget'],
            'level': raw['level'],
            'setting_gb': setting,
        },
        'recommendation': {
            'gb': rec.gb,
            'parts': [{'key': k, 'mib': mib} for k, mib in rec.parts],
            # From the highest use seen, once there is one.
            'measured_gb': memory_guard.limit_for(highest)
            if highest
            else None,
            'highest': highest,
        },
        'usage': [
            {
                **row,
                'title': HEAVY_KINDS[
                    row['key'][len(memory_guard.JOB_PREFIX) :]
                ].title
                if row['key'].startswith(memory_guard.JOB_PREFIX)
                and row['key'][len(memory_guard.JOB_PREFIX) :] in HEAVY_KINDS
                else None,
            }
            for row in memory_guard.stats.summary()
        ],
        'paused': raw['paused'],
        'held': raw['held'],
        'focus': focus_module.focus.view(),
        'running': running,
        'waiting': [
            {
                'run_id': r['run_id'],
                'kind': r['kind'],
                'title': _kind_info(r['kind'])['title'],
                'position': r['position'],
                'screen': _kind_info(r['kind'])['screen'],
                'section': _kind_info(r['kind'])['section'],
            }
            for r in raw['waiting']
        ],
        'interrupted': [
            {
                'run_id': r['run_id'],
                'kind': r['kind'],
                'title': _kind_info(r['kind'])['title'],
                'screen': _kind_info(r['kind'])['screen'],
                'section': _kind_info(r['kind'])['section'],
                'can_start': _can_start(r['kind']),
            }
            for r in raw['interrupted']
        ],
        'history': [
            {
                'run_id': r['run_id'],
                'kind': r['kind'],
                'title': _kind_info(r['kind'])['title'],
                'section': _kind_info(r['kind'])['section'],
                'state': r['state'],
                'started_at': r.get('started_at'),
                'finished_at': r.get('finished_at'),
                'error': r.get('error'),
                # A refused start's code: the page says it in the
                # reader's language.
                'error_code': r.get('error_code'),
                # A skipped run: the job it needed and how that ended.
                'cause_kind': r.get('cause_kind'),
                'cause_title': _kind_info(r['cause_kind'])['title']
                if r.get('cause_kind')
                else None,
                'cause_state': r.get('cause_state'),
            }
            for r in raw['history']
        ],
        'startable': [
            {
                'kind': kind,
                'title': info.title,
                'screen': info.screen,
                'section': info.section,
                'can_start': _can_start(kind),
            }
            for kind, info in HEAVY_KINDS.items()
        ],
        'sections': {
            **(section_counts() if sections is None else sections),
            # The AI helper runs no job: its header says whether it is on,
            # and its body follows the Doctor (a job running, sections out
            # of date after a repair) and counts the suggestions waiting.
            # In-memory reads, never cached.
            # The artist picture pass: how far it got (in memory).
            'artist-pictures': _artist_pictures(),
            'ai-helper': {
                'running': doctor_ai.helper.running,
                'waiting': len(doctor_ai.helper.waiting()),
                'doctor_busy': doctor_routes._busy(),
                'stale': sorted(doctor_routes._stale),
            },
        },
    }


@router.get('')
async def maintenance_view() -> dict[str, Any]:
    coord = _require()
    coord.touch()
    # Database reads: off the event loop.
    sections = await asyncio.to_thread(section_counts)
    return _view(coord, sections)


@router.post('/start/{kind}')
async def maintenance_start(kind: str) -> Any:
    """Start (or queue) a job with no options: the kind's own ``build``
    makes it, with what the job's page would choose by default. The
    refusals its own page gives (the same Doctor job already running or
    waiting, a running scan) still answer at once."""

    if kind not in STARTABLE_NOW:
        raise HTTPException(status_code=404, detail='Unknown job')
    _require()
    if kind.startswith('doctor_'):
        doctor_routes.refuse_if_running(kind)
        if kind == 'doctor_formats':
            doctor_routes.formats_starter()  # no saved formats: 400
    elif kind == 'loudness':
        await library_tools_routes.refuse_if_loudness_active()
    elif kind == 'ratings':
        ratings_routes.refuse_now()
    elif kind == 'artist_art_sharpen' and artist_art_sharpen.running():
        raise HTTPException(409, detail={'code': 'already_running'})
    elif kind == 'cover_upgrade':
        covers_routes.refuse_if_running()
    return await gate.run(kind, options={})


def _artist_pictures() -> Optional[dict[str, Any]]:
    run = artist_art_sharpen.run_report()
    if run is None:
        return None
    return {
        key: run.get(key)
        for key in (
            'active',
            'done',
            'total',
            artist_art_sharpen.REPLACED,
            artist_art_sharpen.KEPT,
            artist_art_sharpen.SKIPPED,
            'stopped',
            'error',
        )
    }


@router.post('/runs/{run_id}/stop')
async def maintenance_stop(run_id: str) -> dict[str, Any]:
    """Stop the running job of queue run *run_id*, as its section's own
    Stop would: it ends after the item it is on, keeps what it did, and
    the next job in line starts."""

    coord = _require()
    run = next(
        (r for r in coord.view()['running'] if r['run_id'] == run_id), None
    )
    if run is None:
        raise HTTPException(status_code=404, detail='No such running job')
    stop = STOPS.get(run['kind'])
    if stop is None:
        raise HTTPException(409, detail={'code': 'cannot_stop'})
    await asyncio.to_thread(stop)
    return {'stopping': run_id}


@router.delete('/runs/{run_id}')
async def maintenance_remove(run_id: str) -> dict[str, Any]:
    coord = _require()
    if not coord.remove(run_id):
        raise HTTPException(status_code=404, detail='No such run')
    return {'removed': run_id}


class MoveBody(BaseModel):
    position: int


class PauseBody(BaseModel):
    paused: bool


@router.post('/runs/{run_id}/move')
async def maintenance_move(run_id: str, body: MoveBody) -> dict[str, Any]:
    coord = _require()
    if not coord.move(run_id, body.position):
        raise HTTPException(status_code=404, detail='No such waiting run')
    return {'moved': run_id}


@router.post('/pause')
async def maintenance_pause(body: PauseBody) -> dict[str, Any]:
    coord = _require()
    coord.set_paused(body.paused)
    if body.paused:
        # Downloads would wait for as long as the line is paused.
        await focus_module.focus.turn_off('queue_paused')
    # As it is now: a later click may have changed it meanwhile.
    return {'paused': coord.paused}


class FocusBody(BaseModel):
    on: bool


@router.post('/focus')
async def maintenance_focus(body: FocusBody) -> dict[str, Any]:
    if not body.on:
        return await focus_module.focus.turn_off('admin')
    _require()
    try:
        return await focus_module.focus.turn_on()
    except focus_module.NotSaved as exc:
        raise HTTPException(500, detail='Could not save Focus mode') from exc
