"""Sign-in, paired devices, pairing codes, signed URLs and the middleware
that enforces them (downtify/auth/core.py, downtify/web/routes/auth.py). Accounts
themselves are tests/test_users.py."""

from __future__ import annotations

import base64
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from ipaddress import ip_network
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute, APIWebSocketRoute
from joserfc import jwt
from joserfc.jwk import RSAKey
from starlette.routing import Mount, Route
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from downtify.auth import core as auth
from downtify.auth.core import (
    ADMIN,
    CLIENT,
    PUBLIC,
    SESSION_COOKIE,
    USER,
    AuthStore,
    PairingStore,
    Principal,
    RateLimiter,
    TicketStore,
    allows,
    classify,
    client_ip,
    normalize_pairing_code,
    rule_for,
)
from downtify.auth.oidc import OIDCConfig, OIDCProvider
from downtify.auth.users import hash_password, verify_password
from downtify.core import paths as core_paths
from downtify.core.server_identity import ServerIdentity
from downtify.monitor.core import KIND_ARTIST, PlaylistMonitorDB
from downtify.services import state as app_state
from downtify.web import app as web_app
from downtify.web import routers
from downtify.web.routes import accounts as account_routes
from downtify.web.routes import auth as auth_routes
from downtify.web.routes import download_policy as download_policy_routes
from downtify.web.routes import mobile as mobile_routes
from downtify.web.routes import monitor as monitor_routes
from downtify.web.routes import notifications as notification_routes
from downtify.web.routes import trash as trash_routes
from downtify.web.routes import wanted as wanted_routes

PASSWORD = 'correct horse battery'
DEFAULT = {'username': 'admin', 'password': 'downtify'}


def _store(tmp_path: Path, **kw: Any) -> AuthStore:
    return AuthStore(tmp_path / 'auth.db', tmp_path / '.secret', **kw)


def _admin_id(store: AuthStore) -> int:
    return store.users.by_username('admin')['id']


# ── passwords ───────────────────────────────────────────────────────────


def test_password_hash_round_trip_and_salt():
    first = hash_password(PASSWORD)
    second = hash_password(PASSWORD)

    assert first != second  # salted
    assert first.startswith('scrypt$')
    assert verify_password(PASSWORD, first)
    assert not verify_password('wrong password', first)
    assert not verify_password(PASSWORD, 'garbage')


# ── sessions ────────────────────────────────────────────────────────────


def test_sessions_belong_to_a_user(tmp_path):
    store = _store(tmp_path)
    admin = _admin_id(store)
    token = store.create_session(admin, '1.2.3.4', 'Firefox')

    assert store.session_user(token)['username'] == 'admin'
    assert store.session_user(token + 'x') is None
    assert store.session_user('') is None
    store.end_session(token)
    assert store.session_user(token) is None


def test_an_expired_session_is_gone(tmp_path):
    store = _store(tmp_path)
    token = store.create_session(_admin_id(store))
    with store._connect() as conn:
        conn.execute(
            "UPDATE auth_sessions SET expires_at = '2000-01-01T00:00:00+00:00'"
        )
    assert store.session_user(token) is None


def test_a_deleted_users_session_is_gone(tmp_path):
    store = _store(tmp_path)
    user = store.users.create('maria', PASSWORD)
    token = store.create_session(user['id'])
    store.users.delete(user['id'])
    assert store.session_user(token) is None


def test_end_user_sessions_can_keep_one(tmp_path):
    store = _store(tmp_path)
    admin = _admin_id(store)
    keep = store.create_session(admin)
    other = store.create_session(admin)
    user = store.users.create('maria', PASSWORD)
    theirs = store.create_session(user['id'])

    assert store.end_user_sessions(admin, keep) == 1
    assert store.session_user(keep)
    assert store.session_user(other) is None
    assert store.session_user(theirs)


def test_reset_restores_the_default_admin(tmp_path):
    store = _store(tmp_path)
    admin = _admin_id(store)
    store.users.set_password(admin, PASSWORD)
    session = store.create_session(admin)
    device, token = store.create_device('Pixel', user_id=admin)

    store.reset()

    assert store.users.authenticate('admin', 'downtify')['role'] == 'admin'
    assert store.users.get(admin)['default_password']
    assert store.session_user(session) is None
    assert store.verify_device_token(token)['id'] == device['id']


# ── devices ─────────────────────────────────────────────────────────────


def test_device_token_round_trip(tmp_path):
    store = _store(tmp_path)
    admin = _admin_id(store)
    device, token = store.create_device(
        '  Pixel   8 ', 'android', '10.0.0.5', admin
    )

    assert re.fullmatch(r'dtfy_[a-z2-9]{12}_[A-Za-z0-9_-]{43}', token)
    assert device['name'] == 'Pixel 8'
    assert device['username'] == 'admin'
    assert store.verify_device_token(token, '10.0.0.6') == {
        'id': device['id'],
        'name': 'Pixel 8',
        'user_id': admin,
        'username': 'admin',
        'role': 'admin',
    }
    # Only a hash is stored.
    with store._connect() as conn:
        stored = conn.execute('SELECT token_hash FROM auth_devices').fetchone()
    secret = token.removeprefix(auth.TOKEN_PREFIX + device['id'] + '_')
    assert secret not in stored['token_hash']


def test_a_revoked_token_fails(tmp_path):
    store = _store(tmp_path)
    device, token = store.create_device('Pixel', user_id=1)

    assert store.revoke_device(device['id'])
    assert store.verify_device_token(token) is None
    assert store.list_devices() == []
    assert not store.revoke_device(device['id'])


@pytest.mark.parametrize(
    'bad',
    [
        '',
        'dtfy_',
        'Bearer x',
        'dtfy_aaaaaaaaaaaa_short',
        'dtfy_UPPERCASE12_x' * 3,
    ],
)
def test_malformed_tokens_fail(tmp_path, bad):
    assert _store(tmp_path).verify_device_token(bad) is None


def test_a_wrong_secret_for_a_real_device_fails(tmp_path):
    store = _store(tmp_path)
    _device, token = store.create_device('Pixel', user_id=1)
    forged = token[:-4] + ('AAAA' if not token.endswith('AAAA') else 'BBBB')
    assert store.verify_device_token(forged) is None


def test_a_deleted_users_devices_stop_working(tmp_path):
    store = _store(tmp_path)
    user = store.users.create('maria', PASSWORD)
    _device, token = store.create_device('Pixel', user_id=user['id'])
    assert store.verify_device_token(token)['username'] == 'maria'
    store.users.delete(user['id'])
    assert store.verify_device_token(token) is None


def test_devices_are_listed_per_user(tmp_path):
    store = _store(tmp_path)
    user = store.users.create('maria', PASSWORD)
    store.create_device('Admin phone', user_id=1)
    store.create_device('Maria phone', user_id=user['id'])

    assert [d['name'] for d in store.list_devices(user['id'])] == [
        'Maria phone'
    ]
    assert len(store.list_devices()) == 2


def test_revoke_user_signs_one_user_out_everywhere(tmp_path):
    store = _store(tmp_path)
    user = store.users.create('maria', PASSWORD)
    device, token = store.create_device('Pixel', user_id=user['id'])
    _other, admin_token = store.create_device('Admin', user_id=1)
    session = store.create_session(user['id'])

    assert store.revoke_user(user['id']) == [device['id']]
    assert store.verify_device_token(token) is None
    assert store.session_user(session) is None
    assert store.verify_device_token(admin_token)


def test_revoke_everything(tmp_path):
    store = _store(tmp_path)
    device, token = store.create_device('Pixel', user_id=1)
    session = store.create_session(1)
    url = store.signer.sign_url('/cover', device_id=device['id'])

    store.revoke_everything()

    assert store.verify_device_token(token) is None
    assert store.session_user(session) is None
    path, query = url.split('?')
    assert store.signer.verify_signed('GET', path, query) is None


# ── pairing ─────────────────────────────────────────────────────────────


@pytest.fixture
def auth_clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [1000.0]
    monkeypatch.setattr(
        auth,
        'time',
        SimpleNamespace(monotonic=lambda: now[0], time=time.time),
    )
    return now


@contextmanager
def _advancing_lock(clock: list[float], elapsed: float) -> Iterator[None]:
    # Model time passing between requesting a lock and acquiring it.
    clock[0] += elapsed
    yield


def _temporary_credential(
    store: PairingStore | TicketStore,
) -> tuple[str, str | Principal]:
    if isinstance(store, PairingStore):
        started = store.create(7)
        return started['code'], started['pairing_id']
    principal = Principal('device', CLIENT, 'abc', 1, 'admin', 'admin')
    return store.create(principal), principal


def test_pairing_code_is_single_use():
    pairing = PairingStore()
    started = pairing.create(7)
    assert pairing.owner(started['pairing_id']) == 7

    assert re.fullmatch(r'[0-9A-Z]{4}-[0-9A-Z]{4}', started['code'])
    assert pairing.status(started['pairing_id'])['status'] == 'pending'
    assert pairing.claim(started['code'].lower()) == started['pairing_id']
    assert pairing.claim(started['code']) is None
    pairing.complete(started['pairing_id'], {'id': 'dev'})
    assert pairing.status(started['pairing_id']) == {
        'status': 'paired',
        'device': {'id': 'dev'},
    }


def test_pairing_code_expires(auth_clock: list[float]) -> None:
    pairing = PairingStore(ttl_seconds=0)
    started = pairing.create()

    assert pairing.claim(started['code']) is None
    assert pairing.status(started['pairing_id'])['status'] == 'expired'


@pytest.mark.parametrize('store_type', [PairingStore, TicketStore])
@pytest.mark.parametrize(
    ('elapsed', 'valid'),
    [(29.999, True), (30.0, False), (30.001, False)],
)
def test_temporary_credentials_expire_at_the_deadline(
    auth_clock: list[float],
    store_type: type[PairingStore] | type[TicketStore],
    elapsed: float,
    valid: bool,
) -> None:
    store = store_type(ttl_seconds=30)
    credential, expected = _temporary_credential(store)
    auth_clock[0] += elapsed

    assert store.claim(credential) == (expected if valid else None)
    assert store.claim(credential) is None


@pytest.mark.parametrize('elapsed', [30.0, 30.001])
def test_pairing_status_expires_at_the_deadline(
    auth_clock: list[float], elapsed: float
) -> None:
    pairing = PairingStore(ttl_seconds=30)
    started = pairing.create(7)
    assert pairing.status(started['pairing_id']) == {
        'status': 'pending',
        'expires_in': 30,
    }
    auth_clock[0] += elapsed

    assert pairing.status(started['pairing_id']) == {'status': 'expired'}
    assert pairing.owner(started['pairing_id']) is None


def test_starting_a_pairing_prunes_sessions_at_their_deadline(
    auth_clock: list[float],
) -> None:
    pairing = PairingStore(ttl_seconds=30)
    expired = pairing.create(7)
    auth_clock[0] += 30
    current = pairing.create(8)

    assert pairing.owner(expired['pairing_id']) is None
    assert pairing.owner(current['pairing_id']) == 8
    assert pairing.status(current['pairing_id'])['expires_in'] == 30


@pytest.mark.parametrize(
    ('elapsed', 'status'),
    [
        (30.0, 'paired'),
        (89.999, 'paired'),
        (90.0, 'expired'),
        (90.001, 'expired'),
    ],
)
def test_completed_pairing_retains_its_result_for_the_existing_grace_period(
    auth_clock: list[float], elapsed: float, status: str
) -> None:
    pairing = PairingStore(ttl_seconds=30)
    started = pairing.create()
    assert pairing.claim(started['code']) == started['pairing_id']
    pairing.complete(started['pairing_id'], {'id': 'dev'})
    auth_clock[0] += elapsed

    assert pairing.claim(started['code']) is None
    result = pairing.status(started['pairing_id'])
    assert result == (
        {'status': 'paired', 'device': {'id': 'dev'}}
        if status == 'paired'
        else {'status': 'expired'}
    )


@pytest.mark.parametrize('operation', ['claim', 'status'])
def test_pairing_rechecks_time_after_waiting_for_the_lock(
    auth_clock: list[float],
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    pairing = PairingStore(ttl_seconds=30)
    started = pairing.create()
    monkeypatch.setattr(pairing, '_lock', _advancing_lock(auth_clock, 31))

    if operation == 'claim':
        assert pairing.claim(started['code']) is None
    else:
        assert pairing.status(started['pairing_id']) == {'status': 'expired'}


@pytest.mark.parametrize('store_type', [PairingStore, TicketStore])
def test_issued_credentials_get_the_full_ttl_after_waiting_for_the_lock(
    auth_clock: list[float],
    monkeypatch: pytest.MonkeyPatch,
    store_type: type[PairingStore] | type[TicketStore],
) -> None:
    store = store_type(ttl_seconds=30)
    original_lock = store._lock
    monkeypatch.setattr(store, '_lock', _advancing_lock(auth_clock, 10))
    credential, expected = _temporary_credential(store)
    monkeypatch.setattr(store, '_lock', original_lock)
    auth_clock[0] += 29.999

    assert store.claim(credential) == expected


@pytest.mark.parametrize('store_type', [PairingStore, TicketStore])
def test_temporary_credentials_are_single_use_under_concurrent_claims(
    auth_clock: list[float],
    store_type: type[PairingStore] | type[TicketStore],
) -> None:
    store = store_type()
    credential, expected = _temporary_credential(store)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(store.claim, [credential] * 8))

    assert results.count(expected) == 1
    assert results.count(None) == 7


def test_pairing_code_typing_is_forgiving():
    assert normalize_pairing_code('k7qm-2xpd') == 'K7QM2XPD'
    assert normalize_pairing_code('K7QM 2XPO') == 'K7QM2XP0'
    assert not normalize_pairing_code('K7QM')
    assert not normalize_pairing_code(None)


def test_a_cancelled_pairing_cannot_be_claimed():
    pairing = PairingStore()
    started = pairing.create()
    pairing.cancel(started['pairing_id'])
    assert pairing.claim(started['code']) is None


# ── tickets and rate limits ─────────────────────────────────────────────


def test_ws_ticket_is_single_use_and_expires(
    auth_clock: list[float],
) -> None:
    tickets = TicketStore()
    principal = Principal('device', CLIENT, 'abc', 1, 'admin', 'admin')
    ticket = tickets.create(principal)
    assert tickets.claim(ticket) == principal
    assert tickets.claim(ticket) is None

    short = TicketStore(ttl_seconds=0)
    old = short.create(principal)
    assert short.claim(old) is None


def test_issuing_a_ticket_prunes_tickets_at_their_deadline(
    auth_clock: list[float],
) -> None:
    tickets = TicketStore(ttl_seconds=30)
    _temporary_credential(tickets)
    auth_clock[0] += 30
    current, expected = _temporary_credential(tickets)

    assert len(tickets._tickets) == 1
    assert tickets.claim(current) == expected


def test_rate_limiting_kicks_in_and_resets():
    limiter = RateLimiter(limit=3, window=60)
    for _ in range(3):
        assert limiter.retry_after('ip') == 0
        limiter.fail('ip')
    assert limiter.retry_after('ip') > 0
    assert limiter.retry_after('other') == 0
    limiter.reset('ip')
    assert limiter.retry_after('ip') == 0


def test_x_forwarded_for_only_from_a_trusted_proxy():
    scope = {
        'client': ('10.0.0.2', 1234),
        'headers': [(b'x-forwarded-for', b'203.0.113.9, 10.0.0.2')],
    }
    assert client_ip(scope, []) == '10.0.0.2'
    assert client_ip(scope, [ip_network('10.0.0.0/8')]) == '203.0.113.9'
    scope['client'] = ('198.51.100.1', 1)
    assert client_ip(scope, [ip_network('10.0.0.0/8')]) == '198.51.100.1'


# ── signed URLs ─────────────────────────────────────────────────────────


def _signed(store, device_id, path='/api/v1/tracks/t1/stream', **kw):
    url = store.signer.sign_url(
        path,
        [('format', 'opus'), ('bitrate', '160')],
        device_id=device_id,
        **kw,
    )
    parts = urlsplit(url)
    return parts.path, parts.query


def test_signed_url_round_trip(tmp_path):
    store = _store(tmp_path)
    device, _token = store.create_device('Cast', user_id=1)
    path, query = _signed(store, device['id'])

    assert store.signer.verify_signed('GET', path, query) == device['id']
    assert store.signer.verify_signed('HEAD', path, query) == device['id']
    assert store.signer.verify_signed('POST', path, query) is None


@pytest.mark.parametrize(
    'tamper',
    [
        lambda p, q: (p.replace('t1', 't2'), q),
        lambda p, q: (p, q.replace('bitrate=160', 'bitrate=320')),
        lambda p, q: (p, q + '&extra=1'),
        lambda p, q: (p, re.sub(r'sig=[^&]+', 'sig=AAAA', q)),
        lambda p, q: (p, re.sub(r'exp=\d+', 'exp=9999999999', q)),
    ],
)
def test_signature_tampering_fails(tmp_path, tamper):
    store = _store(tmp_path)
    device, _token = store.create_device('Cast', user_id=1)
    path, query = tamper(*_signed(store, device['id']))

    assert store.signer.verify_signed('GET', path, query) is None


def test_an_expired_signed_url_fails(tmp_path):
    store = _store(tmp_path)
    device, _token = store.create_device('Cast', user_id=1)
    path, query = _signed(store, device['id'], ttl=1)
    query = re.sub(r'exp=\d+', f'exp={int(time.time()) - 5}', query)
    assert store.signer.verify_signed('GET', path, query) is None


def test_a_revoked_device_voids_its_signed_urls(tmp_path):
    store = _store(tmp_path)
    device, _token = store.create_device('Cast', user_id=1)
    path, query = _signed(store, device['id'])
    store.revoke_device(device['id'])
    assert store.signer.verify_signed('GET', path, query) is None


def test_the_signing_key_is_private_and_kept(tmp_path):
    store = _store(tmp_path)
    device, _token = store.create_device('Cast', user_id=1)
    path, query = _signed(store, device['id'])

    assert (tmp_path / '.secret').stat().st_mode & 0o077 == 0
    reopened = _store(tmp_path)
    assert reopened.signer.verify_signed('GET', path, query) == device['id']


# ── route classification ────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('method', 'path', 'scope'),
    [
        ('GET', '/', PUBLIC),
        ('GET', '/library/albums', PUBLIC),
        ('GET', '/assets/index.js', PUBLIC),
        ('GET', '/api/server/info', PUBLIC),
        ('POST', '/api/auth/pair', PUBLIC),
        ('POST', '/api/auth/token', PUBLIC),
        ('POST', '/api/auth/pairing', USER),
        ('GET', '/api/auth/devices', USER),
        ('DELETE', '/api/auth/devices/abc', USER),
        ('POST', '/api/auth/revoke-all', ADMIN),
        ('POST', '/api/auth/ws-ticket', CLIENT),
        ('GET', '/api/me', CLIENT),
        ('PUT', '/api/me/password', USER),
        ('PUT', '/api/me/preferences', USER),
        ('GET', '/api/users', ADMIN),
        ('DELETE', '/api/users/3', ADMIN),
        ('GET', '/api/activity', ADMIN),
        ('GET', '/api/activity/now', ADMIN),
        ('POST', '/api/activity/playback', CLIENT),
        ('GET', '/api/playback/sessions', CLIENT),
        ('POST', '/api/playback/transfer', CLIENT),
        ('GET', '/api/settings', ADMIN),
        ('GET', '/api/fs/dirs', ADMIN),
        ('POST', '/api/cookies', ADMIN),
        ('POST', '/api/cookies/check', ADMIN),
        ('POST', '/api/proxy/test', ADMIN),
        ('DELETE', '/delete', USER),
        ('DELETE', '/delete/batch', USER),
        ('DELETE', '/api/queue', USER),
        ('DELETE', '/api/queue/item', USER),
        ('POST', '/api/likes/clear', USER),
        ('POST', '/api/download/csv', USER),
        ('POST', '/api/playlist/m3u', USER),
        ('POST', '/api/playlists/incomplete/download-missing', USER),
        ('DELETE', '/api/playlists/batches/abc', USER),
        ('DELETE', '/api/library/playlist', USER),
        ('POST', '/api/library/playlists', USER),
        ('POST', '/api/library/archive', USER),
        ('DELETE', '/api/discover/listens', USER),
        ('GET', '/openapi.json', ADMIN),
        ('GET', '/tracks', CLIENT),
        ('GET', '/downloads/Artist - Song.mp3', CLIENT),
        ('GET', '/media/slskd/x.flac', CLIENT),
        ('POST', '/api/download/url', CLIENT),
        ('GET', '/api/discover/chart', CLIENT),
        ('POST', '/api/discover/collections/deezer', CLIENT),
        ('POST', '/api/discover/collections/spotify', CLIENT),
        ('POST', '/api/discover/collections/other', ADMIN),
        ('GET', '/api/finder/search', CLIENT),
        ('GET', '/api/finder/albums/track_counts', CLIENT),
        ('GET', '/api/finder/artist/songs', CLIENT),
        ('GET', '/api/similar/tracks', CLIENT),
        ('GET', '/api/stream', CLIENT),
        ('GET', '/api/stream/file', CLIENT),
        ('POST', '/api/stream/prefetch', CLIENT),
        ('POST', '/api/finder/search', ADMIN),
        ('PUT', '/api/likes', CLIENT),
        ('PUT', '/api/podcasts/episodes/12/playback', CLIENT),
        ('DELETE', '/api/podcasts/episodes/12', USER),
        ('POST', '/api/podcasts/subscribe', USER),
        ('PATCH', '/api/podcasts/shows/3', USER),
        ('DELETE', '/api/podcasts/shows/3', USER),
        ('POST', '/api/monitor/playlists', CLIENT),
        ('PATCH', '/api/monitor/playlists/3', USER),
        ('DELETE', '/api/monitor/playlists/3', USER),
        ('POST', '/api/monitor/playlists/3/check', USER),
        ('GET', '/api/monitor/stats', USER),
        ('GET', '/api/monitor/progress', USER),
        ('GET', '/api/monitor/provenance', USER),
        ('GET', '/api/monitor/playlists/3/tracks', USER),
        ('GET', '/api/monitor/artist-suggestions', USER),
        ('GET', '/api/monitor/artist-suggestions/resolve', USER),
        ('GET', '/api/monitor/wanted', USER),
        ('GET', '/api/monitor/wanted/job', USER),
        ('POST', '/api/monitor/wanted/check-all', USER),
        ('POST', '/api/monitor/wanted/download-all', USER),
        ('POST', '/api/monitor/wanted/stop', USER),
        ('GET', '/api/library/summary', CLIENT),
        ('GET', '/api/library/albums', CLIENT),
        ('GET', '/api/library/albums/complete', CLIENT),
        ('POST', '/api/library/albums/complete', ADMIN),
        ('GET', '/api/library/artists', CLIENT),
        ('POST', '/api/library/lookup', CLIENT),
        ('GET', '/api/library/saved-links', USER),
        ('PUT', '/api/library/saved-links', USER),
        ('DELETE', '/api/library/saved-links', USER),
        ('GET', '/api/stats', USER),
        ('GET', '/api/stats/year', USER),
        ('POST', '/api/stats/listens', USER),
        ('DELETE', '/api/stats/listens', USER),
        ('POST', '/api/stats', ADMIN),
        ('GET', '/api/stats/listens', ADMIN),
        ('POST', '/api/stats/year', ADMIN),
        ('DELETE', '/api/stats/year', ADMIN),
        ('GET', '/api/stats/year/2026', ADMIN),
        ('GET', '/api/library/usage', ADMIN),
        ('GET', '/api/library/usage/scan', ADMIN),
        ('POST', '/api/doctor/duplicates/merge', ADMIN),
        ('POST', '/api/doctor/duplicates/merge-many', ADMIN),
        ('POST', '/api/doctor/albums/scan', ADMIN),
        ('POST', '/api/doctor/albums/download', ADMIN),
        ('POST', '/api/doctor/albums/ignore', ADMIN),
        ('POST', '/api/doctor/albums/ignore/reset', ADMIN),
        ('GET', '/api/v1/library', CLIENT),
        ('GET', '/api/something-new', ADMIN),
    ],
)
def test_classify(method, path, scope):
    assert classify(method, path) == scope


def test_scopes_are_ranked():
    assert allows(ADMIN, USER)
    assert allows(USER, CLIENT)
    assert not allows(USER, ADMIN)
    assert not allows(CLIENT, USER)
    assert allows(CLIENT, PUBLIC)


@pytest.fixture
def app(tmp_path, monkeypatch):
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
    return web_app.build_app()


def _all_routes(app: FastAPI):
    # FastAPI keeps an included router's routes on the router itself.
    yield from app.routes
    for api_router in routers.API_ROUTERS:
        yield from api_router.routes
    yield from auth_routes.router.routes
    yield from account_routes.router.routes
    yield from mobile_routes.router.routes
    yield from trash_routes.router.routes
    yield from download_policy_routes.router.routes
    yield from wanted_routes.router.routes
    yield from notification_routes.router.routes


def _templates(app: FastAPI):
    for route in _all_routes(app):
        if isinstance(route, (APIRoute, Route)):
            for method in route.methods or ():
                yield method, route.path
        elif isinstance(route, APIWebSocketRoute):
            yield 'GET', route.path
        elif isinstance(route, Mount) and route.path:
            yield 'GET', route.path + '/x'


def test_every_route_is_classified_on_purpose(app):
    unlisted = []
    for method, template in _templates(app):
        # Fill path parameters with a plausible value.
        path = re.sub(r'\{[^}]+\}', '1', template)
        if method == 'HEAD' or classify(method, path) == PUBLIC:
            continue
        if rule_for(method, path) is None:
            unlisted.append(f'{method} {template}')
    assert unlisted == [], (
        'Add these routes to downtify.auth.core.RULES (admin if unsure): '
        + ', '.join(unlisted)
    )


# ── the middleware, end to end ──────────────────────────────────────────


@pytest.fixture
def client(app):
    # No `with`: the lifespan (monitor loops, update check) stays off.
    return TestClient(app, base_url='http://testserver')


def _sign_in(client, username='admin', password='downtify'):
    return client.post(
        '/api/auth/login', json={'username': username, 'password': password}
    )


def test_a_new_install_requires_sign_in(client):
    assert client.get('/api/queue').status_code == 401
    assert client.get('/api/server/info').status_code == 200
    assert client.get('/').status_code == 200  # the sign-in page loads
    assert client.get('/downloads/x.mp3').status_code == 401
    status = client.get('/api/auth/status').json()
    assert status['signed_in'] is False
    assert status['notice'] is None  # nothing to announce on a new install


def test_a_revoked_token_is_rejected(client):
    store = app_state.state.auth
    device, token = store.create_device('Pixel', user_id=1)
    headers = {'Authorization': f'Bearer {token}'}
    assert client.get('/api/queue', headers=headers).status_code == 200
    store.revoke_device(device['id'])
    assert client.get('/api/queue', headers=headers).status_code == 401


def test_a_device_is_a_client_not_an_admin(client):
    store = app_state.state.auth
    _device, token = store.create_device('Pixel', user_id=1)
    headers = {'Authorization': f'Bearer {token}'}

    assert client.get('/api/queue', headers=headers).status_code == 200
    assert client.get('/api/settings', headers=headers).status_code == 403
    assert client.get('/api/auth/devices', headers=headers).status_code == 403
    me = client.get('/api/me', headers=headers).json()
    assert me['user']['username'] == 'admin'


def test_a_device_adds_watches_but_does_not_change_them(
    client, tmp_path, monkeypatch
):
    store = app_state.state.auth
    user = store.users.create('maria', PASSWORD)
    _device, token = store.create_device('Pixel', user_id=user['id'])
    headers = {'Authorization': f'Bearer {token}'}

    async def resolved(_url):
        return KIND_ARTIST, 'UCartist', 'Some Artist'

    db = PlaylistMonitorDB(tmp_path / 'monitor.db')
    monkeypatch.setattr(app_state.state, 'monitor_db', db)
    monkeypatch.setattr(monitor_routes, '_resolve_watch_target', resolved)
    monkeypatch.setattr(
        monitor_routes.watch_service, 'start_initial_check', lambda *_: None
    )
    path = '/api/monitor/playlists'
    body = {'url': 'https://music.youtube.com/channel/UCartist'}

    assert client.post(path, json=body).status_code == 401
    added = client.post(path, json=body, headers=headers)
    assert added.status_code == 200
    (watch,) = db.list_playlists(user['id'])
    assert watch.id == added.json()['id']

    own = f'{path}/{watch.id}'
    changed = client.patch(own, json={'enabled': False}, headers=headers)
    assert changed.status_code == 403
    assert client.delete(own, headers=headers).status_code == 403


def test_login_with_the_default_admin(client):
    wrong = _sign_in(client, password='nope nope')
    assert wrong.status_code == 401
    unknown = _sign_in(client, username='nobody')
    assert unknown.status_code == 401
    ok = _sign_in(client)
    assert ok.status_code == 200
    assert ok.json()['user']['default_password'] is True
    cookie = ok.cookies.get(SESSION_COOKIE) or client.cookies.get(
        SESSION_COOKIE
    )
    assert cookie
    assert 'httponly' in ok.headers['set-cookie'].lower()
    assert 'samesite=lax' in ok.headers['set-cookie'].lower()
    assert client.get('/api/settings').status_code == 200
    status = client.get('/api/auth/status').json()
    assert status['via'] == 'session'
    assert status['user']['role'] == 'admin'
    client.post('/api/auth/logout')
    client.cookies.clear()
    assert client.get('/api/settings').status_code == 401


def test_oidc_callback_creates_a_local_session(client, monkeypatch):
    issuer = 'https://id.example.test'
    client_id = 'downtify'
    key = RSAKey.generate_key(2048)
    jwks = {'keys': [key.as_dict(private=False)]}
    transaction = {}

    def provider_response(request):
        if request.url.path == '/.well-known/openid-configuration':
            return httpx.Response(
                200,
                json={
                    'issuer': issuer,
                    'authorization_endpoint': issuer + '/authorize',
                    'token_endpoint': issuer + '/token',
                    'jwks_uri': issuer + '/jwks',
                },
            )
        if request.url.path == '/jwks':
            return httpx.Response(200, json=jwks)
        if request.url.path == '/token':
            form = parse_qs(request.content.decode())
            assert request.headers['authorization'].startswith('Basic ')
            assert form['grant_type'] == ['authorization_code']
            verifier = form['code_verifier'][0]
            challenge = (
                base64
                .urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .rstrip(b'=')
                .decode()
            )
            assert challenge == transaction['challenge']
            now = int(time.time())
            id_token = jwt.encode(
                {'alg': 'RS256'},
                {
                    'iss': issuer,
                    'sub': 'oidc-subject',
                    'aud': client_id,
                    'exp': now + 300,
                    'iat': now,
                    'nonce': transaction['nonce'],
                    'preferred_username': 'maria',
                    'groups': ['downtify-admins'],
                },
                key,
            )
            return httpx.Response(200, json={'id_token': id_token})
        return httpx.Response(404)

    config = OIDCConfig(
        issuer=issuer,
        client_id=client_id,
        client_secret='client-secret',
        redirect_uri='http://testserver/api/auth/oidc/callback',
        admin_groups=('downtify-admins',),
    )
    provider = OIDCProvider(
        config, transport=httpx.MockTransport(provider_response)
    )
    monkeypatch.setattr(app_state.state, 'oidc', provider)

    started = client.get('/api/auth/oidc', follow_redirects=False)
    assert started.status_code == 303
    authorization = parse_qs(urlsplit(started.headers['location']).query)
    transaction['challenge'] = authorization['code_challenge'][0]
    transaction['nonce'] = authorization['nonce'][0]
    state = authorization['state'][0]

    callback = client.get(
        '/api/auth/oidc/callback',
        params={'code': 'authorization-code', 'state': state},
        follow_redirects=False,
    )

    assert callback.status_code == 303
    assert callback.headers['location'] == '/'
    assert SESSION_COOKIE in callback.headers['set-cookie']
    status = client.get('/api/auth/status').json()
    assert status['signed_in'] is True
    assert status['user']['username'] == 'maria'
    assert status['user']['role'] == 'admin'
    assert status['via'] == 'session'


def test_disabling_local_login_keeps_pairing_available(client, monkeypatch):
    monkeypatch.setattr(app_state.state, 'local_login_enabled', False)

    assert _sign_in(client).status_code == 409
    assert _sign_in_app(client).status_code == 409
    assert (
        client.post('/api/auth/pair', json={'code': 'invalid'}).status_code
        == 401
    )
    status = client.get('/api/auth/status').json()
    assert status['local_login_enabled'] is False
    info = client.get('/api/server/info').json()
    assert info['capabilities']['password_sign_in'] is False


def test_usernames_are_case_insensitive_at_sign_in(client):
    assert _sign_in(client, username='ADMIN').status_code == 200


def test_a_normal_user_is_not_an_admin(client):
    app_state.state.auth.users.create('maria', PASSWORD)
    assert _sign_in(client, 'maria', PASSWORD).status_code == 200

    assert client.get('/api/queue').status_code == 200
    # Allowed (the like store isn't open without the lifespan).
    assert client.put(
        '/api/likes', json={'file': 'x.mp3', 'liked': False}
    ).status_code not in {401, 403}
    refused = client.get('/api/settings')
    assert refused.status_code == 403
    assert refused.json()['detail'] == 'This needs an admin'
    assert client.post('/api/proxy/test').status_code == 403
    assert client.get('/api/users').status_code == 403
    assert client.get('/api/activity').status_code == 403
    # Their own deletes are allowed (missing files just report so).
    missing = client.delete('/delete', params={'file': 'x'})
    assert missing.status_code == 200
    assert missing.json()['deleted'] is False
    assert client.get('/api/auth/devices').status_code == 200
    assert client.get('/api/me').json()['user']['role'] == 'user'


def test_a_normal_user_can_open_the_wanted_list(client):
    app_state.state.auth.users.create('maria', PASSWORD)
    assert _sign_in(client, 'maria', PASSWORD).status_code == 200

    # Not admin-only: past the auth middleware (the monitor store isn't
    # open without the lifespan, so the route itself may still refuse).
    assert client.get('/api/monitor/wanted').status_code not in {401, 403}


def test_a_cross_site_request_with_the_session_is_refused(client):
    _sign_in(client)

    evil = client.put(
        '/api/likes',
        json={'file': 'x.mp3', 'liked': False},
        headers={'Origin': 'https://evil.example'},
    )
    assert evil.status_code == 403
    same = client.get('/api/queue', headers={'Origin': 'https://evil.example'})
    assert same.status_code == 200  # reads aren't refused


def test_login_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(app_state.state, 'login_limiter', RateLimiter(limit=3))
    for _ in range(3):
        assert _sign_in(client, password='x').status_code == 401
    blocked = _sign_in(client)
    assert blocked.status_code == 429
    assert int(blocked.headers['retry-after']) > 0


def test_pairing_end_to_end(client, monkeypatch):
    monkeypatch.setattr(app_state.state, 'pairing', PairingStore())
    app_state.state.auth.users.create('maria', PASSWORD)
    _sign_in(client, 'maria', PASSWORD)
    started = client.post('/api/auth/pairing').json()

    paired = client.post(
        '/api/auth/pair',
        json={
            'code': started['code'],
            'device_name': 'Pixel 8',
            'platform': 'android',
        },
    )
    assert paired.status_code == 200
    body = paired.json()
    assert body['token'].startswith('dtfy_')
    assert body['device']['name'] == 'Pixel 8'
    assert body['server']['server_id'] == app_state.state.identity.server_id
    assert body['user'] == {'username': 'maria', 'role': 'user'}
    assert (
        client.get(f'/api/auth/pairing/{started["pairing_id"]}').json()[
            'status'
        ]
        == 'paired'
    )
    again = client.post('/api/auth/pair', json={'code': started['code']})
    assert again.status_code == 401
    status = client.get(
        '/api/auth/status',
        headers={'Authorization': f'Bearer {body["token"]}'},
    ).json()
    assert status['via'] == 'device'
    assert status['device']['name'] == 'Pixel 8'
    assert status['user']['username'] == 'maria'
    # The device is Maria's: hers to see, and the admin sees it too.
    assert [d['name'] for d in client.get('/api/auth/devices').json()] == [
        'Pixel 8'
    ]


def test_expired_pairing_is_rejected_without_creating_a_device(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    auth_clock: list[float],
) -> None:
    monkeypatch.setattr(app_state.state, 'pairing', PairingStore())
    monkeypatch.setattr(app_state.state, 'pair_limiter', RateLimiter())
    assert _sign_in(client).status_code == 200
    started = client.post('/api/auth/pairing').json()
    assert started['expires_in'] == 300
    auth_clock[0] += 300

    paired = client.post(
        '/api/auth/pair',
        json={'code': started['code'], 'device_name': 'Phone'},
    )

    assert paired.status_code == 401
    assert paired.json()['detail'] == 'Wrong or expired pairing code'
    assert app_state.state.auth.list_devices() == []
    assert client.get(f'/api/auth/pairing/{started["pairing_id"]}').json() == {
        'status': 'expired'
    }
    fresh = client.post('/api/auth/pairing').json()
    assert fresh['expires_in'] == 300
    assert (
        client.post('/api/auth/pair', json={'code': fresh['code']}).status_code
        == 200
    )


def test_expired_pairing_status_does_not_unpair_the_device(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    auth_clock: list[float],
) -> None:
    monkeypatch.setattr(app_state.state, 'pairing', PairingStore())
    monkeypatch.setattr(app_state.state, 'pair_limiter', RateLimiter())
    assert _sign_in(client).status_code == 200
    started = client.post('/api/auth/pairing').json()
    paired = client.post(
        '/api/auth/pair',
        json={'code': started['code'], 'device_name': 'Phone'},
    ).json()
    auth_clock[0] += 300
    assert (
        client.get(f'/api/auth/pairing/{started["pairing_id"]}').json()[
            'status'
        ]
        == 'paired'
    )
    auth_clock[0] += 60

    assert client.get(f'/api/auth/pairing/{started["pairing_id"]}').json() == {
        'status': 'expired'
    }
    status = client.get(
        '/api/auth/status',
        headers={'Authorization': f'Bearer {paired["token"]}'},
    ).json()
    assert status['signed_in']
    assert status['device']['id'] == paired['device']['id']


def _sign_in_app(client, username='maria', password=PASSWORD):
    return client.post(
        '/api/auth/token',
        json={
            'username': username,
            'password': password,
            'device_name': 'Pixel 8',
            'platform': 'android',
        },
    )


def test_an_app_signs_in_with_a_password(client):
    app_state.state.auth.users.create('maria', PASSWORD)

    signed_in = _sign_in_app(client, username='MARIA')
    assert signed_in.status_code == 200
    # A token, not a browser session.
    assert 'set-cookie' not in signed_in.headers
    body = signed_in.json()
    assert body['token'].startswith('dtfy_')
    assert body['device']['name'] == 'Pixel 8'
    assert body['server']['server_id'] == app_state.state.identity.server_id
    assert body['user'] == {'username': 'maria', 'role': 'user'}
    headers = {'Authorization': f'Bearer {body["token"]}'}
    status = client.get('/api/auth/status', headers=headers).json()
    assert status['via'] == 'device'
    assert status['user']['username'] == 'maria'
    assert client.get('/api/settings', headers=headers).status_code == 403
    # Listed with Maria's paired apps, like a paired one.
    _sign_in(client, 'maria', PASSWORD)
    devices = client.get('/api/auth/devices').json()
    assert [(d['name'], d['platform']) for d in devices] == [
        ('Pixel 8', 'android')
    ]


def test_an_app_sign_in_with_a_wrong_password_fails(client):
    app_state.state.auth.users.create('maria', PASSWORD)

    wrong = _sign_in_app(client, password='nope nope')
    assert wrong.status_code == 401
    assert wrong.json()['detail'] == 'Wrong username or password'
    assert _sign_in_app(client, username='nobody').status_code == 401
    assert app_state.state.auth.list_devices() == []


def test_app_and_browser_sign_in_share_the_rate_limit(client, monkeypatch):
    monkeypatch.setattr(app_state.state, 'login_limiter', RateLimiter(limit=3))
    app_state.state.auth.users.create('maria', PASSWORD)
    assert _sign_in_app(client, password='x').status_code == 401
    assert _sign_in(client, password='x').status_code == 401
    assert _sign_in_app(client, password='x').status_code == 401

    for blocked in (_sign_in_app(client), _sign_in(client)):
        assert blocked.status_code == 429
        assert int(blocked.headers['retry-after']) > 0


def test_users_manage_only_their_own_devices(client):
    store = app_state.state.auth
    store.users.create('maria', PASSWORD)
    admin_device, _t = store.create_device('Admin phone', user_id=1)
    _sign_in(client, 'maria', PASSWORD)

    assert client.get('/api/auth/devices').json() == []
    gone = client.delete(f'/api/auth/devices/{admin_device["id"]}')
    assert gone.status_code == 404
    assert store.device_active(admin_device['id'])


def test_pairing_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(app_state.state, 'pair_limiter', RateLimiter(limit=2))
    for _ in range(2):
        assert (
            client.post(
                '/api/auth/pair', json={'code': 'AAAA-AAAA'}
            ).status_code
            == 401
        )
    assert (
        client.post('/api/auth/pair', json={'code': 'AAAA-AAAA'}).status_code
        == 429
    )


def test_signed_url_through_the_middleware(client):
    store = app_state.state.auth
    device, _token = store.create_device('Cast', user_id=1)
    url = store.signer.sign_url('/api/queue', device_id=device['id'])

    assert client.get(url).status_code == 200
    tampered = url.replace('kid=', 'kid=x')
    assert client.get(tampered).status_code == 401


def test_websocket_needs_credentials(client):
    store = app_state.state.auth
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect('/api/ws?client_id=a'),
    ):
        pass
    device, token = store.create_device('Pixel', user_id=1)
    with client.websocket_connect(
        '/api/ws?client_id=b', headers={'Authorization': f'Bearer {token}'}
    ):
        pass
    ticket = app_state.state.ws_tickets.create(
        Principal('device', CLIENT, device['id'], 1, 'admin', 'admin')
    )
    with client.websocket_connect(f'/api/ws?client_id=c&ticket={ticket}'):
        pass


def test_websocket_rejects_a_ticket_at_its_deadline(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    auth_clock: list[float],
) -> None:
    monkeypatch.setattr(app_state.state, 'ws_tickets', TicketStore())
    _device, token = app_state.state.auth.create_device('Phone', user_id=1)
    response = client.post(
        '/api/auth/ws-ticket', headers={'Authorization': f'Bearer {token}'}
    )
    assert response.status_code == 200
    ticket = response.json()['ticket']
    auth_clock[0] += 60

    with (
        pytest.raises(WebSocketDisconnect) as denied,
        client.websocket_connect(f'/api/ws?client_id=expired&ticket={ticket}'),
    ):
        pass
    assert denied.value.code == 4401
    assert app_state.state.ws_tickets.claim(ticket) is None


def test_server_info_is_public_and_says_little(client):
    info = client.get('/api/server/info').json()
    assert set(info) == {
        'server_id',
        'name',
        'product',
        'version',
        'api_version',
        'require_sign_in',
        'capabilities',
        'library_only',
    }
    assert info['api_version'] == 1
    assert info['require_sign_in'] is True
    assert info['capabilities']['password_sign_in'] is True
    assert info['capabilities']['playlist_editing'] is True
    assert info['capabilities']['playlist_delete'] is True


def test_renaming_the_server(client):
    _sign_in(client)
    renamed = client.patch('/api/server', json={'name': '  Living   room '})
    assert renamed.json()['name'] == 'Living room'
    assert client.patch('/api/server', json={'name': '   '}).status_code == 400
    assert ServerIdentity(core_paths.DATABASE_DIR).name == 'Living room'


def test_server_id_is_stable(tmp_path):
    first = ServerIdentity(tmp_path)
    assert ServerIdentity(tmp_path).server_id == first.server_id
    assert len(first.server_id) == 32


def test_auth_routes_are_served(client):
    assert client.get('/api/auth/status').status_code == 200
    assert client.post('/api/auth/pair', json={}).status_code == 401


@pytest.mark.parametrize(
    ('method', 'path', 'scope'),
    [
        ('POST', '/api/podcasts/resolve', CLIENT),
        ('POST', '/api/podcasts/episodes/3/download', CLIENT),
        ('POST', '/api/podcasts/subscribe', USER),
        ('POST', '/api/artists/art/bulk', CLIENT),
        ('POST', '/api/artists/profile/ensure', CLIENT),
        ('POST', '/api/artists/art/upload', ADMIN),
        ('PUT', '/api/artists/profile/bio', ADMIN),
        ('DELETE', '/api/queue/item', USER),
        ('GET', '/api/queue', CLIENT),
    ],
)
def test_client_exceptions_win_over_admin_blocks(method, path, scope):
    assert classify(method, path) == scope


def test_session_cookie_survives_malformed_sibling_cookie() -> None:
    scope = {
        'headers': [
            (
                b'cookie',
                b'analytics[id]=123; downtify_session="valid_session_token"',
            )
        ]
    }
    assert auth.session_cookie(scope) == 'valid_session_token'
