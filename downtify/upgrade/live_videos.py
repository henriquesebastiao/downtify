"""More live videos, every night (``music_video_more_live``).

A song by one of the artists music videos are limited to, that has its
video, is looked up again for the song filmed on stage now and then, so a
concert uploaded since is noticed; the library upgrade's
``music_video_live`` run does the looking and the saving
(:func:`downtify.upgrade.runner._more_live_videos`). This only asks for
that run once a night, in its turn on the maintenance line."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Awaitable, Callable, Optional

from loguru import logger

from downtify.downloads import music_video
from downtify.services import state as app_state
from downtify.upgrade.runner import CATEGORY_VIDEO_LIVE
from downtify.upgrade.youtube_upgrade import seconds_until_hour

#: Local hour of the nightly look: after the YouTube upgrade's.
NIGHTLY_HOUR = 4


def start_nightly() -> bool:
    """Queue the night's look for more live videos: a library upgrade
    scan of ``music_video_live`` that starts its run when it ends. Not
    while the switch is off or no artist is listed. It joins the end of
    the maintenance line, which starts it when the jobs before it are
    done."""

    from downtify.maintenance import gate  # noqa: PLC0415

    # Registers the kind the line starts it as.
    from downtify.web.routes import library_tools  # noqa: PLC0415

    settings = app_state.state.settings or {}
    if not settings.get('music_video_more_live'):
        return False
    if not music_video.clean_artists(settings.get('music_video_artists')):
        return False
    options = library_tools._upgrade_options({
        'categories': [CATEGORY_VIDEO_LIVE],
        'start_after_scan': True,
    })
    started = gate.queue_scheduled_or_start(
        'upgrade_scan',
        {'categories': [CATEGORY_VIDEO_LIVE], 'options': options.as_dict()},
    )
    # None: it waits its turn on the line.
    return True if started is None else bool(started)


async def live_videos_nightly_loop(
    *,
    now: Optional[Callable[[], datetime]] = None,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    hour: int = NIGHTLY_HOUR,
) -> None:
    """Wake at *hour* local time every day and look for more live
    videos (:func:`start_nightly`), once a day. *now* and *sleep* are
    the clock (tests)."""

    clock = now or datetime.now
    last_day = None
    while True:
        await sleep(max(1.0, seconds_until_hour(clock(), hour)))
        today = clock().date()
        if today == last_day:
            # Woke a moment early last time: today's look was started.
            continue
        last_day = today
        try:
            start_nightly()
        except Exception:
            logger.exception('Live videos: the nightly look did not start')
