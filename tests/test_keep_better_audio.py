"""Only replace with equal or better audio (``overwrite_keep_better``):
a song downloaded again only replaces the file of the same name when its
audio is at least as good (downtify/upgrade/audio_quality.py and the staging in
``Downloader._fetch_unless_worse`` / ``_finalize_local_source``)."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Optional

import pytest
from loguru import logger
from mutagen.flac import Picture
from mutagen.id3 import ID3
from mutagen.oggopus import OggOpus

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import Downloader
from downtify.integrations import aurral
from downtify.library.catalog import UPGRADE_STAGING_MARKER
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.upgrade import audio_quality
from downtify.upgrade.audio_quality import (
    EQUAL_SHARE,
    AudioQuality,
    at_least_as_good,
    describe_quality,
    probe_quality,
    quality_from_probe,
)
from downtify.web.routes import settings as settings_routes

_needs_ffmpeg = pytest.mark.skipif(
    shutil.which('ffmpeg') is None or shutil.which('ffprobe') is None,
    reason='no ffmpeg/ffprobe',
)

OPUS_256 = AudioQuality('opus', False, 256_000.0)
OPUS_130 = AudioQuality('opus', False, 130_000.0)
MP3_320 = AudioQuality('mp3', False, 320_000.0)
FLAC = AudioQuality('flac', True, 900_000.0)


# ── The comparison ──────────────────────────────────────────────────────


def test_lossless_beats_lossy_and_lossless_files_are_equal():
    assert at_least_as_good(FLAC, OPUS_256)
    assert not at_least_as_good(MP3_320, FLAC)
    # Bitrate doesn't matter between lossless files.
    assert at_least_as_good(AudioQuality('alac', True, 500_000.0), FLAC)
    assert at_least_as_good(FLAC, AudioQuality('pcm_s16le', True, None))


def test_lossy_files_compare_by_bitrate_within_the_tolerance():
    old = AudioQuality('opus', False, 256_000.0)
    edge = 256_000.0 * EQUAL_SHARE
    assert at_least_as_good(AudioQuality('opus', False, edge), old)
    assert not at_least_as_good(AudioQuality('opus', False, edge - 1), old)
    assert at_least_as_good(OPUS_256, OPUS_130)
    assert not at_least_as_good(OPUS_130, OPUS_256)
    # Codecs aren't weighed against each other.
    assert at_least_as_good(AudioQuality('mp3', False, 256_000.0), old)


def test_a_step_down_in_bitrate_is_never_within_the_tolerance():
    steps = [320, 256, 192, 160, 128]
    for higher, lower in zip(steps, steps[1:]):
        assert not at_least_as_good(
            AudioQuality('mp3', False, lower * 1000.0),
            AudioQuality('mp3', False, higher * 1000.0),
        )


def test_what_cant_be_told_lets_the_download_replace():
    assert at_least_as_good(None, OPUS_256)
    assert at_least_as_good(OPUS_130, None)
    assert at_least_as_good(None, None)
    unknown = AudioQuality('opus', False, None)
    assert at_least_as_good(unknown, OPUS_256)
    assert at_least_as_good(OPUS_130, unknown)
    # Lossy against lossless needs no bitrate.
    assert not at_least_as_good(unknown, FLAC)


def test_qualities_are_described_for_the_log():
    assert describe_quality(OPUS_256) == 'opus 256 kbit/s'
    assert describe_quality(FLAC) == 'flac lossless'
    assert describe_quality(AudioQuality('aac', False, None)) == 'aac'
    assert describe_quality(None) == 'unreadable'


def _probe(codec='opus', *, sizes=(), duration='10.0', fmt=None):
    return {
        'streams': [{'codec_name': codec, 'duration': duration}],
        'format': {'duration': '99.0', 'bit_rate': '999999'}
        if fmt is None
        else fmt,
        'packets': [{'size': str(size)} for size in sizes],
    }


def test_the_bitrate_comes_from_the_audio_packets_alone():
    # 10 s of 32 000-byte packets: 256 kbit/s, whatever the container's
    # own bit_rate (inflated by a cover) says.
    quality = quality_from_probe(_probe(sizes=[32_000] * 10))
    assert quality == AudioQuality('opus', False, 25_600.0 * 10)


def test_the_container_length_stands_in_for_a_missing_stream_length():
    probe = _probe(sizes=[1000] * 8, duration=None, fmt={'duration': '2'})
    assert quality_from_probe(probe).bit_rate == 32_000.0


def test_probe_answers_without_audio_or_length():
    assert quality_from_probe({}) is None
    assert quality_from_probe({'streams': [{'codec_name': ''}]}) is None
    no_length = quality_from_probe(_probe(sizes=[100], duration='0', fmt={}))
    assert no_length == AudioQuality('opus', False, None)
    no_packets = quality_from_probe(_probe(sizes=()))
    assert no_packets.bit_rate is None
    assert quality_from_probe(_probe('pcm_s24le', sizes=[1])).lossless
    assert quality_from_probe(_probe('FLAC', sizes=[1])).codec == 'flac'


def test_probing_fails_soft(tmp_path, monkeypatch):
    path = tmp_path / 'song.opus'
    path.write_bytes(b'x')
    monkeypatch.setattr(audio_quality.shutil, 'which', lambda name: None)
    assert probe_quality(path) is None

    monkeypatch.setattr(audio_quality.shutil, 'which', lambda name: name)

    def failing(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(audio_quality.subprocess, 'run', failing)
    assert probe_quality(path) is None

    def listing(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0, b'[1, 2]', b'')

    monkeypatch.setattr(audio_quality.subprocess, 'run', listing)
    assert probe_quality(path) is None

    def answer(*args, **kwargs):
        out = json.dumps(_probe(sizes=[32_000] * 10)).encode()
        return subprocess.CompletedProcess(args[0], 0, out, b'')

    monkeypatch.setattr(audio_quality.subprocess, 'run', answer)
    assert probe_quality(path) == AudioQuality('opus', False, 256_000.0)


# ── Downloads (fetching and probing faked) ──────────────────────────────

# A known video with an album and a cover: no YouTube Music lookup.
SONG = {
    'name': 'Song',
    'artists': ['Artist'],
    'youtube_id': 'abc123def45',
    'album_name': 'Album',
    'cover_url': 'https://example.com/cover.jpg',
}

#: File contents the fake probe understands.
QUALITIES = {
    b'opus-256': OPUS_256,
    b'opus-130': OPUS_130,
    b'opus-250': AudioQuality('opus', False, 250_000.0),
    b'aac-128': AudioQuality('aac', False, 128_000.0),
    b'aac-320': AudioQuality('aac', False, 320_000.0),
    b'flac': FLAC,
}


class _Run:
    """One faked download: what fetch_audio writes, and what was probed
    and reported."""

    def __init__(self, monkeypatch, loader: Downloader, new: bytes, ext: str):
        self.fetched: list[str] = []
        self.probed: list[str] = []
        self.outcomes: list[tuple[str, str]] = []
        self.messages: list[str] = []
        self.downloaded: list[str] = []
        self.tagged: list[str] = []
        self.logs: list[str] = []

        def fetch_audio(
            video_id, target_dir, basename, *, song, progress_cb=None, **kw
        ):
            self.fetched.append(basename)
            path = Path(target_dir) / f'{basename}.{ext}'
            path.write_bytes(new)
            return path

        def probe(path: Path) -> Optional[AudioQuality]:
            self.probed.append(Path(path).name)
            return QUALITIES.get(Path(path).read_bytes())

        def tag_file(final_path, *args, **kwargs):
            self.tagged.append(Path(final_path).name)
            return True

        monkeypatch.setattr(loader, 'fetch_audio', fetch_audio)
        monkeypatch.setattr(loader, '_tag_file', tag_file)
        monkeypatch.setattr(downloader_mod, 'probe_quality', probe)
        loader.on_outcome = lambda song, outcome, filename='': (
            self.outcomes.append((outcome, filename))
        )
        loader.on_downloaded = lambda song, filename: self.downloaded.append(
            filename
        )
        self.loader = loader

    def download(self, song: Optional[dict[str, Any]] = None) -> str:
        sink = logger.add(
            lambda message: self.logs.append(message.record['message']),
            level='INFO',
        )
        try:
            return self.loader.download(
                dict(song or SONG),
                progress_cb=lambda pct, msg, provider=None: (
                    self.messages.append(msg)
                ),
            )
        finally:
            logger.remove(sink)


def _loader(tmp_path: Path, **kwargs) -> Downloader:
    kwargs.setdefault('overwrite_keep_better', True)
    kwargs.setdefault('audio_format', 'original')
    return Downloader(tmp_path, **kwargs)


def _existing(tmp_path: Path, name: str, data: bytes) -> tuple[Path, int]:
    path = tmp_path / name
    path.write_bytes(data)
    old = time.time() - 86_400
    os.utime(path, (old, old))
    return path, path.stat().st_mtime_ns


def _staged_leftovers(folder: Path) -> list[str]:
    return [
        p.name for p in folder.iterdir() if UPGRADE_STAGING_MARKER in p.name
    ]


def test_a_worse_download_keeps_the_file_untouched(tmp_path, monkeypatch):
    loader = _loader(tmp_path)
    old, mtime = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'opus-130', 'opus')

    result = run.download()

    assert result == 'Artist - Song.opus'
    assert old.read_bytes() == b'opus-256'
    assert old.stat().st_mtime_ns == mtime
    assert run.fetched == [f'Artist - Song{UPGRADE_STAGING_MARKER}']
    assert not _staged_leftovers(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ['Artist - Song.opus']
    # Ends like a song already in the library: skipped, no new file.
    assert run.outcomes == [
        (downloader_mod.OUTCOME_SKIPPED, 'Artist - Song.opus')
    ]
    assert run.messages[-1] == 'Already downloaded'
    assert not run.downloaded
    assert not run.tagged
    assert (
        'Kept Artist - Song.opus (opus 256 kbit/s); the new download '
        '(opus 130 kbit/s) is not as good'
    ) in run.logs


@pytest.mark.parametrize('new', [b'opus-256', b'opus-250', b'flac'])
def test_an_equal_or_better_download_replaces_the_file(
    tmp_path, monkeypatch, new
):
    loader = _loader(tmp_path)
    old, _ = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, new, 'opus')

    result = run.download()

    assert result == 'Artist - Song.opus'
    assert old.read_bytes() == new
    assert not _staged_leftovers(tmp_path)
    assert run.outcomes == [
        (downloader_mod.OUTCOME_COMPLETED, 'Artist - Song.opus')
    ]
    assert run.downloaded == ['Artist - Song.opus']
    # Tagged once it has its library name, not while staged.
    assert run.tagged == ['Artist - Song.opus']


def test_a_worse_download_in_another_format_adds_no_second_file(
    tmp_path, monkeypatch
):
    loader = _loader(tmp_path)
    old, mtime = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'aac-128', 'm4a')

    assert run.download() == 'Artist - Song.opus'

    assert sorted(p.name for p in tmp_path.iterdir()) == ['Artist - Song.opus']
    assert old.stat().st_mtime_ns == mtime
    assert run.outcomes[-1][0] == downloader_mod.OUTCOME_SKIPPED


def test_a_better_download_in_another_format_is_added_as_before(
    tmp_path, monkeypatch
):
    loader = _loader(tmp_path)
    old, _ = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'aac-320', 'm4a')

    assert run.download() == 'Artist - Song.m4a'

    # Today's behaviour: the new file joins the old one.
    assert old.read_bytes() == b'opus-256'
    assert (tmp_path / 'Artist - Song.m4a').read_bytes() == b'aac-320'
    assert not _staged_leftovers(tmp_path)
    assert run.outcomes[-1] == (
        downloader_mod.OUTCOME_COMPLETED,
        'Artist - Song.m4a',
    )


def test_the_file_with_the_same_extension_is_the_one_compared(
    tmp_path, monkeypatch
):
    loader = _loader(tmp_path)
    _existing(tmp_path, 'Artist - Song.m4a', b'aac-128')
    opus, _ = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'opus-130', 'opus')

    assert run.download() == 'Artist - Song.opus'
    assert opus.read_bytes() == b'opus-256'
    assert run.probed[0] == 'Artist - Song.opus'


def test_an_unreadable_library_file_is_replaced_without_probing_the_new(
    tmp_path, monkeypatch
):
    loader = _loader(tmp_path)
    old, _ = _existing(tmp_path, 'Artist - Song.opus', b'garbage')
    run = _Run(monkeypatch, loader, b'opus-130', 'opus')

    assert run.download() == 'Artist - Song.opus'
    assert old.read_bytes() == b'opus-130'
    assert run.probed == ['Artist - Song.opus']


def test_an_unreadable_download_replaces_as_today(tmp_path, monkeypatch):
    loader = _loader(tmp_path)
    old, _ = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'unreadable', 'opus')

    assert run.download() == 'Artist - Song.opus'
    assert old.read_bytes() == b'unreadable'
    assert run.outcomes[-1][0] == downloader_mod.OUTCOME_COMPLETED


def test_without_a_file_of_that_name_nothing_is_staged_or_probed(
    tmp_path, monkeypatch
):
    loader = _loader(tmp_path)
    run = _Run(monkeypatch, loader, b'opus-130', 'opus')

    assert run.download() == 'Artist - Song.opus'
    assert run.fetched == ['Artist - Song']
    assert not run.probed


def test_off_by_default_downloads_over_the_file_without_probing(
    tmp_path, monkeypatch
):
    loader = Downloader(tmp_path, audio_format='original')
    assert loader.overwrite_keep_better is False
    old, _ = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'opus-130', 'opus')

    assert run.download() == 'Artist - Song.opus'
    assert old.read_bytes() == b'opus-130'
    assert run.fetched == ['Artist - Song']
    assert not run.probed


def test_downloaders_built_without_init_keep_todays_behaviour(
    tmp_path, monkeypatch
):
    loader = Downloader(tmp_path, audio_format='original')
    del loader.overwrite_keep_better
    old, _ = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'opus-130', 'opus')

    assert run.download() == 'Artist - Song.opus'
    assert old.read_bytes() == b'opus-130'
    assert not run.probed


def test_with_download_again_off_the_song_is_skipped_as_before(
    tmp_path, monkeypatch
):
    loader = _loader(tmp_path, overwrite_existing_files=False)
    old, mtime = _existing(tmp_path, 'Artist - Song.opus', b'opus-130')
    run = _Run(monkeypatch, loader, b'flac', 'flac')

    assert run.download() == 'Artist - Song.opus'
    assert not run.fetched
    assert not run.probed
    assert old.stat().st_mtime_ns == mtime
    assert run.messages == ['Already downloaded']


def test_a_failed_staged_download_leaves_nothing_behind(tmp_path, monkeypatch):
    loader = _loader(tmp_path)
    old, mtime = _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'opus-130', 'opus')

    def broken_fetch(video_id, target_dir, basename, **kwargs):
        (Path(target_dir) / f'{basename}.webm').write_bytes(b'half')
        raise RuntimeError('conversion failed')

    monkeypatch.setattr(loader, 'fetch_audio', broken_fetch)

    with pytest.raises(RuntimeError, match='conversion failed'):
        run.download()
    assert old.read_bytes() == b'opus-256'
    assert old.stat().st_mtime_ns == mtime
    assert not _staged_leftovers(tmp_path)
    assert run.outcomes == [(downloader_mod.OUTCOME_FAILED, '')]


def test_same_song_downloads_take_turns_while_files_are_weighed(
    tmp_path, monkeypatch
):
    loader = _loader(tmp_path)
    _existing(tmp_path, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'opus-256', 'opus')
    active: list[int] = []
    overlap: list[int] = []
    lock = threading.Lock()

    def slow_fetch(video_id, target_dir, basename, **kwargs):
        with lock:
            active.append(1)
            overlap.append(len(active))
        time.sleep(0.1)
        path = Path(target_dir) / f'{basename}.opus'
        path.write_bytes(b'opus-256')
        with lock:
            active.pop()
        return path

    monkeypatch.setattr(loader, 'fetch_audio', slow_fetch)
    threads = [threading.Thread(target=run.download) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert overlap == [1, 1]
    assert not _staged_leftovers(tmp_path)


# ── slskd copies ────────────────────────────────────────────────────────


def _slskd(tmp_path, monkeypatch, loader: Downloader, data: bytes) -> Path:
    transfers = tmp_path / 'slskd'
    transfers.mkdir()
    source = transfers / 'track.opus'
    source.write_bytes(data)
    loader.slskd_settings['leave_in_place'] = False
    loader.slskd_settings['source_dir'] = str(transfers)
    monkeypatch.setattr(
        loader,
        '_resolve_source',
        lambda song, progress_cb, **kw: (None, None, 'slskd', source),
    )
    # The fake bytes stand in for audio that passes verification.
    monkeypatch.setattr(
        downloader_mod, '_valid_imported_audio', lambda p: True
    )
    return source


def test_a_worse_slskd_file_is_not_copied_in(tmp_path, monkeypatch):
    music = tmp_path / 'music'
    loader = _loader(music)
    old, mtime = _existing(music, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'unused', 'opus')
    source = _slskd(tmp_path, monkeypatch, loader, b'opus-130')

    assert run.download() == 'Artist - Song.opus'
    assert not run.fetched
    assert not run.tagged

    assert old.read_bytes() == b'opus-256'
    assert old.stat().st_mtime_ns == mtime
    # Not taken: the transfer stays in slskd's folder.
    assert source.read_bytes() == b'opus-130'
    assert run.outcomes[-1] == (
        downloader_mod.OUTCOME_SKIPPED,
        'Artist - Song.opus',
    )


def test_an_equal_slskd_file_is_copied_in_as_before(tmp_path, monkeypatch):
    music = tmp_path / 'music'
    loader = _loader(music)
    old, _ = _existing(music, 'Artist - Song.opus', b'opus-256')
    run = _Run(monkeypatch, loader, b'unused', 'opus')
    source = _slskd(tmp_path, monkeypatch, loader, b'opus-250')

    assert run.download() == 'Artist - Song.opus'

    assert old.read_bytes() == b'opus-250'
    assert run.tagged == ['Artist - Song.opus']
    # Imported: the transfer is removed, as before.
    assert not source.exists()
    assert run.outcomes[-1][0] == downloader_mod.OUTCOME_COMPLETED


# ── Settings ────────────────────────────────────────────────────────────


class _JsonRequest:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def _save(monkeypatch, payload, loader):
    monkeypatch.setattr(
        app_state.state, 'settings', dict(app_settings.DEFAULT_SETTINGS)
    )
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setattr(app_state.state, 'downloader', loader)
    return asyncio.run(
        settings_routes.update_settings_endpoint(
            _JsonRequest(payload), client_id=''
        )
    )


def test_the_setting_is_off_by_default_and_saved_as_a_bool(
    tmp_path, monkeypatch
):
    assert app_settings.DEFAULT_SETTINGS['overwrite_keep_better'] is False
    fake = Downloader.__new__(Downloader)
    assert getattr(fake, 'overwrite_keep_better', False) is False

    loader = Downloader(tmp_path)
    out = _save(monkeypatch, {'overwrite_keep_better': True}, loader)
    assert out['overwrite_keep_better'] is True
    assert loader.overwrite_keep_better is True

    out = _save(monkeypatch, {'overwrite_keep_better': 'yes'}, loader)
    assert out['overwrite_keep_better'] is False
    assert loader.overwrite_keep_better is False


def test_the_aurral_hand_over_never_weighs_files(tmp_path):
    loader = Downloader(tmp_path / 'music', overwrite_keep_better=True)
    copy = aurral.handover_downloader(loader, tmp_path / 'job')
    assert copy.overwrite_keep_better is False
    assert loader.overwrite_keep_better is True


# ── Real files (ffmpeg) ─────────────────────────────────────────────────


def _encode(path: Path, *codec: str, seconds: int = 6) -> Path:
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
            f'anoisesrc=d={seconds}:c=pink:a=0.5',
            '-ac',
            '2',
            *codec,
            str(path),
        ],
        check=True,
    )
    return path


def _mp3(path: Path, kbps: int) -> Path:
    return _encode(path, '-c:a', 'libmp3lame', '-b:a', f'{kbps}k')


def _with_big_cover(path: Path) -> Path:
    audio = OggOpus(str(path))
    picture = Picture()
    picture.type = 3
    picture.mime = 'image/jpeg'
    picture.data = b'\xff\xd8' + os.urandom(400_000)
    audio['metadata_block_picture'] = [
        base64.b64encode(picture.write()).decode('ascii')
    ]
    audio.save()
    return path


@_needs_ffmpeg
def test_real_files_are_measured_and_compared(tmp_path):
    high = probe_quality(_mp3(tmp_path / 'high.mp3', 320))
    low = probe_quality(_mp3(tmp_path / 'low.mp3', 128))
    flac = probe_quality(_encode(tmp_path / 'song.flac', '-c:a', 'flac'))

    assert high.codec == low.codec == 'mp3'
    assert high.bit_rate == pytest.approx(320_000, rel=0.05)
    assert low.bit_rate == pytest.approx(128_000, rel=0.05)
    assert flac.lossless
    assert not high.lossless
    assert not at_least_as_good(low, high)
    assert at_least_as_good(high, low)
    assert at_least_as_good(flac, high)
    assert not at_least_as_good(high, flac)
    assert probe_quality(tmp_path / 'missing.mp3') is None


@_needs_ffmpeg
def test_an_embedded_cover_doesnt_count_as_audio(tmp_path):
    plain = _encode(tmp_path / 'plain.opus', '-c:a', 'libopus', '-b:a', '96k')
    covered = tmp_path / 'covered.opus'
    shutil.copy(plain, covered)
    _with_big_cover(covered)
    assert covered.stat().st_size > plain.stat().st_size + 400_000

    assert probe_quality(covered).bit_rate == pytest.approx(
        probe_quality(plain).bit_rate, rel=0.01
    )


def _real_run(monkeypatch, loader: Downloader, new: Path) -> list[str]:
    fetched: list[str] = []

    def fetch_audio(video_id, target_dir, basename, **kwargs):
        fetched.append(basename)
        path = Path(target_dir) / f'{basename}{new.suffix}'
        shutil.copy(new, path)
        return path

    monkeypatch.setattr(loader, 'fetch_audio', fetch_audio)
    return fetched


@_needs_ffmpeg
def test_a_real_lower_bitrate_download_keeps_the_library_file(
    tmp_path, monkeypatch
):
    music = tmp_path / 'music'
    loader = _loader(music, audio_format='mp3')
    library = _mp3(music / 'Artist - Song.mp3', 320)
    old = time.time() - 86_400
    os.utime(library, (old, old))
    before = library.read_bytes(), library.stat().st_mtime_ns
    _real_run(monkeypatch, loader, _mp3(tmp_path / 'new.mp3', 128))

    assert loader.download(dict(SONG)) == 'Artist - Song.mp3'

    assert (library.read_bytes(), library.stat().st_mtime_ns) == before
    assert sorted(p.name for p in music.iterdir()) == ['Artist - Song.mp3']


@_needs_ffmpeg
def test_a_real_lossless_download_joins_a_lossy_file(tmp_path, monkeypatch):
    music = tmp_path / 'music'
    loader = _loader(music, audio_format='mp3')
    _mp3(music / 'Artist - Song.mp3', 320)
    fetched = _real_run(
        monkeypatch,
        loader,
        _encode(tmp_path / 'new.flac', '-c:a', 'flac'),
    )

    assert loader.download(dict(SONG)) == 'Artist - Song.flac'
    assert fetched == [f'Artist - Song{UPGRADE_STAGING_MARKER}']
    assert sorted(p.name for p in music.iterdir()) == [
        'Artist - Song.flac',
        'Artist - Song.mp3',
    ]


@_needs_ffmpeg
def test_a_real_better_download_replaces_and_is_tagged(tmp_path, monkeypatch):
    music = tmp_path / 'music'
    loader = _loader(music, audio_format='mp3')
    library = _mp3(music / 'Artist - Song.mp3', 128)
    _real_run(monkeypatch, loader, _mp3(tmp_path / 'new.mp3', 320))

    assert loader.download(dict(SONG)) == 'Artist - Song.mp3'

    assert probe_quality(library).bit_rate == pytest.approx(320_000, rel=0.05)
    assert str(ID3(str(library))['TIT2']) == 'Song'
    assert not _staged_leftovers(music)
