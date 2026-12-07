"""HTTP routes: system.

* ``GET  /api/version``
* ``GET  /api/health`` (liveness probe for the Docker ``HEALTHCHECK`` -
  see ``healthcheck.sh``; always ``200`` once the server can answer
  requests, regardless of downloader/monitor readiness)
* ``WS   /api/ws`` (also ``library_changed``, ``playlists_changed``,
  ``device_paired``, ``playback_transferred``, ``playback_command`` and
  ``playback_state`` messages; a device token, session cookie or ``?ticket=`` is needed)
* ``GET  /api/check_update``
"""

from __future__ import annotations

from typing import (
    Any,
    Optional,
)

from fastapi import (
    APIRouter,
    Depends,
    Query,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import JSONResponse
from loguru import logger

from downtify.core.db import runtime as db_runtime
from downtify.services.state import state
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.get('/api/version')
def get_version() -> str:
    return state.version


@router.get('/api/health')
def get_health() -> Any:
    """Liveness probe: the process is up and FastAPI is serving requests.

    Deliberately doesn't check the downloader/monitor DB — those are
    only set up once ``downtify/web/app.py``'s startup hook finishes, so gating
    health on them would report unhealthy during the brief, normal
    window right after boot. Docker's ``HEALTHCHECK`` already has a
    ``--start-period`` for that.

    The one exception is a PostgreSQL server that cannot be reached:
    then the answer is ``503`` (``database_unavailable``). On SQLite
    ``healthcheck()`` is ``None`` and nothing changes. Runs as a plain
    ``def`` handler, so FastAPI keeps the ``select 1`` off the loop.
    """
    try:
        db_ok = db_runtime.healthcheck()
    except Exception:
        logger.opt(exception=True).debug('Database healthcheck failed')
        db_ok = False
    if db_ok is False:
        return JSONResponse(
            {'status': 'database_unavailable'}, status_code=503
        )
    return {'status': 'ok', 'version': state.version}


@router.get('/api/check_update')
def check_update() -> Optional[dict[str, Any]]:
    """Result of the last hourly GitHub Releases check (see
    ``downtify/core/update_check.py``), or ``None`` before the first one has
    run — briefly, right after startup.
    """
    if state.update_checker is None:
        return None
    return state.update_checker.status(state.version)


@router.websocket('/api/ws')
async def websocket_endpoint(
    ws: WebSocket, client_id: str = Query(...)
) -> None:
    principal = (ws.scope.get('state') or {}).get('principal')
    await state.connections.connect(
        client_id,
        ws,
        getattr(principal, 'device_id', '') or '',
        getattr(principal, 'user_id', 0) or 0,
        bool(getattr(principal, 'is_admin', False)),
    )
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        state.connections.disconnect(client_id)
    except Exception:
        state.connections.disconnect(client_id)
