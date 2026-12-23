"""Prometheus metrics: the registry, what is recorded as things happen,
the two switches and the page ``GET /metrics`` serves.

Recording only touches memory, so any layer may do it, and it goes on
whether or not the page is turned on. What is read from the running
server when the page is asked for (queue, library, disk) is in
:mod:`downtify.services.metrics`; HTTP requests are timed by
:mod:`downtify.web.metrics`. The page is off until ``DOWNTIFY_METRICS``
is set - see ``docs/features/metrics.md``.
"""

from __future__ import annotations

import hmac
import math
import os
import time
from typing import Optional

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    GCCollector,
    Histogram,
    Info,
    PlatformCollector,
    ProcessCollector,
    disable_created_metrics,
    generate_latest,
)
from prometheus_client.context_managers import Timer

from downtify import __version__

#: ``true`` turns ``GET /metrics`` on.
ENV_ENABLED = 'DOWNTIFY_METRICS'
#: When set, a scrape must send it as ``Authorization: Bearer``.
ENV_TOKEN = 'DOWNTIFY_METRICS_TOKEN'

#: Seconds one song takes, from a quick copy to a slow Soulseek transfer.
DOWNLOAD_BUCKETS = (1, 2.5, 5, 10, 20, 30, 45, 60, 90, 120, 180, 300, 600)
STAGE_BUCKETS = (0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 60, 120, 300)
#: What the OpenTelemetry HTTP conventions advise for request durations.
REQUEST_BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.075,
    0.1,
    0.25,
    0.5,
    0.75,
    1,
    2.5,
    5,
    7.5,
    10,
)

# The methods the OpenTelemetry HTTP conventions know; anything else is
# filed as ``_OTHER`` so a caller can't invent label values.
_METHODS = frozenset({
    'CONNECT',
    'DELETE',
    'GET',
    'HEAD',
    'OPTIONS',
    'PATCH',
    'POST',
    'PUT',
    'QUERY',
    'TRACE',
})

# A ``_created`` timestamp next to every counter and histogram doubles
# the page for nothing a dashboard uses.
disable_created_metrics()

#: Downtify's own registry: nothing another library registers on
#: prometheus-client's default one ends up on the page.
REGISTRY = CollectorRegistry()
ProcessCollector(registry=REGISTRY)
PlatformCollector(registry=REGISTRY)
GCCollector(registry=REGISTRY)

Info(
    'downtify_build', 'The Downtify version running.', registry=REGISTRY
).info({'version': __version__})

DOWNLOADS = Counter(
    'downtify_downloads',
    'Downloads that ended, by how (completed, skipped: already in the '
    'library, failed) and, for completed ones, the audio provider.',
    ['outcome', 'provider'],
    registry=REGISTRY,
)
DOWNLOAD_SECONDS = Histogram(
    'downtify_download_duration_seconds',
    'How long one download took in the downloader, from looking for a '
    'source to the tagged file. Time spent waiting in the queue is not '
    'in it.',
    ['outcome', 'provider'],
    buckets=DOWNLOAD_BUCKETS,
    registry=REGISTRY,
)
DOWNLOADED_BYTES = Counter(
    'downtify_downloaded_bytes',
    'Size of the new files downloads wrote, by audio provider.',
    ['provider'],
    registry=REGISTRY,
)
DOWNLOAD_FAILURES = Counter(
    'downtify_download_failures',
    'Downloads that failed, by why: no_match (no source had the song), '
    'too_long, bot_check (YouTube asked to confirm you are not a bot), '
    'unavailable (removed, private, not in this country, age-restricted), '
    'network, youtube (any other yt-dlp error) or other.',
    ['reason'],
    registry=REGISTRY,
)
SLSKD_MISSES = Counter(
    'downtify_slskd_misses',
    'Downloads slskd had nothing for (another source fetched them, or '
    'they failed), by why.',
    ['reason'],
    registry=REGISTRY,
)
STAGE_SECONDS = Histogram(
    'downtify_download_stage_duration_seconds',
    'How long each stage of a download took: search (finding a source; '
    'for slskd and Deemix that includes their transfer), fetch (yt-dlp '
    'downloading and converting the audio) and tag (tags, cover art '
    'and lyrics).',
    ['stage'],
    buckets=STAGE_BUCKETS,
    registry=REGISTRY,
)
REQUEST_SECONDS = Histogram(
    'http_server_request_duration_seconds',
    'Duration of HTTP requests, by method, route and status code.',
    ['http_request_method', 'http_route', 'http_response_status_code'],
    buckets=REQUEST_BUCKETS,
    registry=REGISTRY,
)
ACTIVE_REQUESTS = Gauge(
    'http_server_active_requests',
    'HTTP requests being answered right now, by method.',
    ['http_request_method'],
    registry=REGISTRY,
)


#: When this process loaded the metrics: the start of the server, near
#: enough (Unix time).
STARTED = time.time()

#: When the library was last listed from disk (Unix time); None until it
#: was, since the start.
_library_scan: Optional[float] = None


def uptime(now: Optional[float] = None) -> float:
    """Seconds since the server started."""

    return (time.time() if now is None else now) - STARTED


def note_library_scan(now: Optional[float] = None) -> None:
    """The library was just listed from disk."""

    global _library_scan
    _library_scan = time.time() if now is None else now


def library_scanned_at() -> Optional[float]:
    """When the library was last listed from disk, if it was."""

    return _library_scan


def enabled() -> bool:
    """``DOWNTIFY_METRICS``: ``true`` turns ``GET /metrics`` on."""

    raw = os.getenv(ENV_ENABLED, '').strip().lower()
    return raw in {'1', 'true', 'yes', 'on'}


def token() -> str:
    """``DOWNTIFY_METRICS_TOKEN``, or ``''`` when the page is open."""

    return os.getenv(ENV_TOKEN, '').strip()


def authorized(header: str) -> bool:
    """Whether an ``Authorization`` header lets a scrape in: always
    without a token, else only ``Bearer <the token>``."""

    wanted = token()
    if not wanted:
        return True
    scheme, _, given = header.strip().partition(' ')
    if scheme.lower() != 'bearer':
        return False
    # The header's bytes as they were sent (the web server reads them as
    # Latin-1). Bytes also because compare_digest refuses text that
    # isn't plain ASCII.
    try:
        sent = given.strip().encode('latin-1')
    except UnicodeEncodeError:
        return False
    return any(
        hmac.compare_digest(sent, spelling) for spelling in _spellings(wanted)
    )


def _spellings(text: str) -> list[bytes]:
    """The bytes a client may send for *text*: UTF-8, or Latin-1 where
    it has only such letters ("ü" travels either way)."""

    # surrogateescape: a value of the environment that is no UTF-8
    # keeps its own bytes.
    spellings = [text.encode('utf-8', 'surrogateescape')]
    try:
        spellings.append(text.encode('latin-1'))
    except UnicodeEncodeError:
        pass
    return spellings


def record_download(
    outcome: str,
    *,
    provider: str = '',
    size: int = 0,
    seconds: Optional[float] = None,
    failure: str = '',
) -> None:
    """Note how one download ended: its *outcome* (see
    :mod:`downtify.downloads.log`), the *provider* that fetched the
    audio, the new file's *size*, how many *seconds* the downloader
    took (``None``: it was never asked, the queue already had the song)
    and, for one that failed, why (*failure*, one of a few fixed words).
    """

    DOWNLOADS.labels(outcome, provider).inc()
    # One value that is no number would spoil the sum for good.
    if seconds is not None and math.isfinite(seconds):
        DOWNLOAD_SECONDS.labels(outcome, provider).observe(max(0.0, seconds))
    if size > 0:
        DOWNLOADED_BYTES.labels(provider).inc(size)
    if failure:
        DOWNLOAD_FAILURES.labels(failure).inc()


def record_slskd_miss(reason: str) -> None:
    """slskd had nothing for a download, for *reason* (see
    ``downtify.sources.slskd.MISS_REASONS``)."""

    SLSKD_MISSES.labels(reason).inc()


def stage(name: str) -> Timer:
    """Decorator: time every call as download stage *name*, whether it
    returns or raises."""

    return STAGE_SECONDS.labels(name).time()


def request_started(method: str) -> str:
    """Count an HTTP request as being answered. Returns the method as
    it is labelled, to hand to :func:`request_finished`."""

    method = method.upper()
    if method not in _METHODS:
        method = '_OTHER'
    ACTIVE_REQUESTS.labels(method).inc()
    return method


def request_finished(
    method: str, route: str, status: int, seconds: float
) -> None:
    """The request :func:`request_started` counted is answered."""

    ACTIVE_REQUESTS.labels(method).dec()
    REQUEST_SECONDS.labels(method, route, str(status)).observe(seconds)


def render() -> tuple[bytes, str]:
    """The page and its ``Content-Type``, in Prometheus' text format."""

    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
