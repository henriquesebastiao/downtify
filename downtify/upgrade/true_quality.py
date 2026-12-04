"""A file's real quality, judged from the audio rather than its header.

A file's bitrate says how it was *saved*, not how good the audio is:
YouTube audio converted to "MP3 320" is still YouTube audio (about
128-160 kbps of Opus or AAC), and a 128 kbps MP3 re-encoded at 320 is
still a 128 kbps MP3. :func:`analyse` looks for two kinds of evidence:

1. **The YouTube Opus signature** (container metadata only, nothing is
   decoded). YouTube's Opus stream is full-band (sound up to 20 kHz, like
   a real MP3 320), so its frequencies give it away nowhere. But it is
   48 kHz audio, and Downtify converts it with ffmpeg: an MP3 at 48000 Hz
   whose encoder tag starts with ``Lavf``/``Lavc`` came from there.
   Real MP3s are almost always 44100 Hz; ffmpeg's tag alone proves
   nothing (plenty of good 320s were written by ffmpeg). An Opus file
   still tagged ``google/video-file`` is YouTube's stream itself.
2. **A frequency cutoff.** Every lossy encoder throws away the highest
   frequencies first, so a file has a "cliff" where the sound suddenly
   stops: about 16 kHz for 128 kbps MP3 and YouTube's AAC, about 19 kHz
   for 192 kbps, 20 kHz and above for 256-320 kbps. Three 10-second
   windows (at 20 %, 50 % and 80 % of the song) are decoded to mono
   44.1 kHz and split into 500 Hz bands from 13 kHz up with ffmpeg's
   ``afftfilt`` (a brick-wall FFT filter: ordinary high-pass filters leak
   so much that they measure how the music fades, not where a codec
   cut it). ``volumedetect`` measures each band, and the cliff is the
   edge with the largest drop into near-silence.

A wrong "low" would make Downtify replace or reject good audio, so the
verdict is ``unsure`` whenever the evidence is weak: a quiet file, an
unreadable one, windows that disagree, or no cliff and no high
frequencies either (an old recording simply has little treble).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple, Optional

from loguru import logger

#: A cutoff below this (Hz) means about 128 kbps (``low``).
LOW_CUTOFF_HZ = 17500
#: A cutoff at or above this (Hz) means a full-quality file; between the
#: two means about 192 kbps (``low``).
FULL_CUTOFF_HZ = 19500

#: Where the three windows sit, as shares of the length.
_WINDOW_AT = (0.2, 0.5, 0.8)
_WINDOW_SECONDS = 10.0
_RATE = 44100
_FFT_SIZE = 4096
#: The 500 Hz bands measured: each starts here and is 500 Hz wide.
_BAND_HZ = 500
_BANDS = tuple(range(13000, 22000, _BAND_HZ))
#: A window whose full band averages under this (dB) is too quiet to judge.
_QUIET_DB = -50.0
#: A cliff: the band below the edge sits at least this many dB above
#: everything from one band past the edge upwards ...
_CLIFF_DB = 25.0
#: ... and everything past the edge is this quiet (dB, absolute: ffmpeg's
#: digital silence is -91 dB).
_ABOVE_CLIFF_MAX_DB = -78.0
#: A band this many dB above the silence past a cliff still has sound.
_TRANSITION_DB = 10.0
#: With no cliff, a band at or above :data:`FULL_CUTOFF_HZ` at least this
#: loud (dB below the full band) shows the high frequencies are there.
_HIGH_PRESENT_DB = -75.0

_SIGNATURE = 'youtube-opus-signature'
_OPUS_SUFFIXES = {'.opus', '.webm', '.ogg'}
_PROBE_TIMEOUT = 60
_DECODE_TIMEOUT = 180
_MEAN_RE = re.compile(r'\[volumedetect@(\w+) @ [^\]]*\] mean_volume: (\S+) dB')


class Verdict(NamedTuple):
    """What :func:`analyse` concluded about a file."""

    #: ``low``, ``full`` or ``unsure``.
    kind: str
    #: The bitrate the audio really has, roughly (kbps); 0 when unsure.
    est_kbps: int
    #: Where the sound stops (Hz); 0 when no cutoff was measured.
    cutoff_hz: int
    #: Why, in a few words.
    detail: str


def _tools(ffmpeg: str) -> tuple[Optional[str], Optional[str]]:
    found = shutil.which(ffmpeg)
    if not found:
        return None, None
    sibling = Path(found).with_name(
        'ffprobe' + Path(found).suffix
    )  # ffprobe(.exe) beside the ffmpeg in use
    probe = str(sibling) if sibling.is_file() else shutil.which('ffprobe')
    return found, probe


def can_analyse() -> bool:
    """Whether ffmpeg and ffprobe are installed."""

    ffmpeg, ffprobe = _tools('ffmpeg')
    return bool(ffmpeg and ffprobe)


def _unsure(detail: str, cutoff_hz: int = 0) -> Verdict:
    return Verdict('unsure', 0, cutoff_hz, detail)


def _probe(path: Path, ffprobe: str) -> dict:
    result = subprocess.run(
        [ffprobe, '-v', 'error', '-select_streams', 'a:0']
        + ['-show_entries', 'format=duration:format_tags=encoder']
        + ['-show_entries', 'stream=codec_name,sample_rate:stream_tags']
        + ['-of', 'json', str(path)],
        capture_output=True,
        text=True,
        errors='replace',
        timeout=_PROBE_TIMEOUT,
        check=False,
    )
    data = json.loads(result.stdout or '{}')
    streams = data.get('streams') or []
    if result.returncode or not streams:
        raise ValueError(result.stderr.strip() or 'no audio stream')
    stream, fmt = streams[0], data.get('format') or {}
    encoders = [
        str(value)
        for tags in (fmt.get('tags') or {}, stream.get('tags') or {})
        for key, value in tags.items()
        if key.lower() == 'encoder'
    ]
    return {
        'codec': stream.get('codec_name') or '',
        'rate': int(stream.get('sample_rate') or 0),
        'duration': float(fmt.get('duration') or 0.0),
        'encoders': encoders,
    }


def _youtube_signature(path: Path, info: dict) -> bool:
    encoders = info['encoders']
    if info['codec'] == 'mp3' and info['rate'] == 48000:
        return any(tag.startswith(('Lavf', 'Lavc')) for tag in encoders)
    if info['codec'] == 'opus' and path.suffix.lower() in _OPUS_SUFFIXES:
        return any('google' in tag.lower() for tag in encoders)
    return False


def _window_starts(duration: float) -> list[float]:
    if duration <= _WINDOW_SECONDS * 1.5:
        return [0.0]
    latest = duration - _WINDOW_SECONDS
    return [
        min(latest, max(0.0, duration * share - _WINDOW_SECONDS / 2))
        for share in _WINDOW_AT
    ]


def _band_filter(low_hz: int) -> str:
    first = round(low_hz / _RATE * _FFT_SIZE)
    last = round((low_hz + _BAND_HZ) / _RATE * _FFT_SIZE) - 1
    keep = f'between(b,{first},{last})'
    return f"afftfilt=win_size={_FFT_SIZE}:real='re*{keep}':imag='im*{keep}'"


def _window_levels(path: Path, start: float, ffmpeg: str) -> dict[str, float]:
    """Mean volume (dB) of the full band (``full``) and of each band
    (``b<start Hz>``) over one window."""

    names = ['full'] + [f'b{low}' for low in _BANDS]
    branches = ['[s0]volumedetect@full[o0]'] + [
        f'[s{i}]{_band_filter(low)},volumedetect@b{low}[o{i}]'
        for i, low in enumerate(_BANDS, start=1)
    ]
    # Float all the way to the bands: if ffmpeg picked 16-bit for the
    # split (volumedetect's format), loud songs would clip there and the
    # clipping's hiss would fill the bands above any cutoff.
    graph = (
        f'[0:a:0]aresample={_RATE},'
        'aformat=channel_layouts=mono:sample_fmts=fltp,'
        f'asplit={len(names)}'
        + ''.join(f'[s{i}]' for i in range(len(names)))
        + ';'
        + ';'.join(branches)
    )
    outputs: list[str] = []
    for i in range(len(names)):
        outputs += ['-map', f'[o{i}]', '-f', 'null', '-']
    result = subprocess.run(
        [ffmpeg, '-nostdin', '-hide_banner', '-nostats']
        + ['-ss', f'{start:.2f}', '-t', str(_WINDOW_SECONDS)]
        + ['-i', str(path), '-filter_complex', graph, *outputs],
        capture_output=True,
        text=True,
        errors='replace',
        timeout=_DECODE_TIMEOUT,
        check=False,
    )
    levels = {
        name: float(value) for name, value in _MEAN_RE.findall(result.stderr)
    }
    if set(levels) != set(names):
        raise ValueError(f'ffmpeg measured nothing (exit {result.returncode})')
    return levels


def _judge_window(levels: dict[str, float]) -> tuple[str, int]:
    """One window's reading: (``quiet``|``low``|``full``|``none``, cutoff).

    ``none`` is no cliff and no high frequencies either."""

    full = levels['full']
    if full < _QUIET_DB:
        return 'quiet', 0
    absolute = [levels[f'b{low}'] for low in _BANDS]
    best, best_drop = 0, 0.0
    # The cliff between band i-1 and everything from band i+1 up, which
    # must be silent (band i may hold the encoder's transition).
    for i in range(1, len(_BANDS) - 1):
        below, above = absolute[i - 1], max(absolute[i + 1 :])
        drop = below - above
        if (
            drop >= _CLIFF_DB
            and above <= _ABOVE_CLIFF_MAX_DB
            and drop > best_drop
        ):
            best, best_drop = i, drop
    if best:
        # The sound stops at the top of the last band clearly above the
        # silence past the cliff.
        silence = max(absolute[best + 1 :])
        last = max(
            j
            for j in range(best - 1, len(_BANDS))
            if absolute[j] > silence + _TRANSITION_DB
        )
        cutoff = _BANDS[last] + _BAND_HZ
        return ('full' if cutoff >= FULL_CUTOFF_HZ else 'low'), cutoff
    high = max(
        level - full
        for low, level in zip(_BANDS, absolute)
        if low >= FULL_CUTOFF_HZ
    )
    if high >= _HIGH_PRESENT_DB:
        return 'full', _BANDS[-1] + _BAND_HZ
    return 'none', 0


def _est_kbps(cutoff_hz: int) -> int:
    if cutoff_hz < LOW_CUTOFF_HZ:
        return 128
    if cutoff_hz < FULL_CUTOFF_HZ:
        return 192
    return 320


def analyse(path: Path, *, ffmpeg: str = 'ffmpeg') -> Verdict:
    """Judge *path*'s real quality (see the module docstring). Never
    raises: anything that cannot be judged is ``unsure``."""

    path = Path(path)
    ffmpeg_bin, ffprobe = _tools(ffmpeg)
    if not ffmpeg_bin or not ffprobe:
        return _unsure('ffmpeg or ffprobe is not installed')
    try:
        info = _probe(path, ffprobe)
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        return _unsure(f'unreadable: {error}')
    if _youtube_signature(path, info):
        return Verdict('low', 160, 0, _SIGNATURE)

    readings = []
    for start in _window_starts(info['duration']):
        try:
            levels = _window_levels(path, start, ffmpeg_bin)
        except (subprocess.SubprocessError, OSError, ValueError) as error:
            return _unsure(f'unreadable: {error}')
        readings.append(_judge_window(levels))
    logger.debug('True quality of {}: {}', path, readings)

    heard = [reading for reading in readings if reading[0] != 'quiet']
    if not heard:
        return _unsure('too quiet to judge')
    if len(heard) < min(2, len(readings)):
        return _unsure('mostly too quiet to judge')
    kinds = {kind for kind, _ in heard}
    cutoffs = [cutoff for _, cutoff in heard]
    if kinds == {'none'}:
        return _unsure('no high frequencies, but no clear cutoff either')
    if len(kinds) > 1 or len({_est_kbps(cutoff) for cutoff in cutoffs}) > 1:
        return _unsure(f'windows disagree: {readings}', min(cutoffs))
    cutoff = min(cutoffs)
    if kinds == {'low'}:
        return Verdict('low', _est_kbps(cutoff), cutoff, f'cutoff {cutoff} Hz')
    return Verdict('full', 320, cutoff, f'sound up to {cutoff} Hz')
