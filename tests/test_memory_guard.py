"""The memory guard: spikes are not climbs, downloads and watch checks
follow the level, and what each kind of work uses is kept."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from downtify.downloads.queue import QueuePause, queue_pause
from downtify.maintenance import memory_guard
from downtify.maintenance.memory import MemoryLevel, read_memory
from downtify.maintenance.memory_guard import (
    DOWNLOADS,
    DOWNLOADS_FULL,
    GB,
    IDLE,
    WATCH_CHECKS,
    Activity,
    MemoryGuard,
    UsageStats,
    advice,
    careful_cap,
    describe,
    limit_for,
)
from downtify.monitor import core as monitor_core
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.web.routes import maintenance as maintenance_routes

# -- spikes ---------------------------------------------------------------


def test_one_high_reading_is_a_spike_not_a_climb():
    lv, b = MemoryLevel(sustain_seconds=10), 1000
    assert lv.update(900, b, 0) == 'normal'
    assert lv.update(400, b, 3) == 'normal'  # gone again: a spike
    assert lv.update(900, b, 6) == 'normal'  # starts counting over
    assert lv.update(900, b, 9) == 'normal'
    assert lv.update(900, b, 16) == 'hold'  # stayed high 10 s


def test_careful_also_needs_to_last():
    lv, b = MemoryLevel(sustain_seconds=10), 1000
    assert lv.update(750, b, 0) == 'normal'
    assert lv.update(750, b, 5) == 'normal'
    assert lv.update(750, b, 10) == 'careful'


def test_critical_holds_at_once():
    lv, b = MemoryLevel(sustain_seconds=10), 1000
    assert lv.update(960, b, 0) == 'hold'


def test_climb_through_careful_to_hold_counts_from_each_mark():
    lv, b = MemoryLevel(sustain_seconds=10), 1000
    assert lv.update(750, b, 0) == 'normal'
    assert lv.update(870, b, 6) == 'normal'
    assert lv.update(870, b, 10) == 'careful'  # 70% held 10 s
    assert lv.update(870, b, 16) == 'hold'  # 85% held 10 s


def test_leaving_hold_is_unchanged_by_the_wait():
    lv, b = MemoryLevel(sustain_seconds=10), 1000
    lv.update(960, b, 0)
    assert lv.update(500, b, 10) == 'hold'  # under 30 s of hold
    assert lv.update(500, b, 31) == 'careful'
    assert lv.update(500, b, 32) == 'normal'


# -- reading without a limit -----------------------------------------------


def _meminfo(root):
    proc = root / 'proc'
    (proc / 'self').mkdir(parents=True)
    (proc / 'meminfo').write_text('MemTotal:       16000000 kB\n')
    (proc / 'self' / 'status').write_text('VmRSS:     512000 kB\n')


def test_no_limit_still_counts_the_whole_container(tmp_path):
    """ffmpeg, yt-dlp and Deno run beside Python: the container's count
    has them, the process's own memory doesn't."""

    cg = tmp_path / 'sys/fs/cgroup'
    cg.mkdir(parents=True)
    (cg / 'memory.max').write_text('max\n')
    (cg / 'memory.current').write_text('3000000000\n')
    (cg / 'memory.stat').write_text('inactive_file 1000000000\n')
    _meminfo(tmp_path)
    r = read_memory(tmp_path)
    assert (r.source, r.used, r.limit) == ('cgroup2', 2000000000, None)
    assert r.machine == 16000000 * 1024


def test_cgroup1_without_a_limit_counts_the_container(tmp_path):
    cg = tmp_path / 'sys/fs/cgroup/memory'
    cg.mkdir(parents=True)
    (cg / 'memory.limit_in_bytes').write_text(str(2**63 - 4096))
    (cg / 'memory.usage_in_bytes').write_text('2500000000')
    (cg / 'memory.stat').write_text('total_inactive_file 500000000\n')
    r = read_memory(tmp_path)
    assert (r.source, r.used, r.limit) == ('cgroup1', 2000000000, None)


# -- the queue follows the level -------------------------------------------


def test_hold_starts_nothing_new_and_lifts_by_itself():
    pause = QueuePause()

    async def scenario():
        async with pause.running():
            pause.set_memory('hold')
            # What runs goes on; nothing new, maintenance included.
            normal = asyncio.create_task(_enter(pause))
            upkeep = asyncio.create_task(_enter(pause, maintenance=True))
            await asyncio.sleep(0.05)
            assert not normal.done()
            assert not upkeep.done()
            assert pause.status()['memory'] == 'hold'
            assert pause.status()['state'] == 'running'  # not a pause
            pause.set_memory('normal')
            await asyncio.wait_for(asyncio.gather(normal, upkeep), 1)

    asyncio.run(scenario())


def test_careful_runs_at_most_its_cap():
    pause = QueuePause()
    order = []

    async def download(name, release):
        async with pause.running():
            order.append(name)
            await release.wait()

    async def scenario():
        pause.set_memory('careful', 1)
        first_done, second_done = asyncio.Event(), asyncio.Event()
        first = asyncio.create_task(download('a', first_done))
        second = asyncio.create_task(download('b', second_done))
        await asyncio.sleep(0.05)
        assert order == ['a']
        first_done.set()
        await asyncio.wait_for(first, 1)
        await asyncio.sleep(0.05)
        assert order == ['a', 'b']  # a place came free
        second_done.set()
        await asyncio.wait_for(second, 1)

    asyncio.run(scenario())


def test_waiting_for_a_hold_wakes_on_careful_with_room():
    pause = QueuePause()

    async def scenario():
        pause.set_memory('hold')
        task = asyncio.create_task(pause.wait())
        await asyncio.sleep(0.05)
        assert not task.done()
        pause.set_memory('careful', 2)
        await asyncio.wait_for(task, 1)

    asyncio.run(scenario())


async def _enter(pause, maintenance=False):
    async with pause.running(maintenance=maintenance):
        pass


def test_careful_cap_is_half_the_slots():
    assert [careful_cap(n) for n in (0, 1, 2, 3, 6, 30)] == [
        1,
        1,
        1,
        1,
        3,
        15,
    ]


@pytest.fixture
def clean_pause():
    queue_pause.set_memory('normal')
    yield
    queue_pause.set_memory('normal')


def test_watch_checks_take_turns_one_at_a_time_while_careful(
    monkeypatch, clean_pause
):
    monkeypatch.setattr(monitor_core, '_MEMORY_CHECK_POLL', 0.01)
    inside = []

    async def check(name, release):
        async with monitor_core._memory_check_room():
            inside.append(name)
            await release.wait()

    async def scenario():
        queue_pause.set_memory('careful', 1)
        one, two = asyncio.Event(), asyncio.Event()
        a = asyncio.create_task(check('a', one))
        b = asyncio.create_task(check('b', two))
        await asyncio.sleep(0.05)
        assert inside == ['a']
        assert monitor_core.checks_active() == 1
        one.set()
        await asyncio.wait_for(a, 1)
        await asyncio.sleep(0.05)
        assert inside == ['a', 'b']
        two.set()
        await asyncio.wait_for(b, 1)
        assert monitor_core.checks_active() == 0

    asyncio.run(scenario())


def test_watch_checks_run_side_by_side_when_memory_is_fine(clean_pause):
    inside = []

    async def check(name, release):
        async with monitor_core._memory_check_room():
            inside.append(name)
            await release.wait()

    async def scenario():
        release = asyncio.Event()
        tasks = [asyncio.create_task(check(n, release)) for n in 'ab']
        await asyncio.sleep(0.05)
        assert sorted(inside) == ['a', 'b']
        release.set()
        await asyncio.wait_for(asyncio.gather(*tasks), 1)

    asyncio.run(scenario())


# -- what each kind of work uses -------------------------------------------


def test_activity_labels():
    assert Activity().labels() == {IDLE}
    assert Activity(downloads=2, slots=3).labels() == {DOWNLOADS}
    assert Activity(downloads=3, slots=3).labels() == {
        DOWNLOADS,
        DOWNLOADS_FULL,
    }
    assert Activity(checks=1, jobs=['doctor_scan']).labels() == {
        WATCH_CHECKS,
        'job:doctor_scan',
    }


def test_runs_are_kept_per_kind_of_work(tmp_path):
    now = [0.0]
    stats = UsageStats(clock=lambda: now[0])
    stats.configure(tmp_path / 'usage.json')

    def reading(used, *labels):
        now[0] += 3
        return stats.sample(used, set(labels))

    assert not reading(400, IDLE)
    assert not reading(420, IDLE)
    assert reading(900, DOWNLOADS)  # idle ended: a run of two readings
    assert not reading(1100, DOWNLOADS, DOWNLOADS_FULL)
    assert not reading(1300, DOWNLOADS, DOWNLOADS_FULL)
    assert reading(380, IDLE)
    rows = {r['key']: r for r in stats.summary()}
    assert rows[IDLE]['runs'] == 1
    assert rows[IDLE]['average'] == 410
    assert rows[IDLE]['running']
    assert rows[IDLE]['now'] == 380
    assert rows[DOWNLOADS]['peak'] == 1300
    assert rows[DOWNLOADS]['average'] == 1100
    assert rows[DOWNLOADS_FULL]['highest'] == 1300
    assert stats.highest() == 1300
    assert [r['key'] for r in stats.summary()] == [
        IDLE,
        DOWNLOADS,
        DOWNLOADS_FULL,
    ]


def test_a_single_reading_is_too_short_to_count():
    stats = UsageStats()
    stats.sample(5000, {'job:doctor_scan'})
    assert not stats.sample(400, {IDLE})
    assert {r['key'] for r in stats.summary()} == {IDLE}


def test_runs_survive_a_restart_and_only_the_last_are_kept(tmp_path):
    path = tmp_path / 'usage.json'
    stats = UsageStats()
    stats.configure(path)
    for i in range(memory_guard.RUNS_KEPT + 5):
        stats.sample(100 + i, {IDLE})
        stats.sample(100 + i, {IDLE})
        stats.sample(900, {DOWNLOADS})
        stats.sample(900, {DOWNLOADS})
        stats.sample(100, {IDLE})  # downloads ended
    stats.save()
    again = UsageStats()
    again.configure(path)
    rows = {r['key']: r for r in again.summary()}
    assert rows[DOWNLOADS]['runs'] == memory_guard.RUNS_KEPT


def test_a_broken_file_starts_empty(tmp_path):
    path = tmp_path / 'usage.json'
    path.write_text('{not json')
    stats = UsageStats()
    stats.configure(path)
    assert stats.summary() == []
    path.write_text(json.dumps({'runs': {'idle': [{'peak': 'x'}]}}))
    stats.configure(path)
    assert stats.summary() == []


# -- advice ----------------------------------------------------------------


def test_limit_keeps_the_highest_below_careful():
    # 3 GB / (0.70 * 0.85) = 5.04 GB -> 6 GB
    assert limit_for(3 * GB) == 6
    assert limit_for(1) == 1


def test_advice_with_a_container_limit():
    text = advice(
        {'used': 3 * GB, 'limit': 4 * GB, 'machine': 32 * GB},
        None,
        manual_budget=False,
        slots=6,
    )
    assert "Raise the container's memory limit from 4.0 GB to 6 GB" in text
    assert 'about 2 GB more' in text


def test_advice_without_a_limit_names_one():
    text = advice(
        {'used': 3 * GB, 'limit': None, 'machine': 16 * GB},
        4 * GB,  # a higher run seen before counts
        manual_budget=False,
        slots=6,
    )
    assert 'no container memory limit' in text
    assert 'memory limit of 7 GB' in text
    assert 'Memory budget on the Maintenance page to 6 GB' in text


def test_advice_with_a_budget_set_by_hand():
    text = advice(
        {'used': 3 * GB, 'budget': 3.5 * GB, 'limit': None},
        None,
        manual_budget=True,
        slots=6,
    )
    assert 'Raise Memory budget on the Maintenance page' in text
    assert 'to 5 GB' in text


def test_advice_when_the_computer_is_too_small():
    text = advice(
        {'used': 7 * GB, 'limit': 8 * GB, 'machine': 8 * GB},
        None,
        manual_budget=False,
        slots=10,
    )
    assert 'lower Parallel downloads (now 10)' in text


def test_describe():
    titles = {'doctor_scan': 'Doctor'}
    assert describe(Activity(), titles) == 'nothing else was running'
    assert (
        describe(
            Activity(downloads=6, slots=6, checks=2, jobs=['doctor_scan']),
            titles,
        )
        == 'downloading (all 6 slots busy), checking 2 watches and '
        'running Doctor'
    )


def _guard(sent):
    return MemoryGuard(UsageStats(), lambda *a: sent.append(a))


def test_hold_sends_the_advice_once_a_day_per_kind_of_work():
    sent = []
    guard = _guard(sent)
    busy = Activity(downloads=6, slots=6)
    high = {'level': 'hold', 'used': 3 * GB, 'budget': 3.4 * GB}
    calm = {'level': 'normal', 'used': GB, 'budget': 3.4 * GB}
    kw = {'titles': {}, 'manual_budget': False}
    assert guard.step(high, busy, **kw)[:2] == ('hold', 0)
    assert len(sent) == 1
    event, title, text = sent[0]
    assert (event, title) == ('memory', 'Memory nearly full')
    assert 'all 6 slots busy' in text
    assert 'nothing was stopped' in text
    guard.step(high, busy, **kw)  # still the same hold
    guard.step(calm, busy, **kw)
    guard.step(high, busy, **kw)  # a new hold, same work, same day
    assert len(sent) == 1
    guard.step(calm, Activity(jobs=['doctor_scan']), **kw)
    guard.step(high, Activity(jobs=['doctor_scan']), **kw)
    assert len(sent) == 2  # other work: its own advice


def test_careful_hands_the_queue_its_cap():
    guard = _guard([])
    level, cap, _ = guard.step(
        {'level': 'careful', 'used': GB, 'budget': 2 * GB},
        Activity(downloads=1, slots=6),
        titles={},
        manual_budget=False,
    )
    assert (level, cap) == ('careful', 3)


# -- the loop --------------------------------------------------------------


def test_the_loop_hands_the_level_to_the_queue(
    monkeypatch, tmp_path, clean_pause
):
    sent = []
    stats = UsageStats()
    monkeypatch.setattr(memory_guard, 'stats', stats)
    monkeypatch.setattr(
        memory_guard, 'guard', MemoryGuard(stats, lambda *a: sent.append(a))
    )
    monkeypatch.setattr(
        app_state.state, 'settings', {'max_parallel_downloads': 4}
    )
    broadcast = AsyncMock()
    monkeypatch.setattr(download_service, 'broadcast_queue_state', broadcast)
    coord = MagicMock()
    coord.running_kinds.return_value = []
    coord.memory_now.return_value = {
        'level': 'careful',
        'used': GB,
        'budget': 2 * GB,
    }

    asyncio.run(maintenance_routes.memory_guard_tick(coord))
    assert queue_pause.memory_level == 'careful'
    assert queue_pause._memory_cap == 2
    broadcast.assert_awaited_once()

    asyncio.run(maintenance_routes.memory_guard_tick(coord))
    broadcast.assert_awaited_once()  # nothing changed: nothing told

    coord.memory_now.return_value = {'level': 'normal', 'used': None}
    asyncio.run(maintenance_routes.memory_guard_tick(coord))
    assert queue_pause.memory_level == 'normal'
