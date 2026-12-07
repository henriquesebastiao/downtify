"""YouTube Music lookups signed in with the YouTube cookies (issue #761)."""

from __future__ import annotations

import os
import time

import pytest
from ytmusicapi.auth.auth_parse import determine_auth_type, parse_auth_str
from ytmusicapi.auth.types import AuthType
from ytmusicapi.exceptions import YTMusicServerError
from ytmusicapi.helpers import sapisid_from_cookie

from downtify.sources import providers, ytmusic_auth
from downtify.sources.ytdlp import cookie_refresh
from downtify.sources.ytdlp import cookies as cookies_module
from downtify.sources.ytdlp.cookies import CookiesStore

_FAR = str(int(time.time()) + 365 * 24 * 3600)
_PAST = str(int(time.time()) - 3600)


def _line(domain, name, value, expires=_FAR):
    sub = 'TRUE' if domain.startswith('.') else 'FALSE'
    return '\t'.join([domain, sub, '/', 'TRUE', expires, name, value])


def _jar(tmp_path, *lines, name='cookies.txt'):
    path = tmp_path / name
    path.write_text(
        '# Netscape HTTP Cookie File\n' + '\n'.join(lines) + '\n',
        encoding='utf-8',
    )
    return path


def _signed_in_jar(tmp_path, sapisid='sapisid-one', **kwargs):
    return _jar(
        tmp_path,
        _line('.youtube.com', '__Secure-3PAPISID', sapisid),
        _line('.youtube.com', 'SID', 'sid-value'),
        _line('.google.com', 'NID', 'google-only'),
        **kwargs,
    )


def test_headers_sign_in_with_the_youtube_cookies(tmp_path):
    headers = ytmusic_auth.auth_headers(_signed_in_jar(tmp_path))

    assert headers is not None
    assert 'SAPISIDHASH' in headers['authorization']
    assert headers['x-goog-authuser'] == '0'
    cookie = headers['cookie']
    assert '__Secure-3PAPISID=sapisid-one' in cookie
    assert 'SID=sid-value' in cookie
    # Only YouTube's cookies go to music.youtube.com.
    assert 'NID' not in cookie
    assert ytmusic_auth.signed_in_as(headers) == 'sapisid-one'


def test_ytmusicapi_takes_them_as_a_browser_sign_in(tmp_path):
    # Offline: making a signed-in YTMusic fetches a visitor id at once.
    headers = ytmusic_auth.auth_headers(_signed_in_jar(tmp_path))

    parsed, _path = parse_auth_str(headers)

    assert determine_auth_type(parsed) == AuthType.BROWSER
    assert sapisid_from_cookie(parsed['cookie']) == 'sapisid-one'


def test_no_sign_in_without_the_sapisid_cookie(tmp_path):
    path = _jar(tmp_path, _line('.youtube.com', 'SID', 'sid-value'))

    assert ytmusic_auth.auth_headers(path) is None
    assert not ytmusic_auth.signed_in_as(None)


def test_an_expired_sapisid_signs_nobody_in(tmp_path):
    path = _jar(
        tmp_path,
        _line('.youtube.com', '__Secure-3PAPISID', 'old', expires=_PAST),
    )

    assert ytmusic_auth.auth_headers(path) is None


def test_a_missing_or_broken_file_signs_nobody_in(tmp_path):
    assert ytmusic_auth.auth_headers(tmp_path / 'missing.txt') is None
    broken = tmp_path / 'broken.txt'
    broken.write_text('not a cookie jar', encoding='utf-8')
    assert ytmusic_auth.auth_headers(broken) is None


def test_music_youtube_com_cookie_wins_over_the_shared_one(tmp_path):
    path = _jar(
        tmp_path,
        _line('music.youtube.com', '__Secure-3PAPISID', 'music-own'),
        _line('.youtube.com', '__Secure-3PAPISID', 'shared'),
    )

    headers = ytmusic_auth.auth_headers(path)

    assert ytmusic_auth.signed_in_as(headers) == 'music-own'


# --- the store the lookups read -------------------------------------------


@pytest.fixture
def no_registered_store(monkeypatch):
    monkeypatch.setitem(cookies_module._registered, 'store', None)
    monkeypatch.delenv(cookies_module.ENV_VAR, raising=False)


def test_active_cookies_file_follows_the_registered_store(
    tmp_path, no_registered_store
):
    store = CookiesStore(tmp_path / 'cookies.txt')
    cookies_module.register_store(store)

    assert cookies_module.active_cookies_file() is None
    store.save(_signed_in_jar(tmp_path, name='upload.txt').read_bytes())
    assert cookies_module.active_cookies_file() == store.path
    store.delete()
    assert cookies_module.active_cookies_file() is None


def test_active_cookies_file_without_a_store_is_the_env_var(
    tmp_path, monkeypatch, no_registered_store
):
    assert cookies_module.active_cookies_file() is None
    monkeypatch.setenv(cookies_module.ENV_VAR, str(tmp_path / 'env.txt'))
    assert cookies_module.active_cookies_file() == tmp_path / 'env.txt'


def test_binding_the_refresh_store_registers_it(tmp_path, no_registered_store):
    store = CookiesStore(tmp_path / 'cookies.txt')
    cookie_refresh.bind_store(store)
    try:
        assert cookies_module._registered['store'] is store
    finally:
        cookie_refresh.bind_store(None)


# --- the lookup client ----------------------------------------------------


class _FakeYTMusic:
    """Stands in for ytmusicapi's client; records how it was made."""

    made: list[_FakeYTMusic] = []
    refuse_signed_in = False

    def __init__(self, auth=None, proxies=None):
        self.auth = auth
        _FakeYTMusic.made.append(self)

    def get_album(self, browse_id):
        if self.auth and _FakeYTMusic.refuse_signed_in:
            raise YTMusicServerError(
                'Server returned HTTP 401: Unauthorized.\n'
            )
        return {'signed_in': bool(self.auth), 'id': browse_id}


@pytest.fixture
def lookups(monkeypatch, tmp_path):
    """providers._ytm with a fake client and a cookie file we control."""

    _FakeYTMusic.made = []
    _FakeYTMusic.refuse_signed_in = False
    monkeypatch.setattr(providers, 'YTMusic', _FakeYTMusic)
    monkeypatch.setattr(providers, '_client', None)
    monkeypatch.setattr(providers, '_client_cookies', None)
    monkeypatch.setattr(providers, '_client_signed_in_as', '')
    monkeypatch.setattr(providers, '_refused_cookies', None)
    target = {'path': None}
    monkeypatch.setattr(
        providers, 'active_cookies_file', lambda: target['path']
    )
    return target


def _touch_later(path):
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))


def test_lookups_are_a_guests_without_cookies(lookups):
    assert providers._ytm().get_album('MPREb_x') == {
        'signed_in': False,
        'id': 'MPREb_x',
    }
    # Asked again, the same client answers.
    providers._ytm()
    assert len(_FakeYTMusic.made) == 1


def test_lookups_sign_in_with_the_cookies(lookups, tmp_path):
    lookups['path'] = _signed_in_jar(tmp_path)

    assert providers._ytm().get_album('MPREb_x')['signed_in'] is True
    providers._ytm()
    assert len(_FakeYTMusic.made) == 1
    assert 'SAPISIDHASH' in _FakeYTMusic.made[0].auth['authorization']


def test_an_upload_counts_without_a_restart_and_drops_guest_results(
    lookups, tmp_path
):
    assert providers._ytm().get_album('a')['signed_in'] is False
    providers._album_track_cache['MPREb_x'] = ([{'videoId': None}], 12)

    lookups['path'] = _signed_in_jar(tmp_path)

    assert providers._ytm().get_album('a')['signed_in'] is True
    # The guest's album (missing its Premium-only songs) is read again.
    assert providers._album_track_cache == {}


def test_a_removed_cookie_file_goes_back_to_a_guest(lookups, tmp_path):
    lookups['path'] = _signed_in_jar(tmp_path)
    assert providers._ytm().get_album('a')['signed_in'] is True

    lookups['path'] = None

    assert providers._ytm().get_album('a')['signed_in'] is False


def test_a_refreshed_file_for_the_same_account_keeps_the_caches(
    lookups, tmp_path
):
    path = _signed_in_jar(tmp_path)
    lookups['path'] = path
    providers._ytm()
    providers._album_track_cache['MPREb_x'] = ([{'videoId': 'v'}], 1)

    _touch_later(path)
    providers._ytm()

    assert len(_FakeYTMusic.made) == 2
    assert 'MPREb_x' in providers._album_track_cache


def test_refused_cookies_fall_back_to_a_guest_until_they_change(
    lookups, tmp_path
):
    path = _signed_in_jar(tmp_path)
    lookups['path'] = path
    _FakeYTMusic.refuse_signed_in = True

    # The refused lookup is answered as a guest instead of failing.
    assert providers._ytm().get_album('a') == {'signed_in': False, 'id': 'a'}
    assert providers._ytm().get_album('b')['signed_in'] is False

    _FakeYTMusic.refuse_signed_in = False
    _signed_in_jar(tmp_path, sapisid='sapisid-two')
    _touch_later(path)

    assert providers._ytm().get_album('c')['signed_in'] is True


def test_other_server_errors_are_not_taken_for_a_refusal(lookups, tmp_path):
    lookups['path'] = _signed_in_jar(tmp_path)
    client = providers._ytm()

    def boom(*_args, **_kwargs):
        raise YTMusicServerError('Server returned HTTP 500: oops.\n')

    client._client.get_album = boom

    with pytest.raises(YTMusicServerError):
        client.get_album('a')
    assert providers._refused_cookies is None
