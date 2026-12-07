"""Continue playback on another device: the queue in a player's report,
a user's own players and handing playback over
(downtify/auth/activity.py, downtify/web/routes/accounts.py)."""

from __future__ import annotations

from typing import Any

import pytest
from starlette.testclient import TestClient

from downtify.auth.activity import (
    MAX_QUEUE,
    QUEUE_HISTORY,
    NowPlaying,
    clean_queue,
)
from downtify.auth.users import DEFAULT_PASSWORD
from downtify.core import paths as core_paths
from downtify.services import state as app_state
from downtify.services.playback import with_both_ids
from downtify.web import app as web_app

PASSWORD = 'correct horse battery'
ROADS = {'title': 'Roads', 'artist': 'Portishead', 'file': 'a.mp3'}
COMMON = {'user_id': 1, 'username': 'admin', 'client': 'Web'}


def _queue(count: int, index: int = 0) -> dict[str, Any]:
    return {
        'items': [{'file': f'{n}.mp3', 'title': str(n)} for n in range(count)],
        'index': index,
    }


# ── the queue a player reports ──────────────────────────────────────────


def test_clean_queue_keeps_songs_and_the_playing_index():
    queue = clean_queue({
        'items': [
            {'file': 'a.mp3', 'title': 'A', 'junk': 1},
            {'title': 'no file'},
            {'track_id': 't1', 'duration': '200'},
            'nope',
        ],
        'index': 2,
    })
    assert queue == {
        'items': [
            {'file': 'a.mp3', 'title': 'A'},
            {'track_id': 't1', 'duration': 200.0},
        ],
        'index': 1,
    }


def test_clean_queue_without_a_queue_or_with_a_bad_index():
    assert clean_queue(None) is None
    assert clean_queue({'index': 0}) is None
    assert clean_queue({'items': 'a.mp3'}) is None
    assert clean_queue({'items': []}) == {'items': [], 'index': -1}
    assert clean_queue(_queue(3, index=9))['index'] == 0
    assert clean_queue({**_queue(3), 'index': 'x'})['index'] == 0


def test_a_long_queue_is_cut_around_the_playing_song():
    queue = clean_queue(_queue(MAX_QUEUE + 300, index=200))
    assert len(queue['items']) == MAX_QUEUE
    assert queue['index'] == QUEUE_HISTORY
    assert queue['items'][queue['index']]['file'] == '200.mp3'

    near_end = clean_queue(_queue(MAX_QUEUE + 10, index=MAX_QUEUE + 9))
    assert len(near_end['items']) == MAX_QUEUE
    assert near_end['items'][near_end['index']]['file'] == (
        f'{MAX_QUEUE + 9}.mp3'
    )


# ── a user's own players ────────────────────────────────────────────────


def test_a_report_without_a_queue_keeps_the_last_one():
    now = NowPlaying()
    queue = clean_queue(_queue(3, index=1))
    now.report(
        player=':tab', state='playing', track=ROADS, queue=queue, **COMMON
    )
    now.report(player=':tab', state='playing', track=ROADS, **COMMON)
    [session] = now.sessions(1)
    assert session['queue'] == queue

    now.report(
        player=':tab',
        state='playing',
        track=ROADS,
        queue=clean_queue({'items': []}),
        **COMMON,
    )
    assert now.sessions(1)[0]['queue'] is None


def test_sessions_are_the_users_own_latest_first(monkeypatch):
    clock = {'now': 1000.0}
    monkeypatch.setattr(
        'downtify.auth.activity.time.monotonic', lambda: clock['now']
    )
    now = NowPlaying()
    now.report(player=':pc', state='paused', track=ROADS, **COMMON)
    clock['now'] += 5
    now.report(player='dev1:app', state='playing', track=ROADS, **COMMON)
    now.report(
        player=':pc',
        state='playing',
        track=ROADS,
        **{**COMMON, 'user_id': 2, 'username': 'maria'},
    )

    sessions = now.sessions(1)
    assert [s['id'] for s in sessions] == ['dev1:app', ':pc']
    assert [s['player'] for s in sessions] == ['app', 'pc']
    assert sessions[1]['paused'] is True
    assert [s['id'] for s in now.sessions(2)] == [':pc']
    assert now.sessions(3) == []


def test_the_position_moves_on_while_playing(monkeypatch):
    clock = {'now': 1000.0}
    monkeypatch.setattr(
        'downtify.auth.activity.time.monotonic', lambda: clock['now']
    )
    now = NowPlaying()
    song = {**ROADS, 'duration': 60.0}
    now.report(player=':a', state='playing', track=song, position=10, **COMMON)
    now.report(player=':b', state='paused', track=song, position=10, **COMMON)
    clock['now'] += 30
    positions = {s['player']: s['position'] for s in now.sessions(1)}
    assert positions == {'a': 40.0, 'b': 10.0}
    clock['now'] += 30  # past the end of the song: capped at its length
    positions = {s['player']: s['position'] for s in now.sessions(1)}
    assert positions['a'] == 60.0


# ── over HTTP ───────────────────────────────────────────────────────────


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
    monkeypatch.setattr(app_state.state, 'now_playing', NowPlaying())
    return TestClient(web_app.build_app(), base_url='http://testserver')


@pytest.fixture
def sent(monkeypatch) -> list[tuple[int, dict[str, Any]]]:
    messages: list[tuple[int, dict[str, Any]]] = []

    async def send_user(user_id: int, message: dict[str, Any]) -> None:
        messages.append((user_id, message))

    monkeypatch.setattr(app_state.state.connections, 'send_user', send_user)
    return messages


def _sign_in(client, username='admin', password=DEFAULT_PASSWORD):
    response = client.post(
        '/api/auth/login', json={'username': username, 'password': password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _phone(username: str) -> dict[str, str]:
    store = app_state.state.auth
    user = store.users.create(username, PASSWORD)
    _device, token = store.create_device('Pixel 8', user_id=user['id'])
    return {'Authorization': f'Bearer {token}'}


def test_continue_on_another_device(client, sent):
    phone = _phone('maria')
    queue = _queue(3, index=1)
    played = client.post(
        '/api/activity/playback',
        json={
            'player': 'app',
            'state': 'playing',
            'track': queue['items'][1],
            'position': 42,
            'queue': queue,
        },
        headers=phone,
    )
    assert played.status_code == 200

    # The same account in a browser sees the phone, with its queue.
    browser = TestClient(client.app, base_url='http://testserver')
    _sign_in(browser, 'maria', PASSWORD)
    [session] = browser.get(
        '/api/playback/sessions', params={'player': 'tab'}
    ).json()
    assert session['client'] == 'Pixel 8'
    assert session['player'] == 'app'
    assert session['current'] is False
    assert session['position'] >= 42
    assert session['queue'] == {
        'items': [{'file': f'{n}.mp3', 'title': str(n)} for n in range(3)],
        'index': 1,
    }
    # The phone asking sees itself as the current player.
    [mine] = client.get(
        '/api/playback/sessions', params={'player': 'app'}, headers=phone
    ).json()
    assert mine['current'] is True

    sent.clear()  # the report's playback_state frame
    moved = browser.post('/api/playback/transfer', json={'id': session['id']})
    assert moved.status_code == 200
    [(user_id, message)] = sent
    assert user_id == browser.get('/api/me').json()['user']['id']
    assert message['type'] == 'playback_transferred'
    assert message['player'] == 'app'
    assert message['to'].startswith('Web')


def test_other_accounts_players_stay_out_of_reach(client, sent):
    phone = _phone('maria')
    client.post(
        '/api/activity/playback',
        json={'player': 'app', 'state': 'playing', 'track': ROADS},
        headers=phone,
    )
    sent.clear()  # the report's playback_state frame
    _sign_in(client)  # the admin: still not maria's players
    assert client.get('/api/playback/sessions').json() == []
    [session] = client.get('/api/playback/sessions', headers=phone).json()
    refused = client.post('/api/playback/transfer', json={'id': session['id']})
    assert refused.status_code == 404
    assert client.post('/api/playback/transfer', json={}).status_code == 404
    assert sent == []


def test_the_playback_endpoints_need_a_sign_in(client):
    assert client.get('/api/playback/sessions').status_code == 401
    assert client.post('/api/playback/transfer', json={}).status_code == 401


# ── songs carry both ids ────────────────────────────────────────────────


class _Sync:
    @staticmethod
    def ids_for_paths(paths):
        return {p: f'id-{p}' for p in paths if p != 'gone.mp3'}

    @staticmethod
    def rows_for(ids):
        return {i: {'file': f'{i}.mp3'} for i in ids if i != 'gone'}


def test_songs_get_both_their_file_and_their_track_id():
    now = NowPlaying()
    queue = clean_queue({
        'items': [
            {'file': 'a.mp3'},
            {'track_id': 't1'},
            {'file': 'gone.mp3'},
            {'track_id': 'gone'},
        ],
        'index': 1,
    })
    now.report(
        player='dev:app',
        state='playing',
        track={'track_id': 't1'},
        queue=queue,
        **COMMON,
    )
    [session] = with_both_ids(now.sessions(1), _Sync())
    assert session['track'] == {'track_id': 't1', 'file': 't1.mp3'}
    assert session['queue']['items'] == [
        {'file': 'a.mp3', 'track_id': 'id-a.mp3'},
        {'track_id': 't1', 'file': 't1.mp3'},
        {'file': 'gone.mp3'},
        {'track_id': 'gone'},
    ]
    # What the player reported is kept as it was.
    assert now.sessions(1)[0]['track'] == {'track_id': 't1'}
    assert with_both_ids([], None) == []
