"""The weekly summary notification."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from downtify.downloads.log import DownloadLog
from downtify.downloads.queue import PendingDownloads, QueuePause
from downtify.integrations import notifications
from downtify.integrations.notifications import Dispatcher
from downtify.monitor import core as monitor
from downtify.monitor import watch_reads
from downtify.services import state as app_state
from downtify.services import weekly_summary

NOW = datetime(2026, 12, 21, 9, 5, tzinfo=timezone.utc)  # a Monday


def _cfg(events=('weekly_summary',), **extra):
    return notifications.effective({
        'enabled': True,
        'channels': {
            'webhook': {
                'enabled': True,
                'url': 'https://example.com/hook',
                'events': list(events),
                'known_events': list(notifications.EVENTS),
            }
        },
        **extra,
    })


@pytest.fixture
def world(tmp_path, monkeypatch):
    state = app_state.state
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    monkeypatch.setattr(state, 'monitor_db', db)
    monkeypatch.setattr(
        state, 'download_log', DownloadLog(tmp_path / 'library.db')
    )
    monkeypatch.setattr(
        state, 'pending_downloads', PendingDownloads(tmp_path / 'library.db')
    )
    monkeypatch.setattr(weekly_summary, 'queue_pause', QueuePause())
    monkeypatch.setattr(
        weekly_summary.cookie_refresh, 'bound_store', lambda: None
    )
    monkeypatch.setattr(watch_reads, 'reads', watch_reads.WatchReads())
    dispatcher = Dispatcher()
    dispatcher.configure(_cfg())
    monkeypatch.setattr(weekly_summary, 'dispatcher', dispatcher)
    return db


def _tick(now):
    return asyncio.run(weekly_summary.tick(now))


def test_it_is_off_until_a_channel_ticks_it():
    saved = notifications.effective({
        'channels': {'discord': {'enabled': True, 'events': ['memory']}}
    })
    assert 'weekly_summary' in notifications.EVENTS
    assert 'weekly_summary' not in saved['channels']['discord']['events']
    fresh = notifications.effective({})
    assert 'weekly_summary' not in fresh['channels']['discord']['events']


def test_the_day_and_hour_are_checked():
    cfg = _cfg(summary_day=6, summary_hour=23)
    assert (cfg['summary_day'], cfg['summary_hour']) == (6, 23)
    for bad in (7, -1, '3', None, True):
        assert _cfg(summary_day=bad)['summary_day'] == 0
    merged = notifications.merge_update(cfg, {'summary_hour': 8})
    assert (merged['summary_day'], merged['summary_hour']) == (6, 8)


def test_the_latest_slot():
    monday = NOW.replace(minute=0)
    assert weekly_summary.last_slot(0, 9, NOW) == monday
    assert weekly_summary.last_slot(0, 10, NOW) == (
        monday.replace(hour=10) - timedelta(days=7)
    )
    assert weekly_summary.last_slot(6, 9, NOW) == monday - timedelta(days=1)


def test_it_goes_out_once_a_week(world):
    # Turned on just after the hour: nothing now, the next one counts.
    assert _tick(NOW) is False
    assert _tick(NOW + timedelta(minutes=1)) is False
    week = NOW + timedelta(days=7)
    assert _tick(week - timedelta(hours=1)) is False
    assert _tick(week) is True
    assert _tick(week + timedelta(minutes=1)) is False


def test_a_server_that_was_off_sends_it_late_but_not_days_late(world):
    _tick(NOW)
    assert _tick(NOW + timedelta(days=7, hours=20)) is True
    assert _tick(NOW + timedelta(days=16)) is False


def test_nothing_happens_while_nobody_listens(world, monkeypatch):
    weekly_summary.dispatcher.configure(_cfg(events=()))
    _tick(NOW)
    assert _tick(NOW + timedelta(days=7)) is False


def test_what_it_says(world):
    state = app_state.state
    for provider, days in (
        ('slskd', 1),
        ('slskd', 2),
        ('youtube-music', 6),
        ('youtube-music', 8),
    ):
        state.download_log.record(
            'completed',
            provider=provider,
            size=700 * 1024**2,
            at=NOW - timedelta(days=days),
        )
    state.download_log.record('failed', at=NOW - timedelta(days=1))
    watch = world.add_playlist('p1', 'Metal', 'https://example.com', 60)
    for track, outcome in (
        ('a', 'downloaded'),
        ('b', 'downloaded'),
        ('c', 'linked'),
    ):
        world.history.record_added(
            watch.id, track, f'{track}.mp3', outcome=outcome
        )
    world.history.record_failure(
        watch.id,
        {'song_id': 'd', 'name': 'D', 'artists': ['X']},
        RuntimeError('no match'),
    )
    for _ in range(watch_reads.ALERT_AFTER):
        watch_reads.note_failure(watch, 'HTTP 404')

    message = weekly_summary.build(NOW)
    fields = dict(message.fields)

    assert message.text.startswith('3 new songs')
    assert fields['New songs'] == '3 (Soulseek 2, YouTube Music 1), 2.1 GB'
    assert fields['From watches'] == 'Metal: 2'
    assert fields['Still missing'] == '1'
    assert fields['Needs you'] == "Watches that can't be read: Metal"
    assert message.level == 'warning'


def test_a_quiet_week_still_says_so(world):
    message = weekly_summary.build(NOW)
    assert dict(message.fields) == {
        'New songs': 'None',
        'Still missing': 'None',
        'Needs you': 'Nothing',
    }
    assert message.level == 'info'


@pytest.mark.parametrize(
    ('size', 'text'),
    [
        (5 * 1024**2, '5 MB'),
        (1536 * 1024**2, '1.5 GB'),
        (3 * 1024**4, '3.0 TB'),
        (0, '0 MB'),
    ],
)
def test_sizes(size, text):
    assert weekly_summary._size(size) == text


def test_only_the_channels_that_ticked_it_get_it(world, monkeypatch):
    monkeypatch.setattr(notifications, 'CHANNEL_GAP', 0)
    sent = []

    def answer(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={})

    async def scenario():
        dispatcher = weekly_summary.dispatcher
        transport = httpx.MockTransport(answer)
        async with httpx.AsyncClient(transport=transport) as client:
            dispatcher.post(weekly_summary.build(NOW))
            await dispatcher.tick(client)
            await dispatcher.tick(client)
            dispatcher.configure(_cfg(events=('memory',)))
            dispatcher.post(weekly_summary.build(NOW))
            await dispatcher.tick(client)

    asyncio.run(scenario())
    assert [body['event'] for body in sent] == ['weekly_summary']
