"""Names for the web players of an account: the one the user chose, else
the host name the network gives the client's address (reverse DNS).

The lookup blocks, so it never runs on the path of a frame: a socket's
handshake waits for it a moment (:data:`WAIT`), anything else only reads
the cache and starts the lookup in a thread for next time.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from typing import Callable, Optional

#: Longest name a user may give a device.
NAME_MAX = 40
#: How long (seconds) a caller waits for a lookup.
WAIT = 0.5
#: How long (seconds) an answer, or a failure, is remembered per address.
CACHE_TTL = 3600.0
#: Most addresses remembered.
CACHE_MAX = 512

_CONTROL = re.compile(r'[\x00-\x1f\x7f]+')
_NUMERIC = re.compile(r'^[\d\-_.x]+$', re.IGNORECASE)

#: The resolver (replaced in tests).
_reverse: Callable[[str], tuple[str, list[str], list[str]]] = (
    socket.gethostbyaddr
)
_lock = threading.Lock()
# ip -> (expires at, name or '')
_cache: dict[str, tuple[float, str]] = {}
# ip -> event set when its running lookup is over
_running: dict[str, threading.Event] = {}


def clean_name(value: object) -> str:
    """A name given by the user: text, one line, at most
    :data:`NAME_MAX` characters (``''`` when there is none)."""

    if not isinstance(value, str):
        return ''
    text = _CONTROL.sub(' ', value)
    return ' '.join(text.split())[:NAME_MAX].strip()


def host_label(hostname: str) -> str:
    """The first label of a host name (``GROSPC.home`` -> ``GROSPC``), or
    ``''`` when it is only an address in disguise or not a name."""

    first = (hostname or '').strip().rstrip('.').split('.')[0].strip()
    if not first or first.lower() == 'localhost':
        return ''
    try:
        ipaddress.ip_address(first)
    except ValueError:
        pass
    else:
        return ''
    if _NUMERIC.match(first) or first.lower().startswith(('ip-', 'ip_')):
        return ''
    return clean_name(first)


def _lookup(ip: str) -> None:
    name = ''
    try:
        name = host_label(_reverse(ip)[0])
    except (OSError, ValueError, IndexError):
        name = ''
    with _lock:
        if len(_cache) >= CACHE_MAX:
            _cache.clear()
        _cache[ip] = (time.monotonic() + CACHE_TTL, name)
        done = _running.pop(ip, None)
    if done is not None:
        done.set()


def network_name(ip: str, wait: bool = False) -> str:
    """The host name of *ip* from the network, or ``''``: unknown, not
    a name, or not found yet. With *wait* a missing answer is awaited for
    at most :data:`WAIT` seconds; the lookup goes on in its thread and
    its answer, failure included, is cached."""

    if not ip:
        return ''
    with _lock:
        cached = _cache.get(ip)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]
        event: Optional[threading.Event] = _running.get(ip)
        if event is None:
            event = threading.Event()
            _running[ip] = event
            threading.Thread(
                target=_lookup, args=(ip,), name='rdns', daemon=True
            ).start()
    if not wait:
        return ''
    event.wait(WAIT)
    with _lock:
        found = _cache.get(ip)
    return found[1] if found else ''


def forget() -> None:
    """Empty the cache (tests)."""

    with _lock:
        _cache.clear()
