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
    assert store.reasons() == [{'reason': 'no_results', 'count': 1}]
    assert [r['file'] for r in store.rows('failed')] == ['a.mp3']
    # Try again puts it back in line as an ordinary waiting song.
    assert store.mark_retry(['no_results']) == 1
    row = store.next_waiting()
    assert (row['file'], row['status'], row['reason']) == (
        'a.mp3',
        'waiting',
        '',
    )
    assert store.counts() == {'waiting': 1}
    store.finish('a.mp3', 'failed', reason='no_results')
    assert store.next_waiting() is None


def test_try_again_all_skips_no_tags_and_not_better(store):
    store.upsert_found([_row(n) for n in ('a', 'b', 'c', 'd')])
    store.finish('a', 'failed', reason='no_tags')
    store.finish('b', 'failed', reason='not_better')
    store.finish('c', 'failed', reason='no_results')
    store.finish('d', 'failed', reason='weak_match')
    assert store.mark_retry() == 2
    assert {r['file'] for r in store.rows('waiting')} == {'c', 'd'}
    # Asking for a reason by name still works.
    assert store.mark_retry(['no_tags']) == 1
    assert store.get('a')['status'] == 'waiting'


def test_counts_name_only_the_known_statuses(store):
    from downtify.upgrade import youtube_store  # noqa: PLC0415

    assert youtube_store.STATUSES == (
        'waiting',
        'upgraded',
        'failed',
        'fine',
        'missing',
    )
    store.upsert_found([_row('a.mp3'), _row('b.mp3')])
    store.finish('a.mp3', 'failed', 'weak_match')
    assert store.counts() == {'waiting': 1, 'failed': 1}


def test_state_row_round_trips(store):
    assert store.get_state()['running'] == 0
    store.set_state(running=1, nightly=1, user_id=7, started_at='now')
    state = store.get_state()
    assert (state['running'], state['nightly']) == (1, 1)
    assert state['user_id'] == 7
    assert state['started_at'] == 'now'
    store.set_state(running=0)
    assert store.get_state()['nightly'] == 1


def test_rename_keeps_the_outcome(store):
    store.upsert_found([_row('a.mp3')])
    store.finish('a.mp3', 'failed', 'weak_match', 'match 6')
    store.rename('a.mp3', 'b.mp3')
    assert [r['file'] for r in store.rows('failed')] == ['b.mp3']
    assert store.get('b.mp3')['detail'] == 'match 6'


def test_a_missing_file_found_again_is_waiting_again(store):
    store.upsert_found([_row('a.mp3'), _row('b.mp3', 'analysed')])
    store.finish('a.mp3', 'missing', 'missing')
    store.finish('b.mp3', 'missing', 'missing')
    # A missing analysed file is analysed again when it is back.
    assert store.analysed_keys() == set()

    assert store.upsert_found([_row('a.mp3', 'youtube-music')]) == 0
    row = store.get('a.mp3')
    assert (row['status'], row['reason'], row['source']) == (
        'waiting',
        '',
        'youtube-music',
    )
    store.upsert_found([
        _row('b.mp3', 'analysed', status='fine', reason='full')
    ])
    assert store.get('b.mp3')['status'] == 'fine'


def test_rename_onto_a_known_file_keeps_the_better_outcome(store):
    store.upsert_found([_row(n) for n in ('a', 'b', 'c', 'd')])
    store.finish('a', 'upgraded', new_file='a2')
    store.finish('b', 'failed', 'no_results')
    # An upgraded row wins whichever side it is on.
    store.rename('b', 'a')
    assert store.get('a')['status'] == 'upgraded'
    store.upsert_found([_row('b')])
    store.finish('b', 'failed', 'no_results')
    store.rename('a', 'b')
    assert store.get('a') is None
    assert store.get('b')['status'] == 'upgraded'
    # Otherwise the one tried last wins.
    store.finish('c', 'failed', 'no_match')
    store.finish('d', 'failed', 'no_results')
    store.rename('c', 'd')
    assert store.get('d')['reason'] == 'no_results'
    store.upsert_found([_row('c')])
    store.finish('c', 'failed', 'no_match')
    store.rename('c', 'd')
    assert store.get('d')['reason'] == 'no_match'
    assert store.get('c') is None


def test_rekey_follows_a_rewritten_or_moved_file(store):
    store.upsert_found([_row('a.mp3')])
    store.finish('a.mp3', 'failed', 'no_results')
    assert store.rekey('k-a.mp3', 'k-new', 'Folder\\a.flac') == 1
    row = store.get('Folder/a.flac')
    assert (row['content_key'], row['reason']) == ('k-new', 'no_results')
    assert store.get('a.mp3') is None
    # Rewritten in place: only the key changes.
    assert store.rekey('k-new', 'k-3') == 1
    assert store.get('Folder/a.flac')['content_key'] == 'k-3'


def test_upgraded_files_are_listed_newest_first(store, monkeypatch):
    from downtify.upgrade import youtube_store  # noqa: PLC0415

    times = iter(['2026-01-03', '2026-01-01', '2026-01-02'])
    monkeypatch.setattr(youtube_store, '_now', lambda: next(times))
    store.upsert_found([_row(n) for n in ('a', 'b', 'c')])
    for name in ('a', 'b', 'c'):
        store.finish(name, 'upgraded')
    assert [r['file'] for r in store.rows('upgraded')] == ['a', 'c', 'b']
    assert [r['file'] for r in store.rows('upgraded', 1)] == ['a']


def test_filter_all_before_different(store, monkeypatch):
    from downtify.upgrade import youtube_store  # noqa: PLC0415
    from downtify.upgrade.youtube_store import (  # noqa: PLC0415
        NO_COPY_REASONS,
        RecheckFilter,
    )

    old = '2026-12-01T10:00:00+00:00'
    new = '2026-12-09T10:00:00+00:00'
    now = '2026-12-12T10:00:00+00:00'
    rows = {}
    # Every "no slskd copy" reason, tried on two dates, judged by today's
    # rules, other rules or none remembered.
    for n, reason in enumerate(NO_COPY_REASONS):
        for when, label in ((old, 'old'), (new, 'new')):
            for settings in ('same', 'other', ''):
                rows[f'{reason}-{label}-{settings or "none"}'] = (
                    'failed',
                    reason,
                    when,
                    settings,
                )
    # Not a verdict on slskd's copies, or not failed: never picked.
    rows['search_failed'] = ('failed', 'search_failed', old, '')
    rows['no_tags'] = ('failed', 'no_tags', old, '')
    rows['upgraded'] = ('upgraded', '', old, '')
    rows['waiting'] = ('waiting', '', None, '')
    store.upsert_found([_row(f) for f in rows])
    for file, (status, reason, when, settings) in rows.items():
        if when is None:
            continue
        monkeypatch.setattr(youtube_store, '_now', lambda when=when: when)
        store.finish(file, status, reason, settings=settings)

    def picked(flt):
        found = []
        while (row := store.next_recheck(flt, exclude=found)) is not None:
            found.append(row['file'])
        assert store.count_recheck(flt) == len(found)
        return set(found)

    no_copy = {f for f, v in rows.items() if v[1] in NO_COPY_REASONS}
    assert picked(RecheckFilter(before=now)) == no_copy
    assert picked(RecheckFilter(before='2026-12-05T00:00:00+00:00')) == {
        f for f in no_copy if '-old-' in f
    }
    assert picked(RecheckFilter(before=now, differs_from='same')) == {
        f for f in no_copy if f.endswith('-other')
    }
    assert picked(
        RecheckFilter(before='2026-12-05T00:00:00+00:00', differs_from='same')
    ) == {f for f in no_copy if '-old-' in f and f.endswith('-other')}
    # A song tried exactly at the moment is not "before" it.
    assert picked(RecheckFilter(before=old)) == set()
    # In the order of the waiting songs (all from YouTube: by name).
    assert store.next_recheck(RecheckFilter(before=now))['file'] == min(
        no_copy
    )

    per_date = len(NO_COPY_REASONS) * 2
    assert store.no_copy_counts('same') == {
        'total': len(no_copy),
        'different': per_date,
        'unknown': per_date,
    }
    # The list of one reason, with what each song was judged by.
    listed = store.rows('failed', reason='no_match')
    assert {r['file'] for r in listed} == {
        f for f in no_copy if f.startswith('no_match-')
    }
    assert {r['settings'] for r in listed} == {'same', 'other', ''}
