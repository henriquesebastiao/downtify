"""Watch checks take turns (CHECKS_AT_ONCE): "Try all again" on the
Queue's Still missing list starts a check of every watch at once, and
those all running together starved the songs already downloading."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from downtify.monitor import core as monitor


@pytest.fixture(autouse=True)
def _clean():
    monitor._checks_running.clear()
    yield
    monitor._checks_running.clear()
    monitor.share_download_slots(lambda: None)


def _watch(watch_id):
    return SimpleNamespace(
        id=watch_id, name=f'Watch {watch_id}', kind=monitor.KIND_PLAYLIST
    )


def test_many_checks_asked_at_once_run_a_few_at_a_time(monkeypatch):
    running = 0
    most = 0
    done = []

    async def fake_check_playlist(playlist, *args, **kwargs):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.01)
        running -= 1
        done.append(playlist.id)
        return 1

    monkeypatch.setattr(monitor, 'check_playlist', fake_check_playlist)
    monkeypatch.setattr(monitor, 'queue_watch', lambda *a: None)
    monkeypatch.setattr(monitor, 'with_watch', lambda send, watch: send)

    async def run():
        async def broadcast(message):
            pass

        loop = asyncio.get_running_loop()
        return await asyncio.gather(
            *(
                monitor._check_watch_online(
                    _watch(i), None, SimpleNamespace(), broadcast, loop
                )
                for i in range(10)
            )
        )

    counts = asyncio.run(run())

    assert most == monitor.CHECKS_AT_ONCE
    assert sorted(done) == list(range(10))  # every one still ran
    assert counts == [1] * 10


def test_a_watch_waiting_its_turn_counts_as_being_checked(monkeypatch):
    release = None

    async def fake_check_playlist(playlist, *args, **kwargs):
        await release.wait()
        return 0

    monkeypatch.setattr(monitor, 'check_playlist', fake_check_playlist)
    monkeypatch.setattr(monitor, 'queue_watch', lambda *a: None)
    monkeypatch.setattr(monitor, 'with_watch', lambda send, watch: send)

    async def run():
        nonlocal release
        release = asyncio.Event()

        async def broadcast(message):
            pass

        loop = asyncio.get_running_loop()
        tasks = [
            asyncio.create_task(
                monitor._check_watch_online(
                    _watch(i), None, SimpleNamespace(), broadcast, loop
                )
            )
            for i in range(monitor.CHECKS_AT_ONCE + 1)
        ]
        await asyncio.sleep(0)
        last = monitor.CHECKS_AT_ONCE
        waiting = monitor.check_running(last)
        # Asked again while lined up: not lined up a second time.
        again = await monitor._check_watch_online(
            _watch(last), None, SimpleNamespace(), broadcast, loop
        )
        release.set()
        await asyncio.gather(*tasks)
        return waiting, again

    waiting, again = asyncio.run(run())

    assert waiting
    assert again == 0


def test_a_scheduled_check_gets_its_whole_budget_once_its_turn_comes(
    monkeypatch,
):
    seen = []

    async def fake_check_playlist(playlist, *args, **kwargs):
        seen.append(monitor._budget_spent())
        return 0

    monkeypatch.setattr(monitor, 'check_playlist', fake_check_playlist)
    monkeypatch.setattr(monitor, 'queue_watch', lambda *a: None)
    monkeypatch.setattr(monitor, 'with_watch', lambda send, watch: send)

    async def run():
        async def broadcast(message):
            pass

        loop = asyncio.get_running_loop()
        budget = monitor.CheckBudget(0.05)
        token = monitor._check_budget.set(budget)
        try:
            turns = monitor._check_turn()
            for _ in range(monitor.CHECKS_AT_ONCE):
                await turns.acquire()
            task = asyncio.create_task(
                monitor._check_watch_online(
                    _watch(1), None, SimpleNamespace(), broadcast, loop
                )
            )
            # Longer than the budget, spent waiting for a turn.
            await asyncio.sleep(0.1)
            for _ in range(monitor.CHECKS_AT_ONCE):
                turns.release()
            await task
        finally:
            monitor._check_budget.reset(token)

    asyncio.run(run())

    assert seen == [False]


def test_a_watch_song_shows_as_downloading_once_it_has_a_slot():
    async def run():
        sem = asyncio.Semaphore(1)
        monitor.share_download_slots(lambda: sem)
        sent = []

        async def broadcast(message):
            sent.append(message)

        async with monitor._download_slot(
            {'song_id': 's1'}, 'Watch', broadcast
        ):
            inside = list(sent)
        return inside

    inside = asyncio.run(run())

    assert [m['status'] for m in inside] == ['downloading']
    assert inside[0]['playlist_name'] == 'Watch'
