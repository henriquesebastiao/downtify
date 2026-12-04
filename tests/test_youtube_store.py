"""The memory of each YouTube file's upgrade outcome."""

from __future__ import annotations

import pytest

from downtify.upgrade.youtube_store import YoutubeUpgradeStore


@pytest.fixture
def store(tmp_path):
    return YoutubeUpgradeStore(tmp_path / 'lib.db')


def _row(file, source='youtube', **extra):
    return {
        'file': file,
        'content_key': 'k-' + file,
        'source': source,
        **extra,
    }


def test_found_files_start_waiting_and_keep_their_outcome(store):
    assert store.upsert_found([_row('a.mp3'), _row('b.mp3')]) == 2
    assert store.counts() == {'waiting': 2}

    store.finish('a.mp3', 'upgraded', new_file='a.flac')
    store.finish('b.mp3', 'failed', reason='no_results')
    # Found again by a later scan: nothing is reset, nothing is new.
    assert store.upsert_found([_row('a.mp3'), _row('b.mp3')]) == 0
    assert store.counts() == {'upgraded': 1, 'failed': 1}
    assert store.upgraded_files() == {'a.mp3'}

    # A row can carry its own first status; an existing row ignores it.
    store.upsert_found([
        _row('c.mp3', 'analysed', status='fine', reason='full'),
        _row('a.mp3', status='waiting'),
    ])
    assert store.counts() == {'upgraded': 1, 'failed': 1, 'fine': 1}
    assert store.analysed_keys() == {'k-c.mp3'}


def test_next_waiting_prefers_youtube_then_analysed(store):
    store.upsert_found([
        _row('a.mp3', 'analysed'),
        _row('b.mp3', 'youtube-music'),
        _row('c.mp3', 'youtube'),
    ])
    seen = []
    while (row := store.next_waiting()) is not None:
        seen.append(row['file'])
        store.finish(row['file'], 'upgraded')
    assert seen[-1] == 'a.mp3'
    assert set(seen[:2]) == {'b.mp3', 'c.mp3'}


def test_failed_comes_back_only_after_mark_retry(store):
    store.upsert_found([_row('a.mp3')])
    store.finish('a.mp3', 'failed', reason='no_results', detail='none')
    assert store.next_waiting() is None
    assert store.mark_retry(['no_results']) == 1
    assert store.next_waiting()['file'] == 'a.mp3'
    # Finishing again clears the retry flag.
    store.finish('a.mp3', 'failed', reason='no_results')
    assert store.next_waiting() is None
    assert store.reasons() == [{'reason': 'no_results', 'count': 1}]
    assert [r['file'] for r in store.rows('failed')] == ['a.mp3']


def test_settings_retry_skips_no_tags_and_not_better(store):
    store.upsert_found([_row(n) for n in ('a', 'b', 'c')])
    store.finish('a', 'failed', reason='no_tags')
    store.finish('b', 'failed', reason='not_better')
    store.finish('c', 'failed', reason='no_results')
    assert store.mark_retry() == 1
    assert store.next_waiting()['file'] == 'c'
    # Asking for a reason by name still works.
    assert store.mark_retry(['no_tags']) == 1


def test_state_row_round_trips(store):
    assert store.get_state()['running'] == 0
    store.set_state(running=1, nightly=1, user_id=7, started_at='now')
    state = store.get_state()
    assert (state['running'], state['nightly']) == (1, 1)
    assert state['user_id'] == 7
    assert state['started_at'] == 'now'
    store.set_state(running=0)
    assert store.get_state()['nightly'] == 1


def test_review_is_stored_as_json_and_rename_keeps_outcome(store):
    store.upsert_found([_row('a.mp3')])
    store.finish('a.mp3', 'review', review={'candidates': [1, 2]})
    assert store.rows('review')[0]['review'] == {'candidates': [1, 2]}
    store.rename('a.mp3', 'b.mp3')
    assert [r['file'] for r in store.rows('review')] == ['b.mp3']
