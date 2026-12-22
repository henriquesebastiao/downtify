"""One Soulseek search for a watched artist's whole release
(``downtify/sources/slskd_album.py``)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from downtify.monitor import core as monitor
from downtify.sources import slskd, slskd_album
from downtify.sources.quality_ladder import DEFAULT_LADDER
from tests.test_artist_watch_duplicates import (
    CHANNEL_ID,
    _album,
    _FakeDownloader,
    _patch,
    _track,
)

TITLES = ['Airbag', 'Karma Police', 'Lucky', 'No Surprises']
SONGS = [
    {
        'song_id': f's{i}',
        'name': title,
        'artists': ['Radiohead'],
        'album_name': 'OK Computer (Deluxe)',
        'duration': 200 + i,
    }
    for i, title in enumerate(TITLES)
]
SETTINGS = {
    'enabled': True,
    'base_url': 'https://slskd.example',
    'api_key': 'key',
    'ladder': DEFAULT_LADDER,
    'search_limit': 0,
}


def _peer(name, titles, *, kbps=320, speed=1, folder='OK Computer', **extra):
    """A peer sharing *titles*; ``{title: subfolder}`` puts them in discs."""

    subs = titles if isinstance(titles, dict) else dict.fromkeys(titles, '')
    return {
        'username': name,
        'hasFreeUploadSlot': True,
        'uploadSpeed': speed,
        'fileCount': len(subs),
        'files': [
            {
                'filename': '\\'.join(
                    p
                    for p in (
                        'Music',
                        'Radiohead',
                        folder,
                        sub,
                        f'{title}.mp3',
                    )
                    if p
                ),
                'size': 1,
                'length': 200 + TITLES.index(title),
                'bitRate': kbps,
            }
            for title, sub in subs.items()
        ],
        **extra,
    }


def _users(rows: dict[str, list[dict[str, Any]]]) -> dict[str, list[str]]:
    return {k: [row['username'] for row in v] for k, v in rows.items()}


# -- the folder ---------------------------------------------------------


def test_the_folder_with_most_of_the_album_goes_first_for_every_song():
    rows = slskd_album.choose(
        SONGS,
        [_peer('two', TITLES[:2], speed=9), _peer('all', TITLES)],
        SETTINGS,
    )
    assert _users(rows) == {
        's0': ['all', 'two'],
        's1': ['all', 'two'],
        's2': ['all'],
        's3': ['all'],
    }
    assert rows['s0'][0]['album_folder'] is True
    assert 'album_folder' not in rows['s0'][1]


def test_equally_complete_folders_go_by_quality_then_speed():
    rows = slskd_album.choose(
        SONGS,
        [
            _peer('mid', TITLES, kbps=256, speed=99),
            _peer('slow', TITLES, speed=1),
            _peer('fast', TITLES, speed=50),
        ],
        SETTINGS,
    )
    assert {users[0] for users in _users(rows).values()} == {'fast'}


def test_songs_the_folder_lacks_get_the_files_others_have():
    rows = slskd_album.choose(
        SONGS,
        [_peer('most', TITLES[:3]), _peer('last', TITLES[3:])],
        SETTINGS,
    )
    assert _users(rows)['s3'] == ['last']


def test_the_discs_of_an_album_are_one_folder():
    discs = {t: f'CD {1 + i // 2}' for i, t in enumerate(TITLES)}
    rows = slskd_album.choose(SONGS, [_peer('discs', discs)], SETTINGS)
    assert len(rows) == 4


@pytest.mark.parametrize(
    'peers',
    [
        [],
        # One song of four.
        [_peer('one', TITLES[:1])],
        # Below the normal bands.
        [_peer('poor', TITLES, kbps=128)],
        # A live album of the same songs.
        [_peer('live', TITLES, folder='OK Computer (Live)')],
    ],
)
def test_no_folder_good_enough_means_song_by_song(peers):
    assert slskd_album.choose(SONGS, peers, SETTINGS) == {}


# -- the search ---------------------------------------------------------


class _Client:
    """slskd with *answers* per query."""

    base_url = 'https://slskd.example'
    online = True

    def __init__(self, answers: dict[str, list]) -> None:
        self.answers = answers
        self.searches: list[str] = []
        self.deleted = 0

    @staticmethod
    def configured() -> bool:
        return True

    @staticmethod
    def can_connect() -> bool:
        return True

    @staticmethod
    def server_state() -> None:
        return None

    def logged_in(self) -> bool:
        return self.online

    def start_search(self, query: str, **kwargs: Any) -> str:
        self.searches.append(query)
        return query

    @staticmethod
    def wait_search_complete(*args: Any, **kwargs: Any) -> bool:
        return True

    def search_responses(self, search_id: str) -> list:
        return self.answers.get(search_id, [])

    def delete_search(self, search_id: str) -> None:
        self.deleted += 1

    @staticmethod
    def remote_download_directories() -> list[str]:
        return []


@pytest.fixture
def client(monkeypatch):
    fake = _Client({'Radiohead OK Computer': [_peer('all', TITLES)]})
    monkeypatch.setattr(slskd, 'SlskdClient', lambda settings: fake)
    monkeypatch.setattr(slskd, '_SLSKD_SEM', None)
    return fake


def test_the_album_is_searched_without_its_extras_when_needed(client):
    rows = slskd_album.find_rows(SONGS, SETTINGS)
    assert client.searches == [
        'Radiohead OK Computer Deluxe',
        'Radiohead OK Computer',
    ]
    assert client.deleted == 2
    assert set(rows) == {'s0', 's1', 's2', 's3'}


def test_nothing_is_searched_for_a_few_songs_or_offline(client):
    assert slskd_album.find_rows(SONGS[:2], SETTINGS) == {}
    client.online = False
    assert slskd_album.find_rows(SONGS, SETTINGS) == {}
    assert client.searches == []


# -- the download -------------------------------------------------------


def _download(monkeypatch, tmp_path, client, arrives):
    """Download the first song with its album's files; the users asked."""

    asked: list[str] = []
    rows = slskd_album.choose(
        SONGS,
        [
            _peer('all', TITLES),
            *(_peer(f'other{i}', TITLES[:1]) for i in range(4)),
        ],
        SETTINGS,
    )

    def enqueue(row):
        asked.append(row['username'])
        return True

    def wait(client_, song, username, filename, *args, **kwargs):
        if username not in arrives:
            return None
        path = tmp_path / f'{username}.mp3'
        path.write_bytes(b'audio')
        return path

    client.enqueue_download = enqueue
    monkeypatch.setattr(slskd, '_wait_for_slskd_file', wait)
    monkeypatch.setattr(slskd, '_give_up_on', lambda *a: None)
    monkeypatch.setattr(
        slskd, '_resolve_downloaded_file', lambda *a, **k: None
    )
    monkeypatch.setattr(slskd, '_search_roots', lambda *a: [tmp_path])
    monkeypatch.setattr(
        slskd, 'verify_downloaded_file_matches_spotify', lambda *a, **k: True
    )
    found = slskd.download_from_slskd(
        {**SONGS[0], slskd_album.ROWS_KEY: rows['s0']},
        {**SETTINGS, 'output_dir': str(tmp_path), 'source_dir': str(tmp_path)},
    )
    return found, asked


def test_a_song_comes_from_the_albums_folder_without_a_search(
    monkeypatch, tmp_path, client
):
    found, asked = _download(monkeypatch, tmp_path, client, {'all'})
    assert found == tmp_path / 'all.mp3'
    assert asked == ['all']
    assert client.searches == []


def test_a_song_whose_files_do_not_arrive_is_searched_for(
    monkeypatch, tmp_path, client
):
    client.answers = {'Radiohead Airbag': [_peer('single', TITLES[:1])]}
    found, asked = _download(monkeypatch, tmp_path, client, {'single'})
    assert found == tmp_path / 'single.mp3'
    assert asked[0] == 'all'
    assert len(asked[: asked.index('single')]) >= 2
    assert client.searches[0] == 'Radiohead Airbag'


# -- the watch ----------------------------------------------------------


class _Downloader(_FakeDownloader):
    audio_providers = ['slskd', 'youtube-music']
    slskd_settings = {'enabled': True}

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.rows: dict[str, Any] = {}

    def download(self, song, progress_cb=None, subdir=None):
        self.rows[song['song_id']] = song.get(slskd_album.ROWS_KEY)
        return super().download(song, progress_cb, subdir)


def _check(monkeypatch, tmp_path, downloader, *, find, songs=4):
    asked: list[list[str]] = []

    def find_rows(missing, settings):
        asked.append([s['song_id'] for s in missing])
        return find(missing)

    monkeypatch.setattr(slskd_album, 'find_rows', find_rows)
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(
        CHANNEL_ID, 'Drake', 'url', 60, monitor.KIND_ARTIST
    )
    album = _album('MPREb_1', 'Album')
    tracks = [
        _track(f's{i}', f'Song {i}', 'Album', i + 1, duration=200)
        for i in range(songs)
    ]
    _patch(monkeypatch, [album], {'MPREb_1': tracks})

    async def scenario():
        async def broadcast(_message):
            return None

        return await monitor.check_artist(
            watch,
            db,
            downloader,
            broadcast,
            asyncio.get_running_loop(),
            settings={},
            library=monitor.LibraryStores(listing=list),
        )

    return asyncio.run(scenario()), asked


def test_an_artist_watch_searches_once_per_release(monkeypatch, tmp_path):
    downloader = _Downloader(tmp_path)
    downloaded, asked = _check(
        monkeypatch,
        tmp_path,
        downloader,
        find=lambda songs: {'s1': [{'username': 'all'}]},
    )
    assert downloaded == 4
    assert asked == [['s0', 's1', 's2', 's3']]
    assert downloader.rows['s1'] == [{'username': 'all'}]
    assert not downloader.rows['s0']


def test_songs_the_library_has_are_not_searched_for(monkeypatch, tmp_path):
    class Library:
        @staticmethod
        def find(song):
            return song['song_id'] in {'s0', 's1'} and 'elsewhere.mp3'

        @staticmethod
        def add(filename, song):
            pass

    monkeypatch.setattr(monitor, '_library_songs', lambda library: Library())
    for songs, asked in ((4, []), (5, [['s2', 's3', 's4']])):
        folder = tmp_path / str(songs)
        folder.mkdir()
        found = _check(
            monkeypatch,
            folder,
            _Downloader(folder),
            find=lambda missing: {},
            songs=songs,
        )
        assert found[1] == asked


def test_a_failing_album_search_stops_no_download(monkeypatch, tmp_path):
    def fail(songs):
        raise RuntimeError('slskd went away')

    downloaded, asked = _check(
        monkeypatch, tmp_path, _Downloader(tmp_path), find=fail
    )
    assert (downloaded, len(asked)) == (4, 1)


@pytest.mark.parametrize(
    ('providers', 'enabled', 'songs'),
    [
        (['youtube-music', 'slskd'], True, 4),
        (['slskd', 'youtube-music'], False, 4),
        (['slskd'], True, 2),
    ],
)
def test_no_album_search_without_a_use_for_it(
    monkeypatch, tmp_path, providers, enabled, songs
):
    downloader = _Downloader(tmp_path)
    downloader.audio_providers = providers
    downloader.slskd_settings = {'enabled': enabled}
    downloaded, asked = _check(
        monkeypatch, tmp_path, downloader, find=lambda s: {}, songs=songs
    )
    assert (downloaded, asked) == (songs, [])
