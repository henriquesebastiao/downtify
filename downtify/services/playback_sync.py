"""Synchronized playback over the WebSocket (``WS /api/ws``): the clock
the players tune themselves against, the leader's state relayed to the
other devices of its group (:mod:`downtify.player.sync`), and the
presence each socket announces, which lets groups form by themselves
(:mod:`downtify.player.presence`).

The socket loop only hands each text message to :func:`handle_message`,
which never raises: anything malformed, too long or unknown is ignored.
"""

from __future__ import annotations

import asyncio
import json
import math
import time
from typing import Any, Optional

from loguru import logger

from downtify.auth.activity import clean_track, clean_volume
from downtify.player.sync import Outcome
from downtify.services import device_names
from downtify.services import playback as playback_service
from downtify.services.state import state

#: Longest message a client may send, in bytes.
MAX_MESSAGE = 8 * 1024
#: Longest output latency taken as true, in seconds.
MAX_LATENCY = 5.0
#: How often (seconds) the leader's queue is read again while it leads.
QUEUE_REFRESH = 10.0
#: Songs whose ids were filled in, kept per group (bounded).
_FILLED_MAX = 64
_filled: dict[tuple[str, str, str], dict[str, str]] = {}


def _anchor() -> float:
    # The wall clock and the monotonic one, read as close as can be.
    before = time.perf_counter()
    wall = time.time_ns() / 1e6
    after = time.perf_counter()
    return wall - (before + after) / 2 * 1000


#: Epoch milliseconds minus the monotonic clock's, taken once: the
#: server clock below then never jumps when the system clock is stepped.
_ANCHOR_MS = _anchor()


def server_ms() -> float:
    """The server clock in milliseconds since the epoch, read from a
    monotonic clock anchored once on the epoch."""

    return _ANCHOR_MS + time.perf_counter() * 1000


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def clean_sync_state(
    message: dict[str, Any], group_id: str
) -> Optional[dict[str, Any]]:
    """The ``sync_state`` frame to relay (known fields only), or
    ``None`` when the leader's numbers are unusable."""

    position = _number(message.get('position'))
    at = _number(message.get('at'))
    if position is None or position < 0 or at is None:
        return None
    track = clean_track(message.get('track'))
    if not (track.get('file') or track.get('track_id')):
        return None
    index = _number(message.get('index'))
    latency = _number(message.get('latency')) or 0.0
    frame: dict[str, Any] = {
        'type': 'sync_state',
        'group': group_id,
        'track': track,
        'index': int(index) if index is not None and index >= 0 else None,
        'position': position,
        'at': at,
        'playing': message.get('playing') is True,
        'latency': min(max(latency, 0.0), MAX_LATENCY),
    }
    if message.get('out') is True:
        # ``at`` is the instant the sound leaves the speaker, not the
        # instant the position was decoded.
        frame['out'] = True
    return frame


def _fill_ids(track: dict[str, Any], group_id: str) -> dict[str, Any]:
    # Library lookup (database): only when an id is missing, once per song.
    key = (group_id, track.get('file', ''), track.get('track_id', ''))
    found = _filled.get(key)
    if found is None:
        session = {'track': dict(track), 'queue': None}
        playback_service.with_both_ids([session])
        found = {
            k: session['track'][k]
            for k in ('file', 'track_id')
            if session['track'].get(k)
        }
        if len(_filled) >= _FILLED_MAX:
            _filled.clear()
        _filled[key] = found
    return {**track, **found}


async def _clock_ping(
    client_id: str, message: dict[str, Any], received: float
) -> None:
    """Answer with the four stamps of an NTP exchange: ``t0`` (the
    client's, echoed), ``t1`` (received) and ``t2`` (just before sending).
    ``server`` stays, equal to ``t1``, for the clients of one stamp."""

    t0 = _number(message.get('t0'))
    if t0 is None:
        return
    await state.connections.send(
        client_id,
        {
            'type': 'clock_pong',
            't0': t0,
            't1': received,
            't2': server_ms(),
            'server': received,
        },
    )


async def send_group(
    user_id: int,
    group: Optional[dict[str, Any]],
    handover: Optional[dict[str, Any]] = None,
) -> None:
    """Tell the user's sockets how their group stands (``null``: none).
    After a change of leader, *handover* ``{from, queue, state, reason}``
    goes along."""

    message: dict[str, Any] = {'type': 'playback_sync', 'group': group}
    if handover is not None:
        message['handover'] = handover
    await state.connections.send_user(user_id, message)


async def publish(user_id: int, outcome: Outcome) -> None:
    """Send the frame for *outcome* when the group changed, and keep the
    new leader's queue for the next takeover if none is kept."""

    if outcome.retry_in is not None:
        _look_again(user_id, outcome.retry_in)
    if not outcome.changed:
        return
    await send_group(user_id, outcome.group, outcome.handover)
    if outcome.group is not None:
        # A device added meanwhile has heard no state: say where the
        # leader is (its clock stamp keeps the position right).
        known = state.sync_groups.last_state(user_id, outcome.group['id'])
        if known is not None:
            await state.connections.send_user(user_id, known)
        age = state.sync_groups.queue_age(user_id, outcome.group['id'])
        if age == float('inf'):
            await refresh_queue(user_id, outcome.group)


_later: dict[int, asyncio.TimerHandle] = {}
_tasks: set[asyncio.Task[None]] = set()


def _look_again(user_id: int, delay: float) -> None:
    """Check the user's group once more when a leader's grace period is
    over: nothing else need touch the server by then."""

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    previous = _later.pop(user_id, None)
    if previous is not None:
        previous.cancel()

    def run() -> None:
        _later.pop(user_id, None)
        task = loop.create_task(check_user(user_id))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)

    _later[user_id] = loop.call_later(delay + 0.1, run)


async def after_report(user_id: int, key: str, report_state: str) -> None:
    """A player of the user reported: a ``stopped`` starts the grace
    period of a leader (a follower's changes nothing), then the group is
    checked."""

    state.sync_groups.note_report(user_id, key, report_state)
    if report_state == 'stopped':
        state.sync_groups.note_stopped(user_id, key)
    if report_state == 'playing':
        await publish(
            user_id,
            state.sync_groups.auto_join(user_id, key, state.now_playing),
        )
        return
    await check_user(user_id)


async def send_presence(user_id: int) -> None:
    """Tell the user's sockets which devices are present (``{type:
    'presence', devices: [{id, player, auto_sync, label, volume?}]}``)."""

    await state.connections.send_user(
        user_id,
        {
            'type': 'presence',
            'devices': state.sync_groups.presence.devices(user_id),
        },
    )


async def _presence(
    client_id: str, user_id: int, message: dict[str, Any]
) -> None:
    """A socket announces itself: ``{auto_sync, browser?, name?,
    volume?}`` (*name*: what the user called this web player, *volume*:
    its own level, 0 to 1)."""

    browser = message.get('browser')
    if not state.connections.device_of(client_id):
        state.connections.set_name(
            client_id, device_names.clean_name(message.get('name'))
        )
    changed, outcome = state.sync_groups.announce(
        user_id,
        client_id,
        state.connections.device_of(client_id),
        message.get('auto_sync') is not False,
        browser if isinstance(browser, str) else '',
        state.now_playing,
        state.connections.label_of(client_id),
        clean_volume(message.get('volume')),
    )
    await publish(user_id, outcome)
    if changed:
        await send_presence(user_id)


async def socket_closed(client_id: str, user_id: int) -> None:
    """A socket closed: its device is no longer present. Never raises."""

    try:
        if user_id and state.sync_groups.presence.drop(user_id, client_id):
            await send_presence(user_id)
            await check_user(user_id)
    except Exception:
        logger.opt(exception=True).debug('Presence cleanup failed')


async def check_user(user_id: int) -> None:
    """Hand a user's group over (or end it) if its leader is gone, and
    say so at once."""

    await publish(user_id, state.sync_groups.check(user_id, state.now_playing))


async def refresh_queue(user_id: int, group: dict[str, Any]) -> None:
    """Keep the leader's queue (ids completed, off the hot path)."""

    session = state.now_playing.session(user_id, group['leader']['id'])
    queue = session.get('queue') if session else None
    if queue:
        queue = await asyncio.to_thread(
            playback_service.queue_with_both_ids, queue
        )
    if session is not None:
        state.sync_groups.set_queue(user_id, group['id'], queue or None)


async def refresh_leader(user_id: int) -> None:
    """Read the leader's queue again just before the leader changes by
    the user's will, so the new leader carries on from the real one."""

    outcome = state.sync_groups.check(user_id, state.now_playing)
    await publish(user_id, outcome)
    if outcome.group is not None:
        await refresh_queue(user_id, outcome.group)


async def _sync_state(
    client_id: str, user_id: int, message: dict[str, Any]
) -> None:
    """Relay the leader's state; any other socket's is ignored."""

    outcome = state.sync_groups.check(user_id, state.now_playing)
    await publish(user_id, outcome)
    group = outcome.group
    if group is None or message.get('group') != group['id']:
        return
    if client_id != group['leader']['player']:
        return
    frame = clean_sync_state(message, group['id'])
    if frame is None:
        return
    track = frame['track']
    if not (track.get('file') and track.get('track_id')):
        frame['track'] = await asyncio.to_thread(_fill_ids, track, group['id'])
    state.sync_groups.note_state(user_id, group['id'], frame)
    await state.connections.send_user(user_id, frame)
    age = state.sync_groups.queue_age(user_id, group['id'])
    if age is not None and age > QUEUE_REFRESH:
        await refresh_queue(user_id, group)


async def handle_message(client_id: str, user_id: int, text: Any) -> None:
    """Act on one text message a socket sent. Never raises."""

    received = server_ms()
    try:
        if not isinstance(text, str) or len(text.encode()) > MAX_MESSAGE:
            return
        message = json.loads(text)
        if not isinstance(message, dict):
            return
        kind = message.get('type')
        if kind == 'clock_ping':
            await _clock_ping(client_id, message, received)
        elif kind == 'presence' and user_id:
            await _presence(client_id, user_id, message)
        elif kind == 'sync_state' and user_id:
            await _sync_state(client_id, user_id, message)
    except Exception:
        logger.opt(exception=True).debug('Ignored a bad socket message')
