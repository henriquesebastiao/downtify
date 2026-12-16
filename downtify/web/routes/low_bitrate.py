"""Low-bitrate report API (admins). The logic is in
:mod:`downtify.upgrade.low_bitrate`.

``GET /api/library/low-bitrate``
    The report: files under the threshold, each with the candidates its
    last search found and where its replacement stands. Writes nothing.
``POST /api/library/low-bitrate/search``
    Look for better copies of some files on Soulseek. Writes nothing:
    the candidates are kept here, in memory, for the page to show.
``POST /api/library/low-bitrate/replace``
    Replace files with the copies the admin chose. Each one is a queue
    job (the usual progress, in the shared download slot); the old file
    is merged into the new one the way the Doctor merges duplicates and
    goes to the music trash, so it can be restored.

Nothing is replaced without that last request, and it only takes
candidate ids a search on this server returned: a peer or file name
can't be sent in from outside.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import replace as replace_spec
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from loguru import logger
from pydantic import BaseModel, Field

from downtify.doctor.duplicate_merge import (
    MergeError,
    finish_merge,
    leftover_references,
    plan_merge,
    relink_duplicates,
)
from downtify.downloads.downloader import DOWNLOAD_EXECUTOR
from downtify.downloads.file_providers import guess_provider
from downtify.downloads.queue import queue_pause
from downtify.library.cache_keys import file_content_key
from downtify.library.catalog import (
    entry_content_key,
    list_library_entries,
    merge_library_listing_file,
    resolve_library_file,
)
from downtify.library.paths import library_stored_path
from downtify.library.trash import TrashError
from downtify.maintenance import gate as maintenance_gate
from downtify.maintenance import jobs
from downtify.maintenance import slots as maintenance_slots
from downtify.services import activity as activity_service
from downtify.services import downloads as download_service
from downtify.services import library_events, playlist_sync
from downtify.services import state as app_state
from downtify.upgrade import low_bitrate as lb
from downtify.web.admin_access import admin_user
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import library_tools as library_tools_routes
from downtify.web.routes import playlists as playlists_routes
from downtify.web.routes import trash as trash_routes

router = APIRouter(
    prefix='/api/library/low-bitrate', dependencies=[Depends(admin_user)]
)

#: Files one search or replace request may name.
MAX_FILES = 50
#: Searches run at once (each also holds an slskd parallel slot).
SEARCH_PARALLEL = 2
#: A search result older than this is searched again before replacing.
SEARCH_TTL_SECONDS = 6 * 3600

#: ``{file: {state, candidates, rows, error, searched_at, lossless}}``;
#: ``rows`` (the peers' raw file rows) never leave the server.
_searches: dict[str, dict[str, Any]] = {}
#: ``{file: {state, job_id, message, code, new_file, ...}}``.
_replacements: dict[str, dict[str, Any]] = {}
_search_slots: Optional[asyncio.Semaphore] = None
#: Files asked for and not yet taken by a search run, with their entry and
#: whether lossless copies count.
_pending: dict[str, tuple[dict[str, Any], bool]] = {}
#: The latest search run, for the notifications: ``{id, files, results,
#: error}``. Files asked for while one runs join it; ``results`` says how
#: each file's search ended (``found``, ``nothing`` or ``failed``).
_search_run: Optional[dict[str, Any]] = None
#: Replacements asked for and not yet started, as for :data:`_pending`:
#: ``{file: (candidate, entry, user_id)}``. The entry is ``None`` for one
#: known only from a run saved before a restart.
_pending_replace: dict[str, tuple[str, Optional[dict[str, Any]], int]] = {}
#: The latest replace run, for the Maintenance page: ``{id, files}``.
#: Files replaced while one runs join it.
_replace_run: Optional[dict[str, Any]] = None
#: Songs in the last report built (any threshold), less those replaced
#: since; None before the first since the server started. The
#: Maintenance page shows it without reading the library again.
_last_report_total: Optional[int] = None


def _search_outcome(file: str) -> str:
    found = _searches.get(file) or {}
    if found.get('state') == 'error':
        return 'failed'
    return 'found' if found.get('candidates') else 'nothing'


def _join_search_run(files: list[str]) -> None:
    global _search_run
    run = _search_run
    report = search_report()
    if run is None or report is None or not report['active']:
        run = _search_run = {
            'id': uuid.uuid4().hex[:12],
            'files': set(),
            'results': {},
            'error': '',
        }
    run['files'].update(files)


def _searched(file: str, outcome: Optional[str]) -> None:
    """*file*'s search ended (*outcome*), or was not run (``None``)."""

    run = _search_run
    if run is None or file not in run['files']:
        return
    if outcome is None:
        run['files'].discard(file)
        run['results'].pop(file, None)
        return
    run['results'][file] = outcome
    if outcome == 'failed':
        run['error'] = str((_searches.get(file) or {}).get('code') or '')


def search_report() -> Optional[dict[str, Any]]:
    """The latest search run in counts; ``None`` before the first."""

    run = _search_run
    if run is None or not run['files']:
        return None
    # Copies first: the notifications read this from a worker thread.
    files, results = list(run['files']), dict(run['results'])
    # A file with no recorded end that is no longer queued or searching
    # (its search task never ran to the end) counts by what it shows.
    outcomes = [
        results.get(file)
        or (
            'searching'
            if (_searches.get(file) or {}).get('state')
            in {'queued', 'searching'}
            else _search_outcome(file)
        )
        for file in files
    ]
    searching = outcomes.count('searching')
    return {
        'id': run['id'],
        'active': searching > 0,
        'total': len(outcomes),
        'searching': searching,
        'found': outcomes.count('found'),
        'nothing': outcomes.count('nothing'),
        'failed': outcomes.count('failed'),
        'error': run['error'],
    }


def report_total() -> Optional[int]:
    """Songs in the last report built, less those replaced since; None
    before the first."""

    return _last_report_total


def _replaced_one() -> None:
    """A song of the report was replaced: one fewer left (never < 0)."""

    global _last_report_total
    if _last_report_total is not None:
        _last_report_total = max(0, _last_report_total - 1)


class Files(BaseModel):
    files: list[str] = Field(min_length=1, max_length=MAX_FILES)
    include_lossless: bool = False


class Choice(BaseModel):
    file: str = Field(min_length=1, max_length=4096)
    candidate: str = Field(min_length=1, max_length=64)


class Choices(BaseModel):
    items: list[Choice] = Field(min_length=1, max_length=MAX_FILES)


def _norm(value: str) -> str:
    return str(value or '').strip().replace('\\', '/')


def _settings() -> dict[str, Any]:
    downloader = app_state.state.downloader
    return dict(getattr(downloader, 'slskd_settings', None) or {})


def _slskd_ready() -> bool:
    settings = _settings()
    return bool(
        settings.get('enabled')
        and settings.get('base_url')
        and settings.get('api_key')
    )


def _entries() -> dict[str, dict[str, Any]]:
    ctx = app_state.library_context()
    return {entry['file']: entry for entry in list_library_entries(ctx)}


def _sources(rows: list[dict[str, Any]], entries: dict[str, Any]) -> None:
    """Fill in where each file came from (best effort)."""

    store = app_state.state.file_providers
    recorded: dict[str, str] = {}
    if store is not None:
        try:
            recorded = store.lookup({
                row['file']: entry_content_key(entries[row['file']])
                for row in rows
            })
        except Exception:
            logger.opt(exception=True).debug('Low bitrate: no providers')
    for row in rows:
        row['source'] = recorded.get(row['file']) or guess_provider(
            row['file']
        )


def _search_view(file: str) -> Optional[dict[str, Any]]:
    found = _searches.get(file)
    if found is None:
        return None
    return {key: value for key, value in found.items() if key != 'rows'}


def _report(threshold: int) -> dict[str, Any]:
    entries = _entries()
    rows = lb.report_rows(entries.values(), threshold)
    _sources(rows, entries)
    hand = app_state.state.hand_replaced
    for row in rows:
        row['search'] = _search_view(row['file'])
        row['replacement'] = _replacements.get(row['file'])
        if hand is not None:
            try:
                row['hand_replaced'] = hand.protected(row['file'])
            except Exception:
                row['hand_replaced'] = False
    global _last_report_total
    _last_report_total = len(rows)
    # Files replaced since are no longer in the listing; their result
    # stays on the page until it is reloaded.
    listed = {row['file'] for row in rows}
    done = [
        {'file': file, **result}
        for file, result in _replacements.items()
        if file not in listed
    ]
    return {
        'threshold': threshold,
        'tracks': rows,
        'total': len(rows),
        'size': sum(row['size'] for row in rows),
        'finished': done,
        'slskd': _slskd_ready(),
        'trash': app_state.state.library_trash is not None,
    }


@router.get('')
async def low_bitrate_report(
    threshold: int = Query(lb.DEFAULT_THRESHOLD_KBPS),
) -> dict[str, Any]:
    """Library files under *threshold* kbps (lossy only), lowest first,
    with their candidates and replacement state. Writes nothing."""

    return await asyncio.to_thread(_report, lb.clamp_threshold(threshold))


# ── Search ──────────────────────────────────────────────────────────────


def _search_one(file: str, entry: dict[str, Any], lossless: bool) -> None:
    song = lb.song_for_entry(entry)
    old_kbps = lb._kbps(entry.get('bitrate'))
    try:
        rows = lb.search_candidates(
            song, _settings(), old_kbps, include_lossless=lossless
        )
    except lb.UpgradeError as exc:
        _searches[file] = {
            'state': 'error',
            'code': exc.code,
            'candidates': [],
            'searched_at': time.time(),
            'lossless': lossless,
        }
        return
    except Exception:
        logger.opt(exception=True).warning(
            'Low bitrate: searching for {} failed', file
        )
        _searches[file] = {
            'state': 'error',
            'code': 'search_failed',
            'candidates': [],
            'searched_at': time.time(),
            'lossless': lossless,
        }
        return
    duration = float(entry.get('duration') or 0)
    _searches[file] = {
        'state': 'done',
        'candidates': [lb.public_candidate(row, duration) for row in rows],
        'rows': {lb.candidate_id(row): row for row in rows},
        'searched_at': time.time(),
        'lossless': lossless,
    }


async def _search_task(
    files: list[str], entries: dict[str, Any], lossless: bool
) -> None:
    global _search_slots
    if _search_slots is None:
        _search_slots = asyncio.Semaphore(SEARCH_PARALLEL)

    async def one(file: str) -> None:
        async with _search_slots:
            if _searches.get(file, {}).get('state') != 'queued':
                _searched(file, None)
                return
            _searches[file]['state'] = 'searching'
            try:
                await asyncio.to_thread(
                    _search_one, file, entries[file], lossless
                )
            finally:
                _searched(file, _search_outcome(file))

    await asyncio.gather(*(one(file) for file in files))


@router.post('/search', status_code=202)
async def low_bitrate_search(payload: Files) -> Any:
    """Look for better copies of *files* on Soulseek, in the background:
    ``{queued}``. The report shows each file's candidates as they come.
    When other heavy jobs hold the memory budget the search waits its
    turn: ``{waiting, position, run_id}``."""

    if not _slskd_ready():
        raise HTTPException(409, detail={'code': 'slskd_off'})
    entries = await asyncio.to_thread(_entries)
    files = []
    for raw in dict.fromkeys(_norm(f) for f in payload.files):
        if raw not in entries:
            continue
        if _searches.get(raw, {}).get('state') in {'queued', 'searching'}:
            continue
        if _replacements.get(raw, {}).get('state') in _ACTIVE:
            continue
        files.append(raw)
    if not files:
        return {'queued': 0}
    lossless = payload.include_lossless
    # Every request adds its files here. The coordinator keeps one run per
    # kind in line: a later request joins the waiting run (its files are
    # added to the run's options, see _merge_search), and that run's
    # start takes them all.
    for file in files:
        _pending[file] = (entries[file], lossless)
    return await maintenance_gate.run(
        'low_bitrate_find',
        options={
            'files': files,
            'include_lossless': lossless,
            'lossless_files': files if lossless else [],
        },
    )


def _search_start(files: Optional[list[str]] = None) -> dict[str, Any]:
    """Search for the pending *files* (every pending file when None):
    ``{queued}``."""

    if not _slskd_ready():
        raise HTTPException(409, detail={'code': 'slskd_off'})
    wanted = list(_pending) if files is None else files
    taken = {f: _pending.pop(f) for f in wanted if f in _pending}
    # Marked queued only now, so a search that waits its turn is not
    # taken for one that is running.
    chosen: dict[bool, dict[str, Any]] = {}
    for file, (entry, include_lossless) in taken.items():
        if _searches.get(file, {}).get('state') in {'queued', 'searching'}:
            continue
        _searches[file] = {
            'state': 'queued',
            'candidates': [],
            'lossless': include_lossless,
        }
        chosen.setdefault(include_lossless, {})[file] = entry
    _join_search_run([f for group in chosen.values() for f in group])
    for include_lossless, group in chosen.items():
        app_state.spawn_task(
            _search_task(list(group), group, include_lossless),
            name='low-bitrate-search',
        )
    return {'queued': sum(len(g) for g in chosen.values())}


def _build_low_bitrate_find(options: dict[str, Any]) -> Any:
    files = options.get('files')
    if not isinstance(files, list):
        # Saved before the files were (only their number).
        raise jobs.CannotRebuild('The saved search has no files')
    default = bool(options.get('include_lossless'))
    lossless_files = options.get('lossless_files')
    # After a restart the files asked for are no longer pending: read
    # them from the library again (in the coordinator's thread).
    lost = [
        file
        for file in files
        if file not in _pending
        and _searches.get(file, {}).get('state') not in {'queued', 'searching'}
    ]
    if lost:
        entries = _entries()
        for file in lost:
            if file in entries:
                lossless = (
                    file in lossless_files
                    if isinstance(lossless_files, list)
                    else default
                )
                _pending[file] = (entries[file], lossless)
    # Only this run's own files: one removed from the line, or one that
    # failed at its turn, left nothing behind (see _drop_search).
    return lambda: _search_start(list(files))


def _merge_search(old: dict[str, Any], new: dict[str, Any]) -> dict:
    """A search asked for while one waits joins it (saved, for a
    restart)."""

    files = list(old.get('files') or [])
    files += [f for f in new.get('files') or [] if f not in files]
    lossless = [
        *(old.get('lossless_files') or []),
        *(new.get('lossless_files') or []),
    ]
    return {
        'files': files,
        'include_lossless': bool(old.get('include_lossless'))
        or bool(new.get('include_lossless')),
        'lossless_files': list(dict.fromkeys(lossless)),
    }


def _drop_search(options: dict[str, Any]) -> None:
    """A search that never began lets go of its pending files."""

    for file in options.get('files') or []:
        _pending.pop(file, None)


# ── Replace ─────────────────────────────────────────────────────────────

_ACTIVE = {'queued', 'downloading', 'replacing'}


def _chosen_row(file: str, candidate: str) -> dict[str, Any]:
    found = _searches.get(file)
    if not found or found.get('state') != 'done':
        raise lb.UpgradeError('search_again')
    if time.time() - float(found.get('searched_at') or 0) > SEARCH_TTL_SECONDS:
        raise lb.UpgradeError('search_again')
    row = (found.get('rows') or {}).get(candidate)
    if row is None:
        raise lb.UpgradeError('search_again')
    return row


def _trash_preview(file: str, user_id: int) -> str:
    """A music trash confirmation for *file* (checked before anything
    is downloaded: a song the trash can't take stops here)."""

    trash = app_state.state.library_trash
    if trash is None:
        raise lb.UpgradeError('trash_off')
    try:
        tracks = trash_routes._selection(trash_routes.Selection(files=[file]))
        return trash.preview(user_id, tracks)['confirmation']
    except TrashError as exc:
        raise lb.UpgradeError('trash_refused', str(exc)) from None


def _join_replace_run(files: list[str]) -> None:
    global _replace_run
    run = _replace_run
    report = replace_report()
    if run is None or report is None or not report['active']:
        run = _replace_run = {'id': uuid.uuid4().hex[:12], 'files': set()}
    run['files'].update(files)


def replace_report() -> Optional[dict[str, Any]]:
    """The latest replace run in counts; ``None`` before the first."""

    run = _replace_run
    if run is None or not run['files']:
        return None
    states = [
        str((_replacements.get(file) or {}).get('state') or 'error')
        for file in list(run['files'])
    ]
    active = sum(1 for state in states if state in _ACTIVE)
    return {
        'id': run['id'],
        'active': active > 0,
        'total': len(states),
        'working': active,
        'done': states.count('done'),
        'failed': states.count('error'),
    }


@router.post('/replace', status_code=202)
async def low_bitrate_replace(payload: Choices, request: Request) -> Any:
    """Replace each file with the candidate chosen for it:
    ``{started: [{file, job_id}], refused: [{file, code, detail}]}``.
    When other library jobs run the replacements wait their turn:
    ``{waiting, position, run_id, queued: [file], refused}``."""

    user_id = admin_user(request)
    if app_state.state.downloader is None:
        raise HTTPException(503, detail={'code': 'not_ready'})
    entries = await asyncio.to_thread(_entries)
    chosen: list[dict[str, str]] = []
    refused: list[dict[str, Any]] = []
    for choice in payload.items:
        file = _norm(choice.file)
        try:
            if file not in entries:
                raise lb.UpgradeError('missing')
            # A file already waiting takes the newer choice.
            if _replacements.get(file, {}).get('state') in _ACTIVE:
                raise lb.UpgradeError('already_running')
            _chosen_row(file, choice.candidate)
            await asyncio.to_thread(_trash_preview, file, user_id)
        except lb.UpgradeError as exc:
            refused.append({
                'file': file,
                'code': exc.code,
                'detail': exc.detail,
            })
            continue
        chosen.append({'file': file, 'candidate': choice.candidate})
    if not chosen:
        return {'started': [], 'refused': refused}
    # As for searches: whichever start runs takes every pending choice.
    for item in chosen:
        _pending_replace[item['file']] = (
            item['candidate'],
            entries[item['file']],
            user_id,
        )
    await activity_service.log_activity(
        request,
        'low_bitrate_replace',
        f'{len(chosen)} file(s)',
        {'files': [item['file'] for item in chosen]},
    )
    out = await maintenance_gate.run(
        'low_bitrate_replace', options={'items': chosen, 'user_id': user_id}
    )
    if isinstance(out, JSONResponse):
        body = json.loads(out.body)
        return JSONResponse(
            status_code=202,
            content={
                **body,
                'started': [],
                'queued': [item['file'] for item in chosen],
                'refused': refused,
            },
        )
    return {
        'started': out['started'],
        'refused': refused + out['refused'],
    }


def _replace_start(files: Optional[list[str]] = None) -> dict[str, Any]:
    """Start the pending replacements of *files* (every pending one when
    None) that still can be: ``{started, refused}``. One refused now is
    shown on the page as failed (nobody may be waiting for this
    answer)."""

    if app_state.state.downloader is None:
        raise HTTPException(503, detail={'code': 'not_ready'})
    if app_state.state.library_trash is None:
        raise HTTPException(409, detail={'code': 'trash_off'})
    wanted = list(_pending_replace) if files is None else files
    taken = {
        f: _pending_replace.pop(f) for f in wanted if f in _pending_replace
    }
    started: list[dict[str, str]] = []
    refused: list[dict[str, Any]] = []
    for file, (candidate, entry, user_id) in taken.items():
        try:
            if entry is None:
                raise lb.UpgradeError('search_again')
            if _replacements.get(file, {}).get('state') in _ACTIVE:
                raise lb.UpgradeError('already_running')
            row = _chosen_row(file, candidate)
        except lb.UpgradeError as exc:
            refused.append({
                'file': file,
                'code': exc.code,
                'detail': exc.detail,
            })
            if exc.code != 'already_running':
                _replacements[file] = {
                    'state': 'error',
                    'candidate': candidate,
                    'code': exc.code,
                    'message': exc.detail,
                }
            continue
        job_id = _start_job(file, entry, candidate, row, user_id)
        started.append({'file': file, 'job_id': job_id})
    if not started and refused:
        raise HTTPException(
            409, detail={'code': refused[0]['code'], 'refused': refused}
        )
    _join_replace_run([item['file'] for item in started])
    return {'started': started, 'refused': refused}


def _build_low_bitrate_replace(options: dict[str, Any]) -> Any:
    items = options.get('items')
    if not isinstance(items, list) or not items:
        raise jobs.CannotRebuild('The saved run has no files')
    files = [str(i.get('file')) for i in items if isinstance(i, dict)]
    if not any(f in _pending_replace for f in files):
        # A restart lost the searches the choices came from.
        raise jobs.CannotRebuild(
            'The search results are gone after a restart: search again'
        )
    # Only this run's own choices (see _drop_replace).
    return lambda: _replace_start(files)


def _merge_replace(old: dict[str, Any], new: dict[str, Any]) -> dict:
    """Choices made while a replacement waits join it; a newer choice
    for the same file wins (as in _pending_replace)."""

    items = {
        i['file']: i
        for i in [*(old.get('items') or []), *(new.get('items') or [])]
        if isinstance(i, dict) and i.get('file')
    }
    return {
        'items': list(items.values()),
        'user_id': new.get('user_id', old.get('user_id')),
    }


def _drop_replace(options: dict[str, Any]) -> None:
    """Replacements that never began let go of their pending choices."""

    for item in options.get('items') or []:
        if isinstance(item, dict):
            _pending_replace.pop(str(item.get('file')), None)


def _job_song(file: str, entry: dict[str, Any], candidate: str) -> dict:
    summary = library_tools_routes.track_summary(file, entry)
    return {
        'song_id': f'low-bitrate:{file}',
        'name': summary['title'] or Path(file).stem,
        'artists': [
            a.strip() for a in summary['artist'].split(',') if a.strip()
        ],
        'album_name': summary['album'],
        'cover_url': f'/cover?file={quote(file)}',
        'duration': summary['duration'],
        'url': '',
        # Tells the queue this job replaces a low-bitrate file: a retry
        # replaces again with the same copy, never downloads a new track.
        'low_bitrate': {'file': file, 'candidate': candidate},
    }


def _start_job(
    file: str,
    entry: dict[str, Any],
    candidate: str,
    row: dict[str, Any],
    user_id: int,
) -> str:
    song = _job_song(file, entry, candidate)
    download_service.mark_queued_by(song, 'low_bitrate')
    job_id = download_service.register_job(
        song, status='queued', user_id=user_id
    )
    _replacements[file] = {
        'state': 'queued',
        'job_id': job_id,
        'candidate': candidate,
        'message': '',
    }
    app_state.spawn_task(
        _run(job_id, song, file, entry, row, user_id),
        name=f'low-bitrate-{job_id}',
    )
    return job_id


async def _broadcast(
    job: dict[str, Any], song: dict, status: str, pct: float, message: str
) -> None:
    job.update(status=status, progress=pct, message=message)
    await app_state.state.connections.broadcast({
        'song': song,
        'progress': pct,
        'message': message,
        'provider': 'slskd',
        'status': status,
    })


def _fail(file: str, code: str, detail: str = '') -> None:
    _replacements[file].update(state='error', code=code, message=detail)


async def _run(
    job_id: str,
    song: dict[str, Any],
    file: str,
    entry: dict[str, Any],
    row: dict[str, Any],
    user_id: int,
) -> None:
    loop = app_state.state.loop or asyncio.get_running_loop()
    job = app_state.state.download_jobs[job_id]
    search_song = lb.song_for_entry(entry)

    def progress(pct: float, message: str, provider: Optional[str] = None):
        job.update(progress=pct, message=message, provider='slskd')
        asyncio.run_coroutine_threadsafe(
            app_state.state.connections.broadcast({
                'song': song,
                'progress': pct,
                'message': message,
                'provider': 'slskd',
                'status': 'downloading',
            }),
            loop,
        )

    def fetch_and_place() -> tuple[Path, Path, dict[str, Any]]:
        old = resolve_library_file(file, app_state.library_context())
        if old is None:
            raise lb.UpgradeError('missing')
        downloaded = lb.fetch_candidate(
            search_song, _settings(), row, progress_cb=progress
        )
        progress(96.0, 'Checking the new copy')
        try:
            new, figures = lb.place_upgrade(old, downloaded)
        except lb.UpgradeError:
            # A refused copy must not join the library from slskd's folder.
            lb.discard_transfer(downloaded, _settings())
            raise
        return downloaded, new, figures

    try:
        # Its own slots when "Slots for maintenance" is on, every slot
        # while Focus is.
        async with maintenance_slots.turn():
            if not await download_service.queue_turn(
                job_id, job, song, maintenance=True
            ):
                _fail(file, 'cancelled')
                return
            _replacements[file]['state'] = 'downloading'
            await _broadcast(job, song, 'downloading', 2, 'slskd · queued')
            async with queue_pause.running(maintenance=True):
                downloaded, new, figures = await loop.run_in_executor(
                    DOWNLOAD_EXECUTOR, fetch_and_place
                )
        _replacements[file]['state'] = 'replacing'
        result = await publish_replacement(file, new, downloaded, user_id)
    except lb.UpgradeError as exc:
        _fail(file, exc.code, exc.detail)
        await _broadcast(job, song, 'error', 0, f'Error: {exc.code}')
        return
    except Exception as exc:
        logger.opt(exception=True).warning(
            'Low bitrate: replacing {} failed', file
        )
        _fail(file, 'failed', str(exc))
        await _broadcast(job, song, 'error', 0, f'Error: {exc}')
        return
    _replacements[file].update(state='done', **figures, **result)
    _replaced_one()
    _searches.pop(file, None)
    job.update(filename=result['new_file'])
    await _broadcast(job, song, 'done', 100, 'Replaced')
    library_events.announce_library_changed()


async def publish_replacement(
    file: str, new: Path, downloaded: Path, user_id: int
) -> dict[str, Any]:
    """The placed copy *new* of library file *file* (fetched to
    *downloaded*) replaces it: the new copy joins the library, *file* is
    merged into it (every reference moves) and goes to the music trash,
    and slskd's own transfer is cleaned up. ``{new_file, trashed,
    playlists, leftovers}``. A merge or the trash refusing raises
    :class:`~downtify.upgrade.low_bitrate.UpgradeError` with the new copy
    taken back out and *file* untouched. Used by this report and by
    "Upgrade YouTube downloads"; no queue or job logic here."""

    return await _publish(file, new, downloaded, user_id)


async def _publish(
    file: str, new: Path, downloaded: Path, user_id: int
) -> dict[str, Any]:
    """The new copy joins the library, the old file is merged into it
    (every reference moves) and goes to the music trash."""

    ctx = app_state.library_context()
    new_file = library_stored_path(
        new, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    )
    try:
        if app_state.state.metadata_cache is not None:
            await asyncio.to_thread(
                app_state.state.metadata_cache.refresh, new_file, new
            )
        await asyncio.to_thread(merge_library_listing_file, ctx, new_file)
        batch = await asyncio.to_thread(_trash_preview, file, user_id)
        # The old file's YouTube-upgrade outcome stays on its name: the
        # upgrade records it there (moving it would queue the new copy).
        stores = doctor_routes._merge_stores(ctx, youtube_upgrade=False)
        plan = await asyncio.to_thread(plan_merge, new_file, [file], ctx)
        await asyncio.to_thread(relink_duplicates, plan, stores)
    except (lb.UpgradeError, MergeError, HTTPException) as exc:
        # Nothing points at the new copy yet: it goes, the old file stays.
        await asyncio.to_thread(lb.discard_new_copy, new)
        code = getattr(exc, 'code', '') or 'merge_refused'
        raise lb.UpgradeError(code, getattr(exc, 'file', '') or '') from None
    removed, failed = await doctor_routes._remove_copies(
        plan, ctx, user_id, batch
    )
    await asyncio.to_thread(finish_merge, plan, stores, removed)
    _record_provider(new, new_file)
    _clean_transfer(downloaded, new)
    await asyncio.to_thread(
        doctor_routes._publish_library, app_state.library_context()
    )
    if plan.playlists:
        await playlist_sync.schedule_playlist_refresh_after_delete(
            set(plan.playlists)
        )
    await playlists_routes.announce_playlists_changed()
    leftovers = await asyncio.to_thread(leftover_references, plan, stores)
    if failed:
        logger.warning(
            'Low bitrate: {} kept beside its new copy {}: {}',
            file,
            new_file,
            failed[0].get('error'),
        )
    return {
        'new_file': new_file,
        'trashed': bool(removed),
        'playlists': sorted(plan.playlists),
        'leftovers': leftovers,
    }


def _record_provider(new: Path, new_file: str) -> None:
    store = app_state.state.file_providers
    if store is None:
        return
    try:
        store.record(file_content_key(new) or '', new_file, 'slskd')
    except Exception:
        logger.opt(exception=True).debug('Low bitrate: provider not kept')


def _clean_transfer(downloaded: Path, new: Path) -> None:
    """slskd's own copy of the transfer goes, as after a download
    (only inside slskd's folder; see the downloader)."""

    downloader = app_state.state.downloader
    cleanup = getattr(downloader, '_remove_slskd_source_after_import', None)
    if cleanup is None:
        return
    try:
        cleanup(downloaded, new)
    except Exception:
        logger.opt(exception=True).debug('Low bitrate: transfer kept')


@router.post('/forget')
async def low_bitrate_forget(payload: Files) -> dict[str, Any]:
    """Clear the page's search results and finished replacements for
    *files* (nothing on disk changes): ``{forgotten}``."""

    count = 0
    for raw in payload.files:
        file = _norm(raw)
        if _searches.get(file, {}).get('state') not in {'queued', 'searching'}:
            count += _searches.pop(file, None) is not None
        if _replacements.get(file, {}).get('state') not in _ACTIVE:
            count += _replacements.pop(file, None) is not None
    return {'forgotten': count}


def _register_kinds() -> None:
    spec = jobs.get('low_bitrate_find')
    if spec is not None:
        jobs.register(
            replace_spec(
                spec,
                # Not the replacements' task ("Low bitrate: replacing").
                task_title_prefix='Low bitrate: searching',
                build=_build_low_bitrate_find,
                on_drop=_drop_search,
                merge=_merge_search,
            )
        )
    jobs.register(
        jobs.JobSpec(
            'low_bitrate_replace',
            'Low bitrate: replacing with better copies',
            'Maintenance',
            'low_bitrate',
            'Low bitrate: replacing',
            build=_build_low_bitrate_replace,
            after=('low_bitrate_find',),
            on_drop=_drop_replace,
            merge=_merge_replace,
            section='low-bitrate',
        )
    )


_register_kinds()
