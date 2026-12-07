"""Export diagnostics (Settings > About): one plain-text file with the
system summary, cleaned settings and recent log lines, for a bug report
or an AI chat. Admins only; see ``downtify/core/diagnostics.py``.

* ``GET /api/diagnostics/export`` - download the file.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from downtify.core import diagnostics, paths
from downtify.services import state as app_state
from downtify.web.admin_access import admin_user
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import notifications as notifications_routes

router = APIRouter(
    prefix='/api/diagnostics', dependencies=[Depends(admin_user)]
)


def _report(now: datetime) -> str:
    data_dir = paths.DATABASE_DIR
    download_dir = paths.DOWNLOAD_DIR
    songs = maintenance_routes.song_count()
    return diagnostics.build_report(
        settings=app_state.state.settings or {},
        notifications=notifications_routes.dispatcher.cfg or {},
        env=diagnostics.current_env(),
        data_dir=data_dir,
        download_dir=download_dir,
        system=diagnostics.collect_system(data_dir, download_dir, songs),
        now=now,
    )


@router.get('/export')
async def export_diagnostics() -> PlainTextResponse:
    now = datetime.now(timezone.utc)
    text = await asyncio.to_thread(_report, now)
    name = diagnostics.filename(now)
    return PlainTextResponse(
        text,
        headers={'Content-Disposition': f'attachment; filename="{name}"'},
    )
