"""What the web layer adds to the metrics page: the timer of every HTTP
request, and the readings whose source lives up here.

The timer is a plain ASGI middleware, put around everything else by
``build_app`` when metrics are on, so a request the sign-in check turns
away is counted too. The names follow OpenTelemetry's HTTP conventions
as Prometheus spells them (see :mod:`downtify.core.metrics`).

A request is filed under the route that answered it, as the code wrote
it (``/api/artists/{artist_id}``), a mounted folder under its mount
(``/downloads/*``) and everything else under ``/*`` - never under the
path that was asked for, which the caller picks: one series per
made-up address would grow the page without end.
"""

from __future__ import annotations

import time
from typing import Any, Awaitable, Callable, Iterator, MutableMapping

from prometheus_client.core import GaugeMetricFamily

from downtify.core import metrics
from downtify.doctor.ai import helper
from downtify.library.paths_cache import peek_cached_track_entries
from downtify.monitor.core import KIND_ARTIST
from downtify.services import metrics as metrics_service
from downtify.services import state as app_state
from downtify.services.metrics import gauge, timestamp
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import wanted as wanted_routes

Scope = MutableMapping[str, Any]
#: How old the kept readings may get, in seconds. Wanted compares every
#: artist watch with the library, so it is taken rarely.
PENDING_SECONDS = 60
WANTED_SECONDS = 600


def route_label(scope: Scope, root_path: str) -> str:
    """What a finished request is filed under. *root_path* is the
    scope's own before routing: a mount makes it longer."""

    mounted = str(scope.get('root_path') or '')
    mount = mounted[len(root_path) :] if mounted.startswith(root_path) else ''
    path = getattr(scope.get('route'), 'path', None)
    if isinstance(path, str) and path:
        return mount + path
    return f'{mount}/*'


class HttpMetricsMiddleware:
    """Count and time HTTP requests; WebSockets pass untouched."""

    def __init__(self, app: Callable[..., Awaitable[None]]) -> None:
        self._app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Callable[..., Awaitable[Any]],
        send: Callable[..., Awaitable[None]],
    ) -> None:
        if scope.get('type') != 'http':
            await self._app(scope, receive, send)
            return
        method = metrics.request_started(str(scope.get('method') or ''))
        root_path = str(scope.get('root_path') or '')
        # Nothing sent before the app gave up: the server answers 500.
        status = 500
        started = time.perf_counter()

        async def watching_send(message: MutableMapping[str, Any]) -> None:
            nonlocal status
            if message.get('type') == 'http.response.start':
                status = int(message.get('status') or 0)
            await send(message)

        try:
            await self._app(scope, receive, watching_send)
        finally:
            metrics.request_finished(
                method,
                route_label(scope, root_path),
                status,
                time.perf_counter() - started,
            )


# ── Readings ────────────────────────────────────────────────────────────


def mcp() -> Iterator[GaugeMetricFamily]:
    """The AI helper's MCP endpoint (Maintenance > AI helper)."""

    yield from gauge(
        'downtify_mcp_up',
        "1 while the AI helper's MCP endpoint is on, else 0. It is "
        'started by hand and stops when the server restarts or nobody '
        'used it for a while.',
        int(helper.running),
    )
    last = timestamp(helper.last_used_at)
    if last is not None:
        yield from gauge(
            'downtify_mcp_last_request_timestamp_seconds',
            'When an assistant last called the MCP endpoint with the '
            'right key (Unix time).',
            last,
        )


def pending() -> Iterator[GaugeMetricFamily]:
    """What the Maintenance sections still have to do: the counts in
    their headers. A section that was never scanned has none."""

    family = GaugeMetricFamily(
        'downtify_maintenance_pending',
        'What a Maintenance section still has to work on, as its '
        'header shows: songs the library upgrade can improve '
        '(library-upgrade), songs without an slskd copy '
        '(youtube-upgrade), songs in the low-bitrate report '
        "(low-bitrate) and problems of the Doctor's last check "
        '(doctor). A section that has not looked yet is left out.',
        labels=['section'],
    )
    for section, row in maintenance_routes.section_counts().items():
        count = row.get('count')
        if count is not None:
            family.add_metric([section], count)
    yield family


def wanted() -> Iterator[GaugeMetricFamily]:
    """The totals of the Wanted page, over every artist watch."""

    db = app_state.state.monitor_db
    if db is None:
        return
    if peek_cached_track_entries(app_state.library_context()) is None:
        # Not listed yet: comparing would walk the whole library.
        return
    watches = [
        watch
        for watch in db.list_playlists()
        if watch.kind == KIND_ARTIST and watch.enabled
    ]
    totals = wanted_routes.wanted_view(db, watches)['totals']
    yield from gauge(
        'downtify_wanted_missing_tracks',
        'Songs the artist watches still miss (Wanted), of the releases '
        'whose tracklist was read.',
        totals['tracks'],
    )
    yield from gauge(
        'downtify_wanted_missing_releases',
        'Releases the artist watches miss songs of (Wanted).',
        totals['releases'],
    )
    yield from gauge(
        'downtify_wanted_unchecked_releases',
        'Releases of the artist watches whose tracklist was never read, '
        'so nobody knows yet whether the library has them (Wanted).',
        totals['unchecked_releases'],
    )


metrics_service.collector.add(mcp)
metrics_service.collector.add(pending, keep=PENDING_SECONDS)
metrics_service.collector.add(wanted, keep=WANTED_SECONDS)
