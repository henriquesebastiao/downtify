"""``/api/slskd/messages``: reading and answering Soulseek messages."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from downtify.auth.core import ADMIN, classify, rule_for
from downtify.sources import slskd_contacts
from downtify.web import deps
from downtify.web.admin_access import admin_user
from downtify.web.routes import slskd_messages as routes
from tests.test_slskd_messages import (  # noqa: F401  # fixtures
    SEED,
    _asked,
    _check,
    _failed,
    _song,
    alerts,
    server,
)

URL = '/api/slskd/messages'


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[admin_user] = lambda: 1
    with TestClient(app) as found:
        yield found


def _waits(server, name='flaky'):  # noqa: F811
    _asked(name)
    server.add(name, 'In', SEED, 60)
    _check()
    server.calls.clear()


def _sent(server):  # noqa: F811
    return [call[1:] for call in server.calls if call[0] == 'send']


def test_members_get_403(monkeypatch):
    app = FastAPI()
    app.include_router(routes.router)
    monkeypatch.setattr(deps, 'principal_of', lambda request: None)
    members = TestClient(app)
    body = {'username': 'flaky', 'text': 'seed'}
    assert members.get(URL).status_code == 403
    assert members.post(URL, json=body).status_code == 403
    for method in ('GET', 'POST'):
        assert classify(method, URL) == rule_for(method, URL) == ADMIN


def test_who_waits_is_listed(client, server, alerts):  # noqa: F811
    assert client.get(URL).json() == {'people': []}
    _waits(server)
    (person,) = client.get(URL).json()['people']
    assert (person['username'], person['waiting']) == ('flaky', True)
    assert person['messages'][0]['text'] == SEED
    assert person['songs'] == [{'name': 'Light', 'artists': ['Tom Jung']}]


def test_reply_is_sent_as_typed(client, server, alerts):  # noqa: F811
    name = 'a/b "ü" c'
    _waits(server, name)
    found = client.post(URL, json={'username': name, 'text': ' Seed! '})
    assert found.status_code == 200
    assert _sent(server) == [(name, 'Seed!')]


def test_reply_marks_answered_and_starts_fresh(
    client,
    server,  # noqa: F811
    alerts,  # noqa: F811
):
    _failed(_song('s1'))
    _waits(server)
    found = client.post(URL, json={'username': 'flaky', 'text': 'seed'})
    assert found.json() == {'sent': True, 'retried': 1}
    assert not slskd_contacts.contacts.waiting('flaky')
    (person,) = client.get(URL).json()['people']
    assert person['waiting'] is False
    assert person['messages'][-1]['text'] == 'seed'
    _check()
    assert len(alerts) == 1


def test_failed_send_keeps_waiting(client, server, alerts):  # noqa: F811
    _waits(server)
    server.down = True
    found = client.post(URL, json={'username': 'flaky', 'text': 'seed'})
    assert found.status_code == 502
    assert found.json()['detail']['code'] == 'not_sent'
    assert slskd_contacts.contacts.waiting('flaky')


def test_cannot_message_a_stranger(client, server):  # noqa: F811
    _asked('silent')
    for name in ('stranger', 'silent'):
        found = client.post(URL, json={'username': name, 'text': 'hi'})
        assert found.status_code == 404
    assert server.calls == []


@pytest.mark.parametrize('text', ['', '  \n', 'x' * 1001])
def test_blank_or_endless_reply_is_refused(
    client,
    server,  # noqa: F811
    alerts,  # noqa: F811
    text,
):
    _waits(server)
    found = client.post(URL, json={'username': 'flaky', 'text': text})
    assert found.status_code == 400
    assert _sent(server) == []
