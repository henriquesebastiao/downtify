"""The Maintenance page's API and the start routes that take turns."""

from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from downtify.auth.core import ADMIN, rule_for
from downtify.core import paths as core_paths
from downtify.integrations import notifications
from downtify.library import catalog_worker
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import gate
from downtify.maintenance.coordinator import Coordinator
from downtify.maintenance.memory import MemoryReading
from downtify.playlists import cover_upgrade
from downtify.services import access
from downtify.services import state as app_state
from downtify.upgrade import store as upgrade_store
from downtify.web import app as web_app
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import low_bitrate as low_bitrate_routes
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import notifications as notification_routes

GB = 1024**3


class Rig:
    def __init__(self, reading: MemoryReading):
        self.reading = reading
        self.now = 1000.0
        self.events: list[tuple[str, str, str]] = []
        self.coord = Coordinator(
            sources=notification_routes.maintenance_tasks,
            settings=lambda: {'memory_budget_gb': 1},
            read=lambda: self.reading,
            clock=lambda: self.now,
            emit=lambda e, t, x: self.events.append((e, t, x)),
        )


class FakeRunner:
    """Stands in for the Library upgrade runner."""

    def __init__(self, state: str = 'idle'):
        self.state = state
        self.scans: list = []

    def status(self):
        if self.state == 'idle':
            return {'state': 'idle', 'run': None}
        return {
            'state': self.state,
            'run': {'id': 7, 'categories': ['art']},
            'scan': {'scanned': 3, 'total': 10},
            'counts': {},
        }

    def start_scan(self, options):
        self.scans.append(options)
        return {'state': 'scanning'}

    def busy(self):
        return self.state in {'scanning', 'running'}

    def start(self, categories):
        self.scans.append(categories)
        return {'state': 'running'}


@pytest.fixture
def rig(monkeypatch):
    rig = Rig(MemoryReading(int(0.5 * GB), None, None, 'cgroup2'))
    monkeypatch.setattr(coordinator_module, 'coordinator', rig.coord)
    return rig


@pytest.fixture
def client(tmp_path, monkeypatch):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html>Downtify</html>')
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', tmp_path / 'downloads')
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path / 'data')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    for name in ('auth', 'activity', 'identity', 'downloader', 'settings'):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name)
        )
    monkeypatch.setattr(doctor_routes, '_job', {})
    monkeypatch.setattr(doctor_routes, '_last', {})
    monkeypatch.setattr(app_state.state, 'upgrade_runner', FakeRunner())
    monkeypatch.setattr(app_state.state, 'loudness_analyzer', None)
    monkeypatch.setattr(low_bitrate_routes, '_searches', {})
    client = TestClient(web_app.build_app(), base_url='http://testserver')
    response = client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    assert response.status_code == 200, response.text
    return client


def test_view_without_memory_reading(client, rig):
    rig.reading = MemoryReading(None, None, None, 'unknown')
    rig.coord.refresh()
    out = client.get('/api/maintenance')
    assert out.status_code == 200
    body = out.json()
    assert body['memory']['source'] == 'unknown'
    assert body['memory']['budget'] is None
    assert body['running'] == []
    assert [s['kind'] for s in body['startable'] if s['can_start']] == [
        'doctor_health',
        'doctor_formats',
        'doctor_broken',
        'loudness',
        'cover_upgrade',
    ]


def test_view_lists_running_waiting_and_other_sources(
    client, rig, monkeypatch
):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {
            'id': 'abc',
            'kind': 'health',
            'state': 'running',
            'progress': {'done': 2, 'total': 8, 'step': 'library'},
        },
    )
    monkeypatch.setattr(
        notification_routes.wanted_routes,
        '_job',
        {'id': 'w1', 'running': True, 'kind': 'check', 'done': 1, 'total': 4},
    )
    waited = client.post('/api/library/upgrade/scan', json={})
    assert waited.status_code == 202
    rig.coord.refresh()
    body = client.get('/api/maintenance').json()
    assert set(body) == {
        'checked_at',
        'memory',
        'recommendation',
        'running',
        'waiting',
        'interrupted',
        'history',
        'startable',
    }
    assert set(body['memory']) == {
        'used',
        'limit',
        'machine',
        'source',
        'budget',
        'level',
        'setting_gb',
    }
    by_key = {r['key']: r for r in body['running']}
    assert by_key['doctor:abc']['heavy'] is True
    assert by_key['doctor:abc']['kind'] == 'doctor_health'
    assert by_key['doctor:abc']['screen'] == 'Settings'
    assert by_key['wanted:w1']['heavy'] is False
    assert body['waiting'] == [
        {
            'run_id': waited.json()['run_id'],
            'kind': 'upgrade_scan',
            'title': 'Library upgrade scan',
            'position': 1,
            'screen': 'Upgrade',
        }
    ]
    assert body['recommendation']['gb'] >= 1
    assert body['recommendation']['parts'][0] == {'key': 'base', 'mib': 340}


def test_start_unknown_kind_404(client, rig):
    assert client.post('/api/maintenance/start/nope').status_code == 404
    # A kind that needs options is not started from here.
    assert (
        client.post('/api/maintenance/start/upgrade_scan').status_code == 404
    )


def test_start_known_kind_goes_through_the_coordinator(
    client, rig, monkeypatch
):
    started = []
    monkeypatch.setattr(
        doctor_routes,
        '_start',
        lambda kind, work: started.append(kind) or {'kind': kind},
    )
    out = client.post('/api/maintenance/start/doctor_health')
    assert out.status_code == 200
    assert out.json() == {'kind': 'health'}
    assert started == ['health']
    assert [r['kind'] for r in rig.coord.view()['running']] == [
        'doctor_health'
    ]


def test_upgrade_scan_waits_while_doctor_health_runs(client, rig, monkeypatch):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'health', 'state': 'running'},
    )
    runner = app_state.state.upgrade_runner
    out = client.post('/api/library/upgrade/scan', json={})
    assert out.status_code == 202
    body = out.json()
    assert body['waiting'] is True
    assert body['position'] == 1
    assert body['run_id']
    assert runner.scans == []
    # The Doctor ends: the next tick gives the scan its turn.
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert len(runner.scans) == 1


def test_upgrade_scan_starts_at_once_with_its_old_answer(client, rig):
    out = client.post('/api/library/upgrade/scan', json={})
    assert out.status_code == 200
    assert out.json() == {'state': 'scanning'}


def test_upgrade_scan_without_coordinator_is_as_before(client, monkeypatch):
    monkeypatch.setattr(coordinator_module, 'coordinator', None)
    out = client.post('/api/library/upgrade/scan', json={})
    assert out.status_code == 200
    assert out.json() == {'state': 'scanning'}


def test_immediate_start_error_reaches_the_client(client, rig):
    class Refusing(FakeRunner):
        def start_scan(self, options):  # noqa: PLR6301
            raise RuntimeError('A scan is already running')

    app_state.state.upgrade_runner = Refusing()
    out = client.post('/api/library/upgrade/scan', json={})
    assert out.status_code == 409
    assert out.json()['detail'] == 'A scan is already running'


def test_doctor_busy_stays_a_409(client, rig, monkeypatch):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'slskd', 'state': 'running'},
    )
    out = client.post('/api/doctor/scan')
    assert out.status_code == 409
    assert out.json()['detail'] == {'code': 'doctor_busy'}


def test_slskd_scan_never_waits(client, rig, monkeypatch):
    app_state.state.upgrade_runner = FakeRunner('scanning')
    started = []
    monkeypatch.setattr(
        doctor_routes,
        '_start',
        lambda kind, work: started.append(kind) or {'kind': kind},
    )
    out = client.post('/api/doctor/slskd/scan')
    assert out.status_code == 200
    assert out.json() == {'kind': 'slskd'}
    assert started == ['slskd']
    assert rig.coord.view()['waiting'] == []


def test_every_maintenance_source_also_notifies():
    assert set(notification_routes.MAINTENANCE_SOURCES) == set(
        notification_routes.SOURCES
    )
    assert {'loudness', 'low_bitrate', 'youtube_upgrade'} <= set(
        notification_routes.SOURCES
    )
    assert {'loudness', 'low_bitrate', 'youtube_upgrade'} <= set(
        notifications.TASKS
    )


def _loudness(monkeypatch, report):
    runner = SimpleNamespace(run_report=lambda: report)
    monkeypatch.setattr(app_state.state, 'loudness_analyzer', runner)


def test_loudness_task_runs_then_finishes(monkeypatch):
    _loudness(monkeypatch, None)
    assert notification_routes.loudness_tasks() == []
    run = {'id': 'r1', 'active': True, 'total': 10, 'done': 3, 'failed': 1}
    _loudness(monkeypatch, run)
    (task,) = notification_routes.loudness_tasks()
    assert (task.kind, task.state, task.done, task.total) == (
        'loudness',
        'running',
        4,
        10,
    )
    assert task.title.startswith('Loudness')
    _loudness(
        monkeypatch,
        {**run, 'active': False, 'done': 9, 'failed': 1, 'pending': 0},
    )
    (done,) = notification_routes.loudness_tasks()
    assert (done.key, done.state) == (task.key, 'done')
    assert dict(done.summary) == {'Measured': '9', 'Failed': '1'}


def test_a_paused_loudness_scan_is_stopped(monkeypatch):
    _loudness(
        monkeypatch,
        {
            'id': 'r1',
            'active': False,
            'total': 10,
            'done': 4,
            'failed': 0,
            'pending': 6,
            'stop_asked': True,
        },
    )
    (task,) = notification_routes.loudness_tasks()
    assert task.state == 'stopped'
    assert dict(task.summary)['Left'] == '6'


def _search_run(monkeypatch, searches, files):
    monkeypatch.setattr(low_bitrate_routes, '_searches', searches)
    monkeypatch.setattr(low_bitrate_routes, '_search_run', None)
    low_bitrate_routes._join_search_run(files)


def test_low_bitrate_search_runs_then_says_what_it_found(monkeypatch):
    monkeypatch.setattr(low_bitrate_routes, '_search_run', None)
    assert notification_routes.low_bitrate_tasks() == []
    searches = {
        'a.mp3': {'state': 'searching'},
        'b.mp3': {'state': 'queued'},
    }
    _search_run(monkeypatch, searches, ['a.mp3', 'b.mp3'])
    (task,) = notification_routes.low_bitrate_tasks()
    assert (task.kind, task.state, task.done, task.total) == (
        'low_bitrate',
        'running',
        0,
        2,
    )
    assert task.title.startswith('Low bitrate')
    searches['a.mp3'] = {'state': 'done', 'candidates': [{'id': 'x'}]}
    low_bitrate_routes._searched('a.mp3', 'found')
    # Files asked for while a search runs join it.
    searches['c.mp3'] = {'state': 'queued'}
    low_bitrate_routes._join_search_run(['c.mp3'])
    (task,) = notification_routes.low_bitrate_tasks()
    assert (task.state, task.done, task.total) == ('running', 1, 3)
    searches['b.mp3'] = {'state': 'done', 'candidates': []}
    low_bitrate_routes._searched('b.mp3', 'nothing')
    # c.mp3's search task never reported back: it counts by its state.
    searches['c.mp3'] = {'state': 'error', 'code': 'search_failed'}
    (done,) = notification_routes.low_bitrate_tasks()
    assert (done.key, done.state, done.done) == (task.key, 'done', 3)
    assert dict(done.summary) == {
        'Better copies found': '1',
        'Nothing better': '1',
        'Search failed': '1',
    }
    # The next request starts a new run.
    searches['d.mp3'] = {'state': 'queued'}
    low_bitrate_routes._join_search_run(['d.mp3'])
    (later,) = notification_routes.low_bitrate_tasks()
    assert later.key != task.key
    assert later.total == 1


def test_a_low_bitrate_search_where_everything_failed_fails(monkeypatch):
    searches = {'a.mp3': {'state': 'queued'}}
    _search_run(monkeypatch, searches, ['a.mp3'])
    searches['a.mp3'] = {'state': 'error', 'code': 'slskd_unreachable'}
    low_bitrate_routes._searched('a.mp3', 'failed')
    (task,) = notification_routes.low_bitrate_tasks()
    assert (task.state, task.error) == ('failed', 'slskd_unreachable')


def test_interrupted_runs_say_which_can_start(client, rig):
    rig.coord._interrupted = [
        {'run_id': 'r1', 'kind': 'doctor_health', 'state': 'interrupted'},
        {'run_id': 'r2', 'kind': 'upgrade_run', 'state': 'interrupted'},
    ]
    body = client.get('/api/maintenance').json()
    assert [(r['run_id'], r['can_start']) for r in body['interrupted']] == [
        ('r1', True),
        ('r2', False),
    ]
    assert client.delete('/api/maintenance/runs/r1').status_code == 200
    assert client.delete('/api/maintenance/runs/r1').status_code == 404


def test_memory_budget_setting_validated(client):
    def save(value):
        return client.post(
            '/api/settings/update', json={'memory_budget_gb': value}
        )

    assert save(-1).status_code == 400
    assert save('lots').status_code == 400
    assert save(2000).status_code == 400
    assert save(0).status_code == 200
    assert app_state.state.settings['memory_budget_gb'] == 0
    assert save(4.5).status_code == 200
    assert app_state.state.settings['memory_budget_gb'] == 4.5
    assert save(4.56).status_code == 200
    assert app_state.state.settings['memory_budget_gb'] == 4.6


def test_maintenance_routes_are_admin_only():
    assert rule_for('GET', '/api/maintenance') == ADMIN
    assert rule_for('POST', '/api/maintenance/start/loudness') == ADMIN
    assert rule_for('DELETE', '/api/maintenance/runs/x') == ADMIN


def test_maintenance_loop_ticks(monkeypatch):
    ticks = []

    class Coord:
        def tick(self):  # noqa: PLR6301
            ticks.append(1)
            if len(ticks) == 1:
                raise RuntimeError('boom')
            if len(ticks) >= 3:
                raise asyncio.CancelledError

    monkeypatch.setattr(coordinator_module, 'coordinator', Coord())
    monkeypatch.setattr(maintenance_routes, 'LOOP_SECONDS', 0)
    monkeypatch.setattr(maintenance_routes, 'refresh_song_count', lambda: None)

    async def go():
        with pytest.raises(asyncio.CancelledError):
            await maintenance_routes.maintenance_loop()

    asyncio.run(go())
    assert len(ticks) == 3


def test_page_loudness_start_measures_the_whole_library(
    client, rig, monkeypatch
):
    started = []

    class Runner:
        def start(self, files):  # noqa: PLR6301
            started.append(list(files))

        def status(self):  # noqa: PLR6301
            if not started:
                return {'active': False}
            return {'active': True, 'total': len(started[-1])}

    monkeypatch.setattr(app_state.state, 'loudness_analyzer', Runner())
    monkeypatch.setattr(
        access,
        'listing_for_request',
        lambda ctx: [{'file': 'a.mp3'}, {'file': 'b/c.mp3'}],
    )
    out = client.post('/api/maintenance/start/loudness')
    assert out.status_code == 200
    assert started == [['a.mp3', 'b/c.mp3']]


def test_low_bitrate_chunks_queued_together_are_all_searched(
    client, rig, monkeypatch
):
    # Another heavy job holds the only slot, so every chunk waits.
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'health', 'state': 'running'},
    )
    names = [f'song{i}.mp3' for i in range(6)]
    monkeypatch.setattr(low_bitrate_routes, '_pending', {})
    monkeypatch.setattr(low_bitrate_routes, '_slskd_ready', lambda: True)
    monkeypatch.setattr(
        low_bitrate_routes, '_entries', lambda: {n: {'file': n} for n in names}
    )
    searched = []

    async def search_task(files, entries, lossless):
        searched.extend(files)

    monkeypatch.setattr(low_bitrate_routes, '_search_task', search_task)
    monkeypatch.setattr(
        low_bitrate_routes.app_state,
        'spawn_task',
        lambda coro, name=None: (
            searched.extend(coro.cr_frame.f_locals['files']),
            coro.close(),
        ),
    )
    for chunk in (names[:2], names[2:4], names[4:]):
        out = client.post(
            '/api/library/low-bitrate/search', json={'files': chunk}
        )
        assert out.status_code == 202
        assert out.json()['waiting'] is True
    assert searched == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert sorted(searched) == sorted(names)
    assert low_bitrate_routes._pending == {}


def test_queued_doctor_jobs_wait_for_each_other(client, rig, monkeypatch):
    app_state.state.upgrade_runner = FakeRunner('scanning')
    started = []

    def start(kind, work):
        doctor_routes._job.clear()
        doctor_routes._job.update({
            'id': kind,
            'kind': kind,
            'state': 'running',
        })
        started.append(kind)
        return {'kind': kind}

    monkeypatch.setattr(doctor_routes, '_start', start)
    first = client.post('/api/doctor/scan')
    second = client.post('/api/doctor/broken/scan')
    assert (first.status_code, second.status_code) == (202, 202)
    # Room for two jobs at once; the Doctor still has room for one.
    app_state.state.upgrade_runner = FakeRunner()
    rig.reading = MemoryReading(int(0.1 * GB), None, None, 'cgroup2')
    rig.coord.tick()
    assert started == ['health']
    view = rig.coord.view()
    assert [r['kind'] for r in view['waiting']] == ['doctor_broken']
    assert view['history'] == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert started == ['health', 'broken']


def test_song_count_is_cached_not_read_by_the_page(client, rig, monkeypatch):
    calls = []
    monkeypatch.setattr(
        maintenance_routes,
        'list_library_entries',
        lambda ctx: calls.append(1) or [{}] * 3,
    )
    monkeypatch.setattr(maintenance_routes, '_songs_at', None)
    client.get('/api/maintenance')
    assert calls == []
    maintenance_routes.refresh_song_count(now=100.0)
    maintenance_routes.refresh_song_count(now=200.0)
    assert calls == [1]
    maintenance_routes.refresh_song_count(now=100.0 + 601)
    assert calls == [1, 1]


def test_page_queued_doctor_run_waits_while_the_doctor_is_busy(
    client, rig, monkeypatch
):
    app_state.state.upgrade_runner = FakeRunner('scanning')  # holds the slot
    started = []
    monkeypatch.setattr(
        doctor_routes,
        '_start',
        lambda kind, work: started.append(kind) or {'kind': kind},
    )
    out = client.post('/api/maintenance/start/doctor_health')
    assert out.status_code == 202
    # The slot frees, but an slskd check took the Doctor meanwhile.
    app_state.state.upgrade_runner = FakeRunner()
    doctor_routes._job.update({
        'id': 's1',
        'kind': 'slskd',
        'state': 'running',
    })
    rig.coord.tick()
    view = rig.coord.view()
    assert [r['kind'] for r in view['waiting']] == ['doctor_health']
    assert view['history'] == []
    assert started == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert started == ['health']


def test_get_is_quick_while_a_source_blocks(client, monkeypatch):
    release = threading.Event()
    entered = threading.Event()
    block = []

    def source():
        if block:
            entered.set()
            release.wait(10)
        return []

    coord = Coordinator(
        sources=source,
        settings=lambda: {},
        read=lambda: MemoryReading(None, None, None, 'unknown'),
    )
    monkeypatch.setattr(coordinator_module, 'coordinator', coord)
    # What the page used to call itself, now blocked too.
    monkeypatch.setattr(notification_routes, 'maintenance_tasks', source)
    coord.tick()  # a snapshot exists
    coord.touch()  # the page is open, so the tick reads the sources
    block.append(1)
    ticking = threading.Thread(target=coord.tick, daemon=True)
    ticking.start()
    try:
        assert entered.wait(5)  # a tick is stuck inside a source
        started = time.perf_counter()
        out = client.get('/api/maintenance')
        elapsed = time.perf_counter() - started
    finally:
        release.set()
        ticking.join(5)
    assert out.status_code == 200
    assert elapsed < 1.0
    assert out.json()['checked_at']


def test_get_serves_what_the_tick_read(client, rig):
    rig.coord.tick()
    assert client.get('/api/maintenance').json()['checked_at']


def test_request_does_not_call_sources_on_the_event_loop(monkeypatch):
    main = threading.get_ident()
    seen = []

    def source():
        seen.append(threading.get_ident())
        return []

    def read():
        seen.append(threading.get_ident())
        return MemoryReading(0, None, None, 'x')

    coord = Coordinator(
        sources=source, settings=lambda: {'memory_budget_gb': 1}, read=read
    )
    monkeypatch.setattr(coordinator_module, 'coordinator', coord)

    async def go():
        return await gate.run('doctor_health', lambda: {'ok': True})

    assert asyncio.run(go()) == {'ok': True}
    assert seen
    assert main not in seen


def test_request_on_the_loop_survives_a_hung_source(monkeypatch):
    release = threading.Event()
    first = []

    def source():
        if first:
            release.wait(10)
        first.append(1)
        return []

    coord = Coordinator(
        sources=source,
        settings=lambda: {'memory_budget_gb': 1},
        read=lambda: MemoryReading(0, None, None, 'x'),
    )
    coord.refresh()  # the last good reading
    monkeypatch.setattr(coordinator_module, 'coordinator', coord)
    monkeypatch.setattr(gate, 'REFRESH_TIMEOUT', 0.2)

    async def go():
        started = time.perf_counter()
        out = await gate.run('doctor_health', lambda: {'ok': True})
        return out, time.perf_counter() - started

    try:
        out, elapsed = asyncio.run(_with_release(go(), release))
    finally:
        release.set()
    assert out == {'ok': True}
    assert elapsed < 2


async def _with_release(coro, release):
    # The hung source's thread is let go once the request has answered,
    # so the loop can shut down.
    try:
        return await coro
    finally:
        release.set()


def test_lyrics_outcome_is_counted_by_the_database(tmp_path):
    db = upgrade_store.LibraryUpgradeDB(tmp_path / 'u.db')
    run = db.create_run(['lyrics'], {})
    db.add_jobs(
        run,
        [
            {'file': f'{n}.mp3', 'categories': ['lyrics', 'art']}
            for n in 'abcde'
        ]
        + [{'file': 'f.mp3', 'categories': ['art']}],
    )
    db.finish_job(run, 'a.mp3', upgrade_store.JOB_DONE, changed=['lyrics'])
    db.finish_job(run, 'b.mp3', upgrade_store.JOB_SKIPPED, changed=['art'])
    db.finish_job(run, 'c.mp3', upgrade_store.JOB_FAILED)
    db.finish_job(run, 'f.mp3', upgrade_store.JOB_DONE, changed=['lyrics'])
    assert upgrade_store.lyrics_outcome(db, run) == {
        'added': 1,
        'not_found': 1,
        'failed': 1,
        'pending': 2,
    }


def test_request_with_no_snapshot_and_a_hung_source_never_reads_on_the_loop(
    monkeypatch,
):
    release = threading.Event()
    main = threading.get_ident()
    seen = []

    def source():
        seen.append(threading.get_ident())
        release.wait(10)
        return []

    def read():
        seen.append(threading.get_ident())
        return MemoryReading(0, None, None, 'x')

    coord = Coordinator(
        sources=source, settings=lambda: {'memory_budget_gb': 1}, read=read
    )  # never refreshed: no snapshot
    monkeypatch.setattr(coordinator_module, 'coordinator', coord)
    monkeypatch.setattr(gate, 'REFRESH_TIMEOUT', 0.2)

    async def go():
        started = time.perf_counter()
        try:
            out = await gate.run('doctor_health', lambda: {'ok': True})
        finally:
            release.set()
        return out, time.perf_counter() - started

    out, elapsed = asyncio.run(go())
    assert out == {'ok': True}  # one slot: it starts at once
    assert elapsed < 2
    assert main not in seen


def test_second_upgrade_scan_or_start_is_refused_not_queued(client, rig):
    app_state.state.upgrade_runner = FakeRunner('scanning')
    for url in ('/api/library/upgrade/scan', '/api/library/upgrade/start'):
        out = client.post(url, json={})
        assert out.status_code == 409
        assert out.json()['detail'] == 'A library upgrade is already running'
    assert rig.coord.view()['waiting'] == []
    assert app_state.state.upgrade_runner.scans == []


def test_second_upgrade_is_refused_even_while_another_job_holds_the_turn(
    client, rig, monkeypatch
):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'health', 'state': 'running'},
    )
    app_state.state.upgrade_runner = FakeRunner('running')
    out = client.post('/api/library/upgrade/start', json={})
    assert out.status_code == 409
    assert rig.coord.view()['waiting'] == []


def test_second_loudness_start_is_refused_not_queued(client, rig, monkeypatch):
    class Runner:
        def start(self, files):  # noqa: PLR6301
            raise AssertionError('must not start')

        def status(self):  # noqa: PLR6301
            return {'active': True}

    monkeypatch.setattr(app_state.state, 'loudness_analyzer', Runner())
    for url in (
        '/api/library/loudness/start',
        '/api/maintenance/start/loudness',
    ):
        out = client.post(url)
        assert out.status_code == 409
        assert out.json()['detail'] == 'An analysis is already running'
    assert rig.coord.view()['waiting'] == []


def _lifespan_setup(monkeypatch, tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    (tmp_path / 'downloads').mkdir()
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', data)
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', tmp_path / 'downloads')
    monkeypatch.setattr(app_state, 'state', type(app_state.state)())
    monkeypatch.setattr(app_state, 'release_thread_pools', Mock())
    monkeypatch.setattr(web_app, 'start_catalog_worker', lambda: None)
    monkeypatch.setattr(catalog_worker, 'stop_catalog_worker', lambda: None)
    monkeypatch.setattr(web_app, '_warm_library_listing', lambda: None)
    monkeypatch.setattr(web_app, 'discovery_enabled', lambda: False)
    monkeypatch.setattr(app_state, '_shutdown_done', False)
    monkeypatch.setenv('DOWNTIFY_DISABLE_AUTH', '1')

    async def idle(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.setattr(web_app, 'update_check_loop', idle)
    monkeypatch.setattr(web_app, 'monitor_loop', idle)
    monkeypatch.setattr(web_app, 'reconcile_loop', idle)
    monkeypatch.setattr(coordinator_module, 'coordinator', None)


def test_a_bad_maintenance_file_does_not_stop_startup(monkeypatch, tmp_path):
    _lifespan_setup(monkeypatch, tmp_path)

    def boom():
        raise TypeError('bad file')

    monkeypatch.setattr(maintenance_routes, 'configure', boom)
    with TestClient(web_app.build_app()) as test_client:
        assert test_client.get('/api/queue/state').status_code == 200
        assert test_client.get('/api/maintenance').status_code == 503


def test_shutdown_resets_the_coordinator_and_loop(monkeypatch, tmp_path):
    _lifespan_setup(monkeypatch, tmp_path)
    (tmp_path / 'data' / 'maintenance.json').write_text('{"running": 5}')
    with TestClient(web_app.build_app()) as test_client:
        assert test_client.get('/api/queue/state').status_code == 200
        assert coordinator_module.coordinator is not None
    assert coordinator_module.coordinator is None
    assert gate._loop is None


def test_cover_task_while_it_runs(monkeypatch):
    monkeypatch.setattr(
        cover_upgrade.check,
        'status',
        lambda: {
            'state': 'running',
            'look_only': False,
            'phase': 'albums',
            'done': 5,
            'total': 9,
        },
    )
    (task,) = notification_routes.cover_tasks()
    assert (task.kind, task.done, task.total, task.step) == (
        'covers',
        5,
        9,
        'Album folders',
    )
    assert task.title.startswith('Covers')


def test_cover_task_reports_its_finish(monkeypatch):
    monkeypatch.setattr(
        cover_upgrade.check,
        'status',
        lambda: {
            'state': 'done',
            'look_only': True,
            'done': 9,
            'total': 9,
            'started_at': '2026-12-15T10:00:00+00:00',
            'counts': {'can_upgrade': 3, 'best': 5, 'none': 1, 'failed': 0},
        },
    )
    (task,) = notification_routes.cover_tasks()
    assert task.key == 'covers:2026-12-15T10:00:00+00:00'
    assert (task.state, task.step) == ('done', '')
    assert task.summary[0] == ('Could be bigger', '3')
    assert 'covers' in notification_routes.SOURCES


def test_cover_task_failure_says_why(monkeypatch):
    monkeypatch.setattr(
        cover_upgrade.check,
        'status',
        lambda: {'state': 'failed', 'error': 'disk gone', 'counts': {}},
    )
    (task,) = notification_routes.cover_tasks()
    assert (task.state, task.error) == ('failed', 'disk gone')


def test_no_cover_task_before_a_check(monkeypatch):
    monkeypatch.setattr(
        cover_upgrade.check, 'status', lambda: {'state': 'idle'}
    )
    assert notification_routes.cover_tasks() == []
