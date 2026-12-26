"""A watch puts back songs its playlist lacks (issue #854).

A check records a song before it writes the playlist, and wrote the
playlist only when it had downloaded or linked something. A song recorded
by a check that was cut short, or taken out while its file was away, then
stayed out of the playlist although the watch, the track index and the
playlist's page all counted it as there. Real stores and files, offline.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Optional

import pytest

from downtify.downloads.downloader import Downloader
from downtify.library.paths import extra_dir_id
from downtify.library.track_index import TrackIndex
from downtify.monitor import core as monitor
from downtify.monitor.core import LibraryStores, PlaylistMonitorDB
from downtify.playlists.catalog import PlaylistCatalog
from downtify.playlists.hidden import PlaylistHiddenSongs

NAME = 'Road Trip'
PLAYLIST_ID = '37i9dQZF1DXcBWIGoYBM5M'
ALPHA, BETA, GAMMA = (
    {'song_id': song_id, 'name': name, 'artists': ['Artist']}
    for song_id, name in (
        ('4uLU6hMCjMI75M1A2tKUQC', 'Alpha'),
        ('7ouMYWpwJ422jRcDASZB7P', 'Beta'),
        ('1301WleyT98MSxVHPZCA6M', 'Gamma'),
    )
)


class _Downloader(Downloader):
    """The real one, except that a download only writes a small file."""

    def download(self, song, progress_cb=None, subdir=None):
        name = f'{subdir}/{song["name"]}.mp3'
        path = Path(self.download_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(song['name'].encode())
        return name


class _World:
    def __init__(self, tmp_path: Path, monkeypatch) -> None:
        self.root = tmp_path / 'downloads'
        self.root.mkdir()
        self.music = tmp_path / 'music'
        self.music.mkdir()
        self.monkeypatch = monkeypatch
        self.db = PlaylistMonitorDB(tmp_path / 'monitor.db')
        self.db.add_playlist(
            PLAYLIST_ID,
            NAME,
            f'https://open.spotify.com/playlist/{PLAYLIST_ID}',
        )
        library = tmp_path / 'library.db'
        self.index = TrackIndex(library)
        self.catalog = PlaylistCatalog(library)
        self.hidden = PlaylistHiddenSongs(library)
        self.downloader = _Downloader(
            download_dir=self.root, audio_format='mp3'
        )
        self.settings: dict[str, Any] = {
            'generate_m3u': True,
            'external_library': {'folders': [str(self.music)]},
        }
        self.synced: list[list[str]] = []
        monkeypatch.setattr(
            monitor,
            'sync_playlist_to_navidrome',
            lambda _name, songs, _settings, **_kw: self.synced.append([
                song['name'] for song in songs
            ]),
        )
        monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda _id: {})

    @property
    def watch(self) -> monitor.MonitoredPlaylist:
        found = self.db.get_by_spotify_id(PLAYLIST_ID)
        assert found is not None
        return found

    @property
    def m3u(self) -> Path:
        return self.root / NAME / f'{NAME}.m3u'

    def check(self, *songs: dict[str, Any]) -> int:
        """One check of the watch, its playlist holding *songs*."""

        self.monkeypatch.setattr(
            monitor,
            'fetch_playlist_named',
            lambda *_args: (NAME, [dict(song) for song in songs]),
        )

        async def _run() -> int:
            async def _broadcast(_message):
                return None

            return await monitor.check_playlist(
                self.watch,
                self.db,
                self.downloader,
                _broadcast,
                asyncio.get_running_loop(),
                self.settings,
                LibraryStores(
                    track_index=self.index,
                    playlist_catalog=self.catalog,
                    playlist_hidden=self.hidden,
                ),
            )

        return asyncio.run(_run())

    def record(
        self, song: dict[str, Any], filename: Optional[str] = None
    ) -> str:
        """*song* as a check that was cut short leaves it: its file is
        there and recorded, the playlist wasn't written."""

        name = filename or f'{song["name"]}.mp3'
        if filename is None:
            (self.root / name).write_bytes(song['name'].encode())
        self.db.mark_track_downloaded(self.watch.id, song['song_id'], name)
        self.index.register(song['song_id'], name)
        return name

    def listed(self) -> list[str]:
        if not self.m3u.exists():
            return []
        return [
            line
            for line in self.m3u.read_text(encoding='utf-8').splitlines()
            if not line.startswith('#')
        ]

    def cataloged(self) -> list[str]:
        return [row['filename'] for row in self.catalog.list_tracks(NAME)]


@pytest.fixture
def world(tmp_path, monkeypatch) -> _World:
    return _World(tmp_path, monkeypatch)


def test_a_recorded_song_missing_from_the_playlist_is_put_back(world):
    world.check(ALPHA, GAMMA)
    world.record(BETA)

    assert world.check(ALPHA, BETA, GAMMA) == 0

    # In the playlist's order, without downloading anything.
    assert world.listed() == ['Alpha.mp3', '../Beta.mp3', 'Gamma.mp3']
    assert world.cataloged() == [
        f'{NAME}/Alpha.mp3',
        'Beta.mp3',
        f'{NAME}/Gamma.mp3',
    ]


def test_a_song_in_the_file_but_not_in_the_catalog_is_put_back(world):
    """A rewrite after a download elsewhere takes the songs from the
    catalog, so one it lacks would drop out of the M3U again."""

    world.check(ALPHA, BETA)
    world.catalog.remove_track(NAME, BETA['song_id'])

    world.check(ALPHA, BETA)

    assert world.cataloged() == [f'{NAME}/Alpha.mp3', f'{NAME}/Beta.mp3']


def test_navidrome_gets_the_song_too(world):
    world.settings['navidrome'] = {
        'enabled': True,
        'url': 'http://nd',
        'username': 'u',
        'password': 'p',
    }
    world.check(ALPHA)
    world.record(BETA)

    world.check(ALPHA, BETA)

    assert world.synced == [['Alpha'], ['Alpha', 'Beta']]


def test_without_m3u_files_the_catalog_gets_the_song(world):
    world.settings['generate_m3u'] = False
    world.check(ALPHA)
    world.record(BETA)

    world.check(ALPHA, BETA)

    assert world.cataloged() == [f'{NAME}/Alpha.mp3', 'Beta.mp3']
    assert not world.m3u.exists()


def test_a_first_check_that_was_cut_short_is_made_up_for(world):
    """No playlist was written yet, but songs are recorded."""

    world.record(ALPHA)
    assert world.watch.last_checked is None

    world.check(ALPHA)

    assert world.listed() == ['../Alpha.mp3']


def _untouched(world: _World, *songs: dict[str, Any]) -> bool:
    """Whether another check leaves the M3U and Navidrome alone (a
    rewrite replaces the file, so it gets another inode)."""

    before, synced = world.m3u.stat().st_ino, len(world.synced)
    keep = world.m3u.with_suffix('.keep')
    keep.hardlink_to(world.m3u)  # so its inode isn't handed out again
    world.check(*songs)
    return world.m3u.stat().st_ino == before and len(world.synced) == synced


def test_a_complete_playlist_is_not_written_again(world):
    world.settings['navidrome'] = {
        'enabled': True,
        'url': 'http://nd',
        'username': 'u',
        'password': 'p',
    }
    kept = world.music / 'Beta.mp3'
    kept.write_bytes(b'Beta')
    world.record(BETA, f'ext/{extra_dir_id(world.music)}/Beta.mp3')
    # Not a Spotify id: such a song never has a place in the catalog.
    video = {'song_id': 'dQw4w9WgXcQ', 'name': 'Video', 'artists': ['A']}
    songs = (ALPHA, BETA, video)
    world.check(*songs)
    assert world.listed() == [
        'Alpha.mp3',
        '../../music/Beta.mp3',
        'Video.mp3',
    ]

    assert _untouched(world, *songs)


def test_a_song_whose_file_is_away_changes_nothing(world):
    world.check(ALPHA)
    (world.root / world.record(BETA)).unlink()

    assert _untouched(world, ALPHA, BETA)
    assert world.listed() == ['Alpha.mp3']


def test_a_hidden_song_is_not_put_back(world):
    world.check(ALPHA)
    world.record(BETA)
    world.hidden.hide(NAME, track_id=BETA['song_id'])

    assert _untouched(world, ALPHA, BETA)
    assert world.listed() == ['Alpha.mp3']


@pytest.mark.parametrize('generate_m3u', [True, False])
def test_a_deleted_playlist_stays_deleted(world, generate_m3u):
    """With the trash on, deleting a playlist keeps its songs and its
    watch: the watch must not bring it back while nothing is new."""

    world.settings['generate_m3u'] = generate_m3u
    world.check(ALPHA)
    world.m3u.unlink(missing_ok=True)
    world.catalog.delete_playlist(NAME)

    world.check(ALPHA)

    assert not world.m3u.exists()
    assert world.cataloged() == []
