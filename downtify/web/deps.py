"""Request dependencies shared by every router: the signed-in principal, admin checks and the library-only guard."""

from __future__ import annotations

from typing import (
    Any,
    AsyncIterator,
    Optional,
)

from fastapi import (
    HTTPException,
    Request,
)
from starlette.requests import HTTPConnection

from downtify.auth.core import (
    Principal,
    trusted_proxies_from_env,
)
from downtify.discovery.discover import (
    DiscoverStore,
)
from downtify.library import library_only
from downtify.services.state import state


async def library_only_guard(
    connection: HTTPConnection,
) -> AsyncIterator[None]:
    """Apply the same policy to browsers and paired devices."""
    if connection.scope.get('type') != 'http':
        yield
        return
    path = connection.url.path
    if not library_only.remote_route(
        path, connection.scope.get('method', 'GET')
    ):
        yield
    elif (
        library_only.enabled(state.settings)
        and path in library_only.LOCAL_ROUTES
    ):
        yield
    else:
        with library_only.policy.external(state.settings):
            yield


TRUSTED_PROXIES = trusted_proxies_from_env()


def principal_of(request: Request) -> Optional[Principal]:
    """Who made *request* (set by the auth middleware), if anyone."""

    return (request.scope.get('state') or {}).get('principal')


def request_user_id(request: Optional[Request]) -> int:
    """The signed-in user behind *request* (``0`` when there is none)."""

    if request is None:
        return 0
    principal = principal_of(request)
    return int(getattr(principal, 'user_id', 0) or 0)


def request_is_admin(request: Optional[Request]) -> bool:
    """Whether *request* was made by an admin (sees every track)."""

    if request is None:
        return False
    principal = principal_of(request)
    return bool(principal is not None and principal.is_admin)


async def json_object(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


# ── Discover ─────────────────────────────────────────────────────────
def require_discover() -> DiscoverStore:
    if state.discover is None:
        raise HTTPException(status_code=500, detail='Discover store not ready')
    return state.discover
