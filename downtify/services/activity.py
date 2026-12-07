"""Recording what users do (the activity log) from a request."""

from __future__ import annotations

import asyncio
from typing import (
    Any,
    Mapping,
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
from downtify.services import device_names
from downtify.services.state import state
from downtify.web import deps


def request_ip(request: Request) -> str:
    return client_ip(request.scope, deps.TRUSTED_PROXIES)


def scope_ip(scope: Any) -> str:
    """The address of a WebSocket's client."""

    return client_ip(scope, deps.TRUSTED_PROXIES)


def client_label(
    request: Request,
    principal: Optional[Principal],
    name: object = '',
    wait: bool = False,
) -> str:
    """What a request came from, for the activity log: a paired app's
    name, the name a web player's user gave it, the host name the network
    gives its address, or ``Firefox on Linux``."""

    return label_for(
        request.headers, principal, name, request_ip(request), wait
    )


def label_for(
    headers: Mapping[str, str],
    principal: Optional[Principal],
    name: object = '',
    ip: str = '',
    wait: bool = False,
) -> str:
    """:func:`client_label` from the headers of a request or of a
    WebSocket handshake (it needs only the User-Agent), the principal,
    the name the user chose (*name*) and the client's address. *wait*:
    a lookup of the address may be waited for a moment (never on the
    path of a frame)."""

    if principal is not None and principal.device_id and state.auth:
        device = state.auth.get_device(principal.device_id) or {}
        return str(device.get('name') or 'App')
    chosen = device_names.clean_name(name)
    if chosen:
        return chosen
    host = device_names.network_name(ip, wait)
    if host:
        return host
    return describe_user_agent(headers.get('user-agent', '')) or 'Web'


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
