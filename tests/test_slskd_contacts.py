"""Soulseek users Downtify asked for a file, and which of them wrote
something that is still unanswered (``downtify/sources/slskd_contacts.py``)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from downtify.sources import slskd, slskd_contacts
from downtify.sources.slskd_contacts import (
    ChatMessage,
    Contacts,
    parse_messages,
    pending,
)

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
SEED = 'type "seed"'
SONG = {'song_id': 's1', 'name': 'Light', 'artists': ['Tom Jung']}


def _at(**ago) -> datetime:
    return NOW - timedelta(**ago)


def _in(text: str, **ago) -> ChatMessage:
    return ChatMessage(at=_at(**ago), mine=False, text=text)


def _out(text: str, **ago) -> ChatMessage:
    return ChatMessage(at=_at(**ago), mine=True, text=text)


@pytest.fixture
def contacts(tmp_path, monkeypatch):
    found = Contacts(tmp_path / 'contacts.json')
    monkeypatch.setattr(slskd_contacts, 'contacts', found)
    return found


# ── Which messages wait for a reply ────────────────────────────────────


def test_repeats_are_one_request():
    chat = [_in(SEED, days=3), _in(SEED, days=2), _in(SEED, days=1)]
    assert pending(chat, NOW) == [SEED]


def test_any_reply_after_it_answers():
    assert pending([_in(SEED, days=3), _out('seed', days=1)], NOW) == []


def test_verified_after_a_reply_is_not_a_request():
    chat = [
        _in(SEED, days=3),
        _out('seed', seconds=60),
        _in('You are verified.', seconds=55),
    ]
    assert pending(chat, NOW) == []


def test_same_request_after_a_reply_waits_again():
    chat = [
        _in(SEED, days=3),
        _out('sede', seconds=60),
        _in(SEED, seconds=55),
    ]
    assert pending(chat, NOW) == [SEED]


def test_a_repeated_answer_is_not_a_request():
    # "!challenge" twice, each answered with the same words.
    chat = [
        _in('Reply SNUG', days=40),
        _out('!challenge', seconds=90),
        _in('No pending request.', seconds=88),
        _out('!challenge', seconds=60),
        _in('No pending request.', seconds=58),
    ]
    assert pending(chat, NOW) == []


def test_new_word_a_week_later_waits_again():
    chat = [
        _in('Reply AVISA', days=8),
        _out('AVISA', days=8, seconds=-60),
        _in('Reply FLOW', days=1),
    ]
    assert pending(chat, NOW) == ['Reply FLOW']


def test_older_than_90_days_is_ignored():
    assert pending([_in(SEED, days=91)], NOW) == []
    assert pending([_in(SEED, days=89)], NOW) == [SEED]


# ── slskd's answers ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('word', 'mine'),
    [
        ('In', False),
        ('Out', True),
        (1, False),
        (0, True),
    ],
)
def test_direction_as_word_or_number(word, mine):
    rows = [
        {
            'timestamp': '2027-01-01T01:08:00.1234567Z',
            'direction': word,
            'message': 'hi',
        }
    ]
    (found,) = parse_messages(rows)
    assert (found.mine, found.text) == (mine, 'hi')
    assert found.at.tzinfo is not None


def test_messages_come_oldest_first_and_bad_rows_are_skipped():
    rows = [
        {
            'timestamp': '2027-01-02T00:00:00',
            'direction': 'In',
            'message': 'b',
        },
        {'timestamp': 'soon', 'direction': 'In', 'message': 'x'},
        {'timestamp': '2027-01-03T00:00:00', 'direction': '?', 'message': 'x'},
        'nonsense',
        {
            'timestamp': '2027-01-01T00:00:00Z',
            'direction': 'In',
            'message': 'a',
        },
    ]
    assert [m.text for m in parse_messages(rows)] == ['a', 'b']


def _client(monkeypatch, answer):
    client = slskd.SlskdClient({'base_url': 'http://slskd', 'api_key': 'k'})
    asked = []

    def request(method, path, *, json_body=None):
        asked.append((method, path, json_body))
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(client, '_request', request)
    return client, asked


def test_odd_usernames_are_quoted(monkeypatch):
    client, asked = _client(monkeypatch, [])
    path = '/api/v0/conversations/a%2Fb%20%22%C3%BC%22%20c'
    assert client.messages('a/b "ü" c') == []
    assert client.send_message('a/b "ü" c', 'seed') is True
    assert asked == [
        ('GET', f'{path}/messages', None),
        ('POST', path, 'seed'),
    ]


def test_unreadable_is_not_the_same_as_none(monkeypatch):
    client, _ = _client(monkeypatch, RuntimeError('HTTP 404'))
    assert client.conversations() is None
    assert client.messages('x') is None
    assert client.send_message('x', 'seed') is False
    client, _ = _client(monkeypatch, [])
    assert client.conversations() == []


def test_conversations_are_usernames(monkeypatch):
    client, asked = _client(
        monkeypatch, [{'username': 'flaky'}, {'username': ''}, 'x']
    )
    assert client.conversations() == ['flaky']
    assert asked[0][1] == '/api/v0/conversations?includeInactive=true'


# ── What is remembered ─────────────────────────────────────────────────


def test_update_alerts_once(tmp_path, contacts):
    contacts.asked('flaky', SONG, now=NOW)
    chat = [_in(SEED, minutes=1)]
    assert contacts.update('flaky', chat, NOW).new_texts == [SEED]
    assert contacts.waiting('flaky')
    chat.append(_in(SEED, seconds=10))
    assert contacts.update('flaky', chat, NOW).new_texts == []
    again = Contacts(tmp_path / 'contacts.json')
    assert again.waiting('flaky')
    assert again.update('flaky', chat, NOW).new_texts == []


def test_another_text_while_waiting_alerts_again(contacts):
    contacts.asked('flaky', SONG, now=NOW)
    contacts.update('flaky', [_in('Reply AVISA', days=8)], NOW)
    chat = [_in('Reply AVISA', days=8), _in('Reply FLOW', days=1)]
    assert contacts.update('flaky', chat, NOW).new_texts == ['Reply FLOW']


def test_reply_reports_answered_once(contacts):
    contacts.asked('flaky', SONG, now=NOW - timedelta(hours=1))
    contacts.update('flaky', [_in(SEED, minutes=9)], NOW)
    chat = [_in(SEED, minutes=9), _out('seed', minutes=1)]
    assert contacts.update('flaky', chat, NOW).answered is True
    assert not contacts.waiting('flaky')
    assert contacts.update('flaky', chat, NOW).answered is False


def test_a_reply_between_two_looks_counts(contacts):
    contacts.asked('flaky', SONG, now=NOW - timedelta(hours=1))
    chat = [_in(SEED, seconds=40), _out('seed', seconds=20)]
    change = contacts.update('flaky', chat, NOW)
    assert (change.new_texts, change.answered) == ([], True)


def test_a_reply_from_before_downtify_asked_is_old_news(contacts):
    contacts.asked('flaky', SONG, now=NOW)
    chat = [_in(SEED, days=3), _out('seed', days=2)]
    assert contacts.update('flaky', chat, NOW).answered is False


def test_wrong_word_alerts_again(contacts):
    contacts.asked('flaky', SONG, now=NOW - timedelta(hours=1))
    contacts.update('flaky', [_in(SEED, minutes=9)], NOW)
    chat = [
        _in(SEED, minutes=9),
        _out('sede', seconds=30),
        _in(SEED, seconds=25),
    ]
    change = contacts.update('flaky', chat, NOW)
    assert (change.new_texts, change.answered) == ([SEED], False)


def test_who_is_looked_at(contacts):
    contacts.asked('today', SONG, now=NOW - timedelta(hours=23))
    contacts.asked('waiting', SONG, now=NOW - timedelta(days=9))
    contacts.update('waiting', [_in(SEED, days=9)], NOW)
    contacts.asked('before', SONG, now=NOW - timedelta(hours=25))
    assert contacts.tracked(NOW) == ['today', 'waiting']


def test_silent_users_are_dropped_and_songs_are_capped(contacts):
    contacts.asked('silent', SONG, now=NOW - timedelta(days=2))
    for n in range(60):
        contacts.asked('busy', {'song_id': f's{n}', 'name': str(n)}, now=NOW)
    contacts.asked('busy', {'song_id': 's59', 'name': '59'}, now=NOW)
    songs = contacts.songs('busy')
    assert [s['song_id'] for s in songs] == [f's{n}' for n in range(10, 60)]
    assert contacts.songs('silent') == []


def test_rows_list_only_who_wrote_waiting_first(contacts):
    for name in ('silent', 'done', 'waits'):
        contacts.asked(name, SONG, now=NOW - timedelta(hours=1))
    contacts.update('waits', [_in(SEED, minutes=50)], NOW)
    contacts.update(
        'done', [_in(SEED, minutes=9), _out('seed', minutes=1)], NOW
    )
    rows = contacts.rows()
    assert [(r['username'], r['waiting']) for r in rows] == [
        ('waits', True),
        ('done', False),
    ]
    assert rows[1]['messages'][-1]['mine'] is True
    assert rows[0]['songs'] == [{'name': 'Light', 'artists': ['Tom Jung']}]


@pytest.mark.parametrize(
    'text', ['{', '[]', '{"a": 1}', '{"a": {"songs": 3}}']
)
def test_unreadable_file_starts_empty(tmp_path, text):
    path = tmp_path / 'contacts.json'
    path.write_text(text)
    found = Contacts(path)
    assert found.rows() == []
    found.asked('flaky', SONG, now=NOW)
    assert found.tracked(NOW) == ['flaky']


def test_waiting_user_goes_last_but_stays(contacts):
    now = datetime.now(timezone.utc)
    contacts.asked('waits', SONG, now=now)
    contacts.update('waits', [ChatMessage(now, False, SEED)], now)
    slskd.forget_failures()
    files = [
        {'username': 'waits', 'filename': 'a.mp3'},
        {'username': 'fine', 'filename': 'b.mp3'},
    ]
    found = slskd.order_by_past_failures(files)
    assert [f['username'] for f in found] == ['fine', 'waits']


def test_a_download_remembers_whom_it_asked(contacts, monkeypatch, tmp_path):
    class Client:
        base_url = 'http://slskd'

        @staticmethod
        def configured():
            return True

        @staticmethod
        def can_connect():
            return True

        @staticmethod
        def server_state():
            return None

        @staticmethod
        def start_search(query, **kwargs):
            return 'id'

        @staticmethod
        def wait_search_complete(*args, **kwargs):
            return True

        @staticmethod
        def search_responses(search_id):
            return [
                {'username': 'peer', 'hasFreeUploadSlot': True, 'files': [{}]}
            ]

        @staticmethod
        def delete_search(search_id):
            pass

        @staticmethod
        def enqueue_download(row):
            return row['username'] == 'peer'

        @staticmethod
        def find_transfer(username, filename):
            return None

        @staticmethod
        def remote_download_directories():
            return []

    rows = [
        {'username': name, 'filename': f'{name}.mp3', 'match_score': 9}
        for name in ('refuses', 'peer')
    ]
    monkeypatch.setattr(slskd, 'SlskdClient', lambda settings: Client())
    monkeypatch.setattr(
        slskd, '_rank_slskd_candidates', lambda *a, **k: list(rows)
    )
    monkeypatch.setattr(
        slskd,
        '_select_download_candidates',
        lambda found, settings: list(rows),
    )
    monkeypatch.setattr(slskd, '_wait_for_slskd_file', lambda *a, **k: None)
    monkeypatch.setattr(
        slskd, '_resolve_downloaded_file', lambda *a, **k: None
    )

    slskd.download_from_slskd(
        {**SONG, 'duration': 200},
        {'enabled': True, 'output_dir': str(tmp_path)},
    )

    # Also who refused: a refusal may come with a message.
    assert contacts.tracked() == ['refuses', 'peer']
    assert contacts.songs('peer')[0]['song_id'] == 's1'


@pytest.mark.parametrize('strict', [False, True])
def test_waiting_user_with_many_files_leaves_room_for_others(contacts, strict):
    now = datetime.now(timezone.utc)
    contacts.asked('big', SONG, now=now)
    contacts.update('big', [ChatMessage(now, False, SEED)], now)
    rows = [
        {'username': 'big', 'filename': f'{n}.mp3', 'match_score': 99 - n}
        for n in range(6)
    ]
    rows.append({'username': 'other', 'filename': 'o.mp3', 'match_score': 50})
    found = slskd._select_download_candidates(
        rows, {'download_attempts': 3, 'strict_format_priority': strict}
    )
    assert [f['username'] for f in found] == ['other', 'big', 'big']


def test_second_reply_after_their_answer_counts_too(contacts):
    now = datetime.now(timezone.utc)
    contacts.asked('bot', SONG, now=now - timedelta(minutes=10))
    chat = [
        ChatMessage(now - timedelta(minutes=5), False, SEED),
        ChatMessage(now - timedelta(minutes=4), True, 'Seed'),
        ChatMessage(now - timedelta(minutes=3), False, 'Wrong word'),
    ]
    assert contacts.update('bot', chat, now).answered
    assert not contacts.update('bot', chat, now).answered
    chat.append(ChatMessage(now - timedelta(minutes=2), True, 'seed'))
    assert contacts.update('bot', chat, now).answered
