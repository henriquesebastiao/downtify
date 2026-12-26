"""A playlist keeps its songs from the Existing music folders (#854).

A watch links such a song by its ``ext/<folder>/…`` path (issue #560).
Everything else that looks at a playlist has to look in those folders
too: rewriting it after another download, counting what it lacks,
queuing it again, starting up, the diagnostics. Otherwise the song drops
out of the playlist, and the track index forgets where it is. Real
stores and files, offline.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from downtify.downloads.downloader import Downloader
from downtify.integrations import navidrome
from downtify.library import reconcile, user_folders
from downtify.library.catalog import library_context_from_state
from downtify.library.delete import (
    TagMismatchDeleteContext,
    delete_if_spotify_tag_mismatch,
)
from downtify.library.paths import extra_dir_id
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.library.reconcile import refresh_playlists_after_moves
from downtify.library.track_index import TrackIndex, resolve_existing_download
from downtify.monitor.core import PlaylistMonitorDB
from downtify.playlists import m3u
from downtify.playlists.batches import split_tracks_by_library
from downtify.playlists.catalog import PlaylistCatalog
from downtify.playlists.diagnostics import (
    PlaylistDiagnosticsContext,
    build_playlist_diagnostics,
)
from downtify.playlists.spotify_cache import PlaylistSpotifyCache
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.web.routes import playlists as playlists_routes

NAME = 'Ingest Mix'
PLAYLIST_ID = '37i9dQZF1DXcBWIGoYBM5M'
FRESH = {
    'song_id': '4uLU6hMCjMI75M1A2tKUQC',
    'name': 'Fresh Song',
    'artists': ['New Artist'],
}
KEPT = {
    'song_id': '7ouMYWpwJ422jRcDASZB7P',
    'name': 'Kept Song',
    'artists': ['Old Artist'],
}
FRESH_FILE = f'{NAME}/New Artist - Fresh Song.mp3'


class _World:
    """A playlist of two songs: one in the downloads folder, one linked
    from an Existing music folder."""

    def __init__(self, tmp_path: Path, monkeypatch) -> None:
        self.root = tmp_path / 'downloads'
        self.music = tmp_path / 'music'
        fresh = self.root / FRESH_FILE
        self.kept = self.music / 'Old Artist' / 'Kept Song.mp3'
        for path in (fresh, self.kept):
            path.parent.mkdir(parents=True)
            path.write_bytes(path.name.encode())
        self.kept_file = (
            f'ext/{extra_dir_id(self.music)}/Old Artist/Kept Song.mp3'
        )
        library = tmp_path / 'library.db'
        self.index = TrackIndex(library)
        self.index.register_song(FRESH, FRESH_FILE, full_path=fresh)
        self.index.register_song(KEPT, self.kept_file, full_path=self.kept)
        self.catalog = PlaylistCatalog(library)
        self.catalog.replace_playlist_tracks(
            NAME,
            [
                (FRESH, FRESH_FILE, fresh),
                (KEPT, self.kept_file, self.kept),
            ],
            spotify_id=PLAYLIST_ID,
        )
        self.cache = PlaylistSpotifyCache(library)
        self.cache.store(PLAYLIST_ID, NAME, [FRESH, KEPT])
        self.db = PlaylistMonitorDB(tmp_path / 'monitor.db')
        watch = self.db.add_playlist(
            PLAYLIST_ID,
            NAME,
            f'https://open.spotify.com/playlist/{PLAYLIST_ID}',
        )
        for song, name in ((FRESH, FRESH_FILE), (KEPT, self.kept_file)):
            self.db.mark_track_downloaded(watch.id, song['song_id'], name)
        self.settings: dict[str, Any] = {
            'generate_m3u': True,
            'overwrite_existing_files': False,
            'external_library': {'folders': [str(self.music)]},
        }
        self.downloader = Downloader(
            download_dir=self.root,
            audio_format='mp3',
            overwrite_existing_files=False,
        )
        for name, value in {
            'downloader': self.downloader,
            'settings': self.settings,
            'track_index': self.index,
            'playlist_catalog': self.catalog,
            'playlist_spotify_cache': self.cache,
            'monitor_db': self.db,
            'playlist_batch_store': None,
            'playlist_hidden': None,
            'track_owners': None,
            'download_jobs': {},
        }.items():
            monkeypatch.setattr(app_state.state, name, value)
        invalidate_library_paths_cache()

    @property
    def folders(self) -> tuple[Path, ...]:
        return (self.music,)

    def listed(self) -> list[str]:
        path = m3u.find_m3u_for_name(self.root, NAME)
        if path is None:
            return []
        return m3u.read_m3u_tracks(path, self.root, None, self.folders)

    def refresh(self) -> None:
        """What every finished download does to the playlists it is in."""

        refresh_playlists_after_moves(
            {NAME},
            settings=self.settings,
            downloader=self.downloader,
            playlist_catalog=self.catalog,
            track_index=self.index,
            monitor_db=self.db,
            playlist_spotify_cache=self.cache,
        )

    def split(self, **kwargs: Any) -> tuple[int, list[str]]:
        have, missing = split_tracks_by_library(
            [FRESH, KEPT],
            downloader=self.downloader,
            track_index=self.index,
            subdir=NAME,
            extra_dirs=self.folders,
            **kwargs,
        )
        return have, [song['name'] for song in missing]


@pytest.fixture
def world(tmp_path, monkeypatch):
    yield _World(tmp_path, monkeypatch)
    invalidate_library_paths_cache()


# ── Rewriting the playlist ──────────────────────────────────────────────


def test_a_refresh_keeps_the_song(world):
    world.refresh()

    assert world.listed() == [FRESH_FILE, world.kept_file]


def test_a_refresh_never_deletes_it_over_its_tags(world, monkeypatch):
    """A downloaded file whose tags name another song is the wrong
    upload and goes. A file in a music folder is the user's own."""

    monkeypatch.setattr(
        navidrome,
        'read_audio_metadata',
        lambda path: (
            {'title': 'Something Else', 'artists': ['Nobody']}
            if Path(path) == world.kept.resolve()
            else {}
        ),
    )

    world.refresh()

    assert world.kept.is_file()
    assert world.listed() == [FRESH_FILE, world.kept_file]
    assert world.index.lookup(KEPT['song_id']) == world.kept_file


def test_a_refresh_sends_its_tags_to_navidrome(world, monkeypatch):
    world.settings['navidrome'] = {
        'enabled': True,
        'url': 'http://nd',
        'username': 'u',
        'password': 'p',
    }
    monkeypatch.setattr(
        navidrome,
        'read_audio_metadata',
        lambda path: {'title': f'{Path(path).stem} (Live)'},
    )
    sent: list[Any] = []
    monkeypatch.setattr(
        reconcile,
        'sync_playlist_to_navidrome',
        lambda _name, songs, *_args, **_kw: sent.extend(songs),
    )

    world.refresh()

    assert sent[-1]['filename'] == world.kept_file
    assert sent[-1]['name'] == 'Kept Song (Live)'


def test_a_tag_mismatch_never_deletes_from_a_music_folder(world):
    context = TagMismatchDeleteContext(
        ctx=library_context_from_state(world.root, world.settings)
    )
    song = {
        'spotify_name': 'Kept Song',
        'spotify_artists': ['Old Artist'],
        'name': 'Something Else',
        'artists': ['Nobody'],
        'filename': world.kept_file,
        'library_from_tags': True,
    }

    assert not delete_if_spotify_tag_mismatch(song, context)
    assert world.kept.is_file()


def test_a_running_batch_writes_the_song(world):
    asyncio.run(
        batch_jobs._write_batch_m3u(
            [FRESH, KEPT], {0: FRESH_FILE, 1: world.kept_file}, NAME, NAME
        )
    )

    assert world.listed() == [FRESH_FILE, world.kept_file]


def test_a_finished_batch_catalogs_the_song(world):
    world.catalog.remove_track(NAME, KEPT['song_id'])

    asyncio.run(
        batch_jobs._finish_playlist_batch(
            [KEPT],
            {0: world.kept_file},
            batch_id=None,
            playlist_name=NAME,
            spotify_playlist_id=None,
            spotify_track_count=0,
            generate_m3u=True,
        )
    )

    assert world.kept_file in world.listed()


def test_hiding_another_song_keeps_its_tags_for_navidrome(world, monkeypatch):
    """The Navidrome playlist is matched by title and artist, read from
    the file."""

    world.refresh()
    monkeypatch.setattr(
        navidrome,
        'read_audio_metadata',
        lambda path: {'title': Path(path).stem, 'artists': ['A']},
    )
    sent: list[Any] = []
    monkeypatch.setattr(
        playlists_routes,
        'sync_playlist_to_navidrome',
        lambda _name, songs, *_args, **_kw: sent.extend(songs),
    )

    playlists_routes._sync_navidrome_playlist(NAME)

    assert [song.get('name') for song in sent] == [
        'New Artist - Fresh Song',
        'Kept Song',
    ]


# ── Counting what it lacks ──────────────────────────────────────────────


def test_the_playlist_page_counts_the_song(world):
    report = batch_jobs.report_for_spotify_playlist(
        PLAYLIST_ID, mode='spotify'
    )

    assert report is not None
    assert report['missing_tracks'] == []
    assert (report['downloaded_count'], report['status']) == (2, 'complete')
    assert world.index.lookup(KEPT['song_id']) == world.kept_file


def test_the_playlist_list_counts_the_song(world):
    """The short report, before the library listing is in memory."""

    report = batch_jobs.report_for_spotify_playlist(PLAYLIST_ID)

    assert report is not None
    assert (report['downloaded_count'], report['status']) == (2, 'complete')


def test_a_song_only_the_catalog_knows_counts(world):
    world.index.forget(KEPT['song_id'])

    assert world.split(
        catalog_filenames={KEPT['song_id']: world.kept_file}
    ) == (2, [])


def test_nothing_of_it_is_downloaded_as_missing(world):
    _name, _url, missing = batch_jobs.missing_tracks_for_playlist(PLAYLIST_ID)

    assert missing == []


def test_a_song_in_a_music_folder_needs_no_owner(world):
    """Nobody owns those files, and asking for one can't change that: it
    isn't missing for a user. A download nobody listed owns still is."""

    assert world.split(owned_keys=set()) == (1, ['Fresh Song'])


def test_an_accounts_own_folder_still_lacks_the_song(world):
    """Each account with its own folder gets its own copy (issue #695)."""

    assert world.split(folder='alice') == (0, ['Fresh Song', 'Kept Song'])


def test_the_diagnostics_find_the_song(world):
    result = build_playlist_diagnostics(
        NAME,
        [FRESH_FILE, world.kept_file],
        PlaylistDiagnosticsContext(
            catalog=world.catalog,
            spotify_cache=world.cache,
            track_index=world.index,
            navidrome_index=None,
            monitor_db=world.db,
            hidden=None,
            settings=world.settings,
            download_dir=world.root,
            slskd_dir=None,
            extra_dirs=world.folders,
            is_admin=True,
            user_id=0,
            navidrome_client=None,
        ),
    )

    counts = {item['key']: item['count'] for item in result['items']}
    assert (counts['physical_files'], counts['missing_files']) == (2, 0)


def test_the_diagnostics_route_knows_the_folders(world, monkeypatch):
    seen: list[PlaylistDiagnosticsContext] = []
    monkeypatch.setattr(
        playlists_routes,
        'build_playlist_diagnostics',
        lambda _name, _files, context: seen.append(context) or {},
    )
    monkeypatch.setattr(
        playlists_routes.deps, 'request_is_admin', lambda _request: True
    )
    monkeypatch.setattr(
        playlists_routes.deps, 'request_user_id', lambda _request: 0
    )

    playlists_routes._playlist_diagnostics(NAME, [], None)

    assert seen[0].extra_dirs == world.folders


# ── Finding it again ────────────────────────────────────────────────────


def test_an_existing_song_is_found_in_a_music_folder(world):
    hit = resolve_existing_download(
        world.downloader,
        KEPT,
        track_index=world.index,
        extra_dirs=world.folders,
    )

    assert hit is not None
    assert hit[0] == world.kept_file


def test_the_index_forgets_only_what_was_looked_for(world):
    """A caller that doesn't know the music folders can't tell whether a
    song in one is gone."""

    def look(**kwargs: Any) -> Any:
        return resolve_existing_download(
            world.downloader, KEPT, track_index=world.index, **kwargs
        )

    assert look() is None
    assert world.index.lookup(KEPT['song_id']) == world.kept_file

    world.kept.unlink()
    assert look(extra_dirs=world.folders) is None
    assert world.index.lookup(KEPT['song_id']) is None


def _queue(world: _World, song: dict[str, Any], monkeypatch) -> Any:
    """What the queue does before it downloads *song*."""

    async def _quiet(*_args, **_kwargs) -> None:
        return None

    monkeypatch.setattr(
        app_state.state.connections, 'broadcast_job', _quiet, raising=False
    )
    monkeypatch.setattr(
        download_service, 'record_download_outcome', lambda *_args: None
    )
    return asyncio.run(download_service._finish_with_existing(song, {}, NAME))


def test_the_queue_links_the_song_instead_of_downloading_it(
    world, monkeypatch
):
    assert _queue(world, dict(KEPT), monkeypatch) == world.kept_file


def test_the_queue_still_downloads_it_into_an_accounts_own_folder(
    world, monkeypatch
):
    song = user_folders.with_folder(dict(KEPT), 'alice')

    assert _queue(world, song, monkeypatch) is None
    assert world.index.lookup(KEPT['song_id']) == world.kept_file


@pytest.mark.parametrize('known_to', ['index', 'catalog'])
def test_a_rebuild_links_the_song(world, known_to):
    """By what the index or the playlist's own rows say, without
    searching the whole library for the same song."""

    if known_to == 'index':
        world.catalog.remove_track(NAME, KEPT['song_id'])
    else:
        world.index.forget(KEPT['song_id'])

    linked = batch_jobs.rebuild_playlist_catalog_from_library(
        NAME, PLAYLIST_ID, same_songs=False
    )

    assert linked == len([FRESH, KEPT])
    assert [row['filename'] for row in world.catalog.list_tracks(NAME)] == [
        FRESH_FILE,
        world.kept_file,
    ]


def test_a_start_puts_the_song_back_in_the_catalog(world):
    world.catalog.remove_track(NAME, KEPT['song_id'])

    world.catalog.backfill_from_monitor_db(
        world.db.db, download_dir=world.root, extra_dirs=world.folders
    )

    assert [row['filename'] for row in world.catalog.list_tracks(NAME)] == [
        FRESH_FILE,
        world.kept_file,
    ]
