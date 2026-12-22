"""Quiet hours: a daily time when automatic work waits.

Some people want their connection, their disks or their Soulseek slots
for themselves at certain hours. Between ``start`` and ``end`` (the
server's local time, ``HH:MM``; the end may be past midnight):

- ``watches``: no scheduled watch check starts, and one that is running
  starts no new song. It stops like a check that ran out of time, so
  the watch stays due and carries on afterwards.
- ``jobs``: the maintenance jobs the timetable queued stay in line. A
  job that already runs goes on.

Whatever someone starts by hand is never held: a pasted link, "Check
now", a job started from the Maintenance page. Neither is the queue.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Mapping, Optional

DEFAULTS: dict[str, Any] = {
    'enabled': False,
    'start': '18:00',
    'end': '23:00',
    'watches': True,
    'jobs': True,
}

_TIME = re.compile(r'([01]\d|2[0-3]):([0-5]\d)')


def _time(value: Any, default: str) -> str:
    text = str(value or '').strip()
    return text if _TIME.fullmatch(text) else default


def clean(raw: Any) -> dict[str, Any]:
    """Complete ``quiet_hours`` settings; bad values become defaults."""

    data = raw if isinstance(raw, dict) else {}
    return {
        'enabled': data.get('enabled') is True,
        'start': _time(data.get('start'), DEFAULTS['start']),
        'end': _time(data.get('end'), DEFAULTS['end']),
        'watches': data.get('watches', True) is not False,
        'jobs': data.get('jobs', True) is not False,
    }


def held_until(
    settings: Optional[Mapping[str, Any]],
    what: str,
    now: Optional[datetime] = None,
) -> Optional[str]:
    """When the quiet hours that hold *what* (``watches`` or ``jobs``)
    end, as ``HH:MM``; ``None`` when it isn't held now. The same start
    and end is no time at all, not the whole day."""

    options = clean((settings or {}).get('quiet_hours'))
    if not options['enabled'] or not options[what]:
        return None
    start, end = options['start'], options['end']
    at = (now or datetime.now()).strftime('%H:%M')
    if start <= end:
        inside = start <= at < end
    else:
        inside = at >= start or at < end
    return end if inside else None
