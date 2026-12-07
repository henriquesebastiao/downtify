"""Plays sent to ListenBrainz (downtify/integrations/listenbrainz.py)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from downtify.integrations import listenbrainz
from downtify.integrations.listenbrainz import (
    InvalidToken,
    ListenBrainz,
    ListenBrainzError,
    listen_from,
)
from downtify.player.play_history import PlayHistory, play_row
from downtify.services import state as app_state
from downtify.web.routes import listenbrainz as listenbrainz_routes

TOKEN = '00000000-1111-2222-3333-444444444444'
WHEN = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


class FakeSender:
    """Stands in for :func:`listenbrainz.submit`."""

    def __init__(self) -> None:
        self.calls: list[list[dict[str, Any]]] = []
        self.fail: list[Exception] = []
        self.bad_titles: set[str] = set()

    def __call__(self, token, listens, server='', client=None):
        if self.fail:
            raise self.fail.pop(0)
        for listen in listens:
            if listen['track_metadata']['track_name'] in self.bad_titles:
                error = ListenBrainzError('ListenBrainz answered 400')
                error.status = 400
                raise error
        self.calls.append(list(listens))


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _store(tmp_path, sender=None, clock=None) -> ListenBrainz:
    return ListenBrainz(
        tmp_path / 'listenbrainz.json',
        version='9.9.9',
        sender=sender or FakeSender(),
        clock=clock or Clock(),
    )


def _play(title: str = 'Teardrop', **kw: Any) -> dict[str, Any]:
    return play_row(
        artist=kw.get('artist', 'Massive Attack'),
        title=title,
        album=kw.get('album', 'Mezzanine'),
        seconds=kw.get('seconds', 330),
    )


def _sent_titles(sender: FakeSender) -> list[str]:
    return [
        listen['track_metadata']['track_name']
        for call in sender.calls
        for listen in call
    ]


# What a listen looks like


def test_a_listen_has_the_song_its_time_and_downtify():
    listen = listen_from(_play(), WHEN, '3.16.0')

    assert listen == {
        'listened_at': int(WHEN.timestamp()),
        'track_metadata': {
            'artist_name': 'Massive Attack',
            'track_name': 'Teardrop',
            'release_name': 'Mezzanine',
            'additional_info': {
                'media_player': 'Downtify',
                'submission_client': 'Downtify',
                'submission_client_version': '3.16.0',
                'duration_ms': 330_000,
            },
        },
    }


def test_no_title_is_no_listen_and_unknown_parts_are_left_out():
    assert listen_from(_play(title=''), WHEN) is None
    listen = listen_from(_play(album='', seconds=0), WHEN)
    meta = listen['track_metadata']
    assert 'release_name' not in meta
    assert 'duration_ms' not in meta['additional_info']


@pytest.mark.parametrize(
    ('value', 'clean'),
    [
        (TOKEN, TOKEN),
        (f'  {TOKEN}\n', TOKEN),
        ('has spaces in it', ''),
        ('x' * 300, ''),
        (None, ''),
    ],
)
def test_a_token_is_cleaned(value, clean):
    assert listenbrainz.clean_token(value) == clean


@pytest.mark.parametrize(
    ('value', 'clean'),
    [
        ('', ''),
        ('https://api.listenbrainz.org/', ''),
        (
            'http://maloja.lan:42010/apis/listenbrainz/',
            'http://maloja.lan:42010/apis/listenbrainz',
        ),
        ('ftp://nope', ''),
        ('not a url', ''),
    ],
)
def test_a_server_address_is_cleaned(value, clean):
    assert listenbrainz.clean_server(value) == clean


# Sending


def test_nothing_is_queued_until_the_account_saves_a_token(tmp_path):
    store = _store(tmp_path)

    assert store.note_play(1, _play(), WHEN) is False
    store.set_token(1, TOKEN, 'me')
    assert store.status(1)['enabled'] is True
    assert store.note_play(1, _play(), WHEN) is True
    assert store.status(1)['pending'] == 1


def test_plays_go_to_each_accounts_own_token(tmp_path):
    seen: list[tuple[str, int]] = []

    def sender(token, listens, server='', client=None):
        seen.append((token, len(listens)))

    store = _store(tmp_path, sender=sender)
    store.set_token(1, 'token-one', 'one')
    store.set_token(2, 'token-two', 'two')
    store.note_play(1, _play('A'), WHEN)
    store.note_play(1, _play('B'), WHEN)
    store.note_play(2, _play('C'), WHEN)

    assert store.send_pending() == 3
    assert sorted(seen) == [('token-one', 2), ('token-two', 1)]
    assert store.status(1)['sent'] == 2
    assert store.status(1)['pending'] == 0
    assert store.status(2)['sent'] == 1


def test_navidrome_sends_already_means_downtify_sends_nothing(tmp_path):
    sender = FakeSender()
    store = _store(tmp_path, sender)
    store.set_token(1, TOKEN, 'me')
    store.note_play(1, _play('Waiting'), WHEN)

    store.set_switches(1, navidrome_sends=True)

    status = store.status(1)
    assert status['navidrome_sends'] is True
    assert status['sending'] is False
    # The waiting play is not sent later either: the person chose.
    assert status['pending'] == 0
    assert store.note_play(1, _play('New'), WHEN) is False
    assert store.send_pending() == 0
    assert sender.calls == []

    store.set_switches(1, navidrome_sends=False)
    assert store.note_play(1, _play('After'), WHEN) is True
    store.send_pending()
    assert _sent_titles(sender) == ['After']


def test_switching_sending_off_stops_and_forgets_the_queue(tmp_path):
    store = _store(tmp_path)
    store.set_token(1, TOKEN, 'me')
    store.note_play(1, _play(), WHEN)
    store.set_switches(1, enabled=False)

    assert store.status(1)['pending'] == 0
    assert store.note_play(1, _play(), WHEN) is False


def test_plays_wait_while_listenbrainz_is_away_then_go(tmp_path):
    sender, clock = FakeSender(), Clock()
    store = _store(tmp_path, sender, clock)
    store.set_token(1, TOKEN, 'me')
    store.note_play(1, _play('One'), WHEN)
    sender.fail = [ListenBrainzError('Could not reach ListenBrainz')]

    assert store.send_pending() == 0
    assert store.status(1)['pending'] == 1
    assert store.status(1)['last_error']
    # Not again before the wait is over...
    store.note_play(1, _play('Two'), WHEN)
    assert store.send_pending() == 0
    clock.now += listenbrainz.RETRY_SECONDS[0] + 1
    # ...then both, oldest first.
    assert store.send_pending() == 2
    assert _sent_titles(sender) == ['One', 'Two']
    assert not store.status(1)['last_error']


def test_the_queue_survives_a_restart(tmp_path):
    sender = FakeSender()
    sender.fail = [ListenBrainzError('Could not reach ListenBrainz')]
    store = _store(tmp_path, sender)
    store.set_token(1, TOKEN, 'me')
    store.note_play(1, _play('Kept'), WHEN)
    store.send_pending()

    again = _store(tmp_path, sender)
    assert again.status(1)['pending'] == 1
    assert again.send_pending() == 1
    assert _sent_titles(sender) == ['Kept']


def test_a_refused_token_stops_sending_until_a_new_one(tmp_path):
    sender = FakeSender()
    store = _store(tmp_path, sender)
    store.set_token(1, TOKEN, 'me')
    store.note_play(1, _play(), WHEN)
    sender.fail = [InvalidToken('ListenBrainz refused the token')]

    store.send_pending()

    status = store.status(1)
    assert status['refused'] is True
    assert status['sending'] is False
    assert store.note_play(1, _play(), WHEN) is False
    store.set_token(1, TOKEN, 'me')
    assert store.status(1)['refused'] is False
    assert store.send_pending() == 1


def test_one_listen_listenbrainz_refuses_is_dropped_alone(tmp_path):
    sender = FakeSender()
    sender.bad_titles = {'Bad'}
    store = _store(tmp_path, sender)
    store.set_token(1, TOKEN, 'me')
    for title in ('Good one', 'Bad', 'Good two'):
        store.note_play(1, _play(title), WHEN)

    assert store.send_pending() == 2
    assert _sent_titles(sender) == ['Good one', 'Good two']
    assert store.status(1)['pending'] == 0


def test_the_queue_keeps_the_newest_plays(tmp_path, monkeypatch):
    monkeypatch.setattr(listenbrainz, 'MAX_PENDING', 3)
    store = _store(tmp_path)
    store.set_token(1, TOKEN, 'me')
    for n in range(5):
        store.note_play(1, _play(f'Song {n}'), WHEN)

    pending = store._data['accounts']['1']['pending']
    titles = [p['track_metadata']['track_name'] for p in pending]
    assert titles == ['Song 2', 'Song 3', 'Song 4']


def test_status_never_shows_the_token_and_the_file_is_private(tmp_path):
    store = _store(tmp_path)
    store.set_token(1, TOKEN, 'me')

    status = store.status(1)
    assert TOKEN not in json.dumps(status)
    assert status['token_hint'] == TOKEN[-4:]


def test_a_deleted_account_is_forgotten(tmp_path):
    store = _store(tmp_path)
    store.set_token(1, TOKEN, 'me')
    store.remove_user(1)

    assert store.status(1)['token_set'] is False
    assert '"1"' not in (tmp_path / 'listenbrainz.json').read_text()


def test_removing_the_token_forgets_the_queue(tmp_path):
    store = _store(tmp_path)
    store.set_token(1, TOKEN, 'me')
    store.note_play(1, _play(), WHEN)
    store.set_token(1, '')

    status = store.status(1)
    assert (status['token_set'], status['pending'], status['enabled']) == (
        False,
        0,
        False,
    )


# The play history tells it


def test_each_new_play_in_the_history_is_queued_once(backend_db, tmp_path):
    store = _store(tmp_path)
    store.set_token(7, TOKEN, 'me')
    history = PlayHistory(backend_db)
    history.listeners.append(store.note_play)

    assert history.record(7, _play(), WHEN, 'play-1') is True
    # The same play reported again (an app's retry) is not sent twice.
    assert history.record(7, _play(), WHEN, 'play-1') is False
    assert store.status(7)['pending'] == 1


def test_a_failing_listener_never_fails_the_play(backend_db):
    history = PlayHistory(backend_db)

    def broken(*_args):
        raise RuntimeError('boom')

    history.listeners.append(broken)
    assert history.record(7, _play(), WHEN) is True


# Talking to ListenBrainz


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_token_is_checked_with_listenbrainz():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen['url'] = str(request.url)
        seen['auth'] = request.headers['Authorization']
        return httpx.Response(200, json={'valid': True, 'user_name': 'me'})

    assert listenbrainz.check_token(TOKEN, client=_client(handler)) == 'me'
    assert seen == {
        'url': 'https://api.listenbrainz.org/1/validate-token',
        'auth': f'Token {TOKEN}',
    }


def test_a_refused_token_is_an_invalid_token():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={'valid': False, 'message': 'Invalid token'}
        )

    with pytest.raises(InvalidToken):
        listenbrainz.check_token(TOKEN, client=_client(handler))


def test_listens_are_posted_as_single_or_import():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == 'http://lb.lan/1/submit-listens'
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={'status': 'ok'})

    one = listen_from(_play(), WHEN)
    client = _client(handler)
    listenbrainz.submit(TOKEN, [one], 'http://lb.lan', client=client)
    listenbrainz.submit(TOKEN, [one, one], 'http://lb.lan', client=client)

    assert [b['listen_type'] for b in bodies] == ['single', 'import']
    assert bodies[1]['payload'] == [one, one]


@pytest.mark.parametrize(
    ('status', 'error'), [(401, InvalidToken), (500, ListenBrainzError)]
)
def test_a_failed_submit_says_why(status, error):
    client = _client(lambda request: httpx.Response(status))

    with pytest.raises(error):
        listenbrainz.submit(TOKEN, [listen_from(_play(), WHEN)], client=client)


# The settings routes


@pytest.fixture
def routes(tmp_path, monkeypatch):
    store = _store(tmp_path)
    monkeypatch.setattr(app_state.state, 'listenbrainz', store)
    app = FastAPI()

    @app.middleware('http')
    async def sign_in(request, call_next):
        user = int(request.headers.get('x-user', '0'))
        if user:
            request.scope.setdefault('state', {})['principal'] = (
                SimpleNamespace(user_id=user, is_admin=False)
            )
        return await call_next(request)

    app.include_router(listenbrainz_routes.router)
    return TestClient(app), store


def test_saving_a_token_checks_it_first(routes, monkeypatch):
    client, store = routes
    checked = []

    def check(token, server=''):
        checked.append((token, server))
        if token != TOKEN:
            raise InvalidToken('ListenBrainz refused the token')
        return 'me'

    monkeypatch.setattr(listenbrainz, 'check_token', check)
    headers = {'x-user': '3'}

    refused = client.put(
        '/api/me/listenbrainz/token',
        json={'token': 'wrong-token'},
        headers=headers,
    )
    assert refused.status_code == 400
    assert store.status(3)['token_set'] is False

    saved = client.put(
        '/api/me/listenbrainz/token', json={'token': TOKEN}, headers=headers
    )
    assert saved.status_code == 200
    body = saved.json()
    assert (body['token_set'], body['user_name'], body['sending']) == (
        True,
        'me',
        True,
    )
    assert TOKEN not in saved.text
    # Another account sees its own, empty, settings.
    other = client.get('/api/me/listenbrainz', headers={'x-user': '4'})
    assert other.json()['token_set'] is False


def test_an_unreachable_listenbrainz_is_a_502(routes, monkeypatch):
    client, _store_ = routes

    def check(token, server=''):
        raise ListenBrainzError('Could not reach ListenBrainz')

    monkeypatch.setattr(listenbrainz, 'check_token', check)
    res = client.put(
        '/api/me/listenbrainz/token',
        json={'token': TOKEN},
        headers={'x-user': '3'},
    )
    assert res.status_code == 502


def test_a_bad_server_address_is_refused(routes):
    client, _store_ = routes
    res = client.put(
        '/api/me/listenbrainz/token',
        json={'token': TOKEN, 'server': 'ftp://nope'},
        headers={'x-user': '3'},
    )
    assert res.status_code == 400
    assert 'server' in res.json()['detail']


def test_the_switches_are_the_accounts_own(routes):
    client, store = routes
    store.set_token(3, TOKEN, 'me')

    res = client.patch(
        '/api/me/listenbrainz',
        json={'navidrome_sends': True},
        headers={'x-user': '3'},
    )
    assert res.status_code == 200
    assert res.json()['navidrome_sends'] is True
    assert res.json()['sending'] is False
    assert store.status(4)['navidrome_sends'] is False

    bad = client.patch(
        '/api/me/listenbrainz',
        json={'enabled': 'yes'},
        headers={'x-user': '3'},
    )
    assert bad.status_code == 400


def test_signed_out_is_refused(routes):
    client, _store_ = routes
    assert client.get('/api/me/listenbrainz').status_code == 401
