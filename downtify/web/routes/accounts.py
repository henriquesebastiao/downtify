"""HTTP routes for accounts: your own, everyone's (admins), and activity.

* ``/api/me...`` - the signed-in user: who they are, their username,
  password, preferences (Settings > General) and signing out everywhere.
* ``/api/users...`` - admins manage every account.
* ``/api/activity...`` - admins read the activity log and see what is
  playing; every player reports what it plays to
  ``POST /api/activity/playback``.
* ``/api/playback...`` - a user's own players, so one device can
  continue where another is ("Continue here"), and drive one of them
  from another (``POST /api/playback/command``; every report also
  reaches the user's sockets as ``playback_state``) and play in sync
  (``/api/playback/sync``: a group of those players, one leading; the
  clock and the leader's state travel over ``WS /api/ws``, see
  :mod:`downtify.services.playback_sync`).

Who may call what is in :data:`downtify.auth.core.RULES`; the routes here
only check *whose* data it is. Stores: :mod:`downtify.auth.users`,
:mod:`downtify.auth.activity`.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Collection
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response
from loguru import logger

from downtify.auth import browsers
from downtify.auth.activity import (
    KINDS,
    clean_queue,
    clean_track,
    clean_volume,
    describe_user_agent,
    track_label,
)
from downtify.auth.core import (
    SESSION_COOKIE,
    AuthStore,
    Principal,
    session_cookie,
)
from downtify.auth.users import ROLE_USER, UserError, UserStore
from downtify.monitor.core import delete_user_watches
from downtify.player.sync import (
    LeaderStillThere,
    NoOutput,
    SyncError,
    UnknownPlayer,
)
from downtify.services import access, playback_sync, quota
from downtify.services import activity as activity_service
from downtify.services import playback as playback_service
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.web import deps

router = APIRouter()


def _store() -> AuthStore:
    if app_state.state.auth is None:
        raise HTTPException(status_code=500, detail='Sign-in is not ready')
    return app_state.state.auth


def _users() -> UserStore:
    return _store().users


def _accounts_on() -> None:
    """409 when accounts are turned off (``DOWNTIFY_DISABLE_AUTH``):
    there is one user and no password to manage."""

    if _store().auth_disabled:
        raise HTTPException(
            status_code=409,
            detail='Accounts are turned off (DOWNTIFY_DISABLE_AUTH)',
        )


def _me(request: Request) -> Principal:
    principal = deps.principal_of(request)
    if principal is None or not principal.user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    return principal


async def _json(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _bad(exc: UserError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


async def _sign_out_user(
    user_id: int, keep_session: str = '', keep_devices: Collection[str] = ()
) -> None:
    """Unpair *user_id*'s devices but *keep_devices* and end their
    sessions but *keep_session*, closing their sockets (what stays
    signed in connects again)."""

    devices = await asyncio.to_thread(
        _store().revoke_user, user_id, keep_session, keep_devices
    )
    for device_id in devices:
        await app_state.state.connections.close_device(device_id)
    await app_state.state.connections.close_user(user_id)


# ── You ─────────────────────────────────────────────────────────────────


@router.get('/api/me')
def get_me(request: Request) -> dict[str, Any]:
    """``{user, preferences, playlist_sharing}`` for whoever is signed
    in (a browser or a paired app); ``playlist_sharing`` is whether the
    admin lets users share playlists."""

    me = _me(request)
    user = _users().get(me.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail='Sign in required')
    return {
        'user': user,
        'preferences': _users().preferences(me.user_id),
        'playlist_sharing': access.sharing_enabled(),
    }


@router.patch('/api/me')
async def update_me(request: Request) -> dict[str, Any]:
    """Change your own username: ``{username}``."""

    _accounts_on()
    me = _me(request)
    payload = await _json(request)
    try:
        user = await asyncio.to_thread(
            _users().update, me.user_id, username=payload.get('username')
        )
    except UserError as exc:
        raise _bad(exc) from exc
    if user['username'] != me.username:
        await activity_service.log_activity(
            request,
            'user_updated',
            user['username'],
            {'from': me.username, 'to': user['username']},
        )
    return {'user': user}


@router.put('/api/me/password')
async def change_my_password(request: Request) -> dict[str, Any]:
    """Change your password: ``{current_password, new_password}``. Every
    other browser and app of yours stays signed in; use
    ``POST /api/me/sign-out-everywhere`` for that."""

    _accounts_on()
    me = _me(request)
    ip = activity_service.request_ip(request)
    limiter = app_state.state.login_limiter
    wait = limiter.retry_after(ip)
    if wait:
        raise HTTPException(
            status_code=429,
            detail='Too many attempts. Try again later.',
            headers={'Retry-After': str(wait)},
        )
    payload = await _json(request)
    current = str(payload.get('current_password') or '')
    if not await asyncio.to_thread(
        _users().check_password, me.user_id, current
    ):
        limiter.fail(ip)
        raise HTTPException(
            status_code=403, detail='The current password is wrong'
        )
    try:
        await asyncio.to_thread(
            _users().set_password,
            me.user_id,
            payload.get('new_password'),
        )
    except UserError as exc:
        raise _bad(exc) from exc
    await activity_service.log_activity(
        request, 'password_changed', me.username
    )
    user = await asyncio.to_thread(_users().get, me.user_id)
    return {'user': user}


@router.get('/api/me/preferences')
def get_my_preferences(request: Request) -> dict[str, Any]:
    return _users().preferences(_me(request).user_id)


@router.put('/api/me/preferences')
async def set_my_preferences(request: Request) -> dict[str, Any]:
    """Merge ``{theme, locale, show_lyrics, search_albums,
    show_public_playlists}`` (any of them)
    into your preferences; the result. Yours only - nobody else's
    Downtify changes."""

    me = _me(request)
    payload = await _json(request)
    return await asyncio.to_thread(
        _users().set_preferences, me.user_id, payload
    )


@router.get('/api/me/sessions')
def list_my_sessions(request: Request) -> list[dict[str, Any]]:
    """The browsers you're signed in to, last used first: ``{id, name,
    current, created_at, last_seen_at, last_ip, keep_signed_in}``."""

    _accounts_on()
    me = _me(request)
    sessions = browsers.listing(
        _store(), me.user_id, session_cookie(request.scope)
    )
    for session in sessions:
        session['name'] = describe_user_agent(session.pop('user_agent'))
    return sessions


@router.patch('/api/me/sessions/{session_id}')
async def update_my_session(
    session_id: str, request: Request
) -> dict[str, Any]:
    """Keep one of your browsers signed in until it's signed out, or not:
    ``{keep_signed_in}``."""

    _accounts_on()
    me = _me(request)
    keep = (await _json(request)).get('keep_signed_in')
    if not isinstance(keep, bool):
        raise HTTPException(
            status_code=400, detail='keep_signed_in must be true or false'
        )
    if not await asyncio.to_thread(
        browsers.keep, _store(), me.user_id, session_id, keep
    ):
        raise HTTPException(status_code=404, detail='Browser not found')
    return {'id': session_id, 'keep_signed_in': keep}


@router.delete('/api/me/sessions/{session_id}')
async def end_my_session(session_id: str, request: Request) -> dict[str, Any]:
    """Sign one of your browsers out."""

    _accounts_on()
    me = _me(request)
    if not await asyncio.to_thread(
        browsers.end, _store(), me.user_id, session_id
    ):
        raise HTTPException(status_code=404, detail='Browser not found')
    # Sockets don't know their session: close them all, and the ones
    # still signed in connect again.
    await app_state.state.connections.close_user(me.user_id)
    return {'id': session_id, 'signed_out': True}


@router.post('/api/me/sign-out-everywhere')
async def sign_out_everywhere(
    request: Request, response: Response
) -> dict[str, Any]:
    """Unpair every app of yours and sign out every browser of yours,
    this one included. ``{keep_this_browser, keep_devices}`` (both
    optional) leaves out this browser and the apps with those ids."""

    _accounts_on()
    me = _me(request)
    payload = await _json(request)
    keep = (
        session_cookie(request.scope)
        if payload.get('keep_this_browser') is True
        else ''
    )
    devices = payload.get('keep_devices')
    await _sign_out_user(
        me.user_id,
        keep,
        [str(d) for d in devices] if isinstance(devices, list) else (),
    )
    app_state.state.now_playing.forget_user(me.user_id)
    if not keep:
        response.delete_cookie(SESSION_COOKIE, path='/')
    logger.info('User {} signed out everywhere', me.username)
    return {'revoked': True}


# ── Everyone (admins) ───────────────────────────────────────────────────


def _with_devices(users: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*users* with how many apps each paired and, once they have one,
    the folder their downloads go into (``folder``, issue #695)."""

    counts: dict[int, int] = {}
    for device in _store().list_devices():
        uid = int(device['user_id'])
        counts[uid] = counts.get(uid, 0) + 1
    folders = user_folder_service.folders()
    return [
        {
            **u,
            'devices': counts.get(u['id'], 0),
            **({'folder': folders[u['id']]} if u['id'] in folders else {}),
        }
        for u in users
    ]


@router.get('/api/users')
def list_users() -> list[dict[str, Any]]:
    """Every account, with how many apps each has paired."""

    _accounts_on()
    return _with_devices(_users().list())


@router.post('/api/users')
async def create_user(request: Request) -> dict[str, Any]:
    """Add an account: ``{username, password, role}`` (``admin`` or
    ``user``, default ``user``)."""

    _accounts_on()
    payload = await _json(request)
    try:
        user = await asyncio.to_thread(
            _users().create,
            payload.get('username'),
            payload.get('password'),
            str(payload.get('role') or ROLE_USER),
        )
    except UserError as exc:
        raise _bad(exc) from exc
    await activity_service.log_activity(
        request, 'user_created', user['username'], {'role': user['role']}
    )
    logger.info('Created user {} ({})', user['username'], user['role'])
    return user


@router.patch('/api/users/{user_id}')
async def update_user(user_id: int, request: Request) -> dict[str, Any]:
    """Change an account: any of ``{username, role, password}``. A new
    password signs that user out of every browser (but this one, when
    it's your own) - their paired apps stay paired."""

    _accounts_on()
    me = _me(request)
    payload = await _json(request)
    before = await asyncio.to_thread(_users().get, user_id)
    if before is None:
        raise HTTPException(status_code=404, detail='User not found')
    try:
        user = await asyncio.to_thread(
            _users().update,
            user_id,
            username=payload.get('username'),
            role=payload.get('role'),
        )
        if payload.get('password'):
            await asyncio.to_thread(
                _users().set_password, user_id, payload.get('password')
            )
            keep = (
                session_cookie(request.scope) if user_id == me.user_id else ''
            )
            await asyncio.to_thread(_store().end_user_sessions, user_id, keep)
            await activity_service.log_activity(
                request, 'password_changed', user['username']
            )
    except UserError as exc:
        raise _bad(exc) from exc
    changes = {
        key: {'from': before[key], 'to': user[key]}
        for key in ('username', 'role')
        if before[key] != user[key]
    }
    if changes:
        await activity_service.log_activity(
            request, 'user_updated', user['username'], changes
        )
    found = await asyncio.to_thread(_users().get, user_id)
    return found or user


@router.delete('/api/users/{user_id}')
async def delete_user(user_id: int, request: Request) -> dict[str, Any]:
    """Delete an account: its apps are unpaired and its browsers signed
    out. Not your own, and not the last admin."""

    _accounts_on()
    me = _me(request)
    if user_id == me.user_id:
        raise HTTPException(
            status_code=400, detail='You cannot delete your own account'
        )
    try:
        user = await asyncio.to_thread(_users().delete, user_id)
    except UserError as exc:
        status = 404 if 'not found' in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    await _sign_out_user(user_id)
    app_state.state.now_playing.forget_user(user_id)
    await asyncio.to_thread(_forget_user_library, user_id)
    await activity_service.log_activity(
        request, 'user_deleted', user['username']
    )
    logger.info('Deleted user {}', user['username'])
    return {'id': user_id, 'deleted': True}


@router.get('/api/users/stats')
async def user_library_stats(request: Request) -> dict[str, Any]:
    """Per-account usage for Settings → Users (admins): tracks and bytes
    owned, likes, playlists, downloads ordered and traffic both ways,
    plus the totals across everyone."""

    _me(request)
    return await asyncio.to_thread(_build_user_stats)


def _build_user_stats() -> dict[str, Any]:
    users = _users().list()
    live = quota.library_live_sizes()
    owners = app_state.state.track_owners
    owned: dict[int, set[str]] = {}
    if owners is not None:
        for user in users:
            try:
                owned[user['id']] = owners.owned_keys(user['id'])
            except Exception:
                owned[user['id']] = set()
    likes = (
        app_state.state.likes.count_by_user()
        if app_state.state.likes is not None
        else {}
    )
    playlists: dict[int, int] = {}
    catalog = app_state.state.playlist_catalog
    if catalog is not None:
        try:
            for uid in catalog.playlist_owner_map().values():
                playlists[int(uid)] = playlists.get(int(uid), 0) + 1
        except Exception:
            logger.opt(exception=True).debug(
                'Could not count catalog playlists per user'
            )
    manual = app_state.state.manual_playlist_owners
    if manual is not None:
        try:
            for uid in manual.owner_map().values():
                playlists[int(uid)] = playlists.get(int(uid), 0) + 1
        except Exception:
            logger.opt(exception=True).debug(
                'Could not count manual playlists per user'
            )
    traffic = (
        app_state.state.traffic.totals()
        if app_state.state.traffic is not None
        else {}
    )
    rows = []
    for user in users:
        uid = user['id']
        keys = owned.get(uid, set()) & live.keys()
        flow = traffic.get(uid, {})
        rows.append({
            'id': uid,
            'username': user['username'],
            'role': user['role'],
            'tracks': len(keys),
            'bytes': sum(live[key] for key in keys),
            'likes': likes.get(uid, 0),
            'playlists': playlists.get(uid, 0),
            'downloads': len(owned.get(uid, set())),
            'traffic_in': flow.get('in', 0),
            'traffic_out': flow.get('out', 0),
        })
    return {
        'users': rows,
        'totals': {
            'users': len(rows),
            'tracks': len(live),
            'bytes': sum(live.values()),
            'likes': sum(likes.values()),
            'playlists': sum(playlists.values()),
            'downloads': sum(len(keys) for keys in owned.values()),
            'traffic_in': sum(flow.get('in', 0) for flow in traffic.values()),
            'traffic_out': sum(
                flow.get('out', 0) for flow in traffic.values()
            ),
        },
    }


def _forget_user_library(user_id: int) -> None:
    """Release a deleted account's library: track ownership, likes,
    manual playlists, saved links, podcast shows, watches, listens, play
    history, traffic and Subsonic stars and queue. Files stay on disk (now admin-visible)."""

    try:
        if app_state.state.track_owners is not None:
            app_state.state.track_owners.remove_user(user_id)
        if app_state.state.storage_quotas is not None:
            app_state.state.storage_quotas.remove_user(user_id)
        if app_state.state.likes is not None:
            app_state.state.likes.remove_user(user_id)
        if app_state.state.manual_playlist_owners is not None:
            app_state.state.manual_playlist_owners.remove_user(user_id)
        if app_state.state.playlist_shares is not None:
            app_state.state.playlist_shares.remove_user(user_id)
        if app_state.state.saved_links is not None:
            app_state.state.saved_links.remove_user(user_id)
        if app_state.state.podcasts is not None:
            app_state.state.podcasts.remove_user(user_id)
        if app_state.state.discover is not None:
            app_state.state.discover.remove_user(user_id)
        if app_state.state.play_history is not None:
            app_state.state.play_history.remove_user(user_id)
        if app_state.state.listenbrainz is not None:
            app_state.state.listenbrainz.remove_user(user_id)
        if app_state.state.traffic is not None:
            app_state.state.traffic.remove_user(user_id)
        if app_state.state.subsonic is not None:
            app_state.state.subsonic.remove_user(user_id)
        if app_state.state.monitor_db is not None:
            delete_user_watches(app_state.state.monitor_db, user_id)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not release the library of deleted user {}', user_id
        )


# ── Activity ────────────────────────────────────────────────────────────


@router.get('/api/activity')
def get_activity(
    limit: int = Query(100, ge=1, le=200),
    before: int = Query(0, ge=0),
    user_id: int = Query(0, ge=0),
    kind: str = Query(''),
) -> dict[str, Any]:
    """The activity log, newest first: ``{entries, next}``. ``kind`` is
    one kind or several, comma-separated; ``next`` goes in ``before``
    for the next page (``0``: there is none)."""

    log = app_state.state.activity
    if log is None:
        raise HTTPException(status_code=503, detail='Starting up')
    kinds = [k for k in kind.split(',') if k in KINDS] if kind else None
    return log.entries(
        limit=limit, before=before, user_id=user_id, kinds=kinds
    )


@router.get('/api/activity/now')
def now_playing() -> list[dict[str, Any]]:
    """What every browser and app is playing now (heard from in the last
    90 seconds), playing ones first."""

    return app_state.state.now_playing.active()


@router.post('/api/activity/playback')
async def report_playback(request: Request) -> dict[str, Any]:
    """A player says what it's playing: ``{player, state, track,
    position}`` - ``player`` any id stable for this player (a browser
    tab, an app install), ``state`` ``playing``, ``paused`` or
    ``stopped``, ``track`` ``{title, artist, album, file | track_id,
    duration, cover}``. Send it when a song starts, on pause/resume and
    stop, and about every 30 s while playing. ``queue`` (optional)
    ``{items: [track, ...], index}`` is the player's queue and which of
    its songs plays; a report without it keeps the last one sent, so
    send it when the queue or the song changes, not with every
    heartbeat. ``device_name`` (optional, text, 40 characters at most) is
    the name the user gave this web player: it is the player's ``client``
    in the sessions, in place of the browser or the host name the network
    gives (a paired app keeps its own name). ``volume`` (optional, a
    number from 0 to 1) is the player's own volume; it shows in the
    sessions, and a report without it keeps the last one."""

    me = _me(request)
    payload = await _json(request)
    state = str(payload.get('state') or 'playing')
    if state not in {'playing', 'paused', 'stopped'}:
        raise HTTPException(status_code=400, detail='Unknown state')
    track = clean_track(payload.get('track'))
    if state != 'stopped' and not (track.get('file') or track.get('track_id')):
        raise HTTPException(status_code=400, detail='track is required')
    try:
        position = float(payload.get('position') or 0)
    except (TypeError, ValueError):
        position = 0.0
    client = await asyncio.to_thread(
        activity_service.client_label, request, me, payload.get('device_name')
    )
    player = str(payload.get('player') or me.device_id or 'web')
    key = _player_key(me, player)
    started = app_state.state.now_playing.report(
        user_id=me.user_id,
        username=me.username,
        player=key,
        client=client,
        state=state,
        track=track,
        position=position,
        ip=activity_service.request_ip(request),
        queue=clean_queue(payload.get('queue')),
        volume=clean_volume(payload.get('volume')),
    )
    if started:
        await activity_service.log_activity(
            request, 'playback', track_label(track), {'track': track}
        )
    await _broadcast_playback_state(me.user_id, key)
    await playback_sync.after_report(me.user_id, key, state)
    return {'ok': True}


async def _broadcast_playback_state(user_id: int, key: str) -> None:
    """Tell the user's sockets how the player known as *key* stands: its
    session without ``queue`` and ``current``, or ``stopped``."""

    session = app_state.state.now_playing.session(user_id, key)
    if session is None:
        message: dict[str, Any] = {
            'type': 'playback_state',
            'id': key,
            'stopped': True,
        }
    else:
        session.pop('queue', None)
        message = {'type': 'playback_state', 'session': session}
    await app_state.state.connections.send_user(user_id, message)


# ── Your players ────────────────────────────────────────────────────────


def _player_key(me: Principal, player: str) -> str:
    """How :class:`NowPlaying` knows a player: its device and its id."""

    return f'{me.device_id}:{player[:64]}'


@router.get('/api/playback/sessions')
async def playback_sessions(
    request: Request, player: str = Query('')
) -> list[dict[str, Any]]:
    """The signed-in user's players heard from in the last 90 seconds,
    latest first: ``[{id, player, client, track, paused, position,
    queue, started_at, seconds_ago, current}]`` (plus ``volume``, 0 to 1,
    once the player has said what it is). ``position`` is where
    the song should be now; ``queue`` is ``{items, index}`` or ``null``.
    Songs carry both ``file`` and ``track_id`` when the library knows
    them. ``player`` is the caller's own player id, marked ``current``.
    Never anyone else's players."""

    me = _me(request)
    own = _player_key(me, player) if player else ''
    sessions = await asyncio.to_thread(
        playback_service.with_both_ids,
        app_state.state.now_playing.sessions(me.user_id),
    )
    for session in sessions:
        session['current'] = session['id'] == own
    return sessions


@router.post('/api/playback/transfer')
async def transfer_playback(request: Request) -> dict[str, Any]:
    """``{id}``: this device took over that player's song. The user's
    sockets get ``{type: 'playback_transferred', id, player, to}``
    (``to``: the device that took over), and the player whose id it is
    pauses. 404 for an id that isn't one of the user's players."""

    me = _me(request)
    payload = await _json(request)
    session_id = str(payload.get('id') or '')
    sessions = app_state.state.now_playing.sessions(me.user_id)
    source = next((s for s in sessions if s['id'] == session_id), None)
    if source is None:
        raise HTTPException(status_code=404, detail='No such player')
    client = await asyncio.to_thread(
        activity_service.client_label, request, me, payload.get('device_name')
    )
    await app_state.state.connections.send_user(
        me.user_id,
        {
            'type': 'playback_transferred',
            'id': source['id'],
            'player': source['player'],
            'to': client,
        },
    )
    return {'ok': True}


COMMANDS = ('play', 'pause', 'next', 'previous', 'seek', 'load', 'volume')


def _seconds(value: Any) -> float | None:
    """*value* as a number of seconds (``>= 0``), or ``None``."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return float(value)


def _level(value: Any) -> float | None:
    """*value* as a volume from 0 to 1, or ``None`` (not a number, or
    outside the range)."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or not 0 <= value <= 1:
        return None
    return float(value)


@router.post('/api/playback/command')
async def command_playback(request: Request) -> dict[str, Any]:
    """``{id, action, position?, queue?, level?}``: drive one of the
    user's own players. ``id`` is a session id of ``GET
    /api/playback/sessions`` (404 for any other; ``volume`` also takes
    the id of a connected device that plays nothing); ``action`` is
    ``play``, ``pause``, ``next``, ``previous``, ``seek`` (needs
    ``position``, seconds), ``load`` (needs ``queue`` ``{items, index}``,
    ``position`` defaults to 0) or ``volume`` (needs ``level``, 0 to 1:
    400 outside it). The user's sockets get ``{type: 'playback_command',
    id, player, action, from}`` plus ``position``, ``queue`` and
    ``level`` where they apply; the player whose id it is carries it
    out. ``from`` names the device that sent it."""

    me = _me(request)
    payload = await _json(request)
    action = str(payload.get('action') or '')
    if action not in COMMANDS:
        raise HTTPException(status_code=400, detail='Unknown action')
    position = _seconds(payload.get('position'))
    if action == 'seek' and position is None:
        raise HTTPException(
            status_code=400, detail='position is required (seconds)'
        )
    if (
        action == 'load'
        and payload.get('position') is not None
        and position is None
    ):
        raise HTTPException(status_code=400, detail='Bad position')
    queue = clean_queue(payload.get('queue')) if action == 'load' else None
    if action == 'load' and not (queue and queue['items']):
        raise HTTPException(status_code=400, detail='queue is required')
    level = _level(payload.get('level'))
    if action == 'volume' and level is None:
        raise HTTPException(
            status_code=400, detail='level is required (0 to 1)'
        )
    session_id = str(payload.get('id') or '')
    player = next(
        (
            s
            for s in app_state.state.now_playing.sessions(me.user_id)
            if s['id'] == session_id
        ),
        None,
    )
    if player is None and action == 'volume':
        # A device that plays nothing has no session, but has a volume.
        player = app_state.state.sync_groups.presence.get(
            me.user_id, session_id
        )
    if player is None:
        raise HTTPException(status_code=404, detail='No such player')
    message: dict[str, Any] = {
        'type': 'playback_command',
        'id': player['id'],
        'player': player['player'],
        'action': action,
        'from': await asyncio.to_thread(
            activity_service.client_label,
            request,
            me,
            payload.get('device_name'),
        ),
    }
    if action == 'seek':
        message['position'] = position
    if action == 'volume':
        message['level'] = level
    if queue is not None:
        message['position'] = position or 0.0
        message['queue'] = await asyncio.to_thread(
            playback_service.queue_with_both_ids, queue
        )
    await app_state.state.connections.send_user(me.user_id, message)
    return {'ok': True}


# -- Playing in sync ------------------------------------------------------


@router.get('/api/playback/sync')
async def get_playback_sync(request: Request) -> Optional[dict[str, Any]]:
    """The user's sync group ``{id, leader, members}`` (each ``{id,
    player}``, ``members`` including the leader) or ``null``."""

    me = _me(request)
    outcome = app_state.state.sync_groups.check(
        me.user_id, app_state.state.now_playing
    )
    await playback_sync.publish(me.user_id, outcome)
    return outcome.group


@router.post('/api/playback/sync')
async def start_playback_sync(request: Request) -> dict[str, Any]:
    """``{leader, members: [id, ...]}`` (session ids of ``GET
    /api/playback/sessions``): the user's players play in sync, the
    leader giving the tempo. Replaces any group. 404 for an id that isn't
    one of the user's players, 400 for fewer than two devices. Answers
    the group; the user's sockets get ``{type: 'playback_sync', group}``."""

    me = _me(request)
    payload = await _json(request)
    members = payload.get('members')
    ids = (
        [i for i in members if isinstance(i, str)]
        if isinstance(members, list)
        else []
    )
    try:
        group = app_state.state.sync_groups.create(
            me.user_id,
            str(payload.get('leader') or ''),
            ids,
            app_state.state.now_playing,
        )
    except UnknownPlayer as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SyncError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await playback_sync.send_group(me.user_id, group)
    await playback_sync.refresh_queue(me.user_id, group)
    return group


@router.post('/api/playback/sync/leave')
async def leave_playback_sync(request: Request) -> Optional[dict[str, Any]]:
    """``{id}``: that member leaves the group. The leader leaving hands
    the group over to the next member (the frame then carries
    ``handover``); the group ends below two members. Answers the group
    as it stands, or ``null`` when it ended; the user's sockets get
    ``{type: 'playback_sync', group, handover?}``."""

    me = _me(request)
    payload = await _json(request)
    outcome = app_state.state.sync_groups.leave(
        me.user_id,
        str(payload.get('id') or ''),
        app_state.state.now_playing,
    )
    await playback_sync.send_group(me.user_id, outcome.group, outcome.handover)
    return outcome.group


@router.post('/api/playback/sync/lead')
async def lead_playback_sync(request: Request) -> Optional[dict[str, Any]]:
    """``{id, take?}``: a member asks to become the leader. Granted - 200,
    the group with that member leading, and a ``playback_sync`` frame
    with ``handover`` - only when the leader relayed nothing for 4 s
    while its last state said it was playing, or is no longer one of the
    user's players; 409 otherwise. With ``take: true`` it is granted at
    once, whatever the leader does (the device the user touches leads):
    the frame has a ``handover`` (``reason: 'take'``), and the old leader
    stays a member, now a follower. With
    ``claim: true`` it is granted - leader and the
    only member that sounds - only when the leader is a forgotten device
    (paused for over 10 minutes, or gone), 409 otherwise. 404 for an id
    outside the user's group."""

    me = _me(request)
    payload = await _json(request)
    if payload.get('claim') is True:
        ask = app_state.state.sync_groups.claim
    elif payload.get('take') is True:
        ask = app_state.state.sync_groups.take
    else:
        ask = app_state.state.sync_groups.lead
    if payload.get('claim') is True or payload.get('take') is True:
        await playback_sync.refresh_leader(me.user_id)
    try:
        outcome = ask(
            me.user_id,
            str(payload.get('id') or ''),
            app_state.state.now_playing,
        )
    except UnknownPlayer as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LeaderStillThere as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await playback_sync.publish(me.user_id, outcome)
    return outcome.group


@router.post('/api/playback/sync/output')
async def output_playback_sync(request: Request) -> Optional[dict[str, Any]]:
    """``{ids: [member id, ...] | "all"}``: only those members of the
    user's group sound, the others follow silently (shown, driven, muted).
    The leader always sounds: when it isn't listed the first listed
    member leads, and the frame carries a ``handover`` (``reason:
    'output'``, the queue read again from the old leader) so the music
    goes on there. 404 for an id outside the group (or no group), 400
    for an empty list. Answers the group; the user's sockets get ``{type:
    'playback_sync', group, handover?}``."""

    me = _me(request)
    payload = await _json(request)
    ids = payload.get('ids')
    if ids != 'all':
        ids = (
            [i for i in ids if isinstance(i, str)]
            if isinstance(ids, list)
            else []
        )
    await playback_sync.refresh_leader(me.user_id)
    try:
        outcome = app_state.state.sync_groups.set_output(
            me.user_id, ids, app_state.state.now_playing
        )
    except UnknownPlayer as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NoOutput as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await playback_sync.publish(me.user_id, outcome)
    return outcome.group


@router.delete('/api/playback/sync')
async def stop_playback_sync(request: Request) -> dict[str, Any]:
    """Ends the user's group; their sockets get ``{type:
    'playback_sync', group: null}``."""

    me = _me(request)
    app_state.state.sync_groups.end(me.user_id)
    await playback_sync.send_group(me.user_id, None)
    return {'ok': True}
