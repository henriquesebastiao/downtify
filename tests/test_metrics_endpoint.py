"""``GET /metrics`` on the real app: off until asked for, open or behind
its own token, and outside the sign-in rules either way."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from downtify import __version__
from downtify.core import diagnostics, metrics
from downtify.core import paths as core_paths
from downtify.services import state as app_state
from downtify.web import app as web_app

TOKEN = 's3cret-token'


def count(method: str, route: str, status: str) -> float:
    return (
        metrics.REGISTRY.get_sample_value(
            'http_server_request_duration_seconds_count',
            {
                'http_request_method': method,
                'http_route': route,
                'http_response_status_code': status,
            },
        )
        or 0.0
    )


@pytest.fixture
def build(tmp_path, monkeypatch):
    """Build the app in a scratch folder, with the given environment."""

    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html>Downtify</html>')
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', tmp_path / 'downloads')
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path / 'data')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    # build_app sets these on the shared state; put them back afterwards.
    for name in ('auth', 'activity', 'identity', 'downloader', 'settings'):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name)
        )
    monkeypatch.delenv('DOWNTIFY_METRICS', raising=False)
    monkeypatch.delenv('DOWNTIFY_METRICS_TOKEN', raising=False)

    def make(**env: str) -> TestClient:
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        return TestClient(web_app.build_app(), base_url='http://testserver')

    return make


@pytest.fixture
def client_on(build):
    return build(DOWNTIFY_METRICS='true')


def test_metrics_are_off_by_default(build):
    answer = build().get('/metrics')

    assert answer.status_code == 404
    assert answer.json() == {
        'detail': (
            'Metrics are off. Set DOWNTIFY_METRICS=true to turn them on.'
        )
    }


def test_nothing_is_timed_while_metrics_are_off(build):
    before = count('GET', '/api/health', '200')

    assert build().get('/api/health').status_code == 200

    assert count('GET', '/api/health', '200') == before


def test_the_page_is_served_without_signing_in(client_on):
    answer = client_on.get('/metrics')

    assert answer.status_code == 200
    assert answer.headers['content-type'].startswith('text/plain')
    assert answer.headers['cache-control'] == 'no-store'
    assert f'downtify_build_info{{version="{__version__}"}} 1.0' in answer.text


def test_the_page_shows_the_server_s_state(client_on):
    text = client_on.get('/metrics').text

    assert 'downtify_queue_jobs{status="queued"} 0.0' in text
    assert 'downtify_uptime_seconds ' in text
    assert 'downtify_websocket_clients 0.0' in text


def test_requests_show_up_under_their_route(client_on):
    before = count('GET', '/api/health', '200')

    assert client_on.get('/api/health').status_code == 200

    assert count('GET', '/api/health', '200') == before + 1
    assert 'http_route="/api/health"' in client_on.get('/metrics').text


def test_a_request_the_sign_in_check_turns_away_is_counted(client_on):
    before = count('GET', '/*', '401')

    assert client_on.get('/api/settings').status_code == 401

    assert count('GET', '/*', '401') == before + 1


def test_a_token_locks_the_page(build):
    client = build(DOWNTIFY_METRICS='true', DOWNTIFY_METRICS_TOKEN=TOKEN)

    refused = client.get('/metrics')

    assert refused.status_code == 401
    assert refused.headers['www-authenticate'] == (
        'Bearer realm="Downtify metrics"'
    )
    assert refused.json() == {
        'detail': 'Metrics need the token from DOWNTIFY_METRICS_TOKEN'
    }
    assert 'downtify_build_info' not in refused.text


@pytest.mark.parametrize(
    'header',
    ['Bearer wrong', 'Basic s3cret-token', 'Bearer s3crét-tokén'.encode()],
)
def test_a_wrong_token_is_refused(build, header):
    client = build(DOWNTIFY_METRICS='true', DOWNTIFY_METRICS_TOKEN=TOKEN)

    answer = client.get('/metrics', headers={'Authorization': header})

    assert answer.status_code == 401


def test_the_token_opens_the_page(build):
    client = build(DOWNTIFY_METRICS='true', DOWNTIFY_METRICS_TOKEN=TOKEN)

    answer = client.get(
        '/metrics', headers={'Authorization': f'Bearer {TOKEN}'}
    )

    assert answer.status_code == 200
    assert 'downtify_build_info' in answer.text


@pytest.mark.parametrize('encoding', ['utf-8', 'latin-1'])
def test_a_token_with_an_umlaut_opens_the_page(build, encoding):
    """Prometheus and curl send "ü" as UTF-8, some clients as Latin-1."""

    client = build(DOWNTIFY_METRICS='true', DOWNTIFY_METRICS_TOKEN='schlüssel')

    answer = client.get(
        '/metrics',
        headers={'Authorization': 'Bearer schlüssel'.encode(encoding)},
    )

    assert answer.status_code == 200


def test_the_web_app_still_loads(client_on):
    answer = client_on.get('/')

    assert answer.status_code == 200
    assert 'Downtify' in answer.text


def test_the_token_stays_out_of_exported_diagnostics():
    env = diagnostics.relevant_env({
        'DOWNTIFY_METRICS': 'true',
        'DOWNTIFY_METRICS_TOKEN': TOKEN,
    })

    assert env == {
        'DOWNTIFY_METRICS': 'true',
        'DOWNTIFY_METRICS_TOKEN': diagnostics.REMOVED,
    }
