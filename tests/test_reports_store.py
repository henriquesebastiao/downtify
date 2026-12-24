"""Tests for the song reports store."""

from __future__ import annotations

import threading

import pytest

from downtify.library.reports import (
    ReportNotFound,
    Reports,
    _sanitize_note,
)


def test_sanitize_note_drops_control_chars_and_clamps():
    assert _sanitize_note('hello\nworld') == 'hello world'
    assert _sanitize_note('hello\tworld') == 'hello world'
    assert _sanitize_note('hello\x00world') == 'helloworld'
    assert _sanitize_note('a' * 3000) == 'a' * 2000
    assert _sanitize_note('  hello   world  ') == 'hello world'
    assert _sanitize_note('hello\u202e\u200bworld') == 'helloworld'
    assert _sanitize_note('hello\ufeffworld') == 'helloworld'


def test_create_snapshots_and_returns_id(backend_db):
    store = Reports(backend_db)
    result = store.create(
        track_id='t1',
        file='Artist/Album/01 Song.flac',
        title='Song',
        artist='Artist',
        album='Album',
        reason='wrong_song',
        note='This is not the right song',
        user_id=1,
        username='maria',
        device_id='d1',
        device_name='Pixel',
    )
    assert result['state'] == 'open'
    assert result['duplicate'] is False
    assert 'id' in result

    loaded = store.entries(limit=10)['entries'][0]
    assert loaded['track_id'] == 't1'
    assert loaded['file'] == 'Artist/Album/01 Song.flac'
    assert loaded['title'] == 'Song'
    assert loaded['artist'] == 'Artist'
    assert loaded['album'] == 'Album'
    assert loaded['reason'] == 'wrong_song'
    assert loaded['note'] == 'This is not the right song'
    assert loaded['user_id'] == 1
    assert loaded['username'] == 'maria'
    assert loaded['device_id'] == 'd1'
    assert loaded['device_name'] == 'Pixel'
    assert loaded['state'] == 'open'


def test_dedupe_returns_existing_open_report(backend_db):
    store = Reports(backend_db)
    first = store.create(
        track_id='t1',
        file='',
        title='',
        artist='',
        album='',
        reason='wrong_song',
        note='',
        user_id=1,
        username='',
        device_id='',
        device_name='',
    )
    second = store.create(
        track_id='t1',
        file='',
        title='',
        artist='',
        album='',
        reason='wrong_song',
        note='different note',
        user_id=1,
        username='',
        device_id='',
        device_name='',
    )
    assert second['duplicate'] is True
    assert second['id'] == first['id']
    assert second['state'] == 'open'


def test_no_dedupe_across_reasons_or_users(backend_db):
    store = Reports(backend_db)
    a = store.create('t1', '', '', '', '', 'wrong_song', '', 1, '', '', '')
    b = store.create('t1', '', '', '', '', 'wrong_lyrics', '', 1, '', '', '')
    c = store.create('t1', '', '', '', '', 'wrong_song', '', 2, '', '', '')
    assert a['id'] != b['id']
    assert a['id'] != c['id']


def test_close_idempotency(backend_db):
    store = Reports(backend_db)
    created = store.create('t1', '', '', '', '', 'other', '', 1, '', '', '')
    row = store.close(created['id'], 'resolved', 7, 'admin')
    assert row['state'] == 'resolved'
    assert row['resolved_by_name'] == 'admin'

    again = store.close(created['id'], 'resolved', 7, 'admin')
    assert again == {'already_closed': True}


def test_dismissed_retention_cap(backend_db):
    store = Reports(backend_db)
    ids = []
    for i in range(20):
        result = store.create(
            f't{i}', '', '', '', '', 'other', '', 1, '', '', ''
        )
        ids.append(result['id'])
        store.close(result['id'], 'dismissed', 1, 'admin')

    # Temporarily lower the retention cap to 10 for this test.
    original = store._trim_dismissed.__func__.__globals__[
        'MAX_DISMISSED_RETENTION'
    ]
    store._trim_dismissed.__func__.__globals__['MAX_DISMISSED_RETENTION'] = 10
    try:
        extra = store.create(
            'extra', '', '', '', '', 'other', '', 1, '', '', ''
        )
        store.close(extra['id'], 'dismissed', 1, 'admin')
        remaining = store.entries(limit=1000, state='dismissed')
        assert len(remaining['entries']) == 10
        kept_ids = {r['id'] for r in remaining['entries']}
        # The oldest dismissed rows were deleted; the extra + latest 9 remain.
        assert kept_ids == {extra['id'], *ids[-9:]}
    finally:
        store._trim_dismissed.__func__.__globals__[
            'MAX_DISMISSED_RETENTION'
        ] = original


def test_close_unknown_id(backend_db):
    store = Reports(backend_db)

    with pytest.raises(ReportNotFound):
        store.close(999, 'resolved', 7, 'admin')


def test_cursor_pagination(backend_db):
    store = Reports(backend_db)
    ids = []
    for i in range(5):
        result = store.create(
            f't{i}', '', '', '', '', 'other', f'note {i}', 1, '', '', ''
        )
        ids.append(result['id'])

    first = store.entries(limit=2)
    assert [e['id'] for e in first['entries']] == ids[-2:][::-1]
    assert first['next'] is not None

    second = store.entries(limit=2, before=first['next'])
    assert [e['id'] for e in second['entries']] == ids[1:3][::-1]
    assert second['next'] is not None

    third = store.entries(limit=2, before=second['next'])
    assert [e['id'] for e in third['entries']] == ids[:1][::-1]
    assert third['next'] is None


def test_entries_state_filter(backend_db):
    store = Reports(backend_db)
    store.create('t1', '', '', '', '', 'other', '', 1, '', '', '')['id']
    resolved_id = store.create(
        't2', '', '', '', '', 'other', '', 1, '', '', ''
    )['id']
    store.close(resolved_id, 'resolved', 1, 'admin')

    assert len(store.entries(limit=10, state='open')['entries']) == 1
    assert len(store.entries(limit=10, state='resolved')['entries']) == 1
    assert len(store.entries(limit=10, state='dismissed')['entries']) == 0


def test_open_count_for_user(backend_db):
    store = Reports(backend_db)
    for i in range(3):
        store.create(f't{i}', '', '', '', '', 'other', '', 1, '', '', '')
    store.create('u2', '', '', '', '', 'other', '', 2, '', '', '')
    closed = store.create('close', '', '', '', '', 'other', '', 1, '', '', '')
    store.close(closed['id'], 'resolved', 1, 'admin')
    assert store.open_count_for_user(1) == 3
    assert store.open_count_for_user(2) == 1


def test_open_cap_holds_concurrently(backend_db):
    store = Reports(backend_db)
    user_id = 1
    # Use a very small cap so the test does not need 199 rows.
    original = store.create.__func__.__globals__[
        'MAX_OPEN_REPORTS_PER_USER'
    ]
    store.create.__func__.__globals__['MAX_OPEN_REPORTS_PER_USER'] = 3
    try:
        store.create('a', '', '', '', '', 'other', '', user_id, '', '', '')
        store.create('b', '', '', '', '', 'other', '', user_id, '', '', '')

        errors = []
        successes = []
        started = threading.Event()

        def attempt():
            started.wait()
            try:
                result = store.create(
                    'concurrent', '', '', '', '', 'other', '',
                    user_id, '', '', ''
                )
                successes.append(result['id'])
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=attempt) for _ in range(2)]
        for t in threads:
            t.start()
        started.set()
        for t in threads:
            t.join()

        # Both reached the store with the count check inside the same lock;
        # exactly one new row may be inserted.
        assert len(errors) + len(successes) == 2
        assert store.open_count_for_user(user_id) == 3
    finally:
        store.create.__func__.__globals__[
            'MAX_OPEN_REPORTS_PER_USER'
        ] = original
