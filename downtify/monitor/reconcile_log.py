"""What the hourly sweep of downloaded songs forgot, and when it held back.

:func:`downtify.monitor.core.reconcile_downloaded_tracks` forgets a
watch's downloaded song once its file is gone from every library folder,
so the watch downloads it again. That only ever showed as a log line
(issue #394, item 6), and a library folder that is briefly missing - a
network share that didn't mount, a drive that is asleep - looked like
every song gone at once: all of them forgotten, and every watch
downloading its whole playlist again.

:class:`ReconcileLog` keeps, in ``<data>/monitor_reconcile.json`` (a
note beside the databases: no schema change, safe to lose):

- the last sweep: when, how many songs it looked at, how many it forgot;
- the songs forgotten lately (newest first, :data:`KEEP` of them) with
  their watch, so the Monitor page can list them;
- a *held* sweep: one that would forget at least :data:`HOLD_MIN` songs
  and :data:`HOLD_SHARE` of all of them. Nothing is forgotten then; the
  Monitor page asks an admin first. The hold clears by itself once a
  sweep finds fewer missing (the folder came back).
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from loguru import logger

FILE_NAME = 'monitor_reconcile.json'
#: Forgotten songs kept for the list.
KEEP = 500
#: Songs shown for a held sweep.
SAMPLE = 50
#: A sweep forgetting at least this many songs, and at least
#: :data:`HOLD_SHARE` of them all, waits for an admin.
HOLD_MIN = 50
HOLD_SHARE = 0.10


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def should_hold(missing: int, total: int) -> bool:
    """Whether forgetting *missing* of *total* songs looks like a folder
    that is away rather than files that were deleted."""

    return missing >= HOLD_MIN and missing >= HOLD_SHARE * max(total, 1)


class ReconcileLog:
    """The sweeps' results, kept across restarts."""

    def __init__(self) -> None:
        self.path: Optional[Path] = None
        self._lock = threading.Lock()
        self._data: dict[str, Any] = {}

    def configure(self, path: Optional[Path]) -> None:
        self.path = Path(path) if path else None
        self._data = {}
        if self.path is None:
            return
        try:
            raw = json.loads(self.path.read_text('utf-8'))
        except (OSError, ValueError):
            return
        if isinstance(raw, dict):
            self._data = raw

    def _save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self._data), 'utf-8')
            tmp.replace(self.path)
        except OSError:
            logger.opt(exception=True).debug(
                'Could not save the downloaded-song sweep result'
            )

    def swept(self, checked: int, removed: list[dict[str, Any]]) -> None:
        """A sweep ran and forgot *removed* (rows as :meth:`status` lists
        them); any hold is over."""

        at = _now()
        with self._lock:
            self._data['last'] = {
                'at': at,
                'checked': checked,
                'removed': len(removed),
            }
            self._data.pop('held', None)
            if removed:
                rows = [{**row, 'at': at} for row in removed]
                old = self._data.get('removed')
                old = old if isinstance(old, list) else []
                self._data['removed'] = (rows + old)[:KEEP]
            self._save()

    def held(self, checked: int, missing: list[dict[str, Any]]) -> None:
        """A sweep found *missing* songs but forgot none of them."""

        at = _now()
        with self._lock:
            self._data['last'] = {
                'at': at,
                'checked': checked,
                'removed': 0,
                'held': len(missing),
            }
            self._data['held'] = {
                'at': at,
                'count': len(missing),
                'checked': checked,
                'songs': missing[:SAMPLE],
            }
            self._save()

    def status(self) -> dict[str, Any]:
        """``{last, held, removed}`` for the Monitor page."""

        with self._lock:
            removed = self._data.get('removed')
            return {
                'last': self._data.get('last'),
                'held': self._data.get('held'),
                'removed': removed if isinstance(removed, list) else [],
            }

    def clear(self) -> None:
        """Forget the list of forgotten songs (the hold stays)."""

        with self._lock:
            if self._data.pop('removed', None) is not None:
                self._save()


#: The one of this process.
log = ReconcileLog()


def configure(path: Optional[Path]) -> None:
    log.configure(path)
