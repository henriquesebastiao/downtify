"""The YouTube hold follows the cookie health: held while signed out,
released (and the parked songs downloaded again) when signed in."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.sources.ytdlp import cookie_refresh, youtube_hold


class _Store:
    def __init__(self, has_file: bool = True) -> None:
        self.has_file = has_file
        self.health = {'state': 'unknown'}

    def active_path(self):
        return 'cookies.txt' if self.has_file else None


@pytest.fixture
def world(monkeypatch):
    youtube_hold.hold.reset()
    sent: list[tuple[str, str]] = []
    reruns: list[str] = []
    store = _Store()

    async def fake_run_download(**kwargs):
        reruns.append(kwargs['song_id'])

    async def noop():
        return None

    monkeypatch.setattr(app_state.state, 'cookies_store', store)
    monkeypatch.setattr(
        app_state.state,
        'settings',
        {**app_state.state.settings, 'youtube_pause_when_signed_out': True},
    )
    monkeypatch.setattr(download_service, 'run_download', fake_run_download)
    monkeypatch.setattr(download_service, '_broadcast_queue_state', noop)
    monkeypatch.setattr(
        download_service.notifications,
        'emit',
        lambda event, title, text='': sent.append((event, title)),
    )
    monkeypatch.setattr(
        cookie_refresh.notifications,
        'emit',
        lambda event, title, text='': sent.append((event, title)),
    )
    monkeypatch.setattr(
        cookie_refresh, 'on_change', download_service.check_youtube_hold
    )
    monkeypatch.setattr(cookie_refresh, '_bound', {'store': store})
    yield SimpleNamespace(store=store, sent=sent, reruns=reruns)
    youtube_hold.hold.reset()


def _paused(sent):
    return [t for e, t in sent if t == 'YouTube downloads paused']


def _resumed(sent):
    return [t for e, t in sent if t == 'YouTube downloads resumed']


def test_signed_out_holds_and_notifies(world):
    cookie_refresh._set_health(world.store, state='signed_out')
    assert youtube_hold.hold.held
    assert len(_paused(world.sent)) == 1
    # The existing notice stays.
    assert ('youtube_cookies', 'Signed out') in world.sent


def test_no_account_holds(world):
    cookie_refresh._set_health(world.store, state='no_account')
    assert youtube_hold.hold.held
    assert len(_paused(world.sent)) == 1


def test_check_failed_does_not_hold(world):
    cookie_refresh._set_health(world.store, state='error')
    assert not youtube_hold.hold.held


def test_ytdlp_message_holds(world):
    cookie_refresh.note_ytdlp_message(
        'WARNING: The provided YouTube account cookies are no longer valid.'
    )
    assert youtube_hold.hold.held


def test_valid_releases_and_reruns(world):
    async def run():
        cookie_refresh._set_health(world.store, state='signed_out')
        youtube_hold.hold.park('a', {'song': {}, 'song_id': 'a'})
        youtube_hold.hold.park('b', {'song': {}, 'song_id': 'b'})
        cookie_refresh._set_health(world.store, state='valid')
        for _ in range(20):
            await asyncio.sleep(0)

    asyncio.run(run())
    assert not youtube_hold.hold.held
    assert sorted(world.reruns) == ['a', 'b']
    assert len(_resumed(world.sent)) == 1


def test_release_runs_each_parked_job_once(world):
    async def run():
        cookie_refresh._set_health(world.store, state='signed_out')
        youtube_hold.hold.park('a', {'song': {}, 'song_id': 'a'})
        cookie_refresh._set_health(world.store, state='valid')
        cookie_refresh._set_health(world.store, state='signed_out')
        cookie_refresh._set_health(world.store, state='valid')
        for _ in range(20):
            await asyncio.sleep(0)

    asyncio.run(run())
    assert world.reruns == ['a']
    assert len(_paused(world.sent)) == 2
    assert len(_resumed(world.sent)) == 2


def test_switch_off_releases(world, monkeypatch):
    async def run():
        cookie_refresh._set_health(world.store, state='signed_out')
        youtube_hold.hold.park('a', {'song': {}, 'song_id': 'a'})
        app_state.state.settings['youtube_pause_when_signed_out'] = False
        download_service.check_youtube_hold()
        for _ in range(20):
            await asyncio.sleep(0)

    asyncio.run(run())
    assert not youtube_hold.hold.held
    assert world.reruns == ['a']


def test_cookies_deleted_releases(world):
    async def run():
        cookie_refresh._set_health(world.store, state='signed_out')
        world.store.has_file = False
        world.store.health = {'state': 'unknown'}
        download_service.check_youtube_hold()
        for _ in range(20):
            await asyncio.sleep(0)

    asyncio.run(run())
    assert not youtube_hold.hold.held


def test_hold_check_from_a_worker_thread_reaches_the_loop(world, monkeypatch):
    async def run():
        monkeypatch.setattr(
            app_state.state, 'loop', asyncio.get_running_loop()
        )
        cookie_refresh._set_health(world.store, state='signed_out')
        youtube_hold.hold.park('a', {'song': {}, 'song_id': 'a'})
        await asyncio.to_thread(
            cookie_refresh._set_health, world.store, state='valid'
        )
        for _ in range(50):
            await asyncio.sleep(0.01)
            if world.reruns:
                break

    asyncio.run(run())
    assert world.reruns == ['a']


def test_unchecked_cookies_hold_quietly_and_release_quietly(world):
    async def run():
        world.store.health = {'state': 'unknown'}
        download_service.check_youtube_hold()
        assert youtube_hold.hold.held
        youtube_hold.hold.park('a', {'song': {}, 'song_id': 'a'})
        cookie_refresh._set_health(world.store, state='valid')
        for _ in range(20):
            await asyncio.sleep(0)

    asyncio.run(run())
    assert not youtube_hold.hold.held
    assert world.reruns == ['a']
    # A restart is no news: neither "paused" nor "resumed" is sent.
    assert _paused(world.sent) == []
    assert _resumed(world.sent) == []


def test_unchecked_cookies_do_not_hold_without_the_keep_alive(
    world, monkeypatch
):
    monkeypatch.setattr(cookie_refresh, 'interval_minutes', lambda: 0)
    world.store.health = {'state': 'unknown'}
    download_service.check_youtube_hold()
    assert not youtube_hold.hold.held


def test_signed_out_after_unchecked_is_announced(world):
    world.store.health = {'state': 'unknown'}
    download_service.check_youtube_hold()
    cookie_refresh._set_health(world.store, state='signed_out')
    assert youtube_hold.hold.held
    assert len(_paused(world.sent)) == 1


def test_failed_check_keeps_the_hold(world):
    # A network blip is no sign-in: the parked songs stay parked.
    cookie_refresh._set_health(world.store, state='signed_out')
    youtube_hold.hold.park('a', {'song': {}, 'song_id': 'a'})
    cookie_refresh._set_health(world.store, state='error')
    assert youtube_hold.hold.held
    assert youtube_hold.hold.parked_count == 1
    assert _resumed(world.sent) == []


def test_song_parked_after_release_runs_at_once(world):
    async def run():
        download_service.check_youtube_hold()
        assert not youtube_hold.hold.held
        # The hold lifted between the check and the park: no waiting.
        download_service.park_youtube_job(
            'late', {'song': {}, 'song_id': 'late'}
        )
        for _ in range(20):
            await asyncio.sleep(0)

    world.store.health = {'state': 'valid'}
    asyncio.run(run())
    assert world.reruns == ['late']
    assert youtube_hold.hold.parked_count == 0
