"""Notifications (downtify/integrations/notifications.py, discord_bot.py and
notification_routes.py), offline: HTTP goes to an httpx mock."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from downtify.downloads.queue import QueuePause
from downtify.integrations import discord_bot, notifications
from downtify.integrations.notifications import Dispatcher, Message, Task
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.web.routes import backups as backup_routes
from downtify.web.routes import notifications as notification_routes

WEBHOOK = 'https://discord.com/api/webhooks/1/secret-token'


def _cfg(**discord):
    ch = {'enabled': True, 'webhook_url': WEBHOOK, **discord}
    return notifications.effective({
        'enabled': True,
        'progress_seconds': 30,
        'channels': {'discord': ch},
    })


class Recorder:
    """An httpx transport that records every request."""

    def __init__(self, status=200):
        self.requests: list[httpx.Request] = []
        self.status = status
        self._next = 100

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self._next += 1
        return httpx.Response(self.status, json={'id': str(self._next)})

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self))

    def bodies(self):
        return [json.loads(r.content or b'{}') for r in self.requests]


@pytest.fixture(autouse=True)
def _no_gap(monkeypatch):
    monkeypatch.setattr(notifications, 'CHANNEL_GAP', 0)


def _dispatcher(cfg, tasks):
    d = Dispatcher()
    d.configure(cfg)
    d.register_source('fake', lambda: list(tasks))
    return d


def _run(coro):
    return asyncio.run(coro)


# ── settings ────────────────────────────────────────────────────────────


def test_off_by_default_and_nothing_configured():
    cfg = notifications.effective({})
    assert cfg['enabled'] is False
    assert all(not ch['enabled'] for ch in cfg['channels'].values())
    d = Dispatcher()
    d.configure(cfg)
    assert d.channels() == []


def test_bad_values_fall_back():
    cfg = notifications.effective({
        'enabled': 'yes',
        'progress_seconds': 7,
        'channels': {
            'discord': {
                'mode': 'telepathy',
                'channel_id': '12ab',
                'tasks': ['doctor', 'nope'],
                'allowed_users': '1, 2 x 3',
            }
        },
    })
    assert cfg['enabled'] is False
    assert cfg['progress_seconds'] == notifications.DEFAULT_PROGRESS_SECONDS
    discord = cfg['channels']['discord']
    assert discord['mode'] == 'webhook'
    assert not discord['channel_id']
    # Saved before the newer tasks existed: it follows them too.
    assert discord['tasks'] == ['doctor', *notifications._ADDED_TASKS]
    assert discord['allowed_users'] == '1 2 3'


def test_new_tasks_reach_old_channels_once_then_stay_as_saved():
    old = notifications.effective({
        'channels': {'ntfy': {'tasks': ['doctor', 'upgrade']}}
    })
    assert old['channels']['ntfy']['tasks'] == [
        'doctor',
        'upgrade',
        'loudness',
        'low_bitrate',
        'youtube_upgrade',
        'covers',
    ]
    assert old['channels']['ntfy']['known_tasks'] == list(notifications.TASKS)
    # Saved once the first new tasks existed: it gets only the later one.
    known = [t for t in notifications.TASKS if t != 'covers']
    later = notifications.effective({
        'channels': {'ntfy': {'tasks': ['doctor'], 'known_tasks': known}}
    })
    assert later['channels']['ntfy']['tasks'] == ['doctor', 'covers']
    # Unticked after that: it stays off.
    saved = notifications.effective({
        'channels': {
            'ntfy': {
                'tasks': ['doctor'],
                'known_tasks': list(notifications.TASKS),
            }
        }
    })
    assert saved['channels']['ntfy']['tasks'] == ['doctor']


def test_the_maintenance_event_is_on_by_default_also_for_old_channels():
    assert (
        'maintenance' in notifications._channel_defaults('discord')['events']
    )
    old = notifications.effective({
        'channels': {
            'discord': {
                'events': ['download_failed'],
                'known_events': ['download_failed', 'memory'],
            }
        }
    })
    assert 'maintenance' in old['channels']['discord']['events']


def test_public_hides_secrets_and_blank_keeps_them():
    cfg = _cfg(bot_token='bot-secret')
    shown = notifications.public(cfg)
    text = json.dumps(shown)
    assert 'secret-token' not in text
    assert 'bot-secret' not in text
    assert shown['channels']['discord']['webhook_url_set'] is True
    assert shown['channels']['discord']['bot_token_set'] is True

    kept = notifications.merge_update(
        cfg, {'channels': {'discord': {'webhook_url': '', 'mode': 'bot'}}}
    )
    assert kept['channels']['discord']['webhook_url'] == WEBHOOK
    assert kept['channels']['discord']['mode'] == 'bot'

    cleared = notifications.merge_update(
        cfg, {}, clear=('discord.bot_token', 'discord.mode')
    )
    assert not cleared['channels']['discord']['bot_token']
    assert cleared['channels']['discord']['mode'] == 'webhook'


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / notifications.FILE_NAME
    notifications.save(path, _cfg())
    assert notifications.load(path) == _cfg()
    assert notifications.load(tmp_path / 'missing.json')['enabled'] is False


# ── messages ────────────────────────────────────────────────────────────


def test_progress_bar():
    assert notifications.progress_bar(0, 0) == '…'
    assert notifications.progress_bar(5, 0) == '5'
    assert notifications.progress_bar(1, 4, width=4) == '▓░░░ 25% (1/4)'
    assert notifications.progress_bar(9, 4, width=4).startswith('▓▓▓▓ 100%')


def test_batch_message_groups_and_caps():
    one = notifications.batch_message('download_failed', [('A', 'why')])
    assert one.title == 'Download failed: A'
    assert one.level == 'error'
    many = notifications.batch_message(
        'download_failed', [(f'Song {i}', '') for i in range(13)]
    )
    assert many.title == '13 downloads failed'
    assert many.text.count('•') == notifications.BATCH_LINES
    assert '… and 3 more' in many.text


def test_youtube_cookies_event_is_on_by_default():
    assert 'youtube_cookies' in notifications.EVENTS
    ntfy = notifications.effective({})['channels']['ntfy']
    assert 'youtube_cookies' in ntfy['events']
    msg = notifications.batch_message(
        'youtube_cookies', [('Signed out', 'Upload a fresh cookies.txt')]
    )
    assert msg.title == 'YouTube cookies: Signed out'
    assert msg.level == 'warning'


# ── the dispatcher ──────────────────────────────────────────────────────


def test_task_lifecycle_edits_one_message():
    tasks = [Task('doctor:1', 'doctor', 'Doctor health check', 'running')]
    d = _dispatcher(_cfg(), tasks)
    rec = Recorder()

    async def go():
        async with rec.client() as client:
            await d.tick(client)  # started
            tasks[0] = Task(
                'doctor:1', 'doctor', 'Doctor health check', 'running', 5, 10
            )
            d._live[('discord', 'doctor:1')].sent_at -= 60
            await d.tick(client)  # progress: an edit
            tasks[0] = Task(
                'doctor:1',
                'doctor',
                'Doctor health check',
                'done',
                10,
                10,
                summary=[('Problems', '3')],
            )
            await d.tick(client)  # finished: settle + announce

    _run(go())
    methods = [r.method for r in rec.requests]
    # The running message is replaced by the result: one message per
    # task in the channel, and the result still notifies (an edit
    # wouldn't), instead of the edited message plus a second one.
    assert methods == ['POST', 'PATCH', 'DELETE', 'POST']
    assert rec.requests[1].url.path.endswith('/messages/101')
    assert rec.requests[2].url.path.endswith('/messages/101')
    embeds = [b['embeds'][0] for b in rec.bodies() if b]
    assert embeds[0]['title'] == 'Doctor health check: started'
    assert '50%' in embeds[1]['description']
    assert embeds[2]['title'] == 'Doctor health check: finished'
    assert embeds[2]['fields'][0] == {
        'name': 'Problems',
        'value': '3',
        'inline': True,
    }


def _start_then_fail(cfg, rec):
    tasks = [Task('r:1', 'ratings', 'Star ratings', 'running')]
    d = _dispatcher(cfg, tasks)

    async def go():
        async with rec.client() as client:
            await d.tick(client)  # started
            tasks[0] = Task(
                'r:1',
                'ratings',
                'Star ratings',
                'failed',
                error='Deezer is not answering',
            )
            await d.tick(client)  # failed

    _run(go())
    return d


def test_a_failed_task_leaves_one_message():
    rec = Recorder()
    _start_then_fail(_cfg(), rec)
    assert [r.method for r in rec.requests] == ['POST', 'DELETE', 'POST']
    assert rec.bodies()[2]['embeds'][0]['title'] == 'Star ratings: failed'


def test_without_the_end_message_the_running_one_is_settled():
    # "Failed" is not wanted: the running message is edited to show the
    # result, and nothing new is sent.
    rec = Recorder()
    _start_then_fail(_cfg(phases=['start']), rec)
    assert [r.method for r in rec.requests] == ['POST', 'PATCH']
    assert rec.bodies()[1]['embeds'][0]['title'] == 'Star ratings: failed'


def test_when_the_running_message_cant_be_removed_it_is_settled():
    # Someone deleted it by hand, or the bot may not delete: show the
    # result in it if possible, and announce it anyway.
    class NoDelete(Recorder):
        def __call__(self, request):
            if request.method == 'DELETE':
                self.requests.append(request)
                return httpx.Response(403, json={})
            return super().__call__(request)

    rec = NoDelete()
    d = _start_then_fail(_cfg(), rec)
    assert [r.method for r in rec.requests] == [
        'POST',
        'DELETE',
        'PATCH',
        'POST',
    ]
    assert d.errors() == {}


def test_bot_channel_deletes_through_the_channel_messages_route():
    rec = Recorder()
    _start_then_fail(
        _cfg(mode='bot', bot_token='bot-secret', channel_id='42'), rec
    )
    delete = rec.requests[1]
    assert delete.method == 'DELETE'
    assert delete.url.path == '/api/v10/channels/42/messages/101'
    assert delete.headers['Authorization'] == 'Bot bot-secret'


def test_progress_is_rate_limited():
    tasks = [Task('t:1', 'doctor', 'Doctor', 'running', 1, 100)]
    d = _dispatcher(_cfg(), tasks)
    rec = Recorder()

    async def go():
        async with rec.client() as client:
            await d.tick(client)
            for done in range(2, 20):
                tasks[0] = Task(
                    't:1', 'doctor', 'Doctor', 'running', done, 100
                )
                await d.tick(client)

    _run(go())
    # Only the start: every later change came within progress_seconds.
    assert [r.method for r in rec.requests] == ['POST']


def test_jobs_finished_before_start_are_not_announced():
    tasks = [Task('t:old', 'doctor', 'Doctor', 'done')]
    d = _dispatcher(_cfg(), tasks)
    rec = Recorder()

    async def go():
        async with rec.client() as client:
            await d.tick(client)
            await d.tick(client)

    _run(go())
    assert rec.requests == []


def test_filters_per_channel():
    cfg = _cfg(tasks=['ratings'], phases=['finish'])
    tasks = [Task('d:1', 'doctor', 'Doctor', 'running')]
    d = _dispatcher(cfg, tasks)
    rec = Recorder()

    async def go():
        async with rec.client() as client:
            await d.tick(client)
            tasks[0] = Task('d:1', 'doctor', 'Doctor', 'failed', error='x')
            await d.tick(client)

    _run(go())
    assert rec.requests == []


def test_events_are_grouped_then_sent():
    d = _dispatcher(_cfg(), [])
    rec = Recorder()
    for i in range(3):
        d.emit('download_failed', f'Song {i}', 'No match')
    d.emit('download_done', 'Not wanted')  # not in the default events

    async def go():
        async with rec.client() as client:
            await d.tick(client)  # still gathering
            assert rec.requests == []
            await d.tick(client, flush=True)

    _run(go())
    assert len(rec.requests) == 1
    assert rec.bodies()[0]['embeds'][0]['title'] == '3 downloads failed'


def test_emit_while_off_queues_nothing():
    d = Dispatcher()
    d.emit('download_failed', 'Song')
    assert d._pending == {}


def test_short_task_report():
    d = _dispatcher(_cfg(), [])
    rec = Recorder()
    d.task_finished('backup', 'Backup', summary=[('Songs', '12')])

    async def go():
        async with rec.client() as client:
            await d.tick(client)

    _run(go())
    assert rec.bodies()[0]['embeds'][0]['title'] == 'Backup: finished'


def test_send_failure_is_recorded_without_the_url():
    d = _dispatcher(_cfg(), [])
    rec = Recorder(status=404)
    d.emit('download_failed', 'Song')

    async def go():
        async with rec.client() as client:
            await d.tick(client, flush=True)

    _run(go())
    assert d.errors() == {'discord': 'Discord answered HTTP 404'}
    assert 'secret' not in json.dumps(d.errors())


def test_non_editable_channel_gets_quarters():
    cfg = notifications.effective({
        'enabled': True,
        'progress_seconds': 30,
        'channels': {
            'ntfy': {
                'enabled': True,
                'topic': 'downtify-test',
                'phases': ['progress'],
            }
        },
    })
    tasks = [Task('u:1', 'upgrade', 'Library upgrade', 'running', 0, 100)]
    d = _dispatcher(cfg, tasks)
    rec = Recorder()

    async def go():
        async with rec.client() as client:
            await d.tick(client)
            for done in (10, 30, 35, 60, 99):
                tasks[0] = Task(
                    'u:1', 'upgrade', 'Library upgrade', 'running', done, 100
                )
                d._live[('ntfy', 'u:1')].sent_at -= 60
                await d.tick(client)

    _run(go())
    # 30 -> first quarter, 60 -> second, 99 -> third.
    assert len(rec.requests) == 3
    body = rec.bodies()[0]
    assert body['topic'] == 'downtify-test'
    assert str(rec.requests[0].url) == 'https://ntfy.sh'


@pytest.mark.parametrize(
    ('name', 'ch', 'url', 'header'),
    [
        (
            'gotify',
            {'server': 'https://gotify.example', 'token': 'tok'},
            'https://gotify.example/message',
            ('x-gotify-key', 'tok'),
        ),
        (
            'webhook',
            {'url': 'https://apprise.example/notify/k'},
            'https://apprise.example/notify/k',
            None,
        ),
        (
            'ntfy',
            {'topic': 't', 'token': 'tk', 'server': 'https://n.example/'},
            'https://n.example',
            ('authorization', 'Bearer tk'),
        ),
    ],
)
def test_other_channels(name, ch, url, header):
    cfg = notifications.effective({'channels': {name: ch}})['channels'][name]
    rec = Recorder()
    msg = Message(title='T', text='x', level='error', event='download_failed')

    async def go():
        async with rec.client() as client:
            await notifications.make_channel(name, cfg).send(client, msg)

    _run(go())
    request = rec.requests[0]
    assert str(request.url) == url
    if header:
        assert request.headers[header[0]] == header[1]
    if name == 'webhook':
        body = rec.bodies()[0]
        assert body['title'] == 'T'
        assert body['type'] == 'failure'
        assert body['body'] == 'x'


def test_bot_channel_posts_to_the_channel():
    cfg = _cfg(mode='bot', bot_token='bot-secret', channel_id='42')
    d = _dispatcher(cfg, [])
    rec = Recorder()
    d.emit('new_releases', 'Artist', 'Album')

    async def go():
        async with rec.client() as client:
            await d.tick(client, flush=True)

    _run(go())
    request = rec.requests[0]
    assert request.url.path == '/api/v10/channels/42/messages'
    assert request.headers['authorization'] == 'Bot bot-secret'


# ── the Discord bot ─────────────────────────────────────────────────────


def test_refusal_rules():
    inter = {'channel_id': '1', 'member': {'user': {'id': '7'}}}
    assert discord_bot.refusal(inter, '1', set()) is None
    assert discord_bot.refusal(inter, '2', set())
    assert discord_bot.refusal(inter, '1', {'8'})
    assert discord_bot.refusal(inter, '1', {'7'}) is None


def test_invite_url_has_commands_scope():
    url = discord_bot.invite_url('123')
    assert 'client_id=123' in url
    assert 'applications.commands' in url


class FakeSocket:
    """Plays a gateway session: HELLO, READY, one command, then closes."""

    def __init__(self, events):
        self.events = [json.dumps(e) for e in events]
        self.sent = []
        self.close_code = 1000

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def recv(self):
        return self.events.pop(0)

    async def send(self, data):
        self.sent.append(json.loads(data))

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.events:
            raise StopAsyncIteration
        return self.events.pop(0)


def test_bot_session_registers_and_answers():
    command = {
        'op': 0,
        's': 2,
        't': 'INTERACTION_CREATE',
        'd': {
            'id': '9',
            'token': 'itoken',
            'type': 2,
            'channel_id': '42',
            'data': {'name': 'help'},
        },
    }
    ready = {
        'op': 0,
        's': 1,
        't': 'READY',
        'd': {'application': {'id': '555'}, 'user': {'username': 'dt'}},
    }
    sock = FakeSocket([
        {'op': 10, 'd': {'heartbeat_interval': 60000}},
        ready,
        command,
    ])
    rec = Recorder()
    bot = discord_bot.DiscordBot(
        lambda name, opts: Message(title=f'answer {name}'),
        connect=lambda url: sock,
    )
    bot._channel_id = '42'

    async def go():
        async with rec.client() as client:
            return await bot._session(client, 'bot-secret')

    assert _run(go()) is None
    identify = sock.sent[0]
    assert identify['op'] == 2
    assert identify['d']['intents'] == 0
    assert bot.state == 'connected'
    assert bot.status()['invite_url']
    paths = [r.url.path for r in rec.requests]
    assert paths == [
        '/api/v10/applications/555/commands',
        '/api/v10/interactions/9/itoken/callback',
    ]
    names = {c['name'] for c in rec.bodies()[0]}
    assert {'status', 'progress', 'queue', 'help', 'lyrics'} <= names
    reply = rec.bodies()[1]
    assert reply['type'] == discord_bot.REPLY
    assert reply['data']['embeds'][0]['title'] == 'answer help'


def test_rejected_token_is_fatal():
    sock = FakeSocket([{'op': 10, 'd': {'heartbeat_interval': 60000}}])
    sock.close_code = 4004
    bot = discord_bot.DiscordBot(
        lambda n, o: Message(title='x'), connect=lambda url: sock
    )

    async def go():
        async with Recorder().client() as client:
            return await bot._session(client, 'bad')

    assert _run(go()) == 'Discord rejected the bot token'


def test_apply_starts_and_stops_only_when_asked():
    bot = discord_bot.DiscordBot(lambda n, o: Message(title='x'))
    started = []

    async def fake_run(token):
        started.append(token)
        await asyncio.sleep(3600)

    bot._run = fake_run

    async def go():
        bot.apply(_cfg())  # webhook mode: no bot
        assert bot._task is None
        bot.apply(_cfg(mode='bot', bot_token='tok', channel_id='1'))
        await asyncio.sleep(0)
        assert started == ['tok']
        bot.apply(_cfg(mode='bot', bot_token='tok', channel_id='1'))
        await asyncio.sleep(0)
        assert started == ['tok']  # same token: left running
        bot.apply(notifications.effective({}))
        assert bot.state == 'off'
        await bot.stop()

    _run(go())


# ── sources and answers ─────────────────────────────────────────────────


def test_doctor_source_reads_the_job(monkeypatch):
    job = {
        'id': 'abc',
        'kind': 'health',
        'state': 'running',
        'progress': {'done': 3, 'total': 9, 'step': 'library'},
    }
    monkeypatch.setattr(notification_routes.doctor_routes, '_job', job)
    (task,) = notification_routes.doctor_tasks()
    assert task.key == 'doctor:abc'
    assert task.title == 'Doctor health check'
    assert (task.state, task.done, task.total, task.step) == (
        'running',
        3,
        9,
        'Reading the library',
    )
    assert task.step_key == 'library'
    job.update(state='failed', error={'code': 'x', 'message': 'boom'})
    (task,) = notification_routes.doctor_tasks()
    assert (task.state, task.error) == ('failed', 'boom')


def test_summary_fields():
    fields = notification_routes.summary_fields({
        'rated': 12,
        'skipped': 3,
        'changes': [1, 2],
        'problems': [1, 2, 3],
        'preview': True,
    })
    assert ('Rated', '12') in fields
    assert ('Problems', '3') in fields
    assert all(label != 'Preview' for label, _v in fields)


def test_ratings_summary_is_a_library_breakdown():
    fields = notification_routes.ratings_summary({
        'total': 70_067,
        'rated': 20_096,
        'skipped': 45_112,
        'skipped_by': {
            'already_rated': 40_000,
            'starred': 0,
            'resumed': 5_100,
            'removed': 12,
        },
        'not_found': 4_859,
    })
    assert fields == [
        ('Rated', '20,096 (28.7%)'),
        ('Already had stars', '40,000 (57.1%)'),
        ('Done before a restart', '5,100 (7.3%)'),
        ('Left the library', '12 (<0.1%)'),
        ('Not found on Deezer', '4,859 (6.9%)'),
        ('Library', '70,067 songs'),
    ]


def test_ratings_summary_without_reasons_and_in_preview():
    fields = notification_routes.ratings_summary(
        {'total': 0, 'rated': 2, 'skipped': 3, 'not_found': 0},
        preview=True,
    )
    assert fields == [
        ('Would rate', '2'),
        ('Skipped', '3'),
        ('Library', '0 songs'),
    ]


def test_ratings_source_shows_the_breakdown(monkeypatch):
    job = {
        'id': 'r1',
        'state': 'done',
        'preview': False,
        'progress': {'done': 4, 'total': 4, 'step': 'rating'},
        'result': {
            'total': 4,
            'rated': 1,
            'skipped': 3,
            'skipped_by': {'already_rated': 3},
            'not_found': 0,
        },
    }
    monkeypatch.setattr(
        notification_routes.navidrome_ratings_routes, '_job', job
    )
    (task,) = notification_routes.ratings_tasks()
    assert task.summary == [
        ('Rated', '1 (25.0%)'),
        ('Already had stars', '3 (75.0%)'),
        ('Library', '4 songs'),
    ]


def test_upgrade_source_splits_scan_and_run(monkeypatch):
    class Runner:
        def __init__(self, status):
            self._status = status

        def status(self):
            return self._status

    run = {'id': 4, 'categories': ['artwork', 'lyrics']}
    scanning = {'state': 'scanning', 'run': run, 'scan': {'scanned': 5}}
    monkeypatch.setattr(app_state.state, 'upgrade_runner', Runner(scanning))
    (scan,) = notification_routes.upgrade_tasks()
    assert scan.key == 'upgrade:4:scan'
    assert scan.title == 'Library upgrade (cover art, lyrics) scan'
    running = {
        'state': 'running',
        'run': run,
        'counts': {'total': 10, 'finished': 4, 'completed': 3},
        'lyrics': {'added': 2},
    }
    monkeypatch.setattr(app_state.state, 'upgrade_runner', Runner(running))
    scan, work = notification_routes.upgrade_tasks()
    assert scan.state == 'done'
    assert (work.state, work.done, work.total) == ('running', 4, 10)
    assert ('Lyrics added', '2') in work.summary


def _upgrade_runner(monkeypatch, status):
    runner = type('R', (), {'status': lambda self: status})()
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)


def test_a_crashed_upgrade_scan_fails_instead_of_stopping(monkeypatch):
    run = {'id': 4, 'categories': ['artwork']}
    _upgrade_runner(
        monkeypatch,
        {
            'state': 'cancelled',
            'run': run,
            'counts': {},
            'scan_error': 'database is locked',
        },
    )
    (scan,) = notification_routes.upgrade_tasks()
    assert (scan.state, scan.error) == ('failed', 'database is locked')
    _upgrade_runner(
        monkeypatch, {'state': 'cancelled', 'run': run, 'counts': {}}
    )
    scan, work = notification_routes.upgrade_tasks()
    assert (scan.state, work.state) == ('stopped', 'stopped')


def test_an_upgrade_whose_last_step_failed_is_reported_failed(monkeypatch):
    run = {'id': 4, 'categories': ['audio']}
    _upgrade_runner(
        monkeypatch,
        {
            'state': 'paused',
            'run': run,
            'counts': {'total': 3, 'finished': 3},
            'finalization_error': 'Deemix import failed',
        },
    )
    _scan, work = notification_routes.upgrade_tasks()
    assert (work.state, work.error) == ('failed', 'Deemix import failed')


def test_the_new_tasks_have_discord_progress_answers(monkeypatch):
    monkeypatch.setattr(app_state.state, 'loudness_analyzer', None)
    msg = notification_routes.answer('progress', {'task': 'loudness'})
    assert msg.title == 'No loudness scan yet.'
    for task in ('low_bitrate', 'youtube_upgrade'):
        msg = notification_routes.answer('progress', {'task': task})
        assert not msg.title.startswith('Pick a task')


def test_help_and_unknown_progress():
    assert '/status' in notification_routes.answer('help', {}).text
    assert notification_routes.answer(
        'progress', {'task': 'x'}
    ).title.startswith('Pick a task')


def test_queue_answer(monkeypatch):
    jobs = {
        'a': {'status': 'downloading', 'progress': 40, 'song': {'name': 'A'}},
        'b': {'status': 'queued', 'song': {}},
        'c': {'status': 'error', 'song': {}},
    }
    monkeypatch.setattr(app_state.state, 'download_jobs', jobs)
    msg = notification_routes.answer('queue', {})
    fields = dict(msg.fields)
    assert fields['Downloading'] == '1'
    assert fields['Waiting'] == '1'
    assert fields['Failed'] == '1'
    assert '40%' in msg.text


@pytest.mark.parametrize(
    ('paused', 'focus', 'title'),
    [
        (False, False, 'Download queue'),
        (True, False, 'Download queue (paused)'),
        (False, True, 'Download queue (Focus mode)'),
        (True, True, 'Download queue (Focus mode)'),
    ],
)
def test_queue_answer_says_what_holds_the_queue(
    monkeypatch, paused, focus, title
):
    monkeypatch.setattr(app_state.state, 'download_jobs', {})
    monkeypatch.setattr(app_state.state, 'upgrade_runner', None)
    pause = QueuePause()
    if paused:
        pause.pause()
    if focus:
        pause.focus_on()
    monkeypatch.setattr(download_service, 'queue_pause', pause)
    assert notification_routes.answer('queue', {}).title == title


# ── the routes ──────────────────────────────────────────────────────────


@pytest.fixture
def routes(tmp_path, monkeypatch):
    monkeypatch.setattr(app_state.state, 'settings_path', tmp_path / 's.json')
    d = Dispatcher()
    monkeypatch.setattr(notification_routes, 'dispatcher', d)
    return d


def test_save_never_returns_secrets(routes, tmp_path):
    body = notification_routes.SaveRequest(
        settings={
            'enabled': True,
            'channels': {'discord': {'enabled': True, 'webhook_url': WEBHOOK}},
        }
    )
    view = _run(notification_routes.notifications_save(body))
    assert 'secret-token' not in json.dumps(view)
    assert view['settings']['channels']['discord']['webhook_url_set'] is True
    saved = json.loads((tmp_path / notifications.FILE_NAME).read_text())
    assert saved['channels']['discord']['webhook_url'] == WEBHOOK
    # Saving again without the secret keeps it.
    body = notification_routes.SaveRequest(
        settings={'channels': {'discord': {'webhook_url': ''}}}
    )
    _run(notification_routes.notifications_save(body))
    assert routes.cfg['channels']['discord']['webhook_url'] == WEBHOOK


def test_test_route_uses_unsaved_values(routes, monkeypatch):
    sent = []

    async def fake_test(name, ch):
        sent.append((name, ch['topic']))

    monkeypatch.setattr(routes, 'test', fake_test)
    body = notification_routes.TestRequest(channel={'topic': 'mine'})
    assert _run(notification_routes.notifications_test('ntfy', body)) == {
        'ok': True
    }
    assert sent == [('ntfy', 'mine')]


def test_test_route_reports_failure(routes):
    body = notification_routes.TestRequest(channel={})
    with pytest.raises(notification_routes.HTTPException) as err:
        _run(notification_routes.notifications_test('gotify', body))
    assert err.value.status_code == 400
    with pytest.raises(notification_routes.HTTPException) as err:
        _run(notification_routes.notifications_test('pigeon', body))
    assert err.value.status_code == 404


def test_health_summary_counts_what_was_found():
    result = {
        'slskd': {'leftovers': 3},
        'duplicates': {
            'totals': {'exact': {'groups': 2}, 'likely': {'groups': 1}}
        },
        'playlists': {'groups': [{}, {}]},
        'relinked': {'songs': 5},
    }
    assert notification_routes.health_summary(result) == [
        ('slskd leftovers', '3'),
        ('Duplicate songs', '3'),
        ('Duplicate playlists', '2'),
        ('Songs to relink', '5'),
    ]
    assert notification_routes.health_summary(None) == []


def test_a_conversion_reads_as_one(monkeypatch):
    job = {
        'id': 'conv',
        'kind': 'convert',
        'state': 'running',
        'progress': {'done': 40, 'total': 1697, 'step': 'convert'},
    }
    monkeypatch.setattr(notification_routes.doctor_routes, '_job', job)
    (task,) = notification_routes.doctor_tasks()
    assert task.title == 'Doctor: convert to MP3'
    assert task.step == 'Converting files'

    job.update(
        state='done',
        result={
            'converted': [{'file': 'a.flac'}] * 3,
            'failed': [{'file': 'b.flac', 'error': 'convert_failed'}],
            'left': 0,
            'bytes_before': 3_000_000_000,
            'bytes_after': 1_000_000_000,
        },
    )
    (task,) = notification_routes.doctor_tasks()
    assert task.summary == [
        ('Converted', '3'),
        ('Failed', '1'),
        ('Space saved', '2.0 GB'),
    ]


def test_a_format_scan_says_what_it_found(monkeypatch):
    job = {
        'id': 'scan',
        'kind': 'formats',
        'state': 'done',
        'result': {
            'count': 1697,
            'bytes': 35_300_000_000,
            'estimated': 11_400_000_000,
            'leftovers': 141,
        },
    }
    monkeypatch.setattr(notification_routes.doctor_routes, '_job', job)
    (task,) = notification_routes.doctor_tasks()
    assert task.title == 'Doctor: find formats to convert'
    assert task.summary == [
        ('Files', '1,697'),
        ('Size', '35.3 GB'),
        ('As MP3', 'about 11.4 GB'),
        ('In slskd’s folder', '141'),
    ]


def test_failed_lists_are_counted():
    fields = notification_routes.summary_fields({'failed': [1, 2]})
    assert ('Failed', '2') in fields


def test_successful_backup_sends_nothing(monkeypatch):
    calls = []
    monkeypatch.setattr(
        backup_routes.notifications,
        'task_finished',
        lambda *a, **kw: calls.append((a, kw)),
    )
    monkeypatch.setattr(backup_routes, '_make', object)
    _run(backup_routes.back_up('auto'))
    assert calls == []


def test_failed_backup_is_reported(monkeypatch):
    calls = []
    monkeypatch.setattr(
        backup_routes.notifications,
        'task_finished',
        lambda *a, **kw: calls.append((a, kw)),
    )

    def boom():
        raise OSError('disk full')

    monkeypatch.setattr(backup_routes, '_make', boom)
    try:
        _run(backup_routes.back_up('auto'))
    except OSError:
        pass
    assert calls == [
        (('backup', 'Backup'), {'failed': True, 'error': 'disk full'})
    ]


def test_maintenance_tasks_says_which_sources_failed(monkeypatch):
    def broken():
        raise RuntimeError('boom')

    monkeypatch.setattr(
        notification_routes,
        'MAINTENANCE_SOURCES',
        {
            'doctor': broken,
            'low_bitrate_replace': broken,
            'loudness': lambda: [],
        },
    )
    tasks = notification_routes.maintenance_tasks()
    assert list(tasks) == []
    # By task kind: the replacements are Low bitrate tasks.
    assert tasks.failed_kinds == {'doctor', 'low_bitrate'}


# ── Soulseek messages ───────────────────────────────────────────────────


def _sent(cfg, *events, **kwargs):
    d = _dispatcher(cfg, [])
    rec = Recorder()
    for title, text in events:
        d.emit('slskd_message', title, text, **kwargs)

    async def go():
        async with rec.client() as client:
            await d.tick(client, flush=True)

    _run(go())
    return rec.bodies()


def _ntfy(**settings):
    return notifications.effective({
        'enabled': True,
        'channels': {'ntfy': {'enabled': True, 'topic': 'me'}},
        **settings,
    })


def test_slskd_message_is_on_by_default_also_for_old_channels():
    old = [e for e in notifications.EVENTS if e != 'slskd_message']
    cfg = _cfg(events=['download_failed'], known_events=old)
    assert cfg['channels']['discord']['events'] == [
        'download_failed',
        'slskd_message',
    ]


def test_long_message_is_kept_whole():
    text = 'word ' * 180 + 'end'
    (body,) = _sent(_cfg(), ('BadDaddy', text), limit=3500)
    embed = body['embeds'][0]
    assert embed['title'] == 'Soulseek message: BadDaddy'
    assert embed['description'] == text
    (body,) = _sent(_cfg(), ('BadDaddy', text))
    assert len(body['embeds'][0]['description']) == 300


def test_each_person_gets_their_own_message():
    bodies = _sent(_ntfy(), ('a', 'x' * 900), ('b', 'y' * 900), limit=3500)
    assert [b['title'][-1] for b in bodies] == ['a', 'b']
    assert [len(b['message']) for b in bodies] == [900, 900]


def test_message_text_is_literal_on_discord():
    text = '[free](http://evil.example) @everyone **b** `c`\n# d'
    (body,) = _sent(_cfg(), ('a_b_', text))
    embed = body['embeds'][0]
    assert embed['title'] == r'Soulseek message: a\_b\_'
    assert embed['description'] == (
        r'\[free\]\(http\://evil.example\) \@everyone \*\*b\*\* \`c\`'
        '\n' + r'\# d'
    )
    (body,) = _sent(_ntfy(), ('a_b_', text))
    assert body['message'] == text


def test_link_only_with_an_address():
    link = 'https://music.example/downtify/queue#slskd-messages'
    address = ' https://music.example/downtify/ '
    (body,) = _sent(_ntfy(address=address), ('a', 'hi'))
    assert body['message'] == f'hi\n{link}'
    cfg = notifications.merge_update(_cfg(), {'address': address})
    (body,) = _sent(cfg, ('a', 'hi'))
    assert body['embeds'][0]['url'] == link
    assert body['embeds'][0]['description'] == 'hi'
    (body,) = _sent(_cfg(), ('a', 'hi'))
    assert 'url' not in body['embeds'][0]


@pytest.mark.parametrize('bad', ['javascript:alert(1)', 'music.example', 7])
def test_bad_address_is_dropped(bad):
    assert not notifications.effective({'address': bad})['address']
