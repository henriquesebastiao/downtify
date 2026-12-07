"""Playing in sync: groups of a user's own players and what travels over
the WebSocket (downtify/player/sync.py, downtify/services/playback_sync.py,
downtify/web/routes/accounts.py)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any

import pytest
from starlette.testclient import TestClient

from downtify.auth.activity import NOW_PLAYING_TIMEOUT, NowPlaying
from downtify.auth.core import CLIENT, RULES
from downtify.core import paths as core_paths
from downtify.player import presence as presence_module
from downtify.player import sync as sync_module
from downtify.player.sync import SyncGroups
from downtify.services import activity as activity_service
from downtify.services import device_names, playback_sync
from downtify.services import state as app_state
from downtify.services.playback_sync import clean_sync_state, server_ms
from downtify.web import app as web_app

PASSWORD = 'correct horse battery'
ROADS = {'title': 'Roads', 'artist': 'Portishead', 'file': 'a.mp3'}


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
    monkeypatch.setattr(app_state.state, 'sync_groups', SyncGroups())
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


def _play(client, headers, player, state='playing'):
    response = client.post(
        '/api/activity/playback',
        json={'player': player, 'state': state, 'track': ROADS},
        headers=headers,
    )
    assert response.status_code == 200, response.text


def _ids(client, headers) -> dict[str, str]:
    sessions = client.get('/api/playback/sessions', headers=headers).json()
    return {s['player']: s['id'] for s in sessions}


def _start(client, headers, leader, members):
    return client.post(
        '/api/playback/sync',
        json={'leader': leader, 'members': members},
        headers=headers,
    )


@pytest.fixture
def maria(client):
    headers = _phone('maria')
    for player in ('kitchen', 'lounge', 'bedroom'):
        _play(client, headers, player)
    return headers, _ids(client, headers)


# -- the group -----------------------------------------------------------


def test_a_group_is_made_and_announced(client, sent, maria):
    headers, ids = maria
    sent.clear()
    response = _start(
        client, headers, ids['kitchen'], [ids['lounge'], ids['kitchen']]
    )
    assert response.status_code == 200, response.text
    group = response.json()
    assert group['leader'] == {
        'id': ids['kitchen'],
        'player': 'kitchen',
        'output': True,
    }
    assert [m['player'] for m in group['members']] == ['kitchen', 'lounge']
    assert group['id']
    [(_user, frame)] = sent
    assert frame == {'type': 'playback_sync', 'group': group}
    assert client.get('/api/playback/sync', headers=headers).json() == group


def test_no_group_is_null(client, maria):
    headers, _ids_ = maria
    response = client.get('/api/playback/sync', headers=headers)
    assert response.status_code == 200
    assert response.json() is None


def test_another_accounts_ids_are_404(client, sent, maria):
    headers, ids = maria
    other = _phone('paul')
    _play(client, other, 'car')
    foreign = _ids(client, other)['car']
    sent.clear()
    assert (
        _start(client, headers, ids['kitchen'], [foreign]).status_code == 404
    )
    assert (
        _start(client, headers, foreign, [ids['kitchen']]).status_code == 404
    )
    assert _start(client, headers, 'nope', [ids['kitchen']]).status_code == 404
    assert sent == []
    assert client.get('/api/playback/sync', headers=headers).json() is None


def test_fewer_than_two_devices_is_400(client, sent, maria):
    headers, ids = maria
    sent.clear()
    for members in ([], [ids['kitchen']], 'lounge', None):
        response = _start(client, headers, ids['kitchen'], members)
        assert response.status_code == 400
    assert sent == []


def test_a_new_group_replaces_the_old_one(client, sent, maria):
    headers, ids = maria
    first = _start(client, headers, ids['kitchen'], [ids['lounge']]).json()
    second = _start(client, headers, ids['lounge'], [ids['bedroom']]).json()
    assert second['id'] != first['id']
    assert client.get('/api/playback/sync', headers=headers).json() == second


def test_a_member_leaves(client, sent, maria):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    sent.clear()
    response = client.post(
        '/api/playback/sync/leave',
        json={'id': ids['bedroom']},
        headers=headers,
    )
    group = response.json()
    assert [m['player'] for m in group['members']] == ['kitchen', 'lounge']
    assert sent[-1][1] == {'type': 'playback_sync', 'group': group}


def test_the_last_follower_leaving_ends_the_group(client, sent, maria):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    sent.clear()
    response = client.post(
        '/api/playback/sync/leave', json={'id': ids['lounge']}, headers=headers
    )
    assert response.json() is None
    assert sent[-1][1] == {'type': 'playback_sync', 'group': None}
    assert client.get('/api/playback/sync', headers=headers).json() is None


def test_the_leader_leaving_hands_the_group_over(client, sent, maria):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    sent.clear()
    response = client.post(
        '/api/playback/sync/leave',
        json={'id': ids['kitchen']},
        headers=headers,
    )
    group = response.json()
    assert group['leader']['player'] == 'lounge'
    assert [m['player'] for m in group['members']] == ['lounge', 'bedroom']
    frame = sent[-1][1]
    assert frame['group'] == group
    assert frame['handover']['from'] == ids['kitchen']
    assert frame['handover']['state'] is None
    assert client.get('/api/playback/sync', headers=headers).json() == group


def test_the_leader_leaving_a_pair_ends_the_group(client, sent, maria):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    sent.clear()
    response = client.post(
        '/api/playback/sync/leave',
        json={'id': ids['kitchen']},
        headers=headers,
    )
    assert response.json() is None
    assert sent[-1][1] == {'type': 'playback_sync', 'group': None}


def test_delete_ends_the_group(client, sent, maria):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    sent.clear()
    assert client.delete('/api/playback/sync', headers=headers).json() == {
        'ok': True
    }
    assert sent[-1][1] == {'type': 'playback_sync', 'group': None}
    assert client.get('/api/playback/sync', headers=headers).json() is None


def _silence(monkeypatch, seconds: float) -> None:
    real = sync_module._clock
    monkeypatch.setattr(sync_module, '_clock', lambda: real() + seconds)


def _group(client, headers):
    return client.get('/api/playback/sync', headers=headers).json()


def test_the_leader_stopping_hands_over_after_the_grace(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    sent.clear()
    _play(client, headers, 'kitchen', state='stopped')
    # Not at once: a song changing is a stop and a new report.
    assert [m for _u, m in sent if m['type'] == 'playback_sync'] == []
    assert _group(client, headers)['leader']['player'] == 'kitchen'
    _silence(monkeypatch, sync_module.LEADER_GRACE + 1)
    group = _group(client, headers)
    [frame] = [m for _u, m in sent if m['type'] == 'playback_sync']
    assert frame['group'] == group
    assert group['leader']['player'] == 'lounge'
    assert [m['player'] for m in group['members']] == ['lounge', 'bedroom']
    assert frame['handover']['from'] == ids['kitchen']
    assert frame['handover']['queue'] is None


def test_a_leader_reporting_again_in_time_keeps_the_group(
    client, sent, maria, monkeypatch
):
    # The song changing: a stop, then the next song's first report.
    headers, ids = maria
    group = _start(
        client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']]
    ).json()
    sent.clear()
    _play(client, headers, 'kitchen', state='stopped')
    _silence(monkeypatch, 2)
    _play(client, headers, 'kitchen')
    _silence(monkeypatch, 60)
    assert _group(client, headers) == group
    assert [m for _u, m in sent if m['type'] == 'playback_sync'] == []
    # A later stop gets its own grace period.
    _play(client, headers, 'kitchen', state='stopped')
    assert _group(client, headers)['leader']['player'] == 'kitchen'


def test_the_leader_stopping_a_pair_ends_the_group_after_the_grace(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    _play(client, headers, 'kitchen', state='stopped')
    assert _group(client, headers) is not None
    sent.clear()
    _silence(monkeypatch, sync_module.LEADER_GRACE + 1)
    assert _group(client, headers) is None
    assert sent[-1][1] == {'type': 'playback_sync', 'group': None}


def test_a_follower_stopping_stays_in_the_group(
    client, sent, maria, monkeypatch
):
    # The end of a song empties a follower's player: it reports stopped.
    headers, ids = maria
    group = _start(
        client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']]
    ).json()
    sent.clear()
    _play(client, headers, 'lounge', state='stopped')
    _play(client, headers, 'kitchen')
    assert _group(client, headers) == group
    _silence(monkeypatch, 30)
    _play(client, headers, 'kitchen')
    assert _group(client, headers) == group
    assert [m for _u, m in sent if m['type'] == 'playback_sync'] == []
    # It may come back with a report of its own.
    _play(client, headers, 'lounge')
    assert _group(client, headers) == group


def test_a_follower_gone_for_good_leaves_when_it_expires(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    _play(client, headers, 'bedroom', state='stopped')
    assert len(_group(client, headers)['members']) == 3
    _silence(monkeypatch, NOW_PLAYING_TIMEOUT + 1)
    sent.clear()
    _play(client, headers, 'kitchen')
    group = _group(client, headers)
    assert [m['player'] for m in group['members']] == ['kitchen', 'lounge']
    assert sent[-1][1] == {'type': 'playback_sync', 'group': group}
    # Below two members the group ends.
    _play(client, headers, 'lounge', state='stopped')
    _silence(monkeypatch, 2 * NOW_PLAYING_TIMEOUT + 2)
    _play(client, headers, 'kitchen')
    assert _group(client, headers) is None


def test_the_handover_carries_the_queue_and_last_state(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    queue = {
        'items': [ROADS, {'title': 'Glory Box', 'file': 'b.mp3'}],
        'index': 0,
    }
    client.post(
        '/api/activity/playback',
        json={
            'player': 'kitchen',
            'state': 'playing',
            'track': ROADS,
            'queue': queue,
        },
        headers=headers,
    )
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    state = {
        'type': 'sync_state',
        'group': 'g',
        'track': ROADS,
        'position': 3.0,
        'at': 5.0,
        'playing': True,
    }
    user = client.get('/api/me', headers=headers).json()['user']['id']
    group = app_state.state.sync_groups.get(user, app_state.state.now_playing)
    app_state.state.sync_groups.note_state(user, group['id'], state)
    sent.clear()
    _play(client, headers, 'kitchen', state='stopped')
    _silence(monkeypatch, sync_module.LEADER_GRACE + 1)
    _group(client, headers)
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert [i['file'] for i in frame['handover']['queue']['items']] == [
        'a.mp3',
        'b.mp3',
    ]
    assert frame['handover']['state'] == state


def test_the_group_is_handed_over_when_the_leader_expires(client, sent, maria):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    user = client.get('/api/me', headers=headers).json()['user']['id']
    now = app_state.state.now_playing
    # The leader stops reporting (its entry times out).
    with now._lock:
        del now._players[
            (user, next(k for _u, k in now._players if k.endswith('kitchen')))
        ]
    sent.clear()
    group = client.get('/api/playback/sync', headers=headers).json()
    assert group['leader']['player'] == 'lounge'
    assert sent[-1][1]['handover']['from'] == ids['kitchen']


def _lead(client, headers, member):
    return client.post(
        '/api/playback/sync/lead', json={'id': member}, headers=headers
    )


def _leader_said(client, headers, playing=True):
    user = client.get('/api/me', headers=headers).json()['user']['id']
    group = app_state.state.sync_groups.get(user, app_state.state.now_playing)
    app_state.state.sync_groups.note_state(
        user, group['id'], {'type': 'sync_state', 'playing': playing}
    )


def test_lead_is_granted_after_the_leaders_silence(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    _leader_said(client, headers)
    _silence(monkeypatch, 5)
    sent.clear()
    response = _lead(client, headers, ids['bedroom'])
    assert response.status_code == 200, response.text
    group = response.json()
    assert group['leader']['player'] == 'bedroom'
    assert [m['player'] for m in group['members']] == ['bedroom', 'lounge']
    frame = sent[-1][1]
    assert frame['group'] == group
    assert frame['handover']['from'] == ids['kitchen']
    assert frame['handover']['state']['playing'] is True


def test_lead_is_refused_while_the_leader_speaks(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    _leader_said(client, headers)
    _silence(monkeypatch, 2)
    sent.clear()
    assert _lead(client, headers, ids['lounge']).status_code == 409
    assert sent == []
    _silence(monkeypatch, 10)
    # A paused leader may stay quiet, and the leader can't take over
    # from itself.
    assert _lead(client, headers, ids['kitchen']).status_code == 409


def test_lead_is_refused_when_the_leader_was_paused(
    client, maria, monkeypatch
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    _leader_said(client, headers, playing=False)
    _silence(monkeypatch, 10)
    assert _lead(client, headers, ids['lounge']).status_code == 409


def test_lead_is_404_outside_the_group(client, maria, monkeypatch):
    headers, ids = maria
    other = _phone('paul')
    _play(client, other, 'car')
    foreign = _ids(client, other)['car']
    assert _lead(client, headers, ids['lounge']).status_code == 404
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    _leader_said(client, headers)
    _silence(monkeypatch, 10)
    assert _lead(client, headers, ids['bedroom']).status_code == 404
    assert _lead(client, headers, foreign).status_code == 404
    assert _lead(client, headers, 'nope').status_code == 404


def _take(client, headers, member):
    return client.post(
        '/api/playback/sync/lead',
        json={'id': member, 'take': True},
        headers=headers,
    )


def test_take_gives_the_lead_at_once_and_keeps_the_old_leader(
    client, sent, maria
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    _leader_said(client, headers)  # the leader is talking: lead would be 409
    assert _lead(client, headers, ids['bedroom']).status_code == 409
    sent.clear()
    response = _take(client, headers, ids['bedroom'])
    assert response.status_code == 200, response.text
    group = response.json()
    assert group['leader']['player'] == 'bedroom'
    assert [m['player'] for m in group['members']] == [
        'bedroom',
        'kitchen',
        'lounge',
    ]
    [frame] = [m for _u, m in sent if m['type'] == 'playback_sync']
    assert frame['group'] == group
    assert frame['handover']['reason'] == 'take'
    assert frame['handover']['from'] == ids['kitchen']
    assert _group(client, headers) == group


def test_take_by_the_leader_changes_nothing(client, sent, maria):
    headers, ids = maria
    group = _start(client, headers, ids['kitchen'], [ids['lounge']]).json()
    sent.clear()
    response = _take(client, headers, ids['kitchen'])
    assert response.status_code == 200
    assert response.json() == group
    assert sent == []


def test_take_is_404_outside_the_group(client, sent, maria):
    headers, ids = maria
    other = _phone('paul')
    _play(client, other, 'car')
    foreign = _ids(client, other)['car']
    assert _take(client, headers, ids['lounge']).status_code == 404
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    sent.clear()
    assert _take(client, headers, ids['bedroom']).status_code == 404
    assert _take(client, headers, foreign).status_code == 404
    assert _take(client, headers, 'nope').status_code == 404
    assert sent == []


def test_the_old_leader_stopping_after_a_take_does_not_end_the_group(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge']])
    _take(client, headers, ids['lounge'])
    _play(client, headers, 'kitchen', state='stopped')
    _silence(monkeypatch, 60)
    _play(client, headers, 'lounge')
    group = _group(client, headers)
    assert group['leader']['player'] == 'lounge'


def test_sync_is_a_client_scope_route():
    def scope(method: str, path: str):
        for methods, pattern, found in RULES:
            if (method in methods or '*' in methods) and pattern.match(path):
                return found
        return None

    for method, path in (
        ('GET', '/api/playback/sync'),
        ('POST', '/api/playback/sync'),
        ('DELETE', '/api/playback/sync'),
        ('POST', '/api/playback/sync/leave'),
        ('POST', '/api/playback/sync/lead'),
    ):
        assert scope(method, path) == CLIENT, (method, path)


# -- the socket ----------------------------------------------------------


def _socket(client, headers, name):
    return client.websocket_connect(
        f'/api/ws?client_id={name}', headers=headers
    )


def _next(ws) -> dict[str, Any]:
    return ws.receive_json()


def _ping_then_pong(ws) -> dict[str, Any]:
    ws.send_json({'type': 'clock_ping', 't0': 1})
    return _next(ws)


def _state(group_id, **extra):
    return {
        'type': 'sync_state',
        'group': group_id,
        'track': ROADS,
        'index': 0,
        'position': 12.5,
        'at': 1000.0,
        'playing': True,
        'latency': 0.04,
        **extra,
    }


def test_clock_ping_is_answered_on_the_same_socket(client, maria):
    headers, _ids_ = maria
    other = _phone('paul')
    with (
        _socket(client, headers, 'one') as one,
        _socket(client, other, 'two') as two,
    ):
        before = time.time() * 1000
        one.send_json({'type': 'clock_ping', 't0': 123.5})
        pong = _next(one)
        after = time.time() * 1000
        assert pong['type'] == 'clock_pong'
        assert pong['t0'] == 123.5
        # The four stamps of an NTP exchange: received, then answered.
        assert pong['t1'] <= pong['t2']
        # ``server`` stays for the clients that read a single stamp.
        assert pong['server'] == pong['t1']
        # The server clock is monotonic, anchored on the epoch once: it
        # agrees with the wall clock to within a few milliseconds.
        assert before - 5 <= pong['t1'] <= pong['t2'] <= after + 5
        # Nothing reached the other user's socket.
        assert _ping_then_pong(two)['t0'] == 1


def test_the_leaders_state_is_relayed_to_the_users_sockets(client, maria):
    headers, ids = maria
    other = _phone('paul')
    with (
        _socket(client, headers, 'kitchen') as one,
        _socket(client, headers, 'two') as two,
        _socket(client, other, 'three') as three,
    ):
        group = _start(client, headers, ids['kitchen'], [ids['lounge']]).json()
        assert _next(one)['group'] == group
        assert _next(two)['group'] == group
        one.send_json(_state(group['id'], junk='x'))
        for ws in (one, two):
            frame = _next(ws)
            assert frame == {
                'type': 'sync_state',
                'group': group['id'],
                'track': ROADS,
                'index': 0,
                'position': 12.5,
                'at': 1000.0,
                'playing': True,
                'latency': 0.04,
            }
        # The other user's socket never got it.
        assert _ping_then_pong(three)['type'] == 'clock_pong'


def test_the_output_flag_of_a_state_is_kept_only_when_true():
    plain = clean_sync_state(_state('g'), 'g')
    assert plain is not None
    assert 'out' not in plain
    assert 'out' not in clean_sync_state(_state('g', out='yes'), 'g')
    out = clean_sync_state(_state('g', out=True), 'g')
    assert out is not None
    assert out['out'] is True


def test_the_server_clock_is_monotonic_and_on_the_epoch():
    first = server_ms()
    second = server_ms()
    assert first <= second
    assert abs(first - time.time() * 1000) < 50


def test_a_wrong_group_or_another_users_group_is_ignored(client, maria):
    headers, ids = maria
    other = _phone('paul')
    _play(client, other, 'car')
    _play(client, other, 'shed')
    theirs = _ids(client, other)
    with (
        _socket(client, headers, 'kitchen') as one,
        _socket(client, other, 'two') as two,
    ):
        mine = _start(client, headers, ids['kitchen'], [ids['lounge']]).json()
        paul = _start(client, other, theirs['car'], [theirs['shed']]).json()
        _next(one)
        _next(two)
        # A wrong id, and the id of another user's group.
        one.send_json(_state('nope'))
        one.send_json(_state(paul['id']))
        assert _ping_then_pong(one)['type'] == 'clock_pong'
        assert _ping_then_pong(two)['type'] == 'clock_pong'
        assert mine['id'] != paul['id']


def test_only_the_leaders_socket_is_relayed(client, maria):
    headers, ids = maria
    with (
        _socket(client, headers, 'kitchen') as leader,
        _socket(client, headers, 'lounge') as follower,
    ):
        group = _start(client, headers, ids['kitchen'], [ids['lounge']]).json()
        _next(leader)
        _next(follower)
        # A follower's (or an old leader's) socket changes nothing.
        follower.send_json(_state(group['id']))
        assert _ping_then_pong(leader)['type'] == 'clock_pong'
        assert _ping_then_pong(follower)['type'] == 'clock_pong'
        leader.send_json(_state(group['id']))
        assert _next(leader)['type'] == 'sync_state'
        assert _next(follower)['type'] == 'sync_state'


def test_state_without_a_group_is_ignored(client, maria):
    headers, _ids_ = maria
    with _socket(client, headers, 'one') as one:
        one.send_json(_state('anything'))
        assert _ping_then_pong(one)['type'] == 'clock_pong'


def test_a_relay_after_the_leader_left_is_not_relayed(
    client, maria, monkeypatch
):
    headers, ids = maria
    with _socket(client, headers, 'kitchen') as one:
        group = _start(client, headers, ids['kitchen'], [ids['lounge']]).json()
        _next(one)
        _play(client, headers, 'kitchen', state='stopped')
        assert _next(one)['type'] == 'playback_state'
        # Within the grace period the leader may still report; once it is
        # over the next message finds the group ended.
        _silence(monkeypatch, sync_module.LEADER_GRACE + 1)
        one.send_json(_state(group['id']))
        assert _next(one) == {'type': 'playback_sync', 'group': None}
        assert _ping_then_pong(one)['type'] == 'clock_pong'


@pytest.mark.parametrize(
    'raw',
    [
        'not json',
        '[1, 2]',
        '"text"',
        '{"type": "unknown"}',
        '{"type": "clock_ping"}',
        '{"type": "clock_ping", "t0": "x"}',
        '{"type": "sync_state"}',
        '{"type": "clock_ping", "t0": 1, "pad": "' + 'x' * 9000 + '"}',
    ],
)
def test_invalid_messages_are_ignored_without_closing(client, maria, raw):
    headers, ids = maria
    with _socket(client, headers, 'kitchen') as one:
        group = _start(client, headers, ids['kitchen'], [ids['lounge']]).json()
        _next(one)
        one.send_text(raw)
        one.send_json(_state(group['id'], position='soon'))
        one.send_json(_state(group['id'], position=float('inf')))
        one.send_json(_state(group['id'], track={'title': 'no id'}))
        assert _ping_then_pong(one)['type'] == 'clock_pong'


# -- groups that form by themselves ---------------------------------------


def _second_device(username: str) -> dict[str, str]:
    store = app_state.state.auth
    user = store.users.by_username(username)
    _device, token = store.create_device('Laptop', user_id=user['id'])
    return {'Authorization': f'Bearer {token}'}


def _present(client_ws, auto_sync=True, **extra):
    client_ws.send_json({'type': 'presence', 'auto_sync': auto_sync, **extra})


def _frames_until(ws, kind: str) -> dict[str, Any]:
    for _ in range(10):
        frame = _next(ws)
        if frame['type'] == kind:
            return frame
    raise AssertionError(f'no {kind} frame')


def _sync_after(ws, until=None) -> dict[str, Any]:
    """The next ``playback_sync`` frame (the first for which *until*, given
    the group, is true)."""

    for _ in range(12):
        frame = _frames_until(ws, 'playback_sync')
        if until is None or until(frame['group']):
            return frame
    raise AssertionError('no matching playback_sync frame')


@pytest.fixture
def two_devices(client):
    one = _phone('maria')
    two = _second_device('maria')
    return one, two


def _user_id() -> int:
    return app_state.state.auth.users.by_username('maria')['id']


def test_presence_is_announced_listed_and_dropped(client, two_devices):
    one, two = two_devices
    with _socket(client, one, 'tab-one') as first:
        _present(first)
        frame = _frames_until(first, 'presence')
        assert [d['player'] for d in frame['devices']] == ['tab-one']
        assert frame['devices'][0]['auto_sync'] is True
        assert frame['devices'][0]['id'].endswith(':tab-one')
        with _socket(client, two, 'tab-two') as second:
            _present(second, auto_sync=False)
            frame = _frames_until(first, 'presence')
            assert {d['player']: d['auto_sync'] for d in frame['devices']} == {
                'tab-one': True,
                'tab-two': False,
            }
        frame = _frames_until(first, 'presence')
        assert [d['player'] for d in frame['devices']] == ['tab-one']
    assert app_state.state.sync_groups.presence.devices(_user_id()) == []


def test_presence_carries_each_devices_volume(client, two_devices):
    one, two = two_devices
    with _socket(client, one, 'tab-one') as first:
        _present(first, volume=0.3)
        frame = _frames_until(first, 'presence')
        assert frame['devices'][0]['volume'] == 0.3
        with _socket(client, two, 'tab-two') as second:
            # An older client says nothing: no field.
            _present(second)
            frame = _frames_until(first, 'presence')
            by_player = {d['player']: d for d in frame['devices']}
            assert by_player['tab-one']['volume'] == 0.3
            assert 'volume' not in by_player['tab-two']
            # A change of volume alone is announced to everyone.
            _present(second, volume=1)
            frame = _frames_until(first, 'presence')
            by_player = {d['player']: d for d in frame['devices']}
            assert by_player['tab-two']['volume'] == 1.0
            _present(second, volume='loud')
            frame = _frames_until(first, 'presence')
            by_player = {d['player']: d for d in frame['devices']}
            assert 'volume' not in by_player['tab-two']


def test_a_silent_socket_expires_from_presence(
    client, two_devices, monkeypatch
):
    one, _two = two_devices
    with _socket(client, one, 'tab-one') as first:
        _present(first)
        _frames_until(first, 'presence')
        presence = app_state.state.sync_groups.presence
        assert len(presence.devices(_user_id())) == 1
        real = presence_module._clock
        monkeypatch.setattr(
            presence_module,
            '_clock',
            lambda: real() + presence_module.PRESENCE_TIMEOUT + 1,
        )
        assert presence.devices(_user_id()) == []


def test_the_first_play_with_two_devices_present_makes_a_group(
    client, two_devices
):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        _frames_until(second, 'presence')
        assert _group(client, one) is None
        _play(client, one, 'tab-one')
        group = _sync_after(second)['group']
        assert group['leader']['player'] == 'tab-one'
        assert [m['player'] for m in group['members']] == [
            'tab-one',
            'tab-two',
        ]
        # The idle device is a member although it plays nothing.
        assert _group(client, two)['id'] == group['id']


def test_a_lone_device_does_not_make_a_group(client, two_devices):
    one, _two = two_devices
    with _socket(client, one, 'tab-one') as first:
        _present(first)
        _frames_until(first, 'presence')
        _play(client, one, 'tab-one')
        assert _group(client, one) is None


def test_a_device_that_connects_later_joins_the_group(client, two_devices):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        _play(client, one, 'tab-one')
        _sync_after(first)
        third = _second_device('maria')
        with _socket(client, third, 'tab-three') as late:
            _present(late)
            group = _sync_after(first)['group']
            assert [m['player'] for m in group['members']] == [
                'tab-one',
                'tab-two',
                'tab-three',
            ]


def test_a_device_with_auto_sync_off_is_left_out_and_leaves(
    client, two_devices
):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second, auto_sync=False)
        _play(client, one, 'tab-one')
        assert _group(client, one) is None
        third = _second_device('maria')
        with _socket(client, third, 'tab-three') as late:
            _present(late)
            _play(client, one, 'tab-one')
            group = _sync_after(first)['group']
            assert [m['player'] for m in group['members']] == [
                'tab-one',
                'tab-three',
            ]
            # Turning the switch off takes it out; the pair ends.
            _present(late, auto_sync=False)
            assert _sync_after(first)['group'] is None


def test_one_tab_per_browser_is_a_member(client, two_devices):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-a') as first,
        _socket(client, one, 'tab-b') as sibling,
        _socket(client, two, 'tab-c') as other,
    ):
        for ws in (first, sibling, other):
            _present(ws)
        # tab-b connected after tab-a, and neither plays: tab-b stands for
        # the browser. The one that plays takes its place.
        _play(client, one, 'tab-a')
        group = _sync_after(other)['group']
        assert [m['player'] for m in group['members']] == ['tab-a', 'tab-c']


def test_a_new_idle_tab_of_a_member_browser_takes_its_place(
    client, two_devices
):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-a') as first,
        _socket(client, two, 'tab-c') as other,
    ):
        _present(first)
        _present(other)
        _play(client, two, 'tab-c')
        _sync_after(first)
        # tab-a is an idle follower; a newer tab of that browser replaces
        # it, the group keeps one member per browser.
        with _socket(client, one, 'tab-b') as newer:
            _present(newer)
            group = _sync_after(
                other,
                lambda g: (
                    g and [m['player'] for m in g['members']][1:] == ['tab-b']
                ),
            )['group']
            assert [m['player'] for m in group['members']] == [
                'tab-c',
                'tab-b',
            ]


def test_a_member_starting_to_play_while_the_leader_is_quiet_leads(
    client, two_devices
):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        _play(client, one, 'tab-one')
        group = _sync_after(second)['group']
        assert group['leader']['player'] == 'tab-one'
        # The idle device starts playing: the leader paused, so it leads.
        _play(client, one, 'tab-one', state='paused')
        _play(client, two, 'tab-two')
        group = _sync_after(
            first, lambda g: g and g['leader']['player'] == 'tab-two'
        )['group']
        assert group['leader']['player'] == 'tab-two'
        assert 'handover' not in _group_frame(group)


def _group_frame(group):
    return {'group': group}


def test_a_follower_obeying_the_leader_does_not_take_the_lead(
    client, two_devices
):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        _play(client, one, 'tab-one')
        group = _sync_after(second)['group']
        first.send_json(_state(group['id']))
        _frames_until(first, 'sync_state')
        _frames_until(second, 'sync_state')
        # The follower loads the song and reports it: nothing changes.
        _play(client, two, 'tab-two')
        assert _group(client, one)['leader']['player'] == 'tab-one'


def test_another_users_devices_are_never_touched(client, two_devices):
    one, two = two_devices
    paul = _phone('paul')
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
        _socket(client, paul, 'paul-tab') as theirs,
    ):
        _present(first)
        _present(second)
        _present(theirs)
        _play(client, one, 'tab-one')
        group = _sync_after(second)['group']
        assert [m['player'] for m in group['members']] == [
            'tab-one',
            'tab-two',
        ]
        assert _group(client, paul) is None
        # Paul's only device makes no group of its own.
        _play(client, paul, 'paul-tab')
        assert _group(client, paul) is None


def test_a_present_device_playing_starts_a_group_when_another_appears(
    client, two_devices
):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _play(client, one, 'tab-one')
        assert _group(client, one) is None
        _present(second)
        group = _sync_after(first)['group']
        assert group['leader']['player'] == 'tab-one'
        assert len(group['members']) == 2


def _members(group):
    return {m['player']: m['output'] for m in group['members']}


def test_only_the_device_that_started_the_music_sounds(client, two_devices):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        _play(client, one, 'tab-one')
        group = _sync_after(second)['group']
        assert _members(group) == {'tab-one': True, 'tab-two': False}
        assert group['leader']['output'] is True


def test_output_is_set_for_chosen_members_or_all(client, two_devices):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        _play(client, one, 'tab-one')
        group = _sync_after(second)['group']
        ids = {m['player']: m['id'] for m in group['members']}
        # All devices sound.
        res = client.post(
            '/api/playback/sync/output', json={'ids': 'all'}, headers=one
        )
        assert _members(res.json()) == {'tab-one': True, 'tab-two': True}
        assert _members(
            _sync_after(first, lambda g: g and all(_members(g).values()))[
                'group'
            ]
        ) == _members(res.json())
        # Only the other one: it leads, the old leader follows silently.
        res = client.post(
            '/api/playback/sync/output',
            json={'ids': [ids['tab-two']]},
            headers=one,
        )
        group = res.json()
        assert _members(group) == {'tab-one': False, 'tab-two': True}
        assert group['leader']['player'] == 'tab-two'


def test_output_refuses_unknown_and_empty(client, two_devices):
    one, two = two_devices
    paul = _phone('paul')
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        post = lambda ids, who=one: client.post(  # noqa: E731
            '/api/playback/sync/output', json={'ids': ids}, headers=who
        )
        assert post(['x:y']).status_code == 404  # no group yet
        _play(client, one, 'tab-one')
        _sync_after(second)
        assert post(['x:y']).status_code == 404
        assert post([]).status_code == 400
        assert post('all', paul).status_code == 404


def test_a_forgotten_leader_is_claimed_by_the_device_pressed(
    client, two_devices, monkeypatch
):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        _play(client, one, 'tab-one')
        group = _sync_after(second)['group']
        me = next(
            m['id'] for m in group['members'] if m['player'] == 'tab-two'
        )
        claim = lambda: client.post(  # noqa: E731
            '/api/playback/sync/lead',
            json={'id': me, 'claim': True},
            headers=two,
        )
        assert claim().status_code == 409  # the leader plays
        _play(client, one, 'tab-one', state='paused')
        assert claim().status_code == 409  # paused, but not for long
        real = sync_module._clock
        monkeypatch.setattr(
            sync_module,
            '_clock',
            lambda: real() + sync_module.FORGOTTEN_AFTER + 1,
        )
        res = claim()
        assert res.status_code == 200
        assert res.json()['leader']['player'] == 'tab-two'
        assert _members(res.json()) == {'tab-one': False, 'tab-two': True}


# -- the queue follows the output -------------------------------------------


def _play_queue(client, headers, player):
    queue = {
        'items': [ROADS, {'title': 'Glory Box', 'file': 'b.mp3'}],
        'index': 0,
    }
    response = client.post(
        '/api/activity/playback',
        json={
            'player': player,
            'state': 'playing',
            'track': ROADS,
            'queue': queue,
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text


def _note_state(headers, client, group_id):
    user = client.get('/api/me', headers=headers).json()['user']['id']
    state = {
        'type': 'sync_state',
        'group': group_id,
        'track': ROADS,
        'position': 3.0,
        'at': 5.0,
        'playing': True,
    }
    app_state.state.sync_groups.note_state(user, group_id, state)
    return state


def _queue_files(handover):
    return [i['file'] for i in handover['queue']['items']]


def test_moving_the_output_hands_the_queue_to_the_new_leader(
    client, sent, maria
):
    headers, ids = maria
    _play_queue(client, headers, 'kitchen')
    group = _start(
        client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']]
    ).json()
    state = _note_state(headers, client, group['id'])
    sent.clear()
    res = client.post(
        '/api/playback/sync/output',
        json={'ids': [ids['lounge']]},
        headers=headers,
    )
    assert res.json()['leader']['player'] == 'lounge'
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert frame['handover']['reason'] == 'output'
    assert frame['handover']['from'] == ids['kitchen']
    assert _queue_files(frame['handover']) == ['a.mp3', 'b.mp3']
    assert frame['handover']['state'] == state


def test_the_queue_is_read_again_before_the_output_moves(client, sent, maria):
    headers, ids = maria
    _play_queue(client, headers, 'kitchen')
    group = _start(
        client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']]
    ).json()
    # The leader queued another song after the group kept its queue.
    client.post(
        '/api/activity/playback',
        json={
            'player': 'kitchen',
            'state': 'playing',
            'track': ROADS,
            'queue': {
                'items': [ROADS, {'file': 'b.mp3'}, {'file': 'c.mp3'}],
                'index': 0,
            },
        },
        headers=headers,
    )
    _note_state(headers, client, group['id'])
    sent.clear()
    client.post(
        '/api/playback/sync/output',
        json={'ids': [ids['lounge']]},
        headers=headers,
    )
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert _queue_files(frame['handover']) == ['a.mp3', 'b.mp3', 'c.mp3']


def test_output_keeping_the_leader_has_no_handover(client, sent, maria):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    sent.clear()
    client.post(
        '/api/playback/sync/output',
        json={'ids': [ids['kitchen'], ids['lounge']]},
        headers=headers,
    )
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert 'handover' not in frame


def test_take_and_claim_carry_the_queue_with_their_reason(
    client, sent, maria, monkeypatch
):
    headers, ids = maria
    _play_queue(client, headers, 'kitchen')
    group = _start(
        client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']]
    ).json()
    _note_state(headers, client, group['id'])
    sent.clear()
    client.post(
        '/api/playback/sync/lead',
        json={'id': ids['lounge'], 'take': True},
        headers=headers,
    )
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert frame['handover']['reason'] == 'take'
    assert frame['handover']['from'] == ids['kitchen']
    assert _queue_files(frame['handover']) == ['a.mp3', 'b.mp3']

    # The lounge now leads and is forgotten: the bedroom claims.
    _play_queue(client, headers, 'lounge')
    real = sync_module._clock
    monkeypatch.setattr(
        sync_module,
        '_clock',
        lambda: real() + sync_module.FORGOTTEN_AFTER + 1,
    )
    client.post(
        '/api/activity/playback',
        json={'player': 'lounge', 'state': 'paused', 'track': ROADS},
        headers=headers,
    )
    monkeypatch.setattr(
        sync_module,
        '_clock',
        lambda: real() + 2 * sync_module.FORGOTTEN_AFTER + 2,
    )
    sent.clear()
    res = client.post(
        '/api/playback/sync/lead',
        json={'id': ids['bedroom'], 'claim': True},
        headers=headers,
    )
    assert res.status_code == 200
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert frame['handover']['reason'] == 'claim'
    assert frame['handover']['from'] == ids['lounge']


def test_the_reason_of_a_handover_says_why(client, sent, maria, monkeypatch):
    headers, ids = maria
    _start(client, headers, ids['kitchen'], [ids['lounge'], ids['bedroom']])
    sent.clear()
    client.post(
        '/api/playback/sync/leave',
        json={'id': ids['kitchen']},
        headers=headers,
    )
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert frame['handover']['reason'] == 'leave'
    _start(client, headers, ids['lounge'], [ids['bedroom'], ids['kitchen']])
    sent.clear()
    _play(client, headers, 'lounge', state='stopped')
    _silence(monkeypatch, sync_module.LEADER_GRACE + 1)
    _group(client, headers)
    frame = [m for _u, m in sent if m['type'] == 'playback_sync'][0]
    assert frame['handover']['reason'] == 'gone'


# -- the names of the present devices ---------------------------------------


def test_a_present_device_carries_its_session_name(client, two_devices):
    one, two = two_devices
    with (
        _socket(client, one, 'tab-one') as first,
        _socket(client, two, 'tab-two') as second,
    ):
        _present(first)
        _present(second)
        frame = _frames_until(second, 'presence')
        while len(frame['devices']) < 2:
            frame = _frames_until(second, 'presence')
        assert {d['player']: d['label'] for d in frame['devices']} == {
            'tab-one': 'Pixel 8',
            'tab-two': 'Laptop',
        }


def test_a_browser_socket_is_named_after_its_user_agent():
    headers = {
        'user-agent': (
            'Mozilla/5.0 (X11; Linux x86_64; rv:130.0) '
            'Gecko/20100101 Firefox/130.0'
        )
    }
    assert activity_service.label_for(headers, None) == 'Firefox on Linux'
    assert activity_service.label_for({}, None) == 'Web'


def _resolver(monkeypatch, answers):
    calls = []

    def reverse(ip):
        calls.append(ip)
        if ip not in answers:
            raise OSError('no name')
        return (answers[ip], [], [ip])

    monkeypatch.setattr(device_names, '_reverse', reverse)
    device_names.forget()
    return calls


def test_the_chosen_name_wins_over_the_network_and_is_cleaned(monkeypatch):
    _resolver(monkeypatch, {'10.0.0.5': 'GROSPC.home'})
    headers = {'user-agent': 'Mozilla/5.0 (Windows NT 10.0) Chrome/120.0'}
    label = activity_service.label_for(
        headers, None, '  Salon\n PC ' + 'x' * 80, '10.0.0.5', True
    )
    assert label.startswith('Salon PC xxx')
    assert len(label) == 40
    assert not device_names.clean_name(5)


def test_the_network_name_is_the_first_label_of_the_host(monkeypatch):
    calls = _resolver(monkeypatch, {'10.0.0.5': 'GROSPC.home'})
    headers = {'user-agent': 'Mozilla/5.0 (Windows NT 10.0) Chrome/120.0'}
    for _ in range(3):
        label = activity_service.label_for(headers, None, '', '10.0.0.5', True)
        assert label == 'GROSPC'
    assert calls == ['10.0.0.5']


def test_without_a_usable_host_name_the_browser_names_the_device(monkeypatch):
    calls = _resolver(
        monkeypatch,
        {'10.0.0.6': '10-0-0-6.home', '10.0.0.7': 'localhost'},
    )
    headers = {'user-agent': 'Mozilla/5.0 (Windows NT 10.0) Chrome/120.0'}
    for ip in ('10.0.0.6', '10.0.0.7', '10.0.0.8'):
        label = activity_service.label_for(headers, None, '', ip, True)
        assert label == 'Chrome on Windows'
    # The failure is remembered too.
    activity_service.label_for(headers, None, '', '10.0.0.8', True)
    assert calls.count('10.0.0.8') == 1


def test_a_slow_lookup_is_not_waited_for_and_lands_in_the_cache(monkeypatch):
    gate = threading.Event()

    def slow(ip):
        gate.wait(5)
        return ('BOX.lan', [], [ip])

    monkeypatch.setattr(device_names, '_reverse', slow)
    monkeypatch.setattr(device_names, 'WAIT', 0.05)
    device_names.forget()
    headers = {'user-agent': 'Mozilla/5.0 (Windows NT 10.0) Chrome/120.0'}
    # Off the hot path: never waits, answers with the browser.
    assert (
        activity_service.label_for(headers, None, '', '10.0.0.9')
        == 'Chrome on Windows'
    )
    # A handshake waits only a moment.
    assert (
        activity_service.label_for(headers, None, '', '10.0.0.9', True)
        == 'Chrome on Windows'
    )
    gate.set()
    for _ in range(100):
        if device_names.network_name('10.0.0.9') == 'BOX':
            break
        time.sleep(0.02)
    assert device_names.network_name('10.0.0.9') == 'BOX'


def test_a_web_player_names_itself_in_presence(client, monkeypatch):
    _resolver(monkeypatch, {})

    class FakeSocket:
        async def accept(self):
            pass

        async def send_text(self, data):
            pass

    async def run():
        conns = app_state.state.connections
        await conns.connect('tab-w', FakeSocket(), '', 77, False, 'Chrome')
        try:
            await playback_sync.handle_message(
                'tab-w',
                77,
                json.dumps({'type': 'presence', 'name': ' Salon  PC '}),
            )
            named = [
                d['label']
                for d in app_state.state.sync_groups.presence.devices(77)
            ]
            await playback_sync.handle_message(
                'tab-w', 77, json.dumps({'type': 'presence', 'name': ''})
            )
            back = [
                d['label']
                for d in app_state.state.sync_groups.presence.devices(77)
            ]
        finally:
            # The connection manager is shared: leave no socket behind.
            conns.disconnect('tab-w')
        return named, back

    named, back = asyncio.run(run())
    assert named == ['Salon PC']
    assert back == ['Chrome']


def test_a_paired_device_keeps_its_name(client, two_devices, monkeypatch):
    _resolver(monkeypatch, {})
    one, _two = two_devices
    with _socket(client, one, 'tab-one') as sock:
        sock.send_text(
            '{"type": "presence", "auto_sync": true, "name": "Hacked"}'
        )
        frame = _frames_until(sock, 'presence')
        assert {d['player']: d['label'] for d in frame['devices']}[
            'tab-one'
        ] == 'Pixel 8'


def test_a_reloaded_browser_replaces_its_ghost_member():
    # A reloaded tab gets a new client_id: the old socket is gone from
    # presence, and its member must give way to the new tab of the same
    # browser at once (it would show up as an unnamed "ghost" device).
    groups = SyncGroups()
    now_playing = NowPlaying()
    groups.announce(1, 'pc-1', '', True, 'pc-browser', now_playing, 'PC')
    groups.announce(1, 'ph-1', '', True, 'ph-browser', now_playing, 'Phone')
    now_playing.report(
        user_id=1,
        username='u',
        player=':pc-1',
        client='PC',
        state='playing',
        track=ROADS,
    )
    group = groups.announce(
        1, 'ph-1', '', True, 'ph-browser', now_playing, 'Phone'
    )[1].group
    assert group is not None
    assert [m['player'] for m in group['members']] == ['pc-1', 'ph-1']
    # The phone's socket closes, then comes back under a new client_id.
    groups.presence.drop(1, 'ph-1')
    group = groups.announce(
        1, 'ph-2', '', True, 'ph-browser', now_playing, 'Phone'
    )[1].group
    assert [m['player'] for m in group['members']] == ['pc-1', 'ph-2']
    present = {d['id'] for d in groups.presence.devices(1)}
    assert {m['id'] for m in group['members']} <= present
    assert all('key' not in m for m in group['members'])
