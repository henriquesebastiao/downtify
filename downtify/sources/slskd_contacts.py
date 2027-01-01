"""Soulseek users Downtify asked for a file, and who of them waits for a
reply.

Some Soulseek users let nobody download before they typed a word in the
chat ("To prove you are a human..."). slskd receives these messages, and
without anyone reading them the files never come. So Downtify remembers
whom it asked (:meth:`Contacts.asked`, kept in
``<data>/slskd_contacts.json``: a note beside the databases, safe to
lose), and :mod:`downtify.services.slskd_messages` reads the chats with
those users, and only those.

Nothing here answers anybody. The messages ask for a person, so a reply
is only ever what an admin typed (``POST /api/slskd/messages``).

What counts as waiting (:func:`read_chat`) doesn't depend on the wording,
which differs per user and language: any message without a reply after it,
up to :data:`FORGET` old.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, NamedTuple, Optional

from loguru import logger

FILE_NAME = 'slskd_contacts.json'
#: The chat of a user asked for a file this recently is looked at.
LOOK_FOR = timedelta(hours=24)
#: Messages and users older than this are left alone.
FORGET = timedelta(days=90)
#: What a user writes this soon after a reply is their answer to it
#: ("You are verified"), unless it repeats what they asked before.
ANSWER_WITHIN = timedelta(minutes=10)
#: Songs and messages kept per user.
KEEP_SONGS = 50
KEEP_MESSAGES = 20


class ChatMessage(NamedTuple):
    at: datetime
    #: Sent by this slskd's own user.
    mine: bool
    text: str


@dataclass
class Chat:
    """What a chat says, see :func:`read_chat`."""

    pending: list[str] = field(default_factory=list)
    #: When the last message they wrote was replied to.
    answered_at: Optional[datetime] = None


@dataclass
class Change:
    """What :meth:`Contacts.update` found that it hadn't before."""

    #: Messages waiting for a reply nobody was told about yet.
    new_texts: list[str] = field(default_factory=list)
    #: They got a reply, and nothing waits any more.
    answered: bool = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_time(value: Any) -> Optional[datetime]:
    try:
        found = datetime.fromisoformat(str(value or ''))
    except ValueError:
        return None
    # slskd's times are UTC, with or without saying so.
    if found.tzinfo is None:
        return found.replace(tzinfo=timezone.utc)
    return found


def parse_messages(rows: Any) -> list[ChatMessage]:
    """slskd's messages, oldest first; rows that can't be read are left
    out. slskd names the direction or numbers it (0 out, 1 in)."""

    out: list[ChatMessage] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        at = _parse_time(row.get('timestamp'))
        direction = str(row.get('direction')).lower()
        if at is None or direction not in {'in', 'out', '0', '1'}:
            continue
        text = str(row.get('message') or '').strip()
        out.append(ChatMessage(at, direction in {'out', '0'}, text))
    return sorted(out, key=lambda m: m.at)


def read_chat(messages: Sequence[ChatMessage], now: datetime) -> Chat:
    """Which of *messages* (oldest first) still wait for a reply, and
    when the last one that did got one."""

    chat = Chat()
    requests: set[str] = set()
    replied: Optional[datetime] = None
    # They wrote since the last reply: an answer to it ("wrong word")
    # doesn't wait, but the next reply is one to it all the same.
    wrote = False
    for message in messages:
        if message.mine:
            if wrote:
                chat.answered_at = message.at
            chat.pending = []
            replied = message.at
            wrote = False
            continue
        text = message.text
        if not text or now - message.at > FORGET:
            continue
        wrote = True
        if (
            replied is not None
            and message.at - replied <= ANSWER_WITHIN
            and text not in requests
        ):
            continue
        requests.add(text)
        if text not in chat.pending:
            chat.pending.append(text)
    return chat


def pending(messages: Sequence[ChatMessage], now: datetime) -> list[str]:
    """The different texts that wait for a reply, oldest first."""

    return read_chat(messages, now).pending


def song_key(song: dict[str, Any]) -> str:
    """The id of *song*'s job on the queue (``register_job``)."""

    return str(song.get('song_id') or song.get('url') or '')


class Contacts:
    """The users asked for a file, kept across restarts. Used from the
    download threads and the event loop alike."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._users: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if self.path is None:
            return
        try:
            raw = json.loads(self.path.read_text('utf-8'))
        except (OSError, ValueError):
            return
        for name, row in raw.items() if isinstance(raw, dict) else ():
            if (
                isinstance(row, dict)
                and _parse_time(row.get('asked_at'))
                and _parse_time(row.get('first_asked_at'))
                and all(
                    isinstance(row.get(key), list)
                    for key in ('songs', 'messages', 'pending', 'told')
                )
            ):
                self._users[name] = row

    def _save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self._users), 'utf-8')
            tmp.replace(self.path)
        except OSError:
            logger.opt(exception=True).debug(
                'Could not save whom slskd was asked'
            )

    def _prune(self, now: datetime) -> None:
        for name, row in list(self._users.items()):
            age = now - datetime.fromisoformat(row['asked_at'])
            # Most users never write: no need to remember them for long.
            limit = FORGET if row['messages'] else LOOK_FOR
            if not row['pending'] and age > limit:
                del self._users[name]

    def asked(
        self,
        username: str,
        song: dict[str, Any],
        *,
        now: Optional[datetime] = None,
    ) -> None:
        """*username* was asked for a file of *song*."""

        now = now or _now()
        kept = {
            'song_id': song_key(song),
            'name': str(song.get('name') or ''),
            'artists': [str(a) for a in song.get('artists') or []],
        }
        with self._lock:
            self._prune(now)
            row = self._users.setdefault(
                username,
                {
                    'first_asked_at': now.isoformat(),
                    'songs': [],
                    'messages': [],
                    'pending': [],
                    'told': [],
                    'answered_at': None,
                },
            )
            row['asked_at'] = now.isoformat()
            songs = [s for s in row['songs'] if s != kept]
            row['songs'] = [*songs, kept][-KEEP_SONGS:]
            self._save()

    def tracked(self, now: Optional[datetime] = None) -> list[str]:
        """Whose chats to look at: asked lately, or waiting."""

        now = now or _now()
        with self._lock:
            return [
                name
                for name, row in self._users.items()
                if row['pending']
                or now - datetime.fromisoformat(row['asked_at']) <= LOOK_FOR
            ]

    def update(
        self,
        username: str,
        messages: Sequence[ChatMessage],
        now: Optional[datetime] = None,
    ) -> Change:
        """Take in the chat with *username*; what is new in it."""

        chat = read_chat(messages, now or _now())
        change = Change()
        with self._lock:
            row = self._users.get(username)
            if row is None:
                return change
            before = json.dumps(row)
            answered_at = chat.answered_at and chat.answered_at.isoformat()
            if row.get('reply_seen') != answered_at:
                # A reply went out: the same request after it is new.
                row['reply_seen'] = answered_at
                row['told'] = []
            change.new_texts = [
                text for text in chat.pending if text not in row['told']
            ]
            row['told'] = list(chat.pending)
            row['pending'] = list(chat.pending)
            if (
                chat.answered_at is not None
                and not chat.pending
                and row.get('answered_at') != answered_at
            ):
                row['answered_at'] = answered_at
                change.answered = chat.answered_at >= datetime.fromisoformat(
                    row['first_asked_at']
                )
            row['messages'] = [
                {'at': m.at.isoformat(), 'mine': m.mine, 'text': m.text}
                for m in messages[-KEEP_MESSAGES:]
            ]
            if json.dumps(row) != before:
                self._save()
        return change

    def waiting(self, username: str) -> bool:
        with self._lock:
            row = self._users.get(username)
            return bool(row and row['pending'])

    def songs(self, username: str) -> list[dict[str, Any]]:
        """The songs *username* was asked for, oldest first."""

        with self._lock:
            row = self._users.get(username)
            return [dict(song) for song in row['songs']] if row else []

    def songs_done(
        self,
        username: str,
        songs: Sequence[dict[str, Any]],
        running: Sequence[str] = (),
    ) -> None:
        """*songs* (as :meth:`songs` gave them) were seen to after a
        reply; those of ids *running* are looked at :meth:`again`."""

        with self._lock:
            row = self._users.get(username)
            if row is None:
                return
            row['songs'] = [s for s in row['songs'] if s not in songs]
            if running:
                row['again'] = list(running)
                row['again_since'] = _now().isoformat()
            self._save()

    def asked_since(self, username: str, moment: datetime) -> bool:
        """Whether *username* was asked for a file after *moment*."""

        with self._lock:
            row = self._users.get(username)
            return bool(row) and (
                datetime.fromisoformat(row['asked_at']) > moment
            )

    def again(self) -> dict[str, tuple[list[str], datetime]]:
        """Songs that were still running when their user got a reply, and
        since when: ``{user: (song ids, moment)}``."""

        with self._lock:
            return {
                name: (list(row['again']), since)
                for name, row in self._users.items()
                if row.get('again')
                and (since := _parse_time(row.get('again_since')))
            }

    def again_done(self, username: str, song_ids: Sequence[str]) -> None:
        with self._lock:
            row = self._users.get(username)
            if row and row.get('again'):
                row['again'] = [i for i in row['again'] if i not in song_ids]
                self._save()

    def rows(self) -> list[dict[str, Any]]:
        """Who wrote something, for the Queue page: waiting first, then
        the newest message."""

        with self._lock:
            found = [
                {
                    'username': name,
                    'waiting': bool(row['pending']),
                    'messages': [dict(m) for m in row['messages']],
                    'songs': [
                        {'name': s['name'], 'artists': s['artists']}
                        for s in row['songs']
                    ],
                }
                for name, row in self._users.items()
                if row['messages']
            ]
        found.sort(key=lambda row: row['messages'][-1]['at'], reverse=True)
        return sorted(found, key=lambda row: not row['waiting'])


#: The one record of this process; in memory until :func:`configure`.
contacts = Contacts()


def configure(path: Optional[Path]) -> None:
    global contacts
    contacts = Contacts(path)
