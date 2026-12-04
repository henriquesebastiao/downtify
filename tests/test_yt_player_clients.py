"""The default YouTube player clients handed to yt-dlp."""

from yt_dlp.extractor.youtube._base import INNERTUBE_CLIENTS

from downtify.downloads.downloader import (
    _DEFAULT_YT_PLAYER_CLIENTS,
    _yt_player_clients,
)


def test_every_default_client_is_known_to_ytdlp():
    # A misspelt or retired client is silently ignored by yt-dlp.
    unknown = [
        c for c in _DEFAULT_YT_PLAYER_CLIENTS if c not in INNERTUBE_CLIENTS
    ]
    assert unknown == []


def test_first_client_takes_cookies():
    # With YouTube cookies set, yt-dlp skips every client that doesn't take
    # them (ios, android, visionos). The first one left used to be
    # web_embedded, whose best format is an HLS video stream that downloads
    # empty for a signed-in session.
    assert _DEFAULT_YT_PLAYER_CLIENTS[0] == 'tv_samsung'
    assert INNERTUBE_CLIENTS['tv_samsung']['SUPPORTS_COOKIES']


def test_cookieless_clients_lead_with_visionos():
    clients = list(_DEFAULT_YT_PLAYER_CLIENTS)
    assert clients.index('visionos') < clients.index('ios')
    assert clients.index('visionos') < clients.index('android')
    assert not INNERTUBE_CLIENTS['visionos'].get('REQUIRE_JS_PLAYER', True)


def test_env_override_still_wins(monkeypatch):
    monkeypatch.setenv('DOWNTIFY_YT_PLAYER_CLIENTS', 'web, mweb')
    assert _yt_player_clients() == ['web', 'mweb']


def test_default_used_without_override(monkeypatch):
    monkeypatch.delenv('DOWNTIFY_YT_PLAYER_CLIENTS', raising=False)
    assert _yt_player_clients() == list(_DEFAULT_YT_PLAYER_CLIENTS)
