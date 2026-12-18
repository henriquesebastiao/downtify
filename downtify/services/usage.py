"""Library storage usage scans, snapshots and the disk guard loop."""

from __future__ import annotations

import asyncio
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import (
    Any,
    Optional,
)

from loguru import logger

from downtify.downloads import disk_guard, music_video
from downtify.downloads.queue import (
    queue_pause,
)
from downtify.integrations import (
    notifications,
)
from downtify.library.catalog import (
    LibraryContext,
    entry_content_key,
    list_library_paths,
    listing_for_request,
    resolve_library_video,
)
from downtify.library.paths import (
    library_stored_path,
)
from downtify.library.storage_forecast import held_counts
from downtify.library.storage_forecast import (
    window_start as forecast_window_start,
)
from downtify.library.storage_scan import plan_folders, scan_folders
from downtify.library.usage import (
    library_snapshot,
    snapshot_of,
    usage_report,
)
from downtify.monitor.core import (
    KIND_PLAYLIST,
)
from downtify.monitor.watch_stats import (
    norm_path,
)
from downtify.services import downloads as download_service
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.services.state import state
from downtify.sources import slskd_outage
from downtify.tagging import lyrics

#: How long a walk of the folders is reused, in seconds.
USAGE_SCAN_TTL = 600.0


#: How often the library's size is noted (the day's last reading stays).
USAGE_SNAPSHOT_INTERVAL = 3600


#: The first reading waits for the library listing to be warm.
USAGE_SNAPSHOT_FIRST_DELAY = 300


_usage_scan_lock = threading.Lock()


_usage_scan: dict[str, Any] = {}


def usage_library_inputs(ctx: LibraryContext) -> dict[str, Any]:
    """The listing and what is known of its files, for
    :func:`downtify.library.usage.usage_report` /
    :func:`~downtify.library.usage.library_snapshot`."""

    entries = listing_for_request(ctx)
    keys = {norm_path(e.get('file')): entry_content_key(e) for e in entries}
    keys.pop('', None)
    store = state.file_providers
    recorded = store.recorded(keys) if store is not None else {}
    referenced = set(recorded)
    if state.track_index is not None:
        referenced.update(state.track_index.list_filenames())
    return {
        'entries': entries,
        'providers': {path: row['provider'] for path, row in recorded.items()},
        'recorded': {
            path: row['recorded_at'] for path, row in recorded.items()
        },
        'sources': _working_sources(ctx),
        'slskd_in_place': bool(
            app_settings.effective_slskd_settings(state.settings)[
                'leave_in_place'
            ]
        ),
        'referenced': referenced,
    }


def _working_sources(ctx: LibraryContext) -> dict[str, int]:
    """``{library path: size}`` of the slskd transfers copied into the
    library and still on disk."""

    store = state.file_providers
    found: dict[str, int] = {}
    for raw in store.sources() if store is not None else []:
        path = Path(raw)
        try:
            if not path.is_file():
                continue
            size = path.stat().st_size
        except OSError:
            continue
        stored = library_stored_path(
            path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        found[stored] = size
    return found


def _disk_usage(path: Path) -> Optional[dict[str, int]]:
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None
    return {'total': usage.total, 'used': usage.used, 'free': usage.free}


def _library_usage(days: int) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    ctx = app_state.library_context()
    snapshots = state.usage_snapshots
    log = state.download_log
    # One read covers the period and the forecast's own window.
    first_day = min(start.date(), forecast_window_start(now)).isoformat()
    report = usage_report(
        **usage_library_inputs(ctx),
        snapshots=snapshots.since(first_day) if snapshots is not None else [],
        downloads=log.since(start) if log is not None else [],
        downloads_since=log.first_at() if log is not None else None,
        disk=_disk_usage(ctx.download_dir),
        now=now,
        days=days,
        **_forecast_inputs(),
        user_folders=user_folder_service.folders().values(),
    )
    report['music_videos'] = music_video_usage(ctx)
    if snapshots is not None:
        try:
            snapshots.record(snapshot_of(report), now)
        except Exception:
            logger.opt(exception=True).debug('Could not note the library size')
    return report


def music_video_usage(
    ctx: LibraryContext, files: Optional[set[str]] = None
) -> dict[str, int]:
    """The saved music videos on disk, each file once
    (:func:`music_video.disk_usage`): of the songs *files* names, or all
    of them. Nothing without the video store."""

    store = state.music_videos
    if store is None:
        return {'files': 0, 'songs': 0, 'bytes': 0}
    return music_video.disk_usage(
        store, lambda video: resolve_library_video(video, ctx), files=files
    )


def _forecast_inputs() -> dict[str, Any]:
    """What the storage forecast needs from the Playlist Monitor and the
    queue - see :func:`downtify.library.usage.usage_report`."""

    found: dict[str, Any] = {
        'watch_events': [],
        'watched_playlists': [],
        'queued': 0,
    }
    store = state.pending_downloads
    if store is not None:
        try:
            found['queued'] = len(store.rows())
        except Exception:
            logger.opt(exception=True).debug('Could not count the queue')
    db = state.monitor_db
    if db is None:
        return found
    try:
        held = held_counts(db.list_all_downloaded_tracks())
        failing = db.history.failure_counts()
        found['watched_playlists'] = [
            {
                'id': watch.id,
                'name': watch.name,
                'expected': watch.last_track_count,
                'held': held.get(watch.id, 0),
                'failing': failing.get(watch.id, 0),
            }
            for watch in db.list_playlists()
            # Artist watches count releases, not songs.
            if watch.kind == KIND_PLAYLIST
            and watch.enabled
            and watch.last_checked
        ]
        found['watch_events'] = db.history.events()
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the Playlist Monitor for the storage forecast'
        )
    return found


def _library_usage_scan(refresh: bool) -> dict[str, Any]:
    with _usage_scan_lock:
        cached = _usage_scan.get('result')
        fresh = time.monotonic() - _usage_scan.get('at', 0.0) < USAGE_SCAN_TTL
        if cached is not None and fresh and not refresh:
            return cached
        ctx = app_state.library_context()
        folders, lyrics_folder = plan_folders(
            ctx.download_dir,
            ctx.slskd_dir,
            Path(
                str(
                    state.settings.get('lyrics_lrc_dir')
                    or lyrics.DEFAULT_LYRICS_LRC_DIR
                )
            ),
        )
        stems = {
            Path(stored).with_suffix('').as_posix()
            for stored in list_library_paths(ctx)
        }
        result = {
            **scan_folders(folders, lyrics=lyrics_folder, library_stems=stems),
            'scanned_at': datetime.now(timezone.utc).isoformat(),
        }
        _usage_scan.update(result=result, at=time.monotonic())
        return result


def take_usage_snapshot() -> None:
    """Note the library's size for today, and drop download log rows
    older than :data:`downtify.downloads.log.RETENTION_DAYS`."""

    if state.usage_snapshots is not None:
        inputs = usage_library_inputs(app_state.library_context())
        inputs.pop('recorded')
        state.usage_snapshots.record(
            library_snapshot(**inputs), datetime.now(timezone.utc)
        )
    if state.download_log is not None:
        state.download_log.prune()
    if state.slskd_misses is not None:
        state.slskd_misses.prune()


def _disk_guard_paths() -> list[Path]:
    """The folders downloads and the databases are written to."""

    paths: list[Path] = []
    downloader = state.downloader
    if downloader is not None:
        paths.append(Path(downloader.download_dir))
    if state.settings_path:
        paths.append(Path(state.settings_path).parent)
    return paths


async def disk_guard_tick() -> str:
    """One look at the free space (see :mod:`downtify.downloads.disk_guard`)."""

    guard = disk_guard.guard
    limit = disk_guard.min_free_gb(state.settings)
    worst = await asyncio.to_thread(disk_guard.lowest, _disk_guard_paths())
    action = guard.decide(worst, limit, queue_pause.paused)
    if not action:
        return ''
    left = disk_guard.human(worst.free) if worst else '?'
    where = worst.path if worst else '?'
    if action in {'pause', 'repause'}:
        await download_service.set_queue_paused(True)
    if action == 'pause':
        logger.warning(
            'Only {} free in {} (limit {} GB); download queue paused',
            left,
            where,
            limit,
        )
        notifications.emit(
            'disk_space',
            'downloads paused',
            f'Only {left} free in {where}, below the {limit} GB limit '
            '(Settings > Downloads & files). Downloads resume by '
            'themselves once there is room again.',
        )
    elif action == 'warn':
        logger.warning(
            'Only {} free in {} (limit {} GB); the queue stays paused',
            left,
            where,
            limit,
        )
        notifications.emit(
            'disk_space',
            'almost full',
            f'Only {left} free in {where}, below the {limit} GB limit. '
            'The queue is paused already; make room before resuming it.',
        )
    elif action == 'resume':
        if slskd_outage.watch.paused_by_outage:
            # slskd still holds the pause; it resumes it when it's back.
            logger.info('Disk space is back; the queue waits for slskd')
        else:
            await download_service.set_queue_paused(False)
            logger.info('{} free in {}; download queue resumed', left, where)
        if slskd_outage.watch.paused_by_outage:
            then = 'Downloads wait for slskd, which is still away.'
        elif queue_pause.focused:
            then = download_service.FOCUS_HOLDS
        else:
            then = 'Downloads resumed.'
        notifications.emit(
            'disk_space', 'room again', f'{left} free in {where}. {then}'
        )
    return action


async def disk_guard_loop(
    interval_seconds: float = disk_guard.CHECK_SECONDS,
) -> None:
    """Background task: pause downloads before the disk is full."""

    while True:
        try:
            await disk_guard_tick()
        except Exception:
            logger.exception('Could not check the free disk space')
        await asyncio.sleep(interval_seconds)


async def usage_snapshot_loop(
    interval_seconds: float = USAGE_SNAPSHOT_INTERVAL,
    first_delay: float = USAGE_SNAPSHOT_FIRST_DELAY,
) -> None:
    """Background task: every hour, note the library's size, so the
    usage page has a day-by-day growth even when nobody opens it."""

    await asyncio.sleep(first_delay)
    while True:
        try:
            await asyncio.to_thread(take_usage_snapshot)
        except Exception:
            logger.exception('Could not note the library size')
        await asyncio.sleep(interval_seconds)
