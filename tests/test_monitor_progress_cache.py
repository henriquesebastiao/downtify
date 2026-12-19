"""The Monitor page's progress cache (``downtify/monitor/progress_cache.py``)."""

from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest

from downtify.core import paths
from downtify.monitor import progress_cache as pc
from downtify.web.routes import monitor as routes


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Spawner:
    """Holds background work until the test runs it."""

    def __init__(self) -> None:
        self.jobs = []

    def __call__(self, work) -> None:
        self.jobs.append(work)

    def run_all(self) -> None:
        jobs, self.jobs = self.jobs, []
        for job in jobs:
            job()


def _cache(tmp_path=None, **kw):
    clock, spawn = Clock(), Spawner()
    path = tmp_path / 'progress.json' if tmp_path else None
    cache = pc.ProgressCache(path, clock=clock, spawn=spawn, **kw)
    return cache, clock, spawn


def _counter(*answers):
    calls = []

    def compute():
        calls.append(1)
        return {'watches': [], 'n': answers[min(len(calls), len(answers)) - 1]}

    return compute, calls


def test_first_answer_is_worked_out_while_waiting():
    cache, _, spawn = _cache()
    compute, calls = _counter(1)
    got = cache.get(None, 'sig', compute)
    assert got['n'] == 1
    assert got['refreshing'] is False
    assert got['computed_at'] == 1000.0
    assert len(calls) == 1
    assert not spawn.jobs


def test_fresh_answer_comes_back_without_working_it_out_again():
    cache, clock, spawn = _cache()
    compute, calls = _counter(1)
    cache.get(None, 'sig', compute)
    clock.now += pc.MAX_AGE - 1
    got = cache.get(None, 'sig', compute)
    assert got['n'] == 1
    assert got['refreshing'] is False
    assert len(calls) == 1
    assert not spawn.jobs


def test_old_answer_comes_back_at_once_and_is_refreshed_behind():
    cache, clock, spawn = _cache()
    compute, calls = _counter(1, 2)
    cache.get(None, 'sig', compute)
    clock.now += pc.MAX_AGE
    got = cache.get(None, 'sig', compute)
    assert got['n'] == 1
    assert got['refreshing'] is True
    assert len(spawn.jobs) == 1
    # A second request meanwhile starts nothing more.
    assert cache.get(None, 'sig', compute)['refreshing'] is True
    assert len(spawn.jobs) == 1
    spawn.run_all()
    got = cache.get(None, 'sig', compute)
    assert got['n'] == 2
    assert got['refreshing'] is False
    assert len(calls) == 2


def test_changed_watches_refresh_but_not_more_often_than_the_gap():
    cache, clock, spawn = _cache()
    compute, _ = _counter(1, 2)
    cache.get(None, 'a', compute)
    clock.now += pc.MIN_GAP - 1
    got = cache.get(None, 'b', compute)
    assert got['n'] == 1
    assert got['refreshing'] is True
    assert not spawn.jobs
    clock.now += 1
    cache.get(None, 'b', compute)
    assert len(spawn.jobs) == 1
    spawn.run_all()
    got = cache.get(None, 'b', compute)
    assert got['n'] == 2
    assert got['refreshing'] is False


def test_each_scope_has_its_own_answer():
    cache, _, _ = _cache()
    cache.get(None, 'sig', lambda: {'who': 'admin'})
    cache.get(7, 'sig', lambda: {'who': 'user 7'})
    assert cache.get(None, 'sig', lambda: {'who': 'x'})['who'] == 'admin'
    assert cache.get(7, 'sig', lambda: {'who': 'x'})['who'] == 'user 7'


def test_a_failed_first_answer_raises_and_the_next_request_tries_again():
    cache, _, _ = _cache()

    def broken():
        raise RuntimeError('boom')

    with pytest.raises(RuntimeError, match='boom'):
        cache.get(None, 'sig', broken)
    assert cache.get(None, 'sig', lambda: {'n': 1})['n'] == 1


def test_a_failed_refresh_keeps_the_old_answer():
    cache, clock, spawn = _cache()
    cache.get(None, 'sig', lambda: {'n': 1})
    clock.now += pc.MAX_AGE

    def broken():
        raise RuntimeError('boom')

    cache.get(None, 'sig', broken)
    spawn.run_all()
    got = cache.get(None, 'sig', broken)
    assert got['n'] == 1


def test_waiting_requests_share_one_first_answer():
    started, release = threading.Event(), threading.Event()
    calls = []

    def slow():
        calls.append(1)
        started.set()
        release.wait(5)
        return {'n': len(calls)}

    cache = pc.ProgressCache(None)
    results = []
    first = threading.Thread(
        target=lambda: results.append(cache.get(None, 's', slow))
    )
    first.start()
    assert started.wait(5)
    second = threading.Thread(
        target=lambda: results.append(cache.get(None, 's', slow))
    )
    second.start()
    release.set()
    first.join(5)
    second.join(5)
    assert len(calls) == 1
    assert [r['n'] for r in results] == [1, 1]


def test_the_last_answer_survives_a_restart_as_stale(tmp_path):
    cache, clock, _ = _cache(tmp_path)
    cache.get(None, 'sig', lambda: {'n': 1})

    again, clock2, spawn2 = _cache(tmp_path)
    clock2.now = clock.now + pc.MIN_GAP
    got = again.get(None, 'sig', lambda: {'n': 2})
    assert got['n'] == 1
    assert got['refreshing'] is True
    assert len(spawn2.jobs) == 1
    spawn2.run_all()
    assert again.get(None, 'sig', lambda: {'n': 3})['n'] == 2


def test_an_unreadable_file_is_ignored(tmp_path):
    (tmp_path / 'progress.json').write_text('not json', encoding='utf-8')
    cache, _, _ = _cache(tmp_path)
    assert cache.get(None, 'sig', lambda: {'n': 1})['n'] == 1


def _watch(**kw):
    base = {
        'id': 1,
        'kind': 'artist',
        'spotify_id': 'abc',
        'enabled': True,
        'release_types': 'album,single',
        'musicbrainz_kinds': None,
        'last_track_count': 10,
        'last_checked': '2026-12-19T10:00:00',
    }
    return SimpleNamespace(**{**base, **kw})


def test_signature_follows_what_the_progress_depends_on():
    base = pc.watches_signature([_watch(), _watch(id=2)])
    assert base == pc.watches_signature([_watch(id=2), _watch()])
    for change in (
        {'last_checked': '2026-12-19T11:00:00'},
        {'last_track_count': 11},
        {'release_types': 'album'},
        {'musicbrainz_kinds': 'mixtape'},
        {'enabled': False},
        {'spotify_id': 'other'},
    ):
        assert pc.watches_signature([_watch(**change), _watch(id=2)]) != base
    assert pc.watches_signature([_watch()]) != base


def test_progress_route_keeps_its_answer(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, 'DATABASE_DIR', tmp_path)
    monkeypatch.setattr(routes, '_progress_cache', None)
    calls = []

    def fake_progress(db, scope):
        calls.append(scope)
        return {'watches': [], 'totals': {}}

    monkeypatch.setattr(routes, '_monitor_progress', fake_progress)
    db = SimpleNamespace(list_playlists=lambda scope: [_watch()])
    first = routes._cached_progress(db, None)
    second = routes._cached_progress(db, None)
    assert calls == [None]
    assert first['refreshing'] is False
    assert second['computed_at'] == first['computed_at']
    assert (tmp_path / 'monitor_progress_cache.json').is_file()


def test_refresh_works_a_young_answer_out_again():
    cache, clock, spawn = _cache()
    compute, calls = _counter(1, 2)
    cache.get(None, 'sig', compute)
    clock.now += 1
    got = cache.get(None, 'sig', compute, refresh=True)
    assert got['n'] == 1
    assert got['refreshing'] is True
    assert len(spawn.jobs) == 1
    # Pressed again while it runs: nothing more starts.
    cache.get(None, 'sig', compute, refresh=True)
    assert len(spawn.jobs) == 1
    spawn.run_all()
    got = cache.get(None, 'sig', compute)
    assert got['n'] == 2
    assert got['refreshing'] is False
    assert len(calls) == 2


def test_refresh_without_an_answer_waits_for_the_first():
    cache, _, spawn = _cache()
    got = cache.get(None, 'sig', lambda: {'n': 1}, refresh=True)
    assert got['n'] == 1
    assert got['refreshing'] is False
    assert not spawn.jobs
