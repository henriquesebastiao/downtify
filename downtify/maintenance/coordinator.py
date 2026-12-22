"""Heavy library jobs take turns under a memory budget.

The coordinator never runs a job itself. A caller asks for a turn with
``request``; the coordinator calls the caller's ``start`` function when a
slot is free, and otherwise keeps the run in a line. ``tick`` (called every
few seconds from a worker thread) watches the running tasks and the memory,
and starts the next waiting run when it is safe.

Running heavy jobs are found through the same task records the
notifications use, so a job started from its own page still counts.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger

from downtify.integrations import notifications
from downtify.integrations.notifications import (
    Task,
    TaskList,
    failed_kinds,
)
from downtify.maintenance import jobs
from downtify.maintenance.memory import (
    MemoryLevel,
    MemoryReading,
    budget_bytes,
    read_memory,
    slots,
    trim,
)

HISTORY_MAX = 30
#: A started run with no matching task after this long is recorded as done.
GRACE_SECONDS = 30.0
#: Progress samples older than this are dropped.
SAMPLE_WINDOW = 600.0
#: The two samples used for a speed must be at least this far apart.
SAMPLE_MIN_SPAN = 60.0
#: While nothing runs or waits and nobody looks at the page, the sources
#: are read only this often (the memory is read on every tick).
IDLE_SOURCES_SECONDS = 30.0
#: The page counts as watched this long after its last reading.
WATCHED_SECONDS = 15.0
#: Runs a restart stopped are announced this long after startup, once
#: the notifications are set up and jobs that resume by themselves (the
#: Library upgrade) have done so.
INTERRUPTED_NOTICE_SECONDS = 60.0
#: After a restart, the run that was running waits this long before it is
#: started again, so a job that resumes by itself (the Library upgrade)
#: is joined to its run instead of being started a second time. Nothing
#: behind it starts meanwhile.
RESUME_GRACE_SECONDS = 30.0
#: The notification event for what happens in the line of heavy jobs.
EVENT = 'maintenance'


class _Unbuildable(Exception):
    """A run's start could not be made from its saved options (a
    ``CannotRebuild`` or ``KeyError`` from the build, not from the start
    itself)."""


def refusal(exc: BaseException) -> tuple[str, Optional[str]]:
    """Why a start failed, as plain text, and the refusal's code when it
    has one. An ``HTTPException`` (a route's start refusing) gives its
    ``detail``: a sentence, or ``{"code": ..., "message": ...}``, rather
    than its ``str()`` (``400: {'code': ...}``)."""

    detail = getattr(exc, 'detail', None)
    code: Optional[str] = None
    if isinstance(detail, dict):
        code = str(detail.get('code') or '') or None
        text = str(detail.get('message') or detail.get('detail') or code or '')
    elif isinstance(detail, str) and detail:
        text = detail
    else:
        text = str(exc)
    return text[:200], code


class NotReady(Exception):
    """Raised by a ``start`` that cannot begin yet (for example the Doctor
    is busy with another job). The run stays first in line and is tried
    again on a later tick; it is not recorded as failed."""


#: Every kind of heavy job, kind name to ``JobSpec``. A live view of the
#: registry in ``jobs.py``, so kinds registered later show up here too.
HEAVY_KINDS = jobs.specs_view
HeavyKind = jobs.JobSpec

coordinator: Optional['Coordinator'] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _matches(kind: HeavyKind, task: Task) -> bool:
    """Whether *task* is a task of *kind*: its task kind, title prefix
    and, where the kind has one, task key suffix (the Library upgrade's
    scan and run share a title prefix, not a key suffix)."""

    return (
        task.kind == kind.task_kind
        and task.title.startswith(kind.task_title_prefix)
        and task.key.endswith(kind.task_key_suffix)
    )


def _copy(tasks: list[Task]) -> TaskList:
    """A copy of a reading that keeps which sources failed."""

    return TaskList(tasks, failed_kinds(tasks))


def _matching_kind(task: Task) -> Optional[HeavyKind]:
    for kind in HEAVY_KINDS.values():
        if _matches(kind, task):
            return kind
    return None


class _Live:
    """Memory-only facts about a run that was started."""

    def __init__(
        self,
        started_clock: float,
        ignore: set[str],
        seen: Optional[dict[str, str]] = None,
        blind: bool = False,
    ) -> None:
        self.started_clock = started_clock
        #: Tasks that were already running before this run started.
        self.ignore = ignore
        #: Every task there was when this run started, and its state: a
        #: finished task is this run's only if it is new, or its state
        #: changed since (a job that began and ended between two ticks).
        self.seen = dict(seen or {})
        #: Its kind's source failed when it started: ``seen`` lacks that
        #: kind's old tasks, so a finished one is never taken as its own
        #: (it waits for a running task, or the grace period).
        self.blind = blind
        self.task_key: Optional[str] = None


class Coordinator:
    def __init__(
        self,
        sources: Callable[[], list[Task]],
        settings: Callable[[], dict],
        read: Callable[[], MemoryReading] = read_memory,
        clock: Callable[[], float] = time.monotonic,
        emit: Callable[[str, str, str], None] = notifications.emit,
        sustain_seconds: float = 0.0,
        quiet_until: Callable[[], Optional[str]] = lambda: None,
    ) -> None:
        self._sources = sources
        self._settings = settings
        #: When quiet hours end (``HH:MM``), while they hold the runs the
        #: timetable asked for; None otherwise.
        self._quiet_until = quiet_until
        self._read = read
        self._clock = clock
        self._emit = emit
        self._lock = threading.Lock()
        self._path: Optional[Path] = None
        self._level = MemoryLevel(sustain_seconds)
        self._running: list[dict] = []
        self._waiting: list[dict] = []
        self._interrupted: list[dict] = []
        self._history: list[dict] = []
        self._live: dict[str, _Live] = {}
        self._starts: dict[str, Callable[[], Any]] = {}
        self._samples: dict[str, list[tuple[float, int]]] = {}
        self._progress: dict[str, tuple[int, int]] = {}
        self._hold_notified = False
        #: While paused, nothing waiting starts (running jobs go on).
        self._paused = False
        #: How often the pause was set or lifted (for Focus: was it
        #: clicked since?).
        self.pause_changes = 0
        self._last_used: Optional[int] = None
        self._last_budget: Optional[int] = None
        #: What the last tick/refresh read, for the page and for requests
        #: made on the event loop (which must not wait on a source).
        self._tasks: list[Task] = []
        self._reading: Optional[MemoryReading] = None
        self._checked_at: Optional[str] = None
        self._sources_clock: Optional[float] = None
        self._viewed_clock: Optional[float] = None
        self._saw_heavy = False
        #: Run ids a restart stopped, not yet announced, and since when.
        self._to_announce: list[str] = []
        #: Run ids loaded from the saved file: one that cannot be built
        #: again was stopped by the restart.
        self._loaded: set[str] = set()
        self._configured_clock: Optional[float] = None
        #: Counts requests, so "queued after" never ties like times can.
        self._seq = 0
        #: Notifications decided under the lock, sent once it is released.
        self._notes: list[tuple[str, str]] = []
        #: Runs ended before their job began, decided under the lock:
        #: their kind's ``on_drop`` is called once it is released.
        self._drops: list[dict] = []
        #: How the runs since the last :meth:`take_ended` ended.
        self._ended: list[str] = []

    def _notify(self, title: str, text: str) -> None:
        """Send a ``maintenance`` notification; never raises (no lock)."""

        try:
            self._emit(EVENT, title, text)
        except Exception:
            logger.opt(exception=True).debug('maintenance: emit failed')

    def _send_notes(self) -> None:
        """Send the notifications collected under the lock (no lock)."""

        with self._lock:
            notes, self._notes = self._notes, []
        for title, text in notes:
            self._notify(title, text)
        self._send_drops()

    def _send_drops(self) -> None:
        """Call ``on_drop`` for the runs collected under the lock (no
        lock: it may touch the disk). Never raises."""

        with self._lock:
            drops, self._drops = self._drops, []
        for run in drops:
            spec = jobs.get(run['kind'])
            if spec is None or spec.on_drop is None:
                continue
            try:
                spec.on_drop(dict(run.get('options') or {}))
            except Exception:
                logger.opt(exception=True).warning(
                    'maintenance: could not let go of {}', run['kind']
                )

    def touch(self) -> None:
        """The page was just served: read the sources on every tick for a
        while."""

        with self._lock:
            self._viewed_clock = self._clock()

    # -- saving ----------------------------------------------------------

    def configure(self, path: Optional[Path]) -> None:
        with self._lock:
            self._path = Path(path) if path else None
            if self._path is None:
                return
            try:
                data = json.loads(self._path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                data = {}
            if not isinstance(data, dict):
                data = {}
            # The line carries on: the run that was running goes back to
            # the front, the waiting runs keep their order. A run of a
            # kind this Downtify no longer knows cannot start again.
            line: list[dict] = []
            stopped: list[dict] = []
            for key in ('running', 'waiting'):
                for run in self._valid_runs(data.get(key)):
                    if jobs.get(run['kind']) is None:
                        run['state'] = 'interrupted'
                        stopped.append(run)
                        continue
                    if key == 'running':
                        run['resumed'] = True
                        run['started_at'] = None
                    run['state'] = 'waiting'
                    line.append(run)
            self._waiting = line
            self._loaded = {r['run_id'] for r in line}
            self._history = self._valid_runs(data.get('history'))[:HISTORY_MAX]
            # Carry the request counter on; runs saved before it existed
            # get numbers in their order in line.
            self._seq = max(
                (
                    r['seq']
                    for r in line + stopped + self._history
                    if isinstance(r.get('seq'), int)
                ),
                default=0,
            )
            for run in line:
                if not isinstance(run.get('seq'), int):
                    self._seq += 1
                    run['seq'] = self._seq
            # One interrupted run per kind (per slot, see JobSpec.slot):
            # the newest wins (a run just stopped is newer than one
            # already interrupted). An older one lets go of what it kept.
            old: dict[tuple, dict] = {}
            for run in (
                stopped
                + self._valid_runs(data.get('interrupted'))
                + list(self._interrupted)
            ):
                key = (run['kind'], self._slot(run))
                if key in old:
                    self._drops.append(run)
                else:
                    old[key] = run
            self._interrupted = list(old.values())
            self._to_announce = [r['run_id'] for r in stopped]
            self._configured_clock = self._clock()
            self._paused = data.get('paused') is True
            self._save()

    @staticmethod
    def _valid_runs(value: Any) -> list[dict]:
        """The entries of a saved list that can be used: dicts with a
        string ``run_id`` and ``kind``. Anything else is left out. Options
        that are not a dict become empty ones (a kind that needs them then
        cannot be built again, and is shown as stopped)."""

        if not isinstance(value, list):
            return []
        runs = [
            r
            for r in value
            if isinstance(r, dict)
            and isinstance(r.get('run_id'), str)
            and isinstance(r.get('kind'), str)
        ]
        for run in runs:
            if not isinstance(run.get('options'), dict):
                run['options'] = {}
        return runs

    def _save(self) -> None:
        if self._path is None:
            return
        data = {
            'running': self._running,
            'waiting': self._waiting,
            'interrupted': self._interrupted,
            'history': self._history,
            'paused': self._paused,
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix('.tmp')
            tmp.write_text(json.dumps(data, indent=1), encoding='utf-8')
            tmp.replace(self._path)
        except OSError:
            logger.opt(exception=True).debug('maintenance: save failed')

    # -- helpers (lock held) ---------------------------------------------

    def _new_run(self, kind: str, options: Optional[dict]) -> dict:
        self._seq += 1
        run = {
            'run_id': uuid.uuid4().hex[:12],
            'kind': kind,
            'options': dict(options or {}),
            'state': 'waiting',
            'requested_at': _now_iso(),
            'seq': self._seq,
            'started_at': None,
            'finished_at': None,
            'error': None,
        }
        spec = jobs.get(kind)
        if spec is not None and spec.hand_fix:
            run['hand_fix'] = True
        return run

    def _finish(
        self, run: dict, state: str, error: Optional[str] = None
    ) -> None:
        if run in self._running:
            self._running.remove(run)
        self._live.pop(run['run_id'], None)
        self._starts.pop(run['run_id'], None)
        run['state'] = state
        run['finished_at'] = _now_iso()
        run['error'] = error or None
        self._history.insert(0, run)
        del self._history[HISTORY_MAX:]
        self._ended.append(state)
        if state in {'failed', 'stopped'}:
            self._skip_dependents(run, state)

    @staticmethod
    def _title(kind: str) -> str:
        spec = jobs.get(kind)
        return spec.title if spec is not None else kind

    def _resume_pending(self) -> bool:
        """Whether a run that was running before the restart still waits
        and its job may yet resume by itself: then nothing starts."""

        if self._configured_clock is None:
            return False
        if self._clock() - self._configured_clock >= RESUME_GRACE_SECONDS:
            return False
        return any(r.get('resumed') for r in self._waiting)

    def _interrupt(
        self, run: dict, error: Optional[str], restarted: bool
    ) -> bool:
        """Move a run that cannot start again to the interrupted list
        (one row per kind). *restarted*: it came from the saved file and
        never started since: then the "Stopped by a restart" notice names
        it. Returns *restarted*."""

        if run in self._running:
            self._running.remove(run)
        self._live.pop(run['run_id'], None)
        self._starts.pop(run['run_id'], None)
        run['state'] = 'interrupted'
        run['started_at'] = None
        run['error'] = error or None
        self._clear_interrupted(run['kind'], run.get('options'))
        self._interrupted.append(run)
        if restarted:
            self._to_announce.append(run['run_id'])
        return restarted

    @staticmethod
    def _slot(run: dict) -> Any:
        return jobs.slot_of(run['kind'], run.get('options'))

    def _clear_interrupted(self, kind: str, options: Optional[dict]) -> None:
        """Take away the "stopped by a restart" rows a run of *kind* with
        *options* replaces (same kind and slot); each lets go of what it
        kept (``on_drop``, sent once the lock is released)."""

        slot = jobs.slot_of(kind, options)
        keep = []
        for row in self._interrupted:
            if row['kind'] == kind and self._slot(row) == slot:
                self._drops.append(row)
            else:
                keep.append(row)
        self._interrupted = keep

    def _skip_dependents(self, run: dict, state: str) -> None:
        """A step failed or was stopped: the waiting runs asked for after
        it that need it are finished as skipped. A run asked for before
        it is left alone (the user put this step ahead of it)."""

        spec = HEAVY_KINDS.get(run['kind'])
        title = spec.title if spec is not None else run['kind']
        seq = run.get('seq', 0)
        for other in list(self._waiting):
            other_spec = HEAVY_KINDS.get(other['kind'])
            if (
                other_spec is None
                or run['kind'] not in other_spec.after
                or other.get('seq', 0) <= seq
            ):
                continue
            self._waiting.remove(other)
            # The page says the reason in its own language from these;
            # `error` keeps the English text for notifications and old
            # pages.
            other['cause_kind'] = run['kind']
            other['cause_state'] = state
            self._finish(other, 'skipped', f'{title} {state}')
            self._drops.append(other)
            self._notes.append((
                f'Skipped: {other_spec.title}',
                f'It needs {title}, which {state}.',
            ))

    def _ahead_title(self, run: dict) -> Optional[str]:
        """The title of the run just ahead of a waiting *run*: the one
        before it in line, or the running job when it is first."""

        index = self._waiting.index(run)
        if index > 0:
            ahead = self._waiting[index - 1]
        elif self._running:
            ahead = self._running[-1]
        else:
            return None
        spec = HEAVY_KINDS.get(ahead['kind'])
        return spec.title if spec is not None else ahead['kind']

    def _join(
        self,
        run: dict,
        spec: jobs.JobSpec,
        options: Optional[dict],
        start: Optional[Callable[[], Any]],
    ) -> None:
        """A request joins *run*, a waiting run of its unique kind: what
        it asked for is kept with the run's own (``spec.merge``). Someone
        wants it now, so quiet hours no longer hold it."""

        if run.pop('scheduled', None):
            self._save()
        if spec.merge is None or options is None:
            return
        run['options'] = dict(
            spec.merge(dict(run.get('options') or {}), dict(options))
        )
        # A start built from the old options (kept by a "not ready") is
        # made again at its turn.
        if start is None:
            self._starts.pop(run['run_id'], None)
        self._save()

    def _waiting_answer(self, run: dict) -> dict:
        return {
            'run_id': run['run_id'],
            'state': 'waiting',
            'position': self._waiting.index(run) + 1,
            'result': None,
            'ahead_title': self._ahead_title(run),
        }

    def _mark_started(self, run: dict, tasks: list[Task]) -> None:
        run['state'] = 'running'
        run['started_at'] = _now_iso()
        self._running.append(run)
        # It began after the restart: from now on it is not a run the
        # restart stopped.
        self._loaded.discard(run['run_id'])
        ignore = {t.key for t in tasks if t.state == 'running'}
        seen = {t.key: t.state for t in tasks}
        spec = jobs.get(run['kind'])
        blind = spec is not None and spec.task_kind in failed_kinds(tasks)
        self._live[run['run_id']] = _Live(self._clock(), ignore, seen, blind)

    def _heavy_running(self, tasks: list[Task]) -> int:
        """Running heavy tasks, plus started runs whose task isn't there
        yet. A run and its own task are one slot."""

        heavy = {
            t.key: t
            for t in tasks
            if t.state == 'running' and _matching_kind(t) is not None
        }
        keys = set(heavy)
        claimed = {
            live.task_key
            for live in self._live.values()
            if live.task_key in keys
        }
        # A run not yet joined to a task may be one of the unclaimed
        # tasks, but only one of its own kind that it did not see running
        # when it started. Otherwise it takes a slot of its own.
        free = keys - claimed
        extra = 0
        for run in self._running:
            live = self._live[run['run_id']]
            if live.task_key is not None:
                continue
            kind = HEAVY_KINDS[run['kind']]
            match = next(
                (
                    k
                    for k in sorted(free)
                    if k not in live.ignore and _matches(kind, heavy[k])
                ),
                None,
            )
            if match is None:
                extra += 1
            else:
                free.discard(match)
                claimed.add(match)
        return len(claimed) + len(free) + extra

    def _free_slot(self, tasks: list[Task], level: str) -> bool:
        used, budget = self._last_used, self._last_budget
        return self._heavy_running(tasks) < slots(level, used, budget)

    # -- building a start (no lock) --------------------------------------

    @staticmethod
    def _build(kind: str, options: dict) -> Callable[[], Any]:
        """Make the start of a run from the registry. A kind that starts
        on the event loop is sent there when called from a thread.

        Never called with the lock held: a spec's build may do I/O."""

        spec = jobs.get(kind)
        if spec is None:
            raise jobs.CannotRebuild(f'Unknown job: {kind}')
        start = spec.build(dict(options or {}))
        if spec.on_loop:
            # The gate imports this module, so it is imported here.
            from downtify.maintenance import gate  # noqa: PLC0415

            start = gate._on_loop(start)
        return start

    # -- requests --------------------------------------------------------

    def request(
        self,
        kind: str,
        start: Optional[Callable[[], Any]] = None,
        *,
        options: Optional[dict] = None,
        use_cache: bool = False,
        scheduled: bool = False,
    ) -> dict:
        """Ask for a turn for *kind*.

        *start*: what starts the job. When None it is made from the
        registry (``build``) only when the run actually starts.

        *use_cache*: decide from what the last :meth:`refresh` or
        :meth:`tick` read, without calling a source or the memory reader
        (for the event loop, where a slow source would freeze the app).

        *scheduled*: a run the timetable asks for. It only goes to the end
        of the line, never starts here, and is not added when a run of
        that kind already waits or runs.

        Hand-fix kinds go in front of the line, after the hand fixes
        already there."""

        spec = jobs.get(kind)
        if spec is None:
            raise ValueError(f'unknown heavy job: {kind}')
        if use_cache:
            # Never a source or the reader. With no reading yet (the first
            # refresh has not finished), decide as if memory is unreadable
            # and nothing else runs: normal level, one slot, and this
            # coordinator's own running jobs.
            with self._lock:
                tasks = _copy(self._tasks)
                reading = self._reading or MemoryReading(
                    None, None, None, 'unknown'
                )
        else:
            tasks = self._sources()
            reading = self._read()
        with self._lock:
            if scheduled:
                for run in self._running:
                    if run['kind'] == kind:
                        return {
                            'run_id': run['run_id'],
                            'state': 'running',
                            'position': None,
                            'result': None,
                        }
            if scheduled or spec.unique:
                for run in self._waiting:
                    if run['kind'] == kind:
                        if not scheduled:
                            self._join(run, spec, options, start)
                        return self._waiting_answer(run)
            # Starting again replaces the "stopped by a restart" row.
            self._clear_interrupted(kind, options)
            self._measure(reading)
            self._level.update(
                self._last_used, self._last_budget, self._clock()
            )
            run = self._new_run(kind, options)
            if scheduled:
                run['scheduled'] = True
            if (
                not scheduled
                and not self._paused
                and not self._waiting
                and self._free_slot(tasks, self._level.level)
            ):
                self._mark_started(run, tasks)
                self._save()
                immediate = True
            else:
                if spec.hand_fix and not scheduled:
                    index = 0
                    while index < len(self._waiting) and self._waiting[
                        index
                    ].get('hand_fix'):
                        index += 1
                    self._waiting.insert(index, run)
                else:
                    self._waiting.append(run)
                if start is not None:
                    self._starts[run['run_id']] = start
                self._save()
                immediate = False
                answer = self._waiting_answer(run)
        # The interrupted rows this run replaced let go of what they kept.
        self._send_drops()
        if not immediate:
            if not scheduled:
                self._notify(
                    f'Waiting its turn: {spec.title}',
                    f'Number {answer["position"]} in line. It starts by '
                    'itself when other heavy jobs finish and memory '
                    'allows.',
                )
            return answer
        try:
            if start is None:
                start = self._build(kind, run['options'])
            result = start()
        except NotReady:
            # Not able to begin after all (a Doctor job began meanwhile):
            # first in line, like a start that was not ready on a tick.
            with self._lock:
                if run in self._running:
                    self._running.remove(run)
                self._live.pop(run['run_id'], None)
                run['state'] = 'waiting'
                run['started_at'] = None
                self._waiting.insert(0, run)
                self._starts[run['run_id']] = start
                self._save()
                answer = self._waiting_answer(run)
            return answer
        except BaseException:
            with self._lock:
                if run in self._running:
                    self._running.remove(run)
                self._live.pop(run['run_id'], None)
                self._drops.append(run)
                self._save()
            self._send_drops()
            raise
        return {
            'run_id': run['run_id'],
            'state': 'running',
            'position': None,
            'result': result,
        }

    def remove(self, run_id: str) -> bool:
        found = False
        with self._lock:
            for group in (self._waiting, self._interrupted):
                for run in group:
                    if run['run_id'] == run_id:
                        group.remove(run)
                        self._starts.pop(run_id, None)
                        self._drops.append(run)
                        self._save()
                        found = True
                        break
                if found:
                    break
        self._send_drops()
        return found

    def move(self, run_id: str, position: int) -> bool:
        """Put a waiting run at *position* (1 is first; clamped to the
        line). False when the run is not waiting."""

        with self._lock:
            for run in self._waiting:
                if run['run_id'] == run_id:
                    self._waiting.remove(run)
                    index = max(0, min(int(position) - 1, len(self._waiting)))
                    self._waiting.insert(index, run)
                    self._save()
                    return True
        return False

    def set_paused(self, paused: bool) -> None:
        """Pause or resume the line. Pausing starts nothing new; a job
        that already runs is left alone. The next tick starts the front
        run after a resume."""

        with self._lock:
            self._paused = bool(paused)
            self.pause_changes += 1
            self._save()

    # -- for Focus (downtify/maintenance/focus.py) ------------------------

    @property
    def paused(self) -> bool:
        """Whether the line is paused by hand."""

        return self._paused

    def _heavy_tasks(self) -> list[Task]:
        """The heavy tasks running at the last reading (lock held)."""

        return [
            t
            for t in self._tasks
            if t.state == 'running' and _matching_kind(t) is not None
        ]

    def working(self) -> bool:
        """Whether a job runs (or holds the turn, paused)."""

        with self._lock:
            return bool(self._running or self._heavy_tasks())

    def idle(self) -> bool:
        """Whether nothing waits and nothing runs. Not before the first
        reading, nor while a job from before a restart has yet to show up
        (it still waits then)."""

        with self._lock:
            return self._checked_at is not None and not (
                self._waiting or self._running or self._heavy_tasks()
            )

    def paused_job(self) -> Optional[str]:
        """The title of the job that holds the turn while it is paused by
        hand; None while any job works."""

        with self._lock:
            tasks = self._heavy_tasks()
            if not tasks or any(t.step_key != 'paused' for t in tasks):
                return None
            keys = {t.key for t in tasks}
            if any(
                self._live[run['run_id']].task_key not in keys
                for run in self._running
            ):
                return None  # started, its task not seen yet
            kind = _matching_kind(tasks[0])
            return kind.title if kind is not None else tasks[0].title

    def take_ended(self) -> list[str]:
        """The states (``done``, ``failed``, ``stopped``, ``skipped``) of
        the runs that ended since the last call. A run a restart
        interrupted has not ended."""

        with self._lock:
            ended, self._ended = self._ended, []
            return ended

    def memory_now(self) -> dict[str, Any]:
        """What the last tick read and decided: ``level``, ``used`` and
        ``budget`` (bytes or None), and the ``limit`` and ``machine``
        sizes. No source or reader is called."""

        with self._lock:
            reading = self._reading
            return {
                'level': self._level.level,
                'used': self._last_used,
                'budget': self._last_budget,
                'limit': reading.limit if reading else None,
                'machine': reading.machine if reading else None,
            }

    def running_kinds(self) -> list[str]:
        """The heavy job kinds running now, as the last tick saw them:
        the queue's own runs and heavy jobs started from their page."""

        with self._lock:
            kinds = {run['kind'] for run in self._running}
            for task in self._tasks:
                if task.state != 'running':
                    continue
                kind = _matching_kind(task)
                if kind is not None:
                    kinds.add(kind.kind)
        return sorted(kinds)

    def _measure(self, reading: MemoryReading) -> None:
        setting = self._settings().get('memory_budget_gb') or 0
        try:
            setting = float(setting)
        except (TypeError, ValueError):
            setting = 0
        self._last_used = reading.used
        self._last_budget = budget_bytes(setting, reading)

    # -- the loop --------------------------------------------------------

    def refresh(self, sources: bool = True) -> list[Task]:
        """Read the sources and the memory now and keep them (worker
        thread: either may be slow). With *sources* false only the memory
        is read and the last task list is kept."""

        tasks = self._sources() if sources else None
        reading = self._read()
        with self._lock:
            if tasks is not None:
                self._tasks = _copy(tasks)
                self._sources_clock = self._clock()
                self._saw_heavy = any(
                    t.state == 'running' and _matching_kind(t) is not None
                    for t in tasks
                )
            else:
                tasks = _copy(self._tasks)
            self._reading = reading
            self._checked_at = _now_iso()
        return tasks

    def _sources_due(self) -> bool:
        """Whether this tick reads the sources. They can be slow (the
        Upgrade counts rows), so an idle, unwatched Downtify reads them
        only now and then."""

        with self._lock:
            now = self._clock()
            if self._running or self._waiting or self._saw_heavy:
                return True
            viewed = self._viewed_clock
            if viewed is not None and now - viewed < WATCHED_SECONDS:
                return True
            last = self._sources_clock
            return last is None or now - last >= IDLE_SOURCES_SECONDS

    def tick(self) -> None:
        tasks = self.refresh(sources=self._sources_due())
        by_key = {t.key: t for t in tasks}
        ended = 0
        with self._lock:
            now = self._clock()
            self._record_samples(tasks, now)
            ended = self._reconcile(tasks, by_key, now)
        self._send_notes()
        if ended:
            trim()  # can block: never under the lock
        if ended:
            # Memory was just given back: read it again for the level.
            reading = self._read()
            with self._lock:
                self._reading = reading
        else:
            with self._lock:
                reading = self._reading
        message: Optional[tuple[str, str, str]] = None
        with self._lock:
            now = self._clock()
            self._measure(reading)
            level = self._level.update(self._last_used, self._last_budget, now)
            if level != 'hold':
                self._hold_notified = False
            elif self._waiting and not self._hold_notified:
                self._hold_notified = True
                message = (
                    'memory',
                    'Memory is high',
                    'Heavy jobs are waiting until memory use drops.',
                )
        if message:
            try:
                self._emit(*message)
            except Exception:
                logger.opt(exception=True).debug('maintenance: emit failed')
        self._announce_interrupted()
        self._start_waiting(tasks, level)

    def _announce_interrupted(self) -> None:
        """Once, a while after startup: the runs the restart stopped that
        are still stopped (not resumed by themselves, not started again)."""

        with self._lock:
            if not self._to_announce or self._configured_clock is None:
                return
            if self._clock() - self._configured_clock < (
                INTERRUPTED_NOTICE_SECONDS
            ):
                return
            ids = set(self._to_announce)
            self._to_announce = []
            titles = [
                HEAVY_KINDS[r['kind']].title
                if r['kind'] in HEAVY_KINDS
                else r['kind']
                for r in self._interrupted
                if r['run_id'] in ids
            ]
        if titles:
            self._notify(
                'Stopped by a restart: ' + ', '.join(titles),
                'Start them again from the Maintenance page.',
            )

    def _record_samples(self, tasks: list[Task], now: float) -> None:
        live = set()
        for task in tasks:
            if task.state != 'running' or _matching_kind(task) is None:
                continue
            live.add(task.key)
            samples = self._samples.setdefault(task.key, [])
            samples.append((now, task.done))
            self._progress[task.key] = (task.done, task.total)
            cut = now - SAMPLE_WINDOW
            while len(samples) > 2 and samples[1][0] < cut:
                samples.pop(0)
        for key in list(self._samples):
            if key not in live:
                del self._samples[key]
                self._progress.pop(key, None)

    def _reconcile(
        self, tasks: list[Task], by_key: dict[str, Task], now: float
    ) -> int:
        ended = 0
        self._drop_resumed(tasks)
        claimed = {
            live.task_key for live in self._live.values() if live.task_key
        }
        for run in list(self._running):
            live = self._live[run['run_id']]
            kind = HEAVY_KINDS[run['kind']]
            if live.task_key is None:
                task = self._task_of(live, kind, tasks, claimed)
                if task is not None:
                    live.task_key = task.key
                    claimed.add(task.key)
            if live.task_key is not None:
                task = by_key.get(live.task_key)
                if task is None or task.state == 'running':
                    if task is None:
                        self._finish(run, 'done')
                        ended += 1
                    continue
                state = (
                    task.state
                    if task.state in {'done', 'stopped', 'failed'}
                    else 'done'
                )
                self._finish(
                    run, state, task.error if state == 'failed' else None
                )
                ended += 1
            elif now - live.started_clock >= GRACE_SECONDS:
                self._finish(run, 'done')
                ended += 1
        adopted = self._adopt_resumed(tasks, claimed)
        if ended or adopted:
            self._save()
        return ended

    @staticmethod
    def _task_of(
        live: _Live, kind: HeavyKind, tasks: list[Task], claimed: set
    ) -> Optional[Task]:
        """The task of a started run not yet joined to one: a running task
        of its kind it did not see running when it started; else a
        finished one that appeared (or changed state) since it started,
        for a job that began and ended between two ticks."""

        free = [
            t
            for t in tasks
            if t.key not in live.ignore
            and t.key not in claimed
            and _matches(kind, t)
        ]
        for task in free:
            if task.state == 'running':
                return task
        if live.blind:
            return None
        for task in free:
            if live.seen.get(task.key) != task.state:
                return task
        return None

    def _adopt_resumed(self, tasks: list[Task], claimed: set) -> bool:
        """A heavy task that runs without a run of its own (the Library
        upgrade resumes itself after a restart) is the turn of a waiting
        run of its kind: that run is marked started and joined to the
        task, so it is not started a second time later. A resumed run is
        preferred, then the one nearest the front."""

        adopted = False
        for task in tasks:
            if task.state != 'running' or task.key in claimed:
                continue
            if _matching_kind(task) is None:
                continue
            matches = [
                r
                for r in self._waiting
                if r['kind'] in HEAVY_KINDS
                and _matches(HEAVY_KINDS[r['kind']], task)
            ]
            if not matches:
                continue
            run = next((r for r in matches if r.get('resumed')), matches[0])
            self._waiting.remove(run)
            self._starts.pop(run['run_id'], None)
            self._mark_started(run, tasks)
            self._live[run['run_id']].task_key = task.key
            claimed.add(task.key)
            adopted = True
        return adopted

    def _drop_resumed(self, tasks: list[Task]) -> None:
        """A job that came back by itself after a restart (the Library
        upgrade does) is running: it is no longer "stopped by a restart"."""

        keep = []
        for run in self._interrupted:
            kind = HEAVY_KINDS.get(run['kind'])
            if kind is not None and any(
                t.state == 'running' and _matches(kind, t) for t in tasks
            ):
                continue
            keep.append(run)
        if len(keep) != len(self._interrupted):
            self._interrupted = keep
            self._save()

    def _start_waiting(self, tasks: list[Task], level: str) -> None:
        #: Runs whose start was not ready: they keep their place in line
        #: and the runs behind them get their turn.
        skipped: set[str] = set()
        quiet = self._quiet_until() is not None
        while True:
            with self._lock:
                if self._paused or self._resume_pending():
                    return
                run = next(
                    (
                        r
                        for r in self._waiting
                        if r['run_id'] not in skipped
                        and not (quiet and r.get('scheduled'))
                    ),
                    None,
                )
                if run is None or not self._free_slot(tasks, level):
                    return
                index = self._waiting.index(run)
                self._waiting.remove(run)
                start = self._starts.pop(run['run_id'], None)
                loaded = run['run_id'] in self._loaded
                self._mark_started(run, tasks)
                self._save()
            try:
                if start is None:
                    # Queued without a start: made from the registry now.
                    try:
                        start = self._build(run['kind'], run['options'])
                    except (jobs.CannotRebuild, KeyError) as exc:
                        raise _Unbuildable(str(exc)) from exc
                start()
            except NotReady:
                with self._lock:
                    if run in self._running:
                        self._running.remove(run)
                    self._live.pop(run['run_id'], None)
                    run['state'] = 'waiting'
                    run['started_at'] = None
                    self._waiting.insert(index, run)
                    self._starts[run['run_id']] = start
                    self._save()
                skipped.add(run['run_id'])
            except _Unbuildable as exc:
                # It cannot be made again from its saved options: it is
                # stopped, not failed, and the next run goes.
                logger.opt(exception=True).debug('maintenance: cannot build')
                with self._lock:
                    restarted = self._interrupt(run, str(exc)[:200], loaded)
                    self._drops.append(run)
                    self._save()
                self._send_drops()
                if not restarted:
                    self._notify(
                        f'Could not start: {self._title(run["kind"])}',
                        'It cannot be started again from its saved '
                        'options. Start it again from the Maintenance '
                        'page.',
                    )
            except Exception as exc:
                logger.opt(exception=True).debug('maintenance: start failed')
                text, code = refusal(exc)
                with self._lock:
                    self._finish(run, 'failed', text)
                    if code:
                        # The page says it in the reader's language.
                        run['error_code'] = code
                    self._drops.append(run)
                    self._save()
                self._notify(
                    f'Could not start: {HEAVY_KINDS[run["kind"]].title}',
                    f'It waited its turn, then failed to start: '
                    f'{text or type(exc).__name__}',
                )
                self._send_notes()

    # -- reading ---------------------------------------------------------

    def view(self) -> dict:
        quiet_until = self._quiet_until()
        with self._lock:
            running = []
            for run in self._running:
                info = dict(run)
                key = self._live[run['run_id']].task_key
                info['task_key'] = key
                done, total = self._progress.get(key or '', (0, 0))
                info['progress'] = {'done': done, 'total': total}
                info['eta_seconds'] = (
                    self._eta(key, done, total) if key else None
                )
                running.append(info)
            waiting = [
                {**run, 'position': i + 1}
                for i, run in enumerate(self._waiting)
            ]
            return {
                'checked_at': self._checked_at,
                'tasks': list(self._tasks),
                'reading': self._reading,
                'level': self._level.level,
                'paused': self._paused,
                'held': self._level.level == 'hold' and bool(self._waiting),
                #: Quiet hours hold a waiting run until then, else None.
                'quiet_until': quiet_until
                if any(r.get('scheduled') for r in self._waiting)
                else None,
                'used': self._last_used,
                'budget': self._last_budget,
                'slots': slots(
                    self._level.level, self._last_used, self._last_budget
                ),
                'running': running,
                'waiting': waiting,
                'interrupted': [dict(r) for r in self._interrupted],
                'history': [dict(r) for r in self._history],
                'kinds': {
                    k: {
                        'title': v.title,
                        'screen': v.screen,
                        'section': v.section,
                    }
                    for k, v in HEAVY_KINDS.items()
                },
            }

    def _eta(self, task_key: str, done: int, total: int) -> Optional[int]:
        samples = self._samples.get(task_key) or []
        if len(samples) < 2 or total <= 0:
            return None
        newest = samples[-1][0]
        recent = [s for s in samples if s[0] >= newest - SAMPLE_WINDOW]
        if len(recent) < 2:
            return None
        (t0, d0), (t1, d1) = recent[0], recent[-1]
        if t1 - t0 < SAMPLE_MIN_SPAN or d1 <= d0:
            return None
        speed = (d1 - d0) / (t1 - t0)
        return max(0, round((total - done) / speed))

    def eta_seconds(
        self, task_key: str, done: int, total: int
    ) -> Optional[int]:
        with self._lock:
            return self._eta(task_key, done, total)
