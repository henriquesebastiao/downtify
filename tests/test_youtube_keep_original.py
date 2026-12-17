"""Keeping YouTube's original audio (``keep_youtube_original``).

With the setting on, a YouTube download keeps YouTube's own stream - Opus
first, else AAC (``.m4a``) - as a stream copy instead of converting it
to the Downloads format. The global "Formats to avoid" still apply: an
avoided original is skipped in yt-dlp's format choice, and with both
avoided the download converts as when the setting is off. Offline; the
tests that run ffmpeg are skipped without it.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yt_dlp
from mutagen.mp4 import MP4
from mutagen.oggopus import OggOpus

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import (
    Downloader,
    _ExtractAudioPP,
    embed_metadata,
)
from downtify.integrations import aurral
from downtify.services import state as app_state
from downtify.services.settings import DEFAULT_SETTINGS
from downtify.tagging.cover_art import extract_embedded_cover
from downtify.upgrade import youtube_upgrade as yu
from downtify.web.routes import settings as settings_routes

_needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which('ffmpeg') and shutil.which('ffprobe')),
    reason='needs ffmpeg and ffprobe',
)

_SONG = {
    'name': 'Song',
    'artists': ['Artist'],
    'album_name': 'Album',
    'cover_url': 'https://example.com/cover.jpg',
}

_OPUS_FIRST = 'bestaudio[acodec=opus]/bestaudio[ext=m4a]/bestaudio/best'


class _Captured(Exception):
    """Stops the fake download once the options are known."""


class _FakeYoutubeDL:
    captured: dict = {}
    post_processors: list = []

    def __init__(self, opts):
        _FakeYoutubeDL.captured = opts
        self.params = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def add_post_processor(self, pp, when='post_process'):  # noqa: PLR6301
        _FakeYoutubeDL.post_processors.append(pp)

    def download(self, urls):  # noqa: PLR6301 - yt_dlp.YoutubeDL's API
        raise _Captured


def _options(tmp_path, monkeypatch, **kwargs) -> tuple[dict, _ExtractAudioPP]:
    """The yt-dlp options and the audio extraction of one YouTube
    download by a Downloader made with *kwargs*."""

    _FakeYoutubeDL.captured = {}
    _FakeYoutubeDL.post_processors = []
    monkeypatch.setattr(downloader_mod.yt_dlp, 'YoutubeDL', _FakeYoutubeDL)
    audio_format = kwargs.pop('fetch_format', None)
    loader = Downloader(tmp_path, **kwargs)
    with pytest.raises(_Captured):
        loader.fetch_audio(
            'video-id',
            tmp_path,
            'Song',
            song=_SONG,
            **({'audio_format': audio_format} if audio_format else {}),
        )
    [pp] = _FakeYoutubeDL.post_processors
    return _FakeYoutubeDL.captured, pp


class _WritingYoutubeDL(yt_dlp.YoutubeDL):
    """Downloads by writing :attr:`writes` into the template's folder,
    then runs the registered post-processors on it."""

    writes = 'Song.webm'

    def __init__(self, opts):
        super().__init__({**opts, 'quiet': True})
        self.registered = []

    def add_post_processor(self, pp, when='post_process'):
        self.registered.append(pp)

    def download(self, url_list):
        template = Path(self.params['outtmpl']['default'])
        written = template.parent / self.writes
        written.write_bytes(b'audio')
        info = {'filepath': str(written), 'ext': written.suffix.lstrip('.')}
        for pp in self.registered:
            pp.run(info)


def _without_ffmpeg(monkeypatch, codec: str, calls: list) -> None:
    """ffprobe says the download is *codec*; ffmpeg just writes the
    target (and records what it was asked)."""

    monkeypatch.setattr(_ExtractAudioPP, 'check_version', lambda self: None)
    monkeypatch.setattr(
        _ExtractAudioPP, 'get_audio_codec', lambda self, path: codec
    )

    def run_ffmpeg(self, path, target, acodec, options):
        calls.append(acodec)
        Path(target).write_bytes(b'out')

    monkeypatch.setattr(_ExtractAudioPP, 'run_ffmpeg', run_ffmpeg)


def _fetch(tmp_path, monkeypatch, writes, codec, **kwargs):
    calls: list = []
    _without_ffmpeg(monkeypatch, codec, calls)
    _WritingYoutubeDL.writes = writes
    monkeypatch.setattr(downloader_mod.yt_dlp, 'YoutubeDL', _WritingYoutubeDL)
    loader = Downloader(tmp_path, **kwargs)
    found = loader.fetch_audio('video-id', tmp_path, 'Song', song=_SONG)
    return found, calls


# ── The format choice and the extraction ───────────────────────────────


def test_off_by_default_converts_as_today(tmp_path, monkeypatch):
    assert DEFAULT_SETTINGS['keep_youtube_original'] is False
    assert Downloader(tmp_path).keep_youtube_original is False

    opts, pp = _options(tmp_path, monkeypatch)

    assert opts['format'] == 'bestaudio/best'
    assert pp._codec == 'mp3'
    assert pp._bitrate_bps == 320_000
    assert pp._copy_only is False


def test_on_prefers_opus_copy(tmp_path, monkeypatch):
    opts, pp = _options(tmp_path, monkeypatch, keep_youtube_original=True)

    assert opts['format'] == _OPUS_FIRST
    assert pp._copy_only is True
    assert pp._codec == 'best'
    assert pp._bitrate_bps is None

    found, calls = _fetch(
        tmp_path, monkeypatch, 'Song.webm', 'opus', keep_youtube_original=True
    )

    assert found == tmp_path / 'Song.opus'
    assert calls == ['copy']


def test_on_with_opus_avoided_takes_m4a(tmp_path, monkeypatch):
    avoid = {'avoid_formats': ['opus']}
    opts, pp = _options(
        tmp_path, monkeypatch, keep_youtube_original=True, slskd_settings=avoid
    )

    assert opts['format'] == 'bestaudio[ext=m4a]/bestaudio/best'
    assert pp._copy_only is True

    found, calls = _fetch(
        tmp_path,
        monkeypatch,
        'Song.m4a',
        'aac',
        keep_youtube_original=True,
        slskd_settings=avoid,
    )

    # Already AAC in an .m4a: kept as it is.
    assert found == tmp_path / 'Song.m4a'
    assert calls == []


def test_on_with_m4a_avoided_keeps_opus_only(tmp_path, monkeypatch):
    opts, _pp = _options(
        tmp_path,
        monkeypatch,
        keep_youtube_original=True,
        slskd_settings={'avoid_formats': ['m4a']},
    )

    assert opts['format'] == 'bestaudio[acodec=opus]/bestaudio/best'


def test_on_with_both_avoided_converts(tmp_path, monkeypatch):
    opts, pp = _options(
        tmp_path,
        monkeypatch,
        keep_youtube_original=True,
        slskd_settings={'avoid_formats': ['opus', 'm4a']},
    )

    assert opts['format'] == 'bestaudio/best'
    assert pp._copy_only is False
    assert pp._codec == 'mp3'
    assert pp._bitrate_bps == 320_000


def test_avoided_original_served_anyway_is_converted(tmp_path, monkeypatch):
    # YouTube had no AAC stream, so the last choice brought Opus, which
    # is avoided: it is converted to the Downloads format instead.
    found, calls = _fetch(
        tmp_path,
        monkeypatch,
        'Song.webm',
        'opus',
        keep_youtube_original=True,
        slskd_settings={'avoid_formats': ['opus']},
    )

    assert found == tmp_path / 'Song.mp3'
    assert calls == ['libmp3lame']


def test_maintenance_downloads_keep_their_own_format(tmp_path, monkeypatch):
    # Replace audio asks for a format: keep-original doesn't apply.
    opts, pp = _options(
        tmp_path, monkeypatch, keep_youtube_original=True, fetch_format='mp3'
    )

    assert opts['format'] == 'bestaudio/best'
    assert pp._copy_only is False
    assert pp._codec == 'mp3'


def test_soundcloud_keeps_its_own_rules(tmp_path, monkeypatch):
    _FakeYoutubeDL.captured = {}
    _FakeYoutubeDL.post_processors = []
    monkeypatch.setattr(downloader_mod.yt_dlp, 'YoutubeDL', _FakeYoutubeDL)
    loader = Downloader(tmp_path, keep_youtube_original=True)
    with pytest.raises(_Captured):
        loader.fetch_audio(
            'https://soundcloud.com/someone/a-track',
            tmp_path,
            'Song',
            song=_SONG,
        )

    assert 'preview' in _FakeYoutubeDL.captured['format']
    [pp] = _FakeYoutubeDL.post_processors
    assert pp._copy_only is False


# ── Tags, finding the file again, the source ────────────────────────────


def _sample(tmp_path: Path, name: str, codec: list[str]) -> Path:
    path = tmp_path / name
    subprocess.run(
        [
            'ffmpeg',
            '-v',
            'error',
            '-f',
            'lavfi',
            '-i',
            'sine=frequency=440:duration=1',
            *codec,
            str(path),
        ],
        check=True,
    )
    return path


_COVER = b'\xff\xd8\xff\xe0' + b'JFIF-cover-bytes' * 4


@_needs_ffmpeg
def test_opus_file_gets_tags_and_cover(tmp_path):
    path = _sample(tmp_path, 'Song.opus', ['-c:a', 'libopus'])

    embed_metadata(path, _SONG, cover_bytes=_COVER)

    audio = OggOpus(str(path))
    assert audio['title'] == ['Song']
    assert audio['artist'] == ['Artist']
    data, _mime = extract_embedded_cover(path)
    assert data == _COVER


@_needs_ffmpeg
def test_m4a_file_gets_tags_and_cover(tmp_path):
    path = _sample(tmp_path, 'Song.m4a', ['-c:a', 'aac'])

    embed_metadata(path, _SONG, cover_bytes=_COVER)

    audio = MP4(str(path))
    assert audio['\xa9nam'] == ['Song']
    assert audio['\xa9ART'] == ['Artist']
    data, _mime = extract_embedded_cover(path)
    assert data == _COVER


@pytest.mark.parametrize('ext', ['opus', 'm4a'])
def test_kept_original_is_found_again(tmp_path, ext):
    # The Downloads format is mp3, the file is the kept original: the
    # next run finds it instead of downloading it again.
    (tmp_path / f'Artist - Song.{ext}').write_bytes(b'audio')
    loader = Downloader(tmp_path, keep_youtube_original=True)

    assert loader.existing_filename_for(_SONG) == f'Artist - Song.{ext}'
    assert loader.find_existing_download(_SONG) == f'Artist - Song.{ext}'


@pytest.mark.parametrize(('ext', 'codec'), [('opus', 'opus'), ('m4a', 'aac')])
def test_kept_original_counts_as_youtube_sourced(ext, codec):
    file = f'Artist - Song.{ext}'
    entries = {file: {'file': file, 'codec': codec, 'title': 'Song'}}

    rows = yu.find_by_source(entries, {file: 'youtube-music'})

    assert [row['file'] for row in rows] == [file]


def test_aurral_does_not_promise_the_downloads_format(monkeypatch):
    settings = {
        'format': 'mp3',
        'bitrate': '320',
        'audio_providers': ['youtube-music'],
    }
    assert aurral.audio_quality(settings) == ('mp3', 320)

    kept = {**settings, 'keep_youtube_original': True}
    assert aurral.audio_quality(kept) == (None, None)

    both_avoided = {**kept, 'avoid_formats': ['opus', 'm4a']}
    assert aurral.audio_quality(both_avoided) == ('mp3', 320)


# ── The setting ─────────────────────────────────────────────────────────


class _Request:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def _save(monkeypatch, tmp_path: Path, payload):
    loader = SimpleNamespace(
        keep_youtube_original=False, download_dir=tmp_path
    )
    monkeypatch.setattr(app_state.state, 'settings', dict(DEFAULT_SETTINGS))
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setattr(app_state.state, 'downloader', loader)
    saved = asyncio.run(
        settings_routes.update_settings_endpoint(_Request(payload))
    )
    return saved, loader


def test_saving_the_switch_reaches_the_downloader(monkeypatch, tmp_path):
    saved, loader = _save(
        monkeypatch, tmp_path, {'keep_youtube_original': True}
    )
    assert saved['keep_youtube_original'] is True
    assert loader.keep_youtube_original is True

    # Only true is true.
    saved, loader = _save(
        monkeypatch, tmp_path, {'keep_youtube_original': 'yes'}
    )
    assert saved['keep_youtube_original'] is False
    assert loader.keep_youtube_original is False


@_needs_ffmpeg
def test_real_webm_opus_is_kept_as_opus_and_tagged(tmp_path):
    # YouTube's Opus stream comes in a .webm: copied into .opus, not
    # re-encoded, then tagged like any download.
    source = _sample(tmp_path, 'Song.webm', ['-c:a', 'libopus'])
    pp = _ExtractAudioPP(
        yt_dlp.YoutubeDL({'quiet': True, 'noprogress': True}),
        'mp3',
        '320',
        copy_only=True,
    )

    _files, info = pp.run({'filepath': str(source), 'ext': 'webm'})

    kept = Path(info['filepath'])
    assert kept == tmp_path / 'Song.opus'
    assert pp.get_audio_codec(str(kept)) == 'opus'
    embed_metadata(kept, _SONG, cover_bytes=_COVER)
    assert OggOpus(str(kept))['title'] == ['Song']
