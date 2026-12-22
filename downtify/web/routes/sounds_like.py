"""Sounds like this: a mix of the library's songs closest to one of them.

* ``GET /api/library/sounds-like/status`` - ``{ready}``: whether AudioMuse-AI
  is set up (Settings > Apps), so the web app knows to offer it.
* ``GET /api/library/sounds-like?file=&limit=`` - ``{seed, tracks,
  missing}``: rows of ``GET /tracks``, closest first.

Both only show what the account may browse. The connection test is ``POST
/api/audiomuse/test`` (see :mod:`downtify.web.routes.settings`).
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from downtify.integrations import audiomuse
from downtify.library import sounds_like
from downtify.services import access
from downtify.services.state import state

router = APIRouter(prefix='/api/library/sounds-like')

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

#: What went wrong, for an app without its own words for the code.
MESSAGES = {
    'not_set_up': 'AudioMuse-AI is not set up',
    'not_analysed': 'AudioMuse-AI has not analysed this song yet',
    'not_ready': 'AudioMuse-AI has not finished its first analysis yet',
    'setup_required': 'AudioMuse-AI has not been set up yet',
    'bad_token': 'AudioMuse-AI refused the API token',
    'timeout': 'AudioMuse-AI did not answer in time',
    'unreachable': 'AudioMuse-AI could not be reached',
}


def _error(status: int, code: str) -> HTTPException:
    message = MESSAGES.get(code, 'AudioMuse-AI could not answer')
    return HTTPException(
        status_code=status, detail={'code': code, 'message': message}
    )


def _settings() -> dict[str, Any]:
    return audiomuse.normalize_settings(state.settings.get('audiomuse'))


@router.get('/status')
async def sounds_like_status() -> dict[str, bool]:
    return {'ready': audiomuse.ready(_settings())}


@router.get('')
async def sounds_like_mix(
    request: Request,
    file: str = Query(..., min_length=1),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> dict[str, Any]:
    cfg = _settings()
    if not audiomuse.ready(cfg):
        raise _error(409, 'not_set_up')
    return await asyncio.to_thread(_mix, request, cfg, file, limit)


def _mix(
    request: Request, cfg: dict[str, Any], file: str, limit: int
) -> dict[str, Any]:
    entries = access.entries_for_request(request)
    wanted = file.replace('\\', '/')
    seed = next(
        (
            entry
            for entry in entries
            if str(entry.get('file') or '').replace('\\', '/') == wanted
        ),
        None,
    )
    if seed is None:
        raise HTTPException(status_code=404, detail='Track not found')
    title = str(seed.get('title') or '').strip()
    artists = sounds_like.seed_artists(seed)
    if not title or not artists:
        raise _error(404, 'not_analysed')
    try:
        # A few more than asked for: some may be hidden, or gone since.
        songs = audiomuse.similar_songs(
            cfg, title, artists, limit + max(10, limit // 2)
        )
    except audiomuse.AudioMuseError as exc:
        raise _error(404 if exc.code == 'not_analysed' else 502, exc.code)
    tracks, missing = sounds_like.matching_files(entries, seed, songs, limit)
    return {'seed': seed, 'tracks': tracks, 'missing': missing}
