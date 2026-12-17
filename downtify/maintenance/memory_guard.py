"""Downloads and watch checks follow the memory, and Downtify learns how
much memory each kind of work takes.

The coordinator (:mod:`downtify.maintenance.coordinator`) already reads
the memory every few seconds and turns it into a level, with a short
wait before a level counts so a passing spike is not taken for a climb
(:class:`downtify.maintenance.memory.MemoryLevel`). Only the heavy
library jobs used to follow it. :func:`tick` now hands the same level to
the download queue (:meth:`QueuePause.set_memory`):

- ``careful``: at most half the Parallel downloads run at once, and one
  watch check at a time instead of two;
- ``hold``: nothing new starts (downloads, watch checks, the hourly file
  check); what runs goes on and finishes.

Both lift by themselves as memory comes back down. Nothing is cancelled.

:class:`UsageStats` keeps what each kind of work used: Downtify's whole
memory (the container's, programs it starts included) while idle, while
downloading, with every slot busy, during watch checks and during each
heavy job, per run. The Maintenance page shows the average, the usual
peak and the highest, so it's clear how much memory to give Downtify.

When the level reaches ``hold`` the ``memory`` notification says what
was running and how much memory to give Downtify instead, once a day
for the same kind of work.
"""

from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger

GB = 1024**3

FILE_NAME = 'memory_usage.json'

#: Runs kept per kind of work.
RUNS_KEPT = 20
#: A run seen in fewer readings than this is too short to count.
MIN_SAMPLES = 2
#: The same advice is sent at most this often for the same work.
NOTICE_SECONDS = 24 * 3600

IDLE = 'idle'
DOWNLOADS = 'downloads'
DOWNLOADS_FULL = 'downloads_full'
WATCH_CHECKS = 'watch_checks'
JOB_PREFIX = 'job:'

#: The level marks a recommendation aims under: the usual highest use
#: should stay below ``careful`` (70% of the budget), and with a
#: container limit the automatic budget is 85% of it.
_CAREFUL_SHARE = 0.70
_AUTO_SHARE_OF_LIMIT = 0.85
#: A recommendation above this share of the machine's memory can't be
#: met by a bigger limit alone.
_MACHINE_SHARE = 0.9


@dataclass
class Activity:
    """What was running at one reading."""

    downloads: int = 0
    slots: int = 0
    checks: int = 0
    jobs: list[str] = field(default_factory=list)

    def labels(self) -> set[str]:
        labels: set[str] = set()
        if self.downloads > 0:
            labels.add(DOWNLOADS)
            if self.slots and self.downloads >= self.slots:
                labels.add(DOWNLOADS_FULL)
        if self.checks > 0:
            labels.add(WATCH_CHECKS)
        labels.update(JOB_PREFIX + kind for kind in self.jobs)
        return labels or {IDLE}


def careful_cap(slots: int) -> int:
    """Downloads allowed at once while memory is ``careful``."""

    return max(1, slots // 2)


def limit_for(peak: int) -> int:
    """A container memory limit, in whole GB, that keeps *peak* below
    ``careful`` with the automatic budget."""

    return max(
        1, math.ceil(peak / (_CAREFUL_SHARE * _AUTO_SHARE_OF_LIMIT) / GB)
    )


def budget_for(peak: int) -> int:
    """A Memory budget, in whole GB, that keeps *peak* below
    ``careful``."""

    return max(1, math.ceil(peak / _CAREFUL_SHARE / GB))


def gb_text(size: Optional[int]) -> str:
    if size is None:
        return '?'
    if size >= GB:
        return f'{size / GB:.1f} GB'
    return f'{size / 1024**2:.0f} MB'


class UsageStats:
    """Memory per kind of work, as runs: a run of a kind lasts while it
    is seen at every reading, and keeps its highest and its average use.
    Saved to a small JSON file next to the databases; safe from any
    thread."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._path: Optional[Path] = None
        #: Finished runs per kind, oldest first.
        self._runs: dict[str, list[dict[str, Any]]] = {}
        #: The run of each kind going on now.
        self._open: dict[str, dict[str, Any]] = {}
        #: When each piece of advice was last sent (wall clock).
        self._notices: dict[str, float] = {}

    # -- saved file ------------------------------------------------------

    def configure(self, path: Path) -> None:
        """Load what was saved at *path* (a missing or broken file just
        starts empty) and save there from now on."""

        with self._lock:
            self._path = path
            try:
                raw = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                return
            if not isinstance(raw, dict):
                return
            runs = raw.get('runs')
            if isinstance(runs, dict):
                for key, rows in runs.items():
                    if isinstance(key, str) and isinstance(rows, list):
                        kept = [r for r in rows if _valid_run(r)]
                        if kept:
                            self._runs[key] = kept[-RUNS_KEPT:]
            notices = raw.get('notices')
            if isinstance(notices, dict):
                self._notices = {
                    str(k): float(v)
                    for k, v in notices.items()
                    if isinstance(v, (int, float))
                }

    def save(self) -> None:
        """Write the file (never raises)."""

        with self._lock:
            path = self._path
            data = {'runs': self._runs, 'notices': self._notices}
            text = json.dumps(data, separators=(',', ':'))
        if path is None:
            return
        try:
            tmp = path.with_suffix(path.suffix + '.tmp')
            tmp.write_text(text, encoding='utf-8')
            tmp.replace(path)
        except OSError:
            logger.opt(exception=True).debug('memory usage: could not save')

    # -- readings --------------------------------------------------------

    def sample(self, used: Optional[int], labels: set[str]) -> bool:
        """Add one reading for the kinds of work in *labels*. Whether a
        run ended (and so whether to save)."""

        if used is None:
            return False
        ended = False
        now = self._clock()
        with self._lock:
            for label in labels:
                run = self._open.get(label)
                if run is None:
                    self._open[label] = {
                        'peak': used,
                        'total': used,
                        'samples': 1,
                        'started': now,
                    }
                else:
                    run['peak'] = max(run['peak'], used)
                    run['total'] += used
                    run['samples'] += 1
            for label in list(self._open):
                if label in labels:
                    continue
                run = self._open.pop(label)
                if run['samples'] < MIN_SAMPLES:
                    continue
                rows = self._runs.setdefault(label, [])
                rows.append({
                    'peak': run['peak'],
                    'mean': run['total'] // run['samples'],
                    'seconds': round(now - run['started']),
                    'ended_at': now,
                })
                del rows[:-RUNS_KEPT]
                ended = True
        return ended

    def highest(self) -> Optional[int]:
        """The highest use seen in any kept run, or the run going on."""

        with self._lock:
            peaks = [r['peak'] for rows in self._runs.values() for r in rows]
            peaks += [r['peak'] for r in self._open.values()]
        return max(peaks) if peaks else None

    def summary(self) -> list[dict[str, Any]]:
        """One row per kind of work seen: ``key``, ``runs``, ``average``
        (of the runs' averages), ``peak`` (their usual highest),
        ``highest``, ``running`` and the ``now`` peak of a run going on.
        Idle first, then downloads, watch checks and the jobs."""

        with self._lock:
            keys = set(self._runs) | set(self._open)
            rows = []
            for key in keys:
                runs = self._runs.get(key, [])
                live = self._open.get(key)
                peaks = [r['peak'] for r in runs]
                rows.append({
                    'key': key,
                    'runs': len(runs),
                    'average': (
                        sum(r['mean'] for r in runs) // len(runs)
                        if runs
                        else None
                    ),
                    'peak': sum(peaks) // len(peaks) if peaks else None,
                    'highest': max(peaks + ([live['peak']] if live else [])),
                    'running': live is not None,
                    'now': live['peak'] if live else None,
                })
        order = {IDLE: 0, DOWNLOADS: 1, DOWNLOADS_FULL: 2, WATCH_CHECKS: 3}
        rows.sort(key=lambda r: (order.get(r['key'], 4), r['key']))
        return rows

    def idle_average(self) -> Optional[int]:
        with self._lock:
            runs = self._runs.get(IDLE) or []
            if not runs:
                return None
            return sum(r['mean'] for r in runs) // len(runs)

    # -- advice ----------------------------------------------------------

    def notice_due(self, key: str) -> bool:
        """Whether advice *key* may be sent now; if so it counts as sent."""

        now = self._clock()
        with self._lock:
            last = self._notices.get(key)
            if last is not None and now - last < NOTICE_SECONDS:
                return False
            self._notices[key] = now
            return True


def _valid_run(row: object) -> bool:
    return (
        isinstance(row, dict)
        and isinstance(row.get('peak'), int)
        and isinstance(row.get('mean'), int)
    )


def advice(
    memory: dict[str, Any],
    highest: Optional[int],
    *,
    manual_budget: bool,
    slots: int,
) -> str:
    """What to do about memory that reached ``hold``: how much memory to
    give Downtify, worked out from the highest use seen."""

    used = memory.get('used') or 0
    peak = max(used, highest or 0)
    limit = memory.get('limit')
    machine = memory.get('machine')
    budget = memory.get('budget')
    if manual_budget:
        target = budget_for(peak)
        text = (
            f'Raise Memory budget on the Maintenance page from '
            f'{gb_text(budget)} to {target} GB.'
        )
        need = target * GB
    elif limit:
        target = limit_for(peak)
        more = max(1, target - math.floor(limit / GB))
        text = (
            f"Raise the container's memory limit from {gb_text(limit)} "
            f'to {target} GB (about {more} GB more).'
        )
        need = target * GB
    else:
        target = limit_for(peak)
        text = (
            'Downtify has no container memory limit, so it keeps under '
            f"half of this computer's memory ({gb_text(machine)}). Give "
            f'its container a memory limit of {target} GB, or set Memory '
            f'budget on the Maintenance page to {budget_for(peak)} GB.'
        )
        need = target * GB
    if machine and need > machine * _MACHINE_SHARE:
        text += (
            f' This computer has {gb_text(machine)} in all, so lower '
            f'Parallel downloads (now {slots}) instead.'
        )
    return text


class MemoryGuard:
    """Turns the coordinator's level into the queue's memory switch,
    feeds :class:`UsageStats`, and sends the advice on ``hold``."""

    def __init__(
        self,
        stats: UsageStats,
        emit: Callable[[str, str, str], None],
    ) -> None:
        self.stats = stats
        self._emit = emit
        self._level = 'normal'

    def step(
        self,
        memory: dict[str, Any],
        activity: Activity,
        *,
        titles: dict[str, str],
        manual_budget: bool,
    ) -> tuple[str, int, bool]:
        """One reading: the queue's ``(level, cap)`` and whether the
        stats should be saved. Sends the advice when ``hold`` begins."""

        level = memory.get('level') or 'normal'
        labels = activity.labels()
        changed = self.stats.sample(memory.get('used'), labels)
        began_hold = level == 'hold' and self._level != 'hold'
        self._level = level
        if began_hold:
            changed = (
                self._advise(memory, activity, labels, titles, manual_budget)
                or changed
            )
        cap = careful_cap(activity.slots) if level == 'careful' else 0
        return level, cap, changed

    def _advise(
        self,
        memory: dict[str, Any],
        activity: Activity,
        labels: set[str],
        titles: dict[str, str],
        manual_budget: bool,
    ) -> bool:
        key = ','.join(sorted(labels))
        work = describe(activity, titles)
        logger.warning(
            'Memory nearly full ({} of {}) while {}: new downloads and '
            'checks wait until it drops',
            gb_text(memory.get('used')),
            gb_text(memory.get('budget')),
            work,
        )
        if not self.stats.notice_due(key):
            return False
        text = (
            f'Downtify used {gb_text(memory.get("used"))} of the '
            f'{gb_text(memory.get("budget"))} it keeps under, while {work}. '
            'New downloads and checks wait until it drops; nothing was '
            'stopped. '
            + advice(
                memory,
                self.stats.highest(),
                manual_budget=manual_budget,
                slots=activity.slots,
            )
        )
        try:
            self._emit('memory', 'Memory nearly full', text)
        except Exception:
            logger.opt(exception=True).debug('memory guard: emit failed')
        return True


def describe(activity: Activity, titles: dict[str, str]) -> str:
    """``downloading (all 6 slots busy) and running Doctor``."""

    parts = []
    if activity.downloads:
        if activity.slots and activity.downloads >= activity.slots:
            parts.append(f'downloading (all {activity.slots} slots busy)')
        else:
            parts.append(f'downloading ({activity.downloads} at once)')
    if activity.checks:
        parts.append(
            'checking a watch'
            if activity.checks == 1
            else f'checking {activity.checks} watches'
        )
    for kind in activity.jobs:
        parts.append(f'running {titles.get(kind, kind)}')
    if not parts:
        return 'nothing else was running'
    if len(parts) == 1:
        return parts[0]
    return ', '.join(parts[:-1]) + ' and ' + parts[-1]


stats = UsageStats()
guard: Optional[MemoryGuard] = None
