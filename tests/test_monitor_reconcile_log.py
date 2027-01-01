"""The hourly sweep of downloaded songs: what it forgot, shown on the
Monitor page, and the hold when a whole folder looks away (#394, item 6)."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from downtify.library.track_index import TrackIndex
from downtify.monitor import core as monitor
from downtify.monitor import reconcile_log
from downtify.monitor.core import PlaylistMonitorDB
from downtify.upgrade.deemix_store import AudioReplacementStore
from downtify.web.routes import monitor as monitor_routes


class _Downloader:
    organize_by_artist = False
    organize_by_album = False

    def __init__(self, folder):
        self.download_dir = folder


@pytest.fixture
def log(tmp_path, monkeypatch):
    fresh = reconcile_log.ReconcileLog()
    fresh.configure(tmp_path / 'data' / reconcile_log.FILE_NAME)
    monkeypatch.setattr(reconcile_log, 'log', fresh)
    return fresh


def _watch_with(tmp_path, present: int, missing: int):
    db = PlaylistMonitorDB(str(tmp_path / 'monitor.db'))
    watch = db.add_playlist('pl1', 'F 2.0', 'url', 60)
    for i in range(present):
        (tmp_path / f'here{i}.mp3').write_bytes(b'')
        db.mark_track_downloaded(watch.id, f'here{i}', f'here{i}.mp3')
    for i in range(missing):
        db.mark_track_downloaded(watch.id, f'gone{i}', f'gone{i}.mp3')
    return db, watch


def _sweep(db, tmp_path, **kwargs):
    return asyncio.run(
        monitor.reconcile_downloaded_tracks(
            db, _Downloader(tmp_path), **kwargs
        )
    )


def test_a_sweep_lists_what_it_forgot_with_the_watch(tmp_path, log):
    db, watch = _watch_with(tmp_path, present=3, missing=2)

    assert _sweep(db, tmp_path) == 2

    status = log.status()
    assert status['last']['checked'] == 5
    assert status['last']['removed'] == 2
    assert status['held'] is None
    assert {r['track_id'] for r in status['removed']} == {'gone0', 'gone1'}
    row = status['removed'][0]
    assert (row['watch_id'], row['watch'], row['kind']) == (
        watch.id,
        'F 2.0',
        'playlist',
    )
    assert row['filename'].startswith('gone')
    assert row['at']


def test_the_list_survives_a_restart(tmp_path, log):
    db, _ = _watch_with(tmp_path, present=1, missing=1)
    _sweep(db, tmp_path)

    again = reconcile_log.ReconcileLog()
    again.configure(log.path)

    assert again.status()['removed'][0]['track_id'] == 'gone0'


def test_a_folder_that_looks_away_is_held_not_forgotten(tmp_path, log):
    # Everything missing at once: a share that didn't mount.
    db, watch = _watch_with(tmp_path, present=0, missing=60)

    assert _sweep(db, tmp_path) == 0

    assert len(db.get_track_filenames(watch.id)) == 60
    held = log.status()['held']
    assert held['count'] == 60
    assert held['checked'] == 60
    assert len(held['songs']) == reconcile_log.SAMPLE
    assert log.status()['removed'] == []


def test_an_admin_can_forget_a_held_sweep(tmp_path, log):
    db, watch = _watch_with(tmp_path, present=0, missing=60)
    _sweep(db, tmp_path)

    assert _sweep(db, tmp_path, allow_many=True) == 60

    assert db.get_track_filenames(watch.id) == {}
    assert log.status()['held'] is None
    assert len(log.status()['removed']) == 60


def test_the_hold_clears_once_the_folder_is_back(tmp_path, log):
    db, watch = _watch_with(tmp_path, present=0, missing=60)
    _sweep(db, tmp_path)
    for i in range(60):
        (tmp_path / f'gone{i}.mp3').write_bytes(b'')

    assert _sweep(db, tmp_path) == 0

    assert log.status()['held'] is None
    assert len(db.get_track_filenames(watch.id)) == 60


def test_many_missing_in_a_big_library_still_go(tmp_path, log):
    # 60 of 1000 is a deleted folder or two, not a library that's away.
    db, _ = _watch_with(tmp_path, present=940, missing=60)

    assert _sweep(db, tmp_path) == 60
    assert log.status()['held'] is None


@pytest.mark.parametrize(
    ('missing', 'total', 'held'),
    [(49, 49, False), (50, 50, True), (50, 500, True), (50, 501, False)],
)
def test_should_hold(missing, total, held):
    assert reconcile_log.should_hold(missing, total) is held


def test_the_list_keeps_the_newest(tmp_path, log, monkeypatch):
    monkeypatch.setattr(reconcile_log, 'KEEP', 3)
    log.swept(5, [{'track_id': 'a'}, {'track_id': 'b'}])
    log.swept(5, [{'track_id': 'c'}, {'track_id': 'd'}])

    assert [r['track_id'] for r in log.status()['removed']] == ['c', 'd', 'a']


def test_clearing_empties_the_list_but_keeps_a_hold(tmp_path, log):
    log.swept(5, [{'track_id': 'a'}])
    log.held(100, [{'track_id': 'b'}])

    log.clear()

    assert log.status()['removed'] == []
    assert log.status()['held']['count'] == 1
    saved = json.loads(log.path.read_text('utf-8'))
    assert 'removed' not in saved


def test_an_unreadable_file_starts_empty(tmp_path):
    path = tmp_path / reconcile_log.FILE_NAME
    path.write_text('{not json', 'utf-8')
    fresh = reconcile_log.ReconcileLog()
    fresh.configure(path)

    assert fresh.status() == {'last': None, 'held': None, 'removed': []}


def test_the_forget_route_says_how_many_it_forgot(tmp_path, log, monkeypatch):

    db, _ = _watch_with(tmp_path, present=0, missing=60)
    _sweep(db, tmp_path)
    monkeypatch.setattr(monitor_routes.state, 'monitor_db', db)
    monkeypatch.setattr(
        monitor_routes.state, 'downloader', _Downloader(tmp_path)
    )
    monkeypatch.setattr(monitor_routes.state, 'settings', {})

    result = asyncio.run(monitor_routes.monitor_reconcile_forget())

    assert result['forgotten'] == 60
    assert len(result['removed']) == 60
    assert result['held'] is None


# ── Songs a task replaced ────────────────────────────────────────────────


def _replaced(store, old: str, new: str) -> None:
    store.save_prepared({
        'old_file': old,
        'run_id': 0,
        'new_file': new,
        'old_key': old,
        'new_key': new,
        'old_sha': '',
        'new_sha': '',
        'new_metadata': {},
        'catalog': {},
        'delete_original': True,
    })
    store.mark(old, 'removed', deleted=True)


@pytest.fixture
def library(tmp_path):
    path = tmp_path / 'library.db'
    return SimpleNamespace(
        replacements=AudioReplacementStore(path), index=TrackIndex(path)
    )


def _sweep_with(db, tmp_path, library):
    return _sweep(
        db,
        tmp_path,
        replacements=library.replacements,
        track_index=library.index,
    )


def test_a_replaced_song_follows_its_new_file(tmp_path, log, library):
    # Converted, upgraded or merged: the watch's record still says the
    # old name, but nothing was lost.
    db, watch = _watch_with(tmp_path, present=1, missing=1)
    (tmp_path / 'gone0 (HQ).mp3').write_bytes(b'')
    _replaced(library.replacements, 'gone0.mp3', 'gone0 (HQ).mp3')

    assert _sweep_with(db, tmp_path, library) == 0

    assert db.get_track_filenames(watch.id)['gone0'] == 'gone0 (HQ).mp3'
    assert log.status()['removed'] == []


def test_a_song_replaced_twice_follows_to_the_last_file(
    tmp_path, log, library
):
    db, watch = _watch_with(tmp_path, present=1, missing=1)
    (tmp_path / 'third.mp3').write_bytes(b'')
    _replaced(library.replacements, 'gone0.mp3', 'second.flac')
    _replaced(library.replacements, 'second.flac', 'third.mp3')

    assert _sweep_with(db, tmp_path, library) == 0
    assert db.get_track_filenames(watch.id)['gone0'] == 'third.mp3'


def test_replacements_that_point_at_each_other_end(tmp_path, log, library):
    db, _ = _watch_with(tmp_path, present=1, missing=1)
    _replaced(library.replacements, 'gone0.mp3', 'other.mp3')
    _replaced(library.replacements, 'other.mp3', 'gone0.mp3')

    assert _sweep_with(db, tmp_path, library) == 1


def test_a_replacement_that_is_gone_too_is_listed(tmp_path, log, library):
    db, watch = _watch_with(tmp_path, present=1, missing=1)
    _replaced(library.replacements, 'gone0.mp3', 'gone0 (HQ).mp3')

    assert _sweep_with(db, tmp_path, library) == 1

    assert 'gone0' not in db.get_track_filenames(watch.id)
    assert [r['track_id'] for r in log.status()['removed']] == ['gone0']


def test_a_song_the_library_has_elsewhere_is_followed(tmp_path, log, library):
    db, watch = _watch_with(tmp_path, present=1, missing=0)
    track_id = '0dMDaYjkftM7TED4unjgrZ'
    db.mark_track_downloaded(watch.id, track_id, 'dennis marcus - Drum.mp3')
    (tmp_path / 'dennsgh - Drum.mp3').write_bytes(b'')
    library.index.register(track_id, 'dennsgh - Drum.mp3')

    assert _sweep_with(db, tmp_path, library) == 0
    assert db.get_track_filenames(watch.id)[track_id] == 'dennsgh - Drum.mp3'


def test_replaced_songs_do_not_hold_a_sweep(tmp_path, log, library):
    # Converting a whole library isn't a folder that is away.
    db, _ = _watch_with(tmp_path, present=0, missing=60)
    for i in range(60):
        (tmp_path / f'new{i}.mp3').write_bytes(b'')
        _replaced(library.replacements, f'gone{i}.mp3', f'new{i}.mp3')

    assert _sweep_with(db, tmp_path, library) == 0
    assert log.status()['held'] is None


def _status(monkeypatch, db, tmp_path, library):
    state = monitor_routes.state
    monkeypatch.setattr(state, 'monitor_db', db)
    monkeypatch.setattr(state, 'downloader', _Downloader(tmp_path))
    monkeypatch.setattr(state, 'settings', {})
    monkeypatch.setattr(state, 'audio_replacements', library.replacements)
    monkeypatch.setattr(state, 'track_index', library.index)
    return monitor_routes.monitor_reconcile_status()


def test_a_song_that_is_back_leaves_the_list(
    tmp_path, log, library, monkeypatch
):
    db, watch = _watch_with(tmp_path, present=1, missing=2)
    _sweep(db, tmp_path)
    # The watch downloaded one of them again, under another name.
    (tmp_path / 'back.mp3').write_bytes(b'')
    db.mark_track_downloaded(watch.id, 'gone0', 'back.mp3')

    status = _status(monkeypatch, db, tmp_path, library)

    assert [r['track_id'] for r in status['removed']] == ['gone1']


def test_a_listed_song_found_replaced_leaves_the_list(
    tmp_path, log, library, monkeypatch
):
    db, _ = _watch_with(tmp_path, present=1, missing=2)
    _sweep(db, tmp_path)
    (tmp_path / 'new.mp3').write_bytes(b'')
    _replaced(library.replacements, 'gone0.mp3', 'new.mp3')

    status = _status(monkeypatch, db, tmp_path, library)

    assert [r['track_id'] for r in status['removed']] == ['gone1']
