"""Let a watch's songs wait for slskd before YouTube is asked.

A watch works in the background, and a song nobody shares on Soulseek
right now is often there a day or two later. With
``slskd.watch_wait_days`` above 0, a song slskd has nothing for isn't
fetched from YouTube, YouTube Music or SoundCloud right away: it is left
failing (``watch_failures``, so it shows under *Still missing*) and slskd
is asked again on later checks, every :data:`TRY_EVERY`. Once the song
has been failing for that many days, the next try may use every source.

It only does something where slskd comes before one of those sources.
Songs downloaded by hand never wait.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

#: The song's own key for "until when", an ISO time, that the downloader
#: reads (``Downloader._resolve_source``).
WAIT_KEY = '_wait_for_slskd_until'
#: The sources that are held back meanwhile.
HELD_SOURCES = frozenset({'youtube-music', 'youtube', 'soundcloud'})
#: Between two tries of a waiting song: often enough to meet peers that
#: are online at another time of day, without searching each hour.
TRY_EVERY = timedelta(hours=12)
#: The most ``slskd.watch_wait_days`` can be set to.
MAX_DAYS = 30


def wait_days(slskd_settings: dict[str, Any]) -> int:
    """``slskd.watch_wait_days`` as a whole number, 0 = don't wait."""

    try:
        value = int(slskd_settings.get('watch_wait_days') or 0)
    except (TypeError, ValueError):
        value = 0
    return min(MAX_DAYS, max(0, value))


def span(settings: Optional[dict[str, Any]]) -> timedelta:
    """How long a watch's songs wait for slskd with *settings* (the whole
    app's); zero when slskd is off or comes after the sources it would
    hold back."""

    settings = settings or {}
    slskd = settings.get('slskd')
    if not isinstance(slskd, dict) or not slskd.get('enabled'):
        return timedelta(0)
    order = [str(p) for p in settings.get('audio_providers') or []]
    if 'slskd' not in order:
        return timedelta(0)
    if not HELD_SOURCES.intersection(order[order.index('slskd') + 1 :]):
        return timedelta(0)
    return timedelta(days=wait_days(slskd))


def _parse(value: Any) -> Optional[datetime]:
    try:
        found = datetime.fromisoformat(str(value or ''))
    except ValueError:
        return None
    if found.tzinfo is None:
        found = found.replace(tzinfo=timezone.utc)
    return found


def wait_until(
    first_failed_at: Any, wait: timedelta, now: Optional[datetime] = None
) -> Optional[datetime]:
    """Until when a song failing since *first_failed_at* (``None``: it
    never failed) waits for slskd; ``None`` when it doesn't, or no more."""

    if wait <= timedelta(0):
        return None
    now = now or datetime.now(timezone.utc)
    until = (_parse(first_failed_at) or now) + wait
    return until if until > now else None


class WatchWait:
    """The waits of one check of a watch."""

    def __init__(
        self,
        settings: Optional[dict[str, Any]],
        history: Any,
        playlist_id: int,
    ) -> None:
        self._span = span(settings)
        self._failing: dict[str, Any] = {}
        if self._span and history is not None:
            try:
                rows = history.failures(playlist_id)
            except Exception:
                # Not knowing since when, no song may wait forever.
                self._span = timedelta(0)
                return
            self._failing = {
                str(row.get('track_id')): row.get('first_failed_at')
                for row in rows
            }

    def mark(self, song: dict[str, Any]) -> dict[str, Any]:
        """*song* as the downloader gets it: with :data:`WAIT_KEY` while
        it waits for slskd."""

        until = wait_until(
            self._failing.get(str(song.get('song_id') or '')), self._span
        )
        if until is None:
            return song
        return {**song, WAIT_KEY: until.isoformat()}
