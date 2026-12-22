"""``/api/notifications`` (admins): Settings > Notifications.

* ``GET  /api/notifications`` - the settings (secrets only say whether
  they are set), each channel's last error and the Discord bot's state.
* ``PUT  /api/notifications`` - save them; ``clear`` lists the secrets
  to remove (``discord.bot_token``...).
* ``POST /api/notifications/summary`` - send the weekly summary now, to
  the channels that have it ticked.
* ``POST /api/notifications/test/{channel}`` - send a test message, with
  the page's unsaved values (a blank secret uses the saved one).

This module also connects :mod:`downtify.integrations.notifications` to the jobs: the
task sources read the live job records the Doctor, Library upgrade,
star ratings and Wanted routes keep for their pages, and
:func:`answer` builds the replies to the Discord commands from the same
records.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from pydantic import BaseModel

from downtify.discovery import artist_art_sharpen
from downtify.integrations import notifications
from downtify.integrations.discord_bot import DiscordBot
from downtify.integrations.notifications import (
    Message,
    Task,
    TaskList,
    dispatcher,
    progress_bar,
)
from downtify.playlists import cover_upgrade
from downtify.services import activity as activity_service
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.services import weekly_summary
from downtify.upgrade import youtube_upgrade as yu
from downtify.web.admin_access import admin_user
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import library_tools as library_tools_routes
from downtify.web.routes import low_bitrate as low_bitrate_routes
from downtify.web.routes import navidrome_ratings as navidrome_ratings_routes
from downtify.web.routes import wanted as wanted_routes

router = APIRouter(
    prefix='/api/notifications', dependencies=[Depends(admin_user)]
)

DOCTOR_TITLES = {
    'health': 'Doctor health check',
    'slskd': 'Doctor slskd check',
    'slskd_clean': 'Doctor slskd cleanup',
    'merge': 'Doctor duplicate merge',
    'playlists': 'Doctor playlist repair',
    'navidrome': 'Doctor Navidrome repair',
    'dedupe': 'Doctor Navidrome duplicates',
    'formats': 'Doctor: find formats to convert',
    'convert': 'Doctor: convert to MP3',
    'broken': 'Doctor: find broken songs',
    'redownload': 'Doctor: download broken songs again',
    'leftovers_clean': 'Doctor: remove broken-song leftovers',
    'albums': 'Doctor album scan',
}

#: The Doctor's progress steps (``doctor_routes._step``) in words, as
#: the page shows them; an unknown step is not shown (never its raw key).
DOCTOR_STEPS = {
    'starting': 'Starting',
    'library': 'Reading the library',
    'playlists': 'Reading playlists',
    'duplicates': 'Looking for duplicate songs',
    'monitor': 'Checking monitored playlists',
    'navidrome': 'Asking Navidrome',
    'pausing': 'Waiting for running downloads to finish',
    'listing': 'Listing slskd’s folder',
    'verifying': 'Comparing audio with the library',
    'deleting': 'Removing',
    'navidrome_scan': 'Waiting for Navidrome to rescan',
    'dedupe_check': 'Checking the copies',
    'dedupe_relink': 'Moving playlists, likes and watches',
    'dedupe_remove': 'Removing the other copies',
    'merging': 'Merging playlists',
    'convert': 'Converting files',
    'convert_publish': 'Updating the library',
    'broken_list': 'Listing the library’s files',
    'broken_read': 'Checking each song',
    'broken_decode': 'Decoding each song',
    'albums_list': 'Reading the library',
    'albums_check': 'Looking albums up',
    'dedupe_group': 'Merging duplicate songs',
    'dedupe_publish': 'Updating the library',
    'redownload': 'Downloading songs again',
    'leftovers_clean': 'Removing leftovers',
}

UPGRADE_CATEGORIES = {
    'artwork': 'cover art',
    'lyrics': 'lyrics',
    'metadata': 'tags',
    'isrc': 'ISRC codes',
    'audio': 'audio',
}

#: Result fields worth a line in a finish message, with their labels.
_LABELS = {
    'rated': 'Rated',
    'skipped': 'Skipped',
    'not_found': 'Not found',
    'removed': 'Removed',
    'deleted': 'Deleted',
    'merged': 'Merged',
    'fixed': 'Fixed',
    'repaired': 'Repaired',
    'checked': 'Checked',
    'found': 'Found',
    'problems': 'Problems',
    'issues': 'Issues',
    'completed': 'Updated',
    'failed': 'Failed',
    'total': 'Total',
}


def _data_dir() -> Path:
    path = app_state.state.settings_path
    return Path(path).parent if path else Path('/data')


def _path() -> Path:
    return _data_dir() / notifications.FILE_NAME


# ---------------------------------------------------------------------------
# Task sources
# ---------------------------------------------------------------------------


def summary_fields(result: Any, limit: int = 6) -> list[tuple[str, str]]:
    """A few counts from a job's *result* for a finish message."""

    if not isinstance(result, dict):
        return []
    fields: list[tuple[str, str]] = []
    for key, label in _LABELS.items():
        value = result.get(key)
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, (int, float)):
            fields.append((label, f'{value:,}'))
        elif isinstance(value, (list, dict)) and key in {
            'problems',
            'issues',
            'removed',
            'deleted',
            'merged',
            'fixed',
            'failed',
        }:
            fields.append((label, f'{len(value):,}'))
        if len(fields) >= limit:
            break
    return fields


def _error_text(error: Any) -> str:
    if isinstance(error, dict):
        return str(error.get('message') or error.get('code') or '')[:300]
    return str(error or '')[:300]


def _job_task(
    source: str, kind: str, title: str, job: dict[str, Any]
) -> Optional[Task]:
    """A Doctor or ratings style job record (``state``, ``progress``,
    ``result``, ``error``) as a :class:`Task`."""

    if not job or not job.get('id'):
        return None
    state = str(job.get('state') or '')
    state = {'running': 'running', 'done': 'done', 'stopped': 'stopped'}.get(
        state, 'failed' if state == 'failed' else 'done'
    )
    progress = job.get('progress') or {}
    return Task(
        key=f'{source}:{job["id"]}',
        kind=kind,
        title=title,
        state=state,
        done=int(progress.get('done') or 0),
        total=int(progress.get('total') or 0),
        step=str(progress.get('step') or ''),
        summary=summary_fields(job.get('result')),
        error=_error_text(job.get('error')),
    )


def _count(value: Any) -> int:
    if isinstance(value, (list, dict)):
        return len(value)
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def health_summary(result: Any) -> list[tuple[str, str]]:
    """What the Doctor's health check found, in four counts."""

    if not isinstance(result, dict):
        return []
    slskd = result.get('slskd') or {}
    totals = (result.get('duplicates') or {}).get('totals') or {}
    groups = sum(
        _count((totals.get(kind) or {}).get('groups'))
        for kind in ('exact', 'likely')
    )
    playlists = (result.get('playlists') or {}).get('groups')
    relinked = (result.get('relinked') or {}).get('songs')
    return [
        ('slskd leftovers', f'{_count(slskd.get("leftovers")):,}'),
        ('Duplicate songs', f'{groups:,}'),
        ('Duplicate playlists', f'{_count(playlists):,}'),
        ('Songs to relink', f'{_count(relinked):,}'),
    ]


def _gb(size: Any) -> str:
    return f'{_count(size) / 1e9:,.1f} GB'


def formats_summary(result: Any) -> list[tuple[str, str]]:
    """What a "Formats to convert" scan found."""

    if not isinstance(result, dict):
        return []
    fields = [
        ('Files', f'{_count(result.get("count")):,}'),
        ('Size', _gb(result.get('bytes'))),
        ('As MP3', f'about {_gb(result.get("estimated"))}'),
    ]
    if _count(result.get('leftovers')):
        fields.append((
            'In slskd’s folder',
            f'{_count(result.get("leftovers")):,}',
        ))
    return fields


def convert_summary(result: Any) -> list[tuple[str, str]]:
    """What a conversion run did."""

    if not isinstance(result, dict):
        return []
    saved = _count(result.get('bytes_before')) - _count(
        result.get('bytes_after')
    )
    fields = [
        ('Converted', f'{_count(result.get("converted")):,}'),
        ('Failed', f'{_count(result.get("failed")):,}'),
    ]
    if _count(result.get('left')):
        fields.append(('Not reached', f'{_count(result.get("left")):,}'))
    fields.append(('Space saved', _gb(max(0, saved))))
    return fields


_DOCTOR_SUMMARIES = {
    'health': health_summary,
    'formats': formats_summary,
    'convert': convert_summary,
}


def doctor_tasks() -> list[Task]:
    job = dict(doctor_routes._job)
    kind = str(job.get('kind') or '')
    task = _job_task(
        'doctor', 'doctor', DOCTOR_TITLES.get(kind, 'Doctor'), job
    )
    if task is None:
        return []
    task.step_key = task.step
    task.step = DOCTOR_STEPS.get(task.step, '')
    summary = _DOCTOR_SUMMARIES.get(kind)
    if summary is not None:
        task.summary = summary(job.get('result'))
    return [task]


#: Why songs were skipped, as the ratings breakdown names them.
_RATINGS_SKIPS = (
    ('already_rated', 'Already had stars'),
    ('starred', 'Starred (left alone)'),
    ('resumed', 'Done before a restart'),
    ('removed', 'Left the library'),
)


def _share(count: int, total: int) -> str:
    """``20,096 (28.7%)``: *count* and its share of *total*."""

    if total <= 0:
        return f'{count:,}'
    share = count / total * 100
    text = '<0.1' if 0 < share < 0.1 else f'{share:.1f}'
    return f'{count:,} ({text}%)'


def ratings_summary(
    result: Any, *, preview: bool = False
) -> list[tuple[str, str]]:
    """A star ratings run as a library breakdown: each count with its
    share of the library, and the skipped songs split by why."""

    if not isinstance(result, dict):
        return []

    def count(value: Any) -> int:
        return int(value) if isinstance(value, (int, float)) else 0

    total = count(result.get('total'))
    fields = [
        (
            'Would rate' if preview else 'Rated',
            _share(count(result.get('rated')), total),
        )
    ]
    by = result.get('skipped_by')
    if isinstance(by, dict):
        for key, label in _RATINGS_SKIPS:
            n = count(by.get(key))
            if n:
                fields.append((label, _share(n, total)))
    elif count(result.get('skipped')):
        # A run from before the reasons were counted.
        fields.append(('Skipped', _share(count(result['skipped']), total)))
    if count(result.get('not_found')):
        fields.append((
            'Not found on Deezer',
            _share(count(result['not_found']), total),
        ))
    fields.append(('Library', f'{total:,} songs'))
    return fields


def ratings_tasks() -> list[Task]:
    job = dict(navidrome_ratings_routes._job)
    title = 'Star ratings preview' if job.get('preview') else 'Star ratings'
    task = _job_task('ratings', 'ratings', title, job)
    if task is not None and isinstance(job.get('result'), dict):
        task.summary = ratings_summary(
            job['result'], preview=bool(job.get('preview'))
        )
    return [task] if task else []


def wanted_tasks() -> list[Task]:
    job = dict(wanted_routes._job)
    if not job.get('id'):
        return []
    if job.get('running'):
        state = 'running'
    elif job.get('stopped'):
        state = 'stopped'
    else:
        state = 'done'
    title = (
        'Wanted: download missing'
        if job.get('kind') == 'download'
        else 'Wanted: check releases'
    )
    return [
        Task(
            key=f'wanted:{job["id"]}',
            kind='wanted',
            title=title,
            state=state,
            done=int(job.get('done') or 0),
            total=int(job.get('total') or 0),
            step=str(job.get('current') or ''),
            summary=[
                ('Done', f'{int(job.get("done") or 0):,}'),
                ('Failed', f'{int(job.get("failed") or 0):,}'),
                ('Skipped', f'{int(job.get("skipped") or 0):,}'),
            ],
        )
    ]


def upgrade_title(run: dict[str, Any]) -> str:
    names = [UPGRADE_CATEGORIES.get(c, c) for c in run.get('categories') or []]
    return 'Library upgrade' + (f' ({", ".join(names)})' if names else '')


def upgrade_tasks() -> list[Task]:
    """The Library upgrade's latest run: its scan and its repairs are
    two tasks, since the scan stops to let the admin pick."""

    runner = app_state.state.upgrade_runner
    if runner is None:
        return []
    status = runner.status()
    run = status.get('run')
    if not run:
        return []
    run_state = str(status.get('state') or '')
    title = upgrade_title(run)
    if run_state == 'scanning':
        scan = status.get('scan') or {}
        return [
            Task(
                key=f'upgrade:{run["id"]}:scan',
                kind='upgrade',
                title=f'{title} scan',
                state='running',
                done=int(scan.get('scanned') or 0),
                total=int(scan.get('total') or 0),
                step='Reading the library',
            )
        ]
    counts = status.get('counts') or {}
    scan_error = str(status.get('scan_error') or '')
    scan_task = Task(
        key=f'upgrade:{run["id"]}:scan',
        kind='upgrade',
        title=f'{title} scan',
        state='failed'
        if scan_error
        else ('stopped' if run_state == 'cancelled' else 'done'),
        summary=[('To fix', f'{int(counts.get("total") or 0):,}')],
        error=scan_error,
    )
    if run_state == 'ready' or scan_error:
        return [scan_task]
    state = {
        'running': 'running',
        'paused': 'running',
        'done': 'done',
        'cancelled': 'stopped',
    }.get(run_state, 'done')
    # The last step (Deemix imports) failed: the run is paused, waiting
    # for the admin, so it is reported as failed rather than running.
    finalization_error = str(status.get('finalization_error') or '')
    if finalization_error and run_state in {'paused', 'cancelled'}:
        state = 'failed'
    summary = [
        ('Updated', f'{int(counts.get("completed") or 0):,}'),
        ('Skipped', f'{int(counts.get("skipped") or 0):,}'),
        ('Failed', f'{int(counts.get("failed") or 0):,}'),
    ]
    lyrics = status.get('lyrics') or {}
    if 'lyrics' in (run.get('categories') or []):
        summary.append(('Lyrics added', f'{int(lyrics.get("added") or 0):,}'))
    return [
        scan_task,
        Task(
            key=f'upgrade:{run["id"]}:run',
            kind='upgrade',
            title=title,
            state=state,
            done=int(counts.get('finished') or 0),
            total=int(counts.get('total') or 0),
            step='Paused' if run_state == 'paused' else '',
            # The page tells a paused run from a running one by this.
            step_key='paused' if run_state == 'paused' else '',
            summary=summary,
            error=finalization_error if state == 'failed' else '',
        ),
    ]


def loudness_tasks() -> list[Task]:
    """The loudness scan's latest run (Settings > Library or Maintenance):
    running, then finished or stopped (paused) with what it measured."""

    runner = app_state.state.loudness_analyzer
    if runner is None:
        return []
    run = runner.run_report()
    if not run:
        return []
    done = int(run.get('done') or 0)
    failed = int(run.get('failed') or 0)
    pending = int(run.get('pending') or 0)
    if run.get('active'):
        state = 'running'
    elif pending and run.get('stop_asked'):
        state = 'stopped'
    else:
        state = 'done'
    summary = [('Measured', f'{done:,}'), ('Failed', f'{failed:,}')]
    if pending:
        summary.append(('Left', f'{pending:,}'))
    return [
        Task(
            key=f'loudness:{run["id"]}',
            kind='loudness',
            title='Loudness scan',
            state=state,
            done=done + failed,
            total=int(run.get('total') or 0),
            step='Measuring loudness' if state == 'running' else '',
            summary=summary,
        )
    ]


def low_bitrate_tasks() -> list[Task]:
    """The Low bitrate page's latest search for better copies: running
    while files are searched, then what was found."""

    run = low_bitrate_routes.search_report()
    if not run:
        return []
    total = int(run['total'])
    finished = int(run['found']) + int(run['nothing']) + int(run['failed'])
    if run['active']:
        state = 'running'
    elif total and int(run['failed']) == total:
        state = 'failed'
    else:
        state = 'done'
    return [
        Task(
            key=f'low_bitrate:{run["id"]}',
            kind='low_bitrate',
            title='Low bitrate: searching for better copies',
            state=state,
            done=finished,
            total=total,
            step=f'Searching Soulseek for {int(run["searching"]):,} files'
            if state == 'running'
            else '',
            summary=[
                ('Better copies found', f'{int(run["found"]):,}'),
                ('Nothing better', f'{int(run["nothing"]):,}'),
                ('Search failed', f'{int(run["failed"]):,}'),
            ],
            error=(str(run.get('error') or '') or 'Every search failed')
            if state == 'failed'
            else '',
        )
    ]


#: Why a YouTube downloads upgrade stopped by itself (``last_stop``).
YOUTUBE_STOPS = {
    'offline': 'slskd is not connected to Soulseek',
    'unreachable': 'slskd can’t be reached',
    'not_configured': 'slskd is not set up',
}


def youtube_upgrade_tasks() -> list[Task]:
    """Upgrade YouTube downloads: the latest run (by hand, nightly or a
    Recheck of songs with no slskd copy)."""

    runner = yu.runner()
    run = runner.run_report()
    if not run:
        return []
    upgraded = int(run.get('upgraded') or 0)
    failed = int(run.get('failed') or 0)
    missing = int(run.get('missing') or 0)
    tried = upgraded + failed + missing
    state = str(run.get('state') or 'running')
    step = ''
    total = 0
    if state == 'running':
        status = runner.status()
        if status.get('downloads_paused'):
            step = 'Waiting: the download queue is paused'
        elif status.get('waiting_for_downloads'):
            step = 'Waiting for downloads to finish'
        else:
            analysing = status.get('analysing') or {}
            if int(analysing.get('done') or 0) < int(
                analysing.get('total') or 0
            ):
                step = (
                    f'Checking files of unknown source '
                    f'({int(analysing["done"]):,}/{int(analysing["total"]):,})'
                )
        total = tried + int(run.get('waiting') or 0)
        if run.get('limit'):
            total = min(total, int(run['limit']))
    error = ''
    if state == 'failed':
        stop = run.get('stop') or {}
        error = YOUTUBE_STOPS.get(
            str(stop.get('reason') or ''), str(stop.get('reason') or '')
        ) or str(run.get('error') or 'The run failed')
    if run.get('recheck'):
        # Its own kind on the maintenance line (``youtube_recheck``).
        title = 'Recheck songs with no slskd copy'
    else:
        title = 'Upgrade YouTube downloads' + (
            ' (nightly)' if run.get('nightly') else ''
        )
    return [
        Task(
            key=f'youtube_upgrade:{run["id"]}',
            kind='youtube_upgrade',
            title=title,
            state=state,
            done=tried,
            total=total,
            step=step,
            summary=[
                ('Upgraded', f'{upgraded:,}'),
                ('Nothing better', f'{failed:,}'),
                ('Gone from the library', f'{missing:,}'),
            ],
            error=error,
        )
    ]


def cover_tasks() -> list[Task]:
    """The latest check of the playlist and album covers (Maintenance or
    Settings > Library): running, then finished, stopped or failed with
    what it found."""

    status = cover_upgrade.check.status()
    state = status.get('state')
    if state not in {'running', 'done', 'stopped', 'failed'}:
        return []
    look_only = bool(status.get('look_only'))
    counts = status.get('counts') or {}
    if state == 'running':
        step = (
            'Album folders'
            if status.get('phase') == 'albums'
            else 'Watched playlists'
        )
    else:
        step = ''
    first = (
        ('Could be bigger', 'can_upgrade')
        if look_only
        else ('Upgraded', 'upgraded')
    )
    summary = [
        (label, f'{int(counts.get(key) or 0):,}')
        for label, key in (
            first,
            ('Already the best', 'best'),
            ('Without a picture', 'none'),
            ('Failed', 'failed'),
        )
    ]
    return [
        Task(
            key=f'covers:{status.get("started_at") or "check"}',
            kind='covers',
            title='Covers: '
            + (
                'checking playlist and album pictures'
                if look_only
                else 'upgrading playlist and album pictures'
            ),
            state=state,
            done=int(status.get('done') or 0),
            total=int(status.get('total') or 0),
            step=step,
            summary=summary,
            error=str(status.get('error') or 'The check failed')
            if state == 'failed'
            else '',
        )
    ]


SOURCES = {
    'doctor': doctor_tasks,
    'ratings': ratings_tasks,
    'wanted': wanted_tasks,
    'upgrade': upgrade_tasks,
    'loudness': loudness_tasks,
    'low_bitrate': low_bitrate_tasks,
    'youtube_upgrade': youtube_upgrade_tasks,
    'covers': cover_tasks,
}

#: What the Maintenance page and the coordinator see: every job that
#: notifies (each Maintenance job is a notification task).
MAINTENANCE_SOURCES = SOURCES


def low_bitrate_replace_tasks() -> list[Task]:
    """The Low bitrate page's latest replacements: running while any of
    its files is queued, downloading or being placed."""

    run = low_bitrate_routes.replace_report()
    if not run:
        return []
    total = int(run['total'])
    if run['active']:
        state = 'running'
    elif total and int(run['failed']) == total:
        state = 'failed'
    else:
        state = 'done'
    return [
        Task(
            key=f'low_bitrate_replace:{run["id"]}',
            kind='low_bitrate',
            title='Low bitrate: replacing with better copies',
            state=state,
            done=int(run['done']) + int(run['failed']),
            total=total,
            summary=[
                ('Replaced', f'{int(run["done"]):,}'),
                ('Failed', f'{int(run["failed"]):,}'),
            ],
            error='Every replacement failed' if state == 'failed' else '',
        )
    ]


def replace_audio_tasks() -> list[Task]:
    """Replace audio (a video or an uploaded file): the latest few, so the
    maintenance line sees the one it started running until it ends."""

    return [
        Task(
            key=f'replace_audio:{run["id"]}',
            kind='replace_audio',
            title=f'Replace audio: {run["file"]}',
            state=run['state'],
            error=run['error'] if run['state'] == 'failed' else '',
        )
        for run in library_tools_routes.replace_runs()
    ]


def artist_art_sharpen_tasks() -> list[Task]:
    """The daily pass that swaps saved artist pictures for sharper ones:
    the latest, running until it ends."""

    run = artist_art_sharpen.run_report()
    if not run:
        return []
    if run['active']:
        state = 'running'
    elif run['error']:
        state = 'failed'
    else:
        state = 'done'
    return [
        Task(
            key=f'artist_art:{run["id"]}',
            kind='artist_art',
            title='Sharpen artist pictures',
            state=state,
            summary=[
                ('Made sharper', f'{int(run["replaced"]):,}'),
                ('Already the sharpest', f'{int(run["kept"]):,}'),
            ],
            error=run['error'],
        )
    ]


#: What the Maintenance page and the coordinator see: the sources the
#: notifications read, and the library jobs that send no notifications
#: of their own (they have no notification setting yet).
MAINTENANCE_SOURCES = {
    **SOURCES,
    'low_bitrate_replace': low_bitrate_replace_tasks,
    'replace_audio': replace_audio_tasks,
    'artist_art': artist_art_sharpen_tasks,
}


#: The ``Task.kind`` of a source's tasks, where it is not the source's
#: own name.
_SOURCE_KINDS = {'low_bitrate_replace': 'low_bitrate'}


def maintenance_tasks() -> TaskList:
    """Every source's tasks. A source that fails is left out, and its
    task kind is listed in ``failed_kinds``: its tasks are missing from
    this reading, not gone (the coordinator must not take an old one
    for new when the source answers again)."""

    tasks = TaskList()
    for name, source in MAINTENANCE_SOURCES.items():
        try:
            tasks.extend(source())
        except Exception:
            tasks.failed_kinds.add(_SOURCE_KINDS.get(name, name))
            logger.opt(exception=True).debug(
                'maintenance: reading {} failed', name
            )
    return tasks


# ---------------------------------------------------------------------------
# Discord commands
# ---------------------------------------------------------------------------

HELP_LINES = [
    ('/status', 'everything Downtify is doing now'),
    ('/progress task', 'one task: Doctor, Library upgrade, loudness…'),
    ('/queue', 'the download queue'),
    ('/doctor', 'the Doctor’s running or last job'),
    ('/upgrade', 'the Library upgrade (cover art, lyrics, tags)'),
    ('/lyrics', 'what the lyrics part of the upgrade found'),
    ('/ratings', 'the Navidrome star ratings'),
    ('/wanted', 'the Wanted catch-up of the artist watches'),
]


def _task_answer(tasks: list[Task], nothing: str) -> Message:
    if not tasks:
        return Message(title=nothing)
    task = next((t for t in tasks if t.state == 'running'), tasks[-1])
    phase = (
        'progress'
        if task.state == 'running'
        else ('fail' if task.state == 'failed' else 'finish')
    )
    return notifications.task_message(task, phase)


def queue_answer() -> Message:
    jobs = list(app_state.state.download_jobs.values())
    counts: dict[str, int] = {}
    for job in jobs:
        status = str(job.get('status') or '')
        counts[status] = counts.get(status, 0) + 1
    status = download_service.global_queue_status()
    # "paused" is true during Focus too.
    held = (
        ' (Focus mode)'
        if status.get('focus')
        else ' (paused)'
        if status.get('paused')
        else ''
    )
    lines = []
    for job in jobs:
        if job.get('status') == 'downloading':
            pct = int(float(job.get('progress') or 0))
            lines.append(
                f'⬇ {activity_service.song_label(job.get("song") or {})} {pct}%'
            )
        if len(lines) >= 10:
            break
    return Message(
        title='Download queue' + held,
        text='\n'.join(lines) or 'Nothing is downloading.',
        fields=[
            ('Downloading', f'{counts.get("downloading", 0):,}'),
            ('Waiting', f'{counts.get("queued", 0):,}'),
            ('Done', f'{counts.get("done", 0):,}'),
            ('Failed', f'{counts.get("error", 0):,}'),
        ],
        event='queue',
    )


def lyrics_answer() -> Message:
    runner = app_state.state.upgrade_runner
    status = runner.status() if runner is not None else {}
    run = status.get('run') or {}
    if 'lyrics' not in (run.get('categories') or []):
        return Message(
            title='Lyrics',
            text='The last Library upgrade did not look for lyrics.',
        )
    found = status.get('lyrics') or {}
    return Message(
        title=f'Lyrics: {upgrade_title(run)}',
        text=f'State: {status.get("state")}',
        fields=[
            ('Added', f'{int(found.get("added") or 0):,}'),
            ('None found', f'{int(found.get("not_found") or 0):,}'),
            ('Failed', f'{int(found.get("failed") or 0):,}'),
            ('Still to go', f'{int(found.get("pending") or 0):,}'),
        ],
        event='upgrade',
    )


def ratings_answer() -> Message:
    msg = _task_answer(ratings_tasks(), 'No star ratings run yet.')
    state = navidrome_ratings_routes._read_state()
    due = None
    try:
        if navidrome_ratings_routes._navidrome_ready() is not None:
            due = navidrome_ratings_routes.next_run_at(
                navidrome_ratings_routes._saved_options(),
                state.get('last_rating_run'),
            )
    except Exception:
        due = None
    if due is not None:
        msg.fields.append(('Next run', due.strftime('%Y-%m-%d %H:%M UTC')))
    return msg


def status_answer() -> Message:
    running = [t for t in dispatcher.read_tasks() if t.state == 'running']
    lines = [
        f'**{t.title}** {progress_bar(t.done, t.total)}'
        + (f' - {t.step}' if t.step else '')
        for t in running
    ]
    queue = queue_answer()
    return Message(
        title='Downtify status',
        text='\n'.join(lines) or 'No long task is running.',
        fields=queue.fields,
        event='status',
    )


def answer(name: str, options: dict[str, Any]) -> Message:
    """The reply to Discord command */name* (runs in a thread)."""

    if name == 'progress':
        name = str(options.get('task') or '')
        if name not in {
            'doctor',
            'upgrade',
            'ratings',
            'wanted',
            'loudness',
            'low_bitrate',
            'youtube_upgrade',
            'covers',
            'queue',
        }:
            return Message(title='Pick a task: doctor, upgrade, ratings…')
    if name == 'status':
        return status_answer()
    if name == 'queue':
        return queue_answer()
    if name == 'doctor':
        return _task_answer(doctor_tasks(), 'The Doctor has not run yet.')
    if name == 'upgrade':
        return _task_answer(upgrade_tasks(), 'No Library upgrade yet.')
    if name == 'lyrics':
        return lyrics_answer()
    if name == 'ratings':
        return ratings_answer()
    if name == 'wanted':
        return _task_answer(wanted_tasks(), 'No Wanted job yet.')
    if name == 'loudness':
        return _task_answer(loudness_tasks(), 'No loudness scan yet.')
    if name == 'low_bitrate':
        return _task_answer(low_bitrate_tasks(), 'No low-bitrate search yet.')
    if name == 'youtube_upgrade':
        return _task_answer(
            youtube_upgrade_tasks(), 'No YouTube downloads upgrade yet.'
        )
    if name == 'covers':
        return _task_answer(cover_tasks(), 'No cover check yet.')
    return Message(
        title='Downtify commands',
        text='\n'.join(f'`{cmd}` {what}' for cmd, what in HELP_LINES),
    )


bot = DiscordBot(answer)


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------


def setup() -> None:
    """Load the saved settings and hook up the sources and the bot."""

    for name, source in SOURCES.items():
        dispatcher.register_source(name, source)
    if bot.apply not in dispatcher.on_config:
        dispatcher.on_config.append(bot.apply)
    dispatcher.configure(notifications.load(_path()))


async def run() -> None:
    """The dispatcher loop (started with the server)."""

    setup()
    summary = asyncio.create_task(weekly_summary.run())
    try:
        await dispatcher.run()
    finally:
        summary.cancel()
        await bot.stop()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


class SaveRequest(BaseModel):
    settings: dict[str, Any]
    clear: list[str] = []


class TestRequest(BaseModel):
    channel: dict[str, Any] = {}


def _view() -> dict[str, Any]:
    return {
        'settings': notifications.public(dispatcher.cfg),
        'errors': dispatcher.errors(),
        'bot': bot.status(),
        'tasks': list(notifications.TASKS),
        'phases': list(notifications.PHASES),
        'events': list(notifications.EVENTS),
        'progress_choices': list(notifications.PROGRESS_CHOICES),
    }


@router.get('')
async def notifications_status() -> dict[str, Any]:
    return _view()


@router.put('')
async def notifications_save(body: SaveRequest) -> dict[str, Any]:
    cfg = notifications.merge_update(
        dispatcher.cfg, body.settings, clear=tuple(body.clear)
    )
    try:
        notifications.save(_path(), cfg)
    except OSError as exc:
        raise HTTPException(
            500, detail={'code': 'save_failed', 'message': str(exc)}
        ) from None
    dispatcher.configure(cfg)
    return _view()


@router.post('/summary')
async def notifications_summary() -> dict[str, Any]:
    if not dispatcher.wanted(weekly_summary.EVENT):
        raise HTTPException(400, detail={'code': 'nobody_listens'})
    dispatcher.post(await asyncio.to_thread(weekly_summary.build))
    return {'ok': True}


@router.post('/test/{channel}')
async def notifications_test(
    channel: str, body: TestRequest
) -> dict[str, Any]:
    if channel not in notifications.CHANNELS:
        raise HTTPException(404, detail={'code': 'unknown_channel'})
    cfg = notifications.merge_update(
        dispatcher.cfg, {'channels': {channel: body.channel}}
    )
    try:
        await dispatcher.test(channel, cfg['channels'][channel])
    except notifications.SendError as exc:
        raise HTTPException(
            400, detail={'code': 'send_failed', 'message': str(exc)}
        ) from None
    return {'ok': True}
