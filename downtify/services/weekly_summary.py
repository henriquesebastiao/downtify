"""The weekly summary: one message a week with what Downtify did.

A notification event like the others (``weekly_summary`` in
:mod:`downtify.integrations.notifications`), off until a channel ticks
it. It goes out on the chosen weekday and hour, the server's local time,
and says what the last seven days brought: new songs by source, which
watches they came from, how many songs are still missing, and what needs
someone to act.

When the last one went out is kept in the database, so a restart neither
repeats nor loses it: a server that was off at the hour sends it when it
is back, up to :data:`LATE_HOURS` late.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from loguru import logger

from downtify.downloads.log import OUTCOME_COMPLETED
from downtify.downloads.queue import queue_pause
from downtify.downloads.still_missing import still_missing
from downtify.integrations.notifications import Message, dispatcher
from downtify.monitor import watch_reads
from downtify.monitor.core import KIND_PODCAST
from downtify.services import state as app_state
from downtify.sources.ytdlp import cookie_refresh

EVENT = 'weekly_summary'
#: The saved row, in ``download_queue_state``.
KEY = 'weekly_summary_sent'
DAYS = 7
CHECK_SECONDS = 60
LATE_HOURS = 24
#: Watches named one by one; the others are counted.
TOP_WATCHES = 5

SOURCES = {
    'slskd': 'Soulseek',
    'youtube-music': 'YouTube Music',
    'youtube': 'YouTube',
    'soundcloud': 'SoundCloud',
    'deemix': 'Deemix',
}


def last_slot(day: int, hour: int, now: datetime) -> datetime:
    """The latest *day* (0 = Monday) at *hour* that is not after *now*."""

    slot = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    slot -= timedelta(days=(slot.weekday() - day) % 7)
    return slot if slot <= now else slot - timedelta(days=7)


def due(cfg: dict[str, Any], sent: Optional[str], now: datetime) -> bool:
    """Whether the summary of the latest slot still has to go out. *sent*
    is when the last one did (or when the summary was turned on)."""

    slot = last_slot(cfg['summary_day'], cfg['summary_hour'], now)
    if now - slot > timedelta(hours=LATE_HOURS):
        return False
    try:
        return sent is not None and datetime.fromisoformat(sent) < slot
    except (TypeError, ValueError):
        return False


def _size(size: int) -> str:
    value = float(size)
    for unit in ('MB', 'GB', 'TB'):
        value /= 1024 if unit != 'MB' else 1024**2
        if value < 1024 or unit == 'TB':
            break
    return f'{value:,.0f} {unit}' if unit == 'MB' else f'{value:,.1f} {unit}'


def _songs(since: datetime) -> tuple[str, int]:
    log = app_state.state.download_log
    rows = [
        row
        for row in (log.since(since) if log is not None else [])
        if row['outcome'] == OUTCOME_COMPLETED
    ]
    if not rows:
        return 'None', 0
    counts = Counter(
        SOURCES.get(row['provider'], row['provider'] or 'Other')
        for row in rows
    )
    parts = ', '.join(f'{name} {n:,}' for name, n in counts.most_common())
    size = sum(row['bytes'] for row in rows)
    return f'{len(rows):,} ({parts}), {_size(size)}', len(rows)


def _watches(since: datetime) -> str:
    db = app_state.state.monitor_db
    rows = db.history.downloads_by_watch(since) if db is not None else []
    if not rows:
        return ''
    lines = [f'{name}: {count:,}' for name, count in rows[:TOP_WATCHES]]
    rest = rows[TOP_WATCHES:]
    if rest:
        songs = sum(count for _name, count in rest)
        lines.append(f'{len(rest):,} more watches: {songs:,}')
    return '\n'.join(lines)


def _missing() -> int:
    """How many songs an admin's Still missing list shows."""

    state = app_state.state
    db = state.monitor_db
    if db is None or state.pending_downloads is None:
        return 0
    watches = {
        watch.id: {'id': watch.id, 'name': watch.name, 'kind': watch.kind}
        for watch in db.list_playlists()
        if watch.kind != KIND_PODCAST
    }
    failing = [
        row
        for row in db.history.all_failures(watches)
        # Set on a song someone took off the list.
        if not row.get('dismissed_at')
    ]
    failed = state.pending_downloads.failed_rows()
    ids = {str(row['track_id']) for row in failing}
    ids |= {row.song_id for row in failed}
    songs = still_missing(
        failing,
        watches,
        failed,
        downloaded=db.history.downloaded_track_ids(ids),
        running=set(),
    )
    return len(songs)


def _needs_you() -> list[str]:
    """What stays broken until someone does something."""

    state = app_state.state
    lines = []
    if queue_pause.paused:
        lines.append('Downloads are paused')
    cookies = cookie_refresh.bound_store()
    if cookies is not None and cookies.health.get('state') == 'signed_out':
        lines.append('The YouTube cookies are signed out')
    db = state.monitor_db
    failing = [
        watch.name
        for watch in (db.list_playlists() if db is not None else [])
        if watch.enabled and watch_reads.reads.status(watch.id)
    ]
    if failing:
        names = ', '.join(failing[:TOP_WATCHES])
        more = len(failing) - TOP_WATCHES
        lines.append(
            f"Watches that can't be read: {names}"
            + (f' and {more} more' if more > 0 else '')
        )
    return lines


def build(now: Optional[datetime] = None) -> Message:
    """The summary of the seven days before *now* (blocking)."""

    since = (now or datetime.now(timezone.utc)) - timedelta(days=DAYS)
    since = since.astimezone(timezone.utc)
    songs, count = _songs(since)
    fields = [('New songs', songs)]
    watches = _watches(since)
    if watches:
        fields.append(('From watches', watches))
    missing = _missing()
    fields.append(('Still missing', f'{missing:,}' if missing else 'None'))
    needs = _needs_you()
    fields.append(('Needs you', '\n'.join(needs) or 'Nothing'))
    return Message(
        title='Your week in Downtify',
        text=f'{count:,} new song{"" if count == 1 else "s"} in '
        f'the last {DAYS} days.',
        level='warning' if needs else 'info',
        fields=fields,
        event=EVENT,
    )


def _save(now: datetime) -> None:
    store = app_state.state.pending_downloads
    if store is not None:
        store.set_state_value(KEY, now.isoformat())


async def tick(now: Optional[datetime] = None) -> bool:
    """Send the summary when it is time; whether it was sent."""

    store = app_state.state.pending_downloads
    if store is None or not dispatcher.wanted(EVENT):
        return False
    now = now or datetime.now().astimezone()
    sent = await asyncio.to_thread(store.state_value, KEY)
    if sent is None:
        # Just turned on: the first one comes at the next slot.
        await asyncio.to_thread(_save, now)
        return False
    if not due(dispatcher.cfg, sent, now):
        return False
    message = await asyncio.to_thread(build, now)
    # Saved first: a crash while sending must not send it every minute.
    await asyncio.to_thread(_save, now)
    dispatcher.post(message)
    logger.info('Weekly summary sent to the notification channels')
    return True


async def run() -> None:
    """Check every minute whether the summary is due."""

    while True:
        try:
            await tick()
        except Exception:
            logger.opt(exception=True).warning('Weekly summary failed')
        await asyncio.sleep(CHECK_SECONDS)
