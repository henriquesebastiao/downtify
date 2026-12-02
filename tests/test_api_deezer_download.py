"""Tests for downloading a pasted Deezer link: the single-track
``_song_for_download`` branch, and a Deezer playlist download, named,
numbered and covered the same way a Spotify/YouTube Music one is (through
the monitor's ``parse_playlist_url`` / ``fetch_playlist`` and
``_download_playlist_cover_for_batch``)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from downtify.metadata import deezer
from downtify.monitor import core as monitor
from downtify.monitor.core import fetch_playlist, parse_playlist_url
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.web.routes import playlists as playlists_routes

_DEEZER_TRACK = 'https://www.deezer.com/track/111'
_DEEZER_ALBUM = 'https://www.deezer.com/album/222'
_DEEZER_PLAYLIST = 'https://www.deezer.com/playlist/333'
_SONG = {'song_id': 'deezer-111', 'name': 'Track', 'source': 'deezer'}


# ── _song_for_download ───────────────────────────────────────────────────


def test_song_for_download_deezer_track(monkeypatch):
    monkeypatch.setattr(deezer, 'track_from_id', lambda did: _SONG)
    assert download_service._song_for_download(_DEEZER_TRACK) == _SONG


def test_song_for_download_deezer_album_is_rejected(monkeypatch):
    def unexpected(did):
        raise AssertionError('should not resolve a whole album here')

    monkeypatch.setattr(deezer, 'album_from_id', unexpected)
    with pytest.raises(HTTPException) as exc:
        download_service._song_for_download(_DEEZER_ALBUM)
    assert exc.value.status_code == 400


# ── a Deezer playlist batch: parsed, fetched and covered as a watch is ───


def test_playlist_url_parser_knows_deezer():
    assert parse_playlist_url(_DEEZER_PLAYLIST) == ('deezer', '333')
    assert parse_playlist_url(_DEEZER_TRACK) is None
    assert parse_playlist_url(_DEEZER_ALBUM) is None
    assert parse_playlist_url('https://example.com/x') is None


def test_fetch_playlist_uses_deezer(monkeypatch):
    monkeypatch.setattr(
        monitor.deezer,
        'playlist_info_and_tracks',
        lambda pid: ('My Playlist', [_SONG]),
    )
    assert fetch_playlist('deezer', '333') == ('My Playlist', [_SONG])


def test_download_playlist_cover_for_batch_saves_deezer_cover(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        monitor.deezer,
        'playlist_cover_url_from_id',
        lambda pid: 'https://example.test/cover.jpg',
    )
    saved = {}
    monkeypatch.setattr(
        monitor,
        'save_playlist_cover',
        lambda url, path: saved.update(url=url, path=path),
    )
    m3u_path = tmp_path / 'playlist.m3u'
    batch_jobs.download_playlist_cover_for_batch(
        'deezer', '333', m3u_path, {'download_cover_art_playlists': True}
    )
    assert saved == {'url': 'https://example.test/cover.jpg', 'path': m3u_path}


def test_download_playlist_cover_for_batch_respects_the_setting(
    monkeypatch, tmp_path
):
    def unexpected(pid):
        raise AssertionError(
            'should not fetch a cover when the setting is off'
        )

    monkeypatch.setattr(
        monitor.deezer, 'playlist_cover_url_from_id', unexpected
    )
    batch_jobs.download_playlist_cover_for_batch(
        'deezer',
        '333',
        tmp_path / 'playlist.m3u',
        {'download_cover_art_playlists': False},
    )


def test_download_playlist_cover_for_batch_swallows_a_save_failure(
    monkeypatch, tmp_path
):
    def broken(source, pid, path, settings):
        raise OSError('disk full')

    for module in (
        batch_jobs,
        playlists_routes,
    ):
        monkeypatch.setattr(module, 'download_playlist_cover', broken)
    assert (
        batch_jobs.download_playlist_cover_for_batch(
            'spotify', 'abc', tmp_path / 'playlist.m3u', {}
        )
        is None
    )
