from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from downtify import radio_routes

HEADER = {'X-Downtify-Radio': '1'}
RADIO = '/api/v1/radio'


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('DOWNTIFY_SUBWAVE_URL', 'https://station.invalid')
    credentials = tmp_path / 'credentials'
    credentials.write_text('ADMIN_USER=test\nADMIN_PASS=test-only\n')
    monkeypatch.setenv('DOWNTIFY_SUBWAVE_CREDENTIALS', str(credentials))
    monkeypatch.setattr(
        radio_routes, '_settings_path', lambda: tmp_path / 'settings.json'
    )
    app = FastAPI()

    @app.middleware('http')
    async def simulate_auth(request: Request, call_next):
        role = request.headers.get('x-test-role', 'admin')
        request.state.principal = SimpleNamespace(
            is_admin=role != 'user',
            kind='signed' if role == 'signed' else 'session',
        )
        return await call_next(request)

    app.include_router(radio_routes.router)
    return TestClient(app)


def test_settings_are_admin_only(client):
    for role in ('user', 'signed'):
        assert (
            client.get(
                RADIO + '/settings', headers={'x-test-role': role}
            ).status_code
            == 403
        )
    assert (
        client.post(RADIO + '/settings', json={'enabled': False}).status_code
        == 403
    )
    saved = client.post(
        RADIO + '/settings', headers=HEADER, json={'enabled': False}
    )
    assert saved.status_code == 200
    assert saved.json() == {
        'endpoint': 'https://station.invalid',
        'enabled': False,
        'transition': None,
        'pending': False,
    }
    assert client.get(RADIO).status_code == 404


def test_refuses_connection_address_from_browser(client):
    result = client.post(
        RADIO + '/settings',
        headers=HEADER,
        json={'endpoint': 'https://other.invalid'},
    )
    assert result.status_code == 422


def test_pending_transition_is_only_applied_to_an_empty_station(client):
    result = client.post(
        RADIO + '/settings', headers=HEADER, json={'transition': 'long'}
    )
    assert result.json()['pending'] is True
    listeners = 1
    calls = []

    def respond(request):
        calls.append(request.url.path)
        path = request.url.path
        if path == '/api/listeners/connections':
            return httpx.Response(200, json={'count': listeners})
        if path == '/api/settings':
            assert request.headers.get('Authorization', '').startswith(
                'Basic '
            )
            assert json.loads(request.content) == {
                'crossfadeDuration': 16,
                'transitions': {'equalPowerCrossfade': True},
            }
            return httpx.Response(
                200, json={'saved': json.loads(request.content)}
            )
        assert path == '/api/restart-mixer'
        return httpx.Response(200, json={'ok': True})

    def connection():
        return httpx.AsyncClient(
            base_url='https://station.invalid',
            transport=httpx.MockTransport(respond),
        )

    with patch.object(radio_routes, '_connection', side_effect=connection):
        assert client.post(RADIO + '/wake', headers=HEADER).status_code == 200
        assert calls == ['/api/listeners/connections']
        assert client.get(RADIO + '/settings').json()['pending'] is True
        listeners = 0
        assert client.post(RADIO + '/wake', headers=HEADER).status_code == 200
    assert calls[-3:] == [
        '/api/listeners/connections',
        '/api/settings',
        '/api/restart-mixer',
    ]
    assert client.get(RADIO + '/settings').json()['pending'] is False


def test_buffer_is_reduced_by_time_already_elapsed():
    status = {
        'stream': {'bufferSeconds': 22.5},
        'nowPlaying': {'timestamp': 100},
    }
    assert radio_routes.transition_wait_ms(status, 103) == 19500
    assert radio_routes.transition_wait_ms(status, 125) == 0
    assert radio_routes.transition_wait_ms(status, 90) is None
