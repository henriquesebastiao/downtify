"""Judging a file's real quality from its frequency cutoff and its encoder
signature (downtify/upgrade/true_quality.py)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from mutagen.oggopus import OggOpus

from downtify.upgrade import true_quality

pytestmark = pytest.mark.skipif(
    shutil.which('ffmpeg') is None or shutil.which('ffprobe') is None,
    reason='needs ffmpeg',
)

_SECONDS = 30


def _make(path: Path, source: str, *output: str) -> Path:
    subprocess.run(
        ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi']
        + ['-i', source, '-t', str(_SECONDS), *output, str(path)],
        check=True,
        capture_output=True,
        timeout=120,
    )
    return path


def _noise(rate: int = 44100) -> str:
    # A fixed seed: random noise made the 18.8 kHz cutoff land on either
    # side of a 500 Hz band now and then, and the windows disagreed.
    return f'anoisesrc=color=white:sample_rate={rate}:amplitude=0.5:seed=1'


def _brick_wall(hz: int) -> str:
    # What an encoder does: everything above *hz* gone. (ffmpeg's lowpass
    # only slopes down, which is how music fades, not a cutoff.)
    keep = f'lt(b,{round(hz / 44100 * 4096)})'
    return f"afftfilt=win_size=4096:real='re*{keep}':imag='im*{keep}'"


def _mp3_320(rate: int = 44100) -> list[str]:
    return ['-ar', str(rate), '-c:a', 'libmp3lame', '-b:a', '320k']


@pytest.fixture(scope='module')
def fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp('true_quality')


def test_wideband_mp3_320_is_full(fixtures: Path) -> None:
    path = _make(fixtures / 'wide.mp3', _noise(), *_mp3_320())

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'full', verdict
    assert verdict.est_kbps == 320
    assert verdict.cutoff_hz >= true_quality.FULL_CUTOFF_HZ


def test_16k_lowpassed_mp3_320_is_low(fixtures: Path) -> None:
    path = _make(
        fixtures / 'cut16.mp3',
        _noise(),
        '-af',
        _brick_wall(16000),
        *_mp3_320(),
    )

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'low', verdict
    assert verdict.est_kbps <= 160
    assert verdict.cutoff_hz < true_quality.LOW_CUTOFF_HZ


def test_19k_lowpassed_mp3_320_is_low_192(fixtures: Path) -> None:
    path = _make(
        fixtures / 'cut19.mp3',
        _noise(),
        '-af',
        _brick_wall(18800),
        *_mp3_320(),
    )

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'low', verdict
    assert verdict.est_kbps == 192


def test_quiet_full_band_file_is_unsure_not_low(fixtures: Path) -> None:
    path = _make(
        fixtures / 'quiet.mp3', _noise(), '-af', 'volume=-45dB', *_mp3_320()
    )

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'unsure', verdict


def test_silence_is_unsure(fixtures: Path) -> None:
    path = _make(
        fixtures / 'silence.mp3',
        'anullsrc=sample_rate=44100:channel_layout=stereo',
        *_mp3_320(),
    )

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'unsure', verdict


def test_unreadable_file_is_unsure_with_detail(tmp_path: Path) -> None:
    path = tmp_path / 'broken.mp3'
    path.write_bytes(b'not audio at all' * 100)

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'unsure'
    assert verdict.detail


def test_missing_file_is_unsure_with_detail(tmp_path: Path) -> None:
    verdict = true_quality.analyse(tmp_path / 'gone.mp3')

    assert verdict.kind == 'unsure'
    assert verdict.detail


def test_48k_ffmpeg_mp3_is_low_by_signature(fixtures: Path) -> None:
    # What Downtify makes from YouTube's Opus stream: full-band audio at
    # 48 kHz, written by ffmpeg (encoder tag Lavf...).
    path = _make(fixtures / 'yt48.mp3', _noise(48000), *_mp3_320(48000))

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'low', verdict
    assert verdict.est_kbps == 160
    assert verdict.detail == 'youtube-opus-signature'


def test_44k_lavf_mp3_without_cutoff_is_not_low(fixtures: Path) -> None:
    # Plenty of real 320s were written by ffmpeg too; the tag alone
    # must not count.
    path = _make(fixtures / 'lavf44.mp3', _noise(), *_mp3_320())

    verdict = true_quality.analyse(path)

    assert verdict.kind != 'low', verdict


def test_youtube_opus_file_is_low_by_signature(fixtures: Path) -> None:
    # ffmpeg always writes its own encoder tag, so set YouTube's afterwards.
    path = _make(
        fixtures / 'yt.opus', _noise(48000), '-c:a', 'libopus', '-b:a', '160k'
    )
    audio = OggOpus(path)
    audio['encoder'] = ['google/video-file']
    audio.save()

    verdict = true_quality.analyse(path)

    assert verdict.kind == 'low', verdict
    assert verdict.detail == 'youtube-opus-signature'


def test_can_analyse_with_ffmpeg_on_path() -> None:
    assert true_quality.can_analyse() is True


def test_missing_ffmpeg_is_unsure(fixtures: Path) -> None:
    path = _make(fixtures / 'any.mp3', _noise(), *_mp3_320())

    verdict = true_quality.analyse(path, ffmpeg='no-such-ffmpeg')

    assert verdict.kind == 'unsure'
    assert 'ffmpeg' in verdict.detail
