"""Liked songs: who sees whose likes, and the liked-songs playlist."""

from __future__ import annotations

import asyncio
from typing import (
    Optional,
)

from fastapi import (
    HTTPException,
    Request,
)
from loguru import logger

from downtify.playlists.likes import (
    LikedTracks,
    sync_liked_playlist,
)
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.web import deps


def require_likes() -> LikedTracks:
    if state.likes is None:
        raise HTTPException(status_code=500, detail='Likes not ready')
    return state.likes


def admin_like_scope() -> set[int]:
    """Whose likes the shared playlist file holds: every admin's, plus
    pre-feature rows (``user_id`` ``0``, made when likes belonged to
    whoever ran the single-user server)."""

    ids = {0}
    try:
        users = state.auth.users if state.auth is not None else None
        for user in users.list() if users is not None else []:
            if user.get('role') == 'admin':
                ids.add(int(user['id']))
    except Exception:
        logger.opt(exception=True).debug('Could not resolve the admin set')
    return ids


def _sync_liked_playlist() -> None:
    """Rewrite (or remove) the liked songs playlist to match the likes."""

    if state.likes is None or state.downloader is None:
        return
    ctx = app_state.library_context()
    try:
        sync_liked_playlist(
            state.likes,
            ctx.download_dir,
            ctx.slskd_dir,
            ctx.extra_dirs,
            user_ids=admin_like_scope(),
        )
    except Exception:
        logger.exception('Liked songs playlist sync failed')


def announce_likes() -> None:
    """Tell open pages the likes changed, from any thread."""

    loop = state.loop
    if loop is None or state.likes is None:
        return
    asyncio.run_coroutine_threadsafe(
        state.connections.broadcast({
            'type': 'likes',
            'count': state.likes.count(),
        }),
        loop,
    )


def clear_likes(user_id: Optional[int] = None) -> int:
    likes = require_likes()
    cleared = likes.clear(user_id)
    _sync_liked_playlist()
    announce_likes()
    return cleared


def likes_scope(request: Request) -> Optional[int]:
    """Whose likes *request* sees: ``None`` (everyone's) for an admin."""

    return (
        None
        if deps.request_is_admin(request)
        else deps.request_user_id(request)
    )
