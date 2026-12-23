"""Every router of the HTTP API, in the order the app includes them.

Order matters only where two routes could match the same request: the
first one included wins. The routers split out of the old
``downtify/api.py`` come first, in the order their routes were declared
there.
"""

from __future__ import annotations

from fastapi import APIRouter

from downtify.web.routes import (
    accounts,
    acoustid,
    artists,
    aurral,
    auth,
    backups,
    covers,
    diagnostics,
    discover,
    doctor,
    doctor_ai,
    download_policy,
    downloads,
    files,
    library,
    library_tools,
    likes,
    listenbrainz,
    low_bitrate,
    maintenance,
    metrics,
    mobile,
    monitor,
    navidrome_ratings,
    notifications,
    playlists,
    podcasts,
    queue,
    search,
    settings,
    spotify_companion,
    stats,
    storage_quota,
    stream,
    subsonic,
    system,
    trash,
    wanted,
    youtube_upgrade,
    ytdlp,
)

#: The routers of the web app's own API (``/api/...`` minus the apps'
#: ``/api/v1``), split by area; all of them share the library-only guard.
API_ROUTERS: tuple[APIRouter, ...] = (
    system.router,
    search.router,
    artists.router,
    discover.router,
    settings.router,
    downloads.router,
    library.router,
    library_tools.router,
    playlists.router,
    queue.router,
    likes.router,
    stream.router,
    podcasts.router,
    monitor.router,
)

#: Every router, in the order :func:`downtify.web.app.build_app`
#: includes them.
ROUTERS: tuple[APIRouter, ...] = (
    *API_ROUTERS,
    auth.router,
    accounts.router,
    storage_quota.router,
    stats.router,
    listenbrainz.router,
    mobile.router,
    trash.router,
    doctor.router,
    doctor_ai.router,
    doctor_ai.mcp_router,
    low_bitrate.router,
    youtube_upgrade.router,
    navidrome_ratings.router,
    acoustid.router,
    download_policy.router,
    wanted.router,
    backups.router,
    notifications.router,
    maintenance.router,
    covers.router,
    diagnostics.router,
    spotify_companion.router,
    aurral.router,
    ytdlp.router,
    # GET /metrics for Prometheus (off unless DOWNTIFY_METRICS is set).
    metrics.router,
    # The Subsonic API (/rest/<method>, issue #792).
    subsonic.router,
    # The library file routes outside /api (/list, /tracks, /media,
    # /delete, /cover, ...), last as they were in build_app.
    files.router,
)
