"""The Maintenance page's API and the start routes that take turns."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from downtify.auth.core import ADMIN, rule_for
from downtify.core import paths as core_paths
from downtify.doctor import ai as doctor_ai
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
NOW_UTC = datetime(2020, 1, 1, tzinfo=timezone.utc)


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
        status = {
            'state': self.state,
            'run': {'id': 7, 'categories': ['art']},
            'scan': {'scanned': 3, 'total': 10},
            'counts': {},
        }
        if getattr(self, 'finalization_error', ''):
            status['finalization_error'] = self.finalization_error
        return status

    def start_scan(self, options):
        self.scans.append(options)
        return {'state': 'scanning'}

    def busy(self):
        return self.state in {'scanning', 'running'}

    def start(self, categories):
        self.scans.append(categories)
        return {'state': 'running'}

    def resume(self):
        self.scans.append('resume')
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
    maintenance_routes.forget_section_counts()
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
    # Since Task 5 the star ratings and the pictures pass start from the
    # page too (with the saved options). "Find formats" waits for formats
    # to be picked (none are by default).
    assert {s['kind'] for s in body['startable'] if s['can_start']} == {
        'doctor_health',
        'doctor_broken',
        'loudness',
        'ratings',
        'artist_art_sharpen',
        'cover_upgrade',
    }


def test_view_gives_the_cause_of_a_skipped_run(client, rig):
    """A skipped run says which job it needed and how that ended, so the
    page can say it in the reader's language; older rows have neither."""

    rig.coord._history = [
        {
            'run_id': 's1',
            'kind': 'doctor_convert',
            'state': 'skipped',
            'error': 'Find formats to convert stopped',
            'cause_kind': 'doctor_formats',
            'cause_state': 'stopped',
        },
        {'run_id': 'd1', 'kind': 'loudness', 'state': 'done'},
    ]
    skipped, done = client.get('/api/maintenance').json()['history']
    assert skipped['cause_kind'] == 'doctor_formats'
    assert skipped['cause_title'] == 'Find formats to convert'
    assert skipped['cause_state'] == 'stopped'
    assert done['cause_kind'] is None
    assert done['cause_title'] is None
    assert done['cause_state'] is None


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
        'paused',
        'held',
        'focus',
        'running',
        'waiting',
        'interrupted',
        'history',
        'startable',
        'sections',
        'usage',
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
    assert by_key['doctor:abc']['screen'] == 'Maintenance'
    assert by_key['wanted:w1']['heavy'] is False
    assert body['waiting'] == [
        {
            'run_id': waited.json()['run_id'],
            'kind': 'upgrade_scan',
            'title': 'Library upgrade scan',
            'position': 1,
            'screen': 'Maintenance',
            'section': 'library-upgrade',
        }
    ]
    assert body['recommendation']['gb'] >= 1
    assert body['recommendation']['parts'][0] == {'key': 'base', 'mib': 340}


def test_view_lists_a_started_run_whose_task_is_not_seen_yet(client, rig):
    """A job that began between two readings (or ended before one) is
    still on the board as running, with its board title."""

    rig.coord.request('doctor_formats', lambda: None)
    (running,) = client.get('/api/maintenance').json()['running']
    assert running['kind'] == 'doctor_formats'
    assert running['title'] == 'Find formats to convert'
    assert running['heavy'] is True
    assert running['screen'] == 'Maintenance'
    assert running['done'] == 0
    assert running['total'] == 0


def test_running_rows_carry_their_queue_run_id(client, rig, monkeypatch):
    """One run shows first as ``run:<id>`` and then under its task's key:
    both rows carry the same ``run_id``, so the page can tell it is one
    run (a section opens for it once)."""

    started = rig.coord.request('doctor_formats', lambda: None)
    (row,) = client.get('/api/maintenance').json()['running']
    assert row['key'] == f'run:{started["run_id"]}'
    assert row['run_id'] == started['run_id']
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {
            'id': 'f1',
            'kind': 'formats',
            'state': 'running',
            'progress': {'done': 1, 'total': 4},
        },
    )
    rig.coord.tick()  # sees the formats task running, and joins it
    (row,) = client.get('/api/maintenance').json()['running']
    assert row['key'] == 'doctor:f1'
    assert row['run_id'] == started['run_id']


def test_a_running_row_not_from_the_queue_has_no_run_id(
    client, rig, monkeypatch
):
    monkeypatch.setattr(
        notification_routes.wanted_routes,
        '_job',
        {'id': 'w1', 'running': True, 'kind': 'check', 'done': 1, 'total': 4},
    )
    rig.coord.refresh()
    (row,) = client.get('/api/maintenance').json()['running']
    assert row['key'] == 'wanted:w1'
    assert row['run_id'] is None


def test_a_paused_upgrade_row_says_it_is_paused(client, rig):
    """Paused by hand, the upgrade still holds the queue's turn (it stays
    in ``running``), and says so, so its section doesn't spin."""

    app_state.state.upgrade_runner = FakeRunner('paused')
    rig.coord.refresh()
    by_key = {
        r['key']: r for r in client.get('/api/maintenance').json()['running']
    }
    assert by_key['upgrade:7:run']['paused'] is True

    app_state.state.upgrade_runner = FakeRunner('running')
    rig.coord.refresh()
    by_key = {
        r['key']: r for r in client.get('/api/maintenance').json()['running']
    }
    assert by_key['upgrade:7:run']['paused'] is False


def test_running_row_has_the_board_title_and_a_step_key(
    client, rig, monkeypatch
):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {
            'id': 'b1',
            'kind': 'broken',
            'state': 'running',
            'progress': {'done': 3, 'total': 9, 'step': 'broken_decode'},
        },
    )
    rig.coord.refresh()
    (running,) = client.get('/api/maintenance').json()['running']
    # One title for the job: the same as in line and in Recent.
    assert running['title'] == 'Find broken songs'
    # The page says the step in the reader's language from its key.
    assert running['step_key'] == 'broken_decode'
    assert running['step'] == 'Decoding each song'


def test_an_unknown_doctor_step_is_not_shown_as_a_raw_key(monkeypatch):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {
            'id': 'b1',
            'kind': 'broken',
            'state': 'running',
            'progress': {'step': 'some_new_step'},
        },
    )
    (task,) = notification_routes.doctor_tasks()
    assert not task.step
    assert task.step_key == 'some_new_step'


def test_an_upgrade_run_task_is_shown_as_the_upgrade_not_its_scan(client, rig):
    app_state.state.upgrade_runner = FakeRunner('running')
    rig.coord.refresh()
    by_key = {
        r['key']: r for r in client.get('/api/maintenance').json()['running']
    }
    assert by_key['upgrade:7:run']['kind'] == 'upgrade_run'
    assert by_key['upgrade:7:run']['title'] == 'Library upgrade'


def test_view_gives_the_code_of_a_refused_start(client, rig):
    rig.coord._history = [
        {
            'run_id': 'f1',
            'kind': 'doctor_formats',
            'state': 'failed',
            'error': 'formats_none',
            'error_code': 'formats_none',
        }
    ]
    (row,) = client.get('/api/maintenance').json()['history']
    assert row['error_code'] == 'formats_none'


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


@pytest.fixture
def cover_starts(monkeypatch):
    """What each started cover check was asked for (its ``look_only``)."""

    started: list[bool] = []

    def start(prepare, *, look_only):
        started.append(look_only)
        return {'state': 'running', 'look_only': look_only}

    monkeypatch.setattr(cover_upgrade.check, 'start', start)
    return started


def test_cover_check_goes_through_the_coordinator(client, rig, cover_starts):
    out = client.post('/api/covers/check', json={'look_only': True})
    assert out.status_code == 200
    assert out.json() == {'state': 'running', 'look_only': True}
    assert cover_starts == [True]
    assert [r['kind'] for r in rig.coord.view()['running']] == [
        'cover_upgrade'
    ]


def test_page_cover_start_upgrades_the_covers(client, rig, cover_starts):
    out = client.post('/api/maintenance/start/cover_upgrade')
    assert out.status_code == 200
    assert out.json() == {'state': 'running', 'look_only': False}
    assert cover_starts == [False]


def test_cover_check_waits_while_the_doctor_runs(
    client, rig, monkeypatch, cover_starts
):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'health', 'state': 'running'},
    )
    out = client.post('/api/covers/check', json={'look_only': True})
    assert out.status_code == 202
    assert out.json()['waiting'] is True
    assert cover_starts == []
    # The Doctor ends: the next tick gives the check its turn, as asked.
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert cover_starts == [True]


def test_a_cover_check_is_rebuilt_from_its_saved_options(cover_starts):
    from downtify.maintenance import jobs  # noqa: PLC0415

    spec = jobs.get('cover_upgrade')
    assert spec.on_loop is False  # listing the library may block
    spec.build({'look_only': True})()
    spec.build({})()  # the Maintenance page: upgrade, as its button says
    assert cover_starts == [True, False]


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


def test_a_busy_doctor_makes_another_doctor_job_wait(client, rig, monkeypatch):
    # Since Task 5 every job takes its turn: a busy Doctor no longer
    # refuses another of its jobs, it waits in line (202).
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'slskd', 'state': 'running'},
    )
    out = client.post('/api/doctor/scan')
    _assert_waits(out, rig, 'doctor_health')


def test_the_same_doctor_job_running_is_still_a_409(client, rig, monkeypatch):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'health', 'state': 'running'},
    )
    out = client.post('/api/doctor/scan')
    assert out.status_code == 409
    assert out.json()['detail'] == {'code': 'doctor_busy'}
    assert _waiting(rig) == []


def test_the_same_doctor_job_waiting_answers_with_its_waiting_run(
    client, rig, monkeypatch
):
    _slot_held()
    first = client.post('/api/doctor/scan')
    _assert_waits(first, rig, 'doctor_health')
    again = client.post('/api/doctor/scan')
    _assert_waits(again, rig, 'doctor_health')
    assert again.json()['run_id'] == first.json()['run_id']
    assert _waiting(rig) == ['doctor_health']


def test_a_second_thorough_broken_scan_joins_the_waiting_one(
    client, rig, monkeypatch
):
    # A thorough scan needs ffmpeg, which a test machine may not have.
    monkeypatch.setattr(
        doctor_routes.downloader, 'can_decode_check', lambda: True
    )
    _slot_held()
    first = client.post('/api/doctor/broken/scan', json={'thorough': False})
    _assert_waits(first, rig, 'doctor_broken')
    again = client.post('/api/doctor/broken/scan', json={'thorough': True})
    assert again.json()['run_id'] == first.json()['run_id']
    (run,) = rig.coord.view()['waiting']
    assert run['options'] == {'thorough': True}


def test_a_second_formats_scan_joins_the_waiting_one(client, rig, monkeypatch):
    _slot_held()
    first = client.post('/api/doctor/formats/scan', json={'formats': ['wav']})
    _assert_waits(first, rig, 'doctor_formats')
    again = client.post(
        '/api/doctor/formats/scan', json={'formats': ['flac', 'wav']}
    )
    assert again.json()['run_id'] == first.json()['run_id']
    (run,) = rig.coord.view()['waiting']
    assert sorted(run['options']['formats']) == ['flac', 'wav']


def test_a_second_convert_joins_the_waiting_one(client, rig, monkeypatch):
    _slot_held()
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(
        doctor_routes, '_state', {'formats': {'a.wav', 'b.wav'}}
    )
    monkeypatch.setattr(doctor_routes, 'format_ffmpeg', lambda: 'ffmpeg')
    for name in ('a.wav', 'b.wav'):
        out = client.post(
            '/api/doctor/formats/convert', json={'files': [name]}
        )
        _assert_waits(out, rig, 'doctor_convert')
    (run,) = rig.coord.view()['waiting']
    assert run['options']['files'] == ['a.wav', 'b.wav']


def test_a_second_album_scan_takes_the_newer_scope(client, rig, monkeypatch):
    _slot_held()
    first = client.post('/api/doctor/albums/scan', json={'min_songs': 1})
    _assert_waits(first, rig, 'doctor_albums')
    client.post(
        '/api/doctor/albums/scan', json={'min_songs': 2, 'compilations': True}
    )
    (run,) = rig.coord.view()['waiting']
    assert run['options'] == {'min_songs': 2, 'compilations': True}


def test_a_doctor_repair_waits_while_another_doctor_job_runs(
    client, rig, monkeypatch
):
    # Not unique: a second choice made while one waits queues too.
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'broken', 'state': 'running'},
    )
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(
        doctor_routes, '_known_only', lambda section, files: files
    )
    for _ in range(2):
        out = client.post(
            '/api/doctor/broken/leftovers/clean', json={'files': ['a.mp3']}
        )
        _assert_waits(out, rig, 'doctor_leftovers_clean')
    assert _waiting(rig) == [
        'doctor_leftovers_clean',
        'doctor_leftovers_clean',
    ]


def test_maintenance_start_waits_while_the_doctor_is_busy(
    client, rig, monkeypatch
):
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'slskd', 'state': 'running'},
    )
    out = client.post('/api/maintenance/start/doctor_health')
    _assert_waits(out, rig, 'doctor_health')
    doctor_routes._job['kind'] = 'health'
    rig.coord.remove(out.json()['run_id'])
    same = client.post('/api/maintenance/start/doctor_health')
    assert same.status_code == 409
    assert same.json()['detail'] == {'code': 'doctor_busy'}


def test_a_busy_doctor_without_a_line_is_a_409(client, monkeypatch):
    monkeypatch.setattr(coordinator_module, 'coordinator', None)
    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'slskd', 'state': 'running'},
    )
    out = client.post('/api/doctor/scan')
    assert out.status_code == 409
    assert out.json()['detail'] == {'code': 'doctor_busy'}


def test_slskd_scan_takes_its_turn_like_every_doctor_job(
    client, rig, monkeypatch
):
    # Until Task 5 the slskd check never waited; now every library job
    # runs one at a time, so it waits for the running upgrade scan.
    app_state.state.upgrade_runner = FakeRunner('scanning')
    started = []
    monkeypatch.setattr(
        doctor_routes,
        '_start',
        lambda kind, work: started.append(kind) or {'kind': kind},
    )
    out = client.post('/api/doctor/slskd/scan')
    assert out.status_code == 202
    assert out.json()['waiting'] is True
    assert started == []
    assert [r['kind'] for r in rig.coord.view()['waiting']] == ['doctor_slskd']
    app_state.state.upgrade_runner = FakeRunner()
    rig.coord.tick()
    assert started == ['slskd']


def test_every_maintenance_source_also_notifies():
    # Every notification source is a maintenance source. Since Task 5 the
    # line also reads the jobs that have no notification setting yet
    # (Replace audio, low-bitrate replacements, sharpening pictures).
    assert set(notification_routes.SOURCES) <= set(
        notification_routes.MAINTENANCE_SOURCES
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
    # Memory is low, but only one job runs at a time.
    app_state.state.upgrade_runner = FakeRunner()
    rig.reading = MemoryReading(int(0.1 * GB), None, None, 'cgroup2')
    rig.coord.tick()
    assert started == ['health']
    view = rig.coord.view()
    assert [r['kind'] for r in view['waiting']] == ['doctor_broken']
    assert view['history'] == []
    rig.coord.tick()  # sees the health task running, and joins it
    assert started == ['health']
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


def test_move_route_404_then_ok(client, rig):
    resp = client.post('/api/maintenance/runs/nope/move', json={'position': 1})
    assert resp.status_code == 404
    rig.coord._waiting = [
        {'run_id': 'a', 'kind': 'doctor_health', 'state': 'waiting'},
        {'run_id': 'b', 'kind': 'doctor_broken', 'state': 'waiting'},
    ]
    resp = client.post('/api/maintenance/runs/b/move', json={'position': 1})
    assert resp.status_code == 200
    assert resp.json() == {'moved': 'b'}
    assert [r['run_id'] for r in rig.coord._waiting] == ['b', 'a']
    bad = client.post('/api/maintenance/runs/b/move', json={'position': 'x'})
    assert bad.status_code == 422


def test_pause_route_and_view(client, rig):
    resp = client.post('/api/maintenance/pause', json={'paused': True})
    assert resp.status_code == 200
    assert resp.json() == {'paused': True}
    body = client.get('/api/maintenance').json()
    assert body['paused'] is True
    assert 'held' in body
    resp = client.post('/api/maintenance/pause', json={'paused': False})
    assert resp.json() == {'paused': False}
    assert client.get('/api/maintenance').json()['paused'] is False


def test_view_has_focus(client, rig):
    body = client.get('/api/maintenance').json()
    assert body['focus'] == {
        'on': False,
        'since': None,
        'done': 0,
        'failed': 0,
        'waiting_for_job': False,
        'downloads_stay_paused': False,
    }


def test_move_and_pause_are_admin_only():
    assert rule_for('POST', '/api/maintenance/runs/x/move') == ADMIN
    assert rule_for('POST', '/api/maintenance/pause') == ADMIN


# ── Every library job takes its turn (Task 5) ─────────────────────────


def _doctor_held(monkeypatch):
    """A Doctor job runs: every other heavy job waits for it."""

    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'health', 'state': 'running'},
    )


def _slot_held():
    """A Library upgrade scan holds the only turn; the Doctor is free."""

    app_state.state.upgrade_runner = FakeRunner('scanning')


def _waiting(rig) -> list[str]:
    return [r['kind'] for r in rig.coord.view()['waiting']]


def _assert_waits(out, rig, kind):
    assert out.status_code == 202, out.text
    assert out.json()['waiting'] is True
    assert kind in _waiting(rig)
    # What a restart needs to start it again is saved as JSON.
    json.dumps(rig.coord.view()['waiting'])


def _group(paths):
    return SimpleNamespace(
        safe=lambda: True,
        members=[SimpleNamespace(path=p) for p in paths],
        keeper=SimpleNamespace(path=paths[0]),
        min_overlap=lambda: 1.0,
    )


def test_every_kind_is_registered_by_the_routers():
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.web import routers  # noqa: F401, PLC0415

    specs = jobs.all_specs()
    expected = {
        'upgrade_scan': ((), False),
        'upgrade_run': (('upgrade_scan',), False),
        'doctor_health': ((), False),
        'doctor_formats': ((), False),
        'doctor_convert': (('doctor_formats',), False),
        'doctor_broken': ((), False),
        'loudness': ((), False),
        'low_bitrate_find': ((), False),
        'youtube_upgrade': ((), False),
        'youtube_recheck': ((), False),
        'low_bitrate_replace': (('low_bitrate_find',), False),
        'ratings': ((), False),
        'doctor_slskd': ((), False),
        'doctor_slskd_clean': ((), False),
        'doctor_navidrome': ((), False),
        'doctor_dedupe': ((), False),
        'doctor_redownload': (('doctor_broken',), False),
        'doctor_leftovers_clean': (('doctor_broken',), False),
        'doctor_albums': ((), False),
        'doctor_merge': ((), True),
        'doctor_playlists': ((), True),
        'replace_audio': ((), True),
        'artist_art_sharpen': ((), False),
        'cover_upgrade': ((), False),
    }
    for kind, (after, hand_fix) in expected.items():
        spec = specs[kind]
        assert spec.after == after, kind
        assert spec.hand_fix is hand_fix, kind
        if hand_fix:
            assert spec.unique is False, kind
    titles = notification_routes.DOCTOR_TITLES
    for kind, spec in specs.items():
        if kind.startswith('doctor_'):
            job = kind[len('doctor_') :]
            assert titles[job].startswith(spec.task_title_prefix), kind


def test_no_two_kinds_claim_the_same_task():
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.web import routers  # noqa: F401, PLC0415

    specs = list(jobs.all_specs().values())
    for a in specs:
        for b in specs:
            if a is b or a.task_kind != b.task_kind:
                continue
            if {a.kind, b.kind} == {'upgrade_scan', 'upgrade_run'}:
                continue  # one task kind, matched by either
            assert not b.task_title_prefix.startswith(a.task_title_prefix), (
                a.kind,
                b.kind,
            )


@pytest.mark.parametrize(
    ('url', 'body', 'kind'),
    [
        ('/api/doctor/slskd/scan', None, 'doctor_slskd'),
        ('/api/doctor/slskd/clean', {'files': []}, 'doctor_slskd_clean'),
        (
            '/api/doctor/navidrome/repair',
            {'delete': ['p1']},
            'doctor_navidrome',
        ),
        (
            '/api/doctor/duplicates/merge',
            {'keep': 'a.mp3', 'remove': ['b.mp3']},
            'doctor_dedupe',
        ),
        (
            '/api/doctor/duplicates/merge-many',
            {'merges': [{'keep': 'a.mp3', 'remove': ['b.mp3']}]},
            'doctor_dedupe',
        ),
        (
            '/api/doctor/broken/redownload',
            {'files': ['x.mp3']},
            'doctor_redownload',
        ),
        (
            '/api/doctor/broken/leftovers/clean',
            {'files': ['x.mp3.part']},
            'doctor_leftovers_clean',
        ),
        ('/api/doctor/albums/scan', {}, 'doctor_albums'),
        (
            '/api/doctor/playlists/merge',
            {'paths': ['a.m3u', 'b.m3u']},
            'doctor_merge',
        ),
        (
            '/api/doctor/playlists/apply',
            {'merge': [['a.m3u', 'b.m3u']]},
            'doctor_playlists',
        ),
    ],
)
def test_doctor_job_queues_while_another_job_runs(  # noqa: PLR0913, PLR0917
    client, rig, monkeypatch, tmp_path, url, body, kind
):
    _slot_held()
    monkeypatch.setattr(
        doctor_routes,
        '_state',
        {
            'copies': {
                'slskd/a.mp3': SimpleNamespace(
                    file='slskd/a.mp3', status='verified'
                )
            },
            'flagged': {'p1'},
            'duplicates': {'a.mp3': 0, 'b.mp3': 0},
            'broken': {'x.mp3'},
            'leftovers': {'x.mp3.part'},
        },
    )
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(
        app_state.state,
        'downloader',
        SimpleNamespace(download_dir=str(tmp_path)),
    )
    monkeypatch.setattr(doctor_routes, '_m3u_infos', lambda ctx: [])
    monkeypatch.setattr(
        doctor_routes, '_group_for', lambda paths, infos=None: _group(paths)
    )
    started = []
    monkeypatch.setattr(
        doctor_routes,
        '_start',
        lambda job, work: started.append(job) or {'kind': job},
    )
    out = client.post(url, json=body) if body is not None else client.post(url)
    _assert_waits(out, rig, kind)
    assert started == []
    # The turn comes: the job starts from what the run saved.
    app_state.state.upgrade_runner = FakeRunner()
    rig.coord.tick()
    assert started == [kind[len('doctor_') :]]


def test_playlists_apply_waiting_still_says_what_was_kept_apart(
    client, rig, monkeypatch
):
    _slot_held()
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(doctor_routes, '_m3u_infos', lambda ctx: [])
    monkeypatch.setattr(
        doctor_routes, '_group_for', lambda paths, infos=None: _group(paths)
    )
    monkeypatch.setattr(
        doctor_routes,
        '_kept_apart',
        lambda: SimpleNamespace(keep=lambda names: 1),
    )
    out = client.post(
        '/api/doctor/playlists/apply',
        json={'merge': [['a.m3u', 'b.m3u']], 'apart': [['c.m3u', 'd.m3u']]},
    )
    assert out.status_code == 202
    assert out.json()['apart'] == 1
    assert out.json()['job'] is None


def test_a_hand_fix_goes_before_the_waiting_jobs(client, rig, monkeypatch):
    _slot_held()
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(
        doctor_routes, '_group_for', lambda paths, infos=None: _group(paths)
    )
    assert client.post('/api/doctor/broken/scan').status_code == 202
    out = client.post(
        '/api/doctor/playlists/merge', json={'paths': ['a.m3u', 'b.m3u']}
    )
    assert out.status_code == 202
    assert _waiting(rig) == ['doctor_merge', 'doctor_broken']


def test_a_queued_doctor_repair_checks_again_when_its_turn_comes(
    client, rig, monkeypatch, tmp_path
):
    _slot_held()
    monkeypatch.setattr(doctor_routes, '_state', {'leftovers': {'x.part'}})
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(
        app_state.state,
        'downloader',
        SimpleNamespace(download_dir=str(tmp_path)),
    )
    out = client.post(
        '/api/doctor/broken/leftovers/clean', json={'files': ['x.part']}
    )
    assert out.status_code == 202
    # A new scan found nothing meanwhile: the run fails with the reason.
    doctor_routes._state['leftovers'] = set()
    app_state.state.upgrade_runner = FakeRunner()
    rig.coord.tick()
    (failed,) = rig.coord.view()['history']
    assert failed['kind'] == 'doctor_leftovers_clean'
    assert failed['state'] == 'failed'
    assert 'rescan_first' in failed['error']


def _youtube_ready(monkeypatch, tmp_path):
    from downtify.upgrade.youtube_store import (  # noqa: PLC0415
        YoutubeUpgradeStore,
    )

    store = YoutubeUpgradeStore(tmp_path / 'yt.db')
    monkeypatch.setattr(app_state.state, 'youtube_upgrade', store)
    monkeypatch.setattr(app_state.state, 'library_trash', object())
    monkeypatch.setattr(low_bitrate_routes, '_slskd_ready', lambda: True)
    return store


def test_youtube_upgrade_queues_while_another_job_runs(
    client, rig, monkeypatch, tmp_path
):
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    _youtube_ready(monkeypatch, tmp_path)
    _doctor_held(monkeypatch)
    started = []
    runner = SimpleNamespace(
        running=False,
        start=lambda user_id, limit=None, nightly=False: (
            started.append((user_id, limit, nightly)) or True
        ),
    )
    monkeypatch.setattr(yu, 'runner', lambda: runner)
    out = client.post('/api/library/youtube-upgrade/start')
    _assert_waits(out, rig, 'youtube_upgrade')
    assert started == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert len(started) == 1
    assert started[0][1:] == (None, False)


def test_youtube_upgrade_build_refuses_a_second_run(monkeypatch, tmp_path):
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415
    from downtify.web.routes import youtube_upgrade  # noqa: F401, PLC0415

    _youtube_ready(monkeypatch, tmp_path)
    monkeypatch.setattr(app_state.state, 'settings', {})
    runner = SimpleNamespace(running=True, start=lambda *a, **k: True)
    monkeypatch.setattr(yu, 'runner', lambda: runner)
    with pytest.raises(Exception, match='already running'):
        jobs.get('youtube_upgrade').build({'user_id': 1})


def test_nightly_youtube_joins_queue(rig, monkeypatch, tmp_path):
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415
    from downtify.web.routes import youtube_upgrade  # noqa: F401, PLC0415

    store = _youtube_ready(monkeypatch, tmp_path)
    monkeypatch.setattr(app_state.state, 'settings', {})
    store.set_state(nightly=1, user_id=7)
    started = []
    runner = SimpleNamespace(
        running=False,
        _store=lambda: store,
        start=lambda *a, **k: started.append(a) or True,
    )
    monkeypatch.setattr(yu, 'runner', lambda: runner)
    assert yu.start_nightly() is True
    assert started == []
    (run,) = rig.coord.view()['waiting']
    assert run['kind'] == 'youtube_upgrade'
    assert run['options'] == {
        'user_id': 7,
        'limit': yu.NIGHTLY_BATCH,
        'nightly': True,
    }


def _no_copy_songs(store, files, reason='no_results', settings=''):
    store.upsert_found([{'file': f, 'source': 'youtube'} for f in files])
    for file in files:
        store.finish(file, 'failed', reason, settings=settings)
    with store.db.connect() as conn:
        conn.execute(
            "UPDATE youtube_upgrade_files SET tried_at = '2026-12-01'"
        )


def test_recheck_waits_its_turn(client, rig, monkeypatch, tmp_path):
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    store = _youtube_ready(monkeypatch, tmp_path)
    monkeypatch.setitem(app_state.state.settings, 'library_only', False)
    _no_copy_songs(store, ['a.mp3', 'b.mp3'])
    _doctor_held(monkeypatch)
    started = []
    runner = SimpleNamespace(
        running=False,
        status=lambda: {'recheck': False},
        copy_rules_now=lambda: '{}',
        start=lambda user_id, **kwargs: started.append(kwargs) or True,
    )
    monkeypatch.setattr(yu, 'runner', lambda: runner)
    out = client.post(
        '/api/library/youtube-upgrade/recheck', json={'which': 'all'}
    )
    _assert_waits(out, rig, 'youtube_recheck')
    assert out.json()['started'] is False
    (first,) = rig.coord.view()['waiting']
    assert first['options']['which'] == 'all'
    # A second request replaces the waiting filter: still one recheck.
    out = client.post(
        '/api/library/youtube-upgrade/recheck',
        json={'which': 'before', 'before': '2026-12-05T00:00:00Z'},
    )
    assert out.status_code == 202, out.text
    (run,) = rig.coord.view()['waiting']
    assert run['run_id'] == first['run_id']
    assert run['options']['which'] == 'before'
    assert run['options']['before'] == '2026-12-05T00:00:00+00:00'
    assert started == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    (kwargs,) = started
    assert kwargs['recheck'].before == '2026-12-05T00:00:00+00:00'
    assert kwargs['recheck'].differs_from is None


def test_recheck_refusals(client, monkeypatch, tmp_path):
    store = _youtube_ready(monkeypatch, tmp_path)
    monkeypatch.setitem(app_state.state.settings, 'library_only', False)

    def recheck(body):
        return client.post('/api/library/youtube-upgrade/recheck', json=body)

    def code(out):
        return out.status_code, out.json()['detail']['code']

    assert code(recheck({'which': 'all'})) == (409, 'nothing_to_recheck')
    assert code(recheck({'which': 'some'})) == (400, 'bad_which')
    _no_copy_songs(store, ['a.mp3'])
    assert code(recheck({'which': 'before'})) == (400, 'bad_date')
    assert code(recheck({'which': 'before', 'before': 'soon'})) == (
        400,
        'bad_date',
    )
    assert code(recheck({'which': 'different'})) == (409, 'nothing_to_recheck')
    monkeypatch.setitem(app_state.state.settings, 'library_only', True)
    assert code(recheck({'which': 'all'})) == (409, 'library_only')
    monkeypatch.setattr(app_state.state, 'library_trash', None)
    assert code(recheck({'which': 'all'})) == (409, 'trash_off')
    monkeypatch.setattr(low_bitrate_routes, '_slskd_ready', lambda: False)
    assert code(recheck({'which': 'all'})) == (409, 'slskd_off')

    app_state.state.auth.users.create('maria', 'correct horse battery')
    client.cookies.clear()
    client.post(
        '/api/auth/login',
        json={'username': 'maria', 'password': 'correct horse battery'},
    )
    assert recheck({'which': 'all'}).status_code == 403
    assert (
        client.get(
            '/api/library/youtube-upgrade/recheck', params={'which': 'all'}
        ).status_code
        == 403
    )
    assert store.get('a.mp3')['status'] == 'failed'


def test_a_different_recheck_compares_with_the_rules_at_its_start(
    client, rig, monkeypatch, tmp_path
):
    from downtify.upgrade import copy_rules  # noqa: PLC0415
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    store = _youtube_ready(monkeypatch, tmp_path)
    monkeypatch.setitem(app_state.state.settings, 'library_only', False)
    _no_copy_songs(store, ['a.mp3'], settings='{"old":1}')
    _doctor_held(monkeypatch)
    slskd = [{}]
    started = []
    runner = SimpleNamespace(
        running=False,
        status=lambda: {'recheck': False},
        copy_rules_now=lambda: copy_rules.dump(copy_rules.snapshot(slskd[0])),
        start=lambda user_id, **kwargs: started.append(kwargs) or True,
    )
    monkeypatch.setattr(yu, 'runner', lambda: runner)
    queued_rules = runner.copy_rules_now()
    out = client.post(
        '/api/library/youtube-upgrade/recheck', json={'which': 'different'}
    )
    _assert_waits(out, rig, 'youtube_recheck')
    # The rules change while it waits.
    slskd[0] = {'avoid_formats': ['ogg']}
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    (kwargs,) = started
    assert kwargs['recheck'].differs_from == runner.copy_rules_now()
    assert kwargs['recheck'].differs_from != queued_rules


def _ratings_ready(monkeypatch):
    from downtify.web.routes import navidrome_ratings  # noqa: PLC0415

    monkeypatch.setattr(navidrome_ratings, '_job', {})
    monkeypatch.setattr(navidrome_ratings, '_navidrome_ready', lambda: {})
    return navidrome_ratings


def test_ratings_queues_while_another_job_runs(client, rig, monkeypatch):
    ratings = _ratings_ready(monkeypatch)
    _doctor_held(monkeypatch)
    started = []
    monkeypatch.setattr(
        ratings,
        'start_run',
        lambda **kw: started.append(kw) or {'state': 'running'},
    )
    out = client.post('/api/navidrome/ratings/run', json={'preview': True})
    _assert_waits(out, rig, 'ratings')
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    (call,) = started
    assert call['preview'] is True
    assert call['trigger'] == 'manual'


def test_ratings_busy_stays_a_409(client, rig, monkeypatch):
    ratings = _ratings_ready(monkeypatch)
    ratings._job['state'] = 'running'
    out = client.post('/api/navidrome/ratings/run', json={})
    assert out.status_code == 409
    assert out.json()['detail'] == {'code': 'ratings_busy'}
    assert _waiting(rig) == []


def test_ratings_repeat_joins_queue(rig, monkeypatch):
    ratings = _ratings_ready(monkeypatch)
    monkeypatch.setattr(
        ratings,
        '_saved_options',
        lambda: {'repeat': 'daily', 'skip_rated': False},
    )
    monkeypatch.setattr(ratings, '_read_state', lambda: {})
    monkeypatch.setattr(ratings, 'next_run_at', lambda o, last: NOW_UTC)
    monkeypatch.setattr(app_state.state, 'settings', {})
    started = []
    monkeypatch.setattr(
        ratings, 'start_run', lambda **kw: started.append(kw) or {}
    )
    assert ratings.maybe_start_scheduled(datetime.now(timezone.utc)) is True
    assert started == []
    (run,) = rig.coord.view()['waiting']
    assert run['kind'] == 'ratings'
    assert run['options']['trigger'] == 'schedule'
    assert run['options']['preview'] is False
    # Due again an hour later: still one run in line.
    ratings.maybe_start_scheduled(datetime.now(timezone.utc))
    assert _waiting(rig) == ['ratings']


def test_low_bitrate_replace_queues_while_another_job_runs(
    client, rig, monkeypatch
):
    _doctor_held(monkeypatch)
    monkeypatch.setattr(app_state.state, 'downloader', SimpleNamespace())
    monkeypatch.setattr(low_bitrate_routes, '_replacements', {})
    monkeypatch.setattr(low_bitrate_routes, '_pending_replace', {})
    monkeypatch.setattr(
        low_bitrate_routes,
        '_entries',
        lambda: {'a.mp3': {'file': 'a.mp3'}, 'b.mp3': {'file': 'b.mp3'}},
    )
    monkeypatch.setattr(
        low_bitrate_routes, '_trash_preview', lambda file, user: 'ok'
    )
    monkeypatch.setattr(app_state.state, 'library_trash', object())
    searched = {
        'state': 'done',
        'searched_at': time.time(),
        'rows': {'c1': {'id': 'c1'}},
    }
    monkeypatch.setattr(
        low_bitrate_routes,
        '_searches',
        {'a.mp3': dict(searched), 'b.mp3': dict(searched)},
    )
    started = []
    monkeypatch.setattr(
        low_bitrate_routes,
        '_start_job',
        lambda file, entry, candidate, row, user: (
            started.append(file) or f'job-{file}'
        ),
    )
    for name in ('a.mp3', 'b.mp3'):
        out = client.post(
            '/api/library/low-bitrate/replace',
            json={'items': [{'file': name, 'candidate': 'c1'}]},
        )
        _assert_waits(out, rig, 'low_bitrate_replace')
        assert out.json()['refused'] == []
    # One run in line takes both requests' files.
    assert _waiting(rig) == ['low_bitrate_replace']
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert sorted(started) == ['a.mp3', 'b.mp3']


def test_replace_audio_queues_while_another_job_runs(
    client, rig, monkeypatch, tmp_path
):
    from downtify.web.routes import library_tools  # noqa: PLC0415

    _doctor_held(monkeypatch)
    monkeypatch.setattr(app_state.state, 'downloader', SimpleNamespace())
    monkeypatch.setattr(
        library_tools,
        '_replaceable_track',
        lambda file: (tmp_path / file, {'title': 'T', 'artist': 'A'}),
    )
    started = []
    monkeypatch.setattr(
        library_tools,
        '_start_video_replacement',
        lambda file, video_id: (
            started.append((file, video_id)) or {'job_id': 'j', 'file': file}
        ),
    )
    out = client.post(
        '/api/library/replace',
        json={'file': 'a.mp3', 'video_id': 'abcdefghijk'},
    )
    _assert_waits(out, rig, 'replace_audio')
    assert out.json()['file'] == 'a.mp3'
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert started == [('a.mp3', 'abcdefghijk')]


def test_replace_audio_upload_waits_and_cannot_restart_without_its_file(
    client, rig, monkeypatch, tmp_path
):
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.web.routes import library_tools  # noqa: PLC0415

    _doctor_held(monkeypatch)
    target = tmp_path / 'a.mp3'
    target.write_bytes(b'old')
    monkeypatch.setattr(
        library_tools,
        '_replaceable_track',
        lambda file: (target, {'title': 'T', 'artist': 'A'}),
    )
    out = client.post(
        '/api/library/replace/upload?file=a.mp3&name=new.mp3', content=b'new'
    )
    _assert_waits(out, rig, 'replace_audio')
    (run,) = rig.coord.view()['waiting']
    staged = run['options']['staged']
    assert open(staged, 'rb').read() == b'new'
    jobs.get('replace_audio').build(dict(run['options']))
    import os  # noqa: PLC0415

    os.remove(staged)
    with pytest.raises(jobs.CannotRebuild):
        jobs.get('replace_audio').build(dict(run['options']))
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert [r['kind'] for r in rig.coord.view()['interrupted']] == [
        'replace_audio'
    ]


def test_sharpen_due_joins_queue(rig, monkeypatch, tmp_path):
    from downtify.discovery import artist_art_sharpen  # noqa: PLC0415
    from downtify.web.routes import artists  # noqa: F401, PLC0415

    ran = []
    monkeypatch.setattr(artist_art_sharpen, 'FIRST_RUN_DELAY', 0)
    monkeypatch.setattr(
        artist_art_sharpen, 'sharpen_all', lambda *a, **k: ran.append(a)
    )

    async def one_round():
        task = asyncio.create_task(
            artist_art_sharpen.sharpen_loop(
                lambda: tmp_path, {}, lambda settings: ('photo',)
            )
        )
        await asyncio.sleep(0.05)
        task.cancel()

    asyncio.run(one_round())
    assert ran == []
    assert _waiting(rig) == ['artist_art_sharpen']


def test_sharpen_build_refuses_a_second_pass(monkeypatch):
    from downtify.discovery import artist_art_sharpen  # noqa: PLC0415
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.web.routes import artists  # noqa: F401, PLC0415

    monkeypatch.setattr(
        artist_art_sharpen, '_run', {'id': 'r', 'active': True}
    )
    with pytest.raises(Exception, match='already'):
        jobs.get('artist_art_sharpen').build({})


def test_upgrade_builds_refuse_while_an_upgrade_runs(monkeypatch):
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.web.routes import library_tools  # noqa: F401, PLC0415

    monkeypatch.setattr(
        app_state.state, 'upgrade_runner', FakeRunner('running')
    )
    for kind in ('upgrade_scan', 'upgrade_run'):
        with pytest.raises(Exception, match='already running'):
            jobs.get(kind).build({'categories': ['artwork']})


def test_loudness_start_refuses_while_one_runs(monkeypatch):
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.web.routes import library_tools  # noqa: F401, PLC0415

    runner = SimpleNamespace(
        status=lambda: {'active': True},
        start=Mock(side_effect=AssertionError('must not start')),
    )
    monkeypatch.setattr(app_state.state, 'loudness_analyzer', runner)
    start = jobs.get('loudness').build({})
    with pytest.raises(Exception, match='already running'):
        start()


def test_a_queued_upgrade_scan_keeps_its_options(client, rig, monkeypatch):
    _doctor_held(monkeypatch)
    out = client.post(
        '/api/library/upgrade/scan',
        json={'categories': ['artwork'], 'replace_audio_deemix': False},
    )
    assert out.status_code == 202
    (run,) = rig.coord.view()['waiting']
    assert run['options']['categories'] == ['artwork']
    assert run['options']['options']['categories'] == ['artwork']
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    (options,) = app_state.state.upgrade_runner.scans
    assert tuple(options.categories) == ('artwork',)


def test_low_bitrate_replacements_are_a_task_while_they_run(monkeypatch):
    monkeypatch.setattr(low_bitrate_routes, '_replace_run', None)
    monkeypatch.setattr(
        low_bitrate_routes,
        '_replacements',
        {'a.mp3': {'state': 'downloading'}, 'b.mp3': {'state': 'queued'}},
    )
    assert notification_routes.low_bitrate_replace_tasks() == []
    low_bitrate_routes._join_replace_run(['a.mp3', 'b.mp3'])
    (task,) = notification_routes.low_bitrate_replace_tasks()
    assert (task.kind, task.state, task.total) == ('low_bitrate', 'running', 2)
    assert task.title.startswith('Low bitrate: replacing')
    low_bitrate_routes._replacements['a.mp3']['state'] = 'done'
    low_bitrate_routes._replacements['b.mp3']['state'] = 'error'
    (done,) = notification_routes.low_bitrate_replace_tasks()
    assert (done.key, done.state, done.done) == (task.key, 'done', 2)


def test_replace_audio_is_a_task_while_it_runs(monkeypatch):
    from downtify.web.routes import library_tools  # noqa: PLC0415

    monkeypatch.setattr(library_tools, '_replace_runs', [])
    run = library_tools._replace_run('a.mp3')
    (task,) = notification_routes.replace_audio_tasks()
    assert (task.kind, task.state) == ('replace_audio', 'running')
    assert task.title.startswith('Replace audio')
    library_tools._end_run(run, 'failed', 'no audio')
    (task,) = notification_routes.replace_audio_tasks()
    assert (task.state, task.error) == ('failed', 'no audio')


# -- Task 5 fix round 1 ---------------------------------------------------


def _low_bitrate_replace_rig(monkeypatch, names):
    monkeypatch.setattr(app_state.state, 'downloader', SimpleNamespace())
    monkeypatch.setattr(low_bitrate_routes, '_replacements', {})
    monkeypatch.setattr(low_bitrate_routes, '_pending_replace', {})
    monkeypatch.setattr(
        low_bitrate_routes,
        '_entries',
        lambda: {n: {'file': n} for n in names},
    )
    monkeypatch.setattr(
        low_bitrate_routes, '_trash_preview', lambda file, user: 'ok'
    )
    monkeypatch.setattr(app_state.state, 'library_trash', object())
    searched = {
        'state': 'done',
        'searched_at': time.time(),
        'rows': {'c1': {'id': 'c1'}},
    }
    monkeypatch.setattr(
        low_bitrate_routes, '_searches', {n: dict(searched) for n in names}
    )
    started = []
    monkeypatch.setattr(
        low_bitrate_routes,
        '_start_job',
        lambda file, entry, candidate, row, user: (
            started.append(file) or f'job-{file}'
        ),
    )
    return started


def _replace(client, name):
    return client.post(
        '/api/library/low-bitrate/replace',
        json={'items': [{'file': name, 'candidate': 'c1'}]},
    )


def test_a_removed_low_bitrate_replace_never_happens_later(
    client, rig, monkeypatch
):
    _doctor_held(monkeypatch)
    started = _low_bitrate_replace_rig(monkeypatch, ['a.mp3', 'b.mp3'])
    first = _replace(client, 'a.mp3')
    _assert_waits(first, rig, 'low_bitrate_replace')
    client.delete(f'/api/maintenance/runs/{first.json()["run_id"]}')
    assert low_bitrate_routes._pending_replace == {}
    _assert_waits(_replace(client, 'b.mp3'), rig, 'low_bitrate_replace')
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert started == ['b.mp3']


def test_a_low_bitrate_replace_that_fails_at_its_turn_is_let_go(
    client, rig, monkeypatch
):
    _doctor_held(monkeypatch)
    started = _low_bitrate_replace_rig(monkeypatch, ['a.mp3', 'b.mp3'])
    _assert_waits(_replace(client, 'a.mp3'), rig, 'low_bitrate_replace')
    # The trash is switched off while it waits: the run fails at its turn.
    monkeypatch.setattr(app_state.state, 'library_trash', None)
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    (failed,) = rig.coord.view()['history']
    assert failed['state'] == 'failed'
    assert low_bitrate_routes._pending_replace == {}
    monkeypatch.setattr(app_state.state, 'library_trash', object())
    doctor_routes._job['state'] = 'running'
    _assert_waits(_replace(client, 'b.mp3'), rig, 'low_bitrate_replace')
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert started == ['b.mp3']


def _low_bitrate_search_rig(monkeypatch, names):
    monkeypatch.setattr(low_bitrate_routes, '_pending', {})
    monkeypatch.setattr(low_bitrate_routes, '_slskd_ready', lambda: True)
    monkeypatch.setattr(
        low_bitrate_routes, '_entries', lambda: {n: {'file': n} for n in names}
    )
    searched = []
    monkeypatch.setattr(
        low_bitrate_routes.app_state,
        'spawn_task',
        lambda coro, name=None: (
            searched.extend(coro.cr_frame.f_locals['files']),
            coro.close(),
        ),
    )
    return searched


def _search(client, files):
    return client.post(
        '/api/library/low-bitrate/search', json={'files': files}
    )


def test_a_removed_low_bitrate_search_never_happens_later(
    client, rig, monkeypatch
):
    _doctor_held(monkeypatch)
    searched = _low_bitrate_search_rig(monkeypatch, ['a.mp3', 'b.mp3'])
    first = _search(client, ['a.mp3'])
    _assert_waits(first, rig, 'low_bitrate_find')
    client.delete(f'/api/maintenance/runs/{first.json()["run_id"]}')
    assert low_bitrate_routes._pending == {}
    _assert_waits(_search(client, ['b.mp3']), rig, 'low_bitrate_find')
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert searched == ['b.mp3']


def test_a_second_low_bitrate_search_is_saved_with_the_waiting_run(
    client, rig, monkeypatch
):
    _doctor_held(monkeypatch)
    _low_bitrate_search_rig(monkeypatch, ['a.mp3', 'b.mp3'])
    _assert_waits(_search(client, ['a.mp3']), rig, 'low_bitrate_find')
    _assert_waits(_search(client, ['b.mp3']), rig, 'low_bitrate_find')
    (run,) = rig.coord.view()['waiting']
    assert run['options']['files'] == ['a.mp3', 'b.mp3']


def test_a_second_low_bitrate_replace_is_saved_with_the_waiting_run(
    client, rig, monkeypatch
):
    _doctor_held(monkeypatch)
    _low_bitrate_replace_rig(monkeypatch, ['a.mp3', 'b.mp3'])
    _assert_waits(_replace(client, 'a.mp3'), rig, 'low_bitrate_replace')
    _assert_waits(_replace(client, 'b.mp3'), rig, 'low_bitrate_replace')
    (run,) = rig.coord.view()['waiting']
    assert [i['file'] for i in run['options']['items']] == ['a.mp3', 'b.mp3']


def _upload_rig(monkeypatch, tmp_path):
    from downtify.web.routes import library_tools  # noqa: PLC0415

    target = tmp_path / 'a.mp3'
    target.write_bytes(b'old')
    monkeypatch.setattr(
        library_tools,
        '_replaceable_track',
        lambda file: (target, {'title': 'T', 'artist': 'A'}),
    )
    monkeypatch.setattr(library_tools, '_replacing', set())
    return library_tools, target


def _upload(client, body=b'new'):
    return client.post(
        '/api/library/replace/upload?file=a.mp3&name=new.mp3', content=body
    )


def test_a_removed_queued_upload_takes_its_file_away(
    client, rig, monkeypatch, tmp_path
):
    import os  # noqa: PLC0415

    _doctor_held(monkeypatch)
    _upload_rig(monkeypatch, tmp_path)
    out = _upload(client)
    _assert_waits(out, rig, 'replace_audio')
    (run,) = rig.coord.view()['waiting']
    staged = run['options']['staged']
    assert os.path.isfile(staged)
    client.delete(f'/api/maintenance/runs/{out.json()["run_id"]}')
    assert not os.path.exists(staged)


def test_each_upload_is_kept_under_its_own_name(
    client, rig, monkeypatch, tmp_path
):
    from downtify.upgrade import audio_replace  # noqa: PLC0415

    library_tools, target = _upload_rig(monkeypatch, tmp_path)
    one = audio_replace.upload_staging_path(target, 'mp3', unique=True)
    two = audio_replace.upload_staging_path(target, 'mp3', unique=True)
    assert one != two
    # The library scan still skips them, and the format is kept.
    assert audio_replace.staging_basename(target) in one.name
    assert one.suffix == '.mp3'


def test_an_upload_holds_its_file_until_it_has_its_turn(
    client, rig, monkeypatch, tmp_path
):
    from fastapi import HTTPException  # noqa: PLC0415

    library_tools, _target = _upload_rig(monkeypatch, tmp_path)
    held = []

    async def run(kind, start=None, **kwargs):
        # A second upload of the same song arriving now is refused, so it
        # cannot be kept under (or written over) this one's file.
        try:
            library_tools._refuse_if_replacing('a.mp3')
        except HTTPException as exc:
            held.append(exc.status_code)
        return {'file': 'a.mp3'}

    monkeypatch.setattr(library_tools.maintenance_gate, 'run', run)
    out = _upload(client)
    assert out.status_code == 200, out.text
    assert held == [409]
    library_tools._refuse_if_replacing('a.mp3')  # free again


def test_an_upload_whose_start_fails_takes_its_file_away(
    client, rig, monkeypatch, tmp_path
):
    import os  # noqa: PLC0415

    from fastapi import HTTPException  # noqa: PLC0415

    library_tools, target = _upload_rig(monkeypatch, tmp_path)
    _doctor_held(monkeypatch)
    out = _upload(client)
    _assert_waits(out, rig, 'replace_audio')
    (run,) = rig.coord.view()['waiting']
    staged = run['options']['staged']

    def gone(file):
        raise HTTPException(status_code=404, detail='File not found')

    monkeypatch.setattr(library_tools, '_replaceable_track', gone)
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert rig.coord.view()['history'][0]['state'] == 'failed'
    assert not os.path.exists(staged)


def test_a_queued_scheduled_ratings_run_uses_the_options_saved_now(
    rig, monkeypatch
):
    ratings = _ratings_ready(monkeypatch)
    saved = {'repeat': 'daily', 'skip_rated': False}
    monkeypatch.setattr(ratings, '_saved_options', lambda: dict(saved))
    monkeypatch.setattr(ratings, '_read_state', lambda: {})
    monkeypatch.setattr(ratings, 'next_run_at', lambda o, last: NOW_UTC)
    monkeypatch.setattr(app_state.state, 'settings', {})
    _doctor_held(monkeypatch)
    started = []
    monkeypatch.setattr(
        ratings, 'start_run', lambda **kw: started.append(kw) or {}
    )
    assert ratings.maybe_start_scheduled(datetime.now(timezone.utc)) is True
    # The options are changed on the page while the run waits.
    saved['skip_rated'] = True
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    (run,) = started
    assert run['options']['skip_rated'] is True
    assert run['trigger'] == 'schedule'


# -- The Doctor's AI helper takes its turn too ----------------------------


@pytest.fixture
def doctor_ready(client, monkeypatch, tmp_path):
    """A Doctor with fresh findings for every section; ``_start`` only
    records the job (and makes it the Doctor's running job)."""

    from downtify.doctor import ai as doctor_ai  # noqa: PLC0415

    monkeypatch.setattr(
        doctor_routes,
        '_state',
        {
            'copies': {
                'slskd/a.mp3': SimpleNamespace(
                    file='slskd/a.mp3', status='verified'
                )
            },
            'flagged': {'p1'},
            'duplicates': {'a.mp3': 0, 'b.mp3': 0},
        },
    )
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(doctor_routes, '_m3u_infos', lambda ctx: [])
    monkeypatch.setattr(
        doctor_routes, '_group_for', lambda paths, infos=None: _group(paths)
    )
    monkeypatch.setattr(
        doctor_routes,
        '_kept_apart',
        lambda: SimpleNamespace(keep=lambda names: 1),
    )
    monkeypatch.setattr(doctor_ai, 'POLL_SECONDS', 0.01)
    started = []

    def start(kind, work):
        started.append(kind)
        job = {'id': f'job-{kind}', 'kind': kind, 'state': 'running'}
        doctor_routes._job.clear()
        doctor_routes._job.update(job)
        return dict(job)

    monkeypatch.setattr(doctor_routes, '_start', start)
    fresh = doctor_ai.Helper()
    fresh.user_id = 7
    monkeypatch.setattr(doctor_ai, 'helper', fresh)
    from downtify.doctor import ai_sections  # noqa: PLC0415

    monkeypatch.setattr(ai_sections, 'helper', fresh)
    return started


def _ai_steps(kind, suggestion):
    from downtify.doctor import ai as doctor_ai  # noqa: PLC0415
    from downtify.doctor import ai_sections  # noqa: F401, PLC0415

    return doctor_ai.APPLIERS[kind]([{'id': 's1', **suggestion}], 7)


@pytest.mark.parametrize(
    ('section', 'suggestion', 'kind', 'saved'),
    [
        (
            'songs',
            {
                'decision': 'keep',
                'keep': 'a.mp3',
                'remove': ['b.mp3'],
                'grouped': False,
                'paths': ['a.mp3', 'b.mp3'],
            },
            'doctor_dedupe',
            {'grouped': False, 'many': False},
        ),
        (
            'playlists',
            {'decision': 'merge', 'paths': ['a.m3u', 'b.m3u']},
            'doctor_playlists',
            {'merge': [['a.m3u', 'b.m3u']]},
        ),
        (
            'slskd',
            {'files': ['slskd/a.mp3']},
            'doctor_slskd_clean',
            {'files': ['slskd/a.mp3']},
        ),
        (
            'navidrome',
            {'delete': ['p1'], 'enable_m3u_import': False},
            'doctor_navidrome',
            {'delete': ['p1']},
        ),
    ],
)
def test_an_ai_repair_waits_its_turn_while_an_upgrade_runs(  # noqa: PLR0913, PLR0917
    client, rig, doctor_ready, section, suggestion, kind, saved
):
    _slot_held()
    ((_ids, start),) = _ai_steps(section, suggestion)
    out = asyncio.run(start())
    assert out.status_code == 202
    assert json.loads(out.body)['waiting'] is True
    assert _waiting(rig) == [kind]
    (run,) = rig.coord.view()['waiting']
    for key, value in saved.items():
        assert run['options'][key] == value
    # No Doctor job started beside the upgrade.
    assert doctor_ready == []
    assert doctor_routes._job == {}


def test_the_ai_slskd_check_waits_its_turn(client, rig, doctor_ready):
    from downtify.doctor import ai_sections  # noqa: PLC0415

    _slot_held()
    out = asyncio.run(ai_sections.tool_run_slskd_check({}))
    assert out['state'] == 'waiting'
    assert _waiting(rig) == ['doctor_slskd']
    assert doctor_ready == []


def test_the_ai_health_check_waits_while_the_doctor_is_busy(
    client, rig, doctor_ready, monkeypatch
):
    from downtify.doctor import ai as doctor_ai  # noqa: PLC0415

    monkeypatch.setattr(
        doctor_routes,
        '_job',
        {'id': 'j1', 'kind': 'slskd', 'state': 'running'},
    )
    out = asyncio.run(doctor_ai.tool_run_health_check({}))
    assert out['state'] == 'waiting'
    assert _waiting(rig) == ['doctor_health']


def test_an_ai_apply_waits_then_follows_its_run(client, rig, doctor_ready):
    from downtify.doctor import ai as doctor_ai  # noqa: PLC0415

    _slot_held()
    entry = doctor_ai.helper.add({
        'kind': 'songs',
        'decision': 'keep',
        'keep': 'a.mp3',
        'remove': ['b.mp3'],
        'grouped': True,
        'paths': ['a.mp3', 'b.mp3'],
        'reason': 'Same song.',
    })

    def state():
        (s,) = doctor_ai.helper.status()['suggestions']
        return s

    async def go():
        out = await doctor_ai.apply([entry['id']], by='page')
        assert out['job'] is None
        assert out['waiting'] is True
        assert state()['state'] == 'queued'
        assert _waiting(rig) == ['doctor_dedupe']
        assert doctor_ready == []
        # The upgrade ends: the merge gets its turn.
        app_state.state.upgrade_runner = FakeRunner()
        await asyncio.to_thread(rig.coord.tick)
        for _ in range(200):
            if state()['state'] == 'applying':
                break
            await asyncio.sleep(0.01)
        assert state()['state'] == 'applying'
        assert state()['job'] == 'job-dedupe'
        doctor_routes._job['state'] = 'done'
        for _ in range(200):
            if state()['state'] == 'applied':
                break
            await asyncio.sleep(0.01)
        assert state()['state'] == 'applied'

    asyncio.run(go())
    assert doctor_ready == ['dedupe']


def test_an_ai_apply_removed_from_the_line_fails(client, rig, doctor_ready):
    from downtify.doctor import ai as doctor_ai  # noqa: PLC0415

    _slot_held()
    entry = doctor_ai.helper.add({
        'kind': 'songs',
        'decision': 'keep',
        'keep': 'a.mp3',
        'remove': ['b.mp3'],
        'grouped': True,
        'paths': ['a.mp3', 'b.mp3'],
        'reason': 'Same song.',
    })

    def state():
        (s,) = doctor_ai.helper.status()['suggestions']
        return s

    async def go():
        await doctor_ai.apply([entry['id']], by='page')
        (run,) = rig.coord.view()['waiting']
        rig.coord.remove(run['run_id'])
        for _ in range(200):
            if state()['state'] == 'failed':
                break
            await asyncio.sleep(0.01)
        assert state()['state'] == 'failed'

    asyncio.run(go())
    assert doctor_ready == []


# -- Queued runs start again after a restart, from their saved options ----


def _restart(rig, monkeypatch, path):
    """A new coordinator reads the saved line, as after a restart."""

    again = Rig(rig.reading)
    again.coord.configure(path)
    monkeypatch.setattr(coordinator_module, 'coordinator', again.coord)
    return again


def test_a_queued_upgrade_run_starts_after_a_restart(
    client, rig, monkeypatch, tmp_path
):
    path = tmp_path / 'maintenance.json'
    rig.coord.configure(path)
    _doctor_held(monkeypatch)
    out = client.post(
        '/api/library/upgrade/start', json={'categories': ['lyrics']}
    )
    _assert_waits(out, rig, 'upgrade_run')
    again = _restart(rig, monkeypatch, path)
    assert [r['kind'] for r in again.coord.view()['waiting']] == [
        'upgrade_run'
    ]
    doctor_routes._job['state'] = 'done'
    again.coord.tick()
    assert [list(c) for c in app_state.state.upgrade_runner.scans] == [
        ['lyrics']
    ]


def test_a_queued_merge_many_starts_after_a_restart(
    client, rig, monkeypatch, tmp_path, doctor_ready
):
    path = tmp_path / 'maintenance.json'
    rig.coord.configure(path)
    _slot_held()
    merges = [
        {'keep': 'a.mp3', 'remove': ['b.mp3']},
    ]
    monkeypatch.setattr(doctor_routes, '_check_merges', lambda merges: None)
    out = client.post(
        '/api/doctor/duplicates/merge-many', json={'merges': merges}
    )
    _assert_waits(out, rig, 'doctor_dedupe')
    again = _restart(rig, monkeypatch, path)
    (run,) = again.coord.view()['waiting']
    assert run['options']['many'] is True
    built = []
    real = doctor_routes._dedupe_start

    def spy(merges, user_id, *, many, grouped=True):
        built.append(([m.keep for m in merges], many, grouped))
        return real(merges, user_id, many=many, grouped=grouped)

    monkeypatch.setattr(doctor_routes, '_dedupe_start', spy)
    app_state.state.upgrade_runner = FakeRunner()
    again.coord.tick()
    assert built == [(['a.mp3'], True, True)]
    assert doctor_ready == ['dedupe']


def test_a_queued_playlist_repair_starts_after_a_restart(
    client, rig, monkeypatch, tmp_path, doctor_ready
):
    path = tmp_path / 'maintenance.json'
    rig.coord.configure(path)
    _slot_held()
    out = client.post(
        '/api/doctor/playlists/apply',
        json={'merge': [['a.m3u', 'b.m3u']], 'apart': []},
    )
    _assert_waits(out, rig, 'doctor_playlists')
    again = _restart(rig, monkeypatch, path)
    (run,) = again.coord.view()['waiting']
    assert run['options']['merge'] == [['a.m3u', 'b.m3u']]
    assert run.get('hand_fix') is True
    app_state.state.upgrade_runner = FakeRunner()
    again.coord.tick()
    assert doctor_ready == ['playlists']


def test_an_upload_after_a_restart_lets_go_of_that_songs_old_upload(
    client, monkeypatch, tmp_path
):
    import os  # noqa: PLC0415

    library_tools, target = _upload_rig(monkeypatch, tmp_path)
    other = tmp_path / 'b.mp3'
    other.write_bytes(b'old')
    monkeypatch.setattr(
        library_tools,
        '_replaceable_track',
        lambda file: (tmp_path / file, {'title': 'T', 'artist': 'A'}),
    )
    old = tmp_path / 'a.downtify-upgrade.upload.0000.mp3'
    old.write_bytes(b'kept by a run a restart stopped')
    path = tmp_path / 'maintenance.json'
    path.write_text(
        json.dumps({
            'interrupted': [
                {
                    'run_id': 'old',
                    'kind': 'replace_audio',
                    'options': {'file': 'a.mp3', 'staged': str(old)},
                }
            ]
        }),
        encoding='utf-8',
    )
    rig = Rig(MemoryReading(int(0.5 * GB), None, None, 'cgroup2'))
    rig.coord.configure(path)
    monkeypatch.setattr(coordinator_module, 'coordinator', rig.coord)
    _doctor_held(monkeypatch)
    # Song B's upload leaves song A's row (and its file) alone.
    out = client.post(
        '/api/library/replace/upload?file=b.mp3&name=new.mp3', content=b'b'
    )
    _assert_waits(out, rig, 'replace_audio')
    assert [r['run_id'] for r in rig.coord.view()['interrupted']] == ['old']
    assert os.path.exists(old)
    # Song A uploaded again replaces the row: its old upload goes.
    out = _upload(client, b'a')
    _assert_waits(out, rig, 'replace_audio')
    assert rig.coord.view()['interrupted'] == []
    assert not os.path.exists(old)


# -- Resume buttons and repeat requests take their turn too --------------


class LoudnessRunner:
    """Stands in for the loudness analyzer."""

    def __init__(self, active=False):
        self.active = active
        self.calls: list = []

    def status(self):
        return {'active': self.active, 'paused': not self.active}

    def start(self, files):
        self.calls.append(('start', list(files)))
        self.active = True

    def resume(self):
        self.calls.append(('resume',))
        self.active = True

    def pause(self):
        self.calls.append(('pause',))


def _loudness_ready(monkeypatch, active=False):
    runner = LoudnessRunner(active)
    monkeypatch.setattr(app_state.state, 'loudness_analyzer', runner)
    monkeypatch.setattr(
        access, 'listing_for_request', lambda ctx: [{'file': 'a.mp3'}]
    )
    return runner


def test_loudness_from_its_own_page_waits_while_another_job_runs(
    client, rig, monkeypatch
):
    runner = _loudness_ready(monkeypatch)
    _doctor_held(monkeypatch)
    out = client.post('/api/library/loudness/start')
    _assert_waits(out, rig, 'loudness')
    assert runner.calls == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert runner.calls == [('start', ['a.mp3'])]


def test_loudness_resume_waits_its_turn_and_starts_nothing(
    client, rig, monkeypatch
):
    runner = _loudness_ready(monkeypatch)
    _doctor_held(monkeypatch)
    out = client.post('/api/library/loudness/resume')
    _assert_waits(out, rig, 'loudness')
    assert runner.calls == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    # Its turn: it carries on where it stopped, it does not start over.
    assert runner.calls == [('resume',)]


def test_loudness_resume_with_nothing_else_running_resumes_at_once(
    client, rig, monkeypatch
):
    runner = _loudness_ready(monkeypatch)
    out = client.post('/api/library/loudness/resume')
    assert out.status_code == 200
    assert out.json()['active'] is True
    assert runner.calls == [('resume',)]


def test_loudness_resume_is_refused_while_a_scan_runs(
    client, rig, monkeypatch
):
    runner = _loudness_ready(monkeypatch, active=True)
    out = client.post('/api/library/loudness/resume')
    assert out.status_code == 409
    assert runner.calls == []
    assert _waiting(rig) == []


def test_loudness_pause_is_not_queued(client, rig, monkeypatch):
    runner = _loudness_ready(monkeypatch, active=True)
    _doctor_held(monkeypatch)
    out = client.post('/api/library/loudness/pause')
    assert out.status_code == 200
    assert runner.calls == [('pause',)]


def test_a_newer_loudness_choice_wins_in_line(client, rig, monkeypatch):
    runner = _loudness_ready(monkeypatch)
    _doctor_held(monkeypatch)
    first = client.post('/api/library/loudness/resume')
    second = client.post('/api/library/loudness/start')
    assert second.status_code == 202
    assert second.json()['run_id'] == first.json()['run_id']
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert runner.calls == [('start', ['a.mp3'])]


def test_upgrade_resume_after_a_finalization_error_waits_its_turn(
    client, rig, monkeypatch
):
    runner = FakeRunner('paused')
    runner.finalization_error = 'Deemix import failed'
    app_state.state.upgrade_runner = runner
    _doctor_held(monkeypatch)
    out = client.post('/api/library/upgrade/resume')
    _assert_waits(out, rig, 'upgrade_run')
    assert runner.scans == []
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    assert runner.scans == ['resume']


def test_a_paused_upgrade_resumes_at_once_it_holds_the_turn(
    client, rig, monkeypatch
):
    # Paused by hand: the upgrade still counts as running, so it is its
    # own turn and must not wait behind itself.
    runner = FakeRunner('paused')
    app_state.state.upgrade_runner = runner
    out = client.post('/api/library/upgrade/resume')
    assert out.status_code == 200
    assert runner.scans == ['resume']
    assert _waiting(rig) == []


def test_a_manual_ratings_run_joining_a_waiting_preview_wins(
    client, rig, monkeypatch
):
    ratings = _ratings_ready(monkeypatch)
    _doctor_held(monkeypatch)
    started = []
    monkeypatch.setattr(
        ratings,
        'start_run',
        lambda **kw: started.append(kw) or {'state': 'running'},
    )
    first = client.post('/api/navidrome/ratings/run', json={'preview': True})
    second = client.post('/api/navidrome/ratings/run', json={'preview': False})
    assert second.status_code == 202
    assert second.json()['run_id'] == first.json()['run_id']
    doctor_routes._job['state'] = 'done'
    rig.coord.tick()
    (call,) = started
    assert call['preview'] is False
    assert call['trigger'] == 'manual'


SECTIONS = {
    'upgrade_scan': 'library-upgrade',
    'upgrade_run': 'library-upgrade',
    'low_bitrate_find': 'low-bitrate',
    'low_bitrate_replace': 'low-bitrate',
    'youtube_upgrade': 'youtube-upgrade',
    'youtube_recheck': 'youtube-upgrade',
}

DOCTOR_KINDS = (
    'doctor_health',
    'doctor_formats',
    'doctor_convert',
    'doctor_broken',
    'doctor_slskd',
    'doctor_slskd_clean',
    'doctor_navidrome',
    'doctor_dedupe',
    'doctor_redownload',
    'doctor_leftovers_clean',
    'doctor_albums',
    'doctor_merge',
    'doctor_playlists',
)


def test_doctor_and_tools_point_to_their_sections(client, rig):
    from downtify.web import routers  # noqa: F401, PLC0415

    kinds = rig.coord.view()['kinds']
    expected = {kind: 'doctor' for kind in DOCTOR_KINDS}
    expected.update(
        loudness='loudness',
        ratings='ratings',
        artist_art_sharpen='artist-pictures',
    )
    for kind, section in expected.items():
        assert kinds[kind]['screen'] == 'Maintenance', kind
        assert kinds[kind]['section'] == section, kind
    # A single-song fix stays in the library.
    assert kinds['replace_audio']['screen'] == 'Library'
    assert not kinds['replace_audio']['section']


def test_running_rows_say_which_are_hand_fixes(client, rig):
    # The page opens a section for a run that starts, but not for each
    # fix asked for by hand (an AI helper apply queues one per song).
    from downtify.web import routers  # noqa: F401, PLC0415

    assert maintenance_routes._hand_fix('doctor_merge') is True
    assert maintenance_routes._hand_fix('doctor_playlists') is True
    assert maintenance_routes._hand_fix('replace_audio') is True
    assert maintenance_routes._hand_fix('doctor_health') is False
    assert maintenance_routes._hand_fix('no_such_kind') is False


def test_view_has_doctor_count(client, rig, monkeypatch):
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    assert body['sections']['doctor'] == {'count': None}

    health = {
        'slskd': {'in_place': False, 'leftovers': 4},
        'duplicates': {'groups': [{}, {}]},
        'playlists': {'groups': [{}]},
        'relinked': {'songs': 9},
        'navidrome': {
            'enabled': True,
            'duplicates': [{}],
            'orphans': [{}, {}],
        },
    }
    monkeypatch.setattr(
        doctor_routes, '_last', {'health': {'at': 'x', 'result': health}}
    )
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    # 4 slskd leftovers + 2 duplicate groups + 1 playlist group + 3 Navidrome
    assert body['sections']['doctor'] == {'count': 10}

    health['slskd']['in_place'] = True
    health['navidrome'] = {'enabled': False}
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    assert body['sections']['doctor'] == {'count': 3}


def test_moved_jobs_point_to_their_section(client, rig):
    from downtify.web import routers  # noqa: F401, PLC0415

    kinds = rig.coord.view()['kinds']
    for kind, section in SECTIONS.items():
        assert kinds[kind] == {
            'title': kinds[kind]['title'],
            'screen': 'Maintenance',
            'section': section,
        }, kind
    startable = {
        r['kind']: r
        for r in client.get('/api/maintenance').json()['startable']
    }
    for kind, section in SECTIONS.items():
        assert startable[kind]['screen'] == 'Maintenance', kind
        assert startable[kind]['section'] == section, kind
    assert maintenance_routes._SCREENS['youtube_upgrade'] == 'Maintenance'


def test_every_view_row_has_a_section(client, rig, monkeypatch):
    monkeypatch.setattr(
        notification_routes.wanted_routes,
        '_job',
        {'id': 'w1', 'running': True, 'kind': 'check', 'done': 1, 'total': 4},
    )
    rig.coord.request('doctor_formats', lambda: None)
    waited = client.post('/api/library/upgrade/scan', json={})
    assert waited.status_code == 202
    rig.coord.refresh()
    body = client.get('/api/maintenance').json()
    by_kind = {r['kind']: r for r in body['running']}
    # Not a board job: no section.
    assert not by_kind['wanted']['section']
    assert by_kind['doctor_formats']['section'] == 'doctor'
    (wait,) = body['waiting']
    assert wait['section'] == 'library-upgrade'


def test_interrupted_and_history_rows_have_a_section(client, rig):
    rig.coord._interrupted = [
        {'run_id': 'i1', 'kind': 'low_bitrate_find', 'state': 'interrupted'}
    ]
    rig.coord._history = [
        {'run_id': 'h1', 'kind': 'youtube_upgrade', 'state': 'done'}
    ]
    body = client.get('/api/maintenance').json()
    (interrupted,) = body['interrupted']
    assert interrupted['section'] == 'low-bitrate'
    (history,) = body['history']
    assert history['section'] == 'youtube-upgrade'


def test_view_has_section_counts(client, rig, monkeypatch, tmp_path):
    monkeypatch.setattr(app_state.state, 'youtube_upgrade', None)
    monkeypatch.setattr(low_bitrate_routes, '_last_report_total', None)
    monkeypatch.setattr(maintenance_routes.artist_art_sharpen, '_run', None)
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    # Nothing scanned or stored yet.
    assert body['sections'] == {
        'artist-pictures': None,
        'library-upgrade': {'count': None},
        'youtube-upgrade': {'count': None},
        'low-bitrate': {'count': None},
        'doctor': {'count': None},
        'ai-helper': {
            'running': False,
            'waiting': 0,
            'doctor_busy': False,
            'stale': [],
        },
    }

    store = _youtube_ready(monkeypatch, tmp_path)
    store.upsert_found([
        {'file': 'a.mp3', 'status': 'failed', 'reason': 'no_results'},
        {'file': 'b.mp3', 'status': 'failed', 'reason': 'weak_match'},
        # Not a verdict on slskd's copies: Recheck leaves it, and so
        # does the header.
        {'file': 'e.mp3', 'status': 'failed', 'reason': 'search_failed'},
        {'file': 'c.mp3'},
        {'file': 'd.mp3', 'status': 'upgraded'},
    ])
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    assert body['sections']['youtube-upgrade'] == {'count': 2}

    # A store that has looked at files and found none without a copy
    # says 0.
    store.finish('a.mp3', 'upgraded')
    store.finish('b.mp3', 'upgraded')
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    assert body['sections']['youtube-upgrade'] == {'count': 0}

    # An empty store has looked at nothing yet: not known, never "0".
    _youtube_ready(monkeypatch, tmp_path / 'empty')
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    assert body['sections']['youtube-upgrade'] == {'count': None}


def test_view_says_whether_the_ai_helper_is_on(client, rig, monkeypatch):
    fresh = doctor_ai.Helper()
    monkeypatch.setattr(doctor_ai, 'helper', fresh)
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    assert body['sections']['ai-helper']['running'] is False
    # On: read fresh, not from the cached counts.
    fresh.start()
    body = client.get('/api/maintenance').json()
    assert body['sections']['ai-helper']['running'] is True
    fresh.stop()
    body = client.get('/api/maintenance').json()
    assert body['sections']['ai-helper']['running'] is False


def test_view_has_the_doctor_state_the_ai_helper_needs(
    client, rig, monkeypatch
):
    # The AI helper section follows the Doctor through this view: its
    # job running, the sections out of date, and the suggestions
    # waiting. All read fresh, never from the cached counts.
    fresh = doctor_ai.Helper()
    monkeypatch.setattr(doctor_ai, 'helper', fresh)
    monkeypatch.setattr(doctor_routes, '_job', {})
    monkeypatch.setattr(doctor_routes, '_stale', set())
    maintenance_routes.forget_section_counts()
    body = client.get('/api/maintenance').json()
    helper = body['sections']['ai-helper']
    assert helper['doctor_busy'] is False
    assert helper['stale'] == []
    assert helper['waiting'] == 0

    doctor_routes._job['state'] = 'running'
    doctor_routes._stale.update({'playlists', 'duplicates'})
    fresh.suggestions.append({'id': 'a', 'state': 'waiting', 'paths': []})
    fresh.suggestions.append({'id': 'b', 'state': 'applied', 'paths': []})
    body = client.get('/api/maintenance').json()
    helper = body['sections']['ai-helper']
    assert helper['doctor_busy'] is True
    assert helper['stale'] == ['duplicates', 'playlists']
    assert helper['waiting'] == 1

    # A re-check cleared them: the next read says so.
    doctor_routes._job['state'] = 'done'
    doctor_routes._stale.clear()
    body = client.get('/api/maintenance').json()
    helper = body['sections']['ai-helper']
    assert helper['doctor_busy'] is False
    assert helper['stale'] == []


def test_section_counts_are_kept_a_few_seconds(client, rig, monkeypatch):
    calls = []

    class Store:
        def counts(self):  # noqa: PLR6301
            calls.append('counts')
            return {'failed': 5, 'upgraded': 1}

        def count_no_copy(self):  # noqa: PLR6301
            calls.append('count_no_copy')
            return 5

    monkeypatch.setattr(app_state.state, 'youtube_upgrade', Store())
    maintenance_routes.forget_section_counts()
    first = client.get('/api/maintenance').json()['sections']
    second = client.get('/api/maintenance').json()['sections']
    assert first == second
    assert first['youtube-upgrade'] == {'count': 5}
    assert calls == ['counts', 'count_no_copy']


def _upgrade_db(tmp_path, monkeypatch):
    db = upgrade_store.LibraryUpgradeDB(tmp_path / 'lib.db')
    monkeypatch.setattr(
        app_state.state, 'upgrade_runner', SimpleNamespace(db=db)
    )
    return db


def _scanned_run(db, files=('a.mp3', 'b.mp3', 'c.mp3')):
    run_id = db.create_run(['art'], {})
    db.add_jobs(
        run_id,
        [{'file': f, 'categories': ['art', 'lyrics']} for f in files],
    )
    db.set_summary(run_id, {'tracks': len(files), 'categories': {'art': 3}})
    db.set_state(run_id, upgrade_store.STATE_READY)
    return run_id


def test_library_upgrade_count_without_a_finished_scan(tmp_path, monkeypatch):
    db = _upgrade_db(tmp_path, monkeypatch)
    assert maintenance_routes._library_upgrade_count() is None
    db.create_run(['art'], {})
    # Still scanning: nothing found yet.
    assert maintenance_routes._library_upgrade_count() is None
    # A runner without a store (as in the other tests): not known.
    monkeypatch.setattr(app_state.state, 'upgrade_runner', FakeRunner())
    assert maintenance_routes._library_upgrade_count() is None


def test_library_upgrade_count_ready_is_what_the_scan_found(
    tmp_path, monkeypatch
):
    db = _upgrade_db(tmp_path, monkeypatch)
    _scanned_run(db)
    assert maintenance_routes._library_upgrade_count() == 3


@pytest.mark.parametrize(
    'state', [upgrade_store.STATE_RUNNING, upgrade_store.STATE_PAUSED]
)
def test_library_upgrade_count_running_or_paused_is_what_is_left(
    tmp_path, monkeypatch, state
):
    db = _upgrade_db(tmp_path, monkeypatch)
    run_id = _scanned_run(db)
    db.set_state(run_id, upgrade_store.STATE_RUNNING)
    db.take_next(run_id)  # one running
    job = db.take_next(run_id)
    db.finish_job(run_id, job['file'], upgrade_store.JOB_DONE)
    db.set_state(run_id, state)
    # One finished; one running and one queued are still left.
    assert maintenance_routes._library_upgrade_count() == 2


@pytest.mark.parametrize(
    'state', [upgrade_store.STATE_DONE, upgrade_store.STATE_CANCELLED]
)
def test_library_upgrade_count_done_or_cancelled_is_not_shown(
    tmp_path, monkeypatch, state
):
    db = _upgrade_db(tmp_path, monkeypatch)
    run_id = _scanned_run(db)
    db.set_state(run_id, state)
    assert maintenance_routes._library_upgrade_count() is None


def test_low_bitrate_count_is_the_last_report(monkeypatch):
    monkeypatch.setattr(low_bitrate_routes, '_replacements', {})
    monkeypatch.setattr(low_bitrate_routes, '_last_report_total', None)
    assert low_bitrate_routes.report_total() is None
    monkeypatch.setattr(
        low_bitrate_routes,
        '_entries',
        lambda: {
            'a.mp3': {'file': 'a.mp3', 'bitrate': 96, 'size': 10},
            'b.mp3': {'file': 'b.mp3', 'bitrate': 320, 'size': 10},
        },
    )
    monkeypatch.setattr(
        low_bitrate_routes.lb,
        'report_rows',
        lambda entries, threshold: [
            {'file': e['file'], 'size': e['size']}
            for e in entries
            if e['bitrate'] < threshold
        ],
    )
    monkeypatch.setattr(low_bitrate_routes, '_sources', lambda rows, e: None)
    monkeypatch.setattr(low_bitrate_routes, '_slskd_ready', lambda: False)
    low_bitrate_routes._report(192)
    assert low_bitrate_routes.report_total() == 1


def test_low_bitrate_count_drops_as_replacements_finish(monkeypatch):
    monkeypatch.setattr(low_bitrate_routes, '_last_report_total', 2)
    low_bitrate_routes._replaced_one()
    assert low_bitrate_routes.report_total() == 1
    low_bitrate_routes._replaced_one()
    low_bitrate_routes._replaced_one()
    assert low_bitrate_routes.report_total() == 0
    # Before any report: still not known.
    monkeypatch.setattr(low_bitrate_routes, '_last_report_total', None)
    low_bitrate_routes._replaced_one()
    assert low_bitrate_routes.report_total() is None


@pytest.mark.parametrize('succeeds', [True, False])
def test_a_finished_replacement_lowers_the_low_bitrate_count(
    monkeypatch, tmp_path, succeeds
):
    from contextlib import asynccontextmanager  # noqa: PLC0415

    file = 'Artist/Album/a.mp3'
    monkeypatch.setattr(low_bitrate_routes, '_last_report_total', 3)
    monkeypatch.setattr(
        low_bitrate_routes, '_replacements', {file: {'state': 'queued'}}
    )
    monkeypatch.setattr(low_bitrate_routes, '_searches', {})
    job = {}
    monkeypatch.setattr(app_state.state, 'download_jobs', {'j1': job})
    monkeypatch.setattr(app_state.state, 'loop', None)

    async def no_broadcast(*args, **kwargs):
        return None

    async def turn(*args, **kwargs):
        return True

    @asynccontextmanager
    async def running(**kwargs):
        yield

    async def publish(file, new, downloaded, user_id):
        return {'new_file': 'Artist/Album/a.flac'}

    def fetch(*args, **kwargs):
        if not succeeds:
            raise low_bitrate_routes.lb.UpgradeError('transfer_failed')
        return tmp_path / 'download.flac'

    monkeypatch.setattr(low_bitrate_routes, '_broadcast', no_broadcast)
    monkeypatch.setattr(
        low_bitrate_routes.download_service, 'queue_turn', turn
    )
    monkeypatch.setattr(low_bitrate_routes.queue_pause, 'running', running)
    monkeypatch.setattr(
        low_bitrate_routes.maintenance_slots, 'semaphore', lambda: None
    )
    monkeypatch.setattr(
        low_bitrate_routes,
        'resolve_library_file',
        lambda f, ctx: tmp_path / 'a.mp3',
    )
    monkeypatch.setattr(low_bitrate_routes.lb, 'song_for_entry', lambda e: {})
    monkeypatch.setattr(low_bitrate_routes.lb, 'fetch_candidate', fetch)
    monkeypatch.setattr(
        low_bitrate_routes.lb,
        'place_upgrade',
        lambda old, downloaded: (tmp_path / 'a.flac', {}),
    )
    monkeypatch.setattr(low_bitrate_routes, 'publish_replacement', publish)
    monkeypatch.setattr(
        low_bitrate_routes.library_events,
        'announce_library_changed',
        lambda: None,
    )
    asyncio.run(low_bitrate_routes._run('j1', {}, file, {}, {}, 1))
    assert low_bitrate_routes._replacements[file]['state'] == (
        'done' if succeeds else 'error'
    )
    assert low_bitrate_routes.report_total() == (2 if succeeds else 3)


# ── the board's Stop ────────────────────────────────────────────────


def test_a_running_queue_run_with_a_stop_is_stoppable(client, rig):
    rig.coord.request('doctor_convert', lambda: None)
    (row,) = client.get('/api/maintenance').json()['running']
    assert row['stoppable'] is True


def test_a_kind_without_a_stop_is_not_stoppable(client, rig):
    rig.coord.request('low_bitrate_find', lambda: None)
    (row,) = client.get('/api/maintenance').json()['running']
    assert row['stoppable'] is False
    resp = client.post(f'/api/maintenance/runs/{row["run_id"]}/stop')
    assert resp.status_code == 409
    assert resp.json()['detail'] == {'code': 'cannot_stop'}


def test_stop_cancels_the_running_doctor_job(client, rig, monkeypatch):
    started = rig.coord.request('doctor_convert', lambda: None)
    job = {'id': 'c1', 'kind': 'convert', 'state': 'running'}
    monkeypatch.setattr(doctor_routes, '_job', job)
    resp = client.post(f'/api/maintenance/runs/{started["run_id"]}/stop')
    assert resp.status_code == 200
    assert resp.json() == {'stopping': started['run_id']}
    assert job['cancel'] is True


def test_stop_ends_the_artist_picture_pass(client, rig, monkeypatch):
    from downtify.discovery import artist_art_sharpen  # noqa: PLC0415

    monkeypatch.setattr(
        artist_art_sharpen, '_run', {'id': 'r', 'active': True}
    )
    monkeypatch.setattr(artist_art_sharpen, '_stop', False)
    started = rig.coord.request('artist_art_sharpen', lambda: None)
    resp = client.post(f'/api/maintenance/runs/{started["run_id"]}/stop')
    assert resp.status_code == 200
    assert artist_art_sharpen._stop is True


def test_stop_of_a_run_not_running_is_a_404(client, rig):
    resp = client.post('/api/maintenance/runs/nope/stop')
    assert resp.status_code == 404


def test_the_view_shows_how_far_the_artist_pass_got(client, rig, monkeypatch):
    from downtify.discovery import artist_art_sharpen  # noqa: PLC0415

    monkeypatch.setattr(
        artist_art_sharpen,
        '_run',
        {
            'id': 'r',
            'active': True,
            'done': 40,
            'total': 900,
            'replaced': 3,
            'kept': 20,
            'skipped': 17,
            'stopped': '',
            'error': '',
        },
    )
    pictures = client.get('/api/maintenance').json()['sections'][
        'artist-pictures'
    ]
    assert pictures['done'] == 40
    assert pictures['total'] == 900
    assert pictures['replaced'] == 3


def test_every_stop_names_a_registered_kind():
    from downtify.maintenance import jobs  # noqa: PLC0415

    assert set(maintenance_routes.STOPS) <= set(jobs.all_specs())


def test_the_daily_pass_steps_aside_for_a_waiting_job(rig, monkeypatch):
    from downtify.discovery import artist_art_sharpen  # noqa: PLC0415
    from downtify.maintenance import jobs  # noqa: PLC0415
    from downtify.services import artists as artist_service  # noqa: PLC0415
    from downtify.web.routes import artists  # noqa: F401, PLC0415

    monkeypatch.setattr(artist_art_sharpen, '_run', None)
    monkeypatch.setattr(
        artist_service, 'artist_image_kinds_to_save', lambda s: ('photo',)
    )
    monkeypatch.setattr(
        artist_service, 'artist_profile_download_dir', lambda: '/x'
    )
    seen = {}

    def fake_start(download_dir, kinds, spawn, still_wanted, step_aside):
        seen['still_wanted'] = still_wanted
        seen['step_aside'] = step_aside

    monkeypatch.setattr(artist_art_sharpen, 'start_pass', fake_start)
    jobs.get('artist_art_sharpen').build({'daily': True})()
    assert seen['step_aside']() is False
    rig.coord._waiting = [
        {'run_id': 'w', 'kind': 'doctor_formats', 'state': 'waiting'}
    ]
    assert seen['step_aside']() is True
    # A pass started by hand runs to its end.
    jobs.get('artist_art_sharpen').build({})()
    assert seen['step_aside']() is False
    # Switching the photo setting off stops photos.
    monkeypatch.setattr(
        artist_service, 'artist_image_kinds_to_save', lambda s: ()
    )
    assert seen['still_wanted']('photo') is False


def test_find_formats_opens_its_section_while_no_format_is_picked(
    client, rig, monkeypatch
):
    """With no formats saved, "Find formats to convert" has nothing to
    look for: the page offers its section (where they are picked), not a
    Start that can only be refused."""

    settings = dict(doctor_routes._state_settings() or {})
    settings['avoid_formats'] = []
    monkeypatch.setattr(doctor_routes, '_state_settings', lambda: settings)

    body = client.get('/api/maintenance').json()
    formats = next(
        s for s in body['startable'] if s['kind'] == 'doctor_formats'
    )
    assert formats['can_start'] is False

    settings['avoid_formats'] = ['flac']
    body = client.get('/api/maintenance').json()
    formats = next(
        s for s in body['startable'] if s['kind'] == 'doctor_formats'
    )
    assert formats['can_start'] is True
