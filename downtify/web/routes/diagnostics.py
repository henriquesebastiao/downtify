"""Export diagnostics (Settings > About): one plain-text file with the
system summary, cleaned settings and recent log lines, for a bug report
or an AI chat. Admins only; see ``downtify/core/diagnostics.py``.

* ``GET /api/diagnostics/export`` - download the file.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from loguru import logger

from downtify.core import diagnostics, paths
from downtify.services import state as app_state
from downtify.web.admin_access import admin_user
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import notifications as notifications_routes

router = APIRouter(
    prefix='/api/diagnostics', dependencies=[Depends(admin_user)]
)


def _other_secrets() -> list[str]:
    """Secrets Downtify keeps outside the settings, removed from the file
    wherever they show up."""

    def acoustid_key() -> str:
        from downtify.web.routes import acoustid  # noqa: PLC0415

        return acoustid.current_key()

    def acoustid_user_key() -> str:
        from downtify.web.routes import acoustid  # noqa: PLC0415

        return acoustid.current_user_key()

    def deemix_arl() -> str:
        name = os.environ.get('DOWNTIFY_DEEMIX_ARL_FILE', '')
        return Path(name).read_text(encoding='utf-8') if name else ''

    found = []
    for read in (acoustid_key, acoustid_user_key, deemix_arl):
        try:
            found.append(read())
        except Exception:
            logger.opt(exception=True).debug('diagnostics: a secret failed')
    return found


def _other_features() -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        store = app_state.state.cookies_store
        out['YouTube cookies loaded'] = bool(
            store is not None and store.status().get('configured')
        )
    except Exception:
        out['YouTube cookies loaded'] = 'unknown'
    try:
        from downtify.web.routes import spotify_companion  # noqa: PLC0415

        out['Spotify companion'] = spotify_companion.store().enabled
    except Exception:
        out['Spotify companion'] = 'unknown'
    return out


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
        extra_secrets=_other_secrets(),
        extra_features=_other_features(),
        now=now,
    )


@router.get('/export')
async def export_diagnostics() -> PlainTextResponse:
    now = datetime.now(timezone.utc)
    text = await asyncio.to_thread(_report, now)
    name = diagnostics.filename(now)
    return PlainTextResponse(
        text,
        headers={
            'Content-Disposition': f'attachment; filename="{name}"',
            # Settings and logs: never kept by a browser or a proxy.
            'Cache-Control': 'no-store',
        },
    )
