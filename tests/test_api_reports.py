"""Tests for the song reports API."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1

from downtify.core import paths as core_paths
from downtify.services import state as app_state
from downtify.web import app as web_app
from downtify.web.routes import reports as reports_routes

PASSWORD = 'correct horse battery'


def _library(client: TestClient) -> dict[str, Any]:
    response = client.get('/api/v1/library')
    assert response.status_code == 200
    return response.json()


def _make_mp3(
    path: Path, *, title: str = 'Roads', artist: str = 'Portishead'
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            'ffmpeg',
            '-nostdin',
            '-loglevel',
            'error',
            '-y',
            '-f',
            'lavfi',
            '-i',
            'sine=frequency=440:duration=4',
            '-c:a',
            'libmp3lame',
            '-b:a',
            '192k',
            str(path),
        ],
        check=True,
    )
    tags = ID3()
    tags.add(TIT2(encoding=3, text=title))
    tags.add(TPE1(encoding=3, text=artist))
    tags.add(TALB(encoding=3, text='Dummy'))
    jpeg = subprocess.run(
        [
            'ffmpeg',
            '-nostdin',
            '-loglevel',
            'error',
            '-f',
            'lavfi',
            '-i',
            'color=c=blue:s=640x640',
            '-frames:v',
            '1',
            '-f',
            'image2',
            '-c:v',
            'mjpeg',
            'pipe:1',
        ],
        capture_output=True,
        check=True,
    ).stdout
    tags.add(APIC(encoding=3, mime='image/jpeg', type=3, data=jpeg))
    tags.save(str(path))
    return path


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


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    reports_routes._report_limiter._hits.clear()


def test_device_can_create_report(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads-create.mp3')
    track_id = _library(client)['tracks'][0]['id']

    response = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song', 'note': 'Not Roads'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.10'},
    )
    assert response.status_code == 201
    body = response.json()
    assert body['state'] == 'open'
    assert 'id' in body

    listed = client.get('/api/reports')
    assert listed.status_code == 200
    entries = listed.json()['entries']
    assert entries
    assert entries[0]['device_name'] == 'Pixel'


def test_unknown_track_returns_404(client, device_headers):
    response = client.post(
        '/api/v1/reports',
        json={'track_id': 'nope', 'reason': 'wrong_song'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.20'},
    )
    assert response.status_code == 404
    assert response.json()['detail']['code'] == 'track_not_found'


def test_bad_reason_returns_422(client, device_headers):
    response = client.post(
        '/api/v1/reports',
        json={'track_id': 'nope', 'reason': 'bad_reason'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.30'},
    )
    assert response.status_code == 422


def test_duplicate_returns_same_id_with_200(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads-dup.mp3')
    track_id = _library(client)['tracks'][0]['id']

    first = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.40'},
    )
    assert first.status_code == 201

    second = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.40'},
    )
    assert second.status_code == 200
    assert second.json()['id'] == first.json()['id']


def test_duplicate_submissions_count_to_rate_limit(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads-rate.mp3')
    track_id = _library(client)['tracks'][0]['id']

    headers = {**device_headers, 'X-Forwarded-For': '203.0.113.61'}
    # First report creates the row.
    client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers=headers,
    )
    # Subsequent 29 duplicate submissions exhaust the per-IP limit.
    for _ in range(29):
        client.post(
            '/api/v1/reports',
            json={'track_id': track_id, 'reason': 'wrong_song'},
            headers=headers,
    )
    limited = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers=headers,
    )
    assert limited.status_code == 429
    assert limited.json()['detail']['code'] == 'too_many_reports'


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


def test_signed_url_is_rejected(client):
    store = app_state.state.auth
    maria = store.users.create('maria3', PASSWORD)
    device, _token = store.create_device('Pixel', user_id=maria['id'])
    signed = store.signer.sign_url(
        '/api/v1/reports',
        params=[('track_id', 'nope')],
        device_id=device['id'],
    )
    # Drop the admin session cookie so the request relies only on the URL.
    client.cookies.clear()
    response = client.post(
        signed,
        json={'track_id': 'nope', 'reason': 'wrong_song'},
        headers={'X-Forwarded-For': '203.0.113.110'},
    )
    assert response.status_code == 401


def test_invisible_track_returns_404(client, device_headers, monkeypatch):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads-invisible.mp3')
    track_id = _library(client)['tracks'][0]['id']

    # Make the library per-user so maria cannot see admin's file.
    monkeypatch.setitem(app_state.state.settings, 'per_user_library', True)

    response = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers=device_headers,
    )
    assert response.status_code == 404
    assert response.json()['detail']['code'] == 'track_not_found'


def test_note_strips_bidi_and_zero_width(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads-note.mp3')
    track_id = _library(client)['tracks'][0]['id']

    response = client.post(
        '/api/v1/reports',
        json={
            'track_id': track_id,
            'reason': 'wrong_lyrics',
            'note': 'hello\u202e\u200bworld',
        },
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.70'},
    )
    assert response.status_code == 201, response.json()
    listed = client.get('/api/reports')
    entry = listed.json()['entries'][0]
    assert '\u202e' not in entry['note']
    assert '\u200b' not in entry['note']
    assert entry['note'] == 'helloworld'


def test_admin_lists_and_resolves(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads-resolve.mp3')
    track_id = _library(client)['tracks'][0]['id']

    created = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_cover'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.80'},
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
    _make_mp3(downloads / 'Portishead - Roads-twice.mp3')
    track_id = _library(client)['tracks'][0]['id']

    created = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'other'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.90'},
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
    _make_mp3(downloads / 'Portishead - Roads-capped.mp3')
    track_id = _library(client)['tracks'][0]['id']

    response = client.post(
        '/api/v1/reports',
        json={'track_id': track_id, 'reason': 'wrong_song'},
        headers={**device_headers, 'X-Forwarded-For': '203.0.113.100'},
    )
    assert response.status_code == 429
    assert response.json()['detail']['code'] == 'too_many_open_reports'


def test_rate_limit_per_ip_returns_429(client, device_headers):
    downloads, _data = client.app.state._test_app_dirs
    _make_mp3(downloads / 'Portishead - Roads-ratelimit.mp3')
    track_id = _library(client)['tracks'][0]['id']

    # Exceed the per-IP hourly limit by calling with a deterministic fake IP.
    # Use distinct track ids so each request counts, not duplicates.
    headers = {**device_headers, 'X-Forwarded-For': '203.0.113.50'}
    for i in range(30):
        client.post(
            '/api/v1/reports',
            json={'track_id': f'{track_id}-{i}', 'reason': 'other'},
            headers=headers,
        )
    limited = client.post(
        '/api/v1/reports',
        json={'track_id': f'{track_id}-30', 'reason': 'other'},
        headers=headers,
    )
    assert limited.status_code == 429
    assert limited.json()['detail']['code'] == 'too_many_reports'
    assert 'Retry-After' in limited.headers


def test_server_info_has_reports_capability(client):
    response = client.get('/api/server/info')
    assert response.status_code == 200
    assert response.json()['capabilities']['reports'] is True
