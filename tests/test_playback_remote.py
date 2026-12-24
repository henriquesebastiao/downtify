"""Remote control: driving one of your own players from another device
and the state each report broadcasts
(downtify/web/routes/accounts.py, downtify/auth/activity.py)."""

from __future__ import annotations

from typing import Any

import pytest
from starlette.testclient import TestClient

from downtify.auth.activity import NowPlaying
from downtify.auth.users import DEFAULT_PASSWORD
from downtify.core import paths as core_paths
from downtify.services import state as app_state
from downtify.services.playback import queue_with_both_ids
from downtify.web import app as web_app

PASSWORD = 'correct horse battery'
ROADS = {'title': 'Roads', 'artist': 'Portishead', 'file': 'a.mp3'}
COMMON = {'user_id': 1, 'username': 'admin', 'client': 'Web'}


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
    monkeypatch.setattr(app_state.state, 'library_sync', None)
    return TestClient(web_app.build_app(), base_url='http://testserver')


@pytest.fixture
def sent(monkeypatch) -> list[tuple[int, dict[str, Any]]]:
    messages: list[tuple[int, dict[str, Any]]] = []

    async def send_user(user_id: int, message: dict[str, Any]) -> None:
        messages.append((user_id, message))

    monkeypatch.setattr(app_state.state.connections, 'send_user', send_user)
    return messages


def _phone(username: str) -> dict[str, str]:
    store = app_state.state.auth
    user = store.users.create(username, PASSWORD)
    _device, token = store.create_device('Pixel 8', user_id=user['id'])
    return {'Authorization': f'Bearer {token}'}


def _browser(client, username='admin', password=DEFAULT_PASSWORD):
    browser = TestClient(client.app, base_url='http://testserver')
    response = browser.post(
        '/api/auth/login', json={'username': username, 'password': password}
    )
    assert response.status_code == 200, response.text
    return browser


def _play(client, headers=None, **extra):
    body = {'player': 'app', 'state': 'playing', 'track': ROADS, **extra}
    response = client.post(
        '/api/activity/playback', json=body, headers=headers
    )
    assert response.status_code == 200, response.text


def _session_id(client, headers=None) -> str:
    [session] = client.get('/api/playback/sessions', headers=headers).json()
    return session['id']


# ── NowPlaying.session ──────────────────────────────────────────────────


def test_one_session_or_none():
    now = NowPlaying()
    now.report(player='dev:app', state='playing', track=ROADS, **COMMON)
    session = now.session(1, 'dev:app')
    assert session['id'] == 'dev:app'
    assert session['player'] == 'app'
    assert session['track'] == ROADS
    assert now.session(2, 'dev:app') is None
    assert now.session(1, 'dev:other') is None


# ── the command ─────────────────────────────────────────────────────────


def test_a_command_reaches_the_users_sockets(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    sent.clear()
    browser = _browser(client, 'maria', PASSWORD)
    session_id = _session_id(browser)

    pause = browser.post(
        '/api/playback/command', json={'id': session_id, 'action': 'pause'}
    )
    assert pause.status_code == 200
    assert pause.json() == {'ok': True}
    [(user_id, message)] = sent
    assert user_id == browser.get('/api/me').json()['user']['id']
    assert message['type'] == 'playback_command'
    assert message['id'] == session_id
    assert message['player'] == 'app'
    assert message['action'] == 'pause'
    assert message['from'].startswith('Web')
    assert 'position' not in message
    assert 'queue' not in message

    sent.clear()
    browser.post(
        '/api/playback/command',
        json={'id': session_id, 'action': 'seek', 'position': 12.5},
    )
    assert sent[0][1]['action'] == 'seek'
    assert sent[0][1]['position'] == 12.5
    for action in ('play', 'next', 'previous'):
        assert (
            browser.post(
                '/api/playback/command',
                json={'id': session_id, 'action': action},
            ).status_code
            == 200
        )


def test_a_paired_app_may_send_commands(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    response = client.post(
        '/api/playback/command',
        json={'id': session_id, 'action': 'next'},
        headers=phone,
    )
    assert response.status_code == 200
    assert sent[-1][1]['from'] == 'Pixel 8'


def test_other_accounts_players_cannot_be_commanded(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    sent.clear()
    admin = _browser(client)
    for body in (
        {'id': session_id, 'action': 'pause'},
        {'id': 'nope', 'action': 'pause'},
        {'action': 'pause'},
    ):
        response = admin.post('/api/playback/command', json=body)
        assert response.status_code == 404
    assert sent == []


def test_bad_commands_are_refused(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    sent.clear()

    def command(**body):
        return client.post(
            '/api/playback/command',
            json={'id': session_id, **body},
            headers=phone,
        )

    assert command(action='explode').status_code == 400
    assert command().status_code == 400
    assert command(action='seek').status_code == 400
    assert command(action='seek', position=-1).status_code == 400
    assert command(action='seek', position='soon').status_code == 400
    assert command(action='load').status_code == 400
    assert command(action='load', queue={'items': []}).status_code == 400
    assert (
        command(
            action='load', queue={'items': [{'title': 'no file'}]}
        ).status_code
        == 400
    )
    bad_position = command(
        action='load', queue={'items': [ROADS], 'index': 0}, position='x'
    )
    assert bad_position.status_code == 400
    assert sent == []


def test_load_sends_the_cleaned_queue(client, sent, monkeypatch):
    class Sync:
        @staticmethod
        def ids_for_paths(paths):
            return {p: f'id-{p}' for p in paths}

        @staticmethod
        def rows_for(ids):
            return {i: {'file': f'{i}.mp3'} for i in ids}

    monkeypatch.setattr(app_state.state, 'library_sync', Sync())
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    sent.clear()

    response = client.post(
        '/api/playback/command',
        json={
            'id': session_id,
            'action': 'load',
            'position': 30,
            'queue': {
                'items': [
                    {'title': 'no file'},
                    {'file': 'a.mp3', 'title': 'A', 'junk': 1},
                    {'track_id': 't1'},
                ],
                'index': 2,
            },
        },
        headers=phone,
    )
    assert response.status_code == 200
    [(_user, message)] = sent
    assert message['action'] == 'load'
    assert message['position'] == 30
    assert message['queue'] == {
        'items': [
            {'file': 'a.mp3', 'title': 'A', 'track_id': 'id-a.mp3'},
            {'track_id': 't1', 'file': 't1.mp3'},
        ],
        'index': 1,
    }

    sent.clear()
    client.post(
        '/api/playback/command',
        json={
            'id': session_id,
            'action': 'load',
            'queue': {'items': [ROADS], 'index': 0},
        },
        headers=phone,
    )
    assert sent[0][1]['position'] == 0


def test_a_queue_gets_both_ids_in_place():
    class Sync:
        @staticmethod
        def ids_for_paths(paths):
            return {p: 'tid' for p in paths}

        @staticmethod
        def rows_for(ids):
            return {}

    queue = {'items': [{'file': 'a.mp3'}], 'index': 0}
    assert queue_with_both_ids(queue, Sync())['items'] == [
        {'file': 'a.mp3', 'track_id': 'tid'}
    ]


def test_the_command_needs_a_sign_in(client):
    response = client.post('/api/playback/command', json={})
    assert response.status_code == 401


# ── the state each report broadcasts ────────────────────────────────────


def test_a_report_broadcasts_the_players_state(client, sent):
    phone = _phone('maria')
    _play(
        client,
        phone,
        position=10,
        queue={'items': [ROADS], 'index': 0},
    )
    [(_user, message)] = sent
    assert message['type'] == 'playback_state'
    session = message['session']
    assert 'queue' not in session
    assert 'current' not in session
    assert session['player'] == 'app'
    assert session['client'] == 'Pixel 8'
    assert session['track'] == ROADS
    assert session['paused'] is False
    assert session['position'] >= 10
    assert session['id'] == _session_id(client, phone)

    sent.clear()
    client.post(
        '/api/activity/playback',
        json={'player': 'app', 'state': 'paused', 'track': ROADS},
        headers=phone,
    )
    assert sent[0][1]['session']['paused'] is True


def test_stopping_broadcasts_stopped(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    sent.clear()
    client.post(
        '/api/activity/playback',
        json={'player': 'app', 'state': 'stopped', 'track': {}},
        headers=phone,
    )
    [(_user, message)] = sent
    assert message == {
        'type': 'playback_state',
        'id': session_id,
        'stopped': True,
    }


# ── the volume ──────────────────────────────────────────────────────────


def test_a_volume_order_reaches_the_player(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    sent.clear()

    for level in (0, 0.4, 1):
        response = client.post(
            '/api/playback/command',
            json={'id': session_id, 'action': 'volume', 'level': level},
            headers=phone,
        )
        assert response.status_code == 200
    assert [m['level'] for _user, m in sent] == [0.0, 0.4, 1.0]
    message = sent[1][1]
    assert message['type'] == 'playback_command'
    assert message['action'] == 'volume'
    assert message['id'] == session_id
    assert message['player'] == 'app'
    assert 'position' not in message
    assert 'queue' not in message


def test_a_volume_order_needs_a_level_in_range(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    sent.clear()
    for body in (
        {},
        {'level': -0.1},
        {'level': 1.1},
        {'level': 'loud'},
        {'level': True},
        {'level': None},
    ):
        response = client.post(
            '/api/playback/command',
            json={'id': session_id, 'action': 'volume', **body},
            headers=phone,
        )
        assert response.status_code == 400, body
    assert sent == []


def test_other_accounts_players_keep_their_volume(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    session_id = _session_id(client, phone)
    sent.clear()
    admin = _browser(client)
    for target in (session_id, 'nope'):
        response = admin.post(
            '/api/playback/command',
            json={'id': target, 'action': 'volume', 'level': 0.2},
        )
        assert response.status_code == 404
    assert sent == []


def test_a_device_playing_nothing_takes_a_volume_order(client, sent):
    phone = _phone('maria')
    user_id = app_state.state.auth.users.by_username('maria')['id']
    presence = app_state.state.sync_groups.presence
    presence.announce(user_id, 'tab-idle', 'dev-1', volume=0.5)
    [idle] = presence.devices(user_id)
    assert idle['volume'] == 0.5
    sent.clear()

    response = client.post(
        '/api/playback/command',
        json={'id': idle['id'], 'action': 'volume', 'level': 0.1},
        headers=phone,
    )
    assert response.status_code == 200
    [(to, message)] = sent
    assert to == user_id
    assert message['player'] == 'tab-idle'
    assert message['level'] == 0.1
    # Only the volume reaches a device that has no session.
    again = client.post(
        '/api/playback/command',
        json={'id': idle['id'], 'action': 'pause'},
        headers=phone,
    )
    assert again.status_code == 404


def test_the_volume_shows_in_the_sessions(client, sent):
    phone = _phone('maria')
    _play(client, phone)
    [session] = client.get('/api/playback/sessions', headers=phone).json()
    # An older client says nothing: no field.
    assert 'volume' not in session

    _play(client, phone, volume=0.01234)
    [session] = client.get('/api/playback/sessions', headers=phone).json()
    assert session['volume'] == 0.0123
    states = [m for _u, m in sent if m.get('type') == 'playback_state']
    assert states[-1]['session']['volume'] == 0.0123

    # A report without it keeps the last one; a bad one is ignored.
    _play(client, phone)
    _play(client, phone, volume='loud')
    [session] = client.get('/api/playback/sessions', headers=phone).json()
    assert session['volume'] == 0.0123

    _play(client, phone, volume=7)
    [session] = client.get('/api/playback/sessions', headers=phone).json()
    assert session['volume'] == 1.0


def test_a_volume_report_is_cleaned():
    now = NowPlaying()
    now.report(
        player='dev:app', state='playing', track=ROADS, volume=0.5, **COMMON
    )
    assert now.session(1, 'dev:app')['volume'] == 0.5
    now.report(player='dev:app', state='paused', track=ROADS, **COMMON)
    assert now.session(1, 'dev:app')['volume'] == 0.5
