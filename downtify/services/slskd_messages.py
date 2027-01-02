"""Messages from Soulseek users Downtify asked for a file.

Once a minute the chats with those users (and only those, see
:mod:`downtify.sources.slskd_contacts`) are read from slskd. Who waits for
a reply is told to the admins (the ``slskd_message`` notification) and
listed on the Queue page. Once they got one, in Downtify or in slskd,
Downtify starts over with them (:func:`start_fresh`): files of theirs that
failed are asked for again, and the songs that failed meanwhile are tried
again.

Downtify never answers by itself: :func:`reply` sends what an admin typed.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from loguru import logger

from downtify.integrations import notifications
from downtify.monitor import retry_backoff
from downtify.services import downloads as download_service
from downtify.services.state import state
from downtify.sources import slskd_contacts, slskd_peers
from downtify.sources.slskd import SlskdClient

#: Seconds between two looks at the chats.
CHECK_SECONDS = 60
#: Songs an alert names.
SONGS_NAMED = 3
#: Characters an alert may have: Discord shows 4,000, and every sign that
#: could be formatting takes two.
ALERT_LIMIT = 2000

#: A request that no job on the queue belongs to (a watch's) has arrived or
#: failed after this long.
SETTLED_AFTER = timedelta(minutes=15)

#: A chat is read and taken in by one at a time: an older copy of it,
#: taken in after a newer one, would make an answered user wait again.
#: Held for one chat, so a reply never waits for all of them.
_reading = asyncio.Lock()


class _Seen:
    #: slskd's chats couldn't be read last time (logged once).
    unreadable = False


def _client() -> Optional[SlskdClient]:
    settings = state.settings.get('slskd') or {}
    if not settings.get('enabled'):
        return None
    client = SlskdClient(settings)
    return client if client.configured() else None


def _song_names(username: str) -> str:
    songs = slskd_contacts.contacts.songs(username)[::-1]
    names = [
        song['name']
        + (f' ({", ".join(song["artists"])})' if song['artists'] else '')
        for song in songs[:SONGS_NAMED]
    ]
    more = len(songs) - len(names)
    return ', '.join(names) + (f' and {more} more' if more else '')


def _tell(username: str, texts: list[str]) -> None:
    # None are left after a reply, until they are asked again.
    songs = _song_names(username)[:400]
    notifications.emit(
        'slskd_message',
        username,
        # The message is cut, never what follows it.
        '\n'.join(texts)[: ALERT_LIMIT - 500]
        + '\n\n'
        + (f'Asked for: {songs}\n' if songs else '')
        + 'Reply in Downtify: Queue > Messages',
        limit=ALERT_LIMIT,
    )


async def _read(client: SlskdClient, username: str) -> Optional[int]:
    """Look at the chat with *username*; how many songs were queued
    again, or ``None`` when nobody got a reply."""

    rows = await asyncio.to_thread(client.messages, username)
    if rows is None:
        return None
    change = await asyncio.to_thread(
        slskd_contacts.contacts.update,
        username,
        slskd_contacts.parse_messages(rows),
    )
    if change.new_texts:
        logger.info('slskd: user={!r} waits for a reply', username)
        # Their files don't come because of it, not because they are slow.
        await asyncio.to_thread(slskd_peers.excused, username)
        _tell(username, change.new_texts)
    return await start_fresh(username) if change.answered else None


async def check_once() -> None:
    """Look at the chats with everyone asked for a file lately."""

    await _look_again()
    names = slskd_contacts.contacts.tracked()
    client = _client() if names else None
    if client is None:
        return
    chats = await asyncio.to_thread(client.conversations)
    if chats is None:
        if not _Seen.unreadable:
            logger.info('slskd: its messages could not be read')
        _Seen.unreadable = True
        return
    _Seen.unreadable = False
    written = set(chats)
    for username in names:
        if username in written:
            async with _reading:
                await _read(client, username)


def _still_running(song_id: str, *, recent: bool) -> bool:
    """Whether the song may still arrive or fail. A watch's download has
    no job to tell: it may as long as the request is *recent*."""

    job = state.download_jobs.get(song_id)
    if job is None:
        return recent
    return job.get('status') not in {'done', 'error'}


async def _try_again(username: str, song_ids: list[str]) -> int:
    slskd_peers.forget(username)
    retry_backoff.try_now(song_ids)
    return await download_service.retry_failed_jobs(song_ids)


async def _look_again() -> None:
    """Songs asked for before a reply that ran until after it: once they
    are over, whatever failed is tried once more."""

    contacts = slskd_contacts.contacts
    for username, (song_ids, since) in contacts.again().items():
        recent = datetime.now(timezone.utc) - since < SETTLED_AFTER
        over = [i for i in song_ids if not _still_running(i, recent=recent)]
        if not over:
            continue
        await asyncio.to_thread(contacts.again_done, username, over)
        failed = [
            i
            for i in over
            if (state.download_jobs.get(i) or {}).get('status') != 'done'
        ]
        # Also with none: the request may have left a mark on them.
        await _try_again(username, failed)


async def start_fresh(username: str) -> int:
    """*username* got a reply: whatever failed with them before says
    nothing any more. How many songs were queued again. Songs still
    running get their second try later (:func:`_look_again`)."""

    contacts = slskd_contacts.contacts
    songs = contacts.songs(username)
    ids = [song['song_id'] for song in songs if song['song_id']]
    recent = contacts.asked_since(
        username, datetime.now(timezone.utc) - SETTLED_AFTER
    )
    running = [i for i in ids if _still_running(i, recent=recent)]
    queued = await _try_again(username, ids)
    await asyncio.to_thread(contacts.songs_done, username, songs, running)
    logger.info(
        'slskd: user={!r} got a reply; starting over with them, '
        '{} failed song(s) queued again',
        username,
        queued,
    )
    return queued


async def reply(username: str, text: str) -> Optional[int]:
    """Send *username* what an admin typed. How many songs were queued
    again, or ``None`` when slskd didn't take the message."""

    client = _client()
    if client is None:
        return None
    async with _reading:
        if not await asyncio.to_thread(client.send_message, username, text):
            return None
        try:
            return await _read(client, username) or 0
        except Exception:
            # It is sent: saying otherwise would have it sent twice.
            logger.exception('slskd: after a reply to user={!r}', username)
            return 0


def rows() -> list[dict[str, Any]]:
    return slskd_contacts.contacts.rows()


async def run() -> None:
    while True:
        await asyncio.sleep(CHECK_SECONDS)
        try:
            await check_once()
        except Exception:
            logger.exception('slskd: reading the messages failed')
