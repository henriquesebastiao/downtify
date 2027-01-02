"""slskd refusing searches as one too many (HTTP 429): one gate for the
whole process, and a refused song is neither a miss nor an outage."""

from __future__ import annotations

import json
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from downtify.downloads import downloader
from downtify.monitor import core as monitor_core
from downtify.services import downloads as download_service
from downtify.services import settings as app_settings
from downtify.sources import slskd, slskd_outage, slskd_search_limit
from downtify.sources.slskd_search_limit import (
    BusyPolicy,
    SearchGate,
    SlskdBusyError,
    busy_policy,
    gate,
    limit,
    retry_after_seconds,
)
from downtify.upgrade import low_bitrate, youtube_upgrade

SONG = {'name': 'Light', 'artists': ['Tom Jung'], 'duration': 200}
SETTINGS = {
    'enabled': True,
    'base_url': 'https://slskd.example',
    'api_key': 'key',
    'search_limit': 0,
    'busy_retries': 3,
}


class _Clock:
    """Time that only passes when somebody sleeps."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = _Clock()
    monkeypatch.setattr(slskd.time, 'monotonic', fake.monotonic)
    monkeypatch.setattr(slskd.time, 'sleep', fake.sleep)
    # The longest wait each time: no luck in the numbers below.
    monkeypatch.setattr(
        slskd_search_limit.random, 'uniform', lambda low, high: high
    )
    return fake


class _Slskd:
    """slskd's API: refuses searches while *refuse* says so, and finds
    nothing for the others."""

    def __init__(self, monkeypatch) -> None:
        self.refuse: Any = lambda: False
        self.headers: dict[str, str] = {}
        self.asked: list[str] = []
        self.taken: list[str] = []
        monkeypatch.setattr(
            slskd.SlskdClient, '_request', lambda _, *a, **k: self(*a, **k)
        )

    def __call__(self, method, path, *, json_body=None):
        if method != 'POST':
            if path.startswith('/api/v0/searches/'):
                return {'isComplete': True, 'fileCount': 0}
            return {}
        self.asked.append(json_body['searchText'])
        if self.refuse():
            request = httpx.Request(method, 'https://slskd.example')
            raise httpx.HTTPStatusError(
                '429',
                request=request,
                response=httpx.Response(
                    429, request=request, headers=self.headers
                ),
            )
        self.taken.append(json_body['searchText'])
        return {'id': 'abc'}


@pytest.fixture
def server(monkeypatch, clock):
    return _Slskd(monkeypatch)


def _times(count: int):
    """Refuse the next *count* searches."""

    left = [True] * count
    return lambda: bool(left and left.pop())


# -- the gate -----------------------------------------------------------


def test_the_wait_doubles_up_to_the_longest_and_starts_over(clock):
    policy = BusyPolicy(retries=9, wait=2, longest=10)
    door = SearchGate()
    waits = [door.refused(0, policy, None) for _ in range(5)]
    assert waits == [2, 4, 8, 10, 10]
    assert door.wait_left(4) == 6
    assert door.accepted() == 5
    assert door.wait_left(4) == 0
    assert door.refused(20, policy, None) == 2


def test_the_wait_has_jitter():
    policy = BusyPolicy(wait=8, longest=60)
    waits = {SearchGate().refused(0, policy, None) for _ in range(50)}
    assert len(waits) > 10
    assert all(4 <= wait <= 8 for wait in waits)


def test_retry_after_wins_when_it_is_longer(clock):
    policy = BusyPolicy(wait=2, longest=10)
    assert SearchGate().refused(0, policy, 45) == 45
    assert SearchGate().refused(0, policy, 1) == 2
    # Nobody is made to wait for a day.
    assert SearchGate().refused(0, policy, 86400) == 3600


def test_retry_after_header():
    assert retry_after_seconds('30') == 30
    later = datetime.now(timezone.utc) + timedelta(seconds=90)
    assert 80 < retry_after_seconds(format_datetime(later, True)) <= 90
    assert retry_after_seconds('Wed, 21 Oct 2015 07:28:00 GMT') == 0
    for nothing in (None, '', 'soon', '-5', '²'):
        assert retry_after_seconds(nothing) is None


# -- settings -----------------------------------------------------------


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [
        ({}, (8, 1, 60)),
        ({'busy_retries': 0}, (0, 1, 60)),
        (
            {
                'busy_retries': '99',
                'busy_wait_seconds': 0,
                'busy_wait_max_seconds': 'x',
            },
            (20, 1, 60),
        ),
        # The longest wait is never below the first.
        ({'busy_wait_seconds': 30, 'busy_wait_max_seconds': 5}, (8, 30, 30)),
    ],
)
def test_busy_settings(raw, expected):
    assert busy_policy(raw) == expected
    saved = app_settings.effective_slskd_settings({'slskd': raw})
    assert busy_policy(saved) == expected


def test_the_downloader_gets_the_saved_limits():
    """It copies the settings it knows, one by one."""

    saved = app_settings.effective_slskd_settings({
        'slskd': {
            'search_limit': 7,
            'busy_retries': 2,
            'busy_wait_seconds': 3,
            'busy_wait_max_seconds': 40,
        }
    })
    used = downloader.Downloader._normalize_slskd_settings(saved)
    assert slskd_search_limit.limit_of(used) == 7
    assert busy_policy(used) == (2, 3, 40)


# -- one search ---------------------------------------------------------


def test_a_refused_search_backs_off_and_recovers(server, clock):
    server.refuse = _times(3)
    client = slskd.SlskdClient(SETTINGS)
    assert client.start_search('a b') == 'abc'
    assert server.asked == ['a b'] * 4
    assert clock.slept == [1, 2, 4]
    # For the caller's deadline.
    assert client.search_waited == 7
    assert gate.wait_left(clock.now) == 0


def test_retry_after_is_kept_to(server, clock):
    server.refuse = _times(1)
    server.headers = {'Retry-After': '25'}
    assert slskd.SlskdClient(SETTINGS).start_search('a b') == 'abc'
    assert clock.now == 1025


def test_a_long_retry_after_is_not_sat_out_on_a_slot(server, clock):
    server.refuse = _times(1)
    server.headers = {'Retry-After': '900'}
    with pytest.raises(SlskdBusyError):
        slskd.SlskdClient(SETTINGS).start_search('a b')
    assert clock.now == 1000
    assert gate.wait_left(clock.now) == 900


def test_retries_are_bounded_and_the_turn_is_given_back(server):
    server.refuse = lambda: True
    assert limit.take(1, 1000) == 0
    with pytest.raises(SlskdBusyError):
        slskd.SlskdClient(SETTINGS).start_search('a b')
    assert len(server.asked) == SETTINGS['busy_retries'] + 1
    assert limit.take(1, 1000) == 0


def test_a_turn_counts_from_when_slskd_took_the_search(server, clock):
    server.refuse = _times(3)
    limit.take(1, clock.now)
    slskd.SlskdClient(SETTINGS).start_search('a b')
    assert limit.take(1, clock.now) == slskd_search_limit.WINDOW_SECONDS


def test_a_waiting_search_can_be_cancelled(server):
    class Cancelled(Exception):
        pass

    def cancel() -> None:
        if server.asked:
            raise Cancelled

    server.refuse = lambda: True
    with pytest.raises(Cancelled):
        slskd.SlskdClient(SETTINGS).start_search('a b', cancel_check=cancel)
    assert len(server.asked) == 1
    assert not gate.posting.locked()


# -- a song -------------------------------------------------------------


def test_other_spellings_are_not_tried_while_slskd_is_busy(server):
    server.refuse = lambda: True
    with pytest.raises(SlskdBusyError):
        slskd.download_from_slskd(dict(SONG), SETTINGS)
    assert len(set(server.asked)) == 1


def test_waiting_for_slskd_is_not_the_songs_own_time(server, clock):
    slskd.download_from_slskd(dict(SONG), SETTINGS)
    normal = len(server.taken)
    server.taken.clear()

    server.refuse = _times(3)
    server.headers = {'Retry-After': '50'}
    slskd.download_from_slskd(
        dict(SONG), {**SETTINGS, 'download_timeout_seconds': 30}
    )
    assert clock.now >= 1150
    assert len(server.taken) == normal


def _downloader(monkeypatch, heard: list) -> tuple[Any, list]:
    """A downloader with slskd first and YouTube after it."""

    fake = downloader.Downloader.__new__(downloader.Downloader)
    fake.audio_providers = ['slskd', 'youtube']
    fake.slskd_settings = dict(SETTINGS)
    fake.deemix_settings = {}
    fake.on_outcome = lambda song, outcome, name: heard.append((song, outcome))
    youtube: list = []
    monkeypatch.setattr(
        downloader,
        'find_match_youtube_only',
        lambda song: youtube.append(song) or 'video',
    )
    monkeypatch.setattr(
        fake,
        '_download',
        lambda song, progress, subdir, *cancel: fake._resolve_source(
            song, progress
        )[2],
        raising=False,
    )
    return fake, youtube


def test_a_song_waits_for_slskd_instead_of_going_to_youtube(
    server, monkeypatch
):
    heard: list = []
    fake, youtube = _downloader(monkeypatch, heard)
    messages: list[str] = []
    # More than one try of the song puts up with.
    server.refuse = _times(SETTINGS['busy_retries'] + 2)
    source = fake.download(
        dict(SONG), lambda pct, text, *rest: messages.append(text)
    )
    # slskd searched for it in the end and had nothing: now YouTube.
    assert server.taken
    assert source == 'youtube'
    assert len(youtube) == 1
    assert 'slskd · busy, waiting to search' in messages


def test_a_slskd_that_stays_busy_is_no_miss_and_no_outage(server, monkeypatch):
    heard: list = []
    fake, youtube = _downloader(monkeypatch, heard)
    server.refuse = lambda: True
    with pytest.raises(SlskdBusyError):
        fake.download(dict(SONG))
    assert not youtube
    ((song, outcome),) = heard
    assert outcome == 'failed'
    assert 'slskd_miss' not in song

    recorded: list = []
    monkeypatch.setattr(
        download_service,
        'state',
        SimpleNamespace(
            settings={'slskd': {'enabled': True}},
            slskd_misses=SimpleNamespace(
                record=lambda *a, **k: recorded.append(a)
            ),
            download_log=None,
            loop=None,
        ),
    )
    slskd_outage.watch.reset()
    slskd_outage.watch.note('unreachable', 25)
    download_service.record_download_outcome(song, outcome)
    assert not recorded
    # Neither one more nor started over.
    assert slskd_outage.watch.streak == 1
    slskd_outage.watch.reset()


def test_a_watch_does_not_count_a_busy_slskd_as_a_failure():
    failures: list = []
    db: Any = SimpleNamespace(
        history=SimpleNamespace(record_failure=lambda *a: failures.append(a))
    )
    monitor_core._record_failure(db, 1, SONG, SlskdBusyError('busy'))
    assert not failures
    monitor_core._record_failure(db, 1, SONG, RuntimeError('gone'))
    assert len(failures) == 1


def test_maintenance_leaves_the_file_for_later(server):
    server.refuse = lambda: True
    with pytest.raises(low_bitrate.UpgradeError) as raised:
        low_bitrate.search_candidates(dict(SONG), SETTINGS, 128)
    assert raised.value.code == 'slskd_busy'
    outcome = youtube_upgrade._from_error(raised.value)
    assert (outcome.status, outcome.reason) == ('stopped', 'busy')


# -- side by side, over real HTTP ---------------------------------------


class _OneAtATime(BaseHTTPRequestHandler):
    """What slskd's ``SearchesController.Post`` does."""

    slot = threading.Lock()
    answers: Counter = Counter()

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers['Content-Length']))
        code = 429
        if self.slot.acquire(blocking=False):
            time.sleep(0.02)
            self.slot.release()
            code = 200
        self.answers[code] += 1
        body = json.dumps({'id': 'abc'}).encode()
        self.send_response(code)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def one_at_a_time():
    _OneAtATime.answers = Counter()
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), _OneAtATime)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{httpd.server_port}'
    httpd.shutdown()
    httpd.server_close()
    thread.join(5)


def _all_at_once(url: str, count: int) -> list:
    found: list = []
    ready = threading.Barrier(count)

    def search(number: int) -> None:
        client = slskd.SlskdClient({**SETTINGS, 'base_url': url})
        ready.wait()
        found.append(client.start_search(f'song {number}'))

    threads = [
        threading.Thread(target=search, args=(n,)) for n in range(count)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    return found


def test_downtifys_own_searches_never_collide(one_at_a_time):
    assert _all_at_once(one_at_a_time, 8) == ['abc'] * 8
    assert _OneAtATime.answers == {200: 8}


def test_searches_recover_when_another_program_holds_slskd(
    one_at_a_time, monkeypatch
):
    monkeypatch.setattr(
        slskd_search_limit.random, 'uniform', lambda low, high: 0.1
    )
    _OneAtATime.slot.acquire()
    timer = threading.Timer(0.15, _OneAtATime.slot.release)
    timer.start()
    assert _all_at_once(one_at_a_time, 6) == ['abc'] * 6
    timer.join()
    assert _OneAtATime.answers[200] == 6
    # One tries for all, not each for itself.
    assert 1 <= _OneAtATime.answers[429] <= 3
