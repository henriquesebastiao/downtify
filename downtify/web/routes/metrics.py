"""``GET /metrics``: the server's metrics, for Prometheus to scrape.

Off until ``DOWNTIFY_METRICS`` is set, and then either open (leave the
port to the monitoring network) or behind ``DOWNTIFY_METRICS_TOKEN``.
The path is outside the sign-in rules of ``downtify/auth/core.py``: a
scraper has no browser session and no paired device, so the route
checks its own key, like the Subsonic and MCP endpoints do.

What is on the page is in :mod:`downtify.core.metrics` and
:mod:`downtify.services.metrics`; ``docs/features/metrics.md`` lists it.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from downtify.core import metrics

router = APIRouter()


@router.get('/metrics', include_in_schema=False)
def metrics_page(request: Request) -> Response:
    # A plain def: rendering runs on a worker thread, off the event loop.
    if not metrics.enabled():
        # Said out loud: without this route the web app's own page
        # would answer here, and a scraper would report garbage.
        return JSONResponse(
            {
                'detail': (
                    'Metrics are off. Set DOWNTIFY_METRICS=true to turn '
                    'them on.'
                )
            },
            status_code=404,
        )
    if not metrics.authorized(request.headers.get('authorization', '')):
        return JSONResponse(
            {'detail': 'Metrics need the token from DOWNTIFY_METRICS_TOKEN'},
            status_code=401,
            headers={'WWW-Authenticate': 'Bearer realm="Downtify metrics"'},
        )
    body, content_type = metrics.render()
    return Response(
        body, media_type=content_type, headers={'Cache-Control': 'no-store'}
    )
