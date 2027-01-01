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
from typing import Any, Optional

from loguru import logger

from downtify.integrations import notifications
from downtify.monitor import retry_backoff
from downtify.services import downloads as download_service
from downtify.services.state import state
from downtify.sources import slskd_contacts
from downtify.sources.slskd import SlskdClient, forget_user

#: Seconds between two looks at the chats.
CHECK_SECONDS = 60
#: Songs an alert names.
SONGS_NAMED = 3
#: Characters an alert may have: Discord shows 4,000, and every sign that
#: could be formatting takes two.
ALERT_LIMIT = 2000

#: A chat is read and taken in by one at a time: an older copy of it,
#: taken in after a newer one, would make an answered user wait again.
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
        _tell(username, change.new_texts)
    return await start_fresh(username) if change.answered else None


async def check_once() -> None:
    """Look at the chats with everyone asked for a file lately."""

    names = slskd_contacts.contacts.tracked()
    client = _client() if names else None
    if client is None:
        return
    async with _reading:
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
                await _read(client, username)


async def start_fresh(username: str) -> int:
    """*username* got a reply: whatever failed with them before says
    nothing any more. How many songs were queued again."""

    songs = slskd_contacts.contacts.songs(username)
    ids = [song['song_id'] for song in songs if song['song_id']]
    forget_user(username)
    retry_backoff.try_now(ids)
    queued = await download_service.retry_failed_jobs(ids)
    await asyncio.to_thread(slskd_contacts.contacts.clear_songs, username)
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
        return await _read(client, username) or 0


def rows() -> list[dict[str, Any]]:
    return slskd_contacts.contacts.rows()


async def run() -> None:
    while True:
        await asyncio.sleep(CHECK_SECONDS)
        try:
            await check_once()
        except Exception:
            logger.exception('slskd: reading the messages failed')
