"""ReplayGain tags (downtify/tagging/replaygain.py): the numbers, the tags in
every container, the shared loudness measurement, downloads, the setting
and audio replacement. Offline; the FFmpeg-backed tests skip without it."""

from __future__ import annotations

import asyncio
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

import pytest
from mutagen import File as MutagenFile
from mutagen.id3 import ID3, TXXX

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import Downloader, embed_metadata
from downtify.library.catalog import LibraryContext
from downtify.services import state as app_state
from downtify.services.settings import DEFAULT_SETTINGS
from downtify.tagging import loudness, replaygain
from downtify.tagging.loudness import LoudnessAnalyzer, measure_loudness
from downtify.tagging.replaygain import TrackGain
from downtify.upgrade import audio_replace
from downtify.web.routes import settings as settings_routes

_HAS_FFMPEG = shutil.which('ffmpeg') is not None
_needs_ffmpeg = pytest.mark.skipif(not _HAS_FFMPEG, reason='no ffmpeg')


def _encoders() -> str:
    if not _HAS_FFMPEG:
        return ''
    return subprocess.run(
        ['ffmpeg', '-hide_banner', '-encoders'],
        capture_output=True,
        text=True,
        check=False,
    ).stdout


_ENCODERS = _encoders()
# Not every FFmpeg build has libvorbis; its own encoder is experimental
# and stereo only, but writes a valid Ogg Vorbis file.
_VORBIS = (
    ['-c:a', 'libvorbis', '-q:a', '1']
    if ' libvorbis ' in _ENCODERS
    else ['-c:a', 'vorbis', '-strict', '-2', '-ac', '2']
)
_CODECS = {
    'mp3': ['-c:a', 'libmp3lame', '-b:a', '64k'],
    'flac': ['-c:a', 'flac'],
    'm4a': ['-c:a', 'aac', '-b:a', '64k'],
    'opus': ['-c:a', 'libopus', '-b:a', '32k'],
    'ogg': _VORBIS,
}

SONG = {
    'name': 'Glory Box',
    'artists': ['Portishead'],
    'album_name': 'Dummy',
    'year': '1994',
    'track_number': 11,
}

#: A measurement as loudness.measure_loudness returns it.
PROFILE = {
    'state': 'ready',
    'gain_db': 1.0,
    'integrated_lufs': -11.52,
    'true_peak_dbtp': -0.2,
    'algorithm_version': loudness.ALGORITHM_VERSION,
}
SILENT = {
    'state': 'silent',
    'gain_db': 0.0,
    'algorithm_version': loudness.ALGORITHM_VERSION,
}

# One MPEG-1 Layer III frame: enough for mutagen to read an MP3 without
# FFmpeg (as in test_library_upgrade.py).
_MP3_FRAME = b'\xff\xfb\x90\x00' + b'\x00' * 413


def _audio(path: Path, seconds: float = 2) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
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
            f'sine=frequency=440:duration={seconds}',
            *_CODECS[path.suffix.lstrip('.')],
            str(path),
        ],
        check=True,
    )
    return path


def _mp3(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_MP3_FRAME * 100)
    tags = ID3()
    tags.add(TXXX(encoding=3, desc='MOOD', text=['blue']))
    tags.save(str(path), v2_version=4)
    return path


def _tone(path: Path, amplitude: float, seconds: float = 3) -> Path:
    """A 997 Hz mono sine at *amplitude* (1.0 = full scale), as WAV."""

    rate = 48000
    with wave.open(str(path), 'wb') as out:
        out.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        out.writeframes(
            b''.join(
                struct.pack(
                    '<h',
                    int(
                        32767
                        * amplitude
                        * math.sin(2 * math.pi * 997 * i / rate)
                    ),
                )
                for i in range(int(rate * seconds))
            )
        )
    return path


def _measured(monkeypatch: Any, profile: Any) -> list[Path]:
    """Fake measurements: *profile* is returned, or raised when it is an
    exception. The paths measured are listed."""

    asked: list[Path] = []

    def measure(path, **_kw):
        asked.append(Path(path))
        if isinstance(profile, Exception):
            raise profile
        return dict(profile)

    monkeypatch.setattr(replaygain, 'measure_loudness', measure)
    return asked


# ── The numbers ─────────────────────────────────────────────────────────


def test_the_track_gain_brings_a_song_to_minus_18_lufs():
    assert replaygain.track_gain_db(-11.48) == pytest.approx(-6.52)
    assert replaygain.track_gain_db(-23.0) == pytest.approx(5.0)
    assert replaygain.format_gain(-6.52) == '-6.52 dB'
    assert replaygain.format_gain(5) == '+5.00 dB'
    assert replaygain.format_gain(3.105) in {'+3.10 dB', '+3.11 dB'}
    # A rounding to zero has no sign to show.
    assert replaygain.format_gain(-0.001) == '+0.00 dB'


def test_the_peak_is_a_linear_ratio():
    assert replaygain.peak_ratio(0.0) == pytest.approx(1.0)
    assert replaygain.peak_ratio(-6.0206) == pytest.approx(0.5, abs=1e-5)
    # Lossy files often peak above full scale; the ratio says so.
    assert replaygain.peak_ratio(0.5) > 1
    assert replaygain.format_peak(replaygain.peak_ratio(-0.2)) == '0.977237'


def test_opus_gets_a_q78_gain_relative_to_minus_23_lufs():
    assert replaygain.r128_gain(-23.0) == 0
    assert replaygain.r128_gain(-11.52) == round(-11.48 * 256) == -2939
    assert replaygain.r128_gain(-33.0) == 2560
    # Held to the 16-bit range RFC 7845 allows.
    assert replaygain.r128_gain(200.0) == -32768
    assert replaygain.r128_gain(-200.0) == 32767


def test_a_measurement_becomes_a_track_gain():
    gain = replaygain.from_profile(PROFILE)
    assert gain == TrackGain(integrated_lufs=-11.52, peak_dbfs=-0.2)
    assert gain.gain_db == pytest.approx(-6.48)
    assert replaygain.tag_values(gain) == {
        'REPLAYGAIN_TRACK_GAIN': '-6.48 dB',
        'REPLAYGAIN_TRACK_PEAK': '0.977237',
    }
    assert replaygain.tag_values(gain, opus=True) == {
        'R128_TRACK_GAIN': '-2939'
    }


@pytest.mark.parametrize(
    'profile',
    [
        None,
        {},
        SILENT,
        {'state': 'ready', 'integrated_lufs': -10.0},
        {**PROFILE, 'integrated_lufs': float('-inf')},
        {**PROFILE, 'true_peak_dbtp': 'loud'},
    ],
)
def test_silent_or_incomplete_measurements_give_nothing(profile):
    assert replaygain.from_profile(profile) is None


# ── The tags ────────────────────────────────────────────────────────────


@_needs_ffmpeg
@pytest.mark.parametrize('fmt', ['mp3', 'flac', 'm4a', 'ogg'])
def test_replaygain_tags_round_trip(tmp_path, fmt):
    path = _audio(tmp_path / f'song.{fmt}')
    embed_metadata(path, SONG, download_cover=False)
    assert replaygain.read(path) == {}
    assert not replaygain.has_track_gain(path)

    assert replaygain.write(path, TrackGain(-11.52, -0.2))
    assert replaygain.read(path) == {
        'REPLAYGAIN_TRACK_GAIN': '-6.48 dB',
        'REPLAYGAIN_TRACK_PEAK': '0.977237',
    }
    assert replaygain.has_track_gain(path)
    # Written again: replaced, not added to.
    assert replaygain.write(path, TrackGain(-23.0, -6.0206))
    assert replaygain.read(path) == {
        'REPLAYGAIN_TRACK_GAIN': '+5.00 dB',
        'REPLAYGAIN_TRACK_PEAK': '0.500000',
    }
    audio = MutagenFile(str(path))
    if fmt == 'mp3':
        assert len(audio.tags.getall('TXXX:REPLAYGAIN_TRACK_GAIN')) == 1
        assert str(audio.tags['TIT2']) == 'Glory Box'
    elif fmt == 'm4a':
        assert audio.tags['----:com.apple.iTunes:replaygain_track_gain'] == [
            b'+5.00 dB'
        ]
        assert audio.tags['\xa9nam'] == ['Glory Box']
    else:
        assert audio.tags['REPLAYGAIN_TRACK_GAIN'] == ['+5.00 dB']
        assert audio.tags['title'] == ['Glory Box']

    assert replaygain.remove(path)
    assert replaygain.read(path) == {}
    assert not replaygain.remove(path)


def _opus_output_gain(path: Path) -> bytes:
    data = path.read_bytes()
    head = data.index(b'OpusHead')
    return data[head + 16 : head + 18]


@_needs_ffmpeg
def test_opus_gets_r128_track_gain_only(tmp_path):
    path = _audio(tmp_path / 'song.opus')
    embed_metadata(path, SONG, download_cover=False)
    output_gain = _opus_output_gain(path)

    assert replaygain.write(path, TrackGain(-11.52, -0.2))
    assert replaygain.read(path) == {'R128_TRACK_GAIN': '-2939'}
    assert replaygain.has_track_gain(path)
    tags = MutagenFile(str(path)).tags
    assert 'REPLAYGAIN_TRACK_GAIN' not in tags
    assert 'REPLAYGAIN_TRACK_PEAK' not in tags
    assert tags['title'] == ['Glory Box']
    # The header's own output gain is left alone.
    assert _opus_output_gain(path) == output_gain
    assert replaygain.remove(path)
    assert replaygain.read(path) == {}
    assert MutagenFile(str(path)).tags['title'] == ['Glory Box']


@_needs_ffmpeg
def test_opus_with_only_replaygain_comments_still_lacks_a_track_gain(
    tmp_path,
):
    path = _audio(tmp_path / 'song.opus')
    audio = MutagenFile(str(path))
    audio.tags['REPLAYGAIN_TRACK_GAIN'] = ['-6.00 dB']
    audio.save()
    # Opus players read R128_TRACK_GAIN: this file still needs one.
    assert not replaygain.has_track_gain(path)


def test_mp3_tags_written_by_other_taggers_are_read_and_replaced(tmp_path):
    path = _mp3(tmp_path / 'song.mp3')
    tags = ID3(str(path))
    tags.add(TXXX(encoding=3, desc='replaygain_track_gain', text=['-1 dB']))
    tags.save(str(path), v2_version=3)
    assert replaygain.read(path) == {'REPLAYGAIN_TRACK_GAIN': '-1 dB'}
    assert replaygain.has_track_gain(path)

    assert replaygain.write(path, TrackGain(-11.52, -0.2))
    tags = ID3(str(path))
    gains = [
        frame
        for frame in tags.getall('TXXX')
        if frame.desc.upper() == 'REPLAYGAIN_TRACK_GAIN'
    ]
    assert [frame.text for frame in gains] == [['-6.48 dB']]
    # The file's ID3 version and other tags are kept.
    assert tags.version[1] == 3
    assert tags.getall('TXXX:MOOD')[0].text == ['blue']


def test_unsupported_or_unreadable_files_get_nothing(tmp_path):
    wav = _tone(tmp_path / 'song.wav', 0.1, seconds=0.1)
    assert not replaygain.supported(wav)
    assert not replaygain.write(wav, TrackGain(-11.52, -0.2))
    assert not replaygain.tag_file(wav)
    broken = tmp_path / 'broken.flac'
    broken.write_bytes(b'not audio')
    assert replaygain.read(broken) == {}
    assert not replaygain.has_track_gain(broken)
    assert not replaygain.write(broken, TrackGain(-11.52, -0.2))
    assert not replaygain.write(tmp_path / 'gone.mp3', TrackGain(-1, -1))


def test_tag_file_measures_then_writes(tmp_path, monkeypatch):
    path = _mp3(tmp_path / 'song.mp3')
    asked = _measured(monkeypatch, PROFILE)
    assert replaygain.tag_file(path)
    assert asked == [path]
    assert replaygain.read(path)['REPLAYGAIN_TRACK_GAIN'] == '-6.48 dB'


@pytest.mark.parametrize(
    'profile', [SILENT, ValueError('Audio could not be analyzed'), OSError()]
)
def test_tag_file_writes_nothing_for_silent_or_failed_files(
    tmp_path, monkeypatch, profile
):
    path = _mp3(tmp_path / 'song.mp3')
    before = path.read_bytes()
    _measured(monkeypatch, profile)
    assert replaygain.tag_file(path) is False
    assert path.read_bytes() == before


# ── The shared measurement ──────────────────────────────────────────────


class _FakeProcess:
    def __init__(self, stderr: str = '', returncode: int = 0, hang=False):
        self.stderr = stderr
        self.returncode = returncode
        self.hang = hang
        self.killed = False
        self.pid = 0

    def communicate(self, timeout=None):
        if self.hang and not self.killed:
            raise subprocess.TimeoutExpired('ffmpeg', timeout)
        return '', self.stderr

    def kill(self):
        self.killed = True


_REPORT = (
    '[Parsed_ametadata_3] lavfi.r128.I=-20.100\n'
    '[Parsed_ametadata_4] lavfi.r128.sample_peak=0.500000\n'
    '[Parsed_ebur128_2] Summary:\n\n'
    '  Integrated loudness:\n    I:         -20.1 LUFS\n'
    '  Sample peak:\n    Peak:       -6.0 dBFS\n'
)


def test_the_measurement_hands_its_process_to_the_caller(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(loudness.shutil, 'which', lambda _name: '/ffmpeg')
    path = tmp_path / 'song.flac'
    spawned: list[list[str]] = []
    released: list[Any] = []
    process = _FakeProcess(_REPORT)

    def spawn(command):
        spawned.append(command)
        return process

    profile = measure_loudness(path, spawn=spawn, release=released.append)
    assert profile['state'] == 'ready'
    assert profile['integrated_lufs'] == pytest.approx(-20.1)
    assert profile['true_peak_dbtp'] == pytest.approx(-5.95)
    assert spawned[0][0] == '/ffmpeg'
    assert spawned[0][spawned[0].index('-f') + 1] == 'flac'
    assert str(path) in spawned[0]
    assert released == [process]


def test_a_failed_or_hung_measurement_is_a_value_error(tmp_path, monkeypatch):
    monkeypatch.setattr(loudness.shutil, 'which', lambda _name: '/ffmpeg')
    path = tmp_path / 'song.mp3'
    released: list[Any] = []
    failed = _FakeProcess(returncode=1)
    with pytest.raises(ValueError, match='could not be analyzed'):
        measure_loudness(
            path, spawn=lambda _c: failed, release=released.append
        )
    hung = _FakeProcess(_REPORT, hang=True)
    with pytest.raises(ValueError, match='timed out'):
        measure_loudness(path, spawn=lambda _c: hung, release=released.append)
    assert hung.killed
    assert released == [failed, hung]
    with pytest.raises(ValueError, match='unavailable'):
        measure_loudness(tmp_path / 'song.wma.part', spawn=lambda _c: hung)


@_needs_ffmpeg
def test_a_tone_measures_where_it_should_and_both_users_agree(tmp_path):
    # A sine peaking at -20 dBFS reads about -23 LUFS (BS.1770: a full
    # scale 997 Hz sine is -3.01 LUFS).
    source = _tone(tmp_path / 'tone.wav', 0.1)
    profile = measure_loudness(source)
    assert profile['state'] == 'ready'
    assert profile['integrated_lufs'] == pytest.approx(-23.0, abs=0.3)
    assert profile['true_peak_dbtp'] == pytest.approx(-20.0, abs=0.2)
    gain = replaygain.from_profile(profile)
    assert gain.gain_db == pytest.approx(5.0, abs=0.3)
    assert gain.peak == pytest.approx(0.1, abs=0.005)

    runner = LoudnessAnalyzer(
        tmp_path / 'test.db', lambda: LibraryContext(download_dir=tmp_path)
    )
    try:
        # The player's analysis gets the very same numbers.
        assert runner._measure(source) == profile
        assert runner._processes == set()
    finally:
        runner.close()
    # A closed analyzer starts nothing.
    with pytest.raises(ValueError, match='closed'):
        runner._measure(source)


@_needs_ffmpeg
def test_a_silent_file_measures_as_silent(tmp_path):
    source = _tone(tmp_path / 'silence.wav', 0.0, seconds=1)
    assert measure_loudness(source)['state'] == 'silent'
    assert replaygain.from_profile(measure_loudness(source)) is None


@_needs_ffmpeg
@pytest.mark.parametrize('fmt', ['mp3', 'flac', 'm4a', 'ogg', 'opus'])
def test_a_real_file_is_measured_and_tagged(tmp_path, fmt):
    path = _audio(tmp_path / f'song.{fmt}')
    assert replaygain.tag_file(path)
    assert replaygain.has_track_gain(path)
    expected = replaygain.from_profile(measure_loudness(path))
    found = replaygain.read(path)
    if fmt == 'opus':
        assert found == {'R128_TRACK_GAIN': str(expected.r128)}
    else:
        assert found['REPLAYGAIN_TRACK_GAIN'] == replaygain.format_gain(
            expected.gain_db
        )


# ── Downloads ───────────────────────────────────────────────────────────


def _tag(loader: Downloader, path: Path) -> bool:
    found = downloader_mod._LookupResults(None, None, None)
    return loader._tag_file(path, path.parent, SONG, found)


def test_a_download_gets_its_track_gain_when_asked(tmp_path, monkeypatch):
    path = _mp3(tmp_path / 'Portishead - Glory Box.mp3')
    asked = _measured(monkeypatch, PROFILE)
    loader = Downloader(
        tmp_path, download_cover_art=False, write_replaygain=True
    )
    assert _tag(loader, path) is True
    assert asked == [path]
    assert replaygain.read(path) == {
        'REPLAYGAIN_TRACK_GAIN': '-6.48 dB',
        'REPLAYGAIN_TRACK_PEAK': '0.977237',
    }
    # Written after the other tags, which are all still there.
    assert str(MutagenFile(str(path)).tags['TIT2']) == 'Glory Box'


def test_downloads_are_not_measured_by_default(tmp_path, monkeypatch):
    path = _mp3(tmp_path / 'Portishead - Glory Box.mp3')
    asked = _measured(monkeypatch, PROFILE)
    assert DEFAULT_SETTINGS['write_replaygain'] is False
    assert Downloader(tmp_path).write_replaygain is False
    assert _tag(Downloader(tmp_path, download_cover_art=False), path)
    # One built without __init__ (as some code and tests do) neither.
    bare = Downloader.__new__(Downloader)
    bare.download_cover_art = False
    assert _tag(bare, path)
    assert asked == []
    assert replaygain.read(path) == {}


@pytest.mark.parametrize('profile', [ValueError('boom'), SILENT])
def test_a_song_that_cant_be_measured_is_still_a_download(
    tmp_path, monkeypatch, profile
):
    path = _mp3(tmp_path / 'Portishead - Glory Box.mp3')
    _measured(monkeypatch, profile)
    loader = Downloader(
        tmp_path, download_cover_art=False, write_replaygain=True
    )
    assert _tag(loader, path) is True
    assert replaygain.read(path) == {}
    assert str(MutagenFile(str(path)).tags['TIT2']) == 'Glory Box'


# ── The setting ─────────────────────────────────────────────────────────


class _Request:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def _save(monkeypatch, payload, downloader=None):
    monkeypatch.setattr(app_state.state, 'settings', dict(DEFAULT_SETTINGS))
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setattr(app_state.state, 'downloader', downloader)
    return asyncio.run(
        settings_routes.update_settings_endpoint(_Request(payload))
    )


def test_the_setting_is_saved_as_a_boolean_and_reaches_the_downloader(
    tmp_path, monkeypatch
):
    loader = Downloader(tmp_path)
    saved = _save(monkeypatch, {'write_replaygain': True}, loader)
    assert saved['write_replaygain'] is True
    assert loader.write_replaygain is True
    saved = _save(monkeypatch, {'write_replaygain': 'yes'}, loader)
    assert saved['write_replaygain'] is False
    assert loader.write_replaygain is False


# ── Replacing a file's audio ────────────────────────────────────────────


def test_copied_tags_leave_the_old_track_gain_behind(tmp_path):
    old = _mp3(tmp_path / 'old.mp3')
    replaygain.write(old, TrackGain(-11.52, -0.2))
    new = _mp3(tmp_path / 'new.mp3')
    audio_replace.copy_tags(old, new)
    # Every other tag comes along; the gain measured the old audio.
    assert ID3(str(new)).getall('TXXX:MOOD')[0].text == ['blue']
    assert replaygain.read(new) == {}
    assert replaygain.read(old) != {}


@_needs_ffmpeg
@pytest.mark.parametrize('measure', [True, False])
def test_an_uploaded_replacement_is_measured_when_asked(
    tmp_path, monkeypatch, measure
):
    target = _audio(tmp_path / 'Glory Box.flac', seconds=1)
    embed_metadata(target, SONG, download_cover=False)
    replaygain.write(target, TrackGain(-30.0, -10.0))
    upload = audio_replace.upload_staging_path(target, 'flac')
    _audio(upload, seconds=2)
    asked = _measured(monkeypatch, PROFILE)

    audio_replace.replace_from_file(target, upload, write_replaygain=measure)

    assert MutagenFile(str(target)).tags['title'] == ['Glory Box']
    if measure:
        assert len(asked) == 1
        assert replaygain.read(target)['REPLAYGAIN_TRACK_GAIN'] == ('-6.48 dB')
    else:
        assert asked == []
        assert replaygain.read(target) == {}


@_needs_ffmpeg
def test_a_downloaded_replacement_follows_the_downloaders_setting(
    tmp_path, monkeypatch
):
    target = _audio(tmp_path / 'Glory Box.mp3', seconds=1)
    embed_metadata(target, SONG, download_cover=False)
    replaygain.write(target, TrackGain(-30.0, -10.0))
    asked = _measured(monkeypatch, PROFILE)

    class _Loader:
        write_replaygain = True

        @staticmethod
        def fetch_audio(video_id, target_dir, basename, **_kw):
            return _audio(Path(target_dir) / f'{basename}.mp3', seconds=2)

    audio_replace.replace_audio(_Loader(), target, 'abc', song=SONG)

    assert len(asked) == 1
    assert replaygain.read(target)['REPLAYGAIN_TRACK_GAIN'] == '-6.48 dB'
