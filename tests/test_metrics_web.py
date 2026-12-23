"""The metrics whose source lives in the web layer
(``downtify/web/metrics.py``): the AI helper's MCP endpoint, what the
Maintenance sections still have to do and what the Wanted page misses."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from downtify.doctor import ai as doctor_ai
from downtify.library import paths_cache
from downtify.monitor.core import PlaylistMonitorDB
from downtify.services import metrics as metrics_service
from downtify.services import state as app_state
from downtify.web import metrics as web_metrics
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import wanted as wanted_routes


def samples(families) -> dict:
    return {
        (sample.name, tuple(sorted(sample.labels.items()))): sample.value
        for family in families
        for sample in family.samples
    }


# ── The AI helper's MCP endpoint ────────────────────────────────────────

LAST_REQUEST = ('downtify_mcp_last_request_timestamp_seconds', ())


@pytest.fixture
def helper(monkeypatch):
    fresh = doctor_ai.Helper()
    monkeypatch.setattr(web_metrics, 'helper', fresh)
    return fresh


def test_mcp_is_down_until_the_helper_is_started(helper):
    found = samples(web_metrics.mcp())

    assert found['downtify_mcp_up', ()] == 0
    assert LAST_REQUEST not in found


def test_mcp_is_up_while_the_helper_runs(helper):
    helper.start()

    found = samples(web_metrics.mcp())

    assert found['downtify_mcp_up', ()] == 1
    assert LAST_REQUEST not in found


def test_the_last_mcp_request_is_timed(helper):
    key = helper.start()
    before = time.time()

    assert helper.check(f'Bearer {key}')

    found = samples(web_metrics.mcp())
    assert before - 1 <= found[LAST_REQUEST] <= time.time() + 1


def test_the_last_mcp_request_stays_after_the_helper_stopped(helper):
    key = helper.start()
    helper.check(f'Bearer {key}')
    helper.stop()

    found = samples(web_metrics.mcp())

    assert found['downtify_mcp_up', ()] == 0
    assert LAST_REQUEST in found


# ── What the Maintenance sections still have to do ──────────────────────


def test_a_section_without_a_count_is_left_out(monkeypatch):
    monkeypatch.setattr(
        maintenance_routes,
        'section_counts',
        lambda: {
            'library-upgrade': {'count': 12},
            'youtube-upgrade': {'count': None},
            'low-bitrate': {'count': 0},
            'doctor': {'count': 3},
        },
    )

    found = samples(web_metrics.pending())

    assert found == {
        (
            'downtify_maintenance_pending',
            (('section', 'library-upgrade'),),
        ): 12,
        ('downtify_maintenance_pending', (('section', 'low-bitrate'),)): 0,
        ('downtify_maintenance_pending', (('section', 'doctor'),)): 3,
    }


def test_a_server_that_scanned_nothing_has_no_pending_counts(monkeypatch):
    for name in ('upgrade_runner', 'youtube_upgrade'):
        monkeypatch.setattr(app_state.state, name, None, raising=False)
    maintenance_routes.forget_section_counts()

    found = samples(web_metrics.pending())

    assert (
        'downtify_maintenance_pending',
        (('section', 'library-upgrade'),),
    ) not in found
    maintenance_routes.forget_section_counts()


# ── What the Wanted page misses ─────────────────────────────────────────


@pytest.fixture
def library(monkeypatch, tmp_path):
    """A server whose library is listed (one song)."""

    state = app_state.state
    monkeypatch.setattr(
        state, 'downloader', SimpleNamespace(download_dir=tmp_path)
    )
    for name in (
        'library_trash',
        'track_index',
        'metadata_cache',
        'playlist_catalog',
    ):
        monkeypatch.setattr(state, name, None)
    paths_cache.drop_listing_memory_caches()
    paths_cache.store_cached_track_entries(
        app_state.library_context(),
        [{'file': 'a.mp3', 'artist': 'AC/DC', 'title': 'Hells Bells'}],
        provisional=True,
    )
    yield
    paths_cache.drop_listing_memory_caches()


@pytest.fixture
def watches(monkeypatch, tmp_path):
    db = PlaylistMonitorDB(tmp_path / 'monitor.db')
    db.add_playlist('a1', 'AC/DC', 'https://x.test/a1', kind='artist')
    off = db.add_playlist('a2', 'Off', 'https://x.test/a2', kind='artist')
    db.update_playlist(off.id, enabled=False)
    db.add_playlist('p1', 'Mix', 'https://x.test/p1')
    monkeypatch.setattr(app_state.state, 'monitor_db', db)
    return db


def test_wanted_adds_up_the_enabled_artist_watches(
    monkeypatch, library, watches
):
    asked: list[list[str]] = []

    def wanted_view(db, artist_watches):
        asked.append([watch.name for watch in artist_watches])
        return {
            'artists': [],
            'totals': {
                'tracks': 41,
                'releases': 7,
                'artists': 1,
                'unchecked': 1,
                'unchecked_releases': 3,
                'upcoming': 0,
            },
        }

    monkeypatch.setattr(wanted_routes, 'wanted_view', wanted_view)

    found = samples(web_metrics.wanted())

    assert asked == [['AC/DC']]
    assert found == {
        ('downtify_wanted_missing_tracks', ()): 41,
        ('downtify_wanted_missing_releases', ()): 7,
        ('downtify_wanted_unchecked_releases', ()): 3,
    }


def test_wanted_with_the_real_view_of_a_watch_never_checked(library, watches):
    found = samples(web_metrics.wanted())

    assert found[('downtify_wanted_missing_tracks', ())] == 0


def test_wanted_is_left_out_while_the_library_is_not_listed(
    monkeypatch, library, watches
):
    paths_cache.drop_listing_memory_caches()
    monkeypatch.setattr(
        wanted_routes,
        'wanted_view',
        lambda db, artist_watches: pytest.fail('it would walk the library'),
    )

    assert samples(web_metrics.wanted()) == {}


def test_wanted_is_left_out_without_a_watch_database(monkeypatch, library):
    monkeypatch.setattr(app_state.state, 'monitor_db', None)

    assert samples(web_metrics.wanted()) == {}


# ── On the page ─────────────────────────────────────────────────────────


def test_the_web_readings_are_on_the_collector():
    names = {family.name for family in metrics_service.collector.collect()}

    assert 'downtify_mcp_up' in names
