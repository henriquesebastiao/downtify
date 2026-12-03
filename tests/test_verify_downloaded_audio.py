"""Decoding each download once (``verify_downloaded_audio``): what counts
as damaged, what ffmpeg reports for real files, the check in yt-dlp's
audio extraction (on the downloaded stream, before it is converted),
when the file is kept anyway, and the setting. The download loop that
skips a damaged format is tested in ``test_downloader_extended.py``.
Offline; the tests that run ffmpeg are skipped without it."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yt_dlp
from loguru import logger
from yt_dlp.postprocessor.ffmpeg import FFmpegExtractAudioPP
from yt_dlp.utils import PostProcessingError

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import (
    Downloader,
    _audio_damaged,
    _damaged_source,
    _decode_audio,  # the real one: conftest stubs the module's
    _decode_summary,
    _DecodedAudio,
    _ExtractAudioPP,
    _progress_seconds,
    _UnreadableFormat,
)
from downtify.services import state as app_state
from downtify.services.settings import DEFAULT_SETTINGS
from downtify.web.routes import settings as settings_routes

_needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which('ffmpeg') and shutil.which('ffprobe')),
    reason='needs ffmpeg and ffprobe',
)

_DAMAGED = _DecodedAudio(3569.0, 158.0, 3)
_CLEAN = _DecodedAudio(240.0, 240.0, 0)


# ── What counts as damaged ──────────────────────────────────────────────


@pytest.mark.parametrize(
    ('header', 'decoded', 'errors', 'expected'),
    [
        (240.0, 240.0, 0, None),  # clean
        (240.0, 239.9, 49, 240.0),  # a few stray errors
        (240.0, 217.0, 0, None),  # 23 s short of 4:00: inside 10 %
        (20.0, 17.5, 0, 20.0),  # 2.5 s short of 0:20: inside 3 s
        (200.0, 240.0, 0, 200.0),  # longer than both say
        (None, 158.0, 0, None),  # no length to compare with
        (0.0, 158.0, 0, 0.0),
        (240.0, None, 0, 240.0),  # ffmpeg reported no length
        (None, 236.0, 0, 240.0),  # yt-dlp's length, 4 s short
    ],
)
def test_audio_that_is_not_damaged(header, decoded, errors, expected):
    assert _audio_damaged(header, decoded, errors, expected) is False


@pytest.mark.parametrize(
    ('header', 'decoded', 'errors', 'expected'),
    [
        (3569.0, 158.0, 0, None),  # header 59:29, 2:38 decode (774)
        (1572.0, 282.0, 0, None),  # 26:12, 4:42 decode
        (240.0, 215.0, 0, None),  # 25 s short of 4:00: past 10 %
        (20.0, 16.9, 0, None),  # 3.1 s short of 0:20: past 3 s
        (240.0, 240.0, 50, None),  # the right length, but errors
        (None, None, 1200, None),
        # The header agrees with what decodes, yt-dlp's length doesn't.
        (158.0, 158.0, 0, 282.0),
        # No header length at all (an Ogg file full of CRC errors).
        (None, 6.0, 4, 20.0),
    ],
)
def test_audio_that_is_damaged(header, decoded, errors, expected):
    assert _audio_damaged(header, decoded, errors, expected) is True


def test_the_expected_length_is_optional():
    assert _audio_damaged(240.0, 240.0, 0) is False
    assert _audio_damaged(3569.0, 158.0, 0) is True


def test_the_summary_says_what_decoded():
    assert _decode_summary(_DecodedAudio(3569.0, 158.4, 3)) == (
        '2:38 of 59:29 decoded, 3 decoding errors'
    )
    assert _decode_summary(_DecodedAudio(3569.0, 158.4, 3), 282.0) == (
        '2:38 of 59:29 decoded (expected 4:42), 3 decoding errors'
    )
    assert _decode_summary(_DecodedAudio(None, 61.0, 1)) == (
        '1:01 decoded, 1 decoding error'
    )
    assert _decode_summary(_DecodedAudio(None, None, 1200)) == (
        '1200 decoding errors'
    )


def test_the_decoded_length_is_where_the_progress_report_ends():
    report = '\n'.join([
        'out_time_us=N/A',
        'out_time_ms=N/A',
        'progress=continue',
        'out_time_us=80000000',
        'out_time_ms=80000000',
        'progress=continue',
        'out_time_us=158400000',
        'out_time_ms=158400000',
        'out_time=00:02:38.400000',
        'progress=end',
    ])
    assert _progress_seconds(report) == pytest.approx(158.4)
    assert _progress_seconds('out_time_us=N/A\nprogress=end\n') is None
    assert _progress_seconds('') is None


# ── Real files through ffmpeg ───────────────────────────────────────────


def _sine(path: Path, seconds: int = 20) -> Path:
    """*seconds* of a tone as FLAC (in Matroska for ``.mka``): ffmpeg's
    own encoder, so every build has it."""

    subprocess.run(
        [
            'ffmpeg',
            '-nostdin',
            '-v',
            'error',
            '-y',
            '-f',
            'lavfi',
            '-i',
            f'sine=frequency=440:duration={seconds}',
            '-c:a',
            'flac',
            str(path),
        ],
        check=True,
        timeout=60,
    )
    return path


def _cut_off(folder: Path) -> Path:
    """A 20-second Matroska file cut to its first quarter: the header,
    written up front, still says 20 seconds - like the damaged 774
    downloads, whose header promised far more than decodes."""

    whole = _sine(folder / 'whole.mka').read_bytes()
    cut = folder / 'cut.mka'
    cut.write_bytes(whole[: len(whole) // 4])
    return cut


@_needs_ffmpeg
def test_a_clean_file_decodes_to_its_full_length(tmp_path):
    audio = _decode_audio(_sine(tmp_path / 'clean.mka'))

    assert audio.header_seconds == pytest.approx(20, abs=0.1)
    assert audio.decoded_seconds == pytest.approx(20, abs=0.1)
    assert audio.errors == 0
    assert not _audio_damaged(*audio, 20.0)


@_needs_ffmpeg
def test_a_cut_off_file_decodes_short_of_its_header(tmp_path):
    audio = _decode_audio(_cut_off(tmp_path))

    assert audio.header_seconds == pytest.approx(20, abs=0.1)
    assert audio.decoded_seconds < 10
    assert _audio_damaged(*audio)


@_needs_ffmpeg
def test_a_corrupted_file_counts_every_decoding_error(tmp_path):
    # Bytes flipped all through the frames: the length is still right,
    # but each broken frame prints errors (about a thousand lines here).
    flac = bytearray(_sine(tmp_path / 'clean.flac').read_bytes())
    for i in range(len(flac) // 10, len(flac), 101):
        flac[i] ^= 0x55
    broken = tmp_path / 'broken.flac'
    broken.write_bytes(bytes(flac))

    audio = _decode_audio(broken)

    assert audio.header_seconds == pytest.approx(20, abs=0.1)
    assert audio.errors >= downloader_mod._DECODE_ERROR_LIMIT
    assert _audio_damaged(*audio)


# ── The check in yt-dlp's audio extraction ──────────────────────────────


def _extraction(*, verify: bool = True, progress=None) -> _ExtractAudioPP:
    report = None if progress is None else (lambda pct, m: progress.append(m))
    return _ExtractAudioPP(
        yt_dlp.YoutubeDL({'quiet': True}), 'mp3', '320', verify, report
    )


def _converting(monkeypatch, steps: list) -> None:
    """yt-dlp's conversion, noting what it was given, writing an MP3."""

    def convert(self, information):
        source = Path(information['filepath'])
        steps.append(('convert', source.name))
        target = source.with_suffix('.mp3')
        target.write_bytes(b'mp3')
        return [str(source)], {
            **information,
            'filepath': str(target),
            'ext': 'mp3',
        }

    monkeypatch.setattr(FFmpegExtractAudioPP, 'run', convert)


def _decoding(monkeypatch, steps: list, result: _DecodedAudio) -> None:
    def decode(path):
        steps.append(('decode', path.name))
        return result

    monkeypatch.setattr(downloader_mod, '_decode_audio', decode)


def _info(source: Path, **extra) -> dict:
    return {'filepath': str(source), 'ext': 'webm', 'format_id': '774'} | (
        extra
    )


def test_the_download_is_checked_before_it_is_converted(tmp_path, monkeypatch):
    source = tmp_path / 'Song.webm'
    source.write_bytes(b'opus')
    steps, progress = [], []
    _decoding(monkeypatch, steps, _CLEAN)
    _converting(monkeypatch, steps)
    pp = _extraction(progress=progress)

    pp.run(_info(source, duration=240))

    assert steps == [('decode', 'Song.webm'), ('convert', 'Song.webm')]
    assert pp.written == tmp_path / 'Song.mp3'
    assert pp.damaged is None
    assert progress == ['Checking audio', 'Converting']


def test_a_damaged_download_is_not_converted(tmp_path, monkeypatch):
    source = tmp_path / 'Song.webm'
    source.write_bytes(b'opus')
    steps = []
    _decoding(monkeypatch, steps, _DAMAGED)
    _converting(monkeypatch, steps)
    pp = _extraction()

    with pytest.raises(PostProcessingError, match='damaged audio'):
        pp.run(_info(source, duration=282))

    assert steps == [('decode', 'Song.webm')]
    assert pp.damaged == (
        '774',
        source,
        '2:38 of 59:29 decoded (expected 4:42), 3 decoding errors',
    )
    # The download stays for the caller to remove; nothing was written.
    assert sorted(p.name for p in tmp_path.iterdir()) == ['Song.webm']


def test_yt_dlps_length_catches_a_header_without_one(tmp_path, monkeypatch):
    source = tmp_path / 'Song.webm'
    source.write_bytes(b'opus')
    steps = []
    _decoding(monkeypatch, steps, _DecodedAudio(None, 6.0, 4))
    _converting(monkeypatch, steps)
    pp = _extraction()

    with pytest.raises(PostProcessingError):
        pp.run(_info(source, duration=20.0))

    assert pp.damaged[2] == '0:06 decoded (expected 0:20), 4 decoding errors'


def test_with_the_check_off_the_extraction_decodes_nothing(
    tmp_path, monkeypatch
):
    source = tmp_path / 'Song.webm'
    source.write_bytes(b'opus')
    steps, progress = [], []
    _decoding(monkeypatch, steps, _DAMAGED)
    _converting(monkeypatch, steps)
    pp = _extraction(verify=False, progress=progress)

    pp.run(_info(source))

    assert steps == [('convert', 'Song.webm')]
    assert progress == []


class _Quiet:
    """A yt-dlp logger that says nothing."""

    def debug(self, msg):
        pass

    info = warning = error = debug


def _local_ydl_options(folder: Path) -> dict:
    """Options for a real yt-dlp download of a local file: no network."""

    return {
        'format': 'bestaudio/best',
        'outtmpl': str(folder / 'Song.%(ext)s'),
        'enable_file_urls': True,
        'overwrites': True,
        'quiet': True,
        'noprogress': True,
        'logger': _Quiet(),
    }


@_needs_ffmpeg
def test_yt_dlp_leaves_only_the_damaged_download_behind(tmp_path, monkeypatch):
    # A real yt-dlp run (of a local file) with the real check and the
    # real ffmpeg: when the extraction raises, yt-dlp leaves the
    # download where it is and nothing converted beside it.
    monkeypatch.setattr(downloader_mod, '_decode_audio', _decode_audio)
    cut = _cut_off(tmp_path)
    out = tmp_path / 'out'
    out.mkdir()
    loader = Downloader(tmp_path / 'library')

    with pytest.raises(_UnreadableFormat) as caught:
        loader._run_ytdlp(
            cut.as_uri(), _local_ydl_options(out), 'm4a', '128', verify=True
        )

    assert sorted(p.name for p in out.iterdir()) == ['Song.mka']
    assert caught.value.path == out / 'Song.mka'
    assert caught.value.format_id
    assert 'of 0:20 decoded' in caught.value.problem
    assert isinstance(caught.value.cause, downloader_mod._DamagedAudio)
    downloader_mod._discard_unreadable(caught.value.path, out)
    assert list(out.iterdir()) == []


@_needs_ffmpeg
def test_yt_dlp_converts_a_clean_download_after_the_check(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(downloader_mod, '_decode_audio', _decode_audio)
    whole = _sine(tmp_path / 'whole.mka')
    out = tmp_path / 'out'
    out.mkdir()
    loader = Downloader(tmp_path / 'library')

    done = loader._run_ytdlp(
        whole.as_uri(), _local_ydl_options(out), 'm4a', '128', verify=True
    )

    assert done.written == out / 'Song.m4a'
    assert sorted(p.name for p in out.iterdir()) == ['Song.m4a']


# ── When the file is kept anyway ────────────────────────────────────────


def _check(
    monkeypatch, path: Path, decode, format_id: str = '774'
) -> tuple[str | None, list[str]]:
    """Run the check on *path* with *decode* standing in for ffmpeg;
    its answer and what it logged at warning level."""

    monkeypatch.setattr(downloader_mod, '_decode_audio', decode)
    logged: list[str] = []
    sink = logger.add(
        lambda message: logged.append(str(message)), level='WARNING'
    )
    try:
        found = _damaged_source(path, format_id, None)
    finally:
        logger.remove(sink)
    return found, logged


def test_a_damaged_file_of_a_known_format_is_reported(tmp_path, monkeypatch):
    song = tmp_path / 'Song.webm'
    song.write_bytes(b'opus')

    found, logged = _check(monkeypatch, song, lambda path: _DAMAGED)

    assert found == '2:38 of 59:29 decoded, 3 decoding errors'
    assert logged == []


def test_a_damaged_file_of_an_unknown_format_is_kept(tmp_path, monkeypatch):
    song = tmp_path / 'Song.webm'
    song.write_bytes(b'opus')

    found, logged = _check(
        monkeypatch, song, lambda path: _DAMAGED, format_id=''
    )

    assert found is None
    assert any('format is unknown' in line for line in logged)


def test_a_check_that_fails_keeps_the_file(tmp_path, monkeypatch):
    song = tmp_path / 'Song.webm'
    song.write_bytes(b'opus')

    def timed_out(path):
        raise subprocess.TimeoutExpired(['ffmpeg'], 300)

    found, logged = _check(monkeypatch, song, timed_out)

    assert found is None
    assert any('Could not check the audio' in line for line in logged)


def test_without_a_file_there_is_nothing_to_check(tmp_path, monkeypatch):
    asked = []

    found, logged = _check(monkeypatch, tmp_path / 'missing', asked.append)

    assert found is None
    assert asked == []
    assert any('no file' in line for line in logged)


def test_missing_ffmpeg_fails_the_check_not_the_download(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(downloader_mod.shutil, 'which', lambda name: None)

    with pytest.raises(RuntimeError, match='not installed'):
        _decode_audio(tmp_path / 'Song.opus')


def test_ffmpeg_that_decodes_nothing_fails_the_check(tmp_path, monkeypatch):
    monkeypatch.setattr(
        downloader_mod.shutil, 'which', lambda name: f'/usr/bin/{name}'
    )
    monkeypatch.setattr(
        downloader_mod,
        '_run_tool',
        lambda command: subprocess.CompletedProcess(
            command, 1, '', 'Song.opus: Invalid data found\n'
        ),
    )

    with pytest.raises(RuntimeError, match='Invalid data found'):
        _decode_audio(tmp_path / 'Song.opus')


# ── The setting ─────────────────────────────────────────────────────────


class _Request:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def _save(
    monkeypatch, tmp_path: Path, payload
) -> tuple[dict, SimpleNamespace]:
    loader = SimpleNamespace(
        verify_downloaded_audio=True, download_dir=tmp_path
    )
    monkeypatch.setattr(app_state.state, 'settings', dict(DEFAULT_SETTINGS))
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setattr(app_state.state, 'downloader', loader)
    saved = asyncio.run(
        settings_routes.update_settings_endpoint(_Request(payload))
    )
    return saved, loader


def test_the_check_is_on_by_default(tmp_path):
    assert DEFAULT_SETTINGS['verify_downloaded_audio'] is True
    assert Downloader(tmp_path).verify_downloaded_audio is True
    loader = Downloader(tmp_path, verify_downloaded_audio=False)
    assert loader.verify_downloaded_audio is False


def test_saving_the_switch_reaches_the_downloader(monkeypatch, tmp_path):
    saved, loader = _save(
        monkeypatch, tmp_path, {'verify_downloaded_audio': False}
    )
    assert saved['verify_downloaded_audio'] is False
    assert loader.verify_downloaded_audio is False

    # Only true is true.
    saved, loader = _save(
        monkeypatch, tmp_path, {'verify_downloaded_audio': 'yes'}
    )
    assert saved['verify_downloaded_audio'] is False
    assert loader.verify_downloaded_audio is False

    saved, loader = _save(
        monkeypatch, tmp_path, {'verify_downloaded_audio': True}
    )
    assert saved['verify_downloaded_audio'] is True
    assert loader.verify_downloaded_audio is True
