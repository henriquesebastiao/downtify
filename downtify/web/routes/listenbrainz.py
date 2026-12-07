"""ListenBrainz: send your own plays to your ListenBrainz profile.

Every account sets its own (Settings > Apps > ListenBrainz); nobody
sees or changes anyone else's, admins included. The token is kept in
``<data>/listenbrainz.json`` (:mod:`downtify.integrations.listenbrainz`)
and never sent back, only its last four characters.

* ``GET /api/me/listenbrainz`` - ``{enabled, navidrome_sends, token_set,
  token_hint, server, default_server, user_name, refused, sending, sent,
  last_sent, last_error, pending}``.
* ``PUT /api/me/listenbrainz/token`` ``{token, server}`` - check the
  token with ListenBrainz, then save it (``''`` removes it and the
  waiting plays). 400 when ListenBrainz refuses it, 502 when it can't
  be asked.
* ``PATCH /api/me/listenbrainz`` ``{enabled, navidrome_sends}`` (either)
  - **Send my plays to ListenBrainz** and **Navidrome sends my plays
  already**.

Discovery watches (the newest Weekly Exploration, Weekly Jams or Daily
Jams ListenBrainz made for you, :mod:`downtify.monitor.discovery_rotation`):

* ``GET /api/me/listenbrainz/discovery`` - ``{user_name, playlists:
  [{kind, name, url, watch}], trash_on, admin, navidrome_on,
  last_run}``; ``watch`` is ``null`` or ``{id, name, enabled, mode,
  weeks, out, kept, trashed}``. A watch is added like any other
  (``POST /api/monitor/playlists`` with the ``url``).
* ``PATCH /api/me/listenbrainz/discovery/{id}`` ``{mode, weeks}`` -
  what happens to songs that left the playlist: ``keep``,
  ``unless_kept`` or ``unless_played``, after ``weeks`` (1-52).
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from loguru import logger

from downtify.integrations import listenbrainz, navidrome
from downtify.library.trash import TrashError
from downtify.metadata import listenbrainz_playlists as lb_playlists
from downtify.monitor import discovery_rotation as rotation
from downtify.monitor.core import is_discovery_watch
from downtify.services import discovery_cleanup
from downtify.services import state as app_state
from downtify.web import deps
from downtify.web.routes import trash as trash_routes

router = APIRouter()


def _store_and_user(
    request: Request,
) -> tuple[listenbrainz.ListenBrainz, int]:
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    store = app_state.state.listenbrainz
    if store is None:
        raise HTTPException(
            status_code=503, detail='ListenBrainz is not ready yet'
        )
    return store, user_id


@router.get('/api/me/listenbrainz')
async def listenbrainz_status(request: Request) -> dict[str, Any]:
    store, user_id = _store_and_user(request)
    return store.status(user_id)


@router.put('/api/me/listenbrainz/token')
async def listenbrainz_set_token(request: Request) -> dict[str, Any]:
    store, user_id = _store_and_user(request)
    payload = await deps.json_object(request)
    raw = payload.get('token', '')
    raw_server = payload.get('server', '')
    if not isinstance(raw, str) or not isinstance(raw_server, str):
        raise HTTPException(status_code=400, detail='token must be text')
    server = listenbrainz.clean_server(raw_server)
    if (
        raw_server.strip()
        and not server
        and (raw_server.strip().rstrip('/') != listenbrainz.DEFAULT_SERVER)
    ):
        raise HTTPException(
            status_code=400,
            detail='The server address must start with http:// or https://',
        )
    if not raw.strip():
        await asyncio.to_thread(store.set_token, user_id, '')
        return store.status(user_id)
    token = listenbrainz.clean_token(raw)
    if not token:
        raise HTTPException(
            status_code=400, detail='That does not look like a user token'
        )
    try:
        user_name = await asyncio.to_thread(
            listenbrainz.check_token, token, server
        )
    except listenbrainz.InvalidToken as exc:
        raise HTTPException(
            status_code=400, detail='ListenBrainz refused the token'
        ) from exc
    except listenbrainz.ListenBrainzError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    await asyncio.to_thread(store.set_token, user_id, token, user_name, server)
    return store.status(user_id)


@router.patch('/api/me/listenbrainz')
async def listenbrainz_switches(request: Request) -> dict[str, Any]:
    store, user_id = _store_and_user(request)
    payload = await deps.json_object(request)
    values: dict[str, bool] = {}
    for name in ('enabled', 'navidrome_sends'):
        if name in payload:
            if not isinstance(payload[name], bool):
                raise HTTPException(
                    status_code=400, detail=f'{name} must be true or false'
                )
            values[name] = payload[name]
    await asyncio.to_thread(store.set_switches, user_id, **values)
    return store.status(user_id)


# ── Discovery watches ───────────────────────────────────────────────────

#: How often a discovery watch is checked (a new playlist comes weekly,
#: Daily Jams daily).
DISCOVERY_INTERVAL_MINUTES = 720


def _watch_row(watch: Any) -> dict[str, Any]:
    db = app_state.state.monitor_db
    options = db.discovery.options(watch.id)
    summary = db.discovery.summary(watch.id)
    return {
        'id': watch.id,
        'name': watch.name,
        'enabled': bool(watch.enabled),
        'mode': options['mode'],
        'weeks': options['weeks'],
        'out': summary[rotation.STATE_OUT],
        'kept': summary[rotation.STATE_KEPT],
        'trashed': summary[rotation.STATE_TRASHED],
    }


def _discovery(user_id: int) -> dict[str, Any]:
    store = app_state.state.listenbrainz
    user_name = store.status(user_id)['user_name'] if store else ''
    db = app_state.state.monitor_db
    mine: dict[str, Any] = {}
    if db is not None:
        for watch in db.list_playlists(user_id):
            if not is_discovery_watch(watch):
                continue
            kind, who = lb_playlists.split_key(watch.spotify_id)
            if not user_name or who.lower() == user_name.lower():
                mine.setdefault(kind, watch)
    playlists = []
    for kind, name in lb_playlists.KINDS.items():
        watch = mine.get(kind)
        playlists.append({
            'kind': kind,
            'name': name,
            'url': (
                lb_playlists.recommendation_url(user_name, kind)
                if user_name
                else ''
            ),
            'watch': _watch_row(watch) if watch is not None else None,
        })
    return {
        'user_name': user_name,
        'playlists': playlists,
        'interval_minutes': DISCOVERY_INTERVAL_MINUTES,
        'trash_on': discovery_cleanup.trash_ready(),
        'admin': discovery_cleanup.is_admin(user_id),
        'navidrome_on': navidrome.listening_client(
            app_state.state.settings or {}
        )
        is not None,
        'last_run': discovery_cleanup.last_run(),
    }


@router.get('/api/me/listenbrainz/discovery')
async def discovery_status(request: Request) -> dict[str, Any]:
    _store, user_id = _store_and_user(request)
    return await asyncio.to_thread(_discovery, user_id)


@router.patch('/api/me/listenbrainz/discovery/{watch_id}')
async def discovery_options(watch_id: int, request: Request) -> dict[str, Any]:
    _store, user_id = _store_and_user(request)
    db = app_state.state.monitor_db
    if db is None:
        raise HTTPException(status_code=503, detail='Not ready yet')
    watch = await asyncio.to_thread(db.get_playlist, watch_id)
    if (
        watch is None
        or watch.user_id != user_id
        or not is_discovery_watch(watch)
    ):
        raise HTTPException(status_code=404, detail='No such discovery watch')
    payload = await deps.json_object(request)
    mode = payload.get('mode')
    weeks = payload.get('weeks')
    if mode is not None and not rotation.clean_mode(mode):
        raise HTTPException(
            status_code=400,
            detail='mode must be keep, unless_kept or unless_played',
        )
    if weeks is not None and rotation.clean_weeks(weeks) is None:
        raise HTTPException(
            status_code=400, detail='weeks must be a number from 1 to 52'
        )
    await asyncio.to_thread(
        db.discovery.set_options, watch.id, mode=mode, weeks=weeks
    )
    # Songs already past the new number of weeks are looked at now.
    app_state.spawn_task(
        discovery_cleanup.run_once(trash_files), name='discovery-cleanup-now'
    )
    return await asyncio.to_thread(_discovery, user_id)


def _trash_now(files: list[str], user_id: int) -> list[str]:
    trash = app_state.state.library_trash
    if trash is None:
        return []
    tracks = trash_routes._selection(trash_routes.Selection(files=files))
    preview = trash.preview(user_id, tracks)
    trash.confirm(user_id, preview['confirmation'])
    return list(files)


async def trash_files(files: list[str], user_id: int) -> list[str]:
    """Move *files* to the music trash for *user_id* (an admin): all of
    them in one go, else one by one so a song playing right now (or
    any other refusal) holds back only itself. The files moved."""

    moved: list[str] = []
    try:
        moved = await asyncio.to_thread(_trash_now, files, user_id)
    except (TrashError, OSError):
        for file in files:
            try:
                moved += await asyncio.to_thread(_trash_now, [file], user_id)
            except (TrashError, OSError) as exc:
                logger.info(
                    'Discovery cleanup: {} stays for now ({})', file, exc
                )
    if moved:
        await trash_routes.publish_changes()
        trash_routes.wake_worker()
    return moved


async def run_cleanup_loop() -> None:
    await discovery_cleanup.run_loop(trash_files)
