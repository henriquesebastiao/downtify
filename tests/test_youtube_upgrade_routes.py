"""Upgrade YouTube downloads in the background (the runner in
downtify/upgrade/youtube_upgrade.py and downtify/web/routes/youtube_upgrade.py):
starting needs slskd and the music trash, one file at a time, waiting for
Downtify's own downloads, Try again (and nothing else) retrying, resuming
after a restart and the nightly run.

slskd and the upgrade itself are faked; the store is a real SQLite file.
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from downtify.services import ownership
from downtify.services import state as app_state
from downtify.upgrade import youtube_upgrade as yu
from downtify.upgrade.youtube_store import YoutubeUpgradeStore
from downtify.web.routes import settings as settings_routes
from downtify.web.routes import youtube_upgrade as routes

ADMIN = 7
_REQUEST = Request({'type': 'http', 'headers': []})


def _entry(file: str) -> dict:
    return {
        'file': file,
        'title': file,
        'artist': 'Artist',
        'album': 'Album',
        'duration': 200.0,
        'bitrate': 320_000,
        'codec': 'mp3',
        'size': 1000,
        'content_key': f'key-{file}',
    }


class FakeUpgrade:
    """Stands in for :func:`upgrade_one`: records the files and how many
    ran at once; *outcomes* maps a file to its outcome (or exception)."""

    def __init__(self, outcomes=None):
        self.outcomes = outcomes or {}
        self.files: list[str] = []
        self.users: list[int] = []
        self.active = 0
        self.most = 0
        self.started = asyncio.Event()

    async def __call__(self, row, *, entry, settings, user_id, **_kwargs):
        self.started.set()
        self.active += 1
        self.most = max(self.most, self.active)
        try:
            await asyncio.sleep(0.01)
            self.files.append(row['file'])
            self.users.append(user_id)
            outcome = self.outcomes.get(row['file'])
            if isinstance(outcome, Exception):
                raise outcome
            return outcome or yu.Outcome(
                'upgraded', new_file='new/' + row['file']
            )
        finally:
            self.active -= 1


@pytest.fixture
def store(tmp_path):
    return YoutubeUpgradeStore(tmp_path / 'library.db')


@pytest.fixture
def setup(monkeypatch, store):
    """A fake app state with slskd and the trash on, three YouTube files,
    and a runner whose upgrade is faked."""

    library = {f: _entry(f) for f in ('a.mp3', 'b.mp3', 'c.mp3')}
    fake = SimpleNamespace(
        downloader=SimpleNamespace(
            slskd_settings={'enabled': True, 'base_url': 'x', 'api_key': 'y'}
        ),
        library_trash=object(),
        youtube_upgrade=store,
        file_providers=None,
        settings={},
    )
    monkeypatch.setattr(app_state, 'state', fake)
    monkeypatch.setattr(routes, 'admin_user', lambda request: ADMIN)
    upgrade = FakeUpgrade()
    announced = []
    runner = yu.Runner(
        store=lambda: app_state.state.youtube_upgrade,
        entries=lambda: library,
        providers=lambda entries: {f: 'youtube' for f in entries},
        settings=lambda: {'enabled': True},
        resolve=lambda file: None,
        upgrade=upgrade,
        can_analyse=lambda: False,
        announce=lambda: announced.append(1),
        spawn=lambda coro, name: asyncio.get_running_loop().create_task(coro),
        downloads_busy=lambda: False,
        downloads_paused=lambda: False,
        pause=0,
    )
    monkeypatch.setattr(yu, '_runner', runner)
    return SimpleNamespace(
        state=fake,
        store=store,
        runner=runner,
        upgrade=upgrade,
        announced=announced,
        library=library,
    )


async def _finish(runner):
    if runner.task is not None:
        await runner.task


def test_start_requires_slskd_and_trash(setup):
    setup.state.downloader.slskd_settings = {'enabled': False}
    with pytest.raises(HTTPException) as caught:
        asyncio.run(routes.youtube_upgrade_start(_REQUEST))
    assert caught.value.status_code == 409
    assert caught.value.detail == {'code': 'slskd_off'}

    setup.state.downloader.slskd_settings = {
        'enabled': True,
        'base_url': 'x',
        'api_key': 'y',
    }
    setup.state.library_trash = None
    with pytest.raises(HTTPException) as caught:
        asyncio.run(routes.youtube_upgrade_start(_REQUEST))
    assert caught.value.detail == {'code': 'trash_off'}
    assert setup.upgrade.files == []
    assert setup.store.get_state()['running'] == 0


def test_start_runs_files_one_at_a_time(setup):
    async def go():
        first = await routes.youtube_upgrade_start(_REQUEST)
        again = await routes.youtube_upgrade_start(_REQUEST)
        assert setup.store.get_state()['running'] == 1
        await _finish(setup.runner)
        return first, again

    first, again = asyncio.run(go())
    assert first['started'] is True
    assert again['started'] is False  # already going
    assert setup.upgrade.files == ['a.mp3', 'b.mp3', 'c.mp3']
    assert setup.upgrade.most == 1
    assert setup.upgrade.users == [ADMIN] * 3
    assert setup.store.counts() == {'upgraded': 3}
    assert setup.store.get('a.mp3')['new_file'] == 'new/a.mp3'
    assert len(setup.announced) == 3
    state = setup.store.get_state()
    assert state['running'] == 0
    assert state['user_id'] == ADMIN
    status = asyncio.run(routes.youtube_upgrade_status())
    assert status['running'] is False
    assert status['counts'] == {'upgraded': 3}
    assert status['analysing'] == {'done': 0, 'total': 0}
    assert status['waiting_for_downloads'] is False


def test_slskd_gets_half_a_minute_between_songs():
    assert yu.PAUSE_SECONDS == 30
    assert yu.DOWNLOADS_POLL_SECONDS == 15


def test_each_song_waits_for_the_downloads_to_finish(setup):
    busy = [True]
    seen = []

    def downloads_busy():
        return busy[0]

    setup.runner._downloads_busy = downloads_busy
    setup.runner._poll = 0.01

    async def go():
        setup.runner.start(ADMIN)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if setup.runner.waiting_for_downloads:
                break
        status = await routes.youtube_upgrade_status()
        seen.append((status['running'], status['waiting_for_downloads']))
        await asyncio.sleep(0.05)
        assert setup.upgrade.files == []  # nothing while downloads run
        busy[0] = False
        await _finish(setup.runner)

    asyncio.run(go())
    assert seen == [(True, True)]
    assert setup.upgrade.files == ['a.mp3', 'b.mp3', 'c.mp3']
    assert setup.runner.waiting_for_downloads is False


def test_stop_ends_the_wait_for_downloads_at_once(setup):
    setup.runner._downloads_busy = lambda: True
    setup.runner._poll = 60  # only Stop can end the wait in time

    async def go():
        setup.runner.start(ADMIN)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if setup.runner.waiting_for_downloads:
                break
        assert setup.runner.waiting_for_downloads
        await routes.youtube_upgrade_stop(_REQUEST)
        await asyncio.wait_for(_finish(setup.runner), 2)

    asyncio.run(go())
    assert setup.upgrade.files == []
    assert setup.store.counts() == {'waiting': 3}
    assert setup.runner.status()['waiting_for_downloads'] is False


def test_stop_ends_the_pause_between_songs_at_once(setup):
    setup.runner._pause = 60

    async def go():
        setup.runner.start(ADMIN)
        await setup.upgrade.started.wait()
        await asyncio.sleep(0.05)  # a.mp3 done, resting before b.mp3
        await routes.youtube_upgrade_stop(_REQUEST)
        await asyncio.wait_for(_finish(setup.runner), 2)

    asyncio.run(go())
    assert setup.upgrade.files == ['a.mp3']


def test_queued_or_downloading_jobs_count_as_busy(monkeypatch):
    from downtify.web.routes import low_bitrate as lb_routes  # noqa: PLC0415

    jobs = {'1': {'status': 'done'}, '2': {'status': 'failed'}}
    monkeypatch.setattr(
        app_state, 'state', SimpleNamespace(download_jobs=jobs)
    )
    monkeypatch.setattr(lb_routes, '_replacements', {})
    assert yu._default_downloads_busy() is False
    jobs['3'] = {'status': 'queued'}
    assert yu._default_downloads_busy() is True
    jobs['3'] = {'status': 'downloading'}
    assert yu._default_downloads_busy() is True


@pytest.mark.parametrize('state', ['queued', 'downloading', 'replacing'])
def test_a_low_bitrate_replacement_counts_as_busy(monkeypatch, state):
    from downtify.web.routes import low_bitrate as lb_routes  # noqa: PLC0415

    # Its queue job may already read done while the copy is placed.
    monkeypatch.setattr(
        app_state,
        'state',
        SimpleNamespace(download_jobs={'j': {'status': 'done'}}),
    )
    monkeypatch.setattr(
        lb_routes, '_replacements', {'a.mp3': {'state': state}}
    )
    assert yu._default_downloads_busy() is True
    lb_routes._replacements['a.mp3']['state'] = 'done'
    assert yu._default_downloads_busy() is False


def test_a_busy_library_upgrade_counts_as_busy(monkeypatch):
    from downtify.web.routes import low_bitrate as lb_routes  # noqa: PLC0415

    busy = [True]
    runner = SimpleNamespace(busy=lambda: busy[0])
    monkeypatch.setattr(
        app_state,
        'state',
        SimpleNamespace(download_jobs={}, upgrade_runner=runner),
    )
    monkeypatch.setattr(lb_routes, '_replacements', {})
    assert yu._default_downloads_busy() is True
    busy[0] = False
    assert yu._default_downloads_busy() is False


def test_the_upgrade_waits_for_the_library_upgrade_and_stop_ends_it(
    setup, monkeypatch
):
    from downtify.web.routes import low_bitrate as lb_routes  # noqa: PLC0415

    monkeypatch.setattr(lb_routes, '_replacements', {})
    setup.state.download_jobs = {}
    setup.state.upgrade_runner = SimpleNamespace(busy=lambda: True)
    setup.runner._downloads_busy = yu._default_downloads_busy
    setup.runner._poll = 60  # only Stop can end the wait in time

    async def go():
        setup.runner.start(ADMIN)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if setup.runner.waiting_for_downloads:
                break
        status = await routes.youtube_upgrade_status()
        assert status['waiting_for_downloads'] is True
        assert status['downloads_paused'] is False
        await routes.youtube_upgrade_stop(_REQUEST)
        await asyncio.wait_for(_finish(setup.runner), 2)

    asyncio.run(go())
    assert setup.upgrade.files == []
    assert setup.store.counts() == {'waiting': 3}


def test_the_default_pause_check_reads_the_queue_switch(monkeypatch):
    from downtify.downloads.queue import queue_pause  # noqa: PLC0415

    monkeypatch.setattr(queue_pause, '_paused', True)
    assert yu._default_downloads_paused() is True
    monkeypatch.setattr(queue_pause, '_paused', False)
    assert yu._default_downloads_paused() is False


def test_a_paused_empty_queue_holds_the_upgrade_and_says_so(setup):
    paused = [True]
    seen = []
    setup.runner._downloads_paused_now = lambda: paused[0]
    setup.runner._poll = 0.01

    async def go():
        setup.runner.start(ADMIN)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if setup.runner.downloads_paused:
                break
        status = await routes.youtube_upgrade_status()
        seen.append((
            status['waiting_for_downloads'],
            status['downloads_paused'],
        ))
        await asyncio.sleep(0.05)
        assert setup.upgrade.files == []  # nothing queued, still quiet
        paused[0] = False
        await _finish(setup.runner)

    asyncio.run(go())
    assert seen == [(True, True)]
    assert setup.upgrade.files == ['a.mp3', 'b.mp3', 'c.mp3']
    status = setup.runner.status()
    assert (status['waiting_for_downloads'], status['downloads_paused']) == (
        False,
        False,
    )


def test_resume_after_restart_comes_after_the_queue_restore():
    import inspect  # noqa: PLC0415

    from downtify.web import app as web_app  # noqa: PLC0415

    source = inspect.getsource(web_app.build_app)
    assert source.index("'download queue restore'") < source.index(
        "'YouTube upgrade resume'"
    )


def test_slskd_going_away_stops_the_run_and_leaves_the_file_waiting(setup):
    setup.upgrade.outcomes['b.mp3'] = yu.Outcome('stopped', 'offline')

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['a.mp3', 'b.mp3']
    assert setup.store.get('b.mp3')['status'] == 'waiting'
    assert setup.store.get('c.mp3')['status'] == 'waiting'
    assert setup.runner.last_stop['reason'] == 'offline'
    assert setup.store.get_state()['running'] == 0


def test_an_unexpected_error_fails_the_file_and_goes_on(setup):
    setup.upgrade.outcomes['a.mp3'] = RuntimeError('search blew up')
    setup.upgrade.outcomes['b.mp3'] = yu.Outcome('failed', 'search_failed')

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    a = setup.store.get('a.mp3')
    assert (a['status'], a['reason'], a['detail']) == (
        'failed',
        'failed',
        'search blew up',
    )
    assert setup.store.get('b.mp3')['reason'] == 'search_failed'
    assert setup.store.get('c.mp3')['status'] == 'upgraded'


def test_stop_ends_the_run_after_the_current_file(setup):
    # A slow library read (as on a slow CI runner) must not let Stop land
    # before the first file starts.
    setup.runner._entries = lambda: time.sleep(0.05) or setup.library

    async def go():
        setup.runner.start(ADMIN)
        await setup.upgrade.started.wait()  # a.mp3 is being upgraded
        await routes.youtube_upgrade_stop(_REQUEST)
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['a.mp3']
    assert setup.store.get('a.mp3')['status'] == 'upgraded'
    assert setup.store.get('b.mp3')['status'] == 'waiting'
    assert setup.store.get_state()['running'] == 0


def test_stop_reaches_the_song_being_upgraded_and_leaves_it_waiting(setup):
    """Stop ends a transfer wait at once (upgrade_one turns it into
    ``stopped``/asked): the song stays waiting and no slskd stop shows."""

    seen = []

    async def upgrade(row, *, stop, **kwargs):
        seen.append(stop())
        await routes.youtube_upgrade_stop(_REQUEST)
        seen.append(stop())
        return yu.Outcome('stopped', yu.STOP_ASKED)

    setup.runner._upgrade = upgrade

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    assert seen == [False, True]
    assert setup.store.get('a.mp3')['status'] == 'waiting'
    assert setup.runner.last_stop is None
    assert setup.store.get_state()['running'] == 0


def test_untracked_files_are_analysed_between_upgrades(setup, monkeypatch):
    for name in ('x1.mp3', 'x2.mp3'):
        setup.library[name] = _entry(name)
    setup.runner._providers = lambda entries: {
        f: 'youtube' for f in ('a.mp3', 'b.mp3', 'c.mp3')
    }
    setup.runner._can_analyse = lambda: True
    setup.runner._resolve = lambda file: file
    setup.runner._analyse = lambda path: SimpleNamespace(
        kind='low', est_kbps=128, detail='cut at 16 kHz'
    )

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    # The analysed files were found and upgraded in the same run, after
    # the files known to come from YouTube.
    assert setup.upgrade.files == [
        'a.mp3',
        'b.mp3',
        'c.mp3',
        'x1.mp3',
        'x2.mp3',
    ]
    assert setup.store.get('x1.mp3')['source'] == 'analysed'
    assert setup.runner.analysing == {'done': 2, 'total': 2}


def test_without_ffmpeg_analysis_is_skipped_and_said(setup):
    setup.library['x1.mp3'] = _entry('x1.mp3')
    setup.runner._providers = lambda entries: {'a.mp3': 'youtube'}

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['a.mp3']
    assert setup.runner.status()['analysis_off'] is True


def test_try_again_makes_failed_songs_wait_again(setup):
    store = setup.store
    store.upsert_found([
        {'file': f, 'source': 'youtube'} for f in ('a.mp3', 'b.mp3', 'c.mp3')
    ])
    store.finish('a.mp3', 'failed', 'no_results')
    store.finish('b.mp3', 'failed', 'not_better')
    store.finish('c.mp3', 'upgraded')
    assert store.next_waiting() is None

    result = asyncio.run(routes.youtube_upgrade_retry(routes.Retry()))
    assert result == {'marked': 1}
    assert store.next_waiting()['file'] == 'a.mp3'

    result = asyncio.run(
        routes.youtube_upgrade_retry(routes.Retry(reasons=['not_better']))
    )
    assert result == {'marked': 1}
    assert store.get('b.mp3')['status'] == 'waiting'


def test_the_routes_have_no_review(setup):
    paths = {route.path for route in routes.router.routes}
    assert not any('review' in path for path in paths)
    assert 'review' not in routes.STATUSES
    with pytest.raises(HTTPException) as caught:
        asyncio.run(routes.youtube_upgrade_files(status='review', limit=10))
    assert caught.value.detail == {'code': 'bad_status'}


_SLSKD_ON = {
    'slskd': {
        'enabled': True,
        'base_url': 'http://slskd',
        'api_key': 'test-key',
    }
}


def _saving_settings(monkeypatch, store, payload):
    downloader = SimpleNamespace(
        deemix_settings={},
        slskd_settings={},
        download_dir='/music',
        audio_providers=[],
        _normalize_slskd_settings=dict,
    )
    monkeypatch.setattr(app_state.state, 'downloader', downloader)
    monkeypatch.setattr(app_state.state, 'youtube_upgrade', store)
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setitem(app_state.state.settings, 'slskd', {'enabled': False})
    # Other tests may leave the shared settings without a format.
    monkeypatch.setitem(app_state.state.settings, 'format', 'mp3')

    class Body:
        def __init__(self, payload):
            self.payload = payload

        async def json(self):
            return self.payload

    asyncio.run(settings_routes.update_settings_endpoint(Body(payload)))


def test_saving_slskd_settings_never_retries_failed_songs(monkeypatch, store):
    store.upsert_found([{'file': 'a.mp3', 'source': 'youtube'}])
    store.finish('a.mp3', 'failed', 'no_results')
    _saving_settings(monkeypatch, store, _SLSKD_ON)
    row = store.get('a.mp3')
    assert (row['status'], row['reason']) == ('failed', 'no_results')
    assert store.next_waiting() is None


def test_a_rewritten_file_keeps_its_youtube_upgrade_outcome(
    monkeypatch, store
):
    for name in (
        'track_owners',
        'library_visibility',
        'playlist_hidden',
        'file_providers',
    ):
        monkeypatch.setattr(app_state.state, name, None)
    monkeypatch.setattr(app_state.state, 'youtube_upgrade', store)
    store.upsert_found([
        {'file': 'a.mp3', 'content_key': 'old', 'source': 'youtube'}
    ])
    store.finish('a.mp3', 'failed', 'no_results')

    ownership.rekey_file_owners('old', 'new', 'a.flac')

    assert store.get('a.mp3') is None
    assert store.get('a.flac')['content_key'] == 'new'

    class Broken:
        @staticmethod
        def rekey(*args):
            raise RuntimeError('database is locked')

    monkeypatch.setattr(app_state.state, 'youtube_upgrade', Broken())
    ownership.rekey_file_owners('new', 'newer', 'a.flac')  # never raises


def test_restart_resumes_and_skips_finished_files(setup):
    store = setup.store
    store.upsert_found([
        {'file': f, 'source': 'youtube'} for f in ('a.mp3', 'b.mp3', 'c.mp3')
    ])
    store.finish('a.mp3', 'upgraded', new_file='new/a.mp3')
    store.finish('c.mp3', 'failed', 'no_match')
    store.set_state(running=1, user_id=ADMIN)

    async def go():
        assert yu.resume_after_restart() is True
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['b.mp3']
    assert setup.upgrade.users == [ADMIN]
    assert store.get_state()['running'] == 0


def test_no_resume_when_nothing_was_running(setup):
    async def go():
        return yu.resume_after_restart()

    assert asyncio.run(go()) is False
    assert setup.runner.task is None


def test_nightly_switch_stores_the_admin(setup):
    status = asyncio.run(
        routes.youtube_upgrade_nightly(routes.Nightly(on=True), _REQUEST)
    )
    assert status['nightly'] is True
    state = setup.store.get_state()
    assert state['nightly'] == 1
    assert state['user_id'] == ADMIN

    asyncio.run(
        routes.youtube_upgrade_nightly(routes.Nightly(on=False), _REQUEST)
    )
    assert setup.store.get_state()['nightly'] == 0


def test_seconds_until_the_nightly_hour():
    assert yu.seconds_until_hour(datetime(2026, 1, 1, 2, 0), 3) == 3600
    assert yu.seconds_until_hour(datetime(2026, 1, 1, 3, 0), 3) == 86400
    assert yu.seconds_until_hour(datetime(2026, 1, 1, 4, 0), 3) == 23 * 3600


def test_the_nightly_loop_runs_a_batch_at_the_hour(setup, monkeypatch):
    setup.store.set_state(nightly=1, user_id=ADMIN)
    started = []
    monkeypatch.setattr(
        setup.runner,
        'start',
        lambda user_id, limit=None, nightly=False: (
            started.append((user_id, limit, nightly)) or True
        ),
    )
    clock = [datetime(2026, 1, 1, 2, 0)]
    waits = []

    async def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            raise asyncio.CancelledError
        clock[0] = datetime(2026, 1, len(waits), 3, 0)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(
            yu.youtube_upgrade_nightly_loop(now=lambda: clock[0], sleep=sleep)
        )
    assert waits[0] == 3600
    assert waits[1] == 86400
    assert started == [
        (ADMIN, yu.NIGHTLY_BATCH, True),
        (ADMIN, yu.NIGHTLY_BATCH, True),
    ]


def test_the_nightly_run_takes_only_waiting_songs(setup):
    store = setup.store
    store.upsert_found([
        {'file': f, 'source': 'youtube'} for f in ('a.mp3', 'b.mp3', 'c.mp3')
    ])
    store.finish('a.mp3', 'failed', 'no_results')
    store.finish('c.mp3', 'failed', 'weak_match')
    store.set_state(nightly=1, user_id=ADMIN)

    async def go():
        assert yu.start_nightly() is True
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['b.mp3']
    assert store.get('a.mp3')['status'] == 'failed'
    assert store.get('c.mp3')['status'] == 'failed'


def test_the_nightly_run_waits_for_slskd_and_its_switch(setup):
    async def go():
        return yu.start_nightly()

    assert asyncio.run(go()) is False  # switch off
    setup.store.set_state(nightly=1, user_id=ADMIN)
    setup.state.downloader.slskd_settings = {'enabled': False}
    assert asyncio.run(go()) is False
    assert setup.runner.task is None


# ── Notifications: each run is a task ───────────────────────────────────


def _youtube_task():
    from downtify.web.routes import notifications as notification_routes  # noqa: PLC0415

    return notification_routes.youtube_upgrade_tasks()


def test_no_task_before_the_first_run(setup):
    assert _youtube_task() == []


def test_a_run_is_a_task_that_finishes_with_its_counts(setup):
    setup.upgrade.outcomes['b.mp3'] = yu.Outcome('failed', 'no_results')
    seen = []

    async def go():
        setup.runner.start(ADMIN)
        await setup.upgrade.started.wait()
        seen.extend(_youtube_task())
        await _finish(setup.runner)

    asyncio.run(go())
    (running,) = seen
    assert (running.kind, running.state) == ('youtube_upgrade', 'running')
    assert running.title == 'Upgrade YouTube downloads'
    assert running.total == 3
    (task,) = _youtube_task()
    assert (task.key, task.state, task.done) == (running.key, 'done', 3)
    assert dict(task.summary)['Upgraded'] == '2'
    assert dict(task.summary)['Nothing better'] == '1'


def test_slskd_going_away_fails_the_task_with_why(setup):
    setup.upgrade.outcomes['b.mp3'] = yu.Outcome('stopped', 'offline')

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    (task,) = _youtube_task()
    assert task.state == 'failed'
    assert 'Soulseek' in task.error
    assert task.done == 1


def test_stop_makes_a_stopped_task(setup):
    async def go():
        setup.runner.start(ADMIN)
        await setup.upgrade.started.wait()
        setup.runner.stop()
        await _finish(setup.runner)

    asyncio.run(go())
    (task,) = _youtube_task()
    assert task.state == 'stopped'


def test_a_crashed_run_fails_the_task(setup, monkeypatch):
    def broken(store):
        raise RuntimeError('library unreadable')

    monkeypatch.setattr(setup.runner, '_find', broken)

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    (task,) = _youtube_task()
    assert (task.state, task.error) == ('failed', 'library unreadable')


def test_the_nightly_run_says_so_and_counts_to_its_batch(setup):
    async def go():
        setup.runner.start(ADMIN, limit=2, nightly=True)
        await setup.upgrade.started.wait()
        (task,) = _youtube_task()
        await _finish(setup.runner)
        return task

    task = asyncio.run(go())
    assert task.title == 'Upgrade YouTube downloads (nightly)'
    assert task.total == 2


# ── Recheck: songs with no acceptable slskd copy ───────────────────────

OLD = '2026-12-01T10:00:00+00:00'
NOW = '2026-12-12T10:00:00+00:00'


def _no_copy(store, files, *, reason='no_results', settings='', when=OLD):
    """*files* failed with no acceptable slskd copy, tried at *when*."""

    store.upsert_found([{'file': f, 'source': 'youtube'} for f in files])
    for file in files:
        store.finish(file, 'failed', reason, settings=settings)
    with store.db.connect() as conn:
        for file in files:
            conn.execute(
                'UPDATE youtube_upgrade_files SET tried_at = ? WHERE file = ?',
                (when, file),
            )


def _today(setup) -> str:
    return setup.runner.copy_rules_now()


def _recheck(before=None, differs_from=None):
    from downtify.upgrade.youtube_store import RecheckFilter  # noqa: PLC0415

    return RecheckFilter(
        before=before or yu._now_iso(), differs_from=differs_from
    )


def test_recheck_takes_no_waiting_song(setup):
    store = setup.store
    _no_copy(store, ['a.mp3', 'b.mp3', 'c.mp3'])
    store.upsert_found([
        {'file': f'w{n:04}.mp3', 'source': 'youtube'} for n in range(1000)
    ])
    # A YouTube song nobody found yet, and one of unknown source.
    setup.library['new.mp3'] = _entry('new.mp3')
    setup.library['x.mp3'] = _entry('x.mp3')
    looked = []
    setup.runner._providers = lambda entries: looked.append('providers') or {}
    setup.runner._can_analyse = lambda: looked.append('analyse') or True
    setup.runner._analyse = lambda path: looked.append('analysed')

    async def go():
        assert setup.runner.start(ADMIN, recheck=_recheck())
        assert setup.runner.status()['recheck'] is True
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['a.mp3', 'b.mp3', 'c.mp3']
    assert looked == []
    assert store.counts() == {'upgraded': 3, 'waiting': 1000}
    assert store.get('new.mp3') is None
    assert store.get('x.mp3') is None
    assert setup.runner.status()['recheck'] is False
    assert setup.runner.run_report()['recheck'] is True


def test_still_not_found_gets_fresh_date_and_settings(setup):
    store = setup.store
    _no_copy(store, ['a.mp3'], reason='no_match', settings='{"old":1}')
    setup.upgrade.outcomes['a.mp3'] = yu.Outcome('failed', 'no_results')

    async def go():
        setup.runner.start(ADMIN, recheck=_recheck())
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['a.mp3']  # once, not in a loop
    row = store.get('a.mp3')
    assert (row['status'], row['reason']) == ('failed', 'no_results')
    assert row['tried_at'] > OLD
    assert row['settings'] == _today(setup)


def _runner_like(setup, upgrade):
    """A new runner, as after a restart, with *setup*'s fakes."""

    return yu.Runner(
        store=lambda: app_state.state.youtube_upgrade,
        entries=lambda: setup.library,
        providers=lambda entries: {f: 'youtube' for f in entries},
        settings=lambda: {'enabled': True},
        resolve=lambda file: None,
        upgrade=upgrade,
        can_analyse=lambda: False,
        announce=lambda: None,
        spawn=lambda coro, name: asyncio.get_running_loop().create_task(coro),
        downloads_busy=lambda: False,
        downloads_paused=lambda: False,
        pause=0,
    )


def test_recheck_after_restart_takes_only_the_rest(setup, monkeypatch):
    from downtify.maintenance import jobs  # noqa: PLC0415

    files = [f'{n}.mp3' for n in 'abcde']
    for file in files:
        setup.library[file] = _entry(file)
    _no_copy(setup.store, files)
    options = {'user_id': ADMIN, 'which': 'all', 'before': yu._now_iso()}
    hang = asyncio.Event()

    class CutOff(FakeUpgrade):
        async def __call__(self, row, **kwargs):
            if len(self.files) == 2:
                await hang.wait()  # the app shuts down meanwhile
            return await super().__call__(row, **kwargs)

    first = CutOff({f: yu.Outcome('failed', 'no_results') for f in files})
    setup.runner._upgrade = first

    async def cut_off():
        jobs.get('youtube_recheck').build(dict(options))()
        while len(first.files) < 2 or setup.runner.working == []:
            await asyncio.sleep(0.01)
        setup.runner.task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await setup.runner.task

    asyncio.run(cut_off())
    assert first.files == ['a.mp3', 'b.mp3']

    # The line rebuilds the run from its saved options.
    again = FakeUpgrade()
    monkeypatch.setattr(yu, '_runner', _runner_like(setup, again))

    async def restart():
        jobs.get('youtube_recheck').build(dict(options))()
        await _finish(yu.runner())

    asyncio.run(restart())
    assert again.files == ['c.mp3', 'd.mp3', 'e.mp3']
    assert setup.store.counts() == {'failed': 2, 'upgraded': 3}


def test_stopped_recheck_leaves_songs_failed(setup):
    store = setup.store
    _no_copy(store, ['a.mp3', 'b.mp3', 'c.mp3'], settings='{"old":1}')
    before = {f: store.get(f) for f in ('b.mp3', 'c.mp3')}

    async def go():
        setup.runner.start(ADMIN, recheck=_recheck())
        await setup.upgrade.started.wait()
        await routes.youtube_upgrade_stop(_REQUEST)
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.upgrade.files == ['a.mp3']
    assert {f: store.get(f) for f in before} == before
    (task,) = _youtube_task()
    assert task.state == 'stopped'

    # The nightly run after it leaves them alone: nothing is waiting.
    store.set_state(nightly=1, user_id=ADMIN)

    async def nightly():
        assert yu.start_nightly() is True
        await _finish(setup.runner)

    asyncio.run(nightly())
    assert setup.upgrade.files == ['a.mp3']
    assert {f: store.get(f) for f in before} == before


def test_recheck_does_not_touch_run_state(setup):
    store = setup.store
    _no_copy(store, ['a.mp3', 'b.mp3'])
    store.set_state(running=0, nightly=1, user_id=99, started_at='then')
    state = store.get_state()
    seen = []

    async def go():
        setup.runner.start(ADMIN, recheck=_recheck())
        await setup.upgrade.started.wait()
        seen.append(store.get_state())
        setup.runner.stop()
        await _finish(setup.runner)
        setup.runner.start(ADMIN, recheck=_recheck())
        await _finish(setup.runner)

    asyncio.run(go())
    assert seen == [state]
    assert store.get_state() == state
    assert sorted(setup.upgrade.files) == ['a.mp3', 'b.mp3']

    async def restart():
        return yu.resume_after_restart()

    assert asyncio.run(restart()) is False


def test_settings_change_starts_nothing(monkeypatch, store):
    from downtify.maintenance import coordinator as coordinator_module  # noqa: PLC0415

    asked = []
    monkeypatch.setattr(
        coordinator_module,
        'coordinator',
        SimpleNamespace(
            request=lambda *a, **k: asked.append((a, k)),
            refresh=lambda: None,
        ),
    )
    monkeypatch.setattr(yu, '_runner', None)
    _no_copy(store, ['a.mp3'], reason='no_match', settings='{"old":1}')
    _no_copy(store, ['b.mp3'], reason='no_results')
    rows = {f: store.get(f) for f in ('a.mp3', 'b.mp3')}
    _saving_settings(
        monkeypatch,
        store,
        {'slskd': {**_SLSKD_ON['slskd'], 'avoid_formats': ['ogg']}},
    )
    assert asked == []
    assert yu._runner is None or yu._runner.task is None
    assert {f: store.get(f) for f in rows} == rows


def test_recheck_task_matches_its_kind(setup):
    from downtify.maintenance import coordinator as coordinator_module  # noqa: PLC0415

    _no_copy(setup.store, ['a.mp3', 'b.mp3'])
    seen = []

    async def go():
        setup.runner.start(ADMIN, recheck=_recheck())
        await setup.upgrade.started.wait()
        seen.extend(_youtube_task())
        await _finish(setup.runner)
        for nightly in (False, True):
            # A song found since, for each run to try.
            file = f'new-{nightly}.mp3'
            setup.library[file] = _entry(file)
            setup.upgrade.started.clear()
            setup.runner.start(ADMIN, nightly=nightly)
            await setup.upgrade.started.wait()
            seen.extend(_youtube_task())
            await _finish(setup.runner)

    asyncio.run(go())
    recheck, ordinary, nightly = seen
    assert recheck.title == 'Recheck songs with no slskd copy'
    assert recheck.kind == 'youtube_upgrade'
    assert recheck.total == 2  # the songs it picked, not the waiting ones
    assert coordinator_module._matching_kind(recheck).kind == 'youtube_recheck'
    for task in (ordinary, nightly):
        assert coordinator_module._matching_kind(task).kind == (
            'youtube_upgrade'
        )


def test_recheck_kind_is_registered(setup):
    from downtify.maintenance import jobs  # noqa: PLC0415

    spec = jobs.get('youtube_recheck')
    assert (spec.title, spec.screen, spec.section) == (
        'Recheck songs with no slskd copy',
        'Maintenance',
        'youtube-upgrade',
    )
    assert (spec.task_kind, spec.task_title_prefix) == (
        'youtube_upgrade',
        'Recheck songs',
    )
    assert spec.unique is True
    assert spec.merge({'which': 'all'}, {'which': 'different'}) == {
        'which': 'different'
    }
    with pytest.raises(jobs.CannotRebuild):
        spec.build({'which': 'all', 'before': NOW})
    with pytest.raises(jobs.CannotRebuild):
        spec.build({'user_id': ADMIN, 'which': 'some', 'before': NOW})


def test_the_page_counts_what_a_recheck_would_take(setup):
    store = setup.store
    today = _today(setup)
    _no_copy(store, ['a.mp3'], settings=today)
    _no_copy(store, ['b.mp3'], settings='{"old":1}', reason='weak_match')
    _no_copy(store, ['c.mp3'], when='2026-12-11T10:00:00+00:00')
    _no_copy(store, ['d.mp3'], reason='search_failed')

    status = asyncio.run(routes.youtube_upgrade_status())
    assert status['no_copy'] == {'total': 3, 'different': 1, 'unknown': 1}
    assert status['settings'] == json.loads(today)
    assert status['recheck'] is False

    def count(which, before=None):
        return asyncio.run(
            routes.youtube_upgrade_recheck_count(which=which, before=before)
        )

    assert count('all') == {'count': 3}
    assert count('different') == {'count': 1}
    # The user's midnight, written with their offset.
    assert count('before', '2026-12-11T00:00:00+01:00') == {'count': 2}
    assert count('before', '2026-12-10T23:00:00Z') == {'count': 2}
    # Year 1 with an offset reads, but is out of range in UTC.
    for bad in (None, '', 'tomorrow', '0001-01-01T00:00:00+05:00'):
        with pytest.raises(HTTPException) as caught:
            count('before', bad)
        assert (caught.value.status_code, caught.value.detail) == (
            400,
            {'code': 'bad_date'},
        )
    with pytest.raises(HTTPException) as caught:
        count('some')
    assert caught.value.detail == {'code': 'bad_which'}

    listed = asyncio.run(
        routes.youtube_upgrade_files(status='failed', limit=10, reason=None)
    )['files']
    by_file = {r['file']: r for r in listed}
    assert by_file['a.mp3']['settings'] == json.loads(today)
    assert by_file['a.mp3']['differs'] is False
    assert by_file['b.mp3']['settings'] == {'old': 1}
    assert by_file['b.mp3']['differs'] is True
    assert by_file['c.mp3']['settings'] is None
    assert by_file['c.mp3']['differs'] is None
    weak = asyncio.run(
        routes.youtube_upgrade_files(
            status='failed', limit=10, reason='weak_match'
        )
    )['files']
    assert [r['file'] for r in weak] == ['b.mp3']


def test_recheck_route_starts_with_the_queue_moment(setup):
    store = setup.store
    _no_copy(store, ['a.mp3'], when='2026-12-01T10:00:00+00:00')
    _no_copy(store, ['b.mp3'], when='2026-12-11T10:00:00+00:00')
    started = []
    real_start = setup.runner.start

    def start(user_id, **kwargs):
        started.append(kwargs['recheck'])
        return real_start(user_id, **kwargs)

    setup.runner.start = start

    async def go(body):
        out = await routes.youtube_upgrade_recheck(body, _REQUEST)
        await _finish(setup.runner)
        return out

    out = asyncio.run(
        go(routes.Recheck(which='before', before='2026-12-05T00:00:00Z'))
    )
    assert out['started'] is True
    assert setup.upgrade.files == ['a.mp3']
    assert started[0].before == '2026-12-05T00:00:00+00:00'
    assert started[0].differs_from is None
    # A date to come is the moment it was asked.
    out = asyncio.run(
        go(routes.Recheck(which='before', before='2999-01-01T00:00:00Z'))
    )
    assert setup.upgrade.files == ['a.mp3', 'b.mp3']
    assert started[1].before < '2999'
    with pytest.raises(HTTPException) as caught:
        asyncio.run(go(routes.Recheck(which='all')))
    assert caught.value.detail == {'code': 'nothing_to_recheck'}


def test_a_second_recheck_is_refused_while_one_runs(setup):
    _no_copy(setup.store, ['a.mp3'], when='2026-12-01T10:00:00+00:00')
    started = []
    setup.runner.start = lambda user_id, **kwargs: started.append(1) or True

    def post():
        return asyncio.run(
            routes.youtube_upgrade_recheck(
                routes.Recheck(which='all'), _REQUEST
            )
        )

    # An ordinary run going is no reason to refuse: it waits its turn.
    setup.runner.status = lambda: {'running': True, 'recheck': False}
    assert post()['started'] is True
    assert started == [1]
    setup.runner.status = lambda: {'running': True, 'recheck': True}
    with pytest.raises(HTTPException) as caught:
        post()
    assert (caught.value.status_code, caught.value.detail) == (
        409,
        {'code': 'recheck_running'},
    )
    assert started == [1]


def test_a_missing_song_reads_no_settings(setup):
    setup.store.upsert_found([{'file': 'gone.mp3', 'source': 'youtube'}])
    reads = []
    setup.runner._settings = lambda: reads.append(1) or {'enabled': True}

    async def go():
        setup.runner.start(ADMIN)
        await _finish(setup.runner)

    asyncio.run(go())
    assert setup.store.get('gone.mp3')['status'] == 'missing'
    assert len(reads) == 3  # a, b and c; never gone.mp3

    def broken():
        raise RuntimeError('settings unreadable')

    setup.runner._settings = broken
    setup.library['d.mp3'] = _entry('d.mp3')
    asyncio.run(go())
    row = setup.store.get('d.mp3')
    assert (row['status'], row['detail']) == ('failed', 'settings unreadable')


def test_unreadable_settings_never_fail_the_status(setup):
    _no_copy(setup.store, ['a.mp3'], settings='{"old":1}')

    def broken():
        raise RuntimeError('settings unreadable')

    setup.runner._settings = broken
    status = asyncio.run(routes.youtube_upgrade_status())
    assert status['settings'] is None
    assert status['no_copy'] == {'total': 1, 'different': None, 'unknown': 0}
    (row,) = asyncio.run(
        routes.youtube_upgrade_files(status='failed', limit=10, reason=None)
    )['files']
    assert (row['settings'], row['differs']) == ({'old': 1}, None)


def test_a_bad_which_is_400_on_get_and_post(setup):
    with pytest.raises(HTTPException) as caught:
        asyncio.run(routes.youtube_upgrade_recheck_count(which='x'))
    assert (caught.value.status_code, caught.value.detail) == (
        400,
        {'code': 'bad_which'},
    )
    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            routes.youtube_upgrade_recheck(routes.Recheck(which='x'), _REQUEST)
        )
    assert (caught.value.status_code, caught.value.detail) == (
        400,
        {'code': 'bad_which'},
    )


def test_stopping_a_recheck_is_logged_as_a_recheck(setup, monkeypatch):
    logged = []

    async def log(request, action, detail):
        logged.append((action, detail))

    monkeypatch.setattr(routes.activity_service, 'log_activity', log)
    _no_copy(setup.store, ['a.mp3', 'b.mp3'])
    setup.library['new.mp3'] = _entry('new.mp3')

    async def go(**kwargs):
        setup.upgrade.started.clear()
        setup.runner.start(ADMIN, **kwargs)
        await setup.upgrade.started.wait()
        await routes.youtube_upgrade_stop(_REQUEST)
        await _finish(setup.runner)

    async def both():
        await go(recheck=_recheck())
        await go()

    asyncio.run(both())
    assert logged == [
        ('youtube_upgrade_stop', 'Recheck songs with no slskd copy'),
        ('youtube_upgrade_stop', 'Upgrade YouTube downloads'),
    ]
