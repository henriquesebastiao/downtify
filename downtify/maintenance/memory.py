"""Memory reading, pressure levels and a recommended limit.

Standard library only. Reads cgroup v2, then cgroup v1, then the process's
own numbers, all relative to a ``root`` so tests can use fake files.
"""

from __future__ import annotations

import ctypes
import gc
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# Recommended-limit constants, from the note "Downtify - Memory measurement
# 2026-12" (2026-12-05).
BASE_MIB = 340  # measured
PER_1K_SONGS_MIB = 12  # measured
PER_DOWNLOAD_MIB = 60  # estimated
HEADROOM_MIB = 840  # measured

_V1_NO_LIMIT = 2**60

#: How long use must stay above a level's mark before the level counts
#: (see :class:`MemoryLevel`): a few readings of the coordinator's loop.
SUSTAIN_SECONDS = 10.0


@dataclass
class MemoryReading:
    used: Optional[int]
    limit: Optional[int]
    machine: Optional[int]
    source: str  # 'cgroup2' | 'cgroup1' | 'process' | 'unknown'


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding='utf-8').strip()
    except (OSError, ValueError):
        return None


def _read_int(path: Path) -> Optional[int]:
    text = _read_text(path)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _stat_value(path: Path, keys: tuple[str, ...]) -> int:
    text = _read_text(path)
    if not text:
        return 0
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] in keys:
            try:
                return int(parts[1])
            except ValueError:
                return 0
    return 0


def _kb_field(path: Path, name: str) -> Optional[int]:
    text = _read_text(path)
    if not text:
        return None
    for line in text.splitlines():
        if line.startswith(name + ':'):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    return int(parts[1]) * 1024
                except ValueError:
                    return None
    return None


def read_memory(root: Path = Path('/')) -> MemoryReading:
    root = Path(root)
    machine = _kb_field(root / 'proc/meminfo', 'MemTotal')

    # cgroup v2
    cg2 = root / 'sys/fs/cgroup'
    raw = _read_text(cg2 / 'memory.max')
    current = _read_int(cg2 / 'memory.current')
    if raw is not None and current is not None:
        # Without a limit (``max``) the container's own count still
        # covers the programs Downtify starts (ffmpeg, yt-dlp, Deno),
        # which the process's resident memory leaves out.
        limit: Optional[int] = None
        if raw != 'max':
            try:
                limit = int(raw)
            except ValueError:
                limit = None
        if raw == 'max' or limit is not None:
            inactive = _stat_value(cg2 / 'memory.stat', ('inactive_file',))
            return MemoryReading(
                max(current - inactive, 0), limit, machine, 'cgroup2'
            )

    # cgroup v1
    cg1 = root / 'sys/fs/cgroup/memory'
    limit = _read_int(cg1 / 'memory.limit_in_bytes')
    usage = _read_int(cg1 / 'memory.usage_in_bytes')
    if limit is not None and usage is not None:
        inactive = _stat_value(
            cg1 / 'memory.stat', ('total_inactive_file', 'inactive_file')
        )
        return MemoryReading(
            max(usage - inactive, 0),
            limit if limit < _V1_NO_LIMIT else None,
            machine,
            'cgroup1',
        )

    # the process's own resident memory
    rss = _kb_field(root / 'proc/self/status', 'VmRSS')
    if rss is not None:
        return MemoryReading(rss, None, machine, 'process')
    return MemoryReading(None, None, machine, 'unknown')


def parse_budget_gb(value: object) -> float:
    """``memory_budget_gb``: a number from 0 (automatic) to 1024, kept to
    one decimal. Anything else raises ``ValueError``."""

    if isinstance(value, bool):
        raise ValueError('Memory budget must be a number')
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ValueError('Memory budget must be a number') from None
    if not 0 <= number <= 1024:
        raise ValueError('Memory budget must be between 0 and 1024 GB')
    number = round(number, 1)
    return int(number) if number == int(number) else number


def budget_bytes(setting_gb: float, reading: MemoryReading) -> Optional[int]:
    """Bytes the app may use. 0 means automatic."""
    if setting_gb and setting_gb > 0:
        return int(setting_gb * 1024**3)
    if reading.limit:
        # A limit set above the machine's own RAM is never reached: the
        # machine runs out first, so the smaller of the two counts.
        limit = min(reading.limit, reading.machine or reading.limit)
        return limit * 85 // 100
    if reading.machine:
        return reading.machine // 2
    return None


class MemoryLevel:
    """normal -> careful at 70%, -> hold at 85%.

    careful is left below 65%. hold is left only below 60% and at least
    30 s after it began, and always lands on careful for that tick.

    With *sustain_seconds*, a level is only entered once the use has
    stayed at or above its mark that long, so a spike of a second or two
    that one reading happens to catch is not taken for a climb. At
    :attr:`CRITICAL` (95%) hold comes at once: waiting there could be
    too late. Getting it wrong costs little either way, since a level
    only holds back what would start next.
    """

    CAREFUL_ON = 0.70
    CAREFUL_OFF = 0.65
    HOLD_ON = 0.85
    HOLD_OFF = 0.60
    HOLD_MIN_SECONDS = 30.0
    CRITICAL = 0.95

    def __init__(self, sustain_seconds: float = 0.0) -> None:
        self.level = 'normal'
        self.sustain_seconds = sustain_seconds
        self._hold_since = 0.0
        #: Since when the use has been at or above each mark, unbroken.
        self._careful_from: Optional[float] = None
        self._hold_from: Optional[float] = None

    def _lasted(self, since: Optional[float], now: float) -> bool:
        return since is not None and now - since >= self.sustain_seconds

    def update(
        self, used: Optional[int], budget: Optional[int], now: float
    ) -> str:
        if used is None or not budget:
            self.level = 'normal'
            self._careful_from = self._hold_from = None
            return self.level
        ratio = used / budget
        if ratio >= self.CAREFUL_ON:
            if self._careful_from is None:
                self._careful_from = now
        else:
            self._careful_from = None
        if ratio >= self.HOLD_ON:
            if self._hold_from is None:
                self._hold_from = now
        else:
            self._hold_from = None
        if self.level == 'hold':
            if (
                ratio < self.HOLD_OFF
                and now - self._hold_since >= self.HOLD_MIN_SECONDS
            ):
                self.level = 'careful'
        elif ratio >= self.CRITICAL or self._lasted(self._hold_from, now):
            self.level = 'hold'
            self._hold_since = now
        elif self.level == 'careful':
            if ratio < self.CAREFUL_OFF:
                self.level = 'normal'
        elif self._lasted(self._careful_from, now):
            self.level = 'careful'
        return self.level


def slots(level: str, used: Optional[int], budget: Optional[int]) -> int:
    """How many heavy jobs may run at once: one, or none while memory is
    held. (*used* and *budget* are kept for callers; they no longer
    matter.)"""
    return 0 if level == 'hold' else 1


@dataclass
class Recommendation:
    gb: int
    parts: list[tuple[str, int]]


def recommend_limit(songs: int, parallel_downloads: int) -> Recommendation:
    # Deliberately conservative: a plain sum, rounded up to whole GB.
    parts = [
        ('base', BASE_MIB),
        ('library', math.ceil(max(songs, 0) / 1000 * PER_1K_SONGS_MIB)),
        ('downloads', max(parallel_downloads, 0) * PER_DOWNLOAD_MIB),
        ('headroom', HEADROOM_MIB),
    ]
    total = sum(mib for _k, mib in parts)
    return Recommendation(gb=max(1, math.ceil(total / 1024)), parts=parts)


def trim() -> None:
    """Free memory back to the OS where possible. No-op off glibc."""
    gc.collect()
    try:
        ctypes.CDLL('libc.so.6').malloc_trim(0)
    except (OSError, AttributeError):
        pass
