"""The Release Radar playlist: written, listed, switched off
(downtify/services/release_radar.py), and what an artist watch keeps for
it (downtify/monitor/artist_catalogue.py)."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from downtify.auth.core import Principal
from downtify.auth.users import UserStore
from downtify.library.catalog import LibraryContext
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.monitor import release_radar as radar
from downtify.monitor.core import KIND_ARTIST, PlaylistMonitorDB
from downtify.playlists import m3u
from downtify.playlists.manual import ManualPlaylistError, _validated_name
from downtify.playlists.reserved import RADAR_PLAYLIST_NAME
from downtify.services import access, release_radar
from downtify.services import state as app_state
from downtify.sources import providers
from downtify.web.routes import accounts as accounts_routes
from downtify.web.routes import playlists as playlists_routes

ADMIN, ANA, OTHER_ADMIN = 1, 2, 3
TODAY = date.today()
NOW = datetime.now(timezone.utc)


def _request(user_id: int, body: Any = None) -> Request:
    role = 'user' if user_id == ANA else 'admin'
    raw = json.dumps(body).encode() if body is not None else b''

    async def receive() -> dict[str, Any]:
        return {'type': 'http.request', 'body': raw, 'more_body': False}

    principal = Principal('device', 'client', '', user_id, 'someone', role)
    return Request(
        {
            'type': 'http',
            'headers': [],
            'query_string': b'',
            'state': {'principal': principal},
        },
        receive,
    )


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Two admins and Ana; an empty library and no watches."""

    users = UserStore(tmp_path / 'lib.db')
    users.create('admin', 'password-1', 'admin')
    users.create('ana', 'password-2')
    users.create('boss', 'password-3', 'admin')
    root = tmp_path / 'downloads'
    root.mkdir()
    db = PlaylistMonitorDB(tmp_path / 'monitor.db')
    state = app_state.state
    ctx = LibraryContext(download_dir=root)
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    monkeypatch.setattr(state, 'auth', SimpleNamespace(users=users))
    monkeypatch.setattr(state, 'downloader', SimpleNamespace())
    monkeypatch.setattr(state, 'monitor_db', db)
    monkeypatch.setattr(state, 'release_radar', {})
    for name in ('likes', 'playlist_catalog', 'playlist_shares'):
        monkeypatch.setattr(state, name, None)
    monkeypatch.setattr(state, 'manual_playlist_owners', None)
    monkeypatch.setitem(state.settings, 'library_only', False)
    # No tags to read in these files: only the watch's own record counts.
    monkeypatch.setattr(release_radar.batches, 'library_songs', lambda: None)
    invalidate_library_paths_cache()
    yield SimpleNamespace(users=users, root=root, db=db, state=state)
    invalidate_library_paths_cache()


def _watch(world: Any, artist: str, user_id: int = ADMIN) -> Any:
    return world.db.add_playlist(
        f'UC-{artist}', artist, 'url', 60, KIND_ARTIST, user_id=user_id
    )


def _out(
    world: Any,
    watch: Any,
    name: str,
    songs: list[str],
    days_ago: int = 3,
) -> str:
    """A release of *watch*'s artist with a known date, downloaded: a
    single when its one song has its name."""

    album_id = f'MPREb_{watch.id}_{name}'
    world.db.catalogue.record(
        watch.id,
        [
            {
                'album_id': album_id,
                'name': name,
                'release_type': 'Single' if songs == [name] else 'Album',
                'release_date': (TODAY - timedelta(days=days_ago)).isoformat(),
                'source': 'youtube',
            }
        ],
    )
    world.db.catalogue.store_tracks(
        watch.id,
        album_id,
        [
            {'name': song, 'artists': [watch.name], 'duration': 200}
            for song in songs
        ],
    )
    for position, song in enumerate(songs, start=1):
        file = world.root / watch.name / f'{song}.opus'
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(b'audio')
        world.db.releases.record(
            watch.id, album_id, position, song, f'{watch.name}/{song}.opus'
        )
    invalidate_library_paths_cache()
    return album_id


def _switch(world: Any, user_id: int, on: bool = True) -> None:
    world.users.set_preferences(user_id, {'release_radar': on})


def _path(world: Any) -> Path:
    return m3u.m3u_path_for(world.root, RADAR_PLAYLIST_NAME)


def _files(world: Any) -> list[str]:
    return m3u.read_m3u_tracks(_path(world), world.root)


def _listed(user_id: int) -> dict[str, Any] | None:
    return next(
        (
            p
            for p in access.playlists_for_request(_request(user_id))
            if p['name'] == RADAR_PLAYLIST_NAME
        ),
        None,
    )


# ── the playlist ──────────────────────────────────────────────────────


def test_nothing_is_written_until_someone_switches_it_on(world) -> None:
    _out(world, _watch(world, 'Nora'), 'Tides', ['One'])

    assert release_radar.refresh() is False
    assert not _path(world).exists()


def test_an_admins_radar_is_a_playlist_file(world) -> None:
    nora, dan = _watch(world, 'Nora'), _watch(world, 'Dan')
    _out(world, nora, 'Tides', ['One', 'Two', 'Three'], days_ago=9)
    _out(world, dan, 'Lights', ['Lights'], 2)
    _switch(world, ADMIN)

    assert release_radar.refresh() is True

    assert _files(world) == [
        'Dan/Lights.opus',
        'Nora/One.opus',
        'Nora/Two.opus',
    ]
    listed = _listed(ADMIN)
    assert listed['radar'] is True
    assert listed['liked'] is False
    # Nothing new: the file isn't touched, or Navidrome reads it again.
    written = _path(world).stat().st_mtime_ns
    assert release_radar.refresh() is False
    assert _path(world).stat().st_mtime_ns == written


def test_songs_drop_off_and_stay_in_the_library(world) -> None:
    _out(world, _watch(world, 'Nora'), 'Tides', ['One'], days_ago=3)
    _switch(world, ADMIN)
    release_radar.refresh()

    assert release_radar.refresh(TODAY + timedelta(days=25)) is True

    assert not _path(world).exists()
    assert (world.root / 'Nora' / 'One.opus').is_file()


def test_the_next_song_takes_the_place_of_a_deleted_one(world) -> None:
    _out(world, _watch(world, 'Nora'), 'Tides', ['One', 'Two', 'Three'])
    _switch(world, ADMIN)
    (world.root / 'Nora' / 'One.opus').unlink()

    release_radar.refresh()

    assert _files(world) == ['Nora/Two.opus', 'Nora/Three.opus']


def test_a_song_in_another_format_since_is_found_again(
    world, monkeypatch: pytest.MonkeyPatch
) -> None:
    _out(world, _watch(world, 'Nora'), 'Lights', ['Lights'], 3)
    (world.root / 'Nora' / 'Lights.opus').rename(
        world.root / 'Nora' / 'Lights.mp3'
    )
    monkeypatch.setattr(
        release_radar.batches,
        'library_songs',
        lambda: SimpleNamespace(find=lambda song: f'Nora/{song["name"]}.mp3'),
    )
    _switch(world, ADMIN)

    release_radar.refresh()

    assert _files(world) == ['Nora/Lights.mp3']


# ── whose radar ───────────────────────────────────────────────────────


def test_everyone_gets_the_artists_they_watch(world) -> None:
    _out(world, _watch(world, 'Nora'), 'Tides', ['One'])
    _out(world, _watch(world, 'Dan', ANA), 'Lights', ['Lights'])
    _switch(world, ADMIN)
    _switch(world, ANA)

    release_radar.refresh()

    assert _files(world) == ['Nora/One.opus']
    assert _listed(ADMIN)['files'] == ['Nora/One.opus']
    # Ana's is never a file in the shared folder, and it is her own.
    assert _listed(ANA)['files'] == ['Dan/Lights.opus']
    assert _listed(ANA)['mine'] is True


def test_an_admin_without_it_does_not_see_the_others(world) -> None:
    _out(world, _watch(world, 'Nora'), 'Tides', ['One'])
    _switch(world, ADMIN)
    release_radar.refresh()

    assert _listed(OTHER_ADMIN) is None
    assert _listed(ANA) is None


def test_a_watch_from_before_accounts_is_the_admins(world) -> None:
    _out(world, _watch(world, 'Nora', 0), 'Tides', ['One'])
    _switch(world, ADMIN)

    release_radar.refresh()

    assert _files(world) == ['Nora/One.opus']


# ── switching ─────────────────────────────────────────────────────────


def _prefer(user_id: int, **values: Any) -> dict[str, Any]:
    return asyncio.run(
        accounts_routes.set_my_preferences(_request(user_id, values))
    )


def test_the_switch_writes_it_and_takes_it_away(world) -> None:
    _out(world, _watch(world, 'Nora'), 'Tides', ['One'])

    woken: list[bool] = []
    radar.on_change(lambda: woken.append(True))
    try:
        after = _prefer(ADMIN, release_radar=True)
    finally:
        radar.on_change(None)
    assert after['release_radar'] is True
    assert _files(world) == ['Nora/One.opus']
    assert woken == [True]  # the loop reads the play counts

    _prefer(ADMIN, theme='dark')
    assert _path(world).exists()

    _prefer(ADMIN, release_radar=False)
    assert not _path(world).exists()


@pytest.mark.parametrize('user_id', [ADMIN, ANA])
def test_deleting_it_switches_it_off_and_keeps_every_song(
    world, user_id: int
) -> None:
    _out(world, _watch(world, 'Nora', user_id), 'Tides', ['One', 'Two'])
    _switch(world, user_id)
    release_radar.refresh()
    assert _listed(user_id) is not None

    result = asyncio.run(
        playlists_routes.delete_library_playlist_endpoint(
            _request(user_id), RADAR_PLAYLIST_NAME
        )
    )

    assert result['deleted_count'] == 0
    assert _listed(user_id) is None
    assert world.users.preferences(user_id)['release_radar'] is False
    assert sorted(p.name for p in (world.root / 'Nora').iterdir()) == [
        'One.opus',
        'Two.opus',
    ]


def test_no_other_way_deletes_its_songs(world) -> None:
    with pytest.raises(HTTPException) as refused:
        asyncio.run(
            playlists_routes.delete_playlist_by_name(
                _request(ADMIN), RADAR_PLAYLIST_NAME.lower()
            )
        )

    assert refused.value.status_code == 409


@pytest.mark.parametrize(
    ('endpoint', 'body'),
    [
        ('rename_library_playlist_endpoint', {'new_name': 'Mine'}),
        ('set_playlist_visibility_endpoint', {'visibility': 'public'}),
        ('detach_library_playlist_endpoint', {}),
        ('change_hidden_playlist_songs_endpoint', {'hide': ['Nora/One.opus']}),
    ],
)
def test_it_is_not_the_users_to_change(
    world, endpoint: str, body: dict[str, Any]
) -> None:
    _out(world, _watch(world, 'Nora'), 'Tides', ['One'])
    _switch(world, ADMIN)
    release_radar.refresh()

    with pytest.raises(HTTPException) as refused:
        asyncio.run(
            getattr(playlists_routes, endpoint)(
                _request(ADMIN, {'name': RADAR_PLAYLIST_NAME, **body})
            )
        )

    assert refused.value.status_code in {400, 403, 409}
    assert _files(world) == ['Nora/One.opus']


def test_no_other_playlist_takes_the_name() -> None:
    with pytest.raises(ManualPlaylistError):
        _validated_name('downtify release radar')


# ── play counts ───────────────────────────────────────────────────────


def test_play_counts_are_read_once_a_day_and_decide(
    world, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def counts(album_id: str) -> list[tuple[str, int]]:
        asked.append(album_id)
        return [('One', 10), ('Three', 5000)]

    monkeypatch.setattr(providers, 'album_play_counts', counts)
    monkeypatch.setattr(release_radar, 'PLAYS_PAUSE_SECONDS', 0)
    nora = _watch(world, 'Nora')
    album = _out(world, nora, 'Tides', ['One', 'Two', 'Three'])
    _out(world, nora, 'Lights', ['Lights'], 3)
    _out(world, nora, 'Early', ['A', 'B', 'C'], days_ago=40)
    assert release_radar.read_plays() == 0  # nobody wants a radar
    _switch(world, ADMIN)

    assert release_radar.read_plays() == 1
    assert release_radar.read_plays() == 0
    assert asked == [album]  # a single has one song, "Early" is off it

    release_radar.refresh()
    assert _files(world) == [
        'Nora/Three.opus',
        'Nora/One.opus',
        'Nora/Lights.opus',
    ]


def test_no_numbers_keep_the_last_ones(world) -> None:
    nora = _watch(world, 'Nora')
    album = _out(world, nora, 'Tides', ['One'])
    world.db.catalogue.store_plays(nora.id, album, {'one': 10})

    world.db.catalogue.store_plays(nora.id, album, {})

    [row] = world.db.catalogue.all_rows()
    assert json.loads(row['plays']) == {'one': 10}


def test_no_request_is_made_in_library_only_mode(
    world, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(world.state.settings, 'library_only', True)
    monkeypatch.setattr(
        providers, 'album_play_counts', lambda _id: pytest.fail('asked')
    )
    _out(world, _watch(world, 'Nora'), 'Tides', ['One'])
    _switch(world, ADMIN)

    assert release_radar.read_plays() == 0


def test_play_counts_come_from_the_album_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    album = {
        'tracks': [
            {'title': 'One', 'views': '4.5B plays'},
            {'title': 'Two', 'views': None},
            {'title': 'Three', 'views': '24M plays'},
        ]
    }
    monkeypatch.setattr(
        providers, '_ytm', lambda: SimpleNamespace(get_album=lambda _id: album)
    )

    assert providers.album_play_counts('MPREb_1') == [
        ('One', 4_500_000_000),
        ('Three', 24_000_000),
    ]


# ── what a watch keeps for it ─────────────────────────────────────────


def _listing(name: str, source: str = 'youtube') -> dict[str, Any]:
    return {
        'album_id': f'{source}:{name}',
        'name': name,
        'release_type': 'Album',
        'year': str(TODAY.year),
        'source': source,
    }


def _first_listed(world: Any) -> dict[str, bool]:
    return {
        row['album_id']: bool(row['first_listed_at'])
        for row in world.db.catalogue.all_rows()
    }


def test_the_first_listing_is_the_baseline(world) -> None:
    watch = _watch(world, 'Nora')
    old, new = _listing('Old'), _listing('New')

    world.db.catalogue.record(watch.id, [old])
    world.db.catalogue.record(watch.id, [new, old])
    first = world.db.catalogue.all_rows()
    world.db.catalogue.record(watch.id, [new, old])

    assert _first_listed(world) == {'youtube:Old': False, 'youtube:New': True}
    # The day it turned up stays, however often it is listed again.
    assert [r['first_listed_at'] for r in world.db.catalogue.all_rows()] == [
        r['first_listed_at'] for r in first
    ]


def test_a_catalogue_switched_on_later_has_its_own_baseline(world) -> None:
    watch = _watch(world, 'Nora')
    world.db.catalogue.record(watch.id, [_listing('Old')])

    world.db.catalogue.record(
        watch.id, [_listing('Old'), _listing('Older', 'deezer')]
    )

    assert _first_listed(world) == {
        'youtube:Old': False,
        'deezer:Older': False,
    }


def test_an_update_seeds_it_from_what_the_watch_processed(
    tmp_path: Path,
) -> None:
    path = tmp_path / 'monitor.db'
    db = PlaylistMonitorDB(path)
    watch = db.add_playlist('UC1', 'Nora', 'url', 60, KIND_ARTIST)
    names = ('First check', 'Last week', 'Never downloaded')
    db.catalogue.record(watch.id, [_listing(name) for name in names])
    began = NOW - timedelta(days=60)
    last_week = (NOW - timedelta(days=7)).isoformat()
    with sqlite3.connect(path) as conn:
        for column in ('first_listed_at', 'plays', 'plays_read_at'):
            conn.execute(f'ALTER TABLE artist_catalogue DROP COLUMN {column}')
        conn.execute(
            'UPDATE monitored_playlists SET created_at = ?',
            (began.isoformat(),),
        )
        conn.executemany(
            'INSERT INTO seen_albums (playlist_id, album_id, name, seen_at, '
            'skipped) VALUES (?, ?, ?, ?, 0)',
            [
                (
                    watch.id,
                    'youtube:First check',
                    '',
                    (began + timedelta(days=2)).isoformat(),
                ),
                (watch.id, 'youtube:Last week', '', last_week),
            ],
        )

    rows = PlaylistMonitorDB(path).catalogue.all_rows()

    assert {r['name']: r['first_listed_at'] for r in rows} == {
        'First check': '',
        'Last week': last_week,
        'Never downloaded': '',
    }


def test_a_removed_watch_wakes_the_radar(world) -> None:
    watch = _watch(world, 'Nora')
    woken: list[bool] = []
    radar.on_change(lambda: woken.append(True))
    try:
        world.db.delete_playlist(watch.id)
    finally:
        radar.on_change(None)

    assert woken == [True]
