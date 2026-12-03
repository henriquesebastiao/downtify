"""Recording what users do (the activity log) from a request."""

from __future__ import annotations

import asyncio
from typing import (
    Any,
    Optional,
)

from fastapi import (
    Request,
)
from loguru import logger

from downtify.auth.activity import describe_user_agent
from downtify.auth.core import (
    Principal,
    client_ip,
)
from downtify.services.state import state
from downtify.web import deps


def request_ip(request: Request) -> str:
    return client_ip(request.scope, deps.TRUSTED_PROXIES)


def client_label(request: Request, principal: Optional[Principal]) -> str:
    """What a request came from, for the activity log: a paired app's
    name, or ``Web (Firefox on Linux)``."""

    if principal is not None and principal.device_id and state.auth:
        device = state.auth.get_device(principal.device_id) or {}
        return str(device.get('name') or 'App')
    browser = describe_user_agent(request.headers.get('user-agent', ''))
    return f'Web ({browser})' if browser else 'Web'


def user_preferences(request: Request) -> dict[str, Any]:
    """The signed-in user's own preferences (Settings > General)."""

    if state.auth is None:
        return {}
    principal = deps.principal_of(request)
    if principal is None or not principal.user_id:
        return {}
    return state.auth.users.preferences(principal.user_id)


async def log_activity(
    request: Request,
    kind: str,
    summary: str = '',
    detail: Optional[dict[str, Any]] = None,
) -> None:
    """Add what *request*'s user did to the activity log. Never fails the
    request it's called from."""

    log = state.activity
    if log is None:
        return
    principal = deps.principal_of(request)
    try:
        label = await asyncio.to_thread(client_label, request, principal)
        await asyncio.to_thread(
            log.record,
            kind,
            user_id=principal.user_id if principal else 0,
            username=principal.username if principal else '',
            summary=summary,
            detail=detail,
            client=label,
            ip=request_ip(request),
        )
    except Exception:
        logger.exception('Activity log: could not record {}', kind)


def song_label(song: dict[str, Any]) -> str:
    """``Artist - Title`` for a song as the download endpoints get it."""

    artists = song.get('artists') or []
    artist = (
        ', '.join(str(a) for a in artists)
        if isinstance(artists, list)
        else str(artists)
    )
    title = str(song.get('name') or song.get('title') or '')
    return ' - '.join(part for part in (artist, title) if part)
