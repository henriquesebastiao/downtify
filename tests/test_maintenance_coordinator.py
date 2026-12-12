import dataclasses
import json

import pytest

from downtify.integrations.notifications import Task
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import gate, jobs
from downtify.maintenance.coordinator import (
    HEAVY_KINDS,
    Coordinator,
    NotReady,
)
from downtify.maintenance.jobs import CannotRebuild, JobSpec
from downtify.maintenance.memory import MemoryReading

GB = 1024**3


class Rig:
    def __init__(self, path=None, used=0.1):
        self.tasks: list[Task] = []
        self.now = 1000.0
        self.used = used  # share of a 1 GB budget
        self.events: list[tuple[str, str, str]] = []
        self.coord = Coordinator(
            sources=lambda: list(self.tasks),
            settings=lambda: {'memory_budget_gb': 1},
            read=lambda: MemoryReading(int(self.used * GB), None, None, 'x'),
            clock=lambda: self.now,
            emit=lambda e, t, x: self.events.append((e, t, x)),
        )
        if path is not None:
            self.coord.configure(path)


def doctor_task(state='running', key='doctor:1', done=0, total=0):
    return Task(
        key=key,
        kind='doctor',
        title='Doctor health check',
        state=state,
        done=done,
        total=total,
    )


def test_starts_at_once_when_free():
    rig = Rig()
    calls = []
    out = rig.coord.request('doctor_health', lambda: calls.append(1) or 'ok')
    assert out['state'] == 'running'
    assert out['result'] == 'ok'
    assert len(calls) == 1


def test_two_jobs_never_run_together_even_with_low_memory():
    rig = Rig(used=0.05)
    rig.tasks = [doctor_task()]
    out = rig.coord.request('loudness', lambda: None)
    assert out['state'] == 'waiting'


def test_second_heavy_job_waits_then_starts_when_first_ends():
    rig = Rig(used=0.5)  # one slot only
    rig.tasks = [doctor_task()]
    calls = []
    out = rig.coord.request('upgrade_scan', lambda: calls.append(1))
    assert out['state'] == 'waiting'
    assert out['position'] == 1
    assert calls == []
    rig.tasks = [doctor_task('done')]
    rig.coord.tick()
    assert calls == [1]


def test_same_kind_not_queued_twice():
    rig = Rig(used=0.5)
    rig.tasks = [doctor_task()]
    a = rig.coord.request('doctor_health', lambda: None)
    b = rig.coord.request('doctor_health', lambda: None)
    assert a['run_id'] == b['run_id']
    assert len(rig.coord.view()['waiting']) == 1


def test_hold_blocks_new_starts_and_emits_once():
    rig = Rig(used=0.9)
    calls = []
    out = rig.coord.request('doctor_health', lambda: calls.append(1))
    assert out['state'] == 'waiting'
    for _ in range(3):
        rig.coord.tick()
    assert calls == []
    memory = [e for e in rig.events if e[0] == 'memory']
    assert len(memory) == 1


def test_failed_start_moves_line_on():
    rig = Rig(used=0.9)
    started = []

    def bad():
        raise RuntimeError('nothing scanned')

    rig.coord.request('upgrade_run', bad)
    rig.coord.request('doctor_health', lambda: started.append(1))
    rig.used = 0.1
    rig.now += 100
    rig.coord.tick()  # hold lifts to careful (one slot): bad fails, next runs
    rig.now += 100
    rig.coord.tick()
    view = rig.coord.view()
    failed = [h for h in view['history'] if h['state'] == 'failed']
    assert failed
    assert failed[0]['error'] == 'nothing scanned'
    assert started == [1]


def test_waiting_runs_still_wait_after_reload(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('doctor_health', lambda: None)
    rig.coord.request('loudness', lambda: None)
    again = Rig(path=path, used=0.9)
    view = again.coord.view()
    assert view['interrupted'] == []
    assert [r['kind'] for r in view['waiting']] == [
        'doctor_health',
        'loudness',
    ]
    assert all(r['state'] == 'waiting' for r in view['waiting'])


def test_eta_from_recent_speed():
    rig = Rig()
    rig.tasks = [doctor_task(done=100, total=3100)]
    rig.coord.tick()
    rig.now += 120
    rig.tasks = [doctor_task(done=700, total=3100)]
    rig.coord.tick()
    assert rig.coord.eta_seconds('doctor:1', 700, 3100) == 480
    assert rig.coord.eta_seconds('nope', 1, 10) is None


def test_light_tasks_never_count_as_heavy(unbuilt):
    rig = Rig(used=0.5)
    rig.tasks = [
        Task(
            key='ratings:1',
            kind='ratings',
            title='Star ratings',
            state='running',
        )
    ]
    calls = []
    out = rig.coord.request('doctor_health', lambda: calls.append(1))
    assert out['state'] == 'running'
    assert calls == [1]


def test_started_run_takes_a_slot_and_ends_with_its_task():
    rig = Rig(used=0.5)  # one slot
    rig.coord.request('doctor_health', lambda: None)
    out = rig.coord.request('upgrade_scan', lambda: None)
    assert out['state'] == 'waiting'  # grace-period run holds the slot
    rig.tasks = [doctor_task()]
    rig.coord.tick()
    assert len(rig.coord.view()['running']) == 1  # not counted twice
    rig.tasks = [doctor_task('failed')]
    rig.coord.tick()
    assert rig.coord.view()['history'][0]['state'] == 'failed'


def test_started_run_without_task_ends_after_grace():
    rig = Rig(used=0.5)
    rig.coord.request('doctor_health', lambda: None)
    rig.now += 31
    rig.coord.tick()
    hist = rig.coord.view()['history']
    assert hist[0]['state'] == 'done'
    assert hist[0]['error'] is None


def test_heavy_kinds_match_real_task_titles():
    assert HEAVY_KINDS['doctor_formats'].task_title_prefix == (
        'Doctor: find formats'
    )
    assert HEAVY_KINDS['upgrade_scan'].task_kind == 'upgrade'


def test_outside_task_is_not_absorbed_by_pending_runs():
    rig = Rig(used=0.9)  # hold: both requests wait
    rig.tasks = [doctor_task()]  # started from its own page
    starts = []
    rig.coord.request('upgrade_scan', lambda: starts.append('a'))
    rig.coord.request('loudness', lambda: starts.append('b'))
    rig.used = 0.1  # memory is fine once hold lifts
    rig.now += 100
    rig.coord.tick()  # hold -> careful: one slot, taken by the outside task
    rig.now += 100
    rig.coord.tick()  # normal: still one slot, still taken
    assert starts == []
    rig.tasks = []  # the outside task ends: one waiting run starts
    rig.coord.tick()
    assert len(starts) == 1


def test_not_ready_run_keeps_its_place_and_does_not_block_the_line():
    rig = Rig(used=0.5)  # one slot
    rig.tasks = [doctor_task()]  # holds it: both requests wait
    tries = []
    started = []

    def not_ready():
        tries.append(1)
        raise NotReady

    rig.coord.request('doctor_broken', not_ready)
    rig.coord.request('upgrade_scan', lambda: started.append('upgrade'))
    rig.tasks = []
    rig.coord.tick()
    assert tries == [1]
    assert started == ['upgrade']
    view = rig.coord.view()
    assert [r['kind'] for r in view['waiting']] == ['doctor_broken']
    assert view['history'] == []


def test_corrupt_json_is_ignored(tmp_path):
    path = tmp_path / 'maintenance.json'
    path.write_text('{"running": 5, "waiting": "x", "history": 5}')
    rig = Rig(path=path)
    assert rig.coord.view()['interrupted'] == []
    path.write_text(
        '{"running": [{"kind": "doctor_health"}, 7,'
        ' {"run_id": "a", "kind": 3},'
        ' {"run_id": "b", "kind": "loudness"}],'
        ' "history": [{"run_id": "h"}, {"run_id": "i", "kind": "loudness"}]}'
    )
    rig = Rig(path=path)
    view = rig.coord.view()
    assert view['interrupted'] == []
    assert [r['run_id'] for r in view['waiting']] == ['b']
    assert [r['run_id'] for r in view['history']] == ['i']
    path.write_text('[1, 2]')
    assert Rig(path=path).coord.view()['waiting'] == []


def test_a_waiting_run_is_not_doubled_by_restarts(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('doctor_health', lambda: None)
    for _ in range(3):
        rig = Rig(path=path, used=0.9)
        rig.coord.request('doctor_health', lambda: None)
    again = Rig(path=path, used=0.9)
    assert _waiting_kinds(again) == ['doctor_health']
    assert again.coord.view()['interrupted'] == []


def test_start_again_drops_the_interrupted_row(tmp_path, registry):
    registry.register(_spec('nope'))
    registry.register(_spec('other'))
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('nope', None)
    rig.coord.request('other', None)
    again = Rig(path=path)
    again.coord.tick()  # neither can be built: both are interrupted
    assert len(again.coord.view()['interrupted']) == 2
    registry.register(_spec('nope', lambda options: (lambda: 'ok')))
    again.coord.request('nope', None)
    assert [r['kind'] for r in again.coord.view()['interrupted']] == [
        'other'
    ]


def test_a_job_that_resumes_by_itself_is_no_longer_interrupted(tmp_path):
    path = tmp_path / 'maintenance.json'
    path.write_text(
        json.dumps(
            {'interrupted': [{'run_id': 'a', 'kind': 'doctor_health'}]}
        )
    )
    again = Rig(path=path)
    assert len(again.coord.view()['interrupted']) == 1
    again.tasks.append(doctor_task())
    again.coord.tick()
    assert again.coord.view()['interrupted'] == []
    assert Rig(path=path).coord.view()['interrupted'] == []


def test_not_ready_on_the_immediate_path_waits_in_line():
    rig = Rig()
    ready = []

    def start():
        if not ready:
            raise NotReady
        return 'started'

    out = rig.coord.request('doctor_health', start)
    assert out['state'] == 'waiting'
    assert out['position'] == 1
    assert rig.coord.view()['running'] == []
    ready.append(1)
    rig.coord.tick()
    assert [r['kind'] for r in rig.coord.view()['running']] == [
        'doctor_health'
    ]


def test_idle_tick_reads_sources_rarely():
    rig = Rig()
    reads = []
    real = rig.coord._sources
    rig.coord._sources = lambda: reads.append(1) or real()
    rig.coord.tick()
    assert len(reads) == 1  # the first tick reads
    for _ in range(5):
        rig.now += 3
        rig.coord.tick()
    assert len(reads) == 1  # idle and unwatched: memory only
    rig.now += 30
    rig.coord.tick()
    assert len(reads) == 2  # at most every 30 s
    rig.coord.touch()  # the page was served
    rig.now += 3
    rig.coord.tick()
    rig.now += 3
    rig.coord.tick()
    assert len(reads) == 4
    rig.now += 20  # not watched any more
    rig.coord.tick()
    assert len(reads) == 4


def test_tick_reads_sources_while_runs_wait_or_heavy_task_seen():
    rig = Rig(used=0.9)
    reads = []
    real = rig.coord._sources
    rig.coord._sources = lambda: reads.append(1) or real()
    rig.coord.tick()
    rig.coord.request('doctor_health', lambda: None)  # held: waits
    before = len(reads)
    rig.now += 3
    rig.coord.tick()
    assert len(reads) == before + 1
    # A heavy task seen on one tick keeps the next ticks reading.
    other = Rig()
    reads2 = []
    real2 = other.coord._sources
    other.coord._sources = lambda: reads2.append(1) or real2()
    other.tasks.append(doctor_task())
    other.coord.tick()
    other.tasks.clear()
    other.now += 3
    other.coord.tick()
    other.now += 3
    other.coord.tick()
    assert len(reads2) == 2


# ── maintenance notifications ───────────────────────────────────────────


def _maintenance(rig):
    return [(t, x) for e, t, x in rig.events if e == 'maintenance']


def test_a_run_that_waits_its_turn_says_so():
    rig = Rig(used=0.5)  # one slot only
    rig.tasks = [doctor_task()]
    rig.coord.request('loudness', lambda: None)
    rig.coord.request('loudness', lambda: None)  # already in line: no news
    (notice,) = _maintenance(rig)
    assert notice[0] == 'Waiting its turn: Loudness scan'
    assert 'Number 1 in line' in notice[1]


def test_a_run_that_starts_at_once_sends_no_waiting_notice():
    rig = Rig()
    rig.coord.request('doctor_health', lambda: None)
    assert _maintenance(rig) == []


def test_a_queued_run_that_fails_to_start_says_why():
    rig = Rig(used=0.9)

    def bad():
        raise RuntimeError('nothing scanned')

    rig.coord.request('upgrade_run', bad)
    rig.used = 0.1
    rig.now += 100
    rig.coord.tick()
    titles = [t for t, _x in _maintenance(rig)]
    assert titles[-1] == 'Could not start: Library upgrade'
    assert 'nothing scanned' in _maintenance(rig)[-1][1]


def test_runs_a_restart_stopped_are_announced_once_after_a_while(
    tmp_path, unbuilt
):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    # The built-in kinds cannot be built from saved options yet.
    rig.coord.request('doctor_health', lambda: None)
    rig.coord.request('loudness', lambda: None)
    again = Rig(path=path)
    again.coord.tick()
    assert [r['kind'] for r in again.coord.view()['interrupted']] == [
        'doctor_health',
        'loudness',
    ]
    assert _maintenance(again) == []  # too soon after startup
    again.now += 61
    again.coord.tick()
    again.now += 61
    again.coord.tick()
    (notice,) = _maintenance(again)
    assert notice[0] == (
        'Stopped by a restart: Doctor health check, Loudness scan'
    )
    # Reloaded again: they were already interrupted, nothing new to say.
    third = Rig(path=path)
    third.now += 200
    third.coord.tick()
    assert _maintenance(third) == []


def test_a_run_that_resumed_by_itself_is_not_announced(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('upgrade_run', lambda: None)
    again = Rig(path=path)
    again.tasks = [
        Task(
            key='upgrade:7:run',
            kind='upgrade',
            title='Library upgrade',
            state='running',
        )
    ]
    again.now += 61
    again.coord.tick()
    assert _maintenance(again) == []


def _three_waiting(rig):
    for kind in ('doctor_health', 'doctor_broken', 'loudness'):
        rig.coord.request(kind, lambda: None)
    return [r['kind'] for r in rig.coord.view()['waiting']]


def _waiting_kinds(rig):
    return [r['kind'] for r in rig.coord.view()['waiting']]


def test_move_up_and_down():
    rig = Rig(used=0.9)  # on hold: everything waits
    assert _three_waiting(rig) == ['doctor_health', 'doctor_broken', 'loudness']
    ids = {r['kind']: r['run_id'] for r in rig.coord.view()['waiting']}
    assert rig.coord.move(ids['loudness'], 1) is True
    assert _waiting_kinds(rig) == ['loudness', 'doctor_health', 'doctor_broken']
    assert rig.coord.move(ids['loudness'], 3) is True
    assert _waiting_kinds(rig) == ['doctor_health', 'doctor_broken', 'loudness']
    # Positions are clamped to the line.
    assert rig.coord.move(ids['doctor_health'], 99) is True
    assert _waiting_kinds(rig) == ['doctor_broken', 'loudness', 'doctor_health']
    assert rig.coord.move(ids['doctor_health'], -4) is True
    assert _waiting_kinds(rig)[0] == 'doctor_health'
    assert [r['position'] for r in rig.coord.view()['waiting']] == [1, 2, 3]


def test_move_unknown_or_started_run():
    rig = Rig(used=0.9)
    before = _three_waiting(rig)
    assert rig.coord.move('nope', 1) is False
    assert _waiting_kinds(rig) == before
    rig2 = Rig()
    out = rig2.coord.request('doctor_health', lambda: None)
    assert out['state'] == 'running'
    assert rig2.coord.move(out['run_id'], 1) is False


def test_paused_queue_starts_nothing_and_request_waits():
    rig = Rig()
    rig.coord.set_paused(True)
    assert rig.coord.view()['paused'] is True
    calls = []
    out = rig.coord.request('doctor_health', lambda: calls.append(1))
    assert out['state'] == 'waiting'
    assert out['position'] == 1
    for _ in range(3):
        rig.now += 100
        rig.coord.tick()
    assert calls == []
    assert _waiting_kinds(rig) == ['doctor_health']
    rig.coord.set_paused(False)
    assert rig.coord.view()['paused'] is False
    rig.now += 100
    rig.coord.tick()
    assert calls == [1]


def test_pause_does_not_stop_a_running_job():
    rig = Rig()
    rig.tasks = [doctor_task()]
    rig.coord.tick()
    rig.coord.set_paused(True)
    rig.coord.tick()
    assert rig.coord.view()['paused'] is True
    assert rig.tasks[0].state == 'running'


def test_pause_survives_restart(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path)
    assert rig.coord.view()['paused'] is False
    rig.coord.set_paused(True)
    again = Rig(path=path)
    assert again.coord.view()['paused'] is True


def test_view_says_when_the_line_is_held_by_memory():
    rig = Rig(used=0.9)
    assert rig.coord.view()['held'] is False
    rig.coord.request('doctor_health', lambda: None)
    assert rig.coord.view()['held'] is True
    rig2 = Rig(used=0.5)
    rig2.tasks = [doctor_task()]
    rig2.coord.request('loudness', lambda: None)
    assert rig2.coord.view()['held'] is False


# ── hand fixes, scheduled runs and dependency skips ─────────────────────


@pytest.fixture
def registry():
    """Kinds a test registers (or replaces) are put back afterwards."""

    saved = jobs.all_specs()
    yield jobs
    with jobs._lock:
        jobs._specs.clear()
        jobs._specs.update(saved)


#: The kinds jobs.py registers itself, before any route module builds.
_BUILT_IN = (
    'upgrade_scan',
    'upgrade_run',
    'doctor_health',
    'doctor_formats',
    'doctor_convert',
    'doctor_broken',
    'loudness',
    'low_bitrate_find',
)


@pytest.fixture
def unbuilt(registry):
    """Only jobs.py's own kinds, none of them buildable: as when no route
    module has been imported (the route modules register real builds and
    more kinds, such as star ratings, since Task 5)."""

    with jobs._lock:
        for kind in list(jobs._specs):
            if kind not in _BUILT_IN:
                del jobs._specs[kind]
            else:
                jobs._specs[kind] = dataclasses.replace(
                    jobs._specs[kind], build=jobs._cannot_rebuild
                )
    return jobs


def _hand_fix(kind):
    return _spec(kind, hand_fix=True, unique=False)


def _spec(kind, build=None, **kwargs):
    """A test kind whose task is a Doctor task titled after the kind."""

    if build is not None:
        kwargs['build'] = build
    return JobSpec(kind, kind.title(), 'Settings', 'doctor', kind, **kwargs)


def _with_after(kind, after):
    return dataclasses.replace(jobs.get(kind), after=after)


def formats_task(state='running'):
    return Task(
        key='doctor:formats',
        kind='doctor',
        title='Doctor: find formats',
        state=state,
    )


def test_hand_fix_goes_to_front_in_order(registry):
    registry.register(_hand_fix('h1'))
    registry.register(_hand_fix('h2'))
    rig = Rig(used=0.9)  # on hold: everything waits
    rig.coord.request('doctor_health', lambda: None)
    rig.coord.request('loudness', lambda: None)
    rig.coord.request('h1', lambda: None)
    rig.coord.request('h2', lambda: None)
    assert _waiting_kinds(rig) == ['h1', 'h2', 'doctor_health', 'loudness']


def test_hand_fix_is_never_merged_with_one_already_waiting(registry):
    registry.register(_hand_fix('h1'))
    rig = Rig(used=0.9)
    a = rig.coord.request('h1', lambda: None)
    b = rig.coord.request('h1', lambda: None)
    assert a['run_id'] != b['run_id']
    assert _waiting_kinds(rig) == ['h1', 'h1']


def test_hand_fix_starts_at_once_when_nothing_runs(registry):
    registry.register(_hand_fix('h1'))
    rig = Rig()
    out = rig.coord.request('h1', lambda: 'ok')
    assert out['state'] == 'running'
    assert out['result'] == 'ok'


def test_scheduled_run_not_duplicated(registry):
    built = []

    def build(options):
        built.append(dict(options))
        return lambda: None

    registry.register(_spec('sched', build, unique=False))
    rig = Rig(used=0.9)
    rig.coord.request('loudness', lambda: None)
    rig.coord.request('sched', None, scheduled=True)
    rig.coord.request('sched', None, scheduled=True)
    assert _waiting_kinds(rig) == ['loudness', 'sched']
    # Not built until its turn comes.
    assert built == []
    # A scheduled run goes to the end, never ahead of what waits.
    rig.coord.request('doctor_health', lambda: None)
    rig.coord.request('doctor_health', None, scheduled=True)
    assert _waiting_kinds(rig) == ['loudness', 'sched', 'doctor_health']


def test_scheduled_run_not_added_while_one_runs(registry):
    registry.register(_spec('sched', lambda options: (lambda: None)))
    rig = Rig()
    out = rig.coord.request('sched', lambda: None)
    assert out['state'] == 'running'
    rig.coord.request('sched', None, scheduled=True)
    assert _waiting_kinds(rig) == []


def test_queued_run_is_built_from_the_registry_when_its_turn_comes(
    registry,
):
    calls = []

    def build(options):
        return lambda: calls.append(options['n'])

    registry.register(_spec('lazy', build))
    rig = Rig(used=0.5)
    rig.tasks = [doctor_task()]
    out = rig.coord.request('lazy', None, options={'n': 7})
    assert out['state'] == 'waiting'
    assert calls == []
    rig.tasks = []
    rig.coord.tick()
    assert calls == [7]


def test_immediate_start_builds_from_the_registry(registry):
    registry.register(
        _spec('lazy', lambda options: (lambda: options['n'] * 2))
    )
    rig = Rig()
    out = rig.coord.request('lazy', None, options={'n': 4})
    assert out['state'] == 'running'
    assert out['result'] == 8


def test_cannot_rebuild_at_immediate_start_is_raised(registry):
    registry.register(_spec('nope'))
    rig = Rig()
    with pytest.raises(CannotRebuild):
        rig.coord.request('nope', None)
    view = rig.coord.view()
    assert view['running'] == []
    assert view['waiting'] == []


def test_cannot_rebuild_at_its_turn_is_interrupted_and_next_goes(registry):
    started = []
    registry.register(_spec('nope'))
    rig = Rig(used=0.5)
    rig.tasks = [doctor_task()]
    rig.coord.request('nope', None)
    rig.coord.request('loudness', lambda: started.append('loudness'))
    rig.tasks = []
    rig.coord.tick()
    view = rig.coord.view()
    assert view['history'] == []
    (stopped,) = view['interrupted']
    assert stopped['kind'] == 'nope'
    assert stopped['state'] == 'interrupted'
    assert 'saved options' in stopped['error']
    assert started == ['loudness']
    titles = [t for t, _x in _maintenance(rig)]
    assert 'Could not start: Nope' in titles


def test_waiting_answer_names_the_job_ahead():
    rig = Rig(used=0.5)  # one slot
    first = rig.coord.request('doctor_health', lambda: None)
    assert first['state'] == 'running'
    second = rig.coord.request('loudness', lambda: None)
    assert second['ahead_title'] == 'Doctor health check'
    third = rig.coord.request('doctor_broken', lambda: None)
    assert third['ahead_title'] == 'Loudness scan'
    paused = Rig()
    paused.coord.set_paused(True)
    alone = paused.coord.request('loudness', lambda: None)
    assert alone['ahead_title'] is None


def _three_with_formats_running(rig, started):
    out = rig.coord.request('doctor_formats', lambda: None)
    assert out['state'] == 'running'
    rig.coord.request('loudness', lambda: started.append('loudness'))
    rig.coord.request(
        'doctor_convert', lambda: started.append('doctor_convert')
    )
    rig.tasks = [formats_task()]
    rig.coord.tick()  # the run joins its task


def test_failed_prereq_skips_dependents_only(registry):
    registry.register(_with_after('doctor_convert', ('doctor_formats',)))
    rig = Rig(used=0.5)  # one slot
    started = []
    _three_with_formats_running(rig, started)
    rig.tasks = [formats_task('failed')]
    rig.coord.tick()
    view = rig.coord.view()
    by_kind = {h['kind']: h for h in view['history']}
    assert by_kind['doctor_formats']['state'] == 'failed'
    assert by_kind['doctor_convert']['state'] == 'skipped'
    assert by_kind['doctor_convert']['error'] == (
        'Find formats to convert failed'
    )
    # The page builds the reason in its own language from these.
    assert by_kind['doctor_convert']['cause_kind'] == 'doctor_formats'
    assert by_kind['doctor_convert']['cause_state'] == 'failed'
    assert started == ['loudness']
    assert _waiting_kinds(rig) == []
    titles = [t for t, _x in _maintenance(rig)]
    assert 'Skipped: Convert to MP3' in titles


def test_stopped_prereq_also_skips(registry):
    registry.register(_with_after('doctor_convert', ('doctor_formats',)))
    rig = Rig(used=0.5)
    started = []
    _three_with_formats_running(rig, started)
    rig.tasks = [formats_task('stopped')]
    rig.coord.tick()
    by_kind = {h['kind']: h for h in rig.coord.view()['history']}
    assert by_kind['doctor_convert']['state'] == 'skipped'
    assert by_kind['doctor_convert']['error'] == (
        'Find formats to convert stopped'
    )
    assert by_kind['doctor_convert']['cause_kind'] == 'doctor_formats'
    assert by_kind['doctor_convert']['cause_state'] == 'stopped'
    assert started == ['loudness']


def test_done_prereq_skips_nothing(registry):
    registry.register(_with_after('doctor_convert', ('doctor_formats',)))
    rig = Rig(used=0.5)
    started = []
    _three_with_formats_running(rig, started)
    rig.tasks = [formats_task('done')]
    rig.coord.tick()
    assert started == ['loudness']
    assert _waiting_kinds(rig) == ['doctor_convert']


def test_dependent_queued_before_prereq_not_skipped(registry):
    registry.register(_with_after('doctor_convert', ('doctor_formats',)))
    rig = Rig(used=0.9)  # on hold: everything waits
    started = []

    def bad():
        raise RuntimeError('no library')

    rig.coord.request(
        'doctor_convert', lambda: started.append('doctor_convert')
    )
    formats = rig.coord.request('doctor_formats', bad)
    rig.coord.move(formats['run_id'], 1)
    assert _waiting_kinds(rig) == ['doctor_formats', 'doctor_convert']
    rig.used = 0.1
    rig.now += 100
    rig.coord.tick()  # formats fails to start; convert still has its turn
    view = rig.coord.view()
    assert [h['kind'] for h in view['history']] == ['doctor_formats']
    assert view['history'][0]['state'] == 'failed'
    assert started == ['doctor_convert']


def test_gate_queue_scheduled_without_coordinator_is_a_no_op(monkeypatch):
    monkeypatch.setattr(coordinator_module, 'coordinator', None)
    assert gate.queue_scheduled('loudness') is None


def test_gate_queue_scheduled_adds_to_the_end(monkeypatch, registry):
    built = []
    registry.register(
        _spec('sched', lambda options: built.append(options) or (lambda: None))
    )
    rig = Rig(used=0.9)
    monkeypatch.setattr(coordinator_module, 'coordinator', rig.coord)
    rig.coord.request('loudness', lambda: None)
    gate.queue_scheduled('sched', {'a': 1})
    gate.queue_scheduled('sched', {'a': 1})
    gate.queue_scheduled('not_a_kind')  # logged, not raised
    assert _waiting_kinds(rig) == ['loudness', 'sched']
    assert rig.coord.view()['waiting'][1]['options'] == {'a': 1}


def test_waiting_response_carries_the_job_ahead():
    rig = Rig(used=0.5)
    rig.coord.request('doctor_health', lambda: None)
    out = rig.coord.request('loudness', lambda: None)
    body = json.loads(gate.waiting_response(out).body)
    assert body['ahead_title'] == 'Doctor health check'
    assert body['position'] == 1


# ── the queue carries on after a restart ───────────────────────────────


def _recording_specs(registry, kinds, built, started):
    """Register test kinds whose build and start are recorded."""

    for kind in kinds:

        def build(options, kind=kind):
            built.append(kind)
            return lambda: started.append(kind)

        registry.register(_spec(kind, build))


def _task_for(kind, state='running'):
    return Task(key=f'doctor:{kind}', kind='doctor', title=kind, state=state)


def upgrade_task(state='running'):
    return Task(
        key='upgrade:7:run',
        kind='upgrade',
        title='Library upgrade',
        state=state,
    )


def test_queue_order_survives_restart_and_starts_by_itself(
    tmp_path, registry
):
    built, started = [], []
    _recording_specs(registry, ('a', 'b', 'c'), built, started)
    path = tmp_path / 'm.json'
    rig = Rig(path=path)
    assert rig.coord.request('a', lambda: None)['state'] == 'running'
    rig.coord.request('b', None)
    rig.coord.request('c', None)
    again = Rig(path=path)
    view = again.coord.view()
    assert view['running'] == []
    assert [r['kind'] for r in view['waiting']] == ['a', 'b', 'c']
    assert view['waiting'][0]['resumed'] is True
    assert view['waiting'][0]['state'] == 'waiting'
    assert 'resumed' not in view['waiting'][1]
    again.coord.tick()
    assert built == []  # it may yet resume by itself
    again.now += 30
    again.coord.tick()
    assert built == ['a']
    assert started == ['a']
    for kind, after in (('a', 'b'), ('b', 'c')):
        again.tasks = [_task_for(kind)]
        again.coord.tick()
        assert started[-1] == kind  # nothing new while it runs
        again.tasks = [_task_for(kind, 'done')]
        again.coord.tick()
        assert started[-1] == after
    assert built == ['a', 'b', 'c']
    assert _waiting_kinds(again) == []


def test_self_resumed_job_is_adopted_not_doubled(tmp_path, unbuilt):
    built, started = [], []
    unbuilt.register(
        dataclasses.replace(
            jobs.get('upgrade_run'),
            build=lambda options: built.append(1) or (lambda: None),
        )
    )
    path = tmp_path / 'm.json'
    rig = Rig(path=path)
    assert rig.coord.request('upgrade_run', lambda: None)['state'] == (
        'running'
    )
    rig.coord.request('loudness', lambda: started.append('loudness'))
    again = Rig(path=path)
    again.tasks = [upgrade_task()]  # the upgrade came back by itself
    again.coord.tick()
    view = again.coord.view()
    assert built == []
    assert [r['kind'] for r in view['running']] == ['upgrade_run']
    assert _waiting_kinds(again) == ['loudness']
    assert started == []
    again.tasks = [upgrade_task('done')]
    again.coord.tick()
    assert again.coord.view()['history'][0]['kind'] == 'upgrade_run'
    assert again.coord.view()['history'][0]['state'] == 'done'


def test_self_resumed_job_behind_others_is_adopted(tmp_path, registry):
    built, started = [], []
    _recording_specs(registry, ('a',), built, started)
    path = tmp_path / 'm.json'
    rig = Rig(path=path, used=0.9)  # on hold: both wait
    rig.coord.request('a', None)
    rig.coord.request('upgrade_run', None)
    again = Rig(path=path)
    again.tasks = [upgrade_task()]
    again.coord.tick()
    assert [r['kind'] for r in again.coord.view()['running']] == [
        'upgrade_run'
    ]
    assert _waiting_kinds(again) == ['a']
    assert built == []  # one job at a time: 'a' waits for the upgrade


def test_unbuildable_run_becomes_interrupted(tmp_path, registry):
    built, started = [], []
    _recording_specs(registry, ('b',), built, started)
    registry.register(_spec('nope'))
    path = tmp_path / 'm.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('nope', lambda: None)
    rig.coord.request('b', lambda: None)
    again = Rig(path=path)
    again.coord.tick()
    view = again.coord.view()
    assert [r['kind'] for r in view['interrupted']] == ['nope']
    assert view['interrupted'][0]['state'] == 'interrupted'
    assert view['history'] == []
    assert started == ['b']
    again.now += 61
    again.coord.tick()
    titles = [t for t, _x in _maintenance(again)]
    assert titles == ['Stopped by a restart: Nope']


def test_old_file_loads(tmp_path):
    path = tmp_path / 'm.json'

    def run(run_id, kind, state):
        return {
            'run_id': run_id,
            'kind': kind,
            'options': {},
            'state': state,
            'requested_at': '2026-12-01T10:00:00+00:00',
            'started_at': None,
            'finished_at': None,
            'error': None,
        }

    path.write_text(
        json.dumps(
            {
                'running': [run('r1', 'doctor_health', 'running')],
                'waiting': [
                    run('w1', 'loudness', 'waiting'),
                    run('w2', 'gone_kind', 'waiting'),
                ],
                'interrupted': [],
                'history': [],
            }
        )
    )
    rig = Rig(path=path, used=0.9)
    view = rig.coord.view()
    assert view['paused'] is False
    assert [r['run_id'] for r in view['waiting']] == ['r1', 'w1']
    assert view['waiting'][0]['resumed'] is True
    assert view['waiting'][0]['state'] == 'waiting'
    assert [r['seq'] for r in view['waiting']] == [1, 2]
    assert [r['run_id'] for r in view['interrupted']] == ['w2']
    assert view['interrupted'][0]['state'] == 'interrupted'
    rig.coord.request('doctor_broken', lambda: None)
    assert rig.coord.view()['waiting'][-1]['seq'] == 3


def test_seq_counter_carries_on_after_restart(tmp_path):
    path = tmp_path / 'm.json'
    rig = Rig(path=path, used=0.9)
    for kind in ('doctor_health', 'loudness'):
        rig.coord.request(kind, lambda: None)
    seqs = [r['seq'] for r in rig.coord.view()['waiting']]
    again = Rig(path=path, used=0.9)
    again.coord.request('doctor_broken', lambda: None)
    assert again.coord.view()['waiting'][-1]['seq'] == max(seqs) + 1


def _upgrade_was_running(tmp_path, registry, built):
    registry.register(
        dataclasses.replace(
            jobs.get('upgrade_run'),
            build=lambda options: built.append(1) or (lambda: None),
        )
    )
    path = tmp_path / 'm.json'
    rig = Rig(path=path)
    assert rig.coord.request('upgrade_run', lambda: None)['state'] == (
        'running'
    )
    rig.coord.request('loudness', lambda: None)
    return Rig(path=path)


def test_resumed_run_waits_for_its_job_to_come_back(tmp_path, registry):
    built = []
    again = _upgrade_was_running(tmp_path, registry, built)
    again.coord.tick()  # the upgrade has not come back yet
    assert built == []
    assert again.coord.view()['running'] == []
    again.now += 10
    again.tasks = [upgrade_task()]
    again.coord.tick()
    assert built == []
    assert [r['kind'] for r in again.coord.view()['running']] == [
        'upgrade_run'
    ]
    again.now += 60
    again.coord.tick()
    assert built == []
    assert _waiting_kinds(again) == ['loudness']


def test_resumed_run_starts_once_when_its_job_does_not_come_back(
    tmp_path, registry
):
    built = []
    again = _upgrade_was_running(tmp_path, registry, built)
    again.coord.tick()
    again.now += 29
    again.coord.tick()
    assert built == []
    again.now += 1
    again.coord.tick()
    assert built == [1]
    assert [r['kind'] for r in again.coord.view()['running']] == [
        'upgrade_run'
    ]
    again.now += 5
    again.coord.tick()
    assert built == [1]
    assert _waiting_kinds(again) == ['loudness']


# -- on_drop and merge (Task 5 fix round 1) -------------------------------


def _dropping(registry, kind, dropped, build=None, **kwargs):
    registry.register(
        _spec(
            kind,
            build=build or (lambda options: lambda: None),
            on_drop=lambda options: dropped.append(dict(options)),
            **kwargs,
        )
    )


def test_a_removed_run_is_dropped(registry):
    dropped = []
    _dropping(registry, 'dropme', dropped)
    rig = Rig()
    rig.tasks = [doctor_task()]
    out = rig.coord.request('dropme', None, options={'files': ['a']})
    assert out['state'] == 'waiting'
    assert rig.coord.remove(out['run_id'])
    assert dropped == [{'files': ['a']}]


def test_a_run_that_fails_at_its_turn_is_dropped(registry):
    dropped = []

    def build(options):
        def start():
            raise RuntimeError('slskd_off')

        return start

    _dropping(registry, 'dropme', dropped, build=build)
    rig = Rig()
    rig.tasks = [doctor_task()]
    rig.coord.request('dropme', None, options={'files': ['a']})
    rig.tasks = []
    rig.coord.tick()
    assert dropped == [{'files': ['a']}]


def test_a_run_that_cannot_be_built_is_dropped(registry):
    dropped = []

    def build(options):
        raise CannotRebuild('gone')

    _dropping(registry, 'dropme', dropped, build=build)
    rig = Rig()
    rig.tasks = [doctor_task()]
    rig.coord.request('dropme', None, options={'files': ['a']})
    rig.tasks = []
    rig.coord.tick()
    assert dropped == [{'files': ['a']}]


def test_a_skipped_dependent_is_dropped(registry):
    dropped = []
    _dropping(registry, 'dropme', dropped, after=('doctor_formats',))
    rig = Rig()
    out = rig.coord.request('doctor_formats', lambda: None)
    assert out['state'] == 'running'
    rig.coord.request('dropme', None, options={'files': ['a']})
    rig.tasks = [formats_task()]
    rig.coord.tick()
    rig.tasks = [formats_task('failed')]
    rig.coord.tick()
    assert dropped == [{'files': ['a']}]


def test_an_immediate_start_that_fails_is_dropped(registry):
    dropped = []

    def build(options):
        def start():
            raise RuntimeError('refused')

        return start

    _dropping(registry, 'dropme', dropped, build=build)
    rig = Rig()
    with pytest.raises(RuntimeError):
        rig.coord.request('dropme', None, options={'files': ['a']})
    assert dropped == [{'files': ['a']}]


def test_a_run_that_starts_is_not_dropped(registry):
    dropped = []
    _dropping(registry, 'dropme', dropped)
    rig = Rig()
    rig.tasks = [doctor_task()]
    rig.coord.request('dropme', None, options={'files': ['a']})
    rig.tasks = []
    rig.coord.tick()
    assert dropped == []


def test_a_failing_on_drop_is_only_logged(registry):
    def boom(options):
        raise OSError('disk')

    registry.register(
        _spec('dropme', build=lambda o: lambda: None, on_drop=boom)
    )
    rig = Rig()
    rig.tasks = [doctor_task()]
    out = rig.coord.request('dropme', None)
    assert rig.coord.remove(out['run_id'])


def test_a_second_request_merges_its_options_into_the_waiting_run(
    registry, tmp_path
):
    def merge(old, new):
        return {'files': old['files'] + new['files']}

    registry.register(
        _spec('merged', build=lambda o: lambda: None, merge=merge)
    )
    path = tmp_path / 'maintenance.json'
    rig = Rig(path)
    rig.tasks = [doctor_task()]
    first = rig.coord.request('merged', None, options={'files': ['a']})
    second = rig.coord.request('merged', None, options={'files': ['b']})
    assert first['run_id'] == second['run_id']
    (run,) = rig.coord.view()['waiting']
    assert run['options'] == {'files': ['a', 'b']}
    saved = json.loads(path.read_text(encoding='utf-8'))
    assert saved['waiting'][0]['options'] == {'files': ['a', 'b']}


def test_a_scheduled_request_merges_nothing(registry):
    calls = []
    registry.register(
        _spec(
            'merged',
            build=lambda o: lambda: None,
            merge=lambda old, new: calls.append(1) or old,
        )
    )
    rig = Rig()
    rig.tasks = [doctor_task()]
    rig.coord.request('merged', None, options={'files': ['a']})
    rig.coord.request(
        'merged', None, options={'files': ['b']}, scheduled=True
    )
    assert calls == []


def test_scheduled_start_without_coordinator_keeps_off_the_loop(
    monkeypatch, registry
):
    import asyncio  # noqa: PLC0415
    import threading  # noqa: PLC0415

    threads = []
    registry.register(
        _spec(
            'blocking',
            lambda options: lambda: threads.append(threading.get_ident()),
            on_loop=False,
        )
    )
    monkeypatch.setattr(coordinator_module, 'coordinator', None)

    async def due():
        out = gate.queue_scheduled_or_start('blocking', {})
        await out
        return threading.get_ident()

    loop_thread = asyncio.run(due())
    assert len(threads) == 1
    assert threads[0] != loop_thread


def test_scheduled_start_without_coordinator_on_the_loop_kind(
    monkeypatch, registry
):
    registry.register(_spec('onloop', lambda options: lambda: 'started'))
    monkeypatch.setattr(coordinator_module, 'coordinator', None)
    assert gate.queue_scheduled_or_start('onloop', {}) == 'started'


# -- Round 2: "stopped by a restart" rows let go too ---------------------


def test_a_new_request_lets_go_of_the_interrupted_row_it_replaces(
    registry, tmp_path
):
    dropped = []
    _dropping(registry, 'dropme', dropped)
    path = tmp_path / 'maintenance.json'
    path.write_text(
        json.dumps({
            'interrupted': [
                {
                    'run_id': 'old',
                    'kind': 'dropme',
                    'options': {'files': ['a']},
                }
            ]
        }),
        encoding='utf-8',
    )
    rig = Rig(path)
    rig.tasks = [doctor_task()]
    rig.coord.request('dropme', None, options={'files': ['b']})
    assert rig.coord.view()['interrupted'] == []
    assert dropped == [{'files': ['a']}]


def test_an_interrupted_row_replaced_by_a_newer_one_is_let_go(registry):
    dropped = []

    def build(options):
        raise CannotRebuild('gone')

    _dropping(registry, 'dropme', dropped, build=build, unique=False)
    rig = Rig()
    rig.tasks = [doctor_task()]
    first = rig.coord.request('dropme', None, options={'files': ['a']})
    rig.coord.request('dropme', None, options={'files': ['a']})
    rig.tasks = []
    rig.coord.tick()  # neither can be built: the second takes the row
    (row,) = rig.coord.view()['interrupted']
    assert row['run_id'] != first['run_id']
    # Each was let go when it could not be built; the first again when
    # the second took its row (on_drop must not mind).
    assert dropped == [{'files': ['a']}] * 3


def test_rows_of_a_kind_that_is_not_unique_are_kept_per_run(registry):
    dropped = []

    def build(options):
        raise CannotRebuild('gone')

    _dropping(
        registry,
        'many',
        dropped,
        build=build,
        unique=False,
        slot=lambda options: options.get('file'),
    )
    rig = Rig()
    for name in ('a', 'b'):
        rig.tasks = [doctor_task()]
        rig.coord.request('many', None, options={'file': name})
        rig.tasks = []
        rig.coord.tick()
    rows = rig.coord.view()['interrupted']
    assert sorted(r['options']['file'] for r in rows) == ['a', 'b']
    dropped.clear()
    rig.tasks = [doctor_task()]
    rig.coord.request('many', None, options={'file': 'a'})
    rows = rig.coord.view()['interrupted']
    assert [r['options']['file'] for r in rows] == ['b']
    assert dropped == [{'file': 'a'}]


# -- Final fixes: quick jobs, build errors, saved file ---------------------


def test_a_quick_job_that_ends_between_ticks_is_finished_at_once():
    rig = Rig(used=0.5)  # one slot
    # An older health check is still reported: it is not this run's.
    rig.tasks = [doctor_task('failed', key='doctor:old')]

    def quick():
        # The job begins and ends before the next tick reads the sources.
        rig.tasks = [doctor_task('done', key='doctor:new')]

    started = []
    rig.coord.request('doctor_health', quick)
    rig.coord.request('loudness', lambda: started.append('loudness'))
    rig.now += 3  # one tick later, well inside the grace period
    rig.coord.tick()
    (health,) = [
        h for h in rig.coord.view()['history'] if h['kind'] == 'doctor_health'
    ]
    assert health['state'] == 'done'
    assert started == ['loudness']


def test_a_quick_job_keeps_its_real_end_state():
    rig = Rig(used=0.5)

    def quick():
        task = doctor_task('failed', key='doctor:new')
        task.error = 'boom'
        rig.tasks = [task]

    rig.coord.request('doctor_health', quick)
    rig.now += 3
    rig.coord.tick()
    (health,) = rig.coord.view()['history']
    assert health['state'] == 'failed'
    assert health['error'] == 'boom'


def test_an_older_finished_task_is_not_taken_for_the_run():
    rig = Rig(used=0.5)
    rig.tasks = [doctor_task('failed', key='doctor:old')]
    rig.coord.request('doctor_health', lambda: None)
    rig.now += 3
    rig.coord.tick()
    view = rig.coord.view()
    assert view['history'] == []
    assert [r['kind'] for r in view['running']] == ['doctor_health']
    rig.now += 30
    rig.coord.tick()
    assert rig.coord.view()['history'][0]['state'] == 'done'


def test_a_quick_failed_prereq_still_skips_its_dependent(registry):
    registry.register(_with_after('doctor_convert', ('doctor_formats',)))
    rig = Rig(used=0.5)
    started = []

    def quick():
        rig.tasks = [formats_task('failed')]

    out = rig.coord.request('doctor_formats', quick)
    assert out['state'] == 'running'
    rig.coord.request(
        'doctor_convert', lambda: started.append('doctor_convert')
    )
    rig.now += 3
    rig.coord.tick()
    by_kind = {h['kind']: h for h in rig.coord.view()['history']}
    assert by_kind['doctor_formats']['state'] == 'failed'
    assert by_kind['doctor_convert']['state'] == 'skipped'
    assert started == []


def test_view_lists_a_started_run_before_its_task_is_seen():
    rig = Rig(used=0.5)
    rig.coord.request('doctor_health', lambda: None)
    (running,) = rig.coord.view()['running']
    assert running['kind'] == 'doctor_health'
    assert running['task_key'] is None
    rig.tasks = [doctor_task()]
    rig.coord.tick()
    (running,) = rig.coord.view()['running']
    assert running['task_key'] == 'doctor:1'


def test_a_key_error_inside_a_start_is_a_failure_not_a_stop(registry):
    def build(options):
        def start():
            raise KeyError('inside the job')

        return start

    registry.register(_spec('boom', build=build))
    rig = Rig(used=0.5)
    rig.tasks = [doctor_task()]
    rig.coord.request('boom', None)
    rig.tasks = []
    rig.coord.tick()
    view = rig.coord.view()
    assert view['interrupted'] == []
    assert view['history'][0]['kind'] == 'boom'
    assert view['history'][0]['state'] == 'failed'


def test_a_loaded_run_that_started_once_is_not_called_stopped_by_restart(
    tmp_path, registry
):
    path = tmp_path / 'maintenance.json'
    tries = []

    def build(options):
        tries.append(1)
        if len(tries) == 1:
            def not_ready():
                raise NotReady

            return not_ready
        raise CannotRebuild('gone now')

    registry.register(_spec('late', build=build))
    first = Rig(path=path, used=0.9)
    first.coord.request('late', None)
    rig = Rig(path=path)
    rig.now += 31  # past the resume grace
    rig.coord.tick()  # built, not ready: back in line
    assert _waiting_kinds(rig) == ['late']
    # A second request joins it and drops its kept start: rebuilt later.
    rig.coord._starts.clear()
    rig.now += 3
    rig.coord.tick()
    (row,) = rig.coord.view()['interrupted']
    assert row['kind'] == 'late'
    rig.now += 200
    rig.coord.tick()
    titles = [t for t, _x in _maintenance(rig)]
    assert 'Could not start: Late' in titles
    assert not any(t.startswith('Stopped by a restart') for t in titles)


def test_a_saved_run_with_bad_options_still_loads(tmp_path, registry):
    # Like Replace audio: its slot reads the options.
    registry.register(
        _spec(
            'replace_audio',
            unique=False,
            slot=lambda options: options.get('file'),
        )
    )
    path = tmp_path / 'maintenance.json'
    path.write_text(
        json.dumps({
            'waiting': [
                {'run_id': 'a', 'kind': 'replace_audio', 'options': 'x'},
                {'run_id': 'b', 'kind': 'doctor_health', 'options': [1]},
                {'run_id': 'c', 'kind': 'loudness'},
            ],
            'interrupted': [
                {'run_id': 'd', 'kind': 'replace_audio', 'options': 5}
            ],
        })
    )
    rig = Rig(path=path)
    view = rig.coord.view()
    assert [r['run_id'] for r in view['waiting']] == ['a', 'b', 'c']
    assert all(r['options'] == {} for r in view['waiting'])
    assert [r['run_id'] for r in view['interrupted']] == ['d']
    assert rig.coord._path == path  # the queue is there


def test_a_refused_start_keeps_a_readable_reason_and_its_code(registry):
    from fastapi import HTTPException  # noqa: PLC0415

    def coded(options):
        raise HTTPException(400, detail={'code': 'formats_none'})

    def worded(options):
        raise HTTPException(409, detail='An analysis is already running')

    registry.register(_spec('coded', build=coded))
    registry.register(_spec('worded', build=worded))
    rig = Rig(used=0.5)
    rig.tasks = [doctor_task()]
    rig.coord.request('coded', None)
    rig.coord.request('worded', None)
    rig.tasks = []
    rig.coord.tick()
    by_kind = {h['kind']: h for h in rig.coord.view()['history']}
    assert by_kind['coded']['state'] == 'failed'
    assert by_kind['coded']['error'] == 'formats_none'
    assert by_kind['coded']['error_code'] == 'formats_none'
    assert by_kind['worded']['error'] == 'An analysis is already running'
    assert 'error_code' not in by_kind['worded']


# -- Round 2: matching only what is surely the run's own task --------------


def test_a_source_that_failed_at_the_start_does_not_make_an_old_task_match():
    from downtify.integrations.notifications import TaskList  # noqa: PLC0415

    old = doctor_task('failed', key='doctor:old')
    reads = {'broken': True}

    def sources():
        if reads['broken']:
            # The Doctor's source raised: its old task is not in the list.
            return TaskList([], failed_kinds={'doctor'})
        return TaskList([old])

    now = [1000.0]
    coord = Coordinator(
        sources=sources,
        settings=lambda: {'memory_budget_gb': 1},
        read=lambda: MemoryReading(int(0.5 * GB), None, None, 'x'),
        clock=lambda: now[0],
        emit=lambda e, t, x: None,
    )
    out = coord.request('doctor_health', lambda: None)
    assert out['state'] == 'running'
    reads['broken'] = False
    now[0] += 3
    coord.tick()
    # The old failed check is not taken for this run: it waits the grace.
    assert coord.view()['history'] == []
    now[0] += 30
    coord.tick()
    assert coord.view()['history'][0]['state'] == 'done'


def test_the_failed_sources_survive_the_cached_reading():
    from downtify.integrations.notifications import TaskList  # noqa: PLC0415

    coord = Coordinator(
        sources=lambda: TaskList([], failed_kinds={'doctor'}),
        settings=lambda: {'memory_budget_gb': 1},
        read=lambda: MemoryReading(int(0.5 * GB), None, None, 'x'),
        clock=lambda: 1000.0,
        emit=lambda e, t, x: None,
    )
    coord.refresh()
    coord.request('doctor_health', lambda: None, use_cache=True)
    (live,) = coord._live.values()
    assert live.blind is True


def test_a_quick_upgrade_run_never_takes_the_scans_task():
    rig = Rig(used=0.5)

    def quick():
        # A scan's task turns up (finished) before the run's own does.
        rig.tasks = [
            Task(
                key='upgrade:8:scan',
                kind='upgrade',
                title='Library upgrade scan',
                state='done',
            )
        ]

    rig.coord.request('upgrade_run', quick)
    rig.now += 3
    rig.coord.tick()
    view = rig.coord.view()
    assert view['history'] == []
    (running,) = view['running']
    assert running['task_key'] is None
    rig.tasks.append(upgrade_task('failed'))  # upgrade:7:run
    rig.now += 3
    rig.coord.tick()
    assert rig.coord.view()['history'][0]['state'] == 'failed'


def test_an_upgrade_scan_never_takes_the_runs_task():
    rig = Rig(used=0.5)

    def quick():
        rig.tasks = [upgrade_task('done')]  # upgrade:7:run

    rig.coord.request('upgrade_scan', quick)
    rig.now += 3
    rig.coord.tick()
    assert rig.coord.view()['history'] == []


# ── What Focus asks ─────────────────────────────────────────────────────


def test_idle_counts_waiting_running_and_heavy_tasks():
    rig = Rig(used=0.9)  # held: nothing starts
    assert not rig.coord.idle()  # nothing read yet
    rig.coord.tick()
    assert rig.coord.idle()
    out = rig.coord.request('loudness', lambda: None)
    assert not rig.coord.idle()
    assert not rig.coord.working()
    rig.coord.remove(out['run_id'])
    assert rig.coord.idle()
    # A heavy job without a run of its own counts too.
    rig.tasks = [doctor_task()]
    rig.now += 100
    rig.coord.tick()
    assert not rig.coord.idle()
    assert rig.coord.working()


def test_a_started_job_is_working_before_its_task_is_seen():
    rig = Rig()
    rig.coord.tick()
    rig.coord.request('loudness', lambda: None)
    assert rig.coord.working()
    assert not rig.coord.idle()


def test_not_idle_while_a_resumed_run_waits_for_its_task(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path)
    rig.coord.request('loudness', lambda: None)
    again = Rig(path=path)
    for _ in range(10):  # up to 30 s after the restart
        again.coord.tick()
        assert not again.coord.idle()
        again.now += 2.9


def test_take_ended_gives_each_end_once():
    rig = Rig()
    rig.coord.request('doctor_health', lambda: None)
    rig.tasks = [doctor_task()]
    rig.coord.tick()
    assert rig.coord.take_ended() == []

    # The job ends, and in the same tick the next one fails to start.
    def bad():
        raise RuntimeError('nothing scanned')

    rig.coord.request('loudness', bad)
    rig.tasks = [doctor_task('done')]
    rig.coord.tick()
    assert rig.coord.take_ended() == ['done', 'failed']
    assert rig.coord.take_ended() == []


def test_take_ended_counts_skipped_but_not_interrupted(tmp_path, monkeypatch):
    rig = Rig(used=0.9)

    def bad():
        raise RuntimeError('no')

    rig.coord.request('doctor_formats', bad)
    rig.coord.request('doctor_convert', lambda: None, options={})
    rig.used = 0.1
    rig.now += 100
    rig.coord.tick()
    assert rig.coord.take_ended() == ['failed', 'skipped']

    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('loudness', lambda: None)
    rig = Rig(path=path)

    def gone(*_args):
        raise CannotRebuild('no options')

    monkeypatch.setattr(rig.coord, '_build', gone)
    rig.coord.tick()
    assert rig.coord.view()['interrupted']
    assert rig.coord.take_ended() == []
    assert rig.coord.idle()


def test_paused_job_is_the_one_holding_the_turn():
    rig = Rig()
    paused = Task(
        key='upgrade:1:run',
        kind='upgrade',
        title='Library upgrade',
        state='running',
        step_key='paused',
    )
    assert rig.coord.paused_job() is None
    rig.tasks = [paused]
    rig.coord.tick()
    assert rig.coord.paused_job() == HEAVY_KINDS['upgrade_run'].title
    # Another job at work: the turn is not held for nothing.
    rig.tasks = [paused, doctor_task()]
    rig.coord.tick()
    assert rig.coord.paused_job() is None
    rig.tasks = [dataclasses.replace(paused, step_key='')]
    rig.coord.tick()
    assert rig.coord.paused_job() is None


def test_paused_says_whether_the_line_is_paused():
    rig = Rig()
    assert rig.coord.paused is False
    rig.coord.set_paused(True)
    assert rig.coord.paused is True
    assert rig.coord.pause_changes == 1
