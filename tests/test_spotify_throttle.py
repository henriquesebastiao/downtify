"""Waiting as long as Spotify asks when it says "too many requests"
(downtify/metadata/spotify_throttle.py), and watches read meanwhile being read
again instead of waiting their whole interval (downtify/monitor/core.py)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from downtify.metadata import spotify, spotify_throttle
from downtify.metadata.spotify_throttle import (
    SpotifyRateLimited,
    retry_after_seconds,
)
from downtify.monitor import core as monitor


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(round(seconds, 3))
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = _Clock()
    spotify_throttle.reset()
    monkeypatch.setattr(spotify_throttle, '_clock', fake.time)
    monkeypatch.setattr(spotify_throttle, '_sleep', fake.sleep)
    yield fake
    spotify_throttle.reset()


def _answers(monkeypatch, *responses):
    """``httpx.get`` answers *responses* in turn (status or (status,
    Retry-After)); the URLs asked for."""

    queue = list(responses)
    asked: list[str] = []

    def fake_get(url, **_kw):
        asked.append(url)
        status, retry = (
            queue.pop(0)
            if isinstance(queue[0], tuple)
            else (queue.pop(0), None)
        )
        headers = {'Retry-After': retry} if retry is not None else {}
        return httpx.Response(
            status,
            headers=headers,
            request=httpx.Request('GET', url),
            text='ok',
        )

    monkeypatch.setattr(httpx, 'get', fake_get)
    return asked


# ── Retry-After ────────────────────────────────────────────────────────


def test_retry_after_in_seconds_or_as_a_date():
    now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    later = format_datetime(now + timedelta(seconds=90), usegmt=True)

    assert retry_after_seconds('30') == 30
    assert retry_after_seconds(later, now) == 90
    assert retry_after_seconds('') is None
    assert retry_after_seconds('soon') is None


# ── The gate ────────────────────────────────────────────────────────────


def test_waits_as_long_as_spotify_asks_then_tries_again(clock, monkeypatch):
    asked = _answers(monkeypatch, (429, '7'), 200)

    response = spotify_throttle.get('https://open.spotify.com/embed/x')

    assert response.status_code == 200
    assert clock.slept == [7]
    assert len(asked) == 2


def test_every_request_waits_while_spotify_is_limiting(clock, monkeypatch):
    _answers(monkeypatch, (429, '10'), 200, 200)
    spotify_throttle.get('https://open.spotify.com/a')
    clock.slept.clear()

    # Another request right after the hold ended goes straight through.
    spotify_throttle.get('https://open.spotify.com/b')
    assert clock.slept == []

    # One that arrives during a hold waits the rest of it.
    spotify_throttle._hold(4)
    clock.now += 1
    _answers(monkeypatch, 200)
    spotify_throttle.get('https://open.spotify.com/c')
    assert clock.slept == [3]


def test_without_retry_after_the_pause_grows(clock, monkeypatch):
    _answers(monkeypatch, 429, 429, 200)

    spotify_throttle.get('https://open.spotify.com/x')

    assert clock.slept == [5, 10]


def test_a_long_wait_fails_at_once_instead_of_sleeping(clock, monkeypatch):
    asked = _answers(monkeypatch, (429, '3600'))

    with pytest.raises(SpotifyRateLimited, match='60 minutes'):
        spotify_throttle.get('https://open.spotify.com/x')
    # Until then nothing is sent to Spotify.
    with pytest.raises(SpotifyRateLimited):
        spotify_throttle.get('https://open.spotify.com/y')

    assert len(asked) == 1
    assert clock.slept == []
    assert spotify_throttle.limited_count() == 1


def test_still_limited_after_every_try_answers_the_429(clock, monkeypatch):
    _answers(monkeypatch, *[(429, '1')] * spotify_throttle.ATTEMPTS)

    response = spotify_throttle.get('https://open.spotify.com/x')

    assert response.status_code == 429


def test_the_embed_page_goes_through_the_gate(clock, monkeypatch):
    asked = _answers(monkeypatch, (429, '2'), 200)
    monkeypatch.setattr(spotify.time, 'sleep', lambda _s: None)

    with pytest.raises(ValueError, match='payload not found'):
        spotify._fetch_embed_json('track', 'abc')

    assert clock.slept == [2]
    assert len(asked) == 2


# ── Watches ─────────────────────────────────────────────────────────────


class _Downloader:
    organize_by_artist = False
    organize_by_album = False

    def __init__(self, tmp_path) -> None:
        self.download_dir = tmp_path
        self.calls: list[str] = []

    def download(self, song, progress_cb=None, subdir=None):
        self.calls.append(song['song_id'])
        return f'{song["song_id"]}.mp3'


async def _broadcast(_msg) -> None:
    return None


def _check(tmp_path, monkeypatch, read):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    pl = db.add_playlist('pl1', 'Weekly Mix', 'url', 60)
    monkeypatch.setattr(monitor.spotify, 'playlist_tracks_from_id', read)
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda tid: {})
    downloader = _Downloader(tmp_path)

    async def scenario():
        return await monitor.check_playlist(
            pl,
            db,
            downloader,
            _broadcast,
            asyncio.get_running_loop(),
            settings={'generate_m3u': False},
        )

    count = asyncio.run(scenario())
    return count, db.get_playlist(pl.id), downloader


def _limited_now() -> None:
    with spotify_throttle._lock:
        spotify_throttle._limited += 1


def test_a_watch_spotify_limited_is_read_again_soon(
    tmp_path, monkeypatch, clock
):
    def read(_id):
        _limited_now()
        raise SpotifyRateLimited(600)

    count, pl, _ = _check(tmp_path, monkeypatch, read)

    assert count == 0
    # Not marked as checked: the scheduler reads it once Spotify allows,
    # not after its whole interval.
    assert pl.last_checked is None


def test_a_read_limited_part_way_downloads_and_forgets_nothing(
    tmp_path, monkeypatch, clock
):
    def read(_id):
        # A page came back limited: the list is short.
        _limited_now()
        return [{'song_id': 'a', 'name': 'A', 'artists': ['Artist']}]

    count, pl, downloader = _check(tmp_path, monkeypatch, read)

    assert count == 0
    assert downloader.calls == []
    assert pl.last_checked is None


def test_any_other_failure_still_counts_as_checked(
    tmp_path, monkeypatch, clock
):
    def read(_id):
        raise RuntimeError('Playlist not found')

    _, pl, _ = _check(tmp_path, monkeypatch, read)

    assert pl.last_checked is not None


def test_a_normal_read_still_downloads(tmp_path, monkeypatch, clock):
    tracks = [{'song_id': 'b', 'name': 'B', 'artists': ['Artist']}]

    count, pl, downloader = _check(tmp_path, monkeypatch, lambda _id: tracks)

    assert count == 1
    assert downloader.calls == ['b']
    assert pl.last_checked is not None
