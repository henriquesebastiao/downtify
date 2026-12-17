"""The slskd quality ladder: sound-quality bands crossed with a format order.

Pure helpers, no I/O. A *ladder* is a dict (see :data:`DEFAULT_LADDER`).
Files are sorted into bands by their bitrate in MP3 terms (other formats
are scaled by a factor, or by a per-format override), and a download
walks the ticked bands in steps: the normal step, the "last resort" step
(after the *harder* line) and the backup step (after the *YouTube* line).
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

from downtify.upgrade.audio_formats import format_of_extension

#: Best to worst; ``unknown`` is a file with no usable bitrate.
BANDS: tuple[str, ...] = (
    'lossless',
    'high',
    'mid',
    'low',
    'poor',
    'trash',
    'unknown',
)
#: Bands with a bitrate floor, best first.
_FLOOR_BANDS = ('high', 'mid', 'low', 'poor', 'trash')
LOSSLESS_FORMATS = frozenset({'flac', 'wav', 'aiff', 'ape', 'wv'})
#: Formats a ladder can list (MP3 is not in ``FORMATS``; it is the base).
LADDER_FORMATS = (
    'mp3',
    'flac',
    'wav',
    'aiff',
    'ape',
    'wv',
    'm4a',
    'ogg',
    'opus',
)
#: One kbps of this format sounds like this many kbps of MP3.
FORMAT_FACTORS = {'mp3': 1.0, 'm4a': 1.0, 'ogg': 1.0, 'opus': 1.6}
#: A VBR file passes a floor at this share of it.
VBR_FLOOR_SHARE = 0.85
#: An .m4a above this many kbps is ALAC (lossless), not AAC.
_M4A_LOSSLESS_KBPS = 500
STEPS = ('normal', 'last_resort', 'backup')

DEFAULT_LADDER: dict[str, Any] = {
    'bands': {
        'lossless': False,
        'high': True,
        'mid': True,
        'low': True,
        'poor': True,
        'trash': False,
        'unknown': False,
    },
    'harder_after': 'mid',
    'youtube_after': 'low',
    'formats': ['mp3', 'm4a', 'ogg', 'opus'],
    'band_floors': {
        'high': 300,
        'mid': 240,
        'low': 180,
        'poor': 96,
        'trash': 0,
    },
    'format_overrides': {},
    'order': 'quality',
    'prefer_bitrate': False,
    'search_harder': True,
    'harder_timeout_seconds': 300,
    'backup_timeout_seconds': 180,
}


def _int(value: Any, default: int, *, minimum: int = 0) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(minimum, number)


def _bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {'1', 'true', 'yes', 'on'}
    if value is None:
        return default
    return bool(value)


def _clean_format(raw: Any) -> str:
    name = str(raw or '').strip().lower().lstrip('.')
    if name == 'mp3':
        return 'mp3'
    return format_of_extension(name) or name


def normalize_ladder(raw: Any) -> dict[str, Any]:
    """*raw* as a complete ladder: defaults filled in, lines clamped so
    the harder line is never below the YouTube line.

    Raises ``ValueError`` when nothing could ever be downloaded (no
    band ticked or no format listed)."""

    src = raw if isinstance(raw, dict) else {}
    default = DEFAULT_LADDER

    raw_bands = src.get('bands')
    raw_bands = raw_bands if isinstance(raw_bands, dict) else {}
    bands = {b: _bool(raw_bands.get(b), default['bands'][b]) for b in BANDS}

    raw_formats = src.get('formats', default['formats'])
    if isinstance(raw_formats, str):
        raw_formats = raw_formats.split(',')
    formats: list[str] = []
    if isinstance(raw_formats, (list, tuple)):
        for item in raw_formats:
            fmt = _clean_format(item)
            if fmt in LADDER_FORMATS and fmt not in formats:
                formats.append(fmt)

    raw_floors = src.get('band_floors')
    raw_floors = raw_floors if isinstance(raw_floors, dict) else {}
    floors = {
        b: _int(raw_floors.get(b), default['band_floors'][b])
        for b in _FLOOR_BANDS
    }

    overrides: dict[str, dict[str, int]] = {}
    raw_over = src.get('format_overrides')
    if isinstance(raw_over, dict):
        for fmt, per_band in raw_over.items():
            name = _clean_format(fmt)
            if name not in LADDER_FORMATS or not isinstance(per_band, dict):
                continue
            clean = {
                b: _int(v, 0)
                for b, v in per_band.items()
                if b in _FLOOR_BANDS
                and str(v if v is not None else '').strip()
            }
            if clean:
                overrides[name] = clean

    harder = src.get('harder_after')
    harder = harder if harder in BANDS else default['harder_after']
    youtube = src.get('youtube_after')
    youtube = youtube if youtube in BANDS else default['youtube_after']
    if BANDS.index(youtube) < BANDS.index(harder):
        youtube = harder

    ladder = {
        'bands': bands,
        'harder_after': harder,
        'youtube_after': youtube,
        'formats': formats,
        'band_floors': floors,
        'format_overrides': overrides,
        'order': 'format' if src.get('order') == 'format' else 'quality',
        'prefer_bitrate': _bool(src.get('prefer_bitrate'), False),
        'search_harder': _bool(
            src.get('search_harder'), default['search_harder']
        ),
        'harder_timeout_seconds': _int(
            src.get('harder_timeout_seconds'),
            default['harder_timeout_seconds'],
            minimum=1,
        ),
        'backup_timeout_seconds': _int(
            src.get('backup_timeout_seconds'),
            default['backup_timeout_seconds'],
            minimum=1,
        ),
    }
    if not formats:
        raise ValueError('Pick at least one format for the ladder.')
    if not any(bands.values()):
        raise ValueError('Tick at least one quality band for the ladder.')
    return copy.deepcopy(ladder)


def _extension(filename: Any) -> str:
    ext = Path(str(filename or '').replace('\\', '/')).suffix.lower()
    return re.sub(r'[^a-z0-9]+', '', ext)


def _format_of(row: dict[str, Any]) -> str:
    ext = _extension(row.get('filename'))
    return 'mp3' if ext == 'mp3' else format_of_extension(ext)


def _bitrate(row: dict[str, Any]) -> int:
    value = row.get('bitRate', row.get('bitrate'))
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def classify(file_row: dict[str, Any], ladder: dict[str, Any]) -> str | None:
    """The band of *file_row*, or ``None`` when its format is not one of
    the ladder's formats."""

    fmt = _format_of(file_row)
    if not fmt or fmt not in ladder['formats']:
        return None
    bitrate = _bitrate(file_row)
    if fmt in LOSSLESS_FORMATS:
        return 'lossless'
    if fmt == 'm4a' and bitrate > _M4A_LOSSLESS_KBPS:
        return 'lossless'
    if bitrate <= 0:
        return 'unknown'
    vbr = bool(file_row.get('isVariableBitRate'))
    factor = FORMAT_FACTORS.get(fmt, 1.0)
    overrides = ladder.get('format_overrides', {}).get(fmt, {})
    for band in _FLOOR_BANDS:
        if band in overrides:
            floor = float(overrides[band])
        else:
            floor = ladder['band_floors'][band] / factor
        if vbr:
            floor *= VBR_FLOOR_SHARE
        if bitrate >= floor - 1e-9:
            return band
    return 'trash'


def steps(ladder: dict[str, Any]) -> dict[str, list[str]]:
    """The ticked bands of each step, best band first."""

    harder = BANDS.index(ladder['harder_after'])
    youtube = BANDS.index(ladder['youtube_after'])
    out: dict[str, list[str]] = {s: [] for s in STEPS}
    for index, band in enumerate(BANDS):
        if not ladder['bands'].get(band):
            continue
        if index <= harder:
            out['normal'].append(band)
        elif index <= youtube:
            out['last_resort'].append(band)
        else:
            out['backup'].append(band)
    return out


def order_for_step(
    ranked: list[dict[str, Any]],
    ladder: dict[str, Any],
    step: str,
    avoid: frozenset[str],
) -> list[dict[str, Any]]:
    """The rows of *ranked* that belong to *step*, in download order.

    Rows in a globally avoided format are dropped. Within one band and
    format the better match comes first (or the higher bitrate with
    ``prefer_bitrate``)."""

    wanted = steps(ladder).get(step, [])
    formats = ladder['formats']
    keyed: list[tuple[tuple, dict[str, Any]]] = []
    for row in ranked:
        band = classify(row, ladder)
        if band is None or band not in wanted:
            continue
        ext = _extension(row.get('filename'))
        fmt = _format_of(row)
        if ext in avoid or fmt in avoid:
            continue
        try:
            score = float(row.get('match_score') or 0)
        except (TypeError, ValueError):
            score = 0.0
        bitrate = _bitrate(row)
        rank = (
            (-bitrate, -score)
            if ladder['prefer_bitrate']
            else (-score, -bitrate)
        )
        b, f = BANDS.index(band), formats.index(fmt)
        key = (f, b, *rank) if ladder['order'] == 'format' else (b, f, *rank)
        keyed.append((key, row))
    keyed.sort(key=lambda item: item[0])
    return [row for _, row in keyed]


def best_band_seen(
    ranked: list[dict[str, Any]], ladder: dict[str, Any]
) -> str | None:
    """The best band among *ranked* (ticked or not), or ``None``."""

    seen = [
        BANDS.index(band)
        for band in (classify(row, ladder) for row in ranked)
        if band is not None
    ]
    return BANDS[min(seen)] if seen else None
