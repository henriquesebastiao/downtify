"""One song, several Soulseek copies: when a peer aborts the transfer (or
its copy is the wrong song, length or quality), the YouTube upgrade tries
the next copy, up to slskd's Download attempts. Songs are no longer
retried by themselves, so one bad peer must not end the song."""

from __future__ import annotations

import asyncio

from downtify.upgrade import low_bitrate as lb
from downtify.upgrade import youtube_upgrade as yu
from tests.test_youtube_upgrade import (
    FakeClient,
    Recorder,
    _entry_for,
    _peer_file,
    _settings,
    _verdict,
    _yt_row,
)

COPIES = [
    'Beyonce\\Beyonce - I Am... Sasha Fierce\\Beyonce - Halo.mp3',
    'Music\\Beyonce - I Am... Sasha Fierce\\02 Beyonce - Halo.mp3',
    'Shared\\Beyonce - I Am... Sasha Fierce\\01 - Beyonce - Halo.mp3',
]


def _peers(files):
    # Copies of one size would be taken for the same file.
    return [
        _peer_file(name, size=9_000_000 + n) for n, name in enumerate(files)
    ]


class Fetch:
    """fetch_candidate, failing with *errors* in turn (None: succeeds)."""

    def __init__(self, tmp_path, errors):
        self.tmp_path = tmp_path
        self.errors = list(errors)
        self.rows = []

    def __call__(self, song, settings, row, **kwargs):
        self.rows.append(row['filename'])
        error = self.errors.pop(0) if self.errors else None
        if error:
            raise lb.UpgradeError(error, 'Completed, Aborted')
        got = self.tmp_path / 'slskd' / f'{len(self.rows)}.mp3'
        got.parent.mkdir(exist_ok=True)
        got.write_bytes(b'x')
        return got


def _run(tmp_path, monkeypatch, errors, *, publish=None, files=COPIES, **kw):
    fetch = Fetch(tmp_path, errors)
    monkeypatch.setattr(lb, 'fetch_candidate', fetch)
    placed = tmp_path / 'lib' / 'Halo (HQ).mp3'
    monkeypatch.setattr(
        lb, 'place_upgrade', lambda old, new, *, old_kbps=None: (placed, {})
    )
    settings = _settings(tmp_path, match_min_score=1, **kw)
    outcome = asyncio.run(
        yu.upgrade_one(
            _yt_row(),
            entry=_entry_for(),
            settings=settings,
            user_id=7,
            publish=publish or Recorder().publish,
            analyse=_verdict('full'),
            client=FakeClient(_peers(files)),
            resolve=lambda file: tmp_path / 'lib' / file,
        )
    )
    return outcome, fetch.rows


def test_an_aborted_transfer_moves_on_to_the_next_copy(tmp_path, monkeypatch):
    outcome, tried = _run(tmp_path, monkeypatch, ['transfer_failed'])

    assert outcome.status == 'upgraded'
    assert len(tried) == 2
    assert len(set(tried)) == 2  # another file each time


def test_every_copy_failing_stores_the_last_failure(tmp_path, monkeypatch):
    errors = ['transfer_failed', 'enqueue_failed', 'tag_mismatch']
    outcome, tried = _run(tmp_path, monkeypatch, errors)

    assert (outcome.status, outcome.reason) == ('failed', 'tag_mismatch')
    assert len(tried) == 3


def test_download_attempts_caps_the_copies_tried(tmp_path, monkeypatch):
    errors = ['transfer_failed'] * 3
    outcome, tried = _run(tmp_path, monkeypatch, errors, download_attempts=2)

    assert (outcome.status, outcome.reason) == ('failed', 'transfer_failed')
    assert len(tried) == 2


def test_a_copy_the_checks_refuse_moves_on_too(tmp_path, monkeypatch):
    fetch = Fetch(tmp_path, [])
    monkeypatch.setattr(lb, 'fetch_candidate', fetch)
    placed = tmp_path / 'lib' / 'Halo (HQ).mp3'
    refusals = [lb.UpgradeError('length_mismatch', '261s -> 300s')]

    def place(old, new, *, old_kbps=None):
        if refusals:
            raise refusals.pop()
        return placed, {}

    monkeypatch.setattr(lb, 'place_upgrade', place)
    outcome = asyncio.run(
        yu.upgrade_one(
            _yt_row(),
            entry=_entry_for(),
            settings=_settings(tmp_path, match_min_score=1),
            user_id=7,
            publish=Recorder().publish,
            analyse=_verdict('full'),
            client=FakeClient(_peers(COPIES)),
            resolve=lambda file: tmp_path / 'lib' / file,
        )
    )

    assert outcome.status == 'upgraded'
    assert len(fetch.rows) == 2


def test_a_refused_publish_ends_the_song_at_once(tmp_path, monkeypatch):
    outcome, tried = _run(
        tmp_path,
        monkeypatch,
        [],
        publish=Recorder(error='trash_refused').publish,
    )

    assert (outcome.status, outcome.reason) == ('failed', 'trash_refused')
    assert len(tried) == 1


def test_slskd_going_away_stops_without_trying_more(tmp_path, monkeypatch):
    outcome, tried = _run(tmp_path, monkeypatch, ['slskd_unreachable'])

    assert (outcome.status, outcome.reason) == ('stopped', 'unreachable')
    assert len(tried) == 1


def test_only_sure_copies_are_tried(tmp_path, monkeypatch):
    fetch = Fetch(tmp_path, ['transfer_failed'] * 5)
    monkeypatch.setattr(lb, 'fetch_candidate', fetch)
    sure = yu._sure_candidates(
        [
            {'username': 'a', 'filename': 'x', 'match_score': 9},
            {'username': 'a', 'filename': 'x', 'match_score': 9},
            {'username': 'b', 'filename': 'x', 'match_score': 9},
            {'username': 'c', 'filename': 'y', 'match_score': 7},
            {'username': 'd', 'filename': 'z', 'match_score': 8},
        ],
        5,
        5,
    )
    # Over the bar (5 + 3), each user+file once, in order.
    assert [(r['username'], r['filename']) for r in sure] == [
        ('a', 'x'),
        ('b', 'x'),
        ('d', 'z'),
    ]
    assert yu._attempts({}) == 5
    assert yu._attempts({'download_attempts': 2}) == 2
