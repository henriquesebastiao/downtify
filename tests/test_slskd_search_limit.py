"""The shared limit on Soulseek searches, and slskd's "one at a time"."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from downtify.services import settings as app_settings
from downtify.sources import slskd, slskd_search_limit
from downtify.sources.slskd_search_limit import SearchLimit
from downtify.upgrade import low_bitrate

SONG = {'name': 'Light', 'artists': ['Tom Jung'], 'duration': 200}
SETTINGS = {
    'enabled': True,
    'base_url': 'https://slskd.example',
    'api_key': 'key',
    'download_timeout_seconds': 30,
}


class _Clock:
    """Time that only passes when somebody sleeps."""

    def __init__(self) -> None:
        self.now = 1000.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = _Clock()
    monkeypatch.setattr(slskd.time, 'monotonic', fake.monotonic)
    monkeypatch.setattr(slskd.time, 'sleep', fake.sleep)
    return fake


# -- the count ----------------------------------------------------------


def test_searches_over_the_limit_wait_for_the_oldest_to_age_out():
    limit = SearchLimit(window=220)
    assert limit.take(2, now=0) == 0
    assert limit.take(2, now=100) == 0
    assert limit.take(2, now=120) == 100
    # A refused turn isn't counted.
    assert limit.take(2, now=219) == 1
    assert limit.take(2, now=220) == 0
    assert limit.take(2, now=221) == 99


def test_zero_is_no_limit_but_searches_are_still_counted():
    limit = SearchLimit(window=220)
    assert all(limit.take(0, now=0) == 0 for _ in range(100))
    # Turned on later, it knows of the searches just made.
    assert limit.take(34, now=10) == 210


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [
        (None, 34),
        ('', 34),
        (0, 0),
        ('0', 0),
        ('20', 20),
        (-3, 0),
        (5000, 1000),
        ('x', 34),
    ],
)
def test_search_limit_setting(raw, expected):
    settings = {} if raw is None else {'search_limit': raw}
    assert slskd_search_limit.limit_of(settings) == expected
    saved = app_settings.effective_slskd_settings({'slskd': settings})
    assert saved['search_limit'] == expected


# -- downloads ----------------------------------------------------------


class _Client:
    """slskd that answers every search with nothing."""

    base_url = 'https://slskd.example'
    search_retries = 5

    def __init__(self, clock: _Clock) -> None:
        self.clock = clock
        self.started: list[float] = []

    @staticmethod
    def configured() -> bool:
        return True

    @staticmethod
    def can_connect() -> bool:
        return True

    @staticmethod
    def server_state() -> None:
        return None

    def start_search(self, query: str, **kwargs: Any) -> str:
        self.started.append(self.clock.now)
        return 'search-1'

    @staticmethod
    def wait_search_complete(*args: Any, **kwargs: Any) -> bool:
        return True

    @staticmethod
    def search_responses(search_id: str) -> list:
        return []

    @staticmethod
    def delete_search(search_id: str) -> None:
        pass


@pytest.fixture
def client(monkeypatch, clock):
    fake = _Client(clock)
    monkeypatch.setattr(slskd, 'SlskdClient', lambda settings: fake)
    monkeypatch.setattr(slskd, '_SLSKD_SEM', None)
    return fake


def _busiest(started: list[float]) -> int:
    window = slskd_search_limit.WINDOW_SECONDS
    return max(
        sum(1 for other in started if at <= other < at + window)
        for at in started
    )


def test_a_download_waits_its_turn_and_keeps_its_own_time(client):
    """More queries than the limit: each is still searched, although the
    waits are far longer than the download's own 30 s."""

    messages: list[str] = []
    slskd.download_from_slskd(
        dict(SONG), {**SETTINGS, 'search_limit': 0}, None
    )
    unlimited = len(client.started)
    assert unlimited > 2
    client.started.clear()
    client.clock.now += 1000

    slskd.download_from_slskd(
        dict(SONG),
        {**SETTINGS, 'search_limit': 2},
        lambda pct, text, *rest: messages.append(text),
    )
    assert len(client.started) == unlimited
    assert _busiest(client.started) == 2
    assert 'slskd · waiting to search' in messages


def test_searching_harder_waits_too_and_keeps_its_time(client):
    ladder = app_settings.effective_slskd_settings({'slskd': {}})['ladder']
    ladder = {**ladder, 'search_harder': True, 'harder_timeout_seconds': 60}
    slskd.download_from_slskd(
        dict(SONG), {**SETTINGS, 'search_limit': 0, 'ladder': ladder}
    )
    unlimited = len(client.started)
    client.started.clear()
    client.clock.now += 1000

    slskd.download_from_slskd(
        dict(SONG), {**SETTINGS, 'search_limit': 2, 'ladder': ladder}
    )
    assert len(client.started) == unlimited
    assert _busiest(client.started) == 2


def test_a_waiting_download_can_be_cancelled(client):
    class Cancelled(Exception):
        pass

    def cancel() -> None:
        if client.started:
            raise Cancelled

    with pytest.raises(Cancelled):
        slskd.download_from_slskd(
            dict(SONG),
            {**SETTINGS, 'search_limit': 1},
            cancel_check=cancel,
        )
    assert len(client.started) == 1


def test_maintenance_searches_share_the_limit(client):
    slskd.download_from_slskd(dict(SONG), {**SETTINGS, 'search_limit': 0})
    before = client.clock.now
    done = len(client.started)
    low_bitrate.search_candidates(
        dict(SONG), {**SETTINGS, 'search_limit': done}, 128, client=client
    )
    assert len(client.started) > done
    assert client.started[done] >= before + slskd_search_limit.WINDOW_SECONDS


# -- slskd takes one new search at a time (HTTP 429) --------------------


def _refusing(monkeypatch, codes: list[int]) -> tuple[Any, list[str]]:
    """A client whose slskd answers with *codes*, then takes the search."""

    real = slskd.SlskdClient(SETTINGS)
    asked: list[str] = []

    def request(method, path, *, json_body=None):
        asked.append(json_body['searchText'])
        if codes:
            code = codes.pop(0)
            req = httpx.Request(method, 'https://slskd.example')
            raise httpx.HTTPStatusError(
                str(code),
                request=req,
                response=httpx.Response(code, request=req),
            )
        return {'id': 'abc'}

    monkeypatch.setattr(real, '_request', request)
    return real, asked


def test_a_search_refused_as_busy_is_asked_again(monkeypatch, clock):
    client, asked = _refusing(monkeypatch, [429, 429])
    assert client.start_search('a b') == 'abc'
    assert asked == ['a b'] * 3


def test_a_search_refused_as_busy_forever_gives_up(monkeypatch, clock):
    client, asked = _refusing(monkeypatch, [429] * 1000)
    with pytest.raises(slskd.SlskdBusyError):
        client.start_search('a b')
    assert 1 < len(asked) < 50


def test_other_refusals_are_not_asked_again(monkeypatch, clock):
    client, asked = _refusing(monkeypatch, [409])
    assert client.start_search('a b') is None
    assert asked == ['a b']
