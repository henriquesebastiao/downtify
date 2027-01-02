"""A Soulseek user who kept a transfer waiting is asked after equally
good ones, never skipped (``downtify/sources/slskd_peers.py``)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.parse import quote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from downtify.auth import core as auth_core
from downtify.sources import slskd, slskd_contacts, slskd_peers
from downtify.sources.quality_ladder import DEFAULT_LADDER, order_for_step
from downtify.sources.slskd_contacts import ChatMessage
from downtify.web import deps
from downtify.web.routes import settings as settings_routes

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
        slskd_peers.stalled('flaky', now=slskd_peers.time.time() - day * DAY)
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


def test_who_waits_for_a_reply_is_not_counted(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    contacts = slskd_contacts.contacts
    contacts.asked('flaky', {'song_id': 's1', 'name': 'Light'}, now=now)
    contacts.update('flaky', [ChatMessage(now, False, 'a human?')], now)
    assert _wait(tmp_path, None, monkeypatch) is None
    assert slskd_peers.rows() == []


def test_a_file_that_arrives_clears_them(tmp_path, monkeypatch):
    for i in range(3):
        slskd_peers.stalled('flaky', now=i * 2 * HOUR)
    assert slskd_peers.goes_last('flaky', now=5 * HOUR)
    assert _wait(tmp_path, None, monkeypatch, arrives=True) is not None
    assert not slskd_peers.goes_last('flaky', now=5 * HOUR)


# ── Kept across restarts ─────────────────────────────────────────────


@pytest.fixture
def note(tmp_path):
    """The record kept in a file, as the app configures it at start."""

    path = tmp_path / 'data' / slskd_peers.FILE_NAME
    slskd_peers.configure(path)
    return path


def _iso(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat()


def test_a_restart_remembers_who_goes_last(note):
    now = slskd_peers.time.time()
    slskd_peers.stalled('flaky', now=now - 2 * HOUR)
    slskd_peers.stalled('flaky', now=now)
    before = slskd_peers.rows()

    slskd_peers.configure(note)

    assert slskd_peers.goes_last('flaky', now=now + 2 * HOUR)
    assert slskd_peers.rows() == before
    # The next stall is their third.
    slskd_peers.stalled('flaky', now=now + 2 * HOUR)
    assert slskd_peers.goes_last('flaky', now=now + 25 * HOUR)


def test_a_restart_remembers_who_was_cleared(note):
    for user in ('arrived', 'cleared'):
        slskd_peers.stalled(user)
    slskd_peers.delivered('arrived')
    slskd_peers.forget('cleared')

    slskd_peers.configure(note)

    assert slskd_peers.rows() == []


@pytest.mark.parametrize(
    'text',
    [
        '{"users": {"fla',
        '[]',
        '{"users": []}',
        '{"users": {"flaky": {"stalls": 1}, "b": 3}}',
        '{"users": {"flaky": {"stalls": "x", "began": 1, "last": null}}}',
    ],
)
def test_an_unreadable_note_starts_empty(note, text):
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(text, 'utf-8')

    slskd_peers.configure(note)

    assert slskd_peers.rows() == []
    slskd_peers.stalled('flaky')
    assert list(json.loads(note.read_text('utf-8'))['users']) == ['flaky']


def test_a_note_that_cannot_be_saved_still_counts(tmp_path):
    (tmp_path / 'file').write_text('not a folder', 'utf-8')
    slskd_peers.configure(tmp_path / 'file' / slskd_peers.FILE_NAME)
    slskd_peers.stalled('flaky')
    assert slskd_peers.goes_last('flaky')


def test_a_clock_set_back_keeps_nobody_last_for_long():
    slskd_peers.stalled('flaky', now=400 * DAY)
    assert not slskd_peers.goes_last('flaky', now=DAY)
    slskd_peers.stalled('flaky', now=DAY)
    assert slskd_peers.goes_last('flaky', now=DAY + 60)


# ── Seen and cleared by hand ─────────────────────────────────────────


def test_rows_list_who_goes_last_now_latest_first():
    for i in range(2):
        slskd_peers.stalled('twice', now=i * 2 * HOUR)
    slskd_peers.stalled('over', now=HOUR)
    slskd_peers.stalled('once', now=2 * HOUR + 600)
    # The same evening: still one stall, but a later one.
    slskd_peers.stalled('once', now=2 * HOUR + 900)

    assert slskd_peers.rows(now=2 * HOUR + 1000) == [
        {
            'username': 'once',
            'stalls': 1,
            'last_stall': _iso(2 * HOUR + 900),
            'goes_last_until': _iso(2 * HOUR + 900 + HOUR / 2),
        },
        {
            'username': 'twice',
            'stalls': 2,
            'last_stall': _iso(2 * HOUR),
            'goes_last_until': _iso(5 * HOUR),
        },
    ]


def test_who_is_forgotten_starts_over():
    for i in range(3):
        slskd_peers.stalled('flaky', now=i * 2 * HOUR)
    slskd_peers.stalled('other', now=4 * HOUR)

    assert slskd_peers.forget('flaky') is True
    assert slskd_peers.forget('flaky') is False

    assert not slskd_peers.goes_last('flaky', now=4 * HOUR)
    assert slskd_peers.goes_last('other', now=4 * HOUR)
    slskd_peers.stalled('flaky', now=5 * HOUR)
    assert slskd_peers.rows(now=5 * HOUR)[0]['stalls'] == 1


def test_who_is_forgotten_may_send_the_same_file_again():
    """Their files that failed were skipped for an hour or a day: after
    a fresh start they are asked for at once."""

    files = [_row('flaky'), _row('other')]
    for row in files:
        slskd.remember_failure(row['username'], row['filename'], None)
        slskd.remember_failure(
            row['username'], 'x.mp3', {'exception': 'Overwhelmed'}
        )
    assert slskd.order_by_past_failures(files) == []

    assert slskd_peers.forget('flaky') is True

    assert slskd.order_by_past_failures(files) == [files[0]]
    assert not slskd._peer_busy('flaky')
    assert slskd._peer_busy('other')


# ── The API ──────────────────────────────────────────────────────────

ODD_NAMES = [
    'two words',
    'a/b',
    '/a//b/',
    '"q" \'s',
    'Zoë 雪',
    '50%?#&;+',
    ' ',
]


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(deps, 'request_is_admin', lambda request: True)
    app = FastAPI()
    app.include_router(settings_routes.router)
    return TestClient(app)


def _url(username: str) -> str:
    return f'/api/slskd/unreliable/{quote(username, safe="")}'


def _names(api) -> list[str]:
    return [
        row['username']
        for row in api.get('/api/slskd/unreliable').json()['users']
    ]


def test_the_api_lists_who_goes_last(api):
    assert api.get('/api/slskd/unreliable').json() == {'users': []}
    slskd_peers.stalled('flaky')
    assert api.get('/api/slskd/unreliable').json() == {
        'users': slskd_peers.rows()
    }


@pytest.mark.parametrize('username', ODD_NAMES)
def test_the_api_clears_one_user_whatever_their_name(api, username):
    slskd_peers.stalled(username)
    slskd_peers.stalled('other')

    answer = api.delete(_url(username))

    assert answer.json() == {'removed': 1}
    assert _names(api) == ['other']
    assert api.delete(_url(username)).json() == {'removed': 0}


def test_the_api_clears_everyone(api):
    for user in ('flaky', 'other'):
        slskd_peers.stalled(user)
        slskd.remember_failure(user, f'{user}\\Song.mp3', None)
    slskd.remember_failure('unlisted', 'bad.mp3', None)

    assert api.delete('/api/slskd/unreliable').json() == {'removed': 2}

    assert _names(api) == []
    rows = [_row('flaky'), _row('other')]
    assert slskd.order_by_past_failures(rows) == rows
    # Someone who wasn't on the list keeps their failed file.
    assert slskd._recently_failed('unlisted', 'bad.mp3')


def test_no_name_clears_nobody(api):
    slskd_peers.stalled('flaky')
    assert api.delete('/api/slskd/unreliable/').json() == {'removed': 0}
    assert _names(api) == ['flaky']


def test_only_admins_see_or_clear_them(api, monkeypatch):
    slskd_peers.stalled('flaky')
    monkeypatch.setattr(deps, 'request_is_admin', lambda request: False)

    assert api.get('/api/slskd/unreliable').status_code == 403
    assert api.delete('/api/slskd/unreliable').status_code == 403
    assert api.delete(_url('flaky')).status_code == 403
    assert slskd_peers.goes_last('flaky')


@pytest.mark.parametrize('username', ['', *(f'/{n}' for n in ODD_NAMES)])
def test_the_sign_in_rules_ask_for_an_admin(username):
    path = f'/api/slskd/unreliable{username}'
    for method in ('GET', 'DELETE'):
        assert auth_core.rule_for(method, path) == auth_core.ADMIN
