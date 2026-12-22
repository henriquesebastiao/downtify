"""Songs that left an ordinary watched playlist (issue #869): what counts
as gone, the preview and the choice of what happens to them. The rules
themselves are tested with the ListenBrainz watches."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from downtify.metadata import spotify
from downtify.monitor import core as monitor
from downtify.monitor import discovery_rotation as rotation
from downtify.monitor import watch_reads
from downtify.services import discovery_cleanup
from downtify.services import state as app_state
from downtify.web.routes import monitor as monitor_routes

URL = 'https://open.spotify.com/playlist/pl1'


def _now():
    return datetime.now(timezone.utc)


@pytest.fixture
def world(tmp_path, monkeypatch):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist('pl1', 'New Metal', URL, user_id=1)
    monkeypatch.setattr(watch_reads, 'reads', watch_reads.WatchReads())
    monkeypatch.setattr(spotify, '_partly_read', set())
    for name in ('likes', 'play_history', 'track_owners'):
        monkeypatch.setattr(app_state.state, name, None)
    monkeypatch.setattr(app_state.state, 'monitor_db', db)
    monkeypatch.setattr(app_state.state, 'settings', {})
    monkeypatch.setattr(app_state, 'library_context', lambda: None)
    monkeypatch.setattr(
        discovery_cleanup,
        'list_entries_for_stored_paths',
        lambda _ctx, files: [
            {'file': f, 'title': f[:-4], 'artist': 'Someone'} for f in files
        ],
    )
    monkeypatch.setattr(
        discovery_cleanup, '_held_elsewhere', lambda _w: {'b.mp3'}
    )
    monkeypatch.setattr(discovery_cleanup, 'trash_ready', lambda: True)
    monkeypatch.setattr(discovery_cleanup, 'is_admin', lambda _uid: True)
    return SimpleNamespace(db=db, id=watch.id)


def _fill(world, weeks_ago=2):
    for track in ('a', 'b'):
        world.db.mark_track_downloaded(
            world.id, track, f'{track}.mp3', outcome='downloaded'
        )
    world.db.discovery.note_check(
        world.id,
        {'z'},
        {'a': 'a.mp3', 'b': 'b.mp3'},
        now=_now() - timedelta(weeks=weeks_ago),
    )
    world.db.update_playlist(world.id, last_checked=_now().isoformat())


def _clean(world):
    trashed = []

    async def trash(files, _user_id):
        trashed.extend(files)
        return files

    asyncio.run(discovery_cleanup.run_once(trash))
    return trashed


def _note(world, tracks):
    watch = world.db.get_playlist(world.id)
    return monitor._note_left(
        world.db, watch, [{'song_id': track} for track in tracks]
    )


def _out(world):
    return {row['track_id'] for row in world.db.discovery.due(world.id, 0)}


def test_nothing_is_removed_until_someone_chooses_it(world):
    _fill(world, weeks_ago=50)
    assert _clean(world) == []


def test_only_the_song_no_other_playlist_has_goes(world):
    _fill(world)
    world.db.discovery.set_options(world.id, mode='unless_kept', weeks=1)
    assert _clean(world) == ['a.mp3']
    assert world.db.discovery.summary(world.id) == {
        'out': 0,
        'kept': 1,
        'trashed': 1,
    }


def test_the_weeks_have_to_pass_first(world):
    _fill(world, weeks_ago=2)
    world.db.discovery.set_options(world.id, mode='unless_kept', weeks=3)
    assert _clean(world) == []


@pytest.mark.parametrize(
    'spoil',
    [
        lambda w: w.db.update_playlist(w.id, enabled=False),
        lambda w: w.db.update_playlist(
            w.id, last_checked=(_now() - timedelta(days=15)).isoformat()
        ),
        lambda w: watch_reads.note_failure(w.db.get_playlist(w.id), 'boom'),
        lambda w: spotify._partly_read.add('pl1'),
    ],
    ids=['paused', 'not checked lately', 'last read failed', 'read in part'],
)
def test_nothing_is_removed_when_the_playlist_isnt_known(world, spoil):
    _fill(world)
    world.db.discovery.set_options(world.id, mode='unless_kept', weeks=1)
    spoil(world)
    assert _clean(world) == []
    assert _out(world) == {'a', 'b'}


def test_songs_missing_from_a_partial_or_empty_read_havent_left(world):
    for track in ('a', 'b'):
        world.db.mark_track_downloaded(world.id, track, f'{track}.mp3')
    spotify._partly_read.add('pl1')
    assert _note(world, ['a']) == 0
    spotify._partly_read.clear()
    assert _note(world, []) == 0
    assert _out(world) == set()
    assert _note(world, ['a']) == 1
    assert _out(world) == {'b'}
    # Even a partial read shows that a song is back.
    spotify._partly_read.add('pl1')
    _note(world, ['b'])
    assert _out(world) == set()


def test_spotify_says_when_it_got_only_the_first_songs(monkeypatch):
    monkeypatch.setattr(spotify, '_partly_read', set())
    monkeypatch.setattr(
        spotify.spotify_companion, 'personal_playlist', lambda _id: None
    )
    monkeypatch.setattr(
        spotify, '_playlist_embed_or_companion', lambda _id: {}
    )
    monkeypatch.setattr(spotify, '_entity_from', lambda _p: {'name': 'Mix'})
    monkeypatch.setattr(spotify, '_note_playlist_cover', lambda *_: None)
    monkeypatch.setattr(spotify, '_token_from_embed_payload', lambda _p: 't')
    monkeypatch.setattr(spotify, '_parse_playlist_tracks', lambda _e: ['1'])
    monkeypatch.setattr(spotify, '_with_embed_previews', lambda t, _e: t)

    def refused(*_args):
        raise RuntimeError('query refused')

    monkeypatch.setattr(spotify, '_graphql_all_tracks', refused)
    assert spotify.playlist_tracks_from_id('pl1') == ['1']
    assert spotify.read_in_part('pl1')

    monkeypatch.setattr(
        spotify, '_graphql_all_tracks', lambda *_: ('Mix', ['1', '2'])
    )
    assert spotify.playlist_tracks_from_id('pl1') == ['1', '2']
    assert not spotify.read_in_part('pl1')


def test_the_preview_changes_nothing(world):
    _fill(world, weeks_ago=0)
    watch = world.db.get_playlist(world.id)
    shown = discovery_cleanup.preview(watch, 'unless_kept')
    assert [
        (s['title'], s['verdict'], s['reason']) for s in shown['songs']
    ] == [
        ('a', 'trash', 'not_kept'),
        ('b', 'keep', 'elsewhere'),
    ]
    assert shown['more'] == 0
    assert _out(world) == {'a', 'b'}
    assert world.db.discovery.options(world.id)['mode'] == rotation.MODE_KEEP


def _request(monkeypatch, payload=None, *, user=1, admin=False):
    async def body(_request):
        return payload or {}

    monkeypatch.setattr(monitor_routes.deps, 'json_object', body)
    monkeypatch.setattr(
        monitor_routes.deps, 'request_is_admin', lambda _r: admin
    )
    monkeypatch.setattr(
        monitor_routes.deps, 'request_user_id', lambda _r: user
    )
    return object()


def test_the_choice_is_saved(world, monkeypatch):
    _fill(world)
    request = _request(monkeypatch, {'mode': 'unless_played', 'weeks': 6})
    view = asyncio.run(monitor_routes.set_left_songs(world.id, request))
    assert (view['mode'], view['weeks'], view['out']) == (
        'unless_played',
        6,
        2,
    )
    assert (
        asyncio.run(monitor_routes.get_left_songs(world.id, request)) == view
    )


@pytest.mark.parametrize('payload', [{'mode': 'all'}, {'weeks': 0}])
def test_a_bad_choice_is_refused(world, monkeypatch, payload):
    request = _request(monkeypatch, payload)
    with pytest.raises(HTTPException) as err:
        asyncio.run(monitor_routes.set_left_songs(world.id, request))
    assert err.value.status_code == 400


def test_someone_elses_watch_and_artist_watches_are_not_found(
    world, monkeypatch
):
    request = _request(monkeypatch, user=2)
    artist = world.db.add_playlist(
        'UC1', 'Band', 'https://example.com', user_id=2, kind='artist'
    )
    for watch_id in (world.id, artist.id):
        with pytest.raises(HTTPException) as err:
            asyncio.run(monitor_routes.get_left_songs(watch_id, request))
        assert err.value.status_code == 404
