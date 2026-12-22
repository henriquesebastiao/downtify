"""A Soulseek user who kept a transfer waiting is asked after equally
good ones, never skipped (``downtify/sources/slskd_peers.py``)."""

from __future__ import annotations

import pytest

from downtify.sources import slskd, slskd_peers
from downtify.sources.quality_ladder import DEFAULT_LADDER, order_for_step

HOUR = 3600
DAY = 24 * HOUR


def _row(user: str, kbps: int = 320, score: int = 100) -> dict:
    return {
        'username': user,
        'filename': f'{user}\\Song.mp3',
        'bitRate': kbps,
        'match_score': score,
    }


def _order(*rows: dict) -> list[str]:
    found = order_for_step(list(rows), DEFAULT_LADDER, 'normal', frozenset())
    return [row['username'] for row in found]


def test_who_stalled_is_asked_after_an_equally_good_file():
    slskd_peers.stalled('flaky')
    assert _order(_row('flaky'), _row('fine')) == ['fine', 'flaky']
    # Also when their copy matches a little better.
    assert _order(_row('flaky', score=120), _row('fine')) == ['fine', 'flaky']


def test_who_stalled_is_never_skipped():
    for day in range(6):
        slskd_peers.stalled('flaky', now=slskd_peers.time.monotonic() - day)
    assert _order(_row('flaky')) == ['flaky']
    # A better file is still asked for first.
    assert _order(_row('fine', kbps=256), _row('flaky')) == ['flaky', 'fine']


def test_one_bad_evening_is_soon_forgotten():
    # Their connection drops with ten songs asked of them.
    for minute in range(10):
        slskd_peers.stalled('flaky', now=minute * 60)
    last = 9 * 60
    assert slskd_peers.goes_last('flaky', now=last + 29 * 60)
    assert not slskd_peers.goes_last('flaky', now=last + 31 * 60)


@pytest.mark.parametrize(
    ('times', 'hours'), [(1, 0.5), (2, 3), (3, 24), (6, 24)]
)
def test_only_who_keeps_stalling_goes_last_for_long(times, hours):
    for i in range(times):
        slskd_peers.stalled('flaky', now=i * 2 * HOUR)
    last = (times - 1) * 2 * HOUR
    assert slskd_peers.goes_last('flaky', now=last + hours * HOUR - 1)
    assert not slskd_peers.goes_last('flaky', now=last + hours * HOUR + 1)


def test_a_week_without_a_stall_starts_over():
    for i in range(3):
        slskd_peers.stalled('flaky', now=i * 2 * HOUR)
    later = 4 * HOUR + 7 * DAY + 1
    slskd_peers.stalled('flaky', now=later)
    assert not slskd_peers.goes_last('flaky', now=later + HOUR)


class _Client:
    """slskd with one transfer, stuck in *state*."""

    def __init__(self, transfer):
        self.transfer = transfer

    def find_transfer(self, username, filename):
        return self.transfer


def _wait(tmp_path, transfer, monkeypatch, arrives=False):
    clock = iter(range(0, 100_000, 40))
    monkeypatch.setattr(slskd.time, 'monotonic', lambda: float(next(clock)))
    monkeypatch.setattr(slskd.time, 'sleep', lambda seconds: None)
    file = tmp_path / 'Song.mp3'
    file.write_bytes(b'audio')
    monkeypatch.setattr(
        slskd,
        '_find_on_disk_for_song',
        lambda *a, **k: file if arrives else None,
    )
    return slskd._wait_for_slskd_file(
        _Client(transfer),
        {'name': 'Song'},
        'flaky',
        'Song.mp3',
        {'queued_timeout_seconds': 60},
        [tmp_path],
        expected_size=5,
    )


@pytest.mark.parametrize(
    'transfer', [None, {'state': 'Queued, Remotely', 'size': 5}]
)
def test_a_transfer_that_waits_too_long_counts(
    tmp_path, monkeypatch, transfer
):
    seen = []
    monkeypatch.setattr(slskd, 'peer_stalled', seen.append)
    assert _wait(tmp_path, transfer, monkeypatch) is None
    assert seen == ['flaky']


def test_a_file_that_arrives_clears_them(tmp_path, monkeypatch):
    for i in range(3):
        slskd_peers.stalled('flaky', now=i * 2 * HOUR)
    assert slskd_peers.goes_last('flaky', now=5 * HOUR)
    assert _wait(tmp_path, None, monkeypatch, arrives=True) is not None
    assert not slskd_peers.goes_last('flaky', now=5 * HOUR)
