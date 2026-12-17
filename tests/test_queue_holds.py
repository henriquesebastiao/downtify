"""Named holds beside Focus: they stop normal downloads only, and
neither Resume nor Focus ending lifts them."""

from __future__ import annotations

import asyncio

import pytest

from downtify.downloads.queue import QueuePause


async def _waits(wait) -> asyncio.Task:
    task = asyncio.create_task(wait)
    await asyncio.sleep(0.05)
    assert not task.done()
    return task


@pytest.mark.asyncio
async def test_named_hold_blocks_normal_only():
    pause = QueuePause()
    pause.hold('companion')
    waiting = await _waits(pause.wait_for_start())
    await asyncio.wait_for(pause.wait_for_start(maintenance=True), 1)
    pause.release('companion')
    await asyncio.wait_for(waiting, 1)


@pytest.mark.asyncio
async def test_release_lets_normal_start():
    pause = QueuePause()
    pause.hold('companion')
    assert pause.blocked is True
    pause.release('companion')
    assert pause.blocked is False
    await asyncio.wait_for(pause.wait(), 1)


@pytest.mark.asyncio
async def test_focus_off_keeps_named_hold():
    pause = QueuePause()
    pause.focus_on()
    pause.hold('companion')
    waiting = await _waits(pause.wait())
    pause.focus_off()
    await asyncio.sleep(0.05)
    assert not waiting.done()
    assert pause.blocked is True
    pause.release('companion')
    await asyncio.wait_for(waiting, 1)


@pytest.mark.asyncio
async def test_resume_does_not_clear_named_hold():
    pause = QueuePause()
    pause.pause()
    pause.hold('companion')
    pause.resume()
    assert pause.paused is False
    assert pause.blocked is True
    pause.release('companion')
    assert pause.blocked is False


def test_status_lists_holds():
    pause = QueuePause()
    assert pause.status()['holds'] == []
    pause.hold('companion')
    pause.hold('companion')
    assert pause.status()['holds'] == ['companion']
    assert pause.holds == frozenset({'companion'})
    # Normal downloads wait: the page reads it as paused.
    assert pause.status()['paused'] is True


def test_releasing_an_unknown_hold_is_harmless():
    pause = QueuePause()
    pause.release('nobody')
    assert pause.blocked is False


@pytest.mark.asyncio
async def test_active_leaves_maintenance_out_while_only_a_hold_waits():
    pause = QueuePause()
    pause.hold('companion')
    async with pause.running(maintenance=True):
        assert pause.active == 0


def test_status_tells_the_ordinary_pause_apart():
    pause = QueuePause()
    pause.hold('companion')
    assert pause.status()['user_paused'] is False
    pause.pause()
    assert pause.status()['user_paused'] is True
