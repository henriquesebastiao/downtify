"""New YouTube downloads are checked as they finish
(downtify/downloads/downloader.py youtube_facts, wrong_songs.note_download)."""

from __future__ import annotations

import pytest

from downtify.downloads import downloader as downloader_mod
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.upgrade import wrong_songs as ws
from downtify.upgrade.wrong_songs_store import WrongSongsStore
from tests.test_download_sources import NAME, ONE_DANCE, _needs_ffmpeg
from tests.test_download_sources import loader as _loader  # noqa: F401
from tests.test_hand_replaced import _audio

SONG = {'name': 'One Dance', 'artists': ['Drake'], 'album_name': 'Views'}


@pytest.fixture
def store(tmp_path, monkeypatch):
    found = WrongSongsStore(tmp_path / 'wrong.db')
    monkeypatch.setattr(app_state.state, 'wrong_songs', found)
    return found


@pytest.fixture
def loader(_loader, monkeypatch):  # noqa: F811
    """The download-sources test downloader, whose YouTube Music match
    is a clean upload and whose enrichment marks the song explicit (as
    the real one does when either side says so)."""

    def find_match(song):
        return 'rightVid001', {
            'videoId': 'rightVid001',
            'title': 'One Dance (Clean)',
            'isExplicit': False,
            'duration_seconds': 3,
        }

    monkeypatch.setattr(downloader_mod, 'find_match', find_match)
    monkeypatch.setattr(
        downloader_mod,
        'enrich_from_match',
        lambda song, match: {**song, 'explicit': True},
    )
    seen: list[dict] = []
    _loader.on_downloaded = lambda song, filename: seen.append(song)
    _loader.seen = seen
    return _loader


@_needs_ffmpeg
def test_youtube_facts_ride_along_with_the_download(loader):
    loader.download({**ONE_DANCE, 'explicit': True})
    facts = loader.seen[0]['youtube_facts']
    assert facts['video_id'] == 'rightVid001'
    assert facts['plain_youtube'] == 0
    assert facts['video_title'] == 'One Dance (Clean)'
    assert facts['video_explicit'] == 0
    assert facts['reference_explicit'] == 1
    assert facts['reference_seconds'] == 3


@_needs_ffmpeg
def test_reference_flag_is_taken_before_enrichment(loader):
    # Enrichment marks the song explicit; the song itself wasn't.
    loader.download({**ONE_DANCE, 'explicit': False})
    assert loader.seen[0]['youtube_facts']['reference_explicit'] == 0


@_needs_ffmpeg
def test_song_without_a_flag_is_unknown(loader):
    loader.download(dict(ONE_DANCE))
    assert loader.seen[0]['youtube_facts']['reference_explicit'] == -1


def _downloaded(tmp_path, facts, provider='youtube-music'):
    path = tmp_path / 'music' / 'x.mp3'
    path.parent.mkdir(parents=True, exist_ok=True)
    _audio(path, 3)
    song = {
        **SONG,
        'download_provider': provider,
        'youtube_facts': facts,
    }
    return song, path


FACTS = {
    'video_id': 'rightVid001',
    'plain_youtube': 0,
    'video_title': 'One Dance',
    'video_explicit': 0,
    'reference_seconds': 3,
    'reference_explicit': 1,
}


@_needs_ffmpeg
def test_clean_ytm_download_is_a_suspect_right_away(tmp_path, store):
    song, path = _downloaded(tmp_path, FACTS)
    assert ws.note_download(song, 'x.mp3', path) == 'suspect'
    row = store.get('x.mp3')
    assert row['reasons'] == ['clean']
    assert row['checked_at'] > 0
    assert row['signature'] is not None


@_needs_ffmpeg
def test_slskd_download_is_not_noted(tmp_path, store):
    song, path = _downloaded(tmp_path, FACTS, provider='slskd')
    assert ws.note_download(song, 'x.mp3', path) is None
    assert store.get('x.mp3') is None


@_needs_ffmpeg
def test_plain_youtube_download_waits_for_title(tmp_path, store):
    facts = {
        **FACTS,
        'plain_youtube': 1,
        'video_title': '',
        'video_explicit': -1,
    }
    song, path = _downloaded(tmp_path, facts, provider='youtube')
    assert ws.note_download(song, 'x.mp3', path) == 'suspect'
    row = store.get('x.mp3')
    assert row['reasons'] == ['maybe_clean']
    assert row['checked_at'] == 0


def test_hook_error_does_not_fail_the_download(monkeypatch):
    def boom(song, filename, full):
        raise RuntimeError('broken')

    monkeypatch.setattr(ws, 'note_download', boom)
    monkeypatch.setattr(
        download_service, 'record_download_provider', lambda s, f: None
    )
    monkeypatch.setattr(
        download_service, 'enrich_artist_after_download', lambda s, f: None
    )
    download_service.after_download({'download_provider': 'youtube'}, NAME)
