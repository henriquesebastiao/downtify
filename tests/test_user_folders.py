"""A folder of their own for each account (issue #695). Offline.

With ``user_folders`` on, an account's downloads go to
``<music folder>/<its folder>/``; a song someone else has is linked in
rather than downloaded again, and a file in someone's folder is theirs
alone (listing, delete). Off - the default, and every install from before
- nothing changes.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from starlette.requests import Request

from downtify.auth.core import Principal
from downtify.downloads.downloader import Downloader
from downtify.library import name_index as library_name_index
from downtify.library import user_folders
from downtify.library.cache_keys import file_content_key_from_name_and_size
from downtify.library.track_owners import TrackOwners
from downtify.library.usage import duplicates
from downtify.library.user_folders import UserFolders
from downtify.monitor.core import LibraryStores, _for_owner
from downtify.playlists.batches import split_tracks_by_library
from downtify.services import access, ownership
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.services.settings import DEFAULT_SETTINGS

_USERS = {5: 'alice', 7: 'bob'}


def _request(user_id: int, role: str = 'user') -> Request:
    principal = Principal(
        'device', 'client', '', user_id, _USERS.get(user_id, 'x'), role
    )
    return Request({
        'type': 'http',
        'headers': [],
        'state': {'principal': principal},
    })


def _auth() -> MagicMock:
    auth = MagicMock()
    auth.users.get.side_effect = lambda uid: (
        {'id': uid, 'username': _USERS[uid]} if uid in _USERS else None
    )
    return auth


@pytest.fixture
def downloads(monkeypatch, tmp_path) -> Path:
    """A music folder with user folders on, alice (5) and bob (7)."""

    folder = tmp_path / 'downloads'
    folder.mkdir()
    library_name_index.forget_all()
    monkeypatch.setattr(
        app_state.state,
        'downloader',
        Downloader(download_dir=folder, audio_format='mp3'),
    )
    monkeypatch.setattr(
        app_state.state,
        'settings',
        {'user_folders': True, 'per_user_library': True},
    )
    monkeypatch.setattr(
        app_state.state, 'user_folders', UserFolders(tmp_path / 'lib.db')
    )
    monkeypatch.setattr(
        app_state.state, 'track_owners', TrackOwners(tmp_path / 'lib.db')
    )
    monkeypatch.setattr(app_state.state, 'auth', _auth())
    monkeypatch.setattr(app_state.state, 'library_sync', None)
    monkeypatch.setattr(app_state.state, 'library_visibility', None)
    yield folder
    library_name_index.forget_all()


# ── the folders ──────────────────────────────────────────────────────


def test_off_by_default_for_existing_installs():
    assert DEFAULT_SETTINGS['user_folders'] is False
    assert user_folders.enabled({}) is False
    assert user_folders.enabled({'user_folders': True}) is True


def test_a_folder_is_named_after_the_user_and_kept(tmp_path):
    store = UserFolders(tmp_path / 'lib.db')
    music = tmp_path / 'music'
    music.mkdir()

    assert store.assign(5, 'alice', music) == 'alice'
    # Renamed later: the folder stays, so a media server keeps finding it.
    assert store.assign(5, 'alice2', music) == 'alice'
    assert store.folder_of(5) == 'alice'
    assert store.assign(0, 'nobody', music) is None
    assert store.mapping() == {5: 'alice'}


def test_a_name_taken_on_disk_or_by_someone_gets_the_id(tmp_path):
    store = UserFolders(tmp_path / 'lib.db')
    music = tmp_path / 'music'
    (music / 'Queen').mkdir(parents=True)
    (music / 'Queen' / 'Song.mp3').write_bytes(b'x')
    (music / 'empty').mkdir()

    # An artist's folder from before is left alone.
    assert store.assign(3, 'queen', music) == 'queen-3'
    # An empty folder (made by hand for a media server) is taken over.
    assert store.assign(4, 'empty', music) == 'empty'
    # Two accounts never share one.
    store.assign(5, 'alice', music)
    assert store.assign(6, 'ALICE', music) == 'ALICE-6'


def test_owner_of_reads_the_first_folder(tmp_path):
    store = UserFolders(tmp_path / 'lib.db')
    store.assign(5, 'alice', tmp_path)

    assert store.owner_of('alice/Artist/Song.mp3') == 5
    assert store.owner_of('Alice/Song.mp3') == 5
    assert store.owner_of('alice.mp3') is None
    assert store.owner_of('Artist/Song.mp3') is None


def test_relocated_path_drops_the_other_folder():
    assert (
        user_folders.relocated_path('alice/A/S.mp3', 'bob', {'alice'})
        == 'bob/A/S.mp3'
    )
    assert (
        user_folders.relocated_path('A/S.mp3', 'bob', {'alice'})
        == 'bob/A/S.mp3'
    )
    assert (
        user_folders.relocated_path('slskd/u/S.flac', 'bob', set())
        == 'bob/u/S.flac'
    )
    assert (
        user_folders.relocated_path('ext/abc/A/S.mp3', 'bob', set())
        == 'bob/A/S.mp3'
    )


def test_place_file_hard_links_with_its_lyrics_and_cover(tmp_path):
    album = tmp_path / 'Artist' / 'Album'
    album.mkdir(parents=True)
    song = album / 'Song.mp3'
    song.write_bytes(b'audio')
    song.with_suffix('.lrc').write_text('[00:01.00]hi')
    (album / 'cover.jpg').write_bytes(b'jpg')

    placed = user_folders.place_file(
        song, tmp_path, 'bob/Artist/Album/Song.mp3'
    )

    target = tmp_path / 'bob' / 'Artist' / 'Album' / 'Song.mp3'
    assert placed == 'bob/Artist/Album/Song.mp3'
    assert target.read_bytes() == b'audio'
    assert target.stat().st_ino == song.stat().st_ino
    assert target.with_suffix('.lrc').is_file()
    assert (target.parent / 'cover.jpg').is_file()
    # Already there: kept as it is.
    assert (
        user_folders.place_file(song, tmp_path, 'bob/Artist/Album/Song.mp3')
        == placed
    )


# ── the downloader ───────────────────────────────────────────────────


def test_a_song_for_a_folder_lands_in_it(tmp_path):
    dl = Downloader(download_dir=tmp_path, organize_by_artist=True)
    song = {'name': 'Song', 'artists': ['Artist']}

    target_dir, prefix, basename = dl._expected_location(
        user_folders.with_folder(song, 'alice'), None
    )
    assert target_dir == tmp_path / 'alice' / 'Artist'
    assert prefix == 'alice/Artist/'
    assert basename == 'Artist - Song'
    # Without one: as before.
    assert dl._expected_location(song, None)[1] == 'Artist/'


def test_playlist_folders_nest_inside_the_user_folder(tmp_path):
    dl = Downloader(download_dir=tmp_path)
    song = user_folders.with_folder(
        {'name': 'Song', 'artists': ['Artist']}, 'alice'
    )

    _dir, prefix, _base = dl._expected_location(song, 'Road Trip')
    assert prefix == 'alice/Road Trip/'


def test_existing_check_is_scoped_and_links_someone_elses_copy(tmp_path):
    library_name_index.forget_all()
    dl = Downloader(download_dir=tmp_path, overwrite_existing_files=False)
    (tmp_path / 'alice').mkdir()
    theirs = tmp_path / 'alice' / 'Artist - Song.mp3'
    theirs.write_bytes(b'audio')
    song = {'name': 'Song', 'artists': ['Artist']}

    # Alice has it already.
    assert (
        dl.find_existing_download(user_folders.with_folder(song, 'alice'))
        == 'alice/Artist - Song.mp3'
    )
    # Bob gets it linked into his folder, not Alice's file.
    found = dl.find_existing_download(user_folders.with_folder(song, 'bob'))
    assert found == 'bob/Artist - Song.mp3'
    assert (tmp_path / 'bob' / 'Artist - Song.mp3').read_bytes() == b'audio'
    library_name_index.forget_all()


def test_monitor_downloads_go_to_the_watch_owner():
    stores = LibraryStores(user_folder=_USERS.get)
    song = {'name': 'Song'}

    assert _for_owner(song, stores, 5)[user_folders.SONG_KEY] == 'alice'
    assert _for_owner(song, stores, 0) is song
    assert _for_owner(song, LibraryStores(), 5) is song


# ── the service ──────────────────────────────────────────────────────


def test_a_download_shared_by_two_accounts_is_linked_for_the_second(
    downloads,
):
    assert user_folder_service.folder_for(5) == 'alice'
    (downloads / 'alice').mkdir()
    (downloads / 'alice' / 'Artist - Song.mp3').write_bytes(b'audio')
    song = {'name': 'Song', 'artists': ['Artist']}

    mine = download_service._note_download_owner(
        'alice/Artist - Song.mp3', 5, song
    )
    theirs = download_service._note_download_owner(
        'alice/Artist - Song.mp3', 7, song
    )

    assert mine == 'alice/Artist - Song.mp3'
    assert theirs == 'bob/Artist - Song.mp3'
    assert (downloads / 'bob' / 'Artist - Song.mp3').is_file()
    owners = app_state.state.track_owners
    key = file_content_key_from_name_and_size('Artist - Song.mp3', 5)
    assert owners.owners(key) == [5, 7]


def test_without_user_folders_nothing_is_linked(downloads, monkeypatch):
    monkeypatch.setattr(app_state.state, 'settings', {})
    (downloads / 'Artist - Song.mp3').write_bytes(b'audio')

    assert (
        download_service._note_download_owner('Artist - Song.mp3', 7)
        == 'Artist - Song.mp3'
    )
    assert not (downloads / 'bob').exists()
    assert user_folder_service.for_user({'name': 'x'}, 7) == {'name': 'x'}


def test_run_download_saves_into_the_requesters_folder(downloads, monkeypatch):
    seen: list[dict[str, Any]] = []

    def fake_download(song, progress=None, subdir=None):
        seen.append(song)
        folder = downloads / song[user_folders.SONG_KEY]
        folder.mkdir(exist_ok=True)
        (folder / 'Artist - Song.mp3').write_bytes(b'audio')
        return f'{song[user_folders.SONG_KEY]}/Artist - Song.mp3'

    monkeypatch.setattr(app_state.state.downloader, 'download', fake_download)
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)
    monkeypatch.setattr(app_state.state, 'playlist_catalog', None)
    monkeypatch.setattr(app_state.state, 'pending_downloads', None)
    connections = MagicMock()
    connections.broadcast_job = AsyncMock()
    monkeypatch.setattr(app_state.state, 'connections', connections)
    monkeypatch.setattr(
        download_service, '_record_finished_download', AsyncMock()
    )
    song = {'song_id': 'uf-1', 'name': 'Song', 'artists': ['Artist']}

    loop = asyncio.new_event_loop()
    previous = app_state.state.loop
    app_state.state.loop = loop
    try:
        stored = loop.run_until_complete(
            download_service.run_download(dict(song), 'uf-1', user_id=7)
        )
    finally:
        app_state.state.loop = previous
        loop.close()
        app_state.state.download_jobs.clear()

    assert stored == 'bob/Artist - Song.mp3'
    assert seen[0][user_folders.SONG_KEY] == 'bob'


# ── who sees and deletes what ────────────────────────────────────────


def _copies(downloads: Path) -> None:
    app_state.state.user_folders.assign(5, 'alice', downloads)
    app_state.state.user_folders.assign(7, 'bob', downloads)
    for folder in ('alice', 'bob'):
        (downloads / folder).mkdir(exist_ok=True)
        (downloads / folder / 'Song.mp3').write_bytes(b'audio')
    key = file_content_key_from_name_and_size('Song.mp3', 5)
    app_state.state.track_owners.add(key, 5, 'alice/Song.mp3')
    app_state.state.track_owners.add(key, 7, 'bob/Song.mp3')


def test_a_file_in_someones_folder_is_theirs_alone(downloads):
    _copies(downloads)

    assert ownership.ownership_action('alice/Song.mp3', _request(5)) == (
        'delete',
        file_content_key_from_name_and_size('Song.mp3', 5),
    )
    assert ownership.ownership_action('alice/Song.mp3', _request(7))[0] == (
        'foreign'
    )
    assert (
        ownership.ownership_action('alice/Song.mp3', _request(1, 'admin'))[0]
        == 'delete'
    )


def test_their_own_library_lists_only_their_copy(downloads, monkeypatch):
    _copies(downloads)
    monkeypatch.setattr(access, 'playlists_for_request', lambda _r: [])
    own = access.own_entry_test(_request(7))
    assert own is not None

    assert own({'file': 'bob/Song.mp3', 'size': 5})
    assert not own({'file': 'alice/Song.mp3', 'size': 5})


def test_deleting_one_copy_keeps_the_other_owner(downloads, monkeypatch):
    _copies(downloads)
    monkeypatch.setattr(
        ownership,
        'listing_for_request',
        lambda _ctx: [{'file': 'bob/Song.mp3', 'size': 5}],
    )
    key = file_content_key_from_name_and_size('Song.mp3', 5)

    ownership.forget_deleted_file('alice/Song.mp3', key)

    assert app_state.state.track_owners.owners(key) == [7]


def test_copies_in_different_folders_are_not_duplicates():
    rows = [
        {'file': 'alice/Song.mp3', 'size': 5, 'artist': 'A', 'title': 'S'},
        {'file': 'bob/Song.mp3', 'size': 5, 'artist': 'A', 'title': 'S'},
    ]

    assert duplicates(rows, {}, user_folders=['alice', 'bob'])['groups'] == 0
    assert duplicates(rows, {})['groups'] == 1


def test_a_playlist_counts_only_the_copy_in_their_folder(tmp_path):
    library_name_index.forget_all()
    dl = Downloader(download_dir=tmp_path)
    (tmp_path / 'alice').mkdir()
    (tmp_path / 'alice' / 'Artist - Song.mp3').write_bytes(b'audio')
    index = MagicMock()
    index.lookup.return_value = 'alice/Artist - Song.mp3'
    track = {
        'song_id': '4uLU6hMCjMI75M1A2tKUQC',
        'name': 'Song',
        'artists': ['Artist'],
    }

    def split(folder):
        return split_tracks_by_library(
            [track], downloader=dl, track_index=index, folder=folder
        )

    assert split('alice')[0] == 1
    # Bob doesn't have it yet, though the index knows Alice's copy.
    assert split('bob')[0] == 0
    # Without folders: as before, the library's copy counts.
    assert split(None)[0] == 1
    library_name_index.forget_all()
