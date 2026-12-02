"""How good a file's audio is, for **Only replace with equal or better
audio** (the ``overwrite_keep_better`` setting).

With it on, a song downloaded again is weighed against the library file
it would replace (see ``Downloader._keep_if_worse``), and only replaces
it when :func:`at_least_as_good` says so.

The facts come from ``ffprobe`` (:func:`probe_quality`): the audio
stream's codec, whether that codec is lossless, and its bitrate, worked
out from the sizes of the audio packets alone. The container's
``bit_rate`` is no use here: it is the file's size over its length, so
an embedded cover counts as audio (a 500 KB cover adds ~20 kbit/s to a
three-minute song), and Ogg/WebM streams carry no bitrate of their own.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, NamedTuple, Optional

from loguru import logger

#: ffprobe codec names of lossless audio, besides every ``pcm_*``.
LOSSLESS_CODECS = frozenset({
    'alac',
    'ape',
    'flac',
    'mlp',
    'tak',
    'truehd',
    'tta',
    'wavpack',
})

#: A lossy download is as good as the lossy file it would replace from
#: this share of that file's bitrate up. Two measurements of the same
#: quality never give exactly the same number: a VBR encoder (YouTube's
#: Opus streams, LAME V0) lands a few per cent either side of its
#: target, and two encodes of one source differ by as much. The bitrates
#: people pick are at least a sixth apart (320, 256, 192, 160, 128
#: kbit/s), and YouTube's regular Opus stream (format 251, ~130-160
#: kbit/s) is half to two thirds of its Premium one (format 774, ~256
#: kbit/s), so 10 % lets the wobble through and still catches a step
#: down. It is the slack a download already allows a source to count as
#: "at the chosen bitrate" (``downloader._BITRATE_COPY_TOLERANCE``).
EQUAL_SHARE = 0.9

PROBE_TIMEOUT_SECONDS = 60


class AudioQuality(NamedTuple):
    """What a file's audio is: its ffprobe ``codec``, whether that codec
    is ``lossless``, and the audio's ``bit_rate`` in bits/s (``None``
    when it couldn't be measured)."""

    codec: str
    lossless: bool
    bit_rate: Optional[float]


def _positive(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _packet_bit_rate(probe: dict[str, Any], stream: dict[str, Any]) -> float:
    """Bits/s of the audio packets in *probe* over the stream's length
    (the container's when the stream states none); 0 when unknown."""

    seconds = _positive(stream.get('duration')) or _positive(
        (probe.get('format') or {}).get('duration')
    )
    if not seconds:
        return 0.0
    total = 0
    for packet in probe.get('packets') or []:
        size = _positive((packet or {}).get('size'))
        total += int(size or 0)
    return total * 8 / seconds


def quality_from_probe(probe: dict[str, Any]) -> Optional[AudioQuality]:
    """The :class:`AudioQuality` an ``ffprobe -select_streams a:0
    -show_entries stream=codec_name,duration:format=duration:packet=size
    -of json`` answer describes; ``None`` when it shows no audio."""

    streams = probe.get('streams') or []
    if not streams:
        return None
    codec = str(streams[0].get('codec_name') or '').strip().lower()
    if not codec:
        return None
    lossless = codec in LOSSLESS_CODECS or codec.startswith('pcm_')
    bit_rate = _packet_bit_rate(probe, streams[0])
    return AudioQuality(codec, lossless, bit_rate or None)


def at_least_as_good(
    new: Optional[AudioQuality], old: Optional[AudioQuality]
) -> bool:
    """Whether audio of quality *new* may replace audio of quality *old*.

    Lossless beats lossy, and two lossless files are equal. Between lossy
    files the bitrate decides, within :data:`EQUAL_SHARE`; codecs are not
    weighed against each other. Whatever can't be told says yes, so the
    download goes ahead as it would without the setting: a side that
    couldn't be read (``None``) - an unreadable library file is always
    replaced - or a lossy bitrate that couldn't be measured.
    """

    if new is None or old is None:
        return True
    if new.lossless or old.lossless:
        return new.lossless
    if not new.bit_rate or not old.bit_rate:
        return True
    return new.bit_rate >= old.bit_rate * EQUAL_SHARE


def describe_quality(quality: Optional[AudioQuality]) -> str:
    """``opus 256 kbit/s``, ``flac lossless``, ``opus`` (bitrate
    unknown) or ``unreadable``, for the log."""

    if quality is None:
        return 'unreadable'
    if quality.lossless:
        return f'{quality.codec} lossless'
    if quality.bit_rate:
        return f'{quality.codec} {quality.bit_rate / 1000:.0f} kbit/s'
    return quality.codec


def probe_quality(path: Path) -> Optional[AudioQuality]:
    """The :class:`AudioQuality` of the file at *path*; ``None`` when
    ffprobe is missing, fails or finds no audio stream."""

    ffprobe = shutil.which('ffprobe')
    if ffprobe is None:
        logger.debug('ffprobe not found; not weighing {}', path)
        return None
    try:
        result = subprocess.run(
            [
                ffprobe,
                '-v',
                'error',
                '-select_streams',
                'a:0',
                '-show_entries',
                'stream=codec_name,duration:format=duration:packet=size',
                '-of',
                'json',
                str(path),
            ],
            capture_output=True,
            timeout=PROBE_TIMEOUT_SECONDS,
            check=True,
        )
        probe = json.loads(result.stdout or b'{}')
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        logger.debug('Could not probe {}: {}', path, exc)
        return None
    return quality_from_probe(probe) if isinstance(probe, dict) else None
