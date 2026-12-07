"""Export diagnostics: the log file, the secret scrubber and the report
(downtify/core/log.py, downtify/core/diagnostics.py,
downtify/web/routes/diagnostics.py)."""

from __future__ import annotations

import copy
import re
from datetime import datetime
from pathlib import Path

import pytest
from loguru import logger

from downtify.core import diagnostics, log
from downtify.integrations import notifications
from downtify.services.settings import DEFAULT_SETTINGS


@pytest.fixture
def restore_logging():
    yield
    logger.remove()


def test_setup_logging_writes_file(tmp_path: Path, restore_logging) -> None:
    path = log.setup_logging('INFO', tmp_path)

    assert path == tmp_path / 'logs' / 'downtify.log'
    logger.info('hello /stream?token=abc123')
    logger.complete()
    text = path.read_text(encoding='utf-8')
    assert 'hello /stream?token=<redacted>' in text
    assert 'abc123' not in text
    assert '\x1b[' not in text


def test_setup_logging_unwritable_dir_keeps_running(
    tmp_path: Path, restore_logging
) -> None:
    not_a_folder = tmp_path / 'file'
    not_a_folder.write_text('x')

    assert log.setup_logging('INFO', not_a_folder) is None
    logger.info('still logging')


# ── Scrubbing ───────────────────────────────────────────────────────────

REMOVED = diagnostics.REMOVED


def _settings() -> dict:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings['slskd'].update(
        base_url='http://192.168.0.5:5030', api_key='SLSKDKEY123'
    )
    settings['navidrome'].update(
        url='http://192.168.0.5:4533',
        username='alice',
        password='NDPASS999',
        admin_password='ADMINPW77',
    )
    return settings


def _notifications() -> dict:
    cfg = copy.deepcopy(notifications.DEFAULTS)
    cfg['channels']['discord'].update(
        enabled=True,
        webhook_url='https://discord.com/api/webhooks/1234/HOOKSECRET',
        bot_token='BOTTOKEN0001',
    )
    cfg['channels']['ntfy']['token'] = 'NTFYTOKEN01'
    cfg['channels']['gotify']['token'] = 'GOTIFYTOKEN1'
    cfg['channels']['webhook']['url'] = (
        'https://hooks.example/abc?k=PRIVATEHOOK'
    )
    return cfg


def test_settings_secrets_removed() -> None:
    out = diagnostics.scrub_mapping(_settings())

    assert out['slskd']['api_key'] == REMOVED
    assert out['navidrome']['password'] == REMOVED
    assert out['navidrome']['admin_password'] == REMOVED
    assert out['navidrome']['username'] == 'alice'
    assert out['navidrome']['url'] == 'http://192.168.0.5:4533'
    assert out['slskd']['base_url'] == 'http://192.168.0.5:5030'
    assert not out['navidrome']['admin_username']


def test_empty_secret_stays_empty() -> None:
    out = diagnostics.scrub_mapping(copy.deepcopy(DEFAULT_SETTINGS))

    assert not out['slskd']['api_key']
    assert not out['navidrome']['password']


def test_notification_secrets_removed() -> None:
    out = diagnostics.scrub_mapping(_notifications())
    channels = out['channels']

    assert channels['discord']['webhook_url'] == REMOVED
    assert channels['discord']['bot_token'] == REMOVED
    assert channels['ntfy']['token'] == REMOVED
    assert channels['gotify']['token'] == REMOVED
    assert channels['webhook']['url'] == REMOVED
    assert channels['discord']['enabled'] is True
    assert (
        channels['discord']['events']
        == (notifications.DEFAULTS['channels']['discord']['events'])
    )


def test_email_removed() -> None:
    text = diagnostics.scrub_text('signed in as someone@example.com today')

    assert 'someone@example.com' not in text
    assert 'signed in as' in text


def test_discord_webhook_url_in_text_removed() -> None:
    text = diagnostics.scrub_text(
        'POST https://discord.com/api/webhooks/987/SECRETPART failed'
    )

    assert 'SECRETPART' not in text
    assert '987' not in text
    assert 'failed' in text


def test_bearer_removed() -> None:
    text = diagnostics.scrub_text('Authorization: Bearer eyJabc.def.ghi')

    assert 'eyJabc' not in text


def test_url_credentials_removed_host_kept() -> None:
    text = diagnostics.scrub_text(
        'proxy http://user:pw1234@proxy.lan:8080 '
        'db postgresql://dt:dbpass99@db:5432/downtify'
    )

    assert 'pw1234' not in text
    assert 'dbpass99' not in text
    assert 'proxy.lan:8080' in text
    assert 'db:5432/downtify' in text


def test_key_value_pairs_removed() -> None:
    text = diagnostics.scrub_text(
        'slskd answered api_key=abcdef123 and token: zzz999yyy, '
        'path=/music/Artist'
    )

    assert 'abcdef123' not in text
    assert 'zzz999yyy' not in text
    assert 'api_key=' in text
    assert 'path=/music/Artist' in text


def test_query_secrets_removed() -> None:
    text = diagnostics.scrub_text('GET /a?apikey=SECRETQ&name=Song')

    assert 'SECRETQ' not in text
    assert 'name=Song' in text


def test_live_secret_in_log_line_removed() -> None:
    secrets = diagnostics.live_secrets(_settings(), _notifications(), {})
    text = diagnostics.scrub_text(
        'slskd said: invalid key SLSKDKEY123 for user alice', secrets
    )

    assert 'SLSKDKEY123' not in text
    assert 'alice' in text


def test_short_secret_values_not_replaced_everywhere() -> None:
    settings = _settings()
    settings['navidrome']['password'] = 'abc'
    secrets = diagnostics.live_secrets(settings, {}, {})

    assert 'abc' not in secrets
    assert 'abc' in diagnostics.scrub_text('track abc.mp3', secrets)


def test_live_secrets_include_env() -> None:
    secrets = diagnostics.live_secrets(
        {}, {}, {'POSTGRES_PASSWORD': 'PGPASS1234', 'HOST': '0.0.0.0'}
    )

    assert 'PGPASS1234' in secrets
    assert '0.0.0.0' not in secrets


_SECRET_PATH = re.compile(r'pass|secret|token|key|cookie|webhook|arl', re.I)


def _string_leaves(obj, path=()):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from _string_leaves(value, (*path, str(key)))
    elif isinstance(obj, str):
        yield path


def _set(obj, path, value):
    for key in path[:-1]:
        obj = obj[key]
    obj[path[-1]] = value


def _get(obj, path):
    for key in path:
        obj = obj[key]
    return obj


@pytest.mark.parametrize(
    'defaults',
    [DEFAULT_SETTINGS, notifications.DEFAULTS],
    ids=['settings', 'notifications'],
)
def test_every_secret_looking_default_is_scrubbed(defaults) -> None:
    data = copy.deepcopy(defaults)
    secret_paths = [
        path
        for path in _string_leaves(data)
        if _SECRET_PATH.search(path[-1])
        or (len(path) >= 2 and path[-2] == 'webhook' and path[-1] == 'url')
    ]
    for path in secret_paths:
        _set(data, path, 'X' * 12)

    out = diagnostics.scrub_mapping(data)

    assert secret_paths
    for path in secret_paths:
        assert _get(out, path) == REMOVED, path


# ── The report ──────────────────────────────────────────────────────────


def _report(tmp_path: Path, env=None, system=None) -> str:
    return diagnostics.build_report(
        settings=_settings(),
        notifications=_notifications(),
        env=env or {},
        data_dir=tmp_path,
        download_dir=tmp_path,
        system=system or {'Downtify': '3.15.0'},
    )


def test_export_without_log_file(tmp_path: Path) -> None:
    assert 'No log file yet' in _report(tmp_path)


def test_report_has_no_seeded_secrets(tmp_path: Path) -> None:
    logs = tmp_path / 'logs'
    logs.mkdir()
    (logs / 'downtify.log').write_text(
        'ERROR slskd 401 with key SLSKDKEY123\n'
        'navidrome login NDPASS999 failed for alice\n',
        encoding='utf-8',
    )

    text = _report(tmp_path, env={'POSTGRES_PASSWORD': 'PGPASS1234'})

    for secret in (
        'SLSKDKEY123',
        'NDPASS999',
        'ADMINPW77',
        'HOOKSECRET',
        'BOTTOKEN0001',
        'NTFYTOKEN01',
        'GOTIFYTOKEN1',
        'PRIVATEHOOK',
        'PGPASS1234',
    ):
        assert secret not in text, secret
    assert 'navidrome login' in text
    assert 'alice' in text


def test_report_sections_in_order(tmp_path: Path) -> None:
    text = _report(tmp_path)
    headings = [
        '## System',
        '## Features',
        '## Settings',
        '## Notifications',
        '## Environment',
        '## Recent log lines',
    ]
    positions = [text.index(h) for h in headings]

    assert positions == sorted(positions)
    assert 'check' in text[: positions[0]].lower()
    assert 'removed' in text[: positions[0]].lower()


def test_env_only_relevant_names() -> None:
    env = diagnostics.relevant_env({
        'HOME': '/root',
        'PATH': '/usr/bin',
        'DOWNTIFY_PROXY': 'http://u:proxypw@proxy:3128',
        'DATABASE_DIR': '/data',
        'DOWNLOAD_DIR': '/downloads',
        'YTDLP_DIR': '/data/ytdlp',
        'HOST': '0.0.0.0',
        'PORT': '8000',
        'TZ': 'America/New_York',
        'POSTGRES_PASSWORD': 'PGPASS1234',
        'POSTGRES_HOST': 'db',
        'DATABASE_URL': 'postgresql://dt:dbpass99@db/downtify',
        'DOWNTIFY_YT_PO_TOKEN': 'POTOKEN12345',
    })

    assert 'HOME' not in env
    assert 'PATH' not in env
    assert env['DATABASE_DIR'] == '/data'
    assert env['TZ'] == 'America/New_York'
    assert env['POSTGRES_HOST'] == 'db'
    assert env['POSTGRES_PASSWORD'] == REMOVED
    assert env['DOWNTIFY_YT_PO_TOKEN'] == REMOVED
    assert 'dbpass99' not in env['DATABASE_URL']
    assert 'db/downtify' in env['DATABASE_URL']
    assert 'proxypw' not in env['DOWNTIFY_PROXY']


def test_log_tail_spans_rotated_file(tmp_path: Path) -> None:
    logs = tmp_path / 'logs'
    logs.mkdir()
    older = logs / 'downtify.2026-12-06_10-00-00_000000.log'
    older.write_bytes(''.join(f'old line {i}\n' for i in range(50)).encode())
    (logs / 'downtify.log').write_bytes(
        ''.join(f'new line {i}\n' for i in range(5)).encode()
    )

    tail = diagnostics.read_log_tail(tmp_path, limit=200)

    assert tail is not None
    assert tail.endswith('new line 4\n')
    assert 'old line 49' in tail
    assert 'old line 0\n' not in tail
    assert tail.startswith('old line')
    assert len(tail.encode()) <= 200


def test_filename() -> None:
    assert (
        diagnostics.filename(datetime(2026, 12, 7, 9, 5, 3))
        == 'downtify-diagnostics-20261207-090503.txt'
    )


# ── The route ───────────────────────────────────────────────────────────


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from downtify.core import paths as core_paths  # noqa: PLC0415
    from downtify.services import state as app_state  # noqa: PLC0415
    from downtify.web import app as web_app  # noqa: PLC0415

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
    client = TestClient(web_app.build_app(), base_url='http://testserver')
    response = client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    assert response.status_code == 200, response.text
    return client


def test_export_route_returns_attachment(client, monkeypatch) -> None:
    from downtify.services import state as app_state  # noqa: PLC0415

    app_state.state.settings['slskd']['api_key'] = 'SLSKDKEY123'
    monkeypatch.setenv('POSTGRES_PASSWORD', 'PGPASS1234')

    response = client.get('/api/diagnostics/export')

    assert response.status_code == 200, response.text
    assert response.headers['content-type'].startswith('text/plain')
    disposition = response.headers['content-disposition']
    assert disposition.startswith(
        'attachment; filename="downtify-diagnostics-'
    )
    assert disposition.endswith('.txt"')
    assert '## System' in response.text
    assert 'SLSKDKEY123' not in response.text
    assert 'PGPASS1234' not in response.text


def test_export_route_is_admin_only() -> None:
    from downtify.auth.core import ADMIN, rule_for  # noqa: PLC0415

    assert rule_for('GET', '/api/diagnostics/export') == ADMIN


# ── Review fixes ────────────────────────────────────────────────────────


def test_log_file_has_no_local_values_from_tracebacks(
    tmp_path: Path, restore_logging
) -> None:
    path = log.setup_logging('INFO', tmp_path)

    def connect():
        acoustid_key = 'LocalSecret98765'
        raise RuntimeError('refused ' + acoustid_key[:0])

    try:
        connect()
    except RuntimeError:
        logger.exception('connect failed')
    logger.complete()
    text = path.read_text(encoding='utf-8')

    assert 'connect failed' in text
    assert 'RuntimeError' in text
    assert 'LocalSecret98765' not in text


def test_subsonic_url_credentials_removed() -> None:
    text = diagnostics.scrub_text(
        'ping failed http://nas:4533/rest/ping.view?u=alice&t=5f4dcc3b5aa7'
        '&s=abc123&v=1.16.1&c=Downtify err=timeout\n'
        'GET /rest/getSong?u=alice&p=enc:73656372657432&v=1.16.1&id=7\n'
        'search ?s=queen&q=x'
    )

    assert '5f4dcc3b5aa7' not in text
    assert 'abc123' not in text
    assert '73656372657432' not in text
    assert 'u=alice' in text
    assert 'id=7' in text
    assert '?s=queen' in text


def test_subsonic_credentials_masked_in_log_lines(
    tmp_path: Path, restore_logging
) -> None:
    path = log.setup_logging('INFO', tmp_path)
    logger.info('GET /rest/ping?u=bob&t=deadbeef42&s=salt99')
    logger.complete()

    text = path.read_text(encoding='utf-8')
    assert 'deadbeef42' not in text
    assert 'salt99' not in text


def test_live_secret_removed_before_patterns_change_it() -> None:
    secret = 'pw&token=abc12345'
    text = diagnostics.scrub_text(f'login with {secret} failed', [secret])

    assert 'pw&' not in text
    assert 'abc12345' not in text


def test_ntfy_topic_removed() -> None:
    out = diagnostics.scrub_mapping(_notifications())
    assert not out['channels']['ntfy']['topic']
    cfg = _notifications()
    cfg['channels']['ntfy']['topic'] = 'my-private-topic'

    out = diagnostics.scrub_mapping(cfg)

    assert out['channels']['ntfy']['topic'] == REMOVED
    assert out['channels']['ntfy']['server'] == 'https://ntfy.sh'


def test_extra_secrets_and_features_in_report(tmp_path: Path) -> None:
    logs = tmp_path / 'logs'
    logs.mkdir()
    (logs / 'downtify.log').write_text('acoustid said ACOUSTIDKEY42 bad\n')

    text = diagnostics.build_report(
        settings=_settings(),
        notifications=_notifications(),
        env={},
        data_dir=tmp_path,
        download_dir=tmp_path,
        system={},
        extra_secrets=['ACOUSTIDKEY42'],
        extra_features={'YouTube cookies loaded': True},
    )

    assert 'ACOUSTIDKEY42' not in text
    assert '- YouTube cookies loaded: True' in text


# ── Leftovers from the review ───────────────────────────────────────────


@pytest.mark.parametrize('scheme', ['Bot', 'Token', 'Bearer', 'Basic'])
def test_authorization_schemes_removed(scheme: str) -> None:
    text = diagnostics.scrub_text(
        f'Authorization: {scheme} MTAxNzE2.abc-DEF_123'
    )

    assert 'MTAxNzE2' not in text
    assert scheme in text


def test_common_word_password_keeps_the_word_elsewhere() -> None:
    secrets = ['downtify']
    text = diagnostics.scrub_text(
        'INFO | downtify.web.app - started in /data/downtify/logs\n'
        'navidrome login with password downtify failed\n'
        'GET /rest/ping?u=bob&x=downtify&v=1\n'
        'the password was downtify.',
        secrets,
    )

    assert 'downtify.web.app' in text
    assert '/data/downtify/logs' in text
    assert 'password downtify failed' not in text
    assert 'x=downtify&' not in text
    assert 'was downtify.' not in text


def test_password_with_digits_removed_everywhere() -> None:
    text = diagnostics.scrub_text('path /music/Hunter2pass/x', ['Hunter2pass'])

    assert 'Hunter2pass' not in text


def test_user_at_host_without_password_keeps_host() -> None:
    text = diagnostics.scrub_text(
        'proxy http://alice@nas.example.com:3128 mail bob@example.com'
    )

    assert 'http://alice@nas.example.com:3128' in text
    assert 'bob@example.com' not in text


def test_export_is_not_cached(client) -> None:
    response = client.get('/api/diagnostics/export')

    assert response.headers['cache-control'] == 'no-store'


@pytest.mark.parametrize(
    ('mode', 'has_file'),
    [('web', True), ('auth-reset', False), ('db-migrate', False)],
)
def test_only_the_server_writes_the_log_file(
    mode: str, has_file: bool
) -> None:
    from downtify import cli  # noqa: PLC0415
    from downtify.core import paths  # noqa: PLC0415

    expected = paths.DATABASE_DIR if has_file else None
    assert cli.log_dir_for(mode) == expected
