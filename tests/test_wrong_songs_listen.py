"""Listen deeper: AcoustID on the suspects (wrong_songs.ListenRunner)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException

from downtify.metadata import acoustid
from downtify.services import state as app_state
from downtify.upgrade import wrong_songs as ws
from downtify.upgrade.wrong_songs_store import WrongSongsStore
from downtify.web.routes import wrong_songs as routes

FACTS = {
    'content_key': 'k',
    'video_id': 'vid00000001',
    'video_explicit': 1,
    'reference_explicit': 1,
    'file_seconds': 200.0,
    'reference_seconds': 200.0,
    'title': 'Song',
    'artist': 'Artist',
}


@pytest.fixture
def store(tmp_path):
    return WrongSongsStore(tmp_path / 'library.db')


def _suspect(store, file, reasons, **facts):
    store.upsert_facts(file, {**FACTS, **facts})
    store.set_reasons(file, reasons)


def _runner(store, verdicts, *, key='KEY', errors=None):
    calls: list[str] = []

    def identify(path, song, api_key):
        calls.append(path.name)
        if errors:
            raise errors.pop(0)
        return acoustid.Identity(verdicts[path.name])

    runner = ws.ListenRunner(
        store=lambda: store,
        key=lambda: key,
        resolve=lambda file: Path('/music') / file,
        identify=identify,
        sleep=lambda seconds: None,
    )
    runner.calls = calls
    return runner


def test_other_recording_adds_reason_and_ranks_up(store):
    _suspect(store, 'a.mp3', ['length'], file_seconds=260.0)
    _suspect(store, 'b.mp3', ['length'], file_seconds=300.0)
    runner = _runner(store, {'a.mp3': 'different', 'b.mp3': 'unknown'})
    runner.start(user_id=1, wait=True)
    assert store.get('a.mp3')['reasons'] == ['other_recording', 'length']
    assert store.get('a.mp3')['acoustid'] == 'other'
    assert store.get('b.mp3')['acoustid'] == 'unknown'
    # Another recording outranks a bigger length gap.
    assert [r['file'] for r in store.page('review', 0, 9)] == [
        'a.mp3',
        'b.mp3',
    ]


def test_acoustid_same_keeps_clean(store):
    _suspect(store, 'a.mp3', ['clean'], video_explicit=0)
    runner = _runner(store, {'a.mp3': 'confirmed'})
    runner.start(user_id=1, wait=True)
    row = store.get('a.mp3')
    assert row['status'] == 'suspect'
    assert row['reasons'] == ['clean']
    assert row['notes'] == ['acoustid_same']
    assert row['acoustid'] == 'same'


def test_listen_skips_already_listened_and_decided(store):
    _suspect(store, 'a.mp3', ['length'], file_seconds=260.0)
    store.set_acoustid('a.mp3', 'unknown')
    _suspect(store, 'b.mp3', ['length'], file_seconds=260.0)
    store.decide('b.mp3', 'correct')
    _suspect(store, 'c.mp3', ['length'], file_seconds=260.0)
    runner = _runner(store, {'c.mp3': 'unknown'})
    runner.start(user_id=1, wait=True)
    assert runner.calls == ['c.mp3']
    assert runner.status()['total'] == 1


def test_busy_acoustid_backs_off_then_carries_on(store):
    _suspect(store, 'a.mp3', ['length'], file_seconds=260.0)
    runner = _runner(
        store,
        {'a.mp3': 'different'},
        errors=[acoustid.AcoustIDError('busy')],
    )
    runner.start(user_id=1, wait=True)
    assert runner.status()['state'] == 'done'
    assert store.get('a.mp3')['acoustid'] == 'other'


def test_refused_key_ends_the_run(store):
    _suspect(store, 'a.mp3', ['length'], file_seconds=260.0)
    runner = _runner(
        store, {}, errors=[acoustid.InvalidKey('AcoustID refused the key')]
    )
    runner.start(user_id=1, wait=True)
    status = runner.status()
    assert status['state'] == 'failed'
    assert 'key' in status['error']


def test_listen_without_key_409(tmp_path, monkeypatch):
    monkeypatch.setattr(
        app_state.state, 'wrong_songs', WrongSongsStore(tmp_path / 'l.db')
    )
    monkeypatch.setattr(routes, '_acoustid_key', lambda: '')
    with pytest.raises(HTTPException) as caught:
        asyncio.run(routes.wrong_songs_listen(user_id=1))
    assert caught.value.status_code == 409
    assert caught.value.detail == {'code': 'no_acoustid_key'}


def test_listen_is_a_board_job():
    from downtify.maintenance import jobs  # noqa: PLC0415

    spec = jobs.get('wrong_songs_listen')
    assert spec.task_kind == 'wrong_songs'
    assert ws.ListenRunner.title.startswith(spec.task_title_prefix)
