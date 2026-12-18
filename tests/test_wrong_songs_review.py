"""Marking suspects correct or wrong (downtify/web/routes/wrong_songs.py,
wrong_songs.decide)."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from downtify.downloads.download_sources import DownloadSources
from downtify.services import state as app_state
from downtify.upgrade import wrong_songs as ws
from downtify.upgrade.wrong_songs_store import WrongSongsStore
from downtify.web.routes import wrong_songs as routes

FACTS = {
    'content_key': 'k',
    'video_id': 'vid00000001',
    'video_explicit': 0,
    'reference_explicit': 1,
    'file_seconds': 200.0,
    'reference_seconds': 200.0,
    'title': 'Song',
    'artist': 'Artist',
    'album': 'Album',
}
KEYS = ['name:artist|song', 'spotify:0123456789012345678901']


@pytest.fixture
def stores(tmp_path, monkeypatch):
    store = WrongSongsStore(tmp_path / 'library.db')
    sources = DownloadSources(tmp_path / 'library.db')
    monkeypatch.setattr(app_state.state, 'wrong_songs', store)
    monkeypatch.setattr(app_state.state, 'download_sources', sources)
    store.upsert_facts('a.mp3', FACTS)
    store.set_reasons('a.mp3', ['clean'])
    sources.record('a.mp3', None, 'vid00000001', KEYS)
    return store, sources


def _rejected(sources) -> set[str]:
    return sources.rejected_for({
        'spotify_id': '0123456789012345678901',
        'name': 'Song',
        'artists': ['Artist'],
    })


def test_wrong_rejects_the_video_for_the_song(stores):
    store, sources = stores
    row = ws.decide('a.mp3', 'wrong')
    assert row['status'] == 'wrong'
    assert _rejected(sources) == {'vid00000001'}


def test_wrong_with_only_stored_names_still_rejects(stores):
    store, sources = stores
    # No recorded keys: the song's name is enough.
    sources.record('a.mp3', None, 'vid00000001', [])
    ws.decide('a.mp3', 'wrong')
    assert sources.rejected_for({'name': 'Song', 'artists': ['Artist']}) == {
        'vid00000001'
    }


def test_undo_wrong_allows_it_again(stores):
    store, sources = stores
    ws.decide('a.mp3', 'wrong')
    row = ws.decide('a.mp3', 'undo')
    assert row['status'] == 'suspect'
    assert _rejected(sources) == set()


def test_correct_moves_to_correct_tab_and_back(stores):
    store, _ = stores
    ws.decide('a.mp3', 'correct')
    assert [r['file'] for r in store.page('correct', 0, 9)] == ['a.mp3']
    assert ws.decide('a.mp3', 'undo')['status'] == 'suspect'


def test_decide_unknown_file_404(stores):
    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            routes.wrong_songs_decide(
                routes.Decision(file='nope.mp3', decision='correct'),
                user_id=1,
            )
        )
    assert caught.value.status_code == 404


def test_bad_decision_is_refused():
    with pytest.raises(ValidationError):
        routes.Decision(file='a.mp3', decision='maybe')


def test_tab_paging_and_counts(stores):
    store, _ = stores
    for n in range(3):
        store.upsert_facts(f'{n}.mp3', FACTS)
        store.set_reasons(f'{n}.mp3', ['length'])
    body = asyncio.run(
        routes.wrong_songs_songs(tab='review', offset=1, limit=2)
    )
    assert [r['file'] for r in body['rows']] == ['0.mp3', '1.mp3']
    assert body['counts']['suspect'] == 4
    row = body['rows'][0]
    assert row['title'] == 'Song'
    assert row['artist'] == 'Artist'
    assert row['reasons'] == ['length']
    assert 'signature' not in row


def test_bad_tab_400(stores):
    with pytest.raises(HTTPException) as caught:
        asyncio.run(routes.wrong_songs_songs(tab='nope', offset=0, limit=10))
    assert caught.value.status_code == 400
