"""A scheduled watch check has a time limit (monitor.CheckBudget): once it
is spent no new song starts, the watch stays due, and the scheduler moves
on to the other watches; the rest download at the next sweep."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from downtify.monitor import core as monitor


class _Downloader:
    organize_by_artist = False
    organize_by_album = False

    def __init__(self, tmp_path, clock=None) -> None:
        self.download_dir = tmp_path
        self.calls: list[str] = []
        self.clock = clock

    def download(self, song, progress_cb=None, subdir=None):
        self.calls.append(song['song_id'])
        if self.clock is not None:
            # Each song takes ten minutes.
            self.clock['now'] += 600
        return f'{song["song_id"]}.mp3'


async def _broadcast(_msg) -> None:
    return None


TRACKS = [
    {'song_id': sid, 'name': sid.upper(), 'artists': ['Artist']}
    for sid in ('a', 'b', 'c', 'd', 'e')
]


def _watch(tmp_path, monkeypatch):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    pl = db.add_playlist('pl1', 'Big Mix', 'url', 60)
    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda _id: TRACKS
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda tid: {})
    return db, pl


def _check(db, pl, downloader, budget=None) -> int:
    async def scenario():
        token = monitor._check_budget.set(budget)
        try:
            return await monitor.check_playlist(
                db.get_playlist(pl.id),
                db,
                downloader,
                _broadcast,
                asyncio.get_running_loop(),
                settings={'generate_m3u': False, 'max_parallel_downloads': 1},
            )
        finally:
            monitor._check_budget.reset(token)

    return asyncio.run(scenario())


def _fake_clock(monkeypatch) -> dict[str, float]:
    clock = {'now': 0.0}
    monkeypatch.setattr(monitor, 'monotonic', lambda: clock['now'])
    return clock


def test_a_check_out_of_time_stops_starting_songs_and_stays_due(
    tmp_path, monkeypatch
):
    db, pl = _watch(tmp_path, monkeypatch)
    clock = _fake_clock(monkeypatch)
    downloader = _Downloader(tmp_path, clock)

    # 25 minutes: songs start at 0, 10 and 20 minutes, then time is up.
    count = _check(db, pl, downloader, monitor.CheckBudget(25 * 60))

    assert count == 3
    assert downloader.calls == ['a', 'b', 'c']
    assert db.get_playlist(pl.id).last_checked is None

    # The next sweep carries on with the rest.
    count = _check(db, pl, downloader, monitor.CheckBudget(25 * 60))

    assert downloader.calls == ['a', 'b', 'c', 'd', 'e']
    assert count == 2
    assert db.get_playlist(pl.id).last_checked is not None


def test_a_check_someone_started_has_no_time_limit(tmp_path, monkeypatch):
    db, pl = _watch(tmp_path, monkeypatch)
    clock = _fake_clock(monkeypatch)
    downloader = _Downloader(tmp_path, clock)

    assert _check(db, pl, downloader) == 5
    assert db.get_playlist(pl.id).last_checked is not None


def test_a_check_within_its_time_is_marked_checked(tmp_path, monkeypatch):
    db, pl = _watch(tmp_path, monkeypatch)
    _fake_clock(monkeypatch)

    count = _check(db, pl, _Downloader(tmp_path), monitor.CheckBudget(30 * 60))

    assert count == 5
    assert db.get_playlist(pl.id).last_checked is not None


def test_the_scheduler_gives_every_due_watch_its_turn(monkeypatch):
    watches = [
        SimpleNamespace(
            id=i,
            name=name,
            enabled=True,
            kind='playlist',
            source='deezer',
            last_checked=None,
            interval_minutes=60,
        )
        for i, name in enumerate(('Huge backfill', 'Daily', 'Weekly'))
    ]
    seen: list[tuple[str, bool]] = []
    all_seen = asyncio.Event()

    async def fake_check(pl, *_a, **_k):
        budget = monitor._check_budget.get()
        seen.append((pl.name, budget is not None))
        if pl.name == 'Huge backfill':
            budget.ran_out = True  # used all of its time
        if len(seen) == len(watches):
            all_seen.set()
        return 0

    async def to_thread(fn, *args, **kwargs):
        return fn(*args, **kwargs)

    monkeypatch.setattr(monitor, 'check_watch', fake_check)
    monkeypatch.setattr(monitor, 'companion_reads', lambda _pl: False)
    monkeypatch.setattr(monitor.asyncio, 'to_thread', to_thread)

    async def scenario():
        task = asyncio.create_task(
            monitor.monitor_loop(
                SimpleNamespace(list_playlists=lambda: watches),
                object,
                _broadcast,
                asyncio.get_running_loop(),
            )
        )
        try:
            await asyncio.wait_for(all_seen.wait(), 2)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())

    assert seen == [
        ('Huge backfill', True),
        ('Daily', True),
        ('Weekly', True),
    ]
    # Nothing is left set once the sweep is done.
    assert monitor._check_budget.get() is None
