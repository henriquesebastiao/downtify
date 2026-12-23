"""What the metrics page reads from the running server when it is asked
for: the download queue, the disks, who is connected, the maintenance
jobs, the YouTube cookies, the library and the watches.

A scrape comes every few seconds, so it reads memory and nothing else:
it never asks the database, never goes over the whole library and never
touches a disk (a folder on a network share can hang). What needs any of
these is *kept* (:class:`Kept`): the scrape serves the last reading, and
a background thread takes a new one once that is old. A kept reading is
missing from the page until the first one is in.

Each reading is taken on its own. One that fails is left out of that
scrape and the rest is served - a monitoring page that breaks whenever
one reading does is of no use in exactly the moments it is needed.

Readings whose source lives in the web layer (the AI helper, the
Maintenance and Wanted counts) are added by :mod:`downtify.web.metrics`.
"""

from __future__ import annotations

import shutil
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Iterator, Optional

from loguru import logger
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector

from downtify.core import metrics, paths
from downtify.downloads.queue import queue_pause
from downtify.library.catalog import library_home_summary
from downtify.library.paths_cache import peek_cached_track_entries
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance.coordinator import _matching_kind
from downtify.services.state import library_context, state

#: Every status a queue job goes through (``services/downloads.py``).
JOB_STATUSES = ('queued', 'downloading', 'done', 'error')
#: How old the kept disk, library and watch readings may get, in seconds.
DISK_SECONDS = 30
LIBRARY_SECONDS = 60
WATCHES_SECONDS = 60

Reading = Callable[[], Iterable[GaugeMetricFamily]]
Spawn = Callable[[Callable[[], None]], None]


def gauge(name: str, text: str, value: float) -> list[GaugeMetricFamily]:
    """One value without labels, as a reading returns it."""

    return [GaugeMetricFamily(name, text, value=value)]


def timestamp(iso: Any) -> Optional[float]:
    """Unix time of an ISO date as the app stores them (UTC when it
    names no zone); None for none or one that can't be read."""

    if not iso:
        return None
    try:
        moment = datetime.fromisoformat(str(iso))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def _in_background(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name='metrics-reading', daemon=True).start()


#: A new reading that has not come back after this long is taken for
#: stuck (a folder on a share that hangs, a locked database): what is
#: kept is then left out, since nobody can say it is still true.
STUCK_SECONDS = 300.0


class Kept:
    """A reading too slow for every scrape, or one that may hang: the
    last one is served, and a new one is taken on a background thread
    once it is *seconds* old. Empty until the first is in, after one
    that failed, and while a new one is stuck."""

    def __init__(
        self,
        read: Reading,
        seconds: float,
        spawn: Spawn = _in_background,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._read = read
        self._seconds = seconds
        self._spawn = spawn
        self._clock = clock
        self._lock = threading.Lock()
        self._families: list[GaugeMetricFamily] = []
        self._taken: Optional[float] = None
        self._asked = 0.0
        self._busy = False

    def __call__(self) -> list[GaugeMetricFamily]:
        with self._lock:
            moment = self._clock()
            old = self._taken is None or moment - self._taken >= self._seconds
            due = old and not self._busy
            if due:
                self._busy = True
                self._asked = moment
            elif self._busy and moment - self._asked >= STUCK_SECONDS:
                self._families = []
        if due:
            try:
                self._spawn(self._refresh)
            except Exception:
                # No thread to be had: ask again on the next scrape.
                logger.opt(exception=True).debug(
                    'Metrics: {} could not be started', _name(self._read)
                )
                with self._lock:
                    self._busy = False
        with self._lock:
            return list(self._families)

    def _refresh(self) -> None:
        try:
            families = list(self._read())
        except Exception:
            logger.opt(exception=True).debug(
                'Metrics: {} could not be read', _name(self._read)
            )
            families = []
        with self._lock:
            self._families = families
            self._taken = self._clock()
            self._busy = False


def _name(read: Reading) -> str:
    return str(getattr(read, '__name__', 'a reading')).strip('_')


# ── Read from memory on every scrape ────────────────────────────────────


def _uptime() -> list[GaugeMetricFamily]:
    return gauge(
        'downtify_uptime_seconds',
        'Seconds since the server started.',
        metrics.uptime(),
    )


def _queue() -> Iterator[GaugeMetricFamily]:
    counts = Counter(
        str(job.get('status') or '')
        for job in list(state.download_jobs.values())
    )
    jobs = GaugeMetricFamily(
        'downtify_queue_jobs',
        'Songs in the download queue, by status. Finished and failed '
        'ones count until they are cleared from the queue.',
        labels=['status'],
    )
    for status in JOB_STATUSES:
        jobs.add_metric([status], counts.get(status, 0))
    yield jobs
    yield from gauge(
        'downtify_queue_paused',
        '1 while new downloads wait (the queue is paused or Focus is '
        'on), else 0.',
        int(queue_pause.blocked),
    )


def _clients() -> list[GaugeMetricFamily]:
    return gauge(
        'downtify_websocket_clients',
        'Open WebSocket connections: browser tabs and apps.',
        state.connections.count(),
    )


def _maintenance() -> Iterator[GaugeMetricFamily]:
    """The Maintenance page's jobs, as its coordinator last saw them."""

    coordinator = coordinator_module.coordinator
    if coordinator is None:
        return
    view = coordinator.view()
    counts: Counter[tuple[str, str]] = Counter()
    done: Counter[str] = Counter()
    total: Counter[str] = Counter()
    seen = set()
    for task in view['tasks']:
        if task.state != 'running':
            continue
        heavy = _matching_kind(task)
        kind = heavy.kind if heavy is not None else task.kind
        seen.add(task.key)
        counts[kind, 'running'] += 1
        done[kind] += int(task.done or 0)
        total[kind] += int(task.total or 0)
    for run in view['running']:
        # Started, its task not seen yet: it holds the turn all the same.
        if run.get('task_key') not in seen:
            counts[str(run['kind']), 'running'] += 1
    for state_name in ('waiting', 'interrupted'):
        for run in view[state_name]:
            counts[str(run['kind']), state_name] += 1

    jobs = GaugeMetricFamily(
        'downtify_maintenance_jobs',
        'Maintenance jobs (library upgrade, Doctor checks, star ratings, '
        'backups ...) by kind and state: running, waiting or interrupted. '
        'A kind without a job is left out.',
        labels=['kind', 'state'],
    )
    for (kind, state_name), count in sorted(counts.items()):
        jobs.add_metric([kind, state_name], count)
    yield jobs
    items_done = GaugeMetricFamily(
        'downtify_maintenance_job_items_done',
        'How far the running maintenance jobs of a kind are.',
        labels=['kind'],
    )
    items = GaugeMetricFamily(
        'downtify_maintenance_job_items',
        'How much the running maintenance jobs of a kind have to do in '
        'all (0: not known).',
        labels=['kind'],
    )
    for kind in sorted(total):
        items_done.add_metric([kind], done[kind])
        items.add_metric([kind], total[kind])
    yield items_done
    yield items
    yield from gauge(
        'downtify_maintenance_paused',
        '1 while the maintenance line is paused by hand, else 0.',
        int(bool(view['paused'])),
    )


def _cookies() -> Iterator[GaugeMetricFamily]:
    store = state.cookies_store
    if store is None:
        return
    health = dict(store.health)
    current = GaugeMetricFamily(
        'downtify_youtube_cookies_state',
        '1 for the state the YouTube cookies are in: unknown (none '
        'uploaded, or not checked yet), valid, signed_out, no_account '
        'or error (the check itself failed).',
        labels=['state'],
    )
    current.add_metric([str(health.get('state') or 'unknown')], 1)
    yield current
    met = timestamp(health.get('bot_check_at'))
    if met is not None:
        yield from gauge(
            'downtify_youtube_bot_check_timestamp_seconds',
            'When YouTube last asked a download to confirm it is not a '
            'bot (Unix time).',
            met,
        )


def _library_scan() -> list[GaugeMetricFamily]:
    scanned = metrics.library_scanned_at()
    if scanned is None:
        return []
    return gauge(
        'downtify_library_last_scan_timestamp_seconds',
        'When the library was last listed from disk (Unix time).',
        scanned,
    )


# ── Kept ────────────────────────────────────────────────────────────────


def _disks() -> Iterator[GaugeMetricFamily]:
    free = GaugeMetricFamily(
        'downtify_disk_free_bytes',
        'Free space on the disk that holds the folder.',
        labels=['folder'],
    )
    size = GaugeMetricFamily(
        'downtify_disk_size_bytes',
        'Size of the disk that holds the folder.',
        labels=['folder'],
    )
    folders = (('downloads', paths.DOWNLOAD_DIR), ('data', paths.DATABASE_DIR))
    for folder, path in folders:
        try:
            usage = shutil.disk_usage(path)
        except OSError:
            continue
        free.add_metric([folder], usage.free)
        size.add_metric([folder], usage.total)
    yield free
    yield size


def _library() -> Iterator[GaugeMetricFamily]:
    """The numbers Home shows, from the last listing the app made."""

    ctx = library_context()
    if peek_cached_track_entries(ctx) is None:
        # Not listed yet: counting it now would walk the whole library.
        return
    summary = library_home_summary(ctx, recent_albums=0)
    yield from gauge(
        'downtify_library_tracks',
        'Songs in the library.',
        summary['track_count'],
    )
    yield from gauge(
        'downtify_library_albums',
        'Albums in the library.',
        summary['album_count'],
    )
    yield from gauge(
        'downtify_library_artists',
        'Artists in the library.',
        summary['artist_count'],
    )
    yield from gauge(
        'downtify_library_size_bytes',
        'Size of the library.',
        summary['size'],
    )


def _watches() -> Iterator[GaugeMetricFamily]:
    db = state.monitor_db
    if db is None:
        return
    counts: Counter[str] = Counter()
    newest: dict[str, float] = {}
    for watch in db.list_playlists():
        if not watch.enabled:
            continue
        counts[watch.kind] += 1
        checked = timestamp(watch.last_checked)
        if checked is not None:
            newest[watch.kind] = max(newest.get(watch.kind, checked), checked)
    watches = GaugeMetricFamily(
        'downtify_watches',
        'Watches that are switched on (Monitor), by kind: playlist, '
        'artist or podcast.',
        labels=['kind'],
    )
    checks = GaugeMetricFamily(
        'downtify_watch_last_check_timestamp_seconds',
        'When a watch of the kind was last checked (Unix time): the '
        'newest check among them.',
        labels=['kind'],
    )
    for kind in sorted(counts):
        watches.add_metric([kind], counts[kind])
        if kind in newest:
            checks.add_metric([kind], newest[kind])
    yield watches
    yield checks


class StateCollector(Collector):
    """The server's state, for every scrape."""

    def __init__(self, spawn: Spawn = _in_background) -> None:
        #: What starts a kept reading; looked up each time one is due.
        self.spawn = spawn
        self._readings: list[Reading] = [
            _uptime,
            _queue,
            _clients,
            _maintenance,
            _cookies,
            _library_scan,
        ]
        # Not on the scrape itself: a folder on a network share that
        # hangs would hold every scrape's thread, one more each time.
        self.add(_disks, keep=DISK_SECONDS)
        self.add(_library, keep=LIBRARY_SECONDS)
        self.add(_watches, keep=WATCHES_SECONDS)

    def add(self, read: Reading, keep: float = 0) -> None:
        """Put one more reading on the page. With *keep*, it is taken
        in the background, at most every *keep* seconds."""

        self._readings.append(
            Kept(read, keep, self._start) if keep > 0 else read
        )

    def _start(self, work: Callable[[], None]) -> None:
        self.spawn(work)

    def collect(self) -> Iterator[GaugeMetricFamily]:
        for read in list(self._readings):
            try:
                families = list(read())
            except Exception:
                logger.opt(exception=True).debug(
                    'Metrics: {} could not be read', _name(read)
                )
                continue
            yield from families


#: The one on the metrics page.
collector = StateCollector()
_registered: list[StateCollector] = []


def register() -> None:
    """Put the server's state on the metrics page. ``build_app`` calls
    it on every build; only the first call does anything."""

    if not _registered:
        metrics.REGISTRY.register(collector)
        _registered.append(collector)
