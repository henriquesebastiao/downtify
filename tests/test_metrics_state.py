"""What the metrics page reads from the running server when it is
asked for (``downtify/services/metrics.py``): queue, clients,
maintenance jobs, cookies - and what is kept between scrapes (disks,
library, watches) because reading it is too slow for every scrape, or
may hang."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from downtify.core import metrics
from downtify.core import paths as core_paths
from downtify.downloads.queue import queue_pause
from downtify.integrations.notifications import Task
from downtify.library import paths_cache
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance.coordinator import Coordinator
from downtify.maintenance.memory import MemoryReading
from downtify.monitor.core import PlaylistMonitorDB
from downtify.services import metrics as metrics_service
from downtify.services import state as app_state
from downtify.services.state import ConnectionManager
from downtify.sources.ytdlp.cookies import UNKNOWN_HEALTH


def samples(collector: metrics_service.StateCollector) -> dict:
    """Every sample one scrape yields, by name and labels."""

    return {
        (sample.name, tuple(sorted(sample.labels.items()))): sample.value
        for family in collector.collect()
        for sample in family.samples
    }


def now(work) -> None:
    """Take a kept reading at once, not on a background thread."""

    work()


@pytest.fixture
def collector(monkeypatch, tmp_path):
    """A collector over a server that just started: nothing queued, no
    library listing, no watches, its folders under ``tmp_path``."""

    state = app_state.state
    monkeypatch.setattr(state, 'download_jobs', {})
    monkeypatch.setattr(state, 'connections', ConnectionManager())
    monkeypatch.setattr(state, 'monitor_db', None)
    monkeypatch.setattr(state, 'cookies_store', None)
    monkeypatch.setattr(
        state, 'downloader', SimpleNamespace(download_dir=tmp_path)
    )
    monkeypatch.setattr(state, 'library_trash', None)
    monkeypatch.setattr(state, 'track_index', None)
    monkeypatch.setattr(state, 'metadata_cache', None)
    monkeypatch.setattr(state, 'playlist_catalog', None)
    monkeypatch.setattr(coordinator_module, 'coordinator', None)
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', tmp_path)
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path)
    paths_cache.drop_listing_memory_caches()
    yield metrics_service.StateCollector(spawn=now)
    paths_cache.drop_listing_memory_caches()


# ── Read from memory on every scrape ────────────────────────────────────


def test_uptime_is_on_the_page(monkeypatch, collector):
    monkeypatch.setattr(metrics, 'uptime', lambda: 90.0)

    assert samples(collector)['downtify_uptime_seconds', ()] == 90.0


def test_the_queue_is_counted_by_status(monkeypatch, collector):
    monkeypatch.setattr(
        app_state.state,
        'download_jobs',
        {
            'a': {'status': 'queued'},
            'b': {'status': 'queued'},
            'c': {'status': 'error'},
        },
    )

    found = samples(collector)

    assert found['downtify_queue_jobs', (('status', 'queued'),)] == 2
    assert found['downtify_queue_jobs', (('status', 'downloading'),)] == 0
    assert found['downtify_queue_jobs', (('status', 'done'),)] == 0
    assert found['downtify_queue_jobs', (('status', 'error'),)] == 1


def test_a_paused_queue_shows(collector):
    was_paused = queue_pause.paused
    try:
        queue_pause.pause()
        assert samples(collector)['downtify_queue_paused', ()] == 1
        queue_pause.resume()
        assert samples(collector)['downtify_queue_paused', ()] == 0
    finally:
        if was_paused:
            queue_pause.pause()
        else:
            queue_pause.resume()


def test_the_disks_are_read(collector):
    found = samples(collector)

    for folder in ('downloads', 'data'):
        labels = (('folder', folder),)
        assert found['downtify_disk_size_bytes', labels] > 0
        assert (
            0
            <= found['downtify_disk_free_bytes', labels]
            <= found['downtify_disk_size_bytes', labels]
        )


def test_a_missing_folder_is_left_out(monkeypatch, tmp_path, collector):
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path / 'gone')

    found = samples(collector)

    assert ('downtify_disk_free_bytes', (('folder', 'data'),)) not in found
    assert ('downtify_disk_free_bytes', (('folder', 'downloads'),)) in found


def test_connected_clients_are_counted(collector):
    connections = app_state.state.connections
    assert samples(collector)['downtify_websocket_clients', ()] == 0

    connections._clients.update({'a': object(), 'b': object()})

    assert connections.count() == 2
    assert samples(collector)['downtify_websocket_clients', ()] == 2


def test_one_broken_reading_does_not_break_the_scrape(monkeypatch, collector):
    monkeypatch.setattr(app_state.state, 'connections', None)

    found = samples(collector)

    assert ('downtify_websocket_clients', ()) not in found
    assert found['downtify_queue_jobs', (('status', 'queued'),)] == 0
    assert ('downtify_disk_free_bytes', (('folder', 'downloads'),)) in found


# ── Maintenance jobs ────────────────────────────────────────────────────


def _coordinator(tasks: list[Task]) -> Coordinator:
    coord = Coordinator(
        sources=lambda: tasks,
        settings=dict,
        read=lambda: MemoryReading(None, None, None, 'unknown'),
        emit=lambda *told: None,
    )
    coord.refresh()
    return coord


def test_no_maintenance_jobs_before_the_coordinator_is_there(collector):
    names = {name for name, _labels in samples(collector)}

    assert 'downtify_maintenance_jobs' not in names
    assert 'downtify_maintenance_paused' not in names


def test_running_maintenance_jobs_are_counted_by_kind(monkeypatch, collector):
    coord = _coordinator([
        Task('r1', 'ratings', 'Star ratings', 'running', done=30, total=120),
        Task('b1', 'backup', 'Backup', 'running'),
        Task('b0', 'backup', 'Backup', 'done', done=5, total=5),
    ])
    monkeypatch.setattr(coordinator_module, 'coordinator', coord)

    found = samples(collector)

    def jobs(kind: str, state: str) -> float | None:
        labels = (('kind', kind), ('state', state))
        return found.get(('downtify_maintenance_jobs', labels))

    assert jobs('ratings', 'running') == 1
    assert jobs('backup', 'running') == 1
    assert jobs('backup', 'waiting') is None
    done = found['downtify_maintenance_job_items_done', (('kind', 'ratings'),)]
    total = found['downtify_maintenance_job_items', (('kind', 'ratings'),)]
    assert (done, total) == (30, 120)
    assert found['downtify_maintenance_paused', ()] == 0


def test_a_paused_maintenance_line_shows(monkeypatch, collector):
    coord = _coordinator([])
    coord.set_paused(True)
    monkeypatch.setattr(coordinator_module, 'coordinator', coord)

    assert samples(collector)['downtify_maintenance_paused', ()] == 1


# ── YouTube cookies ─────────────────────────────────────────────────────


def test_no_cookie_state_without_a_cookie_store(collector):
    names = {name for name, _labels in samples(collector)}

    assert 'downtify_youtube_cookies_state' not in names


def test_the_cookie_state_is_named(monkeypatch, collector):
    store = SimpleNamespace(
        health={
            **UNKNOWN_HEALTH,
            'state': 'signed_out',
            'bot_check_at': '2026-12-20T10:00:00+00:00',
        }
    )
    monkeypatch.setattr(app_state.state, 'cookies_store', store)

    found = samples(collector)

    states = {
        dict(labels)['state']: value
        for (name, labels), value in found.items()
        if name == 'downtify_youtube_cookies_state'
    }
    assert states == {'signed_out': 1}
    assert (
        found['downtify_youtube_bot_check_timestamp_seconds', ()]
        == 1797760800.0
    )


def test_no_bot_check_time_until_one_was_met(monkeypatch, collector):
    store = SimpleNamespace(health=dict(UNKNOWN_HEALTH))
    monkeypatch.setattr(app_state.state, 'cookies_store', store)

    found = samples(collector)

    assert (
        found['downtify_youtube_cookies_state', (('state', 'unknown'),)] == 1
    )
    assert ('downtify_youtube_bot_check_timestamp_seconds', ()) not in found


# ── The last library scan ───────────────────────────────────────────────


def test_the_last_library_scan_is_on_the_page_once_known(
    monkeypatch, collector
):
    name = ('downtify_library_last_scan_timestamp_seconds', ())
    monkeypatch.setattr(metrics, '_library_scan', None)
    assert name not in samples(collector)

    metrics.note_library_scan(now=1_800_000_000.0)

    assert samples(collector)[name] == 1_800_000_000.0


# ── Kept: the library ───────────────────────────────────────────────────

ENTRIES = [
    {
        'file': 'AC-DC/Back in Black/01.mp3',
        'title': 'Hells Bells',
        'artist': 'AC/DC',
        'album': 'Back in Black',
        'size': 10,
    },
    {
        'file': 'AC-DC/Back in Black/02.mp3',
        'title': 'Shoot to Thrill',
        'artist': 'AC/DC',
        'album': 'Back in Black',
        'size': 5,
    },
    {
        'file': 'Dire Straits/Making Movies/01.flac',
        'title': 'Tunnel of Love',
        'artist': 'Dire Straits',
        'album': 'Making Movies',
        'size': None,
    },
]


def test_a_cold_listing_leaves_the_library_out(collector):
    found = samples(collector)

    assert ('downtify_library_tracks', ()) not in found
    assert ('downtify_library_albums', ()) not in found
    assert ('downtify_queue_jobs', (('status', 'queued'),)) in found


def test_the_library_is_counted_from_the_cached_listing(collector):
    paths_cache.store_cached_track_entries(
        app_state.library_context(), ENTRIES, provisional=True
    )

    found = samples(collector)

    assert found['downtify_library_tracks', ()] == 3
    assert found['downtify_library_albums', ()] == 2
    assert found['downtify_library_artists', ()] == 2
    assert found['downtify_library_size_bytes', ()] == 15


# ── Kept: the watches ───────────────────────────────────────────────────


def test_no_watches_without_a_watch_database(collector):
    names = {name for name, _labels in samples(collector)}

    assert 'downtify_watches' not in names


def test_enabled_watches_are_counted_by_kind(monkeypatch, tmp_path, collector):
    db = PlaylistMonitorDB(tmp_path / 'monitor.db')
    first = db.add_playlist('p1', 'Mix', 'https://x.test/p1', 60)
    db.add_playlist('p2', 'Other', 'https://x.test/p2', 60)
    off = db.add_playlist('p3', 'Off', 'https://x.test/p3', 60)
    db.add_playlist('a1', 'AC/DC', 'https://x.test/a1', 60, kind='artist')
    db.update_playlist(off.id, enabled=False)
    db.update_playlist(first.id, last_checked='2026-12-20T10:00:00+00:00')
    monkeypatch.setattr(app_state.state, 'monitor_db', db)

    found = samples(collector)

    assert found['downtify_watches', (('kind', 'playlist'),)] == 2
    assert found['downtify_watches', (('kind', 'artist'),)] == 1
    checked = 'downtify_watch_last_check_timestamp_seconds'
    assert found[checked, (('kind', 'playlist'),)] == 1797760800.0
    assert (checked, (('kind', 'artist'),)) not in found


# ── Keeping a reading ───────────────────────────────────────────────────


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_a_kept_reading_is_taken_again_only_when_it_is_old():
    clock = _Clock()
    taken: list[float] = []

    def read() -> list:
        taken.append(clock.now)
        return [len(taken)]

    kept = metrics_service.Kept(read, 60, spawn=now, clock=clock)

    assert kept() == [1]
    clock.now += 59
    assert kept() == [1]
    clock.now += 1
    assert kept() == [2]
    assert taken == [1000.0, 1060.0]


def test_a_scrape_does_not_wait_for_a_kept_reading():
    waiting: list = []
    kept = metrics_service.Kept(lambda: ['ready'], 60, spawn=waiting.append)

    assert kept() == []
    assert kept() == []
    assert len(waiting) == 1  # one reading under way, not one per scrape

    waiting.pop()()

    assert kept() == ['ready']


def test_a_kept_reading_that_fails_is_left_out():
    clock = _Clock()
    answers = iter([['good'], RuntimeError('database is locked')])

    def read() -> list:
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    kept = metrics_service.Kept(read, 60, spawn=now, clock=clock)

    assert kept() == ['good']
    clock.now += 60
    assert kept() == []


def test_a_reading_can_be_added_to_the_collector(collector):
    collector.add(lambda: metrics_service.gauge('extra_value', 'Extra.', 7))

    assert samples(collector)['extra_value', ()] == 7


def test_register_adds_the_collector_once():
    metrics_service.register()
    metrics_service.register()

    page = metrics.render()[0].decode()

    assert page.count('# TYPE downtify_queue_jobs gauge') == 1


# ── A reading that goes wrong must not go unnoticed ─────────────────────


def test_a_kept_reading_whose_refresh_never_returns_is_dropped():
    clock = _Clock()
    asked: list = []
    kept = metrics_service.Kept(
        lambda: ['ready'], 60, spawn=asked.append, clock=clock
    )
    kept()
    asked.pop()()
    clock.now += 60

    # The new reading is asked for and never comes back.
    assert kept() == ['ready']
    clock.now += metrics_service.STUCK_SECONDS

    assert kept() == []


def test_a_kept_reading_is_asked_again_when_no_thread_could_start():
    calls: list = []

    def spawn(work) -> None:
        calls.append(work)
        if len(calls) == 1:
            raise RuntimeError("can't start new thread")
        work()

    kept = metrics_service.Kept(lambda: ['ready'], 60, spawn=spawn)

    assert kept() == []
    assert kept() == ['ready']


def test_a_scrape_does_not_read_the_disks_itself(monkeypatch, collector):
    """A folder on a network share that hangs must hold one background
    thread, not every scrape."""

    asked: list = []
    monkeypatch.setattr(metrics_service.shutil, 'disk_usage', asked.append)
    waiting = metrics_service.StateCollector(spawn=lambda work: None)

    names = {family.name for family in waiting.collect()}

    assert asked == []
    assert 'downtify_disk_free_bytes' not in names
