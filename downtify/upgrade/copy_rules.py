"""The rules that decide whether a slskd copy is accepted for a YouTube
song, remembered with the outcome.

When "Upgrade YouTube downloads" finds no acceptable copy, the store
keeps a :func:`snapshot` of the rules it judged by, as short JSON
(:func:`dump`). A later Recheck can then tell the songs judged by rules
that differ from today's. Only what this job really reads is in the
snapshot: the slskd minimum bitrate, the format list and priority and
the timeouts are left out, so changing them never offers a pointless
recheck.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from downtify.sources import slskd
from downtify.tagging.track_tag_match import duration_tolerances_from_settings
from downtify.upgrade import low_bitrate
from downtify.upgrade.audio_formats import extensions_of
from downtify.upgrade.youtube_store import NO_COPY_REASONS

__all__ = [
    'AUTO_SCORE_MARGIN',
    'NO_COPY_REASONS',
    'dump',
    'load',
    'snapshot',
]

#: A candidate scoring under slskd's match minimum plus this is not
#: taken (``weak_match``): the file stays as it is. With slskd's default
#: minimum (5) that is 8: clean, correct matches score about 9-13.
AUTO_SCORE_MARGIN = 3


def snapshot(settings: dict[str, Any]) -> dict[str, Any]:
    """The rules that decide whether a copy is accepted, from the slskd
    *settings* (a plain dict, as the job reads them)."""

    avoided = extensions_of(settings.get('avoid_formats') or [])
    tolerance = duration_tolerances_from_settings(settings)
    return {
        'formats': [
            ext for ext in low_bitrate.LOSSY_EXTENSIONS if ext not in avoided
        ],
        'min_kbps': low_bitrate.ACCEPTED_KBPS,
        'min_match': slskd._match_min_score(settings) + AUTO_SCORE_MARGIN,
        'length_seconds': tolerance['seconds'],
        'length_percent': tolerance['percent'],
        'mix_percent': tolerance['mix_percent'],
    }


def dump(snap: dict[str, Any]) -> str:
    """*snap* as JSON with sorted keys and no spaces, so two equal
    snapshots are the same text."""

    return json.dumps(snap, sort_keys=True, separators=(',', ':'))


def load(text: str) -> Optional[dict[str, Any]]:
    """A stored snapshot; ``None`` for empty or unreadable text."""

    if not text:
        return None
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None
