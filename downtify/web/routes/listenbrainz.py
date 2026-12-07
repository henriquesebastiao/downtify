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
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from downtify.integrations import listenbrainz
from downtify.services import state as app_state
from downtify.web import deps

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
