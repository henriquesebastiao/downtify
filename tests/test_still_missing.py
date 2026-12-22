"""The Queue's "Still missing" list (``GET /api/queue/missing``): every
song that failed and hasn't come in since - the watches' failing songs
and the saved failed queue jobs - kept across reloads and restarts."""

from __future__ import annotations

import asyncio

import pytest
from starlette.requests import Request

from downtify.auth.core import RULES, USER, Principal
from downtify.downloads.queue import PendingDownload, PendingDownloads
from downtify.downloads.still_missing import still_missing
from downtify.monitor.core import PlaylistMonitorDB
from downtify.monitor.watch_history import OUTCOME_DOWNLOADED
from downtify.services import state as app_state
from downtify.web.routes import queue as queue_routes

ADMIN_ID, BOB_ID, EVE_ID = 1, 2, 3


def _request(user_id: int, role: str = 'user') -> Request:
    principal = Principal('session', 'user', '', user_id, f'u{user_id}', role)
    return Request({
        'type': 'http',
        'method': 'GET',
        'headers': [],
        'state': {'principal': principal},
    })


ADMIN = _request(ADMIN_ID, 'admin')
BOB = _request(BOB_ID)
EVE = _request(EVE_ID)


def _song(song_id: str, name: str = '', artists=('Artist',)) -> dict:
    return {
        'song_id': song_id,
        'name': name or song_id.title(),
        'artists': list(artists),
        'url': f'https://open.spotify.com/track/{song_id}',
    }


@pytest.fixture
def stores(monkeypatch, tmp_path):
    monitor = PlaylistMonitorDB(tmp_path / 'monitor.db')
    queue = PendingDownloads(tmp_path / 'library.db')
    monkeypatch.setattr(app_state.state, 'monitor_db', monitor)
    monkeypatch.setattr(app_state.state, 'pending_downloads', queue)
    monkeypatch.setattr(app_state.state, 'download_jobs', {})
    return monitor, queue


def _missing(request) -> dict:
    return asyncio.run(queue_routes.queue_still_missing(request))


def test_a_watch_failure_is_listed_with_its_watch(stores):
    monitor, _ = stores
    mix = monitor.add_playlist(
        'mix', 'Weekly Mix', 'https://x/mix', user_id=BOB_ID
    )
    monitor.history.record_failure(mix.id, _song('aaa'), 'No audio match')
    monitor.history.record_failure(mix.id, _song('aaa'), 'Still no match')

    found = _missing(BOB)

    assert found['total'] == 1
    song = found['songs'][0]
    assert song['song_id'] == 'aaa'
    assert song['name'] == 'Aaa'
    assert song['artists'] == 'Artist'
    assert song['error'] == 'Still no match'
    assert song['attempts'] == 2
    assert song['first_failed_at'] <= song['last_failed_at']
    assert song['watches'] == [
        {'id': mix.id, 'name': 'Weekly Mix', 'kind': mix.kind}
    ]
    assert song['song'] is None
    assert song['retrying'] is False


def test_a_failed_queue_job_survives_and_carries_its_song(stores):
    _, queue = stores
    row = PendingDownload('bbb', _song('bbb'), {}, [BOB_ID])
    queue.save_failed(row, 'Error: yt-dlp broke')

    song = _missing(BOB)['songs'][0]

    assert song['song_id'] == 'bbb'
    assert song['error'] == 'Error: yt-dlp broke'
    assert song['watches'] == []
    assert song['song']['song_id'] == 'bbb'
    assert song['last_failed_at']


def test_a_song_failing_in_two_places_shows_once(stores):
    monitor, queue = stores
    mix = monitor.add_playlist(
        'mix', 'Weekly Mix', 'https://x/mix', user_id=BOB_ID
    )
    daily = monitor.add_playlist(
        'day', 'Daily', 'https://x/day', user_id=BOB_ID
    )
    monitor.history.record_failure(mix.id, _song('ccc'), 'one')
    monitor.history.record_failure(daily.id, _song('ccc'), 'two')
    queue.save_failed(PendingDownload('ccc', _song('ccc'), {}, [BOB_ID]), 'x')

    songs = _missing(BOB)['songs']

    assert [s['song_id'] for s in songs] == ['ccc']
    assert {w['id'] for w in songs[0]['watches']} == {mix.id, daily.id}
    assert songs[0]['attempts'] == 3
    assert songs[0]['song'] is not None


def test_a_song_downloaded_since_leaves_the_list(stores):
    monitor, queue = stores
    mix = monitor.add_playlist(
        'mix', 'Weekly Mix', 'https://x/mix', user_id=BOB_ID
    )
    monitor.history.record_failure(mix.id, _song('ddd'), 'failed')
    queue.save_failed(PendingDownload('eee', _song('eee'), {}, [BOB_ID]), 'x')
    assert _missing(BOB)['total'] == 2

    # The watch got it from a fallback source; another watch got the
    # queue's song: neither is missing now.
    monitor.mark_track_downloaded(
        mix.id, 'ddd', 'Mix/D.mp3', outcome=OUTCOME_DOWNLOADED
    )
    monitor.mark_track_downloaded(
        mix.id, 'eee', 'Mix/E.mp3', outcome=OUTCOME_DOWNLOADED
    )

    assert _missing(BOB) == {'songs': [], 'total': 0, 'removed': 0}


def test_a_user_sees_only_their_own_and_an_admin_everything(stores):
    monitor, queue = stores
    bob = monitor.add_playlist('b', 'Bob Mix', 'https://x/b', user_id=BOB_ID)
    eve = monitor.add_playlist('e', 'Eve Mix', 'https://x/e', user_id=EVE_ID)
    monitor.history.record_failure(bob.id, _song('bob1'), 'x')
    monitor.history.record_failure(eve.id, _song('eve1'), 'x')
    queue.save_failed(
        PendingDownload('eve2', _song('eve2'), {}, [EVE_ID]), 'x'
    )

    assert {s['song_id'] for s in _missing(BOB)['songs']} == {'bob1'}
    assert {s['song_id'] for s in _missing(EVE)['songs']} == {'eve1', 'eve2'}
    assert {s['song_id'] for s in _missing(ADMIN)['songs']} == {
        'bob1',
        'eve1',
        'eve2',
    }


def test_a_queue_job_downloading_again_is_marked_retrying(stores, monkeypatch):
    _, queue = stores
    queue.save_failed(PendingDownload('fff', _song('fff'), {}, [BOB_ID]), 'x')
    monkeypatch.setattr(
        app_state.state, 'download_jobs', {'fff': {'status': 'downloading'}}
    )

    assert _missing(BOB)['songs'][0]['retrying'] is True


def test_works_without_a_monitor(stores, monkeypatch):
    _, queue = stores
    monkeypatch.setattr(app_state.state, 'monitor_db', None)
    queue.save_failed(PendingDownload('ggg', _song('ggg'), {}, [BOB_ID]), 'x')

    assert [s['song_id'] for s in _missing(BOB)['songs']] == ['ggg']


def test_latest_failure_first():
    songs = still_missing(
        [
            {
                'playlist_id': 1,
                'track_id': 'old',
                'first_failed_at': '2026-01-01T00:00:00+00:00',
                'last_failed_at': '2026-01-01T00:00:00+00:00',
            },
            {
                'playlist_id': 1,
                'track_id': 'new',
                'first_failed_at': '2026-02-01T00:00:00+00:00',
                'last_failed_at': '2026-02-01T00:00:00+00:00',
            },
            # A watch the asker can't see is left out.
            {'playlist_id': 9, 'track_id': 'hidden'},
        ],
        {1: {'id': 1, 'name': 'Mix', 'kind': 'playlist'}},
        [],
    )

    assert [s['song_id'] for s in songs] == ['new', 'old']


def test_a_signed_in_user_may_read_the_list():
    for methods, pattern, scope in RULES:
        if 'GET' in methods and pattern.match('/api/queue/missing'):
            assert scope == USER
            return
    pytest.fail('GET /api/queue/missing has no rule')


# -- taking songs off the list ------------------------------------------


def _remove(request, *song_ids: str) -> int:
    return asyncio.run(
        queue_routes.remove_still_missing(request, list(song_ids))
    )['removed']


def _ids(request) -> list[str]:
    return sorted(s['song_id'] for s in _missing(request)['songs'])


def test_a_removed_watch_song_stays_off_but_goes_on_being_tried(stores):
    monitor, _ = stores
    mix = monitor.add_playlist('mix', 'Mix', 'https://x/m', user_id=BOB_ID)
    monitor.history.record_failure(mix.id, _song('aaa'), 'No audio match')
    monitor.history.record_failure(mix.id, _song('bbb'), 'No audio match')

    assert _remove(BOB, 'aaa') == 1
    assert _ids(BOB) == ['bbb']
    assert _missing(BOB)['removed'] == 1

    # The next check fails on it again: not listed again, and it still
    # counts as failing, so it is tried as seldom as before.
    monitor.history.record_failure(mix.id, _song('aaa'), 'No audio match')
    assert _ids(BOB) == ['bbb']
    failing = {r['track_id']: r for r in monitor.history.failures(mix.id)}
    assert failing['aaa']['attempts'] == 2

    # It turned up: nothing is left of it.
    monitor.mark_track_downloaded(
        mix.id, 'aaa', 'Mix/A.mp3', outcome=OUTCOME_DOWNLOADED
    )
    assert _missing(BOB)['removed'] == 0


def test_removed_watch_songs_can_be_brought_back(stores):
    monitor, _ = stores
    mix = monitor.add_playlist('mix', 'Mix', 'https://x/m', user_id=BOB_ID)
    eve = monitor.add_playlist('eve', 'Eve', 'https://x/e', user_id=EVE_ID)
    for watch, name in ((mix, 'aaa'), (mix, 'bbb'), (eve, 'eee')):
        monitor.history.record_failure(watch.id, _song(name), 'x')
    _remove(BOB, 'aaa', 'bbb')
    _remove(EVE, 'eee')

    back = asyncio.run(queue_routes.restore_still_missing(BOB))

    assert back == {'restored': 2}
    assert _ids(BOB) == ['aaa', 'bbb']
    assert _ids(EVE) == []


def test_removing_a_failed_queue_job_forgets_it(stores):
    _, queue = stores
    jobs = app_state.state.download_jobs
    for name in ('bbb', 'ccc'):
        row = PendingDownload(name, _song(name), {}, [BOB_ID])
        queue.save_failed(row, 'broke')
    jobs['bbb'] = {'status': 'error', 'user_ids': {BOB_ID}}
    jobs['ccc'] = {'status': 'queued', 'user_ids': {BOB_ID}}

    assert _remove(BOB, 'bbb', 'ccc') == 2

    assert _ids(BOB) == []
    assert _missing(BOB)['removed'] == 0
    # A retry that is already waiting goes on.
    assert list(jobs) == ['ccc']


def test_nobody_removes_the_songs_of_others(stores):
    monitor, queue = stores
    mix = monitor.add_playlist('mix', 'Mix', 'https://x/m', user_id=BOB_ID)
    monitor.history.record_failure(mix.id, _song('aaa'), 'x')
    queue.save_failed(PendingDownload('bbb', _song('bbb'), {}, [BOB_ID]), 'x')

    assert _remove(EVE, 'aaa', 'bbb') == 0
    assert _ids(BOB) == ['aaa', 'bbb']
    assert _remove(ADMIN, 'aaa', 'bbb') == 2
    assert _ids(BOB) == []


def test_a_database_from_before_the_removals_is_upgraded(tmp_path):
    path = tmp_path / 'monitor.db'
    monitor = PlaylistMonitorDB(path)
    mix = monitor.add_playlist('mix', 'Mix', 'https://x/m', user_id=BOB_ID)
    monitor.history.record_failure(mix.id, _song('aaa'), 'x')
    with monitor.history._connect() as conn:
        conn.execute('ALTER TABLE watch_failures DROP COLUMN dismissed_at')

    history = PlaylistMonitorDB(path).history

    [row] = history.all_failures()
    assert (row['track_id'], row['dismissed_at']) == ('aaa', '')
    assert history.dismiss_failures([mix.id], ['aaa']) == 1


@pytest.mark.parametrize(
    ('method', 'path'),
    [
        ('DELETE', '/api/queue/missing'),
        ('POST', '/api/queue/missing/restore'),
    ],
)
def test_every_user_may_change_their_own_list(method, path):
    scope = next(
        scope
        for methods, pattern, scope in RULES
        if method in methods and pattern.match(path)
    )
    assert scope == USER


def test_removing_and_bringing_back_on_either_database(backend_db):
    monitor = PlaylistMonitorDB(backend_db)
    mix = monitor.add_playlist('mix', 'Mix', 'https://x/m', user_id=0)
    for name in ('aaa', 'bbb'):
        monitor.history.record_failure(mix.id, _song(name), 'x')

    def removed() -> set[str]:
        return {
            row['track_id']
            for row in monitor.history.all_failures([mix.id])
            if row['dismissed_at']
        }

    assert monitor.history.dismiss_failures([mix.id], ['aaa', 'zzz']) == 1
    assert removed() == {'aaa'}
    assert monitor.history.restore_failures([mix.id]) == 1
    assert removed() == set()
