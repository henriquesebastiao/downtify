"""The downloader skips YouTube while the YouTube hold is on."""

from __future__ import annotations

import pytest

from downtify.downloads import downloader as dl_mod
from downtify.downloads.downloader import Downloader
from downtify.sources.ytdlp.youtube_hold import YouTubeHeldError

SONG = {'name': 'Song', 'artists': ['Artist'], 'duration': 200}


@pytest.fixture
def calls(monkeypatch):
    seen: list[str] = []

    def find_match(song):
        seen.append('youtube-music')
        return 'vid1', None

    def find_youtube(song):
        seen.append('youtube')
        return 'vid2'

    def slskd(song, settings, **kwargs):
        seen.append('slskd')

    def soundcloud(song):
        seen.append('soundcloud')
        return 'https://soundcloud.com/a/b'

    monkeypatch.setattr(dl_mod, 'find_match', find_match)
    monkeypatch.setattr(dl_mod, 'find_match_youtube_only', find_youtube)
    monkeypatch.setattr(dl_mod, 'download_from_slskd', slskd)
    monkeypatch.setattr(dl_mod, 'find_match_soundcloud', soundcloud)
    return seen


def _downloader(tmp_path, providers, held=True):
    dl = Downloader(
        tmp_path,
        audio_providers=providers,
        slskd_settings={'enabled': True},
    )
    dl.youtube_held = lambda: held
    return dl


def test_skips_youtube_when_held_and_raises_held(tmp_path, calls):
    dl = _downloader(tmp_path, ['slskd', 'youtube-music'])
    with pytest.raises(YouTubeHeldError):
        dl._resolve_source(dict(SONG), None)
    assert calls == ['slskd']


def test_slskd_still_used_when_held(tmp_path, calls, monkeypatch):
    found = tmp_path / 'song.mp3'
    found.write_bytes(b'x')

    def slskd(song, settings, **kwargs):
        calls.append('slskd')
        return found

    monkeypatch.setattr(dl_mod, 'download_from_slskd', slskd)
    dl = _downloader(tmp_path, ['slskd', 'youtube-music'])
    assert dl._resolve_source(dict(SONG), None) == (
        None,
        None,
        'slskd',
        found,
    )


def test_known_video_parks_when_held(tmp_path, calls):
    dl = _downloader(tmp_path, ['youtube-music', 'youtube'])
    with pytest.raises(YouTubeHeldError):
        dl._resolve_source({**SONG, 'youtube_id': 'abc'}, None)
    assert calls == []


def test_soundcloud_after_youtube_still_tried_when_held(tmp_path, calls):
    dl = _downloader(tmp_path, ['youtube-music', 'soundcloud'])
    video, _match, provider, _local = dl._resolve_source(dict(SONG), None)
    assert provider == 'soundcloud'
    assert video == 'https://soundcloud.com/a/b'
    assert calls == ['soundcloud']


def test_not_held_unchanged(tmp_path, calls):
    dl = _downloader(tmp_path, ['slskd', 'youtube-music'], held=False)
    video, _match, provider, _local = dl._resolve_source(dict(SONG), None)
    assert (video, provider) == ('vid1', 'youtube')
    assert calls == ['slskd', 'youtube-music']


def test_not_held_by_default(tmp_path):
    assert Downloader(tmp_path).youtube_held() is False


def test_held_skip_is_noted_as_an_attempt(tmp_path, calls):
    dl = _downloader(tmp_path, ['youtube-music'])
    dl_mod._ATTEMPTS.value = []
    try:
        with pytest.raises(YouTubeHeldError):
            dl._resolve_source(dict(SONG), None)
        attempts = list(dl_mod._ATTEMPTS.value)
    finally:
        dl_mod._ATTEMPTS.value = None
    assert attempts == [
        {
            'provider': 'youtube-music',
            'result': dl_mod.ATTEMPT_SKIPPED,
            'reason': 'cookies_signed_out',
            'detail': '',
        }
    ]


def test_parked_song_is_not_reported_as_failed(tmp_path, calls, monkeypatch):
    dl = _downloader(tmp_path, ['youtube-music'])
    outcomes: list[str] = []
    dl.on_outcome = lambda song, outcome, filename='': outcomes.append(outcome)
    monkeypatch.setattr(dl, '_download', _raise_held)
    with pytest.raises(YouTubeHeldError):
        dl.download(dict(SONG), None)
    assert outcomes == []


def _raise_held(*_args, **_kwargs):
    raise YouTubeHeldError()
