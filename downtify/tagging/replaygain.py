"""ReplayGain tags: a song's loudness, written into the file for other
players.

Downtify's own player levels songs from measurements it keeps to itself
(:mod:`downtify.tagging.loudness`) and never changes a file. Navidrome, the
Subsonic apps and most desktop players level them from tags in the file
instead, so with the ``write_replaygain`` setting on, Downtify measures
each new download the same way (EBU R128 through FFmpeg) and writes the
result as a track gain and peak. The library upgrade's ``replaygain``
category does the same for files already in the library.

ReplayGain 2.0, whose reference level is -18 LUFS:

* MP3: ID3 ``TXXX:REPLAYGAIN_TRACK_GAIN`` and ``TXXX:REPLAYGAIN_TRACK_PEAK``;
* FLAC and Ogg Vorbis: the Vorbis comments ``REPLAYGAIN_TRACK_GAIN`` and
  ``REPLAYGAIN_TRACK_PEAK``;
* M4A: the iTunes freeform atoms ``replaygain_track_gain`` and
  ``replaygain_track_peak``;
* Opus: ``R128_TRACK_GAIN`` only, as RFC 7845 says - a Q7.8 integer
  relative to -23 LUFS. The header's output gain is left alone, and no
  ``REPLAYGAIN_*`` comment is written. FFmpeg decodes with that output
  gain applied, so the measured gain comes on top of it, as the RFC
  means it to.

The gain is written as ``-6.52 dB``, the peak as a linear ratio
(``0.977237``), from the true peak the measurement found. A silent or
unmeasurable file gets nothing. There is no album gain: songs arrive one
at a time, and an album's gain needs the whole album measured together.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from loguru import logger
from mutagen import File as MutagenFile
from mutagen.id3 import ID3, TXXX, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus

from downtify.tagging.loudness import measure_loudness

#: ReplayGain 2.0's reference loudness.
REFERENCE_LUFS = -18.0
#: The reference of Opus' R128 gains (RFC 7845, section 5.2.1).
R128_REFERENCE_LUFS = -23.0

TRACK_GAIN = 'REPLAYGAIN_TRACK_GAIN'
TRACK_PEAK = 'REPLAYGAIN_TRACK_PEAK'
R128_TRACK_GAIN = 'R128_TRACK_GAIN'
#: M4A keeps them as iTunes freeform atoms, named in lower case.
_MP4_PREFIX = '----:com.apple.iTunes:'

#: Formats the tags are written to. All of them are also formats the
#: loudness measurement reads (``downtify.tagging.loudness._DEMUXERS``).
SUPPORTED_SUFFIXES = frozenset({
    '.mp3',
    '.flac',
    '.ogg',
    '.opus',
    '.m4a',
    '.m4b',
    '.mp4',
})

_INT16_MIN = -32768
_INT16_MAX = 32767


# ── The numbers ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class TrackGain:
    """One file's measured loudness, the source of every tag written."""

    integrated_lufs: float
    peak_dbfs: float

    @property
    def gain_db(self) -> float:
        return track_gain_db(self.integrated_lufs)

    @property
    def peak(self) -> float:
        return peak_ratio(self.peak_dbfs)

    @property
    def r128(self) -> int:
        return r128_gain(self.integrated_lufs)


def track_gain_db(integrated_lufs: float) -> float:
    """The ReplayGain 2.0 track gain for a song measured at
    *integrated_lufs*: what brings it to -18 LUFS."""

    return REFERENCE_LUFS - integrated_lufs


def peak_ratio(peak_dbfs: float) -> float:
    """A peak in dBFS (or dBTP) as the linear ratio ReplayGain stores."""

    return 10 ** (peak_dbfs / 20)


def r128_gain(integrated_lufs: float) -> int:
    """Opus' ``R128_TRACK_GAIN``: the gain to -23 LUFS in 1/256 dB steps
    (Q7.8), held to the 16-bit range RFC 7845 allows."""

    steps = round((R128_REFERENCE_LUFS - integrated_lufs) * 256)
    return max(_INT16_MIN, min(_INT16_MAX, steps))


def format_gain(gain_db: float) -> str:
    """``-6.52 dB`` / ``+3.10 dB`` (never ``-0.00 dB``)."""

    return f'{round(gain_db, 2) + 0.0:+.2f} dB'


def format_peak(ratio: float) -> str:
    """``0.977237``."""

    return f'{ratio:.6f}'


def from_profile(profile: Optional[Mapping[str, Any]]) -> Optional[TrackGain]:
    """The track gain in a loudness measurement
    (:func:`downtify.tagging.loudness.measure_loudness`), ``None`` for a silent
    or incomplete one."""

    if not profile or profile.get('state') != 'ready':
        return None
    try:
        integrated = float(profile['integrated_lufs'])
        peak = float(profile['true_peak_dbtp'])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(integrated) or not math.isfinite(peak):
        return None
    return TrackGain(integrated_lufs=integrated, peak_dbfs=peak)


def tag_values(gain: TrackGain, *, opus: bool = False) -> dict[str, str]:
    """The tags *gain* is written as: ``R128_TRACK_GAIN`` for Opus, the
    ReplayGain gain and peak for everything else."""

    if opus:
        return {R128_TRACK_GAIN: str(gain.r128)}
    return {
        TRACK_GAIN: format_gain(gain.gain_db),
        TRACK_PEAK: format_peak(gain.peak),
    }


# ── Tags ────────────────────────────────────────────────────────────────


def supported(path: Path) -> bool:
    """Whether ReplayGain tags can be measured for and written to *path*."""

    return path.suffix.lower() in SUPPORTED_SUFFIXES


_NAMES = (TRACK_GAIN, TRACK_PEAK, R128_TRACK_GAIN)


def _id3_frames(tags: ID3, name: str) -> list[TXXX]:
    # TXXX descriptions are matched without case: foobar2000 writes them
    # in capitals, other taggers in lower case.
    return [
        frame
        for frame in tags.getall('TXXX')
        if str(frame.desc).upper() == name
    ]


def _mp4_keys(tags: Any, name: str) -> list[str]:
    # The same for the freeform atoms' names.
    wanted = f'{_MP4_PREFIX}{name}'.lower()
    return [key for key in tags.keys() if key.lower() == wanted]


def _read(path: Path) -> tuple[dict[str, str], bool]:
    """``(the tags read, whether it is Opus)``."""

    found: dict[str, str] = {}
    is_opus = path.suffix.lower() == '.opus'
    try:
        if path.suffix.lower() == '.mp3':
            tags = ID3(str(path))
            for name in _NAMES:
                frames = _id3_frames(tags, name)
                if frames and frames[0].text:
                    found[name] = str(frames[0].text[0])
            return found, False
        audio = MutagenFile(str(path))
    except Exception:  # unreadable, or no tags at all: none
        return found, is_opus
    if audio is None or audio.tags is None:
        return found, is_opus or isinstance(audio, OggOpus)
    if isinstance(audio, MP4):
        for name in _NAMES:
            keys = _mp4_keys(audio.tags, name)
            values = audio.tags.get(keys[0]) if keys else None
            if values:
                found[name] = bytes(values[0]).decode('utf-8', 'replace')
        return found, False
    for name in _NAMES:
        values = audio.tags.get(name)
        if values:
            found[name] = str(values[0])
    return found, isinstance(audio, OggOpus)


def read(path: Path) -> dict[str, str]:
    """The track gain tags *path* carries, by their ReplayGain names
    (``REPLAYGAIN_TRACK_GAIN``, ``REPLAYGAIN_TRACK_PEAK``,
    ``R128_TRACK_GAIN``), whatever the container calls them. Empty when
    there are none or the file can't be read."""

    return _read(path)[0]


def has_track_gain(path: Path) -> bool:
    """Whether *path* already carries the track gain its players read:
    ``R128_TRACK_GAIN`` in Opus, ``REPLAYGAIN_TRACK_GAIN`` elsewhere."""

    found, is_opus = _read(path)
    return bool(found.get(R128_TRACK_GAIN if is_opus else TRACK_GAIN))


def _save_id3(tags: ID3, path: Path) -> None:
    # Written in the ID3 version the file had (2.3 or 2.4).
    version = tags.version[1] if tags.version[1] in {3, 4} else 4
    tags.save(str(path), v2_version=version)


def write(path: Path, gain: TrackGain) -> bool:
    """Write *gain* as *path*'s track gain tags, replacing any there.
    Whether it was written; the file's other tags are kept."""

    if not supported(path) or not path.is_file():
        return False
    try:
        if path.suffix.lower() == '.mp3':
            try:
                tags = ID3(str(path))
            except ID3NoHeaderError:
                tags = ID3()
            for name, value in tag_values(gain).items():
                for frame in _id3_frames(tags, name):
                    tags.delall(frame.HashKey)
                tags.add(TXXX(encoding=3, desc=name, text=[value]))
            _save_id3(tags, path)
            return True
        audio = MutagenFile(str(path))
        if audio is None:
            return False
        if audio.tags is None:
            audio.add_tags()
        if isinstance(audio, MP4):
            for name, value in tag_values(gain).items():
                for key in _mp4_keys(audio.tags, name):
                    del audio.tags[key]
                audio.tags[f'{_MP4_PREFIX}{name.lower()}'] = [
                    MP4FreeForm(value.encode('utf-8'))
                ]
        else:
            opus = isinstance(audio, OggOpus)
            for name, value in tag_values(gain, opus=opus).items():
                audio.tags[name] = [value]
        audio.save()
        return True
    except Exception:
        logger.opt(exception=True).warning(
            'Could not write the ReplayGain tags of {}', path.name
        )
        return False


def remove(path: Path) -> bool:
    """Drop *path*'s track gain tags (ReplayGain and R128), for audio
    that is no longer the audio they measured. Whether there were any.
    Album gains are kept: they describe the album, not this file."""

    if not supported(path) or not read(path):
        return False
    if path.suffix.lower() == '.mp3':
        tags = ID3(str(path))
        for name in _NAMES:
            for frame in _id3_frames(tags, name):
                tags.delall(frame.HashKey)
        _save_id3(tags, path)
        return True
    audio = MutagenFile(str(path))
    for name in _NAMES:
        if isinstance(audio, MP4):
            for key in _mp4_keys(audio.tags, name):
                del audio.tags[key]
        elif name in audio.tags:
            del audio.tags[name]
    audio.save()
    return True


# ── Measuring and writing ───────────────────────────────────────────────


def tag_file(path: Path) -> bool:
    """Measure *path* and write its track gain. Whether tags were written.

    Never raises: a file that can't be measured, or is silent, is left as
    it is (and logged), the way a song without an ISRC is no less a
    download."""

    if not supported(path):
        logger.debug('ReplayGain: {} is in a format without tags', path.name)
        return False
    try:
        gain = from_profile(measure_loudness(path))
    except Exception as exc:
        logger.warning(
            'ReplayGain: could not measure {} ({}); no tags written',
            path.name,
            exc,
        )
        return False
    if gain is None:
        logger.info('ReplayGain: {} is silent; no tags written', path.name)
        return False
    return write(path, gain)
