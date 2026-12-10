from downtify.integrations.notifications import Task
from downtify.maintenance.coordinator import (
    HEAVY_KINDS,
    Coordinator,
    NotReady,
)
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


def test_waiting_runs_become_interrupted_after_reload(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('doctor_health', lambda: None)
    again = Rig(path=path)
    interrupted = again.coord.view()['interrupted']
    assert [r['kind'] for r in interrupted] == ['doctor_health']
    assert again.coord.view()['waiting'] == []


def test_eta_from_recent_speed():
    rig = Rig()
    rig.tasks = [doctor_task(done=100, total=3100)]
    rig.coord.tick()
    rig.now += 120
    rig.tasks = [doctor_task(done=700, total=3100)]
    rig.coord.tick()
    assert rig.coord.eta_seconds('doctor:1', 700, 3100) == 480
    assert rig.coord.eta_seconds('nope', 1, 10) is None


def test_light_tasks_never_count_as_heavy():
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
    assert [r['run_id'] for r in view['interrupted']] == ['b']
    assert [r['run_id'] for r in view['history']] == ['i']
    path.write_text('[1, 2]')
    assert Rig(path=path).coord.view()['interrupted'] == []


def test_one_interrupted_run_per_kind_after_reload(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('doctor_health', lambda: None)
    for _ in range(3):
        rig = Rig(path=path, used=0.9)
        rig.coord.request('doctor_health', lambda: None)
    again = Rig(path=path)
    assert [r['kind'] for r in again.coord.view()['interrupted']] == [
        'doctor_health'
    ]


def test_start_again_drops_the_interrupted_row(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('doctor_health', lambda: None)
    rig.coord.request('loudness', lambda: None)
    again = Rig(path=path)
    assert len(again.coord.view()['interrupted']) == 2
    again.coord.request('doctor_health', lambda: 'ok')
    assert [r['kind'] for r in again.coord.view()['interrupted']] == [
        'loudness'
    ]


def test_a_job_that_resumes_by_itself_is_no_longer_interrupted(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('doctor_health', lambda: None)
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


def test_runs_a_restart_stopped_are_announced_once_after_a_while(tmp_path):
    path = tmp_path / 'maintenance.json'
    rig = Rig(path=path, used=0.9)
    rig.coord.request('doctor_health', lambda: None)
    rig.coord.request('loudness', lambda: None)
    again = Rig(path=path)
    again.coord.tick()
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
