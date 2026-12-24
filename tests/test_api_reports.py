"""Tests for the song reports API."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.services import state as app_state
from downtify.web import app as web_app
from tests.test_mobile import _make_mp3

PASSWORD = 'correct horse battery'


@pytest.fixture
def app_dirs(tmp_path, monkeypatch):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>')
    downloads = tmp_path / 'downloads'
    data = tmp_path / 'data'
    downloads.mkdir()
    data.mkdir()
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', downloads)
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', data)
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    for name in (
        'auth',
        'activity',
        'identity',
        'downloader',
        'settings',
        'library_sync',
        'transcoder',
        'cover_thumbs',
        'likes',
        'discover',
        'metadata_cache',
        'track_index',
        'playlist_catalog',
    ):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name, None)
        )
    return downloads, data


@pytest.fixture
def client(app_dirs):
    downloads, data = app_dirs
    app = web_app.build_app()
    web_app._open_library_stores(data / 'downtify_monitor.db')
    client = TestClient(app)
    client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    return client


@pytest.fixture
def device_headers(app_dirs):
    store = app_state.state.auth
    maria = store.users.create('maria', PASSWORD)
    _device, token = store.create_device('Pixel', user_id=maria['id'])
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture(autouse=True)
def _record_app_dirs(client, app_dirs):
    client.app.state._test_app_dirs = app_dirs


def _library(client: TestClient) -> dict[str, Any]:
    response = client.get('/api/v1/library')
    assert response.status_code == 200
    return response.json()


def test_device_can_create_report(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads.mp3')
    track_id = _library(client)['tracks'][0]['id']

    response = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song', 'note': 'Not Roads'},
        headers=device_headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body['state'] == 'open'
    assert 'id' in body


def test_unknown_track_returns_404(client, device_headers):
    response = client.post(
        '/api/v1/reports',
        json={'track_id': 'nope', 'reason': 'wrong_song'},
        headers=device_headers,
    )
    assert response.status_code == 404
    assert response.json()['detail']['code'] == 'track_not_found'


def test_bad_reason_returns_422(client, device_headers):
    response = client.post(
        '/api/v1/reports',
        json={'track_id': 'nope', 'reason': 'bad_reason'},
        headers=device_headers,
    )
    assert response.status_code == 422


def test_duplicate_returns_same_id_with_200(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads.mp3')
    track_id = _library(client)['tracks'][0]['id']

    first = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers=device_headers,
    )
    assert first.status_code == 201

    second = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers=device_headers,
    )
    assert second.status_code == 200
    assert second.json()['id'] == first.json()['id']


def test_non_admin_forbidden_on_admin_routes(client):
    store = app_state.state.auth
    maria = store.users.create('maria2', PASSWORD)
    _device, token = store.create_device('Pixel', user_id=maria['id'])
    headers = {'Authorization': f'Bearer {token}'}

    assert client.get('/api/reports', headers=headers).status_code == 403
    assert (
        client.post('/api/reports/1/resolve', headers=headers).status_code
        == 403
    )


def test_admin_lists_and_resolves(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads.mp3')
    track_id = _library(client)['tracks'][0]['id']

    created = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_cover'},
        headers=device_headers,
    )
    report_id = created.json()['id']

    listed = client.get('/api/reports')
    assert listed.status_code == 200
    assert len(listed.json()['entries']) == 1
    entry = listed.json()['entries'][0]
    assert entry['track_id'] == track_id
    assert entry['state'] == 'open'
    assert entry['reason'] == 'wrong_cover'

    resolved = client.post(f'/api/reports/{report_id}/resolve')
    assert resolved.status_code == 200
    assert resolved.json()['state'] == 'resolved'


def test_resolving_twice_returns_409(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads.mp3')
    track_id = _library(client)['tracks'][0]['id']

    created = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'other'},
        headers=device_headers,
    )
    report_id = created.json()['id']
    assert client.post(f'/api/reports/{report_id}/resolve').status_code == 200
    again = client.post(f'/api/reports/{report_id}/resolve')
    assert again.status_code == 409
    assert again.json()['detail']['code'] == 'already_closed'


def test_too_many_open_reports_returns_429(client, device_headers):
    store = app_state.state.reports
    # Create the per-user cap exactly, without going through the API.
    for i in range(200):
        store.create(
            track_id=f't{i}',
            file='',
            title='',
            artist='',
            album='',
            reason='other',
            note='',
            user_id=2,
            username='',
            device_id='',
            device_name='',
        )

    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads.mp3')
    track_id = _library(client)['tracks'][0]['id']

    response = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers=device_headers,
    )
    assert response.status_code == 429
    assert response.json()['detail']['code'] == 'too_many_open_reports'


def test_rate_limit_per_ip_returns_429(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads.mp3')
    track_id = _library(client)['tracks'][0]['id']

    # Exceed the per-IP hourly limit by calling with a deterministic fake IP.
    headers = {**device_headers, 'X-Forwarded-For': '203.0.113.50'}
    for i in range(31):
        client.post(
            '/api/v1/reports',
            json={'track_id': f'{track_id}-{i}', 'reason': 'other'},
            headers=headers,
        )
    limited = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'other'},
        headers=headers,
    )
    assert limited.status_code == 429
    assert limited.json()['detail']['code'] == 'too_many_reports'
    assert 'Retry-After' in limited.headers


def test_server_info_has_reports_capability(client):
    response = client.get('/api/server/info')
    assert response.status_code == 200
    assert response.json()['capabilities']['reports'] is True
