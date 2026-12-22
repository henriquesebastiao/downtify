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

from loguru import logger

from downtify.sources import slskd_peers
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
    except (TypeError, ValueError, OverflowError):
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

    # Floors only ever go down the list: a lower band never asks for more
    # than the one above it.
    for above, below in zip(_FLOOR_BANDS, _FLOOR_BANDS[1:]):
        floors[below] = min(floors[below], floors[above])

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
    # Of the files equal in band and format, those of users who just kept
    # a transfer waiting come last (slskd_peers).
    keyed.sort(
        key=lambda item: (
            item[0][:2],
            slskd_peers.goes_last(str(item[1].get('username') or '')),
            item[0],
        )
    )
    return [row for _, row in keyed]


def best_band_seen(
    ranked: list[dict[str, Any]],
    ladder: dict[str, Any],
    avoid: frozenset[str] = frozenset(),
) -> str | None:
    """The best band among *ranked* (ticked or not), or ``None``. Rows in
    a globally avoided format don't count, so the answer never names a
    file that could not be downloaded anyway."""

    seen = [
        BANDS.index(band)
        for band in (
            classify(row, ladder)
            for row in ranked
            if _extension(row.get('filename')) not in avoid
            and _format_of(row) not in avoid
        )
        if band is not None
    ]
    return BANDS[min(seen)] if seen else None


def _legacy_formats(raw: dict[str, Any], whitelist: bool) -> list[str]:
    value = raw.get('extensions')
    if isinstance(value, str):
        value = value.split(',')
    items = value if isinstance(value, (list, tuple)) else []
    if not any(str(e).strip() for e in items):
        items = ['mp3', 'flac']  # what the old picker assumed
    listed: list[str] = []
    for item in items:
        fmt = _clean_format(item)
        if fmt in LADDER_FORMATS and fmt not in listed:
            listed.append(fmt)
    if whitelist:
        return listed or ['mp3']
    return listed + [f for f in LADDER_FORMATS if f not in listed]


def ladder_from_legacy(  # noqa: PLR0914
    raw_slskd: dict[str, Any],
) -> dict[str, Any]:
    """A ladder that accepts the same files as the old quality settings
    (``extensions``, ``min_bitrate``, the fine-tune fields), so a user who
    never touches the ladder sees no change.

    The band holding the lowest legacy floor gets that floor; the bands
    above it are ticked and the ones below are not. A format whose own
    floor differs from what its factor would give is pinned in
    ``format_overrides`` (in that format's own kbps). The "search harder"
    and "YouTube" lines sit right after the lowest ticked band, so no new
    step runs. Files the ladder cannot name (``wma`` and the like) are
    dropped; legacy ``max_bitrate`` is not carried over except that it
    stops the ALAC-in-m4a (lossless) band from being ticked."""

    raw = raw_slskd if isinstance(raw_slskd, dict) else {}
    strict = _bool(raw.get('strict_format_priority'), False)
    whitelist = _bool(raw.get('extensions_whitelist'), False)
    advanced = _bool(raw.get('advanced'), False)
    general = _int(raw.get('min_bitrate'), 256)
    formats = _legacy_formats(raw, whitelist)

    per_format: dict[str, int] = {}
    explicit: set[str] = set()
    raw_floors = raw.get('format_min_bitrate')
    if advanced and isinstance(raw_floors, dict):
        for ext, value in raw_floors.items():
            fmt = _clean_format(ext)
            if (
                fmt in formats
                and str(value if value is not None else '').strip()
            ):
                per_format[fmt] = _int(value, general)
                explicit.add(fmt)

    lossy = [f for f in formats if f not in LOSSLESS_FORMATS]
    legacy_floor = {f: per_format.get(f, general) for f in lossy}
    base = min(legacy_floor.values()) if lossy else None

    bands = {b: False for b in BANDS}
    floors = dict(DEFAULT_LADDER['band_floors'])
    if base is not None:
        if base == 0:
            lowest = 'trash'
        else:
            lowest = 'poor'
            for band in _FLOOR_BANDS[:-1]:
                if DEFAULT_LADDER['band_floors'][band] <= base:
                    lowest = band
                    break
        floors[lowest] = base
        for band in _FLOOR_BANDS:
            bands[band] = True
            if band == lowest:
                break
    ticked_floor_bands = [b for b in _FLOOR_BANDS if bands[b]]

    overrides: dict[str, dict[str, int]] = {}
    for fmt in lossy:
        natural = base is not None and (
            abs(legacy_floor[fmt] * FORMAT_FACTORS.get(fmt, 1.0) - base) < 1e-9
        )
        if fmt in explicit or not natural:
            overrides[fmt] = {b: legacy_floor[fmt] for b in ticked_floor_bands}

    max_bitrate = _int(raw.get('max_bitrate'), 0) if advanced else 0
    # A cap on the bitrate exists to skip lossless audio: it stays off.
    bands['lossless'] = max_bitrate == 0 and (
        any(f in LOSSLESS_FORMATS for f in formats) or 'm4a' in formats
    )

    mode = str(raw.get('unknown_bitrate') or 'auto').strip().lower()
    if not advanced or mode not in {'auto', 'allow', 'reject'}:
        mode = 'auto'
    bands['unknown'] = mode == 'allow' or (
        mode == 'auto' and not (strict and general > 0)
    )

    if bands['unknown']:
        line = 'unknown'
    else:
        line = (
            next(b for b in reversed(BANDS) if bands[b])
            if any(bands.values())
            else 'lossless'
        )

    return normalize_ladder({
        'bands': bands,
        'harder_after': line,
        'youtube_after': line,
        'formats': formats,
        'band_floors': floors,
        'format_overrides': overrides,
        'order': 'format' if strict else 'quality',
        'prefer_bitrate': advanced and _bool(raw.get('prefer_bitrate'), False),
        'search_harder': False,
    })


_WARNED: set[str] = set()


#: The quality settings of versions before the ladder. A saved slskd
#: block with none of them never had quality settings to migrate.
LEGACY_QUALITY_KEYS = frozenset({
    'extensions',
    'extensions_whitelist',
    'strict_format_priority',
    'min_bitrate',
    'advanced',
    'unknown_bitrate',
    'format_min_bitrate',
    'max_bitrate',
    'prefer_bitrate',
})


def effective_ladder(raw_slskd: dict[str, Any]) -> dict[str, Any]:
    """The saved ladder of the slskd settings, or one migrated from the
    old quality settings when there is none or it is unusable (not an
    object, or nothing could be downloaded with it). The fallback is
    logged once per distinct bad value. Settings with neither a ladder
    nor any old quality key (a new install) get :data:`DEFAULT_LADDER`."""

    raw = raw_slskd if isinstance(raw_slskd, dict) else {}
    saved = raw.get('ladder')
    if saved:
        if isinstance(saved, dict):
            try:
                return normalize_ladder(saved)
            except ValueError as exc:
                reason = str(exc)
        else:
            reason = 'it is not an object'
        key = repr(saved)
        if key not in _WARNED:
            _WARNED.add(key)
            logger.warning(
                'Ignoring the saved slskd ladder ({}); using the old '
                'quality settings instead',
                reason,
            )
    if not LEGACY_QUALITY_KEYS & raw.keys():
        return copy.deepcopy(DEFAULT_LADDER)
    return ladder_from_legacy(raw)
