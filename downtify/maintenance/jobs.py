"""The kinds of heavy library job the maintenance line knows about.

Each kind is described once by a ``JobSpec``. The route modules register
how to start their kind (``build``); the coordinator only looks kinds up
here. This module must not import the coordinator (the coordinator
imports it).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Callable, Optional


class CannotRebuild(Exception):
    """Raised by a ``build`` that cannot make a start from the saved
    options (for example an uploaded file that is gone)."""


def _cannot_rebuild(options: dict) -> Callable[[], Any]:
    raise CannotRebuild('This job cannot be started from saved options yet')


@dataclass(frozen=True)
class JobSpec:
    kind: str
    title: str
    #: The Vue route name that shows this job.
    screen: str
    #: ``Task.kind`` and the start of ``Task.title`` of its task record.
    task_kind: str
    task_title_prefix: str
    #: Makes the ``start`` function for a run from its saved options.
    build: Callable[[dict], Callable[[], Any]] = _cannot_rebuild
    #: Whether the start function must run on the server's event loop (it
    #: creates asyncio tasks). Otherwise it may block and runs in a worker
    #: thread.
    on_loop: bool = True
    #: Kinds this one depends on.
    after: tuple[str, ...] = ()
    #: A short fix a person made to one song (Replace audio, one merge):
    #: it goes to the front of the queue instead of running alongside
    #: another job.
    hand_fix: bool = False
    #: Only one waiting run of this kind at a time.
    unique: bool = True
    #: Called with a run's options when the run ends without its job
    #: having started: removed from the line, failed or skipped before
    #: it began, or unable to be built. Lets the kind let go of what it
    #: kept for the run (files waiting to be searched, an upload kept on
    #: disk). Never called with the coordinator's lock held; may be
    #: called more than once for one run, so it must not mind.
    on_drop: Optional[Callable[[dict], None]] = None
    #: For a ``unique`` kind: a request made while a run of it already
    #: waits joins that run, and ``merge(waiting_options, new_options)``
    #: gives the run's options from then on (saved, so a restart keeps
    #: what both asked for). None: the new request's options are dropped.
    merge: Optional[Callable[[dict, dict], dict]] = None
    #: Which "stopped by a restart" row a run of this kind stands for: a
    #: newer run (or request) with the same slot replaces it. None: one
    #: row per kind for a ``unique`` kind, one per set of options for any
    #: other (Replace audio gives its song, so each song keeps its row).
    slot: Optional[Callable[[dict], Any]] = None
    #: The end of ``Task.key`` of its task records, when the title prefix
    #: is shared with another kind (the Library upgrade's ``:scan`` and
    #: ``:run``). Empty: any key.
    task_key_suffix: str = ''
    #: The Maintenance page's section that shows this job (its id, the
    #: page's ``#hash``). Empty: the job has none; ``screen`` shows it.
    section: str = ''


def slot_of(kind: str, options: Optional[dict]) -> Any:
    """The slot (see ``JobSpec.slot``) of a run of *kind*."""

    spec = get(kind)
    options = dict(options or {})
    if spec is None or (spec.slot is None and spec.unique):
        return None
    if spec.slot is not None:
        return spec.slot(options)
    return json.dumps(options, sort_keys=True, default=str)


_specs: dict[str, JobSpec] = {}
_lock = threading.Lock()


def register(spec: JobSpec) -> None:
    """Add a kind. Registering the same kind again replaces it."""

    with _lock:
        _specs[spec.kind] = spec


def get(kind: str) -> Optional[JobSpec]:
    with _lock:
        return _specs.get(kind)


def all_specs() -> dict[str, JobSpec]:
    with _lock:
        return dict(_specs)


class _Specs(Mapping):
    """A live read-only view of the registry, kind to spec."""

    def __getitem__(self, kind: str) -> JobSpec:
        spec = get(kind)
        if spec is None:
            raise KeyError(kind)
        return spec

    def __iter__(self) -> Iterator[str]:
        return iter(all_specs())

    def __len__(self) -> int:
        return len(all_specs())


specs_view: Mapping[str, JobSpec] = _Specs()

# The titles come from downtify/web/routes/notifications.py (upgrade_title,
# DOCTOR_TITLES). The Upgrade's scan and run are both Task kind 'upgrade'
# titled 'Library upgrade ...': the task key suffix (':scan', ':run') tells
# them apart.
# Loudness and the low-bitrate search have task records too
# (maintenance_tasks in the same file), titled 'Loudness ...' and
# 'Low bitrate ...'; the prefixes below match those titles.
for _spec in (
    JobSpec(
        'upgrade_scan',
        'Library upgrade scan',
        'Maintenance',
        'upgrade',
        'Library upgrade',
        task_key_suffix=':scan',
        section='library-upgrade',
    ),
    JobSpec(
        'upgrade_run',
        'Library upgrade',
        'Maintenance',
        'upgrade',
        'Library upgrade',
        task_key_suffix=':run',
        section='library-upgrade',
    ),
    JobSpec(
        'doctor_health',
        'Doctor health check',
        'Maintenance',
        'doctor',
        'Doctor health check',
        section='doctor',
    ),
    JobSpec(
        'doctor_formats',
        'Find formats to convert',
        'Maintenance',
        'doctor',
        'Doctor: find formats',
        section='doctor',
    ),
    JobSpec(
        'doctor_convert',
        'Convert to MP3',
        'Maintenance',
        'doctor',
        'Doctor: convert to MP3',
        section='doctor',
    ),
    JobSpec(
        'doctor_broken',
        'Find broken songs',
        'Maintenance',
        'doctor',
        'Doctor: find broken songs',
        section='doctor',
    ),
    JobSpec(
        'loudness',
        'Loudness scan',
        'Maintenance',
        'loudness',
        'Loudness',
        section='loudness',
    ),
    JobSpec(
        'low_bitrate_find',
        'Find low-bitrate songs',
        'Maintenance',
        'low_bitrate',
        'Low bitrate',
        section='low-bitrate',
    ),
):
    register(_spec)
