"""Opt-in recommendations and mixes for the signed-in account."""

import os
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, Response

from downtify.discovery.mixes import make_mixes
from downtify.services import access
from downtify.services.state import state
from downtify.web import deps

router = APIRouter()


@router.get('/api/mixes')
def mixes(request: Request, response: Response) -> list[dict]:
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    response.headers['Cache-Control'] = 'private, no-store'
    if os.getenv('DOWNTIFY_LOCAL_MIXES', '').strip().lower() not in {
        '1',
        'true',
        'yes',
        'on',
    }:
        return []
    history = state.play_history
    return make_mixes(
        access.entries_for_request(request),
        history.song_plays(user_id) if history is not None else {},
        datetime.now(timezone.utc).date(),
        user_id,
    )
