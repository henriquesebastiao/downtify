"""Downloaded playlists in the Library with *Write M3U playlists* off.

The Library lists playlists from their M3U files; with none written the
playlist catalog is the source instead (issue #412). Offline.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from starlette.requests import Request

from downtify.auth.core import Principal
from downtify.auth.users import UserStore
from downtify.library.catalog import LibraryContext
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.playlists.catalog import ManualPlaylistOwners, PlaylistCatalog
from downtify.playlists.shares import PlaylistShares
from downtify.services import access
from downtify.services import batches as batch_jobs
from downtify.services import state as app_state

ADMIN_ID = 1
ANA = 2
BO = 3


def _request(user_id: int, role: str = 'user') -> Request:
    scope: dict[str, Any] = {
        'type': 'http',
        'headers': [],
        'query_string': b'',
        'state': {
            'principal': Principal(
                'device', 'client', '', user_id, f'u{user_id}', role
            )
        },
    }
    raw = json.dumps(None).encode()

    async def receive() -> dict[str, Any]:
        return {'type': 'http.request', 'body': raw, 'more_body': False}

    return Request(scope, receive)


def _m3u_row(name: str, files: list[str], **extra: Any) -> dict[str, Any]:
    return {
        'name': name,
        'files': files,
        'count': len(files),
        'added': 1,
        'cover': '',
        'liked': False,
        'manual': False,
        **extra,
    }


def _song(track_id: str) -> dict[str, Any]:
    return {
        'song_id': track_id,
        'url': f'https://open.spotify.com/track/{track_id}',
    }


@pytest.fixture
def world(tmp_path, monkeypatch):
    db = tmp_path / 'lib.db'
    users = UserStore(db)
    users.create('admin', 'password-1', 'admin')
    users.create('ana', 'password-2')
    users.create('bob', 'password-3')
    root = tmp_path / 'downloads'
    root.mkdir()
    catalog = PlaylistCatalog(db)
    found: list[dict[str, Any]] = []
    monkeypatch.setattr(
        app_state, 'library_context', lambda: LibraryContext(download_dir=root)
    )
    monkeypatch.setattr(
        access, 'list_library_playlists', lambda *a, **k: found
    )
    for module in (
        access,
        batch_jobs,
    ):
        monkeypatch.setattr(
            module, 'peek_cached_path_pairs', lambda _ctx: None
        )
    monkeypatch.setattr(app_state.state, 'auth', SimpleNamespace(users=users))
    monkeypatch.setattr(app_state.state, 'playlist_catalog', catalog)
    monkeypatch.setattr(
        app_state.state, 'manual_playlist_owners', ManualPlaylistOwners(db)
    )
    monkeypatch.setattr(app_state.state, 'playlist_shares', PlaylistShares(db))
    monkeypatch.setattr(app_state.state, 'likes', None)
    monkeypatch.setitem(app_state.state.settings, 'generate_m3u', False)
    invalidate_library_paths_cache()

    def add(playlist: str, files: list[str], owner: int = ANA) -> None:
        catalog.ensure_playlist(playlist, spotify_id='sp', user_id=owner)
        for order, name in reversed(list(enumerate(files))):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
            catalog.upsert_track(
                playlist,
                _song(f'{order:022d}'),
                name,
                path,
                track_order=order,
            )

    yield SimpleNamespace(add=add, found=found, catalog=catalog, root=root)
    invalidate_library_paths_cache()


def _rows(request: Request) -> dict[str, dict[str, Any]]:
    return {p['name']: p for p in access.playlists_for_request(request)}


def test_catalog_lists_a_playlist_downloaded_without_an_m3u(world):
    world.add('Road', ['b/Two.mp3', 'a/One.mp3', 'c/Three.mp3'])

    road = _rows(_request(ANA))['Road']
    assert road['files'] == ['b/Two.mp3', 'a/One.mp3', 'c/Three.mp3']
    assert road['count'] == 3
    assert road['manual'] is False
    # Still private to its owner (and admins).
    assert 'Road' not in _rows(_request(BO))
    assert 'Road' in _rows(_request(ADMIN_ID, 'admin'))
    # The playlist page and its songs open through the same entry.
    entry = access.playlist_entry_for_request('Road', _request(ANA))
    assert entry is not None
    assert entry['files'] == road['files']


def test_catalog_replaces_the_songs_of_an_m3u_written_before(world):
    # Written while M3U files were on, then never updated.
    world.found.append(
        _m3u_row('Road', ['a/One.mp3'], cover='Road.jpg', added=42)
    )
    world.add('Road', ['a/One.mp3', 'b/Two.mp3'])

    rows = [p for p in access.playlists_for_request(_request(ANA))]
    assert [p['name'] for p in rows] == ['Road']
    assert rows[0]['files'] == ['a/One.mp3', 'b/Two.mp3']
    assert rows[0]['count'] == 2
    assert rows[0]['cover'] == 'Road.jpg'
    assert rows[0]['added'] == 42


def test_catalog_matches_the_m3u_named_after_the_sanitized_name(world):
    world.found.append(_m3u_row('ACDC Hits', ['a/One.mp3']))
    world.add('AC/DC Hits', ['a/One.mp3', 'b/Two.mp3'])

    rows = access.playlists_for_request(_request(ADMIN_ID, 'admin'))
    assert [(p['name'], p['count']) for p in rows] == [('ACDC Hits', 2)]


def test_library_playlists_keep_their_own_m3u(world):
    world.found.append(_m3u_row('Mix', ['a/One.mp3'], manual=True))
    world.add('Mix', ['a/One.mp3', 'b/Two.mp3'])

    rows = access.playlists_for_request(_request(ADMIN_ID, 'admin'))
    assert [(p['name'], p['count']) for p in rows] == [('Mix', 1)]


def test_songs_no_longer_on_disk_are_left_out(world, monkeypatch):
    world.add('Road', ['a/One.mp3', 'b/Two.mp3'])
    world.add('Gone', ['c/Three.mp3'])
    for module in (
        access,
        batch_jobs,
    ):
        monkeypatch.setattr(
            module,
            'peek_cached_path_pairs',
            lambda _ctx: [('a/One.mp3', world.root / 'a/One.mp3')],
        )

    rows = _rows(_request(ADMIN_ID, 'admin'))
    assert rows['Road']['files'] == ['a/One.mp3']
    assert 'Gone' not in rows


def test_with_m3u_files_on_the_listing_is_the_m3u_files(world, monkeypatch):
    monkeypatch.setitem(app_state.state.settings, 'generate_m3u', True)
    world.found.append(_m3u_row('Road', ['a/One.mp3']))
    world.add('Road', ['a/One.mp3', 'b/Two.mp3'])
    world.add('Other', ['c/Three.mp3'])

    rows = access.playlists_for_request(_request(ADMIN_ID, 'admin'))
    assert [(p['name'], p['count']) for p in rows] == [('Road', 1)]
