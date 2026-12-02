"""HTTP routes: likes.

* ``GET|PUT /api/likes`` and ``POST /api/likes/clear`` (the heart on a
  library track; while any song is liked they are also written out as a
  playlist)
"""

from __future__ import annotations

import asyncio
from typing import (
    Any,
)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from downtify.library.catalog import (
    resolve_library_file,
)
from downtify.library.metadata import read_audio_metadata
from downtify.playlists import m3u
from downtify.playlists.likes import (
    LIKED_PLAYLIST_NAME,
    content_key_for,
)
from downtify.services import activity as activity_service
from downtify.services import likes as like_service
from downtify.services import state as app_state
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.get('/api/likes')
def get_likes(request: Request) -> dict[str, Any]:
    """The liked files, newest like first, and the playlist's name.

    ``files`` are library paths, the same ones ``GET /tracks`` uses.
    A user sees their own hearts; an admin sees everyone's.
    """

    likes = like_service.require_likes()
    files = likes.paths(like_service.likes_scope(request))
    return {
        'files': files,
        'count': len(files),
        'playlist': m3u.sanitize_playlist_name(LIKED_PLAYLIST_NAME),
    }


@router.put('/api/likes')
async def set_like(request: Request) -> dict[str, Any]:
    """Like or unlike one library file: ``{file, liked}``.

    Idempotent — sending the state you want twice changes nothing — so a
    client can retry a tap that may not have arrived. Liking needs a file
    that is in the library; unliking accepts any path, so a heart on a
    file that has since vanished can still be cleared. The heart belongs
    to whoever tapped it.
    """

    payload = await deps.json_object(request)
    file = str(payload.get('file') or '').strip().replace('\\', '/')
    if not file:
        raise HTTPException(status_code=400, detail='file is required')
    liked = bool(payload.get('liked', True))
    result = await apply_like(
        file, liked, user_id=deps.request_user_id(request)
    )
    await activity_service.log_activity(
        request, 'like' if liked else 'unlike', file
    )
    return result


async def apply_like(
    file: str, liked: bool, user_id: int = 0
) -> dict[str, Any]:
    """Like or unlike a library path (``PUT /api/likes`` and, by track
    id, ``PUT /api/v1/likes``)."""

    likes = like_service.require_likes()

    if liked:
        full = resolve_library_file(file, app_state.library_context())
        if full is None:
            raise HTTPException(status_code=404, detail='File not found')
        meta = await asyncio.to_thread(read_audio_metadata, full)
        changed = await asyncio.to_thread(
            lambda: likes.like(
                file,
                content_key=content_key_for(full),
                title=str(meta.get('title') or full.stem),
                artist=str(meta.get('artist') or ''),
                duration=float(meta.get('duration') or 0.0),
                user_id=user_id,
            )
        )
    else:
        changed = await asyncio.to_thread(likes.unlike, file, user_id)

    if changed:
        await asyncio.to_thread(like_service._sync_liked_playlist)
        like_service.announce_likes()
    scope = None if user_id in like_service.admin_like_scope() else user_id
    return {'file': file, 'liked': liked, 'count': likes.count(scope)}


@router.post('/api/likes/clear')
async def clear_likes_endpoint(request: Request) -> dict[str, Any]:
    """Unlike everything of one's own (everything for an admin), which
    also takes the playlist away.

    Only the hearts and the playlist file go; no song is deleted.
    """

    cleared = await asyncio.to_thread(
        like_service.clear_likes, like_service.likes_scope(request)
    )
    return {'cleared': cleared, 'count': 0}
