"""Doctor API (admins): health check, slskd leftover cleanup, playlist
and Navidrome repairs. The logic is in :mod:`downtify.doctor.core`.

One Doctor job runs at a time, in a thread; the page polls
``GET /api/doctor`` for its progress. Every repair re-reads what it
changed afterwards (the files, Navidrome's playlists) and reports what
it found, rather than assuming it worked.

The slskd cleanup is the only one that deletes audio, and it is gated
three times: the download queue is paused (and drained) before the
scan, only files whose audio is proven identical to a library file are
offered, and each one is checked again - same size and modification
time, its library twin still there - right before it is removed.

Duplicate songs are merged one group per job (``/duplicates/merge``) or
many groups in one (``/duplicates/merge-many``). Each group is checked,
relinked and its other copies removed on its own - one that can't be is
skipped - and the work for the whole library (listings, the apps' sync
list, playlist refresh, the leftover check) runs once per job.

Incomplete albums (issue #724, see
:mod:`downtify.doctor.incomplete_albums`):

* ``POST /albums/scan`` (``{min_songs: 1|2|3, compilations}``) checks
  every library album in scope as a job (kind ``albums``, ``/cancel``
  stops it); its result, kept in ``GET /api/doctor`` under
  ``last.albums``, is ``{scanned_at, scope, albums, counts, failed,
  lookups, cancelled}`` - ``albums`` the incomplete ones closest to
  complete first, each ``{key, artist, title, year, songs, cover_file,
  owned, total, missing, editions, edition: {source, id, title, year,
  cover_url, url, release_type}, missing_at}``. ``502``
  ``albums_unreachable`` (as the job's error) when the catalogues can't
  be reached.
* ``POST /albums/download`` (``{albums: [{artist, album, edition:
  {source, id}}]}``, albums the last check listed) queues the songs each
  album still lacks, from its kept editions and tagged to join it, as
  the admin: ``{queued, skipped_owned, albums, album_songs, failed,
  job_ids}``.
* ``POST /albums/ignore`` (``{albums: [{artist, album}]}``) and ``POST
  /albums/ignore/reset``: "Not interested", and "List them again".

The scan and the download answer ``409`` in library-only mode.
"""

from __future__ import annotations

import asyncio
import functools
import json
import os
import secrets
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from dataclasses import replace as replace_spec
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from loguru import logger
from pydantic import BaseModel, Field

from downtify.core.db.runtime import db_target
from downtify.doctor import broken_songs, incomplete_albums
from downtify.doctor.audio import AudioHashCache
from downtify.doctor.core import (
    STATUS_VERIFIED,
    CopyResult,
    M3UInfo,
    PlaylistGroup,
    m3u_duplicate_groups,
    merge_m3u_files,
    navidrome_playlist_findings,
    navidrome_root,
    navidrome_song_duplicates,
    norm,
    prune_empty_dirs,
    relinked_tracks,
    slskd_folder_breakdown,
    stale_after,
    summarize_copies,
    verify_copies,
    working_copy_rows,
)
from downtify.doctor.duplicate_merge import (
    PLAYLIST_PREFIX,
    KeptApart,
    MergeError,
    MergePlan,
    MergeStores,
    finish_merge,
    leftovers_after,
    plan_merge,
    relink_duplicates,
    relink_many,
)
from downtify.doctor.incomplete_albums import IgnoredAlbums
from downtify.downloads import downloader
from downtify.downloads.downloader import DOWNLOAD_EXECUTOR
from downtify.downloads.queue import queue_pause
from downtify.integrations.navidrome import (
    NavidromeClient,
    _effective_navidrome_settings,
)
from downtify.library import album_completion, library_only, user_folders
from downtify.library.catalog import (
    AUDIO_EXTENSIONS,
    drop_library_listing_files,
    list_library_entries,
    listing_for_request,
    resolve_library_file,
)
from downtify.library.delete import delete_library_file
from downtify.library.paths import SLSKD_LIBRARY_PREFIX, locate_library_file
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.library.trash import TrashError
from downtify.library.usage import duplicates
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import gate as maintenance_gate
from downtify.maintenance import jobs
from downtify.maintenance.coordinator import NotReady
from downtify.metadata import deezer, spotify
from downtify.playlists import m3u
from downtify.playlists.identity import made_by_downtify, playlist_key
from downtify.services import activity as activity_service
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.services import playlist_sync, quota
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.services import usage as usage_service
from downtify.services import user_folders as user_folder_service
from downtify.upgrade.audio_formats import normalize_formats
from downtify.upgrade.format_convert import (
    ConvertError,
    convert_to_mp3,
    files_in_formats,
    target_bitrate,
)
from downtify.upgrade.format_convert import ffmpeg as format_ffmpeg
from downtify.web import deps
from downtify.web.admin_access import admin_user
from downtify.web.routes import playlists as playlists_routes
from downtify.web.routes import trash as trash_routes

router = APIRouter(prefix='/api/doctor', dependencies=[Depends(admin_user)])

#: How long the queue may wait for running downloads before the scan.
DRAIN_TIMEOUT = 30 * 60
#: A scan nobody acts on gives the queue back after this.
PAUSE_EXPIRY = 60 * 60
#: Examples returned per finding; counts always cover everything.
EXAMPLES = 50
#: Duplicate groups the review lists (the counts cover all of them).
REVIEW_GROUPS = 500
#: Copies one merge may remove.
MERGE_MAX = 20
#: Groups one "merge many" may take (the page sends what it selected).
MERGE_MANY_MAX = 5000

_lock = threading.Lock()
_job: dict[str, Any] = {}
#: The last result of each kind of job, as the page shows it.
_last: dict[str, Any] = {}
#: What the Doctor holds between requests: the queue it paused
#: (``hold``), the last slskd check (``copies``), the Navidrome playlists
#: the last health check flagged (``flagged``).
_state: dict[str, Any] = {}
#: Sections whose findings a repair has changed since they were last
#: checked (:func:`downtify.doctor.core.stale_after`). Their repairs wait for
#: a new check, so nothing acts on what the page showed before.
_stale: set[str] = set()
_hashes: Optional[AudioHashCache] = None
_kept: Optional[KeptApart] = None
_ignored: Optional[IgnoredAlbums] = None


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _data_dir() -> Path:
    path = app_state.state.settings_path
    return Path(path).parent if path else Path('/data')


def _hash_cache() -> AudioHashCache:
    global _hashes
    if _hashes is None:
        _hashes = AudioHashCache(db_target('doctor_hashes', _data_dir()))
    return _hashes


def _kept_apart() -> KeptApart:
    global _kept
    if _kept is None:
        _kept = KeptApart(db_target('doctor_dupes', _data_dir()))
    return _kept


def _ignored_albums() -> IgnoredAlbums:
    global _ignored
    if _ignored is None:
        _ignored = IgnoredAlbums(db_target('doctor_dupes', _data_dir()))
    return _ignored


def _busy() -> bool:
    return _job.get('state') == 'running'


def _start(kind: str, work: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    """Run *work* in a thread as the Doctor's one job."""

    with _lock:
        if _busy():
            raise HTTPException(409, detail={'code': 'doctor_busy'})
        job: dict[str, Any] = {
            'id': secrets.token_urlsafe(8),
            'kind': kind,
            'state': 'running',
            'started_at': _now(),
            'progress': {'done': 0, 'total': 0, 'step': ''},
            'cancel': False,
        }
        _job.clear()
        _job.update(job)

    async def run() -> None:
        try:
            result = await work(_job)
            _job.update(state='done', result=result, finished_at=_now())
            _last[kind] = {'at': _now(), 'result': result}
            _mark(kind, done=True)
        except HTTPException as exc:
            _job.update(state='failed', error=exc.detail, finished_at=_now())
            _mark(kind, done=False)
        except Exception as exc:
            logger.exception('doctor: {} failed', kind)
            _job.update(
                state='failed',
                error={'code': 'doctor_failed', 'message': str(exc)},
                finished_at=_now(),
            )
            _mark(kind, done=False)

    asyncio.get_running_loop().create_task(run())
    return _public_job()


def when_free(start: Callable[[], dict[str, Any]]) -> Callable[[], Any]:
    """*start*, but a Doctor that got busy meanwhile (another queued Doctor
    job, or an slskd one that started at once) means "not ready yet": the
    run stays in line instead of failing with ``doctor_busy``."""

    def go() -> dict[str, Any]:
        if _busy():
            raise NotReady
        return start()

    return go


def refuse_if_running(kind: str) -> None:
    """409 ``doctor_busy`` only when this same job (a ``unique`` kind)
    already runs, or when a busy Doctor has no maintenance line to wait
    in. Any other request takes its turn, even while the Doctor runs
    another job: only one library job runs at a time, and the others
    wait. A request for a unique job that already waits joins that run
    (its 202; the kind's ``merge`` keeps what both asked for)."""

    busy = _busy()
    coord = coordinator_module.coordinator
    if coord is None:
        if busy:
            raise HTTPException(409, detail={'code': 'doctor_busy'})
        return
    spec = jobs.get(kind)
    if spec is None or not spec.unique:
        return
    if busy and _job.get('kind') == kind.removeprefix('doctor_'):
        raise HTTPException(409, detail={'code': 'doctor_busy'})


async def _heavy(kind: str, options: Optional[dict[str, Any]] = None) -> Any:
    """Start a Doctor job when the coordinator has a turn free, else queue
    it (202). The start is made from *options* by the kind's ``build``
    (registered at the end of this module), now or when its turn comes,
    so a queued run starts the same way and checks again first. A busy
    Doctor no longer refuses: the job waits its turn
    (:func:`refuse_if_running` says when it still does)."""

    refuse_if_running(kind)
    return await maintenance_gate.run(kind, options=dict(options or {}))


def _waiting(out: Any) -> bool:
    """Whether a start answer is the 202 of a run waiting its turn."""

    return isinstance(out, JSONResponse) and out.status_code == 202


def _state_settings() -> dict[str, Any]:
    return app_state.state.settings


def _mark(kind: str, *, done: bool) -> None:
    """Update :data:`_stale` after a *kind* job. A failed check proves
    nothing; a failed repair may still have changed something."""

    if done:
        fresh = stale_after(_stale, kind)
    else:
        fresh = _stale | stale_after(set(), kind)
    _stale.clear()
    _stale.update(fresh)


def _step(
    job: dict[str, Any],
    step: str,
    done: int = 0,
    total: int = 0,
    **extra: Any,
):
    """Where *job* is. *extra* adds what the step can say of itself (a
    convert: files converted and failed so far, the file it is on)."""

    job['progress'] = {'done': done, 'total': total, 'step': step, **extra}


def _public_job() -> dict[str, Any]:
    return {k: v for k, v in _job.items() if k != 'cancel'}


@router.get('')
async def doctor_status() -> dict[str, Any]:
    """The running or last job, the last result of each kind, and
    whether the Doctor is holding the download queue."""

    return {
        'job': _public_job() or None,
        'last': _last,
        'queue': download_service.global_queue_status(),
        'holding_queue': bool(_state.get('hold')),
        'stale': sorted(_stale),
    }


def _require_fresh(section: str) -> None:
    """Refuse a repair while *section*'s findings are out of date."""

    if section in _stale:
        raise HTTPException(
            409, detail={'code': 'rescan_first', 'section': section}
        )


def _require_checked_since_start(key: str) -> None:
    """Refuse a repair that needs what a check found (*key* of
    :data:`_state`) when no check found it since this start: the findings
    are kept in memory only, so a repair queued before a restart, or a
    page still showing the check from before it, must check again."""

    if key not in _state:
        raise HTTPException(409, detail={'code': 'restarted_since_check'})


@router.post('/cancel')
async def doctor_cancel() -> dict[str, Any]:
    _job['cancel'] = True
    return _public_job()


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


def _ctx():
    return app_state.library_context()


def _organized() -> bool:
    dl = app_state.state.downloader
    return bool(
        dl is not None
        and (
            getattr(dl, 'organize_by_artist', False)
            or getattr(dl, 'organize_by_album', False)
        )
    )


def _m3u_infos(ctx) -> list[M3UInfo]:
    root = Path(ctx.download_dir)
    organize = _organized()
    infos: list[M3UInfo] = []
    for path in m3u.iter_m3u_files(root):
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            continue
        entries = m3u.read_m3u_entries(
            path, root, ctx.slskd_dir, ctx.extra_dirs
        )
        present = [
            stored
            for stored, _extinf in entries
            if locate_library_file(stored, root, ctx.slskd_dir, ctx.extra_dirs)
        ]
        text = m3u.read_m3u_text(path) or ''
        lines = sum(
            1
            for line in text.splitlines()
            if line.strip() and not line.strip().startswith('#')
        )
        name = path.stem
        expected = m3u.m3u_path_for(
            root,
            name,
            playlist_subdir=None
            if organize
            else m3u.sanitize_playlist_name(name),
        )
        infos.append(
            M3UInfo(
                path=rel,
                name=name,
                manual=m3u.is_manual_m3u(path),
                entries=present,
                lines=lines,
                cover=path.with_suffix('.jpg').is_file(),
                expected=expected == path,
            )
        )
    return infos


def _referenced(inputs: dict[str, Any], infos: list[M3UInfo]) -> set[str]:
    """Every library path something still points at: the track index,
    the provider records, every M3U and every monitored playlist."""

    referenced = set(inputs['referenced'])
    for info in infos:
        referenced.update(info.entries)
    db = app_state.state.monitor_db
    if db is not None:
        for row in db.list_all_downloaded_tracks():
            referenced.add(norm(row.get('filename')))
    referenced.discard('')
    return referenced


def _navidrome() -> Optional[tuple[NavidromeClient, dict[str, Any]]]:
    cfg = _effective_navidrome_settings(app_state.state.settings)
    if not cfg.get('enabled'):
        return None
    client = NavidromeClient(cfg)
    if not client.configured():
        return None
    return client, cfg


def _navidrome_playlists(client: NavidromeClient) -> tuple[list[dict], bool]:
    native = client.native_playlists()
    if native is not None:
        return native, True
    return client.list_playlists(admin=True), False


def _rescan(
    client: NavidromeClient, cfg: dict[str, Any], *, full: bool
) -> bool:
    try:
        client.start_scan(full=full)
    except Exception as exc:
        logger.info('doctor: navidrome scan failed err={}', exc)
        return False
    return client.wait_scan_complete(int(cfg.get('scan_wait_seconds') or 120))


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


def health_starter() -> Callable[[], dict[str, Any]]:
    async def work(job: dict[str, Any]) -> dict[str, Any]:
        return await asyncio.to_thread(_health, job)

    return lambda: _start('health', work)


@router.post('/scan')
async def doctor_scan() -> Any:
    """Look for everything the Doctor knows how to find. Changes nothing."""

    return await _heavy('doctor_health')


def _health(job: dict[str, Any]) -> dict[str, Any]:
    ctx = _ctx()
    _step(job, 'library')
    inputs = usage_service.usage_library_inputs(ctx)
    _step(job, 'playlists')
    infos = _m3u_infos(ctx)
    referenced = _referenced(inputs, infos)
    library, leftovers = working_copy_rows(
        inputs['entries'],
        sources=inputs['sources'],
        slskd_in_place=inputs['slskd_in_place'],
        referenced=referenced,
    )
    _step(job, 'duplicates')
    dupes = duplicates(
        library,
        inputs['providers'],
        limit=None,
        user_folders=user_folder_service.folders().values(),
    )
    found_groups = m3u_duplicate_groups(infos)
    groups = _playlist_review(found_groups)
    report: dict[str, Any] = {
        'scanned_at': _now(),
        'slskd': {
            'in_place': inputs['slskd_in_place'],
            'leftovers': len(leftovers),
            'bytes': sum(int(r.get('size') or 0) for r in leftovers),
            'folder': _slskd_folder(ctx, library, leftovers),
        },
        'duplicates': _duplicate_review(dupes.get('examples', []), infos),
        'playlists': {
            'm3u': len(infos),
            'groups': [g.as_dict() for g in groups],
            'kept_apart': len(found_groups) - len(groups),
            'list': [i.as_dict() for i in sorted(infos, key=lambda i: i.path)],
        },
    }
    _step(job, 'monitor')
    report['relinked'] = _relinked(inputs['entries'])
    _step(job, 'navidrome')
    report['navidrome'] = _navidrome_health(infos)
    _state['flagged'] = {
        m['id']
        for g in report['navidrome'].get('duplicates', [])
        for m in g['members']
    } | {o['id'] for o in report['navidrome'].get('orphans', [])}
    return report


def _slskd_files(root: Path) -> Iterable[tuple[str, int]]:
    """``(stored path, size)`` of every file under slskd's folder,
    without following links out of it."""

    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not (Path(folder) / d).is_symlink()]
        for name in names:
            path = Path(folder) / name
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                size = path.stat().st_size
            except OSError:
                continue
            rel = path.relative_to(root).as_posix()
            yield f'{SLSKD_LIBRARY_PREFIX}{rel}', size


def _slskd_folder(
    ctx, library: list[dict[str, Any]], leftovers: list[dict[str, Any]]
) -> Optional[dict[str, Any]]:
    """What slskd's folder holds next to what Downtify counts (see
    :func:`downtify.doctor.core.slskd_folder_breakdown`), or ``None`` without
    one."""

    root = Path(ctx.slskd_dir) if ctx.slskd_dir else None
    if root is None or not root.is_dir():
        return None
    return slskd_folder_breakdown(
        _slskd_files(root),
        library=[
            norm(r.get('file'))
            for r in library
            if norm(r.get('file')).startswith(SLSKD_LIBRARY_PREFIX)
        ],
        leftovers=[norm(r.get('file')) for r in leftovers],
        audio_extensions=AUDIO_EXTENSIONS,
    )


def _duplicate_review(
    found: list[dict[str, Any]], infos: list[M3UInfo]
) -> dict[str, Any]:
    """The duplicate groups to decide on: all but those kept apart, each
    file with the playlists it is in (from the M3U files)."""

    kept = _kept_apart()
    pairs = kept.pairs()
    review = [
        g
        for g in found
        if not kept.settled([f['file'] for f in g['files']], pairs)
    ]
    playlists: dict[str, list[str]] = {}
    for info in infos:
        for stored in info.entries:
            names = playlists.setdefault(norm(stored), [])
            if info.name not in names:
                names.append(info.name)
    for group in review:
        for item in group['files']:
            item['playlists'] = sorted(playlists.get(norm(item['file']), []))
    _state['duplicates'] = {
        norm(item['file']): index
        for index, group in enumerate(review)
        for item in group['files']
    }
    return {
        'totals': _duplicate_totals(review),
        'groups': review[:REVIEW_GROUPS],
        'kept_apart': len(found) - len(review),
        # Where a merge's extra copies go: the music trash, or for good.
        'trash': app_state.state.library_trash is not None,
    }


def _duplicate_totals(groups: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        kind: {
            'groups': sum(1 for g in groups if g['kind'] == kind),
            'files': sum(
                len(g['files']) - 1 for g in groups if g['kind'] == kind
            ),
            'bytes': sum(g['bytes'] for g in groups if g['kind'] == kind),
        }
        for kind in ('exact', 'likely')
    }


def _relinked(entries: list[dict[str, Any]]) -> dict[str, Any]:
    db = app_state.state.monitor_db
    if db is None:
        return {'songs': 0, 'extra_files': 0, 'playlists': {}, 'examples': []}
    names = {p.id: p.name for p in db.list_playlists()}
    listing = {norm(e.get('file')): e for e in entries}
    return relinked_tracks(
        db.list_all_downloaded_tracks(), names, listing, limit=EXAMPLES
    )


def _navidrome_health(infos: list[M3UInfo]) -> dict[str, Any]:
    found = _navidrome()
    if found is None:
        return {'enabled': False}
    client, cfg = found
    if not client.ping():
        return {'enabled': True, 'reachable': False}
    playlists, native = _navidrome_playlists(client)
    root = navidrome_root(playlists, [i.path for i in infos])
    findings = navidrome_playlist_findings(playlists, infos, root=root)
    try:
        songs = client.all_songs()
    except Exception as exc:
        logger.info('doctor: navidrome song list failed err={}', exc)
        songs = []
    pairs = sum(
        1 for d in findings['duplicates'] if d['reason'] == 'm3u_and_api'
    )
    return {
        'enabled': True,
        'reachable': True,
        'native': native,
        'admin': bool(cfg.get('admin_username') and cfg.get('admin_password')),
        'root': root,
        'm3u_import': bool(cfg.get('m3u_import')),
        'suggest_m3u_import': pairs > 0 and not cfg.get('m3u_import'),
        'playlists': len(playlists),
        'songs': len(songs),
        'song_duplicates': navidrome_song_duplicates(songs, limit=EXAMPLES),
        **findings,
    }


# ---------------------------------------------------------------------------
# slskd leftovers
# ---------------------------------------------------------------------------


def _slskd_scan_start() -> Callable[[], dict[str, Any]]:
    async def work(job: dict[str, Any]) -> dict[str, Any]:
        await _hold_queue(job)
        results = await asyncio.to_thread(_slskd_verify, job)
        hold = _state.get('hold') or {}
        hold['token'] = job['id']
        _state['hold'] = hold
        _state['copies'] = {r.file: r for r in results}
        asyncio.get_running_loop().create_task(_expire_hold(job['id']))
        return {
            'summary': summarize_copies(results),
            'checked': len(results),
            'paused_by_doctor': bool(hold.get('paused_by_doctor')),
            'expires_in': PAUSE_EXPIRY,
        }

    return lambda: _start('slskd', work)


@router.post('/slskd/scan')
async def slskd_scan_route() -> Any:
    """Pause the queue, wait for running downloads, then check every
    slskd leftover against the library. Deletes nothing. Takes its turn
    with the other library jobs (also for the Doctor's AI helper)."""

    return await _heavy('doctor_slskd')


def _pauses_queue() -> bool:
    hold = _state.get('hold')
    return isinstance(hold, dict) and bool(hold.get('paused_by_doctor'))


def _let_go_of_queue() -> None:
    """The pause is the user's now: the hold ends without resuming."""

    if _pauses_queue():
        _state['hold']['paused_by_doctor'] = False


download_service.register_pause_owner(
    'doctor', _pauses_queue, _let_go_of_queue
)


async def _hold_queue(job: dict[str, Any]) -> None:
    paused_before = queue_pause.paused
    # Before the pause: nobody may take it for the user's own.
    _state['hold'] = {'paused_by_doctor': not paused_before}
    if not paused_before:
        await download_service.set_queue_paused(True)
    deadline = time.monotonic() + DRAIN_TIMEOUT
    while True:
        status = download_service.global_queue_status()
        if status.get('state') != 'pausing':
            return
        if time.monotonic() > deadline or job.get('cancel'):
            await _release_queue()
            raise HTTPException(409, detail={'code': 'queue_busy'})
        _step(job, 'pausing', 0, int(status.get('active') or 0))
        await asyncio.sleep(2)


async def _release_queue() -> None:
    hold = _state.pop('hold', None) or {}
    _state.pop('copies', None)
    if hold.get('paused_by_doctor'):
        await download_service.set_queue_paused(False)


async def _expire_hold(token: str) -> None:
    """Give the queue back if the scan *token* started is still
    waiting for a decision after :data:`PAUSE_EXPIRY`."""

    await asyncio.sleep(PAUSE_EXPIRY)
    if (_state.get('hold') or {}).get('token') == token and not _busy():
        logger.info('doctor: slskd cleanup not confirmed; queue resumed')
        await _release_queue()


@router.get('/slskd/files')
async def slskd_files(
    status: str = '', offset: int = 0, limit: int = 100
) -> dict[str, Any]:
    """The last slskd check, a page at a time, biggest first."""

    copies: dict[str, CopyResult] = _state.get('copies') or {}
    rows = [r for r in copies.values() if not status or r.status == status]
    rows.sort(key=lambda r: (-r.bytes, r.file))
    offset = max(0, offset)
    limit = min(500, max(1, limit))
    return {
        'total': len(rows),
        'files': [r.as_dict() for r in rows[offset : offset + limit]],
    }


def _slskd_verify(job: dict[str, Any]) -> list[CopyResult]:
    ctx = _ctx()
    _step(job, 'listing')
    inputs = usage_service.usage_library_inputs(ctx)
    infos = _m3u_infos(ctx)
    library, leftovers = working_copy_rows(
        inputs['entries'],
        sources=inputs['sources'],
        slskd_in_place=inputs['slskd_in_place'],
        referenced=_referenced(inputs, infos),
    )

    def locate(stored: str) -> Optional[Path]:
        return locate_library_file(
            stored, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )

    cache = _hash_cache()
    return verify_copies(
        leftovers,
        library,
        locate=locate,
        digest=cache.digest,
        now=time.time(),
        progress=lambda done, total: _step(job, 'verifying', done, total),
        cancelled=lambda: bool(job.get('cancel')),
    )


class Cleanup(BaseModel):
    files: list[str] = Field(default_factory=list, max_length=200_000)


def _slskd_clean_start(files: list[str]) -> Callable[[], dict[str, Any]]:
    """The cleanup of *files* (all verified leftovers when empty), after
    checking the last slskd check still stands."""

    _require_checked_since_start('copies')
    results: dict[str, CopyResult] = _state.get('copies') or {}
    if not results:
        raise HTTPException(409, detail={'code': 'scan_first'})
    _require_fresh('slskd')
    wanted = set(files) or set(results)
    chosen = [
        r
        for name, r in results.items()
        if name in wanted and r.status == STATUS_VERIFIED
    ]

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        outcome = await asyncio.to_thread(_slskd_delete, job, chosen)
        await _release_queue()
        outcome['queue'] = download_service.global_queue_status()
        outcome['navidrome'] = await asyncio.to_thread(_after_slskd_clean, job)
        return outcome

    return lambda: _start('slskd_clean', work)


@router.post('/slskd/clean')
async def slskd_clean_route(payload: Cleanup) -> Any:
    """Delete verified leftovers from the last scan (all of them, or the
    listed ones), resume the queue, and have Navidrome rescan. Takes its
    turn (also for the Doctor's AI helper)."""

    _slskd_clean_start(payload.files)  # refuses now, as it always did
    return await _heavy('doctor_slskd_clean', {'files': list(payload.files)})


@router.post('/slskd/release')
async def slskd_release() -> dict[str, Any]:
    """Leave the leftovers alone and give the queue back."""

    if _busy() and _job.get('kind') == 'slskd':
        _job['cancel'] = True
    await _release_queue()
    return {'queue': download_service.global_queue_status()}


def _slskd_delete(job: dict[str, Any], chosen: list[CopyResult]) -> dict:
    ctx = _ctx()
    root = Path(ctx.slskd_dir) if ctx.slskd_dir else None
    deleted: list[str] = []
    kept: list[dict[str, str]] = []
    freed = 0
    cache = _hash_cache()
    for done, result in enumerate(chosen):
        if job.get('cancel'):
            break
        _step(job, 'deleting', done, len(chosen))
        path = locate_library_file(
            result.file, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        twin = locate_library_file(
            result.match, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        reason = ''
        if path is None:
            reason = 'gone'
        elif twin is None:
            reason = 'library_copy_gone'
        else:
            try:
                stat = path.stat()
            except OSError:
                reason = 'gone'
            else:
                if (
                    stat.st_size != result.bytes
                    or stat.st_mtime_ns != result.mtime_ns
                ):
                    reason = 'changed'
        if reason or path is None:
            kept.append({'file': result.file, 'reason': reason})
            continue
        try:
            path.unlink()
        except OSError as exc:
            kept.append({'file': result.file, 'reason': f'error: {exc}'})
            continue
        deleted.append(result.file)
        freed += result.bytes
        cache.forget([str(path)])
        if root is not None:
            prune_empty_dirs(path.parent, root)
    if deleted:
        drop_library_listing_files(ctx, deleted)
        invalidate_library_paths_cache()
    still_there = [
        name
        for name in deleted
        if locate_library_file(
            name, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
    ]
    logger.info(
        'doctor: removed {} slskd leftover(s), {} bytes; kept {}',
        len(deleted),
        freed,
        len(kept),
    )
    return {
        'deleted': len(deleted),
        'bytes': freed,
        'kept': kept,
        'verified_gone': not still_there,
    }


def _after_slskd_clean(job: dict[str, Any]) -> dict[str, Any]:
    found = _navidrome()
    if found is None:
        return {'enabled': False}
    client, cfg = found
    _step(job, 'navidrome_scan')
    complete = _rescan(client, cfg, full=False)
    try:
        songs = client.all_songs()
    except Exception:
        return {'enabled': True, 'scan_complete': complete}
    return {
        'enabled': True,
        'scan_complete': complete,
        'song_duplicates': navidrome_song_duplicates(songs, limit=0),
    }


# ---------------------------------------------------------------------------
# Playlists
# ---------------------------------------------------------------------------


class Merge(BaseModel):
    paths: list[str] = Field(min_length=2, max_length=20)


@router.post('/playlists/preview')
async def playlists_preview(payload: Merge) -> dict[str, Any]:
    """What merging these M3U files would do. Changes nothing."""

    group = await asyncio.to_thread(_group_for, payload.paths)
    return group.as_dict()


def _playlist_names(paths: list[str]) -> list[str]:
    return [PLAYLIST_PREFIX + norm(p) for p in paths]


def _playlist_review(groups: list[PlaylistGroup]) -> list[PlaylistGroup]:
    """The playlist groups to decide on: all but those kept apart."""

    kept = _kept_apart()
    pairs = kept.pairs()
    return [
        g
        for g in groups
        if not kept.settled(
            _playlist_names([m.path for m in g.members]), pairs
        )
    ]


def _group_for(
    paths: list[str], infos: Optional[dict[str, M3UInfo]] = None
) -> PlaylistGroup:
    if infos is None:
        infos = {i.path: i for i in _m3u_infos(_ctx())}
    members: list[M3UInfo] = []
    for raw in dict.fromkeys(norm(p) for p in paths):
        info = infos.get(raw)
        if info is None:
            raise HTTPException(
                404, detail={'code': 'm3u_not_found', 'path': raw}
            )
        if info.manual:
            raise HTTPException(
                400, detail={'code': 'm3u_manual', 'path': raw}
            )
        members.append(info)
    if len(members) < 2:
        raise HTTPException(400, detail={'code': 'need_two'})
    return PlaylistGroup('manual:' + members[0].path, members, 'manual')


def _safe_group(
    paths: list[str],
    infos: Optional[dict[str, M3UInfo]] = None,
    *,
    with_path: bool = False,
) -> PlaylistGroup:
    """The group of *paths*, refused when its playlists differ too much
    to merge (slow: reads the M3U files)."""

    group = _group_for(paths, infos)
    if not group.safe():
        detail: dict[str, Any] = {'code': 'playlists_differ'}
        if with_path:
            detail['path'] = group.keeper.path
        detail['overlap'] = round(group.min_overlap(), 3)
        raise HTTPException(400, detail=detail)
    return group


def _merge_start(paths: list[str]) -> Callable[[], dict[str, Any]]:
    """The merge of one playlist's M3U files. The group is read again
    inside the job, so a run that waited merges what is there now."""

    _require_fresh('playlists')

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        group = await asyncio.to_thread(_safe_group, paths)
        return await asyncio.to_thread(_merge, job, group)

    return lambda: _start('merge', work)


@router.post('/playlists/merge')
async def playlists_merge(payload: Merge) -> Any:
    """Merge M3U files of one playlist, then tidy Navidrome to match."""

    _require_fresh('playlists')
    await asyncio.to_thread(_safe_group, payload.paths)
    return await _heavy('doctor_merge', {'paths': list(payload.paths)})


class PlaylistDecisions(BaseModel):
    """The duplicate-playlist decisions made on the page, applied at once:
    groups to merge, and groups that are different playlists."""

    merge: list[list[str]] = Field(default_factory=list, max_length=500)
    apart: list[list[str]] = Field(default_factory=list, max_length=500)


async def _decide_playlists(
    payload: PlaylistDecisions,
) -> tuple[list[PlaylistGroup], int, int]:
    """Check the decisions, keep the *apart* groups apart and take the
    decided groups off the page: ``(groups to merge, groups kept apart,
    pairs kept apart)``."""

    _require_fresh('playlists')
    infos = {i.path: i for i in await asyncio.to_thread(_m3u_infos, _ctx())}
    groups: list[PlaylistGroup] = []
    seen: set[str] = set()
    for paths in payload.merge:
        group = _safe_group(paths, infos, with_path=True)
        names = {m.path for m in group.members}
        if names & seen:
            raise HTTPException(
                400,
                detail={'code': 'm3u_twice', 'path': sorted(names & seen)[0]},
            )
        seen |= names
        groups.append(group)
    apart = [
        _playlist_names([m.path for m in _group_for(paths, infos).members])
        for paths in payload.apart
    ]
    kept = 0
    for names in apart:
        kept += await asyncio.to_thread(_kept_apart().keep, names)
    _settle_playlists([m.path for g in groups for m in g.members], apart)
    return groups, len(apart), kept


def _playlists_start(
    merge: list[list[str]], apart: int = 0
) -> Callable[[], dict[str, Any]]:
    """The merge of every group in *merge* in one job. The groups are
    read again inside the job, so a run that waited merges what is there
    now."""

    _require_fresh('playlists')

    def groups_now() -> list[PlaylistGroup]:
        infos = {i.path: i for i in _m3u_infos(_ctx())}
        return [_safe_group(p, infos, with_path=True) for p in merge]

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        groups = await asyncio.to_thread(groups_now)
        result = await asyncio.to_thread(_merge_many, job, groups)
        result['apart'] = apart
        return result

    return lambda: _start('playlists', work)


def _group_paths(groups: list[PlaylistGroup]) -> list[list[str]]:
    return [[m.path for m in g.members] for g in groups]


@router.post('/playlists/apply')
async def playlists_apply_route(payload: PlaylistDecisions) -> Any:
    """Keep the *apart* groups apart (they stop being listed), and merge
    every *merge* group in one job: each is merged as by
    ``/playlists/merge``, then Navidrome is tidied and rescanned once
    for all of them, not once per playlist. The merge takes its turn
    with the other library jobs: ``job`` is then null and the answer a
    202 with ``waiting``."""

    groups, apart, kept = await _decide_playlists(payload)
    if not groups:
        return {'job': None, 'apart': apart, 'pairs': kept}
    out = await _heavy(
        'doctor_playlists', {'merge': _group_paths(groups), 'apart': apart}
    )
    if _waiting(out):
        body = json.loads(out.body)
        return JSONResponse(
            status_code=202, content={**body, 'job': None, 'apart': apart}
        )
    return {'job': out, 'apart': apart}


@router.post('/playlists/apart/reset')
async def playlists_apart_reset() -> dict[str, Any]:
    """List every playlist group kept apart again (next health check)."""

    return {
        'forgotten': await asyncio.to_thread(
            lambda: _kept_apart().forget(playlists=True)
        )
    }


def _settle_playlists(merging: list[str], apart: list[list[str]]) -> None:
    """Take the groups just decided out of the last health check, so the
    page shows only what is left to decide."""

    last = (_last.get('health') or {}).get('result') or {}
    review = last.get('playlists')
    if not review:
        return
    gone = set(merging)
    apart_sets = [set(names) for names in apart]
    left = []
    for group in review.get('groups', []):
        paths = {m['path'] for m in group['members']}
        names = set(_playlist_names(sorted(paths)))
        if paths & gone:
            continue
        if any(names <= decided for decided in apart_sets):
            review['kept_apart'] = review.get('kept_apart', 0) + 1
            continue
        left.append(group)
    review['groups'] = left


def _merge_many(
    job: dict[str, Any], groups: list[PlaylistGroup]
) -> dict[str, Any]:
    ctx = _ctx()
    root = Path(ctx.download_dir)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = _data_dir() / 'doctor' / 'backups' / stamp
    merged: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    removed: set[str] = set()
    for done, group in enumerate(groups):
        if job.get('cancel'):
            break
        _step(job, 'merging', done, len(groups))
        try:
            outcome = merge_m3u_files(
                [root / m.path for m in group.members],
                root / group.keeper.path,
                download_dir=root,
                slskd_dir=ctx.slskd_dir,
                extra_dirs=ctx.extra_dirs,
                backup_dir=backup,
            )
        except Exception as exc:
            logger.exception('doctor: merging {} failed', group.keeper.path)
            failed.append({
                'keeper': group.keeper.path,
                'error': str(exc)[:200],
            })
            continue
        removed |= {m.path for m in group.members if m is not group.keeper}
        merged.append({
            'keeper': group.keeper.path,
            'name': group.keeper.name,
            'songs': int(outcome.get('songs') or 0),
        })
    _step(job, 'merging', len(groups), len(groups))
    after = {i.path for i in _m3u_infos(ctx)}
    return {
        'merged': merged,
        'failed': failed,
        'backup': str(backup),
        'others_gone': not (removed & after),
        'navidrome': _navidrome_after_merges(job, removed),
    }


def _navidrome_after_merges(job: dict[str, Any], removed: set[str]) -> dict:
    """Remove Navidrome's imports of the M3Us a batch of merges removed,
    then rescan once."""

    found = _navidrome()
    if found is None:
        return {'enabled': False}
    client, cfg = found
    infos = _m3u_infos(_ctx())
    playlists, _native = _navidrome_playlists(client)
    root = navidrome_root(playlists, [i.path for i in infos] + sorted(removed))
    deleted: list[str] = []
    for playlist in playlists:
        path = norm(playlist.get('path'))
        if root and path.startswith(root) and path[len(root) :] in removed:
            try:
                client.delete_playlist(str(playlist['id']), admin=True)
                deleted.append(str(playlist['id']))
            except Exception as exc:
                logger.info('doctor: could not delete {} err={}', path, exc)
    _step(job, 'navidrome_scan')
    return {
        'enabled': True,
        'deleted': deleted,
        'scan_complete': _rescan(client, cfg, full=False),
    }


def _merge(job: dict[str, Any], group: PlaylistGroup) -> dict[str, Any]:
    ctx = _ctx()
    root = Path(ctx.download_dir)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = _data_dir() / 'doctor' / 'backups' / stamp
    _step(job, 'merging')
    done = merge_m3u_files(
        [root / m.path for m in group.members],
        root / group.keeper.path,
        download_dir=root,
        slskd_dir=ctx.slskd_dir,
        extra_dirs=ctx.extra_dirs,
        backup_dir=backup,
    )
    done['backup'] = str(backup)
    after = {i.path: i for i in _m3u_infos(ctx)}
    keeper = after.get(group.keeper.path)
    done['check'] = {
        'keeper_songs': len(keeper.entries) if keeper else 0,
        'keeper_cover': bool(keeper and keeper.cover),
        'others_gone': all(
            m.path not in after for m in group.members if m is not group.keeper
        ),
    }
    removed = {m.path for m in group.members if m is not group.keeper}
    done['navidrome'] = _navidrome_after_merge(job, group, removed)
    return done


def _navidrome_after_merge(
    job: dict[str, Any], group: PlaylistGroup, removed: set[str]
) -> dict[str, Any]:
    found = _navidrome()
    if found is None:
        return {'enabled': False}
    client, cfg = found
    infos = _m3u_infos(_ctx())
    playlists, _native = _navidrome_playlists(client)
    root = navidrome_root(playlists, [i.path for i in infos] + sorted(removed))
    deleted: list[str] = []
    for playlist in playlists:
        path = norm(playlist.get('path'))
        if root and path.startswith(root) and path[len(root) :] in removed:
            try:
                client.delete_playlist(str(playlist['id']), admin=True)
                deleted.append(str(playlist['id']))
            except Exception as exc:
                logger.info('doctor: could not delete {} err={}', path, exc)
    _step(job, 'navidrome_scan')
    complete = _rescan(client, cfg, full=False)
    playlists, _native = _navidrome_playlists(client)
    key = playlist_key(group.keeper.name)
    same = [
        p for p in playlists if playlist_key(str(p.get('name') or '')) == key
    ]
    return {
        'enabled': True,
        'deleted': deleted,
        'scan_complete': complete,
        'now': [
            {
                'id': str(p.get('id') or ''),
                'songs': int(p.get('songCount') or 0),
                'downtify': made_by_downtify(p),
                'm3u': norm(p.get('path'))[len(root) :] if root else '',
            }
            for p in same
        ],
    }


# ---------------------------------------------------------------------------
# Navidrome
# ---------------------------------------------------------------------------


class NavidromeRepair(BaseModel):
    delete: list[str] = Field(default_factory=list, max_length=500)
    enable_m3u_import: bool = False
    full_scan: bool = False


def _navidrome_start(
    payload: NavidromeRepair,
) -> Callable[[], dict[str, Any]]:
    """The repair, after checking it acts on the last health check."""

    _require_fresh('navidrome')
    if payload.delete:
        _require_checked_since_start('flagged')
    flagged = _state.get('flagged') or set()
    unknown = [pid for pid in payload.delete if pid not in flagged]
    if unknown:
        raise HTTPException(
            400, detail={'code': 'not_flagged', 'ids': unknown[:20]}
        )

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        return await asyncio.to_thread(_navidrome_repair, job, payload)

    return lambda: _start('navidrome', work)


@router.post('/navidrome/repair')
async def navidrome_repair_route(payload: NavidromeRepair) -> Any:
    """Delete playlists the last health check flagged (duplicates and
    orphans only), optionally switch on M3U import, rescan, re-check.
    Takes its turn (also for the Doctor's AI helper)."""

    _navidrome_start(payload)  # refuses now, as it always did
    return await _heavy('doctor_navidrome', payload.model_dump())


def _navidrome_repair(job: dict[str, Any], payload: NavidromeRepair) -> dict:
    found = _navidrome()
    if found is None:
        raise HTTPException(409, detail={'code': 'navidrome_off'})
    client, cfg = found
    if payload.enable_m3u_import:
        settings = app_state.state.settings
        settings.setdefault('navidrome', {})['m3u_import'] = True
        if app_state.state.settings_path is not None:
            app_settings.save_settings(app_state.state.settings_path, settings)
        cfg['m3u_import'] = True
    deleted: list[str] = []
    failed: list[dict[str, str]] = []
    for pid in payload.delete:
        _step(job, 'deleting', len(deleted), len(payload.delete))
        try:
            try:
                client.delete_playlist(pid)
            except Exception:
                client.delete_playlist(pid, admin=True)
            deleted.append(pid)
        except Exception as exc:
            failed.append({'id': pid, 'error': str(exc)[:200]})
    _step(job, 'navidrome_scan')
    complete = _rescan(client, cfg, full=payload.full_scan)
    playlists, _native = _navidrome_playlists(client)
    present = {str(p.get('id') or '') for p in playlists}
    infos = _m3u_infos(_ctx())
    root = navidrome_root(playlists, [i.path for i in infos])
    findings = navidrome_playlist_findings(playlists, infos, root=root)
    return {
        'deleted': deleted,
        'failed': failed,
        'still_listed': [pid for pid in deleted if pid in present],
        'scan_complete': complete,
        'm3u_import': bool(cfg.get('m3u_import')),
        'remaining': {
            'duplicates': len(findings['duplicates']),
            'orphans': len(findings['orphans']),
            'incomplete': len(findings['incomplete']),
        },
    }


# ---------------------------------------------------------------------------
# Duplicate songs: merge, keep both
# ---------------------------------------------------------------------------


class DuplicateMerge(BaseModel):
    keep: str = Field(min_length=1, max_length=4096)
    remove: list[str] = Field(min_length=1, max_length=MERGE_MAX)


class DuplicateMerges(BaseModel):
    merges: list[DuplicateMerge] = Field(
        min_length=1, max_length=MERGE_MANY_MAX
    )


class DuplicateFiles(BaseModel):
    files: list[str] = Field(min_length=2, max_length=MERGE_MAX + 1)


@dataclass
class _GroupMerged:
    """One duplicate group merged: its checked plan, the copies removed
    and those that couldn't be, and whether they went to the trash."""

    plan: MergePlan
    stores: MergeStores
    removed: list[str]
    failed: list[dict[str, str]]
    trash: bool


def _same_group(files: list[str]) -> int:
    """Only files the last health check grouped together are merged or
    kept apart: a stale page can't act on files it never saw grouped.
    Their group's index in that check."""

    _require_checked_since_start('duplicates')
    groups = _state['duplicates']
    found = {groups.get(norm(f)) for f in files}
    if None in found or len(found) != 1:
        raise HTTPException(409, detail={'code': 'dedupe_rescan'})
    return found.pop()


def _settle_review(gone: list[str], kept_apart: list[str]) -> None:
    """Take merged files (*gone*) and groups kept apart out of the last
    health check's list, so the page doesn't need a new scan."""

    last = (_last.get('health') or {}).get('result') or {}
    review = last.get('duplicates')
    if not review:
        return
    gone_set = {norm(f) for f in gone}
    apart = {norm(f) for f in kept_apart}
    groups = []
    for group in review['groups']:
        names = {norm(f['file']) for f in group['files']}
        if apart and names <= apart:
            review['kept_apart'] = review.get('kept_apart', 0) + 1
            continue
        group['files'] = [
            f for f in group['files'] if norm(f['file']) not in gone_set
        ]
        if len(group['files']) > 1:
            sizes = [int(f.get('bytes') or 0) for f in group['files']]
            group['bytes'] = sum(sizes) - max(sizes)
            groups.append(group)
    review['groups'] = groups
    review['totals'] = _duplicate_totals(groups)
    for name in gone_set:
        _state.get('duplicates', {}).pop(name, None)


@router.post('/duplicates/keep')
async def duplicates_keep(payload: DuplicateFiles) -> dict[str, Any]:
    """Keep both (or all): the files are different songs. The Doctor
    stops listing them until another look-alike turns up."""

    _require_fresh('duplicates')
    _same_group(payload.files)
    added = await asyncio.to_thread(_kept_apart().keep, payload.files)
    _settle_review([], payload.files)
    return {'pairs': added}


@router.post('/duplicates/keep/reset')
async def duplicates_keep_reset() -> dict[str, Any]:
    """List every group kept apart again (on the next health check)."""

    return {'forgotten': await asyncio.to_thread(_kept_apart().forget)}


@router.post('/duplicates/merge')
async def duplicates_merge(payload: DuplicateMerge, request: Request) -> Any:
    """Keep *keep*, move every reference to the copies in *remove* onto
    it, then remove them - to the music trash when it is on."""

    return await dedupe_one(payload, admin_user(request))


def _dedupe_start(
    merges: list[DuplicateMerge],
    user_id: int,
    *,
    many: bool,
    grouped: bool = True,
) -> Callable[[], dict[str, Any]]:
    """The merge of *merges*: one group (*many* false) or several in one
    job, after checking they act on the last health check."""

    _require_fresh('duplicates')
    if many:
        _check_merges(merges)
    elif grouped:
        _same_group([merges[0].keep, *merges[0].remove])

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        if many:
            return await _merge_groups(job, merges, user_id)
        return await _merge_duplicates(job, merges[0], user_id)

    return lambda: _start('dedupe', work)


async def dedupe_one(
    payload: DuplicateMerge, user_id: int, *, grouped: bool = True
) -> Any:
    """The merge of *payload* as a Doctor job: started when it is its
    turn, else queued (202). It is checked now (a refusal answers at
    once) and again when it starts.

    *grouped* (the page): only copies the last health check put in one
    group. The AI helper passes ``False`` for copies it found itself (a
    remix kept apart from the original by its length, say), which the
    user approved; the merge's own checks still apply.
    """

    _dedupe_start([payload], user_id, many=False, grouped=grouped)
    return await _heavy(
        'doctor_dedupe',
        {
            'merges': [payload.model_dump()],
            'user_id': user_id,
            'many': False,
            'grouped': grouped,
        },
    )


@router.post('/duplicates/merge-many')
async def duplicates_merge_many(
    payload: DuplicateMerges, request: Request
) -> Any:
    """Merge several groups in one Doctor job, each as
    ``/duplicates/merge`` would; the library, its playlists and the apps
    are updated once at the end. A group that can't be merged is
    reported and skipped; ``/cancel`` stops between groups."""

    _require_fresh('duplicates')
    _check_merges(payload.merges)
    user_id = admin_user(request)
    return await _heavy(
        'doctor_dedupe',
        {
            'merges': [m.model_dump() for m in payload.merges],
            'user_id': user_id,
            'many': True,
        },
    )


def _check_merges(merges: list[DuplicateMerge]) -> None:
    """Each merge keeps one copy of one group of the last health check,
    and no file or group is in two of them."""

    seen: set[str] = set()
    for merge in merges:
        keep = norm(merge.keep)
        files = {norm(f) for f in merge.remove}
        if keep in files:
            raise HTTPException(
                400, detail={'code': 'dedupe_invalid', 'file': keep}
            )
        files.add(keep)
        twice = sorted(files & seen)
        if twice:
            raise HTTPException(
                400, detail={'code': 'dedupe_twice', 'file': twice[0]}
            )
        seen |= files
    groups: set[int] = set()
    for merge in merges:
        group = _same_group([merge.keep, *merge.remove])
        if group in groups:
            raise HTTPException(
                400, detail={'code': 'dedupe_twice', 'file': norm(merge.keep)}
            )
        groups.add(group)


def _quiet(_step: str) -> None:
    """A group's own steps, unshown: a run of many shows its count."""


async def _merge_groups(
    job: dict[str, Any], merges: list[DuplicateMerge], user_id: int
) -> dict[str, Any]:
    done: list[_GroupMerged] = []
    failed_groups: list[dict[str, str]] = []
    handled = 0
    for first in range(0, len(merges), MERGE_BATCH):
        if job.get('cancel'):
            break
        checked: list[_Checked] = []
        for merge in merges[first : first + MERGE_BATCH]:
            if job.get('cancel'):
                break
            _step(job, 'dedupe_group', handled, len(merges))
            handled += 1
            try:
                checked.append(await _checked_group(merge, user_id))
            except Exception as exc:
                failed_groups.append(_group_failure(norm(merge.keep), exc))
        _step(job, 'dedupe_relink', handled, len(merges))
        for group, failure in await _merge_checked(checked, user_id):
            if group is not None:
                done.append(group)
            if failure is not None:
                failed_groups.append(failure)
    _step(job, 'dedupe_publish', handled, len(merges))
    if any(group.trash and group.removed for group in done):
        await _publish_trash()
    after = (
        await _after_dedupe(done)
        if done
        else {'playlists': [], 'leftovers': []}
    )
    merged = [group for group in done if group.removed]
    return {
        'merged': [
            {'kept': group.plan.keep, 'removed': group.removed}
            for group in merged
        ],
        'failed_groups': failed_groups,
        'failed': [item for group in merged for item in group.failed],
        'playlists': after['playlists'],
        'trash': any(group.trash for group in done),
        'leftovers': after['leftovers'],
        'cancelled': handled < len(merges),
        'left': len(merges) - handled,
    }


#: A group checked for a merge: plan, stores, trash confirmation, library.
_Checked = tuple[MergePlan, MergeStores, str, Any]

#: Groups whose references one "merge many" run moves together: every
#: playlist file is walked and read once per batch, not once per group
#: (on a big library that walk is most of a merge's time).
MERGE_BATCH = 25


async def _merge_checked(
    checked: list[_Checked], user_id: int
) -> list[tuple[Optional[_GroupMerged], Optional[dict[str, str]]]]:
    """Merge a batch of checked groups of a run of many: their references
    move in one pass, then each group's other copies go. A batch the pass
    refuses is merged group by group, so one bad group only fails
    itself. Each group's merge, and what went wrong: refused, stopped by
    an error, or none of its other copies removed. The run goes on
    either way."""

    if not checked:
        return []
    try:
        await asyncio.to_thread(
            relink_many,
            [plan for plan, *_rest in checked],
            checked[0][1],
        )
    except Exception as exc:
        logger.info(
            'doctor: merging {} groups together failed ({}); one by one',
            len(checked),
            exc,
        )
        return [await _relink_and_remove(item, user_id) for item in checked]
    return [await _removed_with_failure(item, user_id) for item in checked]


async def _relink_and_remove(
    item: _Checked, user_id: int
) -> tuple[Optional[_GroupMerged], Optional[dict[str, str]]]:
    plan, stores = item[0], item[1]
    try:
        await asyncio.to_thread(relink_duplicates, plan, stores)
    except Exception as exc:
        return None, _group_failure(plan.keep, exc)
    return await _removed_with_failure(item, user_id)


async def _removed_with_failure(
    item: _Checked, user_id: int
) -> tuple[Optional[_GroupMerged], Optional[dict[str, str]]]:
    plan = item[0]
    try:
        group = await _removed_group(*item, user_id, publish=False)
    except Exception as exc:
        return None, _group_failure(plan.keep, exc)
    return _outcome(group)


def _group_failure(keep: str, exc: Exception) -> dict[str, str]:
    """What a refused or failed group says in a run of many."""

    if isinstance(exc, MergeError):
        return _failure(keep, exc.code, exc.file, None)
    if isinstance(exc, HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        code = detail.get('code') or 'doctor_failed'
        return _failure(keep, code, detail.get('file'), detail.get('reason'))
    logger.opt(exception=exc).error('doctor: merging into {} failed', keep)
    return _failure(keep, 'doctor_failed', '', str(exc)[:200])


def _outcome(
    group: _GroupMerged,
) -> tuple[Optional[_GroupMerged], Optional[dict[str, str]]]:
    if group.removed:
        return group, None
    # Moved onto the copy kept, but every other copy is still there: the
    # group stays listed.
    first = group.failed[0] if group.failed else {}
    return group, _failure(
        group.plan.keep, 'dedupe_remove', first.get('file'), first.get('error')
    )


def _failure(keep: str, code: Any, file: Any, reason: Any) -> dict[str, str]:
    return {
        'keep': keep,
        'code': str(code),
        'file': str(file or ''),
        'reason': str(reason or ''),
    }


def _merge_stores(ctx, *, youtube_upgrade: bool = True) -> MergeStores:
    """The stores a merge rewrites. Without *youtube_upgrade* the
    "Upgrade YouTube downloads" outcome stays on the old name (a
    replacement by a better copy, not a duplicate: the upgrade records
    its own outcome)."""

    if app_state.state.audio_replacements is None:
        raise HTTPException(503, detail={'code': 'doctor_not_ready'})
    return MergeStores(
        ctx=ctx,
        replacements=app_state.state.audio_replacements,
        monitor_db=app_state.state.monitor_db,
        library_visibility=app_state.state.library_visibility,
        playlist_hidden=app_state.state.playlist_hidden,
        file_providers=app_state.state.file_providers,
        playlist_catalog=app_state.state.playlist_catalog,
        youtube_upgrade=(
            app_state.state.youtube_upgrade if youtube_upgrade else None
        ),
    )


async def _merge_duplicates(
    job: dict[str, Any], payload: DuplicateMerge, user_id: int
) -> dict[str, Any]:
    group = await _merge_group(payload, user_id, lambda step: _step(job, step))
    after = await _after_dedupe([group])
    return {
        'kept': group.plan.keep,
        'removed': group.removed,
        'failed': group.failed,
        'playlists': after['playlists'],
        'trash': group.trash,
        'leftovers': after['leftovers'],
    }


async def _merge_group(
    payload: DuplicateMerge,
    user_id: int,
    step: Callable[[str], None],
    *,
    publish: bool = True,
) -> _GroupMerged:
    """Merge one group: check it, move every reference to the copy kept,
    then remove the other copies. Raises :class:`HTTPException` (409)
    with nothing changed when the group can't be merged.

    What the whole library needs afterwards is :func:`_after_dedupe`'s,
    once per job however many groups it merges; a run of many publishes
    the music trash's change once too (*publish* ``False``)."""

    step('dedupe_check')
    plan, stores, batch, ctx = await _checked_group(payload, user_id)
    step('dedupe_relink')
    try:
        await asyncio.to_thread(relink_duplicates, plan, stores)
    except MergeError as exc:
        raise HTTPException(
            409, detail={'code': exc.code, 'file': exc.file}
        ) from None
    step('dedupe_remove')
    return await _removed_group(
        plan, stores, batch, ctx, user_id, publish=publish
    )


async def _checked_group(payload: DuplicateMerge, user_id: int) -> _Checked:
    """The first half of a group's merge, changing nothing: its checked
    plan, the stores, the music trash's confirmation and the library. Raises
    :class:`HTTPException` (409) when the group can't be merged."""

    ctx = _ctx()
    stores = _merge_stores(ctx)
    try:
        plan = await asyncio.to_thread(
            plan_merge, payload.keep, payload.remove, ctx
        )
    except MergeError as exc:
        raise HTTPException(
            409, detail={'code': exc.code, 'file': exc.file}
        ) from None
    batch = await _trash_batch(plan, user_id)
    return plan, stores, batch, ctx


async def _removed_group(
    plan: MergePlan,
    stores: MergeStores,
    batch: str,
    ctx,
    user_id: int,
    *,
    publish: bool = True,
) -> _GroupMerged:
    """The last half, once every reference is on the copy kept: the other
    copies go."""

    removed, failed = await _remove_copies(
        plan, ctx, user_id, batch, publish=publish
    )
    await asyncio.to_thread(finish_merge, plan, stores, removed)
    await asyncio.to_thread(_kept_apart().forget_files, removed)
    return _GroupMerged(plan, stores, removed, failed, bool(batch))


async def _trash_batch(plan: MergePlan, user_id: int) -> str:
    """The music trash's confirmation for *plan*'s extra copies (``''``
    while the trash is off)."""

    trash = app_state.state.library_trash
    if trash is None:
        return ''
    extras = [name for name, _path in plan.extras]
    # Checked before anything moves: a copy the trash can't take (a
    # folder it doesn't cover, a song playing) stops the merge.
    try:
        tracks = await asyncio.to_thread(
            trash_routes._selection, trash_routes.Selection(files=extras)
        )
        preview = await asyncio.to_thread(trash.preview, user_id, tracks)
    except TrashError as exc:
        raise HTTPException(
            409, detail={'code': 'dedupe_trash', 'reason': str(exc)}
        ) from None
    return preview['confirmation']


async def _after_dedupe(groups: list[_GroupMerged]) -> dict[str, Any]:
    """What a merge job does once at the end, for every group it merged
    (one at least): the library listings, hidden songs and the apps' sync
    list see the change, the playlists the merges touched are refreshed,
    and nothing may still name a removed copy."""

    removed = [name for group in groups for name in group.removed]
    playlists = {name for group in groups for name in group.plan.playlists}
    # A fresh context: the groups' were built before the copies went to
    # the music trash, so its listing would still show them as library
    # songs (and the apps' sync list would try to add them back).
    await asyncio.to_thread(_publish_library, _ctx())
    if playlists:
        await playlist_sync.schedule_playlist_refresh_after_delete(playlists)
    await playlists_routes.announce_playlists_changed()
    leftovers = await asyncio.to_thread(
        leftovers_after, [group.plan for group in groups], groups[0].stores
    )
    _settle_review(removed, [])
    return {'playlists': sorted(playlists), 'leftovers': leftovers}


async def _publish_trash() -> None:
    """The music trash took copies: listings drop them, its worker
    starts moving them."""

    await trash_routes.publish_changes()
    trash_routes.wake_worker()


async def _remove_copies(
    plan: MergePlan, ctx, user_id: int, batch: str, *, publish: bool = True
) -> tuple[list[str], list[dict[str, str]]]:
    """Remove *plan*'s extra copies: to the music trash with its
    confirmation *batch* (*publish*: and tell the library now), else for
    good."""

    extras = [name for name, _path in plan.extras]
    if batch:
        trash = app_state.state.library_trash
        try:
            await asyncio.to_thread(trash.confirm, user_id, batch)
        except TrashError as exc:
            return [], [{'file': f, 'error': str(exc)} for f in extras]
        if publish:
            await _publish_trash()
        return extras, []
    removed, failed = [], []
    for name in extras:
        result = await asyncio.to_thread(
            delete_library_file,
            name,
            ctx,
            cover_cache=app_state.state.cover_cache,
            metadata_cache=app_state.state.metadata_cache,
            playlist_catalog=app_state.state.playlist_catalog,
            track_index=app_state.state.track_index,
            navidrome_index=app_state.state.navidrome_index,
        )
        if result.get('deleted'):
            removed.append(name)
        else:
            failed.append({
                'file': name,
                'error': str(result.get('error') or 'Delete failed'),
            })
    return removed, failed


def _publish_library(ctx) -> None:
    """What Replace audio does after publishing: hidden songs, listings
    and the mobile apps' library see the change."""

    if app_state.state.library_visibility is not None:
        app_state.state.library_visibility.invalidate()
    invalidate_library_paths_cache(drop_entries=True)
    if app_state.state.library_sync is not None:
        app_state.state.library_sync.refresh(list_library_entries(ctx))


# ---------------------------------------------------------------------------
# Formats to convert
# ---------------------------------------------------------------------------


#: Files one conversion run may take (the page sends what the scan found).
CONVERT_MAX = 50_000


class FormatScan(BaseModel):
    formats: list[str] = Field(default_factory=list, max_length=20)


class FormatConvert(BaseModel):
    files: list[str] = Field(min_length=1, max_length=CONVERT_MAX)


def formats_starter(
    chosen: Optional[list[str]] = None,
) -> tuple[Callable[[], dict[str, Any]], dict[str, Any]]:
    """The start of a formats scan, and its options for the history.
    With no *chosen* formats the saved ``avoid_formats`` are scanned."""

    if chosen is None:
        chosen = list(_state_settings().get('avoid_formats') or [])
    formats = normalize_formats(chosen)
    if not formats:
        raise HTTPException(400, detail={'code': 'formats_none'})

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        return await asyncio.to_thread(_formats_found, job, formats)

    return lambda: _start('formats', work), {'formats': formats}


@router.post('/formats/scan')
async def formats_scan(payload: FormatScan) -> Any:
    """List the library files in *formats* (FLAC, WAV, …) with their size
    and the size they would have as MP3s. Changes nothing."""

    options = formats_starter(payload.formats)[1]
    return await _heavy('doctor_formats', options)


def _formats_found(job: dict[str, Any], formats: list[str]) -> dict[str, Any]:
    ctx = _ctx()
    _step(job, 'library')
    inputs = usage_service.usage_library_inputs(ctx)
    infos = _m3u_infos(ctx)
    library, leftovers = working_copy_rows(
        inputs['entries'],
        sources=inputs['sources'],
        slskd_in_place=inputs['slskd_in_place'],
        referenced=_referenced(inputs, infos),
    )
    bitrate = target_bitrate(app_state.state.settings)
    files = files_in_formats(library, formats, bitrate)
    # Copies in slskd's folder are leftovers, not library songs: the
    # Library page counts them, this list doesn't (the slskd leftovers
    # section removes them). The page says how many there are.
    extra = files_in_formats(leftovers, formats, bitrate)
    _state['formats'] = {f['file'] for f in files}
    return {
        'scanned_at': _now(),
        'formats': formats,
        'bitrate': bitrate,
        'ffmpeg': bool(format_ffmpeg()),
        'trash': app_state.state.library_trash is not None,
        'count': len(files),
        'bytes': sum(f['size'] for f in files),
        'estimated': sum(f['estimated'] for f in files),
        'files': files,
        'leftovers': len(extra),
        'leftover_bytes': sum(f['size'] for f in extra),
    }


@router.post('/formats/convert')
async def formats_convert(payload: FormatConvert, request: Request) -> Any:
    """Convert *files* (from the last format scan) to MP3 at the
    Downloads quality: each new MP3 takes over the old file's playlists,
    likes and watches, and the old file goes to the music trash when it
    is on (as a duplicate merge does)."""

    files = _convertible(payload.files)
    user_id = admin_user(request)
    return await _heavy('doctor_convert', {'files': files, 'user_id': user_id})


def _convertible(chosen: list[str]) -> list[str]:
    """*chosen* (deduplicated), refused unless the last format scan
    listed them all and ffmpeg is there."""

    _require_fresh('formats')
    known = _state.get('formats') or set()
    files = list(dict.fromkeys(norm(f) for f in chosen if norm(f)))
    unknown = [f for f in files if f not in known]
    if unknown or not files:
        raise HTTPException(
            409,
            detail={
                'code': 'rescan_first',
                'section': 'formats',
                'file': unknown[0] if unknown else '',
            },
        )
    if not format_ffmpeg():
        raise HTTPException(503, detail={'code': 'convert_no_ffmpeg'})
    return files


def _convert_start(
    chosen: list[str], user_id: int
) -> Callable[[], dict[str, Any]]:
    files = (
        _convertible(chosen)
        if 'formats' in _state
        else _left_after_restart(chosen)
    )

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        return await _convert_files(job, files, user_id)

    return lambda: _start('convert', work)


def _left_after_restart(chosen: list[str]) -> list[str]:
    """The files of a run saved before a restart that still need
    converting. A page can only ask for a convert after a scan, so with no
    scan since this start the run is one the line resumed: the scan's
    list went with the restart, the run's own (checked when it was asked
    for) stands. Files gone or already MP3 (converted before the restart)
    are left out, so the count is what is left."""

    if not format_ffmpeg():
        raise HTTPException(503, detail={'code': 'convert_no_ffmpeg'})
    ctx = _ctx()
    files = []
    for name in dict.fromkeys(norm(f) for f in chosen if norm(f)):
        if name.lower().endswith('.mp3'):
            continue
        path = resolve_library_file(name, ctx)
        if path is not None and path.is_file():
            files.append(name)
    if not files:
        raise HTTPException(409, detail={'code': 'restarted_since_check'})
    return files


def _mp3_name(name: str) -> str:
    stem, dot, _ext = name.rpartition('.')
    return f'{stem if dot else name}.mp3'


#: Files converted (by ffmpeg) before their playlists, likes and watches
#: are handed over together. Handing over walks the library and reads
#: every playlist: once per batch instead of once per file, which took
#: minutes a file on a big library. At most 200 (one music trash batch).
CONVERT_BATCH = 25


async def _convert_files(
    job: dict[str, Any], files: list[str], user_id: int
) -> dict[str, Any]:
    bitrate = target_bitrate(app_state.state.settings)
    converted: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    playlists: set[str] = set()
    trash = app_state.state.library_trash
    index = 0
    try:
        for first in range(0, len(files), CONVERT_BATCH):
            if job.get('cancel'):
                break
            made: list[dict[str, Any]] = []
            try:
                for name in files[first : first + CONVERT_BATCH]:
                    if job.get('cancel'):
                        break
                    _step(
                        job,
                        'convert',
                        index,
                        len(files),
                        # MP3s made in this batch count already: their
                        # hand-over comes at the end of the batch.
                        converted=len(converted) + len(made),
                        failed=len(failed),
                        file=name,
                    )
                    index += 1
                    try:
                        made.append(
                            await _convert_audio(name, _ctx(), bitrate, trash)
                        )
                    except _Skip as exc:
                        failed.append({'file': name, 'error': exc.code})
                    except Exception as exc:
                        logger.exception('doctor: converting {} failed', name)
                        failed.append(_convert_error(name, exc))
            finally:
                # Even a batch that breaks off hands over the MP3s it
                # made, so none is left beside its original.
                if made:
                    _step(
                        job,
                        'convert_handover',
                        index,
                        len(files),
                        converted=len(converted) + len(made),
                        failed=len(failed),
                        file='',
                    )
                    done, fails = await _hand_over_batch(
                        made, _ctx(), trash, user_id
                    )
                    failed.extend(fails)
                    for item in done:
                        playlists.update(item.pop('playlists'))
                        converted.append(item)
    finally:
        # Even a run that ends early publishes what it converted, so the
        # library, the trash and the playlists show the new MP3s.
        _step(
            job,
            'convert_publish',
            len(files),
            len(files),
            converted=len(converted),
            failed=len(failed),
            file='',
        )
        if converted:
            await _publish_converted(converted, playlists, trash)
        done_names = {c['file'] for c in converted}
        _state['formats'] = (_state.get('formats') or set()) - done_names
    return {
        'converted': converted,
        'failed': failed,
        'cancelled': bool(job.get('cancel')),
        'left': max(0, len(files) - len(converted) - len(failed)),
        'bitrate': bitrate,
        'trash': trash is not None,
        'bytes_before': sum(c['size_before'] for c in converted),
        'bytes_after': sum(c['size_after'] for c in converted),
    }


def _convert_error(name: str, exc: BaseException) -> dict[str, str]:
    """One file the steps didn't foresee (a locked database, a file that
    vanished mid-way...) is that file's failure: the run goes on with the
    next one, as it does for a file ffmpeg can't read."""

    return {
        'file': name,
        'error': 'convert_error',
        'message': f'{type(exc).__name__}: {exc}'[:300],
    }


async def _publish_converted(
    converted: list[dict[str, Any]], playlists: set[str], trash
) -> None:
    if trash is not None:
        await trash_routes.publish_changes()
        trash_routes.wake_worker()
    gone = [c['file'] for c in converted]
    await asyncio.to_thread(_kept_apart().forget_files, gone)
    await asyncio.to_thread(_publish_library, _ctx())
    if playlists:
        await playlist_sync.schedule_playlist_refresh_after_delete(playlists)
    await playlists_routes.announce_playlists_changed()


#: Why the music trash refused a file, when the reason isn't its folder.
_TRASH_SKIPS = {
    'track_is_playing': 'convert_playing',
    'library_task_active': 'convert_busy',
}


class _Skip(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def _convert_audio(
    name: str, ctx, bitrate: int, trash
) -> dict[str, Any]:
    """Make the MP3 of library file *name* beside it. Raises
    :class:`_Skip` with nothing changed."""

    source = await asyncio.to_thread(resolve_library_file, name, ctx)
    if source is None or not source.is_file():
        raise _Skip('missing')
    size_before = source.stat().st_size
    if trash is not None:
        # The trash would refuse the original afterwards: say so before
        # spending a conversion on it.
        try:
            trash_routes.ensure_idle([name])
        except TrashError as exc:
            raise _Skip(_TRASH_SKIPS.get(str(exc), 'convert_trash')) from None
    try:
        target = await asyncio.to_thread(convert_to_mp3, source, bitrate)
    except ConvertError as exc:
        raise _Skip(f'convert_{exc.code}') from None
    invalidate_library_paths_cache()
    return {
        'file': name,
        'new_file': _mp3_name(name),
        'target': target,
        'size_before': size_before,
    }


def _drop_mp3(item: dict[str, Any]) -> None:
    """Remove a made MP3 whose swap did not happen."""

    try:
        item['target'].unlink()
    except OSError:
        logger.warning(
            'Could not remove {} after a failed swap', item['target']
        )
    invalidate_library_paths_cache()


def _converted(item: dict[str, Any], playlists: set[str]) -> dict[str, Any]:
    return {
        'file': item['file'],
        'new_file': item['new_file'],
        'size_before': item['size_before'],
        'size_after': item['target'].stat().st_size,
        'playlists': playlists,
    }


async def _hand_over_batch(
    made: list[dict[str, Any]], ctx, trash, user_id: int
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Make each MP3 of *made* take over its original's playlists, likes
    and watches, then remove the originals - as :func:`_hand_over` does
    for one file, but with the playlists walked and read once for all of
    them. The files converted, and those that failed (their MP3s
    removed, their originals left)."""

    done: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    planned: list[tuple[dict[str, Any], Any]] = []
    for item in made:
        try:
            plan = await asyncio.to_thread(
                plan_merge, item['new_file'], [item['file']], ctx
            )
        except MergeError as exc:
            _drop_mp3(item)
            failed.append({'file': item['file'], 'error': exc.code})
            continue
        except Exception as exc:
            logger.exception('doctor: converting {} failed', item['file'])
            _drop_mp3(item)
            failed.append(_convert_error(item['file'], exc))
            continue
        planned.append((item, plan))
    if not planned:
        return done, failed
    names = [item['file'] for item, _plan in planned]
    batch = ''
    if trash is not None:
        try:
            tracks = await asyncio.to_thread(
                trash_routes._selection, trash_routes.Selection(files=names)
            )
            batch = (await asyncio.to_thread(trash.preview, user_id, tracks))[
                'confirmation'
            ]
        except Exception:
            # The trash refused the batch as a whole (one song started
            # playing, say): hand them over one at a time, so only the
            # files it refuses are skipped.
            logger.opt(exception=True).debug(
                'doctor: converted batch handed over one by one'
            )
            return await _hand_over_one_by_one(planned, ctx, trash, user_id)
    stores = _merge_stores(ctx)
    try:
        await asyncio.to_thread(
            relink_many, [plan for _item, plan in planned], stores
        )
    except Exception as exc:
        if not isinstance(exc, MergeError):
            logger.exception('doctor: handing over converted files failed')
        for item, _plan in planned:
            _drop_mp3(item)
            failed.append(
                {'file': item['file'], 'error': exc.code}
                if isinstance(exc, MergeError)
                else _convert_error(item['file'], exc)
            )
        return done, failed
    # From here each new file is its song: a failure to remove an old one
    # leaves both, like a duplicate merge that couldn't delete a copy.
    if batch:
        removed = set(await _remove_original_batch(names, user_id, batch))
    else:
        removed = set()
        for name in names:
            removed.update(await _remove_original(name, ctx, user_id, ''))
    for item, plan in planned:
        gone = [item['file']] if item['file'] in removed else []
        await asyncio.to_thread(finish_merge, plan, stores, gone)
        if gone:
            done.append(_converted(item, set(plan.playlists)))
        else:
            failed.append({'file': item['file'], 'error': 'convert_remove'})
    return done, failed


async def _hand_over_one_by_one(
    planned: list[tuple[dict[str, Any], Any]], ctx, trash, user_id: int
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    done: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for item, _plan in planned:
        try:
            playlists = await _hand_over(
                item['new_file'],
                item['file'],
                ctx,
                trash,
                user_id,
                lambda item=item: _drop_mp3(item),
            )
        except _Skip as exc:
            failed.append({'file': item['file'], 'error': exc.code})
            continue
        except Exception as exc:
            logger.exception('doctor: converting {} failed', item['file'])
            failed.append(_convert_error(item['file'], exc))
            continue
        done.append(_converted(item, playlists))
    return done, failed


async def _remove_original_batch(
    names: list[str], user_id: int, batch: str
) -> list[str]:
    """Move *names* to the music trash with the confirmation of their
    preview: all of them, or none when the trash refuses."""

    try:
        await asyncio.to_thread(
            app_state.state.library_trash.confirm, user_id, batch
        )
    except TrashError:
        return []
    return list(names)


async def _hand_over(
    new_name: str,
    name: str,
    ctx,
    trash,
    user_id: int,
    undo: Callable[[], None],
) -> set[str]:
    """Make library file *new_name* take over *name*'s playlists, likes
    and watches (as a duplicate merge does), then remove *name* - to the
    music trash when it is on. The playlists changed. Raises
    :class:`_Skip` after *undo* when nothing was changed yet."""

    try:
        stores = _merge_stores(ctx)
        plan = await asyncio.to_thread(plan_merge, new_name, [name], ctx)
    except MergeError as exc:
        undo()
        raise _Skip(exc.code) from None
    except Exception:
        undo()
        raise
    batch = ''
    if trash is not None:
        try:
            tracks = await asyncio.to_thread(
                trash_routes._selection, trash_routes.Selection(files=[name])
            )
            batch = (await asyncio.to_thread(trash.preview, user_id, tracks))[
                'confirmation'
            ]
        except TrashError as exc:
            undo()
            raise _Skip(_TRASH_SKIPS.get(str(exc), 'convert_trash')) from None
        except Exception:
            undo()
            raise
    try:
        await asyncio.to_thread(relink_duplicates, plan, stores)
    except MergeError as exc:
        undo()
        raise _Skip(exc.code) from None
    # From here the new file is the song: a failure to remove the old one
    # leaves both, like a duplicate merge that couldn't delete a copy.
    removed = await _remove_original(name, ctx, user_id, batch)
    await asyncio.to_thread(finish_merge, plan, stores, removed)
    if not removed:
        raise _Skip('convert_remove')
    return set(plan.playlists)


async def _remove_original(
    name: str, ctx, user_id: int, batch: str
) -> list[str]:
    if batch:
        try:
            await asyncio.to_thread(
                app_state.state.library_trash.confirm, user_id, batch
            )
        except TrashError:
            return []
        return [name]
    result = await asyncio.to_thread(
        delete_library_file,
        name,
        ctx,
        cover_cache=app_state.state.cover_cache,
        metadata_cache=app_state.state.metadata_cache,
        playlist_catalog=app_state.state.playlist_catalog,
        track_index=app_state.state.track_index,
        navidrome_index=app_state.state.navidrome_index,
    )
    return [name] if result.get('deleted') else []


# ---------------------------------------------------------------------------
# Broken songs
# ---------------------------------------------------------------------------


#: Files one "Download again" or leftover cleanup may take (the page
#: sends what the scan found).
BROKEN_MAX = 50_000
#: Name a broken file is set aside under while its song downloads again
#: (hidden, so the library scan skips it); put back when that fails.
_ASIDE = '.downtify-broken'


class BrokenFiles(BaseModel):
    files: list[str] = Field(min_length=1, max_length=BROKEN_MAX)


def _downloads_root() -> Path:
    dl = app_state.state.downloader
    if dl is None:
        raise HTTPException(500, detail={'code': 'doctor_no_downloader'})
    return Path(dl.download_dir)


class BrokenScan(BaseModel):
    #: Also decode every song once (ffmpeg), to find the ones that read
    #: but play damaged. Slow: hours on a big library on a small server.
    thorough: bool = False


def broken_starter(
    thorough: bool = False,
) -> Callable[[], dict[str, Any]]:
    root = _downloads_root()
    if thorough and not downloader.can_decode_check():
        raise HTTPException(503, detail={'code': 'broken_no_ffmpeg'})

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        return await asyncio.to_thread(_broken_found, job, root, thorough)

    return lambda: _start('broken', work)


@router.post('/broken/scan')
async def broken_scan(payload: Optional[BrokenScan] = None) -> Any:
    """List the songs in the downloads folder that don't play (empty, or
    not readable as audio) and the pieces unfinished downloads left
    (``.part``, ``.ytdl``, ``.webm``...). With ``thorough`` every song
    is also decoded once, and those that decode clearly short of their
    stated length or with many errors are listed too. Changes nothing."""

    thorough = bool(payload and payload.thorough)
    broken_starter(thorough)  # refuses now (no ffmpeg), as it always did
    return await _heavy('doctor_broken', {'thorough': thorough})


def _broken_found(
    job: dict[str, Any], root: Path, thorough: bool = False
) -> dict[str, Any]:
    _step(job, 'broken_list')
    step = 'broken_decode' if thorough else 'broken_read'
    found, leftovers = broken_songs.scan(
        root,
        now=time.time(),
        progress=lambda done, total: _step(job, step, done, total),
        should_stop=lambda: bool(job.get('cancel')),
        decode=downloader.audio_damage if thorough else None,
    )
    index = app_state.state.track_index
    files = []
    for item in found:
        known = bool(index and index.spotify_id_for_filename(item.file))
        if not known:
            guess, _how = broken_songs.song_for(
                root / item.file, None, lambda _id: {}
            )
            known = guess is not None
        files.append({
            'file': item.file,
            'size': item.size,
            'reason': item.reason,
            # What decoding found, for a damaged song ('' otherwise).
            'detail': item.detail,
            # Whether Downtify can tell which song it is (to download it
            # again): its own record of the file, else tags, else name.
            'known': known,
        })
    _state['broken'] = {f['file'] for f in files}
    _state['damaged'] = {
        f['file'] for f in files if f['reason'] == broken_songs.REASON_DAMAGED
    }
    _state['leftovers'] = {f.file for f in leftovers}
    return {
        'scanned_at': _now(),
        'cancelled': bool(job.get('cancel')),
        'thorough': thorough,
        'count': len(files),
        'files': files,
        'leftovers': [{'file': f.file, 'size': f.size} for f in leftovers],
        'leftover_bytes': sum(f.size for f in leftovers),
        'trash': app_state.state.library_trash is not None,
    }


def _known_only(section: str, files: list[str]) -> list[str]:
    """*files* (deduplicated), refused unless the last scan found them
    all."""

    _require_fresh('broken')
    _require_checked_since_start(section)
    known = _state.get(section) or set()
    wanted = list(dict.fromkeys(norm(f) for f in files if norm(f)))
    unknown = [f for f in wanted if f not in known]
    if unknown or not wanted:
        raise HTTPException(
            409,
            detail={
                'code': 'rescan_first',
                'section': 'broken',
                'file': unknown[0] if unknown else '',
            },
        )
    return wanted


@router.post('/broken/redownload')
async def broken_redownload(payload: BrokenFiles, request: Request) -> Any:
    """Download *files* (from the last broken-song scan) again, the way
    any song downloads (your sources, in your order). Each new file takes
    over the broken one's playlists, likes and watches, and the broken
    one goes (to the music trash when it is on). A song that doesn't
    download keeps its file as it was."""

    files = _known_only('broken', payload.files)
    _downloads_root()
    user_id = admin_user(request)
    return await _heavy(
        'doctor_redownload', {'files': files, 'user_id': user_id}
    )


def _redownload_start(
    chosen: list[str], user_id: int
) -> Callable[[], dict[str, Any]]:
    files = _known_only('broken', chosen)
    root = _downloads_root()

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        return await _redownload_files(job, root, files, user_id)

    return lambda: _start('redownload', work)


async def _redownload_files(
    job: dict[str, Any], root: Path, files: list[str], user_id: int
) -> dict[str, Any]:
    replaced: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    playlists: set[str] = set()
    trash = app_state.state.library_trash
    for index, name in enumerate(files):
        if job.get('cancel'):
            break
        _step(job, 'redownload', index, len(files))
        try:
            done = await _redownload_one(root, name, _ctx(), trash, user_id)
        except _Skip as exc:
            failed.append({'file': name, 'error': exc.code})
            continue
        replaced.append(done)
        playlists.update(done.pop('playlists'))
    _step(job, 'convert_publish', len(files), len(files))
    if replaced:
        if trash is not None:
            await trash_routes.publish_changes()
            trash_routes.wake_worker()
        await asyncio.to_thread(_publish_library, _ctx())
        if playlists:
            await playlist_sync.schedule_playlist_refresh_after_delete(
                playlists
            )
        await playlists_routes.announce_playlists_changed()
    done_names = {r['file'] for r in replaced}
    _state['broken'] = (_state.get('broken') or set()) - done_names
    return {
        'replaced': replaced,
        'failed': failed,
        'cancelled': bool(job.get('cancel')),
        'left': max(0, len(files) - len(replaced) - len(failed)),
        'trash': trash is not None,
    }


def _subdir_for(
    dl: Any, song: dict[str, Any], source: Path, root: Path
) -> Optional[str]:
    """The ``subdir`` that downloads *song* back to *source*'s folder (a
    playlist folder, say), else ``None`` (where it downloads now)."""

    parent = source.parent.relative_to(root).as_posix()
    own = user_folders.song_folder(song)
    if own and user_folders.in_folder(f'{parent}/x', own):
        # In an account's own folder: the song names that folder already.
        parent = parent.split('/', 1)[1] if '/' in parent else ''
    options: list[Optional[str]] = [] if parent in {'', '.'} else [parent]
    for subdir in [*options, None]:
        try:
            target_dir, _prefix, basename = dl._expected_location(song, subdir)
        except Exception:
            continue
        if target_dir / basename == source.with_suffix(''):
            return subdir
    return None


async def _redownload_one(
    root: Path, name: str, ctx: Any, trash: Any, user_id: int
) -> dict[str, Any]:
    """Download broken *name*'s song again and put it in its place.
    Raises :class:`_Skip` with the broken file left as it was."""

    dl = app_state.state.downloader
    source = root / name
    if not source.is_file():
        raise _Skip('missing')
    if not broken_songs.broken_reason(source) and not (
        # A damaged song reads fine: decode it again to be sure it still
        # is (it may have been replaced since the scan).
        name in (_state.get('damaged') or set())
        and await asyncio.to_thread(
            broken_songs.damage, source, downloader.audio_damage
        )
    ):
        raise _Skip('broken_plays')
    index = app_state.state.track_index
    spotify_id = index.spotify_id_for_filename(name) if index else None
    song, _how = await asyncio.to_thread(
        broken_songs.song_for,
        source,
        spotify_id,
        functools.partial(spotify.track_from_id, with_album=True),
        deezer.find_track,
    )
    if song is None:
        raise _Skip('broken_unknown')
    if user_folder_service.owner_of(name) is not None:
        # Back into the account's own folder it was in (issue #695).
        song = user_folders.with_folder(song, user_folders.top_folder(name))
    subdir = await asyncio.to_thread(_subdir_for, dl, song, source, root)
    # Set aside, so the download doesn't take the broken file for the
    # song being there already.
    aside = source.with_name(f'.{source.name}{_ASIDE}')
    await asyncio.to_thread(os.replace, source, aside)
    try:
        filename = await asyncio.get_running_loop().run_in_executor(
            DOWNLOAD_EXECUTOR,
            lambda: dl.download(song, None, subdir=subdir),
        )
    except Exception as exc:
        await asyncio.to_thread(os.replace, aside, source)
        logger.warning('doctor: {} did not download again: {}', name, exc)
        raise _Skip('broken_download_failed') from None
    new_name = norm(filename)
    invalidate_library_paths_cache()
    if not new_name:
        await asyncio.to_thread(os.replace, aside, source)
        raise _Skip('broken_download_failed')
    if new_name == name:
        # Downloaded into its place: nothing is left of the broken copy.
        await asyncio.to_thread(aside.unlink, True)
        return {'file': name, 'new_file': name, 'playlists': set()}
    # Somewhere else (another format, today's file name, a copy already
    # in the library): that file takes the broken one's place.
    await asyncio.to_thread(os.replace, aside, source)
    playlists = await _hand_over(
        new_name, name, ctx, trash, user_id, lambda: None
    )
    return {'file': name, 'new_file': new_name, 'playlists': playlists}


@router.post('/broken/leftovers/clean')
async def broken_leftovers_clean(payload: BrokenFiles) -> Any:
    """Remove *files* (leftovers of unfinished downloads from the last
    scan) for good: they are pieces of downloads, never a song."""

    files = _known_only('leftovers', payload.files)
    _downloads_root()
    return await _heavy('doctor_leftovers_clean', {'files': files})


def _leftovers_start(chosen: list[str]) -> Callable[[], dict[str, Any]]:
    files = _known_only('leftovers', chosen)
    root = _downloads_root()

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        return await asyncio.to_thread(_clean_leftovers, job, root, files)

    return lambda: _start('leftovers_clean', work)


def _clean_leftovers(
    job: dict[str, Any], root: Path, files: list[str]
) -> dict[str, Any]:
    removed: list[str] = []
    freed = 0
    for index, name in enumerate(files):
        if job.get('cancel'):
            break
        _step(job, 'leftovers_clean', index, len(files))
        path = root / name
        if not broken_songs.is_leftover(path.name) or not path.is_file():
            continue
        try:
            size = path.stat().st_size
            path.unlink()
        except OSError:
            logger.warning('doctor: could not remove leftover {}', path)
            continue
        removed.append(name)
        freed += size
    _state['leftovers'] = (_state.get('leftovers') or set()) - set(removed)
    return {'removed': removed, 'bytes': freed}


# ---------------------------------------------------------------------------
# Incomplete albums
# ---------------------------------------------------------------------------


class AlbumsScan(BaseModel):
    #: Only albums with at least this many songs in the library.
    min_songs: int = Field(1, ge=1, le=max(incomplete_albums.MIN_SONGS))
    #: Compilations ("Various Artists") too.
    compilations: bool = False


class AlbumRef(BaseModel):
    artist: str = Field(min_length=1, max_length=1000)
    album: str = Field(min_length=1, max_length=1000)


class AlbumEdition(BaseModel):
    source: str = Field(min_length=1, max_length=40)
    id: str = Field(min_length=1, max_length=200)


class AlbumPick(AlbumRef):
    #: The edition to complete it from; the check's pick by default.
    edition: Optional[AlbumEdition] = None


class AlbumsDownload(BaseModel):
    albums: list[AlbumPick] = Field(
        min_length=1, max_length=incomplete_albums.LIST_MAX
    )


class AlbumsIgnore(BaseModel):
    albums: list[AlbumRef] = Field(
        min_length=1, max_length=incomplete_albums.LIST_MAX
    )


@router.post('/albums/scan', dependencies=[Depends(deps.library_only_guard)])
async def albums_scan(payload: Optional[AlbumsScan] = None) -> Any:
    """Look every library album in scope up (Deezer, else YouTube
    Music) and list those missing songs. Changes nothing."""

    payload = payload or AlbumsScan()
    return await _heavy('doctor_albums', payload.model_dump())


def _albums_start(
    min_songs: int = 1, compilations: bool = False
) -> Callable[[], dict[str, Any]]:
    scope = incomplete_albums.Scope(
        min_songs=min_songs, compilations=compilations
    )

    async def work(job: dict[str, Any]) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(_albums_found, job, scope)
        except incomplete_albums.CataloguesUnreachable:
            raise HTTPException(
                502, detail={'code': 'albums_unreachable'}
            ) from None

    return lambda: _start('albums', work)


def _albums_found(
    job: dict[str, Any], scope: incomplete_albums.Scope
) -> dict[str, Any]:
    began = time.monotonic()
    _step(job, 'albums_list')
    store = app_state.state.album_editions
    # Library-only mode waits for the check, as for any external lookup.
    with library_only.policy.external(app_state.state.settings):
        result = incomplete_albums.check_albums(
            listing_for_request(_ctx()),
            scope=scope,
            ignored=_ignored_albums().keys(),
            store=store,
            progress=lambda done, total: _step(
                job, 'albums_check', done, total
            ),
            should_stop=lambda: bool(job.get('cancel')),
        )
    if store is not None:
        store.prune()
    counts, lookups = result['counts'], result['lookups']
    logger.info(
        'doctor: albums checked={} incomplete={} looked_up={} kept={} '
        'requests={} failed={} in {:.1f}s',
        counts['in_scope'] - counts['ignored'] - counts['left'],
        counts['incomplete'],
        lookups['looked_up'],
        lookups['kept'],
        lookups['requests'],
        counts['failed'],
        time.monotonic() - began,
    )
    return {'scanned_at': _now(), **result}


def _last_albums() -> dict[str, Any]:
    return (_last.get('albums') or {}).get('result') or {}


def _settle_albums(gone: set[str]) -> None:
    """Take albums the admin isn't interested in out of the last check's
    list, so the page doesn't need a new check."""

    last = _last_albums()
    if not last:
        return
    kept = [a for a in last.get('albums') or [] if a['key'] not in gone]
    removed = len(last.get('albums') or []) - len(kept)
    last['albums'] = kept
    counts = last.get('counts') or {}
    counts['incomplete'] = max(0, counts.get('incomplete', 0) - removed)
    counts['ignored'] = counts.get('ignored', 0) + removed


@router.post('/albums/ignore')
async def albums_ignore(payload: AlbumsIgnore) -> dict[str, Any]:
    """Not interested: the albums leave the list, and later checks skip
    them until ``/albums/ignore/reset``."""

    pairs = [(a.artist, a.album) for a in payload.albums]
    added = await asyncio.to_thread(_ignored_albums().ignore, pairs)
    _settle_albums({incomplete_albums.identity(*pair) for pair in pairs})
    return {'ignored': added}


@router.post('/albums/ignore/reset')
async def albums_ignore_reset() -> dict[str, Any]:
    """List every album again (on the next check)."""

    return {'forgotten': await asyncio.to_thread(_ignored_albums().forget)}


@router.post(
    '/albums/download', dependencies=[Depends(deps.library_only_guard)]
)
async def albums_download(
    payload: AlbumsDownload, request: Request
) -> dict[str, Any]:
    """Queue the songs each album (from the last check's list) still
    lacks, from its kept editions, tagged to join the album - as the
    Complete album dialog queues them, for the admin. What the library
    has is worked out again first: songs downloaded since the check are
    skipped (``skipped_owned``). An album that can't be completed from
    what was kept is listed in ``failed`` with the reason."""

    if app_state.state.downloader is None:
        raise HTTPException(500, detail={'code': 'doctor_no_downloader'})
    listed = {row['key']: row for row in _last_albums().get('albums') or []}
    if not listed:
        raise HTTPException(
            409, detail={'code': 'rescan_first', 'section': 'albums'}
        )
    await quota.ensure_storage_quota(request)
    user_id = admin_user(request)
    plan = await asyncio.to_thread(_albums_to_queue, payload.albums, listed)
    job_ids: list[str] = []
    if plan['songs']:
        queued = await batch_jobs.submit_playlist_batch(
            plan['songs'],
            '',
            generate_m3u=False,
            user_id=user_id,
            queued_by='doctor',
        )
        job_ids = queued['job_ids']
        await activity_service.log_activity(
            request,
            'download',
            ', '.join(plan['names'][:3])[:200],
            {'songs': len(plan['songs']), 'albums': len(plan['names'])},
        )
        for key, count in plan['queued'].items():
            listed[key]['queued'] = count
    return {
        'queued': len(plan['songs']),
        'skipped_owned': plan['skipped_owned'],
        'albums': len(plan['queued']),
        # Songs queued per album (by the check's ``key``).
        'album_songs': plan['queued'],
        'failed': plan['failed'],
        'job_ids': job_ids,
    }


def _albums_to_queue(
    picks: list[AlbumPick], listed: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    albums = {
        incomplete_albums.identity(*_album_names(rows)): rows
        for rows in album_completion.library_albums(
            listing_for_request(_ctx())
        )
    }
    plan: dict[str, Any] = {
        'songs': [],
        'queued': {},
        'names': [],
        'failed': [],
        'skipped_owned': 0,
    }
    seen: set[str] = set()
    for pick in picks:
        key = incomplete_albums.identity(pick.artist, pick.album)
        if key in seen:
            continue
        seen.add(key)
        try:
            missing, skipped = _album_missing(
                pick, listed.get(key), albums.get(key)
            )
        except _Skip as exc:
            plan['failed'].append({
                'artist': pick.artist,
                'album': pick.album,
                'error': exc.code,
            })
            continue
        plan['skipped_owned'] += skipped
        if missing:
            row = listed[key]
            plan['songs'].extend(missing)
            plan['queued'][key] = len(missing)
            plan['names'].append(f'{row["artist"]} - {row["title"]}')
    return plan


def _album_missing(
    pick: AlbumPick,
    row: Optional[dict[str, Any]],
    rows: Optional[list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], int]:
    """The songs to queue for *pick* (the check's *row*, the library
    album's *rows*) and how many the check found missing that the library
    has by now. Raises :class:`_Skip` with the reason it can't."""

    if row is None:
        raise _Skip('albums_not_listed')
    if not rows:
        raise _Skip('albums_not_in_library')
    editions = album_completion.kept_editions(
        row['artist'], row['title'], app_state.state.album_editions
    )
    if editions is None:
        raise _Skip('albums_check_again')
    picked = row['edition']
    wanted = pick.edition or AlbumEdition(
        source=picked['source'], id=picked['id']
    )
    try:
        missing, owned = incomplete_albums.missing_songs(
            rows, editions, wanted.source, wanted.id
        )
    except incomplete_albums.EditionUnknown:
        raise _Skip('albums_edition_unknown') from None
    if (wanted.source, wanted.id) != (picked['source'], str(picked['id'])):
        return missing, 0
    return missing, len(set(row.get('missing_at') or ()) & set(owned))


def _album_names(rows: list[dict[str, Any]]) -> tuple[str, str]:
    summary = album_completion.album_summary(rows)
    return summary['artist'], summary['title']


# ---------------------------------------------------------------------------
# The Doctor's jobs on the maintenance line
# ---------------------------------------------------------------------------


def _list(options: dict[str, Any], key: str) -> list[Any]:
    """A saved list option; a run saved without it cannot be made again
    (runs queued before the list was saved kept only its length)."""

    value = options.get(key)
    if not isinstance(value, list):
        raise jobs.CannotRebuild(f'The saved run has no {key}')
    return value


def _user(options: dict[str, Any]) -> int:
    return int(options.get('user_id') or 0)


def _build_doctor_health(options: dict[str, Any]) -> Callable[[], Any]:
    return health_starter()


def _build_doctor_formats(options: dict[str, Any]) -> Callable[[], Any]:
    return formats_starter(options.get('formats'))[0]


def _build_doctor_convert(options: dict[str, Any]) -> Callable[[], Any]:
    return _convert_start(_list(options, 'files'), _user(options))


def _build_doctor_broken(options: dict[str, Any]) -> Callable[[], Any]:
    return broken_starter(bool(options.get('thorough')))


def _build_doctor_slskd(options: dict[str, Any]) -> Callable[[], Any]:
    return _slskd_scan_start()


def _build_doctor_slskd_clean(options: dict[str, Any]) -> Callable[[], Any]:
    return _slskd_clean_start(list(options.get('files') or []))


def _build_doctor_navidrome(options: dict[str, Any]) -> Callable[[], Any]:
    return _navidrome_start(NavidromeRepair(**options))


def _build_doctor_dedupe(options: dict[str, Any]) -> Callable[[], Any]:
    merges = [DuplicateMerge(**m) for m in _list(options, 'merges')]
    if not merges:
        raise jobs.CannotRebuild('The saved run has no merges')
    return _dedupe_start(
        merges,
        _user(options),
        many=bool(options.get('many')),
        # Runs saved before it was kept were the page's (grouped) merges.
        grouped=options.get('grouped', True) is not False,
    )


def _build_doctor_redownload(options: dict[str, Any]) -> Callable[[], Any]:
    return _redownload_start(_list(options, 'files'), _user(options))


def _build_doctor_leftovers_clean(
    options: dict[str, Any],
) -> Callable[[], Any]:
    return _leftovers_start(_list(options, 'files'))


def _build_doctor_albums(options: dict[str, Any]) -> Callable[[], Any]:
    return _albums_start(
        int(options.get('min_songs') or 1),
        bool(options.get('compilations')),
    )


def _build_doctor_merge(options: dict[str, Any]) -> Callable[[], Any]:
    return _merge_start(_list(options, 'paths'))


def _build_doctor_playlists(options: dict[str, Any]) -> Callable[[], Any]:
    return _playlists_start(
        _list(options, 'merge'), int(options.get('apart') or 0)
    )


# A request for a unique Doctor scan that already waits joins it: what
# both asked for is kept (see ``JobSpec.merge``).


def _merge_formats(old: dict[str, Any], new: dict[str, Any]) -> dict:
    """Both scans' formats (a run with none scans the saved ones)."""

    saved = list(_state_settings().get('avoid_formats') or [])
    formats = [
        *(old.get('formats') or saved),
        *(new.get('formats') or saved),
    ]
    return {'formats': normalize_formats(list(dict.fromkeys(formats)))}


def _merge_broken(old: dict[str, Any], new: dict[str, Any]) -> dict:
    """A thorough scan also finds what a quick one does."""

    return {'thorough': bool(old.get('thorough') or new.get('thorough'))}


def _merge_convert(old: dict[str, Any], new: dict[str, Any]) -> dict:
    """Both choices' files, in the order chosen."""

    files = [*(old.get('files') or []), *(new.get('files') or [])]
    return {
        'files': list(dict.fromkeys(files)),
        'user_id': new.get('user_id', old.get('user_id')),
    }


def _merge_albums(old: dict[str, Any], new: dict[str, Any]) -> dict:
    """The newer scope wins (the page's latest choice); a request with
    none keeps the waiting one's."""

    return dict(new) if new else dict(old)


def _when_free(
    build: Callable[[dict[str, Any]], Callable[[], Any]],
) -> Callable[[dict[str, Any]], Callable[[], Any]]:
    """*build*, whose start waits in line while the Doctor is busy (see
    :func:`when_free`) rather than starting a second Doctor job."""

    return lambda options: when_free(build(options))


#: The Doctor's jobs that are new on the line: ``(kind, Doctor job,
#: build, extra spec fields)``. The title is the Doctor job's title in
#: the notifications (``DOCTOR_TITLES``), so it also finds its task. The
#: repairs that carry the page's choices are not ``unique``: a second
#: choice made while the first waits queues too, instead of being lost.
_NEW_KINDS = (
    ('doctor_slskd', 'Doctor slskd check', _build_doctor_slskd, {}),
    (
        'doctor_slskd_clean',
        'Doctor slskd cleanup',
        _build_doctor_slskd_clean,
        {'unique': False},
    ),
    (
        'doctor_navidrome',
        'Doctor Navidrome repair',
        _build_doctor_navidrome,
        {'unique': False},
    ),
    (
        'doctor_dedupe',
        'Doctor: merge duplicate songs',
        _build_doctor_dedupe,
        {'unique': False},
    ),
    (
        'doctor_redownload',
        'Doctor: download broken songs again',
        _build_doctor_redownload,
        {'after': ('doctor_broken',), 'unique': False},
    ),
    (
        'doctor_leftovers_clean',
        'Doctor: remove broken-song leftovers',
        _build_doctor_leftovers_clean,
        {'after': ('doctor_broken',), 'unique': False},
    ),
    (
        'doctor_albums',
        'Doctor album scan',
        _build_doctor_albums,
        {'merge': _merge_albums},
    ),
    (
        'doctor_merge',
        'Doctor: merge duplicate playlist files',
        _build_doctor_merge,
        {'hand_fix': True, 'unique': False},
    ),
    (
        'doctor_playlists',
        'Doctor playlist repair',
        _build_doctor_playlists,
        {'hand_fix': True, 'unique': False},
    ),
)


def _register_kinds() -> None:
    """Every Doctor job takes its turn: the four the line knew gain their
    build, the others are added."""

    for kind, build, extra in (
        ('doctor_health', _build_doctor_health, {}),
        ('doctor_formats', _build_doctor_formats, {'merge': _merge_formats}),
        (
            'doctor_convert',
            _build_doctor_convert,
            {'after': ('doctor_formats',), 'merge': _merge_convert},
        ),
        ('doctor_broken', _build_doctor_broken, {'merge': _merge_broken}),
    ):
        spec = jobs.get(kind)
        if spec is None:  # pragma: no cover - jobs.py registers them
            continue
        jobs.register(replace_spec(spec, build=_when_free(build), **extra))
    for kind, title, build, extra in _NEW_KINDS:
        jobs.register(
            jobs.JobSpec(
                kind,
                title,
                'Maintenance',
                'doctor',
                title,
                section='doctor',
                build=_when_free(build),
                **extra,
            )
        )


_register_kinds()
