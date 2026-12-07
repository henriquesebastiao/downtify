"""Which of a user's devices are connected right now, playing or not.

Every web tab (and every app that wants to take part) announces itself
on its WebSocket with ``{type: 'presence', auto_sync}``: when the socket
opens, whenever the switch changes and every :data:`HEARTBEAT` seconds.
A socket that closes, or stays silent for :data:`PRESENCE_TIMEOUT`
seconds, is no longer present. Memory only.

A present device has the member id ``<device_id>:<client_id>`` (the same
form as the key :class:`~downtify.auth.activity.NowPlaying` uses for a
player that reports with ``player = client_id``), so a device that plays
nothing can still be a member of a sync group.

One browser is one device: of the sockets that share a ``device_id``
(or, for a signed-in browser that has none, the ``browser`` id its tabs
share) only one is a candidate for a group: the one that plays, else
the one that connected last.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Optional

#: A socket silent for this long (seconds) is no longer present.
PRESENCE_TIMEOUT = 90.0
#: How often (seconds) a client repeats its announcement.
HEARTBEAT = 30.0
#: Longest id taken from a client.
_ID_MAX = 64
#: Longest device name kept.
_LABEL_MAX = 120


def _clock() -> float:
    return time.monotonic()


def member_id(device_id: str, client_id: str) -> str:
    """The id of a present device in a group."""

    return f'{device_id}:{client_id[:_ID_MAX]}'


def device_key(entry: dict[str, Any]) -> str:
    """What makes two sockets one device: the paired device, else the
    browser id its tabs share, else the socket itself."""

    if entry['device_id']:
        return f'd:{entry["device_id"]}'
    if entry['browser']:
        return f'b:{entry["browser"]}'
    return f'c:{entry["client_id"]}'


class Presence:
    """The user's connected devices. Thread-safe."""

    def __init__(self, timeout: float = PRESENCE_TIMEOUT) -> None:
        self._timeout = timeout
        self._lock = threading.Lock()
        # (user_id, client_id) -> entry
        self._entries: dict[tuple[int, str], dict[str, Any]] = {}

    def _drop_stale(self, now: float) -> bool:
        stale = [
            key
            for key, entry in self._entries.items()
            if now - entry['seen'] > self._timeout
        ]
        for key in stale:
            del self._entries[key]
        return bool(stale)

    def announce(
        self,
        user_id: int,
        client_id: str,
        device_id: str = '',
        auto_sync: bool = True,
        browser: str = '',
        label: str = '',
        volume: Optional[float] = None,
    ) -> bool:
        """Note a socket's announcement; whether the set of present
        devices (or one's switch or volume) changed. *volume* is the
        device's own level (0 to 1), ``None`` when it does not say."""

        now = _clock()
        client_id = str(client_id)[:_ID_MAX]
        key = (int(user_id), client_id)
        with self._lock:
            dropped = self._drop_stale(now)
            previous = self._entries.get(key)
            same = (
                previous is not None
                and previous['device_id'] == device_id
                and previous['auto_sync'] == bool(auto_sync)
                and previous['browser'] == browser
                and previous['label'] == str(label)[:_LABEL_MAX]
                and previous['volume'] == volume
            )
            self._entries[key] = {
                'id': member_id(device_id, client_id),
                'player': client_id,
                'client_id': client_id,
                'device_id': device_id,
                'browser': browser[:_ID_MAX],
                'label': str(label)[:_LABEL_MAX],
                'user_id': int(user_id),
                'auto_sync': bool(auto_sync),
                'volume': volume,
                'seen': now,
                'since': previous['since'] if same and previous else now,
            }
            return dropped or not same

    def drop(self, user_id: int, client_id: str) -> bool:
        """A socket closed; whether it was present."""

        with self._lock:
            return (
                self._entries.pop((int(user_id), client_id), None) is not None
            )

    def forget_user(self, user_id: int) -> None:
        with self._lock:
            for key in [k for k in self._entries if k[0] == int(user_id)]:
                del self._entries[key]

    def expire(self) -> bool:
        """Drop the silent ones; whether any went."""

        with self._lock:
            return self._drop_stale(_clock())

    def entries(self, user_id: int) -> list[dict[str, Any]]:
        """The user's present sockets, the one that connected first
        first."""

        with self._lock:
            self._drop_stale(_clock())
            found = [
                dict(e) for k, e in self._entries.items() if k[0] == user_id
            ]
        found.sort(key=lambda e: e['since'])
        return found

    def get(self, user_id: int, mid: str) -> Optional[dict[str, Any]]:
        for entry in self.entries(user_id):
            if entry['id'] == mid:
                return entry
        return None

    def has(self, user_id: int, mid: str) -> bool:
        return self.get(user_id, mid) is not None

    def candidates(
        self,
        user_id: int,
        rank: Callable[[dict[str, Any]], int],
    ) -> list[dict[str, Any]]:
        """The sockets that may be in a group: those with ``auto_sync``,
        one per device - the best by *rank* (higher is better: playing),
        then the one that connected last. Ordered as they connected."""

        best: dict[str, dict[str, Any]] = {}
        for entry in self.entries(user_id):
            if not entry['auto_sync']:
                continue
            key = device_key(entry)
            kept = best.get(key)
            if kept is None or (rank(entry), entry['since']) > (
                rank(kept),
                kept['since'],
            ):
                best[key] = entry
        return sorted(best.values(), key=lambda e: e['since'])

    def devices(self, user_id: int) -> list[dict[str, Any]]:
        """What the user's sockets are told: ``[{id, player,
        auto_sync, label}]``, one per socket (*label*: the name the
        sessions show, from the handshake), plus ``volume`` (0 to 1) for
        a device that said it."""

        return [
            {
                'id': e['id'],
                'player': e['player'],
                'auto_sync': e['auto_sync'],
                'label': e.get('label', ''),
                **({} if e['volume'] is None else {'volume': e['volume']}),
            }
            for e in self.entries(user_id)
        ]
