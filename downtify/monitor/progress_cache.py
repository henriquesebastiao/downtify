"""A cache for the Monitor page's progress rings.

Working out every watch's progress (``GET /api/monitor/progress``) reads
each artist's whole catalogue and matches it against the library: on a
big library with hundreds of watches that takes close to a minute, and
the page asks again every two minutes while it is open.

So the answer is kept, one per scope (an admin sees every watch, anyone
else only theirs), and handed back at once:

- **Fresh** (younger than :data:`MAX_AGE` and the watches look the same):
  as it is.
- **Stale** (older, or a watch was added, removed, changed or checked
  since): as it is too, marked ``refreshing``, while a new one is worked
  out in the background - at most one at a time per scope, and not more
  often than every :data:`MIN_GAP` seconds, as busy watches are checked
  all the time.
- **Refresh asked for** (the page's button): like stale, whatever its
  age, unless one is already being worked out.
- **None yet**: worked out while the request waits; a second request
  meanwhile waits for the same one instead of starting another.

The last answer for every scope is also kept in a small JSON file next
to the database, so after a restart the page shows the last numbers
straight away (as stale) instead of waiting for the first one.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from loguru import logger

#: A kept answer this young is handed back as it is (seconds).
MAX_AGE = 600.0
#: A stale answer isn't worked out again sooner than this (seconds).
MIN_GAP = 60.0
#: Bumped when the shape of the answer changes, so an old file is ignored.
FILE_VERSION = 1


def watches_signature(watches: Iterable[Any]) -> str:
    """A short fingerprint of what the progress depends on in each watch:
    added, removed, retargeted, its release types or kinds changed, or
    checked again (``last_checked``, ``last_track_count``)."""

    parts = sorted(
        (
            int(w.id),
            str(w.kind),
            str(w.spotify_id),
            bool(w.enabled),
            str(getattr(w, 'release_types', '') or ''),
            str(getattr(w, 'musicbrainz_kinds', '') or ''),
            int(w.last_track_count or 0),
            str(w.last_checked or ''),
        )
        for w in watches
    )
    raw = json.dumps(parts, separators=(',', ':'))
    return hashlib.sha1(raw.encode('utf-8'), usedforsecurity=False).hexdigest()


@dataclass
class _Entry:
    result: dict[str, Any]
    computed_at: float
    signature: str


@dataclass
class _Scope:
    entry: Optional[_Entry] = None
    running: Optional[threading.Event] = None
    error: Optional[BaseException] = None
    started_at: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)


class ProgressCache:
    """Keeps the last progress answer per scope; see the module doc."""

    def __init__(
        self,
        path: Optional[Path] = None,
        *,
        max_age: float = MAX_AGE,
        min_gap: float = MIN_GAP,
        clock: Callable[[], float] = time.time,
        spawn: Optional[Callable[[Callable[[], None]], None]] = None,
    ) -> None:
        self._path = path
        self._max_age = max_age
        self._min_gap = min_gap
        self._clock = clock
        self._spawn = spawn or _spawn_thread
        self._scopes: dict[str, _Scope] = {}
        self._guard = threading.Lock()
        self._file_lock = threading.Lock()
        self._loaded = False

    # ── Public ──────────────────────────────────────────────────────────

    def get(
        self,
        scope: Optional[int],
        signature: str,
        compute: Callable[[], dict[str, Any]],
        *,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """The progress for *scope* (``None`` = every watch), from the
        cache when there is one. *signature* is :func:`watches_signature`
        of the scope's watches; *compute* works the answer out.

        *refresh* (the page's Refresh button): work a new one out in the
        background now, however young the kept one is - unless one is
        already being worked out. The kept one still comes back at once."""

        self._load_file()
        key = _key(scope)
        slot = self._slot(key)
        now = self._clock()
        with slot.lock:
            entry = slot.entry
            if entry is not None:
                stale = (
                    now - entry.computed_at >= self._max_age
                    or entry.signature != signature
                )
                if slot.running is None and (
                    refresh
                    or (stale and now - entry.computed_at >= self._min_gap)
                ):
                    self._start(key, slot, signature, compute)
                return _answer(
                    entry, refreshing=slot.running is not None or stale
                )
            waiting = slot.running
            if waiting is None:
                waiting = self._start(
                    key, slot, signature, compute, background=False
                )
                run_here = True
            else:
                run_here = False
        if run_here:
            self._run(key, slot, signature, compute)
        else:
            waiting.wait()
        with slot.lock:
            if slot.entry is None:
                error = slot.error or RuntimeError('progress not computed')
                raise error
            return _answer(slot.entry, refreshing=slot.running is not None)

    def clear(self) -> None:
        """Forget every kept answer (tests)."""

        with self._guard:
            self._scopes.clear()

    # ── Work ────────────────────────────────────────────────────────────

    def _start(
        self,
        key: str,
        slot: _Scope,
        signature: str,
        compute: Callable[[], dict[str, Any]],
        *,
        background: bool = True,
    ) -> threading.Event:
        done = threading.Event()
        slot.running = done
        slot.error = None
        slot.started_at = self._clock()
        if background:
            self._spawn(lambda: self._run(key, slot, signature, compute))
        return done

    def _run(
        self,
        key: str,
        slot: _Scope,
        signature: str,
        compute: Callable[[], dict[str, Any]],
    ) -> None:
        try:
            result = compute()
        except BaseException as exc:  # noqa: BLE001  # handed to waiters
            logger.warning('Monitor progress: could not work it out: {}', exc)
            with slot.lock:
                slot.error = exc
                done, slot.running = slot.running, None
            if done is not None:
                done.set()
            return
        entry = _Entry(result, self._clock(), signature)
        with slot.lock:
            slot.entry = entry
            done, slot.running = slot.running, None
        if done is not None:
            done.set()
        self._save_file()

    def _slot(self, key: str) -> _Scope:
        with self._guard:
            slot = self._scopes.get(key)
            if slot is None:
                slot = self._scopes[key] = _Scope()
            return slot

    # ── The file ────────────────────────────────────────────────────────

    def _load_file(self) -> None:
        if self._loaded:
            return
        with self._guard:
            if self._loaded:
                return
            self._loaded = True
            data = _read_json(self._path)
            if not data or data.get('version') != FILE_VERSION:
                return
            for key, raw in (data.get('scopes') or {}).items():
                try:
                    entry = _Entry(
                        dict(raw['result']),
                        float(raw['computed_at']),
                        # Never matches: a kept answer from before a
                        # restart is shown, then worked out again.
                        '',
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                self._scopes.setdefault(key, _Scope()).entry = entry

    def _save_file(self) -> None:
        if self._path is None:
            return
        with self._guard:
            scopes = {
                key: {
                    'computed_at': slot.entry.computed_at,
                    'result': slot.entry.result,
                }
                for key, slot in self._scopes.items()
                if slot.entry is not None
            }
        payload = {'version': FILE_VERSION, 'scopes': scopes}
        with self._file_lock:
            tmp = self._path.with_name(self._path.name + '.tmp')
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(
                    json.dumps(payload, separators=(',', ':')),
                    encoding='utf-8',
                )
                os.replace(tmp, self._path)
            except OSError as exc:
                logger.debug('Monitor progress: cache not saved: {}', exc)


def _key(scope: Optional[int]) -> str:
    return 'all' if scope is None else f'user:{int(scope)}'


def _answer(entry: _Entry, *, refreshing: bool) -> dict[str, Any]:
    return {
        **entry.result,
        'computed_at': entry.computed_at,
        'refreshing': bool(refreshing),
    }


def _read_json(path: Optional[Path]) -> Optional[dict[str, Any]]:
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _spawn_thread(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name='monitor-progress', daemon=True).start()
