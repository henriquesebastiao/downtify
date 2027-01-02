"""The Wrong songs checker's memory (downtify/upgrade/wrong_songs_store.py)."""

from __future__ import annotations

import pytest

from downtify.downloads.download_sources import DownloadSources
from downtify.services import ownership
from downtify.services import state as app_state
from downtify.upgrade.wrong_songs_store import WrongSongsStore

SIGNATURE = {
    'codec': 'MP3Info',
    'sample_rate': 44100,
    'channels': 2,
    'length': 200.0,
}
OTHER_SIGNATURE = {**SIGNATURE, 'length': 231.0}
FACTS = {
    'content_key': 'k1',
    'video_id': 'vid00000001',
    'plain_youtube': 0,
    'video_title': 'Artist - Song',
    'video_explicit': 0,
    'file_seconds': 200.0,
    'reference_seconds': 200.0,
    'reference_explicit': 1,
    'file_explicit': 1,
    'signature': SIGNATURE,
}


@pytest.fixture
def store(tmp_path):
    return WrongSongsStore(tmp_path / 'library.db')


def test_upsert_then_reasons_make_a_suspect(store):
    store.upsert_facts('a/x.mp3', FACTS)
    assert store.set_reasons('a/x.mp3', ['clean', 'length']) == 'suspect'
    assert store.counts()['suspect'] == 1
    assert store.reason_counts() == {'clean': 1, 'length': 1}
    row = store.get('a/x.mp3')
    assert row['reasons'] == ['clean', 'length']
    assert row['video_title'] == 'Artist - Song'
    assert row['signature'] == SIGNATURE


def test_no_reasons_is_fine(store):
    store.upsert_facts('a/x.mp3', FACTS)
    assert store.set_reasons('a/x.mp3', []) == 'fine'
    assert store.counts()['fine'] == 1


def test_correct_survives_recheck_with_same_audio(store):
    store.upsert_facts('a/x.mp3', FACTS)
    store.set_reasons('a/x.mp3', ['length'])
    store.decide('a/x.mp3', 'correct')
    store.upsert_facts('a/x.mp3', FACTS)
    assert store.set_reasons('a/x.mp3', ['length']) == 'correct'


def test_wrong_survives_recheck_with_same_audio(store):
    store.upsert_facts('a/x.mp3', FACTS)
    store.set_reasons('a/x.mp3', ['length'])
    store.decide('a/x.mp3', 'wrong')
    store.upsert_facts('a/x.mp3', FACTS)
    assert store.set_reasons('a/x.mp3', ['length']) == 'wrong'


def test_new_audio_reopens_a_decision(store):
    store.upsert_facts('a/x.mp3', FACTS)
    store.decide('a/x.mp3', 'correct')
    store.upsert_facts('a/x.mp3', {**FACTS, 'signature': OTHER_SIGNATURE})
    assert store.set_reasons('a/x.mp3', ['length']) == 'suspect'


def test_checked_needs_same_signature_and_a_check(store):
    assert not store.checked('a/x.mp3', SIGNATURE)
    store.upsert_facts('a/x.mp3', FACTS)
    store.set_reasons('a/x.mp3', [])
    assert store.checked('a/x.mp3', SIGNATURE)
    assert not store.checked('a/x.mp3', OTHER_SIGNATURE)
    store.upsert_facts('b/y.mp3', {**FACTS, 'checked_at': 0})
    store.set_reasons('b/y.mp3', [], checked=False)
    assert not store.checked('b/y.mp3', SIGNATURE)


def test_review_order_clean_first_then_biggest_length_gap(store):
    store.upsert_facts('a.mp3', {**FACTS, 'file_seconds': 260.0})
    store.set_reasons('a.mp3', ['length'])
    store.upsert_facts('b.mp3', {**FACTS, 'file_seconds': 300.0})
    store.set_reasons('b.mp3', ['length'])
    store.upsert_facts('c.mp3', FACTS)
    store.set_reasons('c.mp3', ['clean'])
    store.upsert_facts('d.mp3', FACTS)
    store.set_reasons('d.mp3', ['maybe_clean'])
    files = [r['file'] for r in store.page('review', 0, 50)]
    assert files == ['c.mp3', 'b.mp3', 'a.mp3', 'd.mp3']


def test_tabs_and_paging(store):
    for n in range(5):
        store.upsert_facts(f'{n}.mp3', FACTS)
        store.set_reasons(f'{n}.mp3', ['clean'])
    store.decide('0.mp3', 'wrong')
    store.decide('1.mp3', 'correct')
    assert len(store.page('review', 0, 2)) == 2
    assert len(store.page('review', 2, 2)) == 1
    assert [r['file'] for r in store.page('replace', 0, 9)] == ['0.mp3']
    assert [r['file'] for r in store.page('correct', 0, 9)] == ['1.mp3']
    assert store.counts() == {
        'suspect': 3,
        'fine': 0,
        'correct': 1,
        'wrong': 1,
        'replaced': 0,
    }


def test_undo_goes_back_to_review(store):
    store.upsert_facts('a.mp3', FACTS)
    store.set_reasons('a.mp3', ['clean'])
    store.decide('a.mp3', 'wrong')
    store.set_why('a.mp3', 'no_youtube_match')
    row = store.decide('a.mp3', 'suspect')
    assert row['status'] == 'suspect'
    assert not row['why']


def test_decide_unknown_file_is_none(store):
    assert store.decide('nope.mp3', 'correct') is None


def test_acoustid_and_notes(store):
    store.upsert_facts('a.mp3', FACTS)
    store.set_reasons('a.mp3', ['clean'], notes=['acoustid_same'])
    store.set_acoustid('a.mp3', 'same')
    row = store.get('a.mp3')
    assert row['acoustid'] == 'same'
    assert row['notes'] == ['acoustid_same']


def test_rekey_follows_moved_file(store):
    store.upsert_facts('a/x.mp3', FACTS)
    store.decide('a/x.mp3', 'correct')
    assert store.rekey('k1', 'k2', 'b/x.mp3') == [('a/x.mp3', 'b/x.mp3')]
    row = store.get('b/x.mp3')
    assert row['status'] == 'correct'
    assert row['content_key'] == 'k2'
    assert store.get('a/x.mp3') is None


def test_rekey_in_place_keeps_path(store):
    store.upsert_facts('a/x.mp3', FACTS)
    assert store.rekey('k1', 'k2') == []
    assert store.get('a/x.mp3')['content_key'] == 'k2'


def test_rename_keeps_an_existing_target(store):
    store.upsert_facts('a.mp3', FACTS)
    store.decide('a.mp3', 'correct')
    store.upsert_facts('b.mp3', FACTS)
    store.decide('b.mp3', 'wrong')
    store.rename('a.mp3', 'b.mp3')
    assert store.get('a.mp3') is None
    assert store.get('b.mp3')['status'] == 'wrong'


def test_drop_forgets_deleted_file(store):
    store.upsert_facts('a.mp3', FACTS)
    assert store.drop('k1') == 1
    assert store.get('a.mp3') is None


def test_files_in_lists_known_rows(store):
    store.upsert_facts('a.mp3', FACTS)
    assert store.last_checked_at() is None
    store.set_reasons('a.mp3', [])
    assert store.last_checked_at() is not None


def test_download_sources_rename_moves_the_video_id(tmp_path):
    sources = DownloadSources(tmp_path / 'library.db')
    sources.record('a/x.mp3', None, 'vid00000001', ['name:a|x'])
    sources.record('b/x.mp3', None, 'stale', [])
    sources.rename('a/x.mp3', 'b/x.mp3')
    assert sources.get('a/x.mp3') is None
    assert sources.get('b/x.mp3')['source'] == 'vid00000001'


def test_rekey_file_owners_moves_row_and_video_id(tmp_path, monkeypatch):
    store = WrongSongsStore(tmp_path / 'library.db')
    sources = DownloadSources(tmp_path / 'library.db')
    store.upsert_facts('a/x.mp3', FACTS)
    sources.record('a/x.mp3', None, 'vid00000001', ['name:a|x'])
    monkeypatch.setattr(app_state.state, 'wrong_songs', store)
    monkeypatch.setattr(app_state.state, 'download_sources', sources)
    ownership.rekey_file_owners('k1', 'k2', 'b/x.mp3')
    assert store.get('b/x.mp3')['content_key'] == 'k2'
    assert sources.get('b/x.mp3')['source'] == 'vid00000001'
    ownership.drop_file_owners('k2')
    assert store.get('b/x.mp3') is None
