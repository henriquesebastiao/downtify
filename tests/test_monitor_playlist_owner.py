"""Who made a watched playlist: read off Spotify's embed page with its
songs, kept on the watch and returned as ``owner``."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import closing

import pytest

from downtify.metadata import spotify
from downtify.monitor.core import PlaylistMonitorDB
from downtify.services import state as app_state
from downtify.web.routes import monitor as monitor_routes
from tests.test_monitor_edit import _Req
from tests.test_watch_source_rename import _check, _Downloader

PLAYLIST_ID = '3cEYpjA9oz9GiPac4AsH4n'
OTHER_ID = '37i9dQZF1DXcBWIGoYBM5M'
URL = f'https://open.spotify.com/playlist/{PLAYLIST_ID}'


@pytest.fixture
def page(monkeypatch):
    """The entity of the playlist's embed page, to change per test."""

    entity = {
        'type': 'playlist',
        'name': 'Road trip',
        'subtitle': 'Maria',
        'trackList': [],
    }
    payload = {'props': {'pageProps': {'state': {'data': {'entity': entity}}}}}
    monkeypatch.setattr(
        spotify, '_playlist_embed_or_companion', lambda _id: payload
    )
    monkeypatch.setattr(spotify, '_seen_playlist_owners', {})
    return entity


@pytest.fixture
def db(tmp_path):
    return PlaylistMonitorDB(tmp_path / 'monitor.db')


def _run_check(db, watch, tmp_path):
    _check(db, watch, _Downloader(tmp_path / 'music'), None)
    return db.get_playlist(watch.id)


@pytest.mark.parametrize(
    'read', [spotify.playlist_tracks_from_id, spotify.playlist_info_and_tracks]
)
def test_reading_the_songs_notes_the_maker(page, read):
    read(PLAYLIST_ID)

    assert spotify.seen_playlist_owner(PLAYLIST_ID) == 'Maria'


@pytest.mark.parametrize('subtitle', [None, '', '  ', 7])
def test_a_page_without_a_maker_notes_nothing(page, subtitle):
    page['subtitle'] = subtitle

    spotify.playlist_tracks_from_id(PLAYLIST_ID)

    assert not spotify.seen_playlist_owner(PLAYLIST_ID)


def test_a_check_keeps_the_maker(page, db, tmp_path):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    assert watch.owner is None

    assert _run_check(db, watch, tmp_path).owner == 'Maria'


def test_a_check_follows_a_maker_who_changed_name(page, db, tmp_path):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    watch = _run_check(db, watch, tmp_path)
    page['subtitle'] = 'Maria B'

    assert _run_check(db, watch, tmp_path).owner == 'Maria B'


def test_a_check_without_a_maker_keeps_the_known_one(page, db, tmp_path):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    watch = _run_check(db, watch, tmp_path)
    page['subtitle'] = ''

    assert _run_check(db, watch, tmp_path).owner == 'Maria'


def test_a_watch_pointed_at_another_playlist_forgets_the_maker(db):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    db.update_playlist(watch.id, owner='Maria')

    moved = db.retarget_playlist(watch.id, OTHER_ID, 'Hits', 'url')

    assert moved.owner is None


def test_an_older_database_gains_the_column_and_keeps_its_watches(tmp_path):
    path = tmp_path / 'monitor.db'
    PlaylistMonitorDB(path).add_playlist(PLAYLIST_ID, 'Road trip', URL)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute('ALTER TABLE monitored_playlists DROP COLUMN owner')
        conn.commit()

    for _start in range(2):
        db = PlaylistMonitorDB(path)
    (watch,) = db.list_playlists()

    assert (watch.name, watch.owner) == ('Road trip', None)
    assert db.update_playlist(watch.id, owner='Maria').owner == 'Maria'


def test_the_list_returns_the_maker_or_null(db, monkeypatch):
    monkeypatch.setattr(app_state.state, 'monitor_db', db)
    known = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    unknown = db.add_playlist(OTHER_ID, 'Hits', 'url')
    db.update_playlist(known.id, owner='Maria')

    listed = asyncio.run(monitor_routes.list_monitor_playlists(_Req({})))

    owners = {w['id']: w['owner'] for w in json.loads(json.dumps(listed))}
    assert owners == {known.id: 'Maria', unknown.id: None}


def _member(name, *, owner=False, level='CONTRIBUTOR'):
    return {
        'isOwner': owner,
        'permissionLevel': level,
        'user': {'data': {'name': name}},
    }


@pytest.fixture
def members(page, monkeypatch):
    """The playlist's members as Spotify lists them with its songs, to
    change per test."""

    listed = [_member('Maria', owner=True), _member('Sam'), _member('Ana')]
    answer = {
        'name': 'Road trip',
        'members': {'items': listed, 'totalCount': 3},
        'content': {'items': [], 'totalCount': 0},
    }
    monkeypatch.setattr(spotify, '_token_from_embed_payload', lambda _p: 't')
    monkeypatch.setattr(spotify, '_graphql_fetch_page', lambda *_a: answer)
    monkeypatch.setattr(spotify, '_seen_playlist_collaborators', {})
    return answer


def _collaborators_after_check(db, watch, tmp_path):
    return _run_check(db, watch, tmp_path).to_dict()['collaborators']


def test_a_check_keeps_the_collaborators_without_the_maker(
    members, db, tmp_path
):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    assert watch.to_dict()['collaborators'] is None

    assert _collaborators_after_check(db, watch, tmp_path) == ['Sam', 'Ana']


def test_people_who_can_only_look_are_no_collaborators(members, db, tmp_path):
    members['members']['items'].append(_member('Guest', level='VIEWER'))
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)

    assert _collaborators_after_check(db, watch, tmp_path) == ['Sam', 'Ana']


def test_collaborators_who_left_are_dropped(members, db, tmp_path):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    _collaborators_after_check(db, watch, tmp_path)
    del members['members']['items'][1:]

    assert _collaborators_after_check(db, watch, tmp_path) == []


@pytest.mark.parametrize('answer', [None, {}, {'items': None}, 'x'])
def test_an_answer_without_members_keeps_the_known_ones(
    members, db, tmp_path, answer
):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    _collaborators_after_check(db, watch, tmp_path)
    members['members'] = answer

    assert _collaborators_after_check(db, watch, tmp_path) == ['Sam', 'Ana']


@pytest.mark.parametrize(
    'row',
    [
        None,
        {},
        {'user': None},
        {'user': 'x'},
        {'user': {'data': 'x'}},
        {'user': {'data': {'name': ' '}}},
    ],
)
def test_a_member_without_a_name_is_left_out(members, db, tmp_path, row):
    members['members']['items'].append(row)
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)

    assert _collaborators_after_check(db, watch, tmp_path) == ['Sam', 'Ana']


def test_a_watch_pointed_at_another_playlist_forgets_collaborators(db):
    watch = db.add_playlist(PLAYLIST_ID, 'Road trip', URL)
    db.update_playlist(watch.id, collaborators='["Sam"]')

    moved = db.retarget_playlist(watch.id, OTHER_ID, 'Hits', 'url')

    assert moved.collaborators is None


def test_an_older_database_gains_the_collaborators_column(tmp_path):
    path = tmp_path / 'monitor.db'
    PlaylistMonitorDB(path).add_playlist(PLAYLIST_ID, 'Road trip', URL)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            'ALTER TABLE monitored_playlists DROP COLUMN collaborators'
        )
        conn.commit()

    (watch,) = PlaylistMonitorDB(path).list_playlists()

    assert (watch.name, watch.collaborators) == ('Road trip', None)
