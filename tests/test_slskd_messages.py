"""The loop that reads the chats with Soulseek users Downtify asked for a
file, tells the admin who waits for a reply, and starts over with them
once they got one (``downtify/services/slskd_messages.py``)."""

from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from loguru import logger

from downtify.downloads.queue import (
    PendingDownload,
    PendingDownloads,
    queue_pause,
)
from downtify.monitor import retry_backoff
from downtify.services import downloads as download_service
from downtify.services import settings as app_settings
from downtify.services import slskd_messages
from downtify.services import state as app_state
from downtify.sources import slskd, slskd_contacts, slskd_peers

SEED = 'please type "seed" in this chat'


class FakeSlskd:
    """slskd with its chats; notes every call."""

    def __init__(self) -> None:
        self.chats: dict[str, list[dict[str, Any]]] = {}
        self.calls: list[tuple[str, ...]] = []
        self.down = False

    def add(self, user: str, direction: str, text: str, ago: float = 0):
        at = datetime.now(timezone.utc) - timedelta(seconds=ago)
        self.chats.setdefault(user, []).append({
            'timestamp': at.isoformat(),
            'direction': direction,
            'message': text,
        })

    @staticmethod
    def configured() -> bool:
        return True

    def conversations(self):
        self.calls.append(('conversations',))
        return None if self.down else list(self.chats)

    def messages(self, username):
        self.calls.append(('messages', username))
        return None if self.down else list(self.chats.get(username, []))

    def send_message(self, username, text):
        self.calls.append(('send', username, text))
        if self.down:
            return False
        self.add(username, 'Out', text)
        return True


class _Downloader:
    overwrite_existing_files = True

    def __init__(self) -> None:
        self.started: list[str] = []
        #: Files that are there: ``{song_id: relative name}``.
        self.files: dict[str, str] = {}
        self.download_dir = '/nowhere'

    def existing_filename_for(self, song, subdir=None):
        return self.files.get(song['song_id'])

    def download(self, song, progress, subdir=None):
        self.started.append(song['song_id'])


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = FakeSlskd()
    monkeypatch.setattr(slskd_messages, 'SlskdClient', lambda settings: fake)
    connections = MagicMock()
    connections.broadcast = AsyncMock()
    connections.broadcast_job = AsyncMock()
    state = app_state.state
    monkeypatch.setattr(state, 'downloader', _Downloader())
    monkeypatch.setattr(state, 'connections', connections)
    monkeypatch.setattr(state, 'download_semaphore', None)
    monkeypatch.setattr(state, 'loop', None)
    monkeypatch.setattr(
        state, 'pending_downloads', PendingDownloads(tmp_path / 'library.db')
    )
    settings = dict(app_settings.DEFAULT_SETTINGS)
    settings['slskd'] = {**(settings.get('slskd') or {}), 'enabled': True}
    monkeypatch.setattr(state, 'settings', settings)
    state.download_jobs.clear()
    queue_pause.resume()
    retry_backoff.set_started_over(None)
    monkeypatch.setattr(retry_backoff, '_try_now', {})
    yield fake
    state.download_jobs.clear()
    queue_pause.resume()
    retry_backoff.set_started_over(None)


@pytest.fixture
def alerts(monkeypatch):
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        slskd_messages.notifications,
        'emit',
        lambda event, title, text='', **kwargs: sent.append((
            event,
            title,
            text,
        )),
    )
    return sent


def _song(song_id: str, name: str = 'Light') -> dict[str, Any]:
    return {'song_id': song_id, 'name': name, 'artists': ['Tom Jung']}


def _asked(user: str, *songs: dict[str, Any], ago: float = 3600) -> None:
    at = datetime.now(timezone.utc) - timedelta(seconds=ago)
    for song in songs or (_song('s1'),):
        slskd_contacts.contacts.asked(user, song, now=at)


def _failed(song: dict[str, Any], status: str = 'error') -> None:
    song_id = download_service.register_job(song, status=status)
    row = PendingDownload(song_id=song_id, song=song, options={}, user_ids=[])
    app_state.state.pending_downloads.save_failed(row, 'no source had it')


def _check() -> None:
    async def go():
        await slskd_messages.check_once()
        # Downloads started by it.
        await asyncio.sleep(0.3)

    asyncio.run(go())


# ── telling the admin ──────────────────────────────────────────────────


def test_alert_has_sender_text_and_song(server, alerts):
    _asked('flaky', *(_song(f's{n}', f'Song {n}') for n in range(5)))
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'In', 'lowercase please', 59)
    _check()
    _check()
    ((event, title, text),) = alerts
    assert (event, title) == ('slskd_message', 'flaky')
    assert text == (
        f'{SEED}\nlowercase please\n\n'
        'Asked for: Song 4 (Tom Jung), Song 3 (Tom Jung), '
        'Song 2 (Tom Jung) and 2 more\n'
        'Reply in Downtify: Queue > Messages'
    )


def test_strangers_are_never_read(server, alerts):
    _asked('flaky')
    server.add('friend', 'In', 'nice library!')
    _check()
    assert server.calls == [('conversations',)]
    assert alerts == []


def test_no_requests_when_slskd_is_off_or_nobody_is_tracked(server):
    _check()
    _asked('flaky')
    app_state.state.settings['slskd']['enabled'] = False
    _check()
    assert server.calls == []


def test_nothing_is_ever_sent(server, alerts):
    _asked('flaky')
    server.add('flaky', 'In', SEED, 60)
    _check()
    server.add('flaky', 'Out', 'seed', 30)
    server.add('flaky', 'In', 'You are verified.', 29)
    _check()
    assert not [call for call in server.calls if call[0] == 'send']
    assert len(alerts) == 1


def test_slskd_down_changes_nothing_and_logs_once(server, alerts):
    _asked('flaky')
    server.add('flaky', 'In', SEED, 60)
    _check()
    server.down = True
    lines: list[str] = []
    sink = logger.add(lines.append, level='INFO', format='{message}')
    try:
        _check()
        _check()
    finally:
        logger.remove(sink)
    assert slskd_contacts.contacts.waiting('flaky')
    assert len([line for line in lines if 'messages' in line]) == 1
    server.down = False
    _check()
    assert len(alerts) == 1


# ── starting over with who got a reply ─────────────────────────────────


def test_reply_typed_in_slskd_starts_fresh(server, alerts):
    _asked('flaky', _song('s1'), _song('s2'))
    _failed(_song('s1'))
    _failed(_song('other'))
    server.add('flaky', 'In', SEED, 60)
    _check()
    file = {'username': 'flaky', 'filename': 'a.mp3'}
    other = {'username': 'else', 'filename': 'b.mp3'}
    for row in (file, other):
        slskd.remember_failure(row['username'], row['filename'], None)
    assert slskd.order_by_past_failures([file, other]) == []

    server.add('flaky', 'Out', 'seed')
    _check()

    assert slskd.order_by_past_failures([file, other]) == [file]
    # Only the failed song they were asked for.
    assert app_state.state.downloader.started == ['s1']
    saved = app_state.state.pending_downloads.failed_rows()
    assert 'other' in {row.song_id for row in saved}
    assert slskd_contacts.contacts.songs('flaky') == []


def test_alert_without_songs_names_none(server, alerts):
    _asked('flaky')
    contacts = slskd_contacts.contacts
    contacts.songs_done('flaky', contacts.songs('flaky'))
    server.add('flaky', 'In', SEED, 60)
    _check()
    ((_event, _title, text),) = alerts
    assert SEED in text
    assert 'Asked for' not in text


def test_song_that_arrived_meanwhile_is_not_queued(server):
    _asked('flaky', _song('s1'))
    _failed(_song('s1'))
    app_state.state.download_jobs['s1']['status'] = 'done'
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    _check()
    assert app_state.state.downloader.started == []


def test_a_paused_queue_stays_paused(server):
    _asked('flaky', _song('s1'))
    _failed(_song('s1'))
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    queue_pause.pause()
    _check()
    assert app_state.state.downloader.started == []
    assert app_state.state.download_jobs['s1']['status'] == 'queued'
    rows = app_state.state.pending_downloads.rows()
    assert [row.song_id for row in rows] == ['s1']


def test_library_only_mode_starts_nothing(server):
    _asked('flaky', _song('s1'))
    _failed(_song('s1'))
    app_state.state.settings['library_only'] = True
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    _check()
    assert app_state.state.downloader.started == []
    assert len(app_state.state.pending_downloads.failed_rows()) == 1


def test_watch_song_is_tried_on_the_next_check(server):
    _asked('flaky', _song('s1'))
    now = datetime.now(timezone.utc)
    rows = [
        {
            'track_id': track,
            'first_failed_at': (now - timedelta(days=4)).isoformat(),
            'last_failed_at': (now - timedelta(minutes=5)).isoformat(),
        }
        for track in ('s1', 's9')
    ]
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    assert set(retry_backoff.waiting(rows)) == {'s1', 's9'}
    _check()
    assert set(retry_backoff.waiting(rows)) == {'s9'}


def test_song_another_way_brought_in_is_not_downloaded_again(server, tmp_path):
    # A watch fetched it: the failed job on the queue doesn't know.
    downloader = app_state.state.downloader
    downloader.download_dir = str(tmp_path)
    (tmp_path / 'Light.mp3').write_bytes(b'x' * 64)
    downloader.files['s1'] = 'Light.mp3'
    _asked('flaky', _song('s1'), _song('s2'))
    _failed(_song('s1'))
    _failed(_song('s2'))
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    _check()
    assert downloader.started == ['s2']


def test_song_still_running_at_the_reply_is_tried_again_once(server):
    _asked('flaky', _song('s1'), ago=100)
    job_id = download_service.register_job(_song('s1'), status='downloading')
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    _check()
    _check()
    started = app_state.state.downloader.started
    assert started == []

    # The request from before the reply ran out of time.
    app_state.state.download_jobs.pop(job_id)
    _failed(_song('s1'))
    file = {'username': 'flaky', 'filename': 'a.mp3'}
    slskd.remember_failure('flaky', 'a.mp3', None)
    _check()
    assert started == ['s1']
    assert slskd.order_by_past_failures([file]) == [file]

    app_state.state.download_jobs.pop(job_id, None)
    _failed(_song('s1'))
    _check()
    assert started == ['s1']


def test_song_still_running_that_arrives_is_left_alone(server):
    _asked('flaky', _song('s1'), ago=100)
    job_id = download_service.register_job(_song('s1'), status='downloading')
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    _check()
    app_state.state.download_jobs[job_id]['status'] = 'done'
    _check()
    assert app_state.state.downloader.started == []
    assert slskd_contacts.contacts.again() == {}


def test_watch_song_still_running_at_the_reply_gets_another_try(
    server, monkeypatch
):
    # No job on the queue says how it goes: it is given time to fail.
    _asked('flaky', _song('s1'), ago=100)
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    _check()
    failed = {
        'track_id': 's1',
        'first_failed_at': (
            datetime.now(timezone.utc) - timedelta(days=4)
        ).isoformat(),
        'last_failed_at': datetime.now(timezone.utc).isoformat(),
    }
    assert set(retry_backoff.waiting([failed])) == {'s1'}
    _check()
    assert set(retry_backoff.waiting([failed])) == {'s1'}
    monkeypatch.setattr(slskd_messages, 'SETTLED_AFTER', timedelta(0))
    _check()
    assert set(retry_backoff.waiting([failed])) == set()


def test_song_asked_for_during_the_fresh_start_is_kept(server):
    _asked('flaky', _song('s1'))
    contacts = slskd_contacts.contacts
    read = contacts.songs('flaky')
    _asked('flaky', _song('s2'))
    contacts.songs_done('flaky', read)
    assert [s['song_id'] for s in contacts.songs('flaky')] == ['s2']


def test_sent_reply_is_sent_whatever_happens_after(server, monkeypatch):
    _asked('flaky')
    server.add('flaky', 'In', SEED, 60)
    _check()

    async def broken(username):
        raise RuntimeError('boom')

    monkeypatch.setattr(slskd_messages, 'start_fresh', broken)
    assert asyncio.run(slskd_messages.reply('flaky', 'seed')) == 0


def test_reply_does_not_wait_for_every_chat(server, monkeypatch):
    _asked('slow')
    _asked('flaky')
    server.add('slow', 'In', SEED, 60)
    server.add('flaky', 'In', SEED, 60)
    reading, go_on = threading.Event(), threading.Event()
    conversations = server.conversations

    def slow_conversations():
        reading.set()
        go_on.wait(5)
        return conversations()

    monkeypatch.setattr(server, 'conversations', slow_conversations)

    async def both():
        check = asyncio.create_task(slskd_messages.check_once())
        await asyncio.to_thread(reading.wait, 5)
        try:
            sent = await asyncio.wait_for(
                slskd_messages.reply('flaky', 'seed'), 2
            )
        finally:
            go_on.set()
            await check
        return sent

    assert asyncio.run(both()) == 0
    assert not slskd_contacts.contacts.waiting('flaky')


def _unreliable() -> list[str]:
    return [row['username'] for row in slskd_peers.rows()]


def test_reply_takes_them_off_the_unreliable_list(server):
    _asked('flaky')
    server.add('flaky', 'In', SEED, 60)
    _check()
    slskd_peers.stalled('flaky')
    slskd_peers.stalled('slow')
    assert asyncio.run(slskd_messages.reply('flaky', 'seed')) == 0
    assert _unreliable() == ['slow']


def test_who_starts_to_wait_is_not_unreliable(server, alerts):
    # Their file didn't come because of the question they asked.
    _asked('flaky')
    slskd_peers.stalled('flaky')
    slskd.remember_failure('flaky', 'a.mp3', None)
    server.add('flaky', 'In', SEED, 60)
    _check()
    assert _unreliable() == []
    # What failed isn't asked for again before they got their reply.
    file = {'username': 'flaky', 'filename': 'a.mp3'}
    assert slskd.order_by_past_failures([file]) == []


def test_request_from_before_the_reply_leaves_no_mark(server):
    _asked('flaky', _song('s1'), ago=100)
    job_id = download_service.register_job(_song('s1'), status='downloading')
    server.add('flaky', 'In', SEED, 60)
    server.add('flaky', 'Out', 'seed', 5)
    _check()
    slskd_peers.stalled('flaky')
    # Another source had the song.
    app_state.state.download_jobs[job_id]['status'] = 'done'
    _check()
    assert _unreliable() == []
    assert app_state.state.downloader.started == []
