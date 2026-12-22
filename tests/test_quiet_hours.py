"""Quiet hours: scheduled watch checks and maintenance jobs wait, what
someone starts by hand doesn't."""

from __future__ import annotations

import asyncio
from datetime import datetime
from types import SimpleNamespace

import pytest

from downtify.core import quiet_hours
from downtify.integrations.notifications import Task
from downtify.maintenance.coordinator import Coordinator
from downtify.maintenance.memory import MemoryReading
from downtify.monitor import core as monitor
from downtify.services import settings


def _on(**extra):
    return {'quiet_hours': {'enabled': True, **extra}}


@pytest.mark.parametrize(
    ('start', 'end', 'at', 'held'),
    [
        ('18:00', '23:00', '17:59', False),
        ('18:00', '23:00', '18:00', True),
        ('18:00', '23:00', '22:59', True),
        ('18:00', '23:00', '23:00', False),
        # Past midnight.
        ('22:00', '06:30', '23:15', True),
        ('22:00', '06:30', '06:29', True),
        ('22:00', '06:30', '06:30', False),
        ('22:00', '06:30', '12:00', False),
        # No time at all, not the whole day.
        ('08:00', '08:00', '08:00', False),
    ],
)
def test_the_window(start, end, at, held):
    now = datetime.fromisoformat(f'2026-12-21T{at}')
    until = quiet_hours.held_until(_on(start=start, end=end), 'jobs', now)
    assert until == (end if held else None)


def test_off_or_not_ticked_holds_nothing():
    now = datetime(2026, 12, 21, 19)
    assert quiet_hours.held_until({}, 'jobs', now) is None
    assert quiet_hours.held_until(None, 'watches', now) is None
    assert quiet_hours.held_until(_on(jobs=False), 'jobs', now) is None
    assert quiet_hours.held_until(_on(jobs=False), 'watches', now) == '23:00'


def test_bad_settings_become_defaults(tmp_path):
    assert quiet_hours.clean({'start': '25:00', 'end': '9', 'jobs': 1}) == (
        quiet_hours.DEFAULTS
    )
    path = tmp_path / 'settings.json'
    path.write_text('{"quiet_hours": {"enabled": true, "end": "x"}}')
    loaded = settings.load_settings(path)['quiet_hours']
    assert loaded['enabled'] is True
    assert loaded['end'] == '23:00'


class _Rig:
    def __init__(self, path=None) -> None:
        self.until = '23:00'
        self.now = 1000.0
        self.started: list[str] = []
        self.tasks: list[Task] = []
        self.coord = Coordinator(
            sources=lambda: list(self.tasks),
            settings=lambda: {'memory_budget_gb': 1},
            read=lambda: MemoryReading(1, None, None, 'x'),
            clock=lambda: self.now,
            emit=lambda *_: None,
            quiet_until=lambda: self.until,
        )
        if path is not None:
            self.coord.configure(path)

    def ask(self, kind, **kwargs):
        return self.coord.request(
            kind, lambda: self.started.append(kind), **kwargs
        )


def test_a_scheduled_job_waits_for_the_end_of_quiet_hours():
    rig = _Rig()
    rig.ask('loudness', scheduled=True)
    rig.coord.tick()
    assert rig.started == []
    assert rig.coord.view()['quiet_until'] == '23:00'
    rig.until = None
    rig.coord.tick()
    assert rig.started == ['loudness']
    assert rig.coord.view()['quiet_until'] is None


def test_a_job_started_by_hand_goes_past_the_held_one():
    rig = _Rig()
    rig.ask('loudness', scheduled=True)
    rig.ask('upgrade_scan')
    rig.coord.tick()
    assert rig.started == ['upgrade_scan']
    assert [r['kind'] for r in rig.coord.view()['waiting']] == ['loudness']


def test_asking_by_hand_for_the_held_job_lets_it_go():
    rig = _Rig()
    rig.ask('doctor_health', scheduled=True)
    rig.ask('doctor_health')
    assert len(rig.coord.view()['waiting']) == 1
    rig.coord.tick()
    assert rig.started == ['doctor_health']


def test_a_restart_still_knows_which_job_was_scheduled(tmp_path):
    path = tmp_path / 'maintenance.json'
    _Rig(path).ask('loudness', scheduled=True)
    again = _Rig(path)
    again.now += 100
    again.coord.tick()
    assert len(again.coord.view()['waiting']) == 1
    assert again.coord.view()['quiet_until'] == '23:00'


def test_a_check_that_runs_stops_starting_songs():
    held = {'on': False}
    budget = monitor.CheckBudget(3600, lambda: held['on'])
    assert not budget.spent()
    held['on'] = True
    assert budget.spent()
    # And it stays due, also when quiet hours end meanwhile.
    held['on'] = False
    assert budget.ran_out


@pytest.mark.parametrize('held', [True, False])
def test_the_scheduler_starts_no_check(monkeypatch, held):
    watch = SimpleNamespace(
        id=1,
        name='Mix',
        enabled=True,
        source='deezer',
        kind='playlist',
        spotify_id='x',
        last_checked=None,
        interval_minutes=60,
    )
    checked = []

    async def check(pl, *_args, **_kwargs):
        checked.append(pl.id)
        return 0

    async def stop(_seconds):
        raise asyncio.CancelledError

    monkeypatch.setattr(monitor, 'check_watch', check)
    monkeypatch.setattr(
        monitor.quiet_hours,
        'held_until',
        lambda _settings, _what: '23:00' if held else None,
    )

    async def scenario():
        monkeypatch.setattr(monitor.asyncio, 'sleep', stop)
        with pytest.raises(asyncio.CancelledError):
            await monitor.monitor_loop(
                SimpleNamespace(list_playlists=lambda: [watch]),
                object,
                None,
                asyncio.get_running_loop(),
                {},
            )

    asyncio.run(scenario())
    assert checked == ([] if held else [1])
