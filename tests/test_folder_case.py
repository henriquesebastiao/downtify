"""Reusing a folder whose name differs only in case (``match_folder_case``).

On a case-sensitive disk ``LINKIN PARK`` and ``Linkin Park`` would be two
folders; with the setting on a download goes into the one that exists. The
tests that need two such folders side by side only run on a case-sensitive
file system (Linux CI); the rest check the spelling Downtify picks, which
is the same on any disk.
"""

from __future__ import annotations

import asyncio
import base64
import tempfile
from pathlib import Path

import pytest

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import Downloader, matching_name
from downtify.playlists.batches import LibrarySnapshot, split_tracks_by_library
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.web.routes import settings as settings_routes

# A single silent MPEG frame: enough for mutagen to tag it.
_MINIMAL_MP3 = base64.b64decode(
    'SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjYwLjE2LjEwMAAAAAAAAAAAAAAA/+MYxAAAAANIAAA'
    'AAExBTUUzLjEwMFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV'
    'VVVVVV/+MYxDsAAANIAAAAAFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV'
    'VVVVVVVVVVVVVVVVVVVVVVVVVVV/+MYxHYAAANIAAAAAFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV'
    'VVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV/+MYxLEAAANIAAAAAFVVVVVVVVV'
    'VVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV'
)

# The track credits "Linkin Park" (so the file name is the same either
# way); the album is credited to "LINKIN PARK" and spelled "METEORA".
FAINT = {
    'song_id': '1xFaint000000000000000',
    'name': 'Faint',
    'artists': ['Linkin Park'],
    'album_artist': 'LINKIN PARK',
    'album_name': 'METEORA',
    'youtube_id': 'faintVid001',
    'cover_url': 'https://example.com/meteora.jpg',
}
FILE = 'Linkin Park - Faint.mp3'


def _temp_dir_is_case_sensitive() -> bool:
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, 'case-probe').mkdir()
        return not Path(folder, 'CASE-PROBE').exists()


_needs_case_sensitive_disk = pytest.mark.skipif(
    not _temp_dir_is_case_sensitive(),
    reason='needs a case-sensitive file system: two folders whose names '
    'differ only in case',
)


class _FakeYoutubeDL:
    """Writes the audio where the downloader asked, like yt-dlp would."""

    def __init__(self, opts):
        self.outtmpl = opts['outtmpl']
        self.params = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def add_post_processor(self, pp, when='post_process'):
        pass

    def download(self, urls):
        Path(self.outtmpl.replace('%(ext)s', 'mp3')).write_bytes(_MINIMAL_MP3)


class _YoutubeDLMustNotRun:
    def __init__(self, opts):
        raise AssertionError('yt-dlp must not run for an existing song')


@pytest.fixture(autouse=True)
def _no_searches(monkeypatch):
    """The songs carry their video id, cover and album: nothing is looked
    up on YouTube or SoundCloud (and a test that would must fail rather
    than reach the network)."""

    searched: list[str] = []

    def no_search(name):
        def search(*_args, **_kwargs):
            searched.append(name)

        return search

    for name in (
        'find_match',
        'find_match_for_video',
        'find_match_youtube_only',
        'find_match_soundcloud',
    ):
        monkeypatch.setattr(downloader_mod, name, no_search(name))
    yield
    assert not searched


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(downloader_mod.yt_dlp, 'YoutubeDL', _FakeYoutubeDL)
    return monkeypatch


def _organized(tmp_path: Path, **kwargs) -> Downloader:
    return Downloader(
        tmp_path, organize_by_artist=True, organize_by_album=True, **kwargs
    )


def _place(tmp_path: Path, relative: str) -> Path:
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_MINIMAL_MP3)
    return path


# ── Picking the spelling ─────────────────────────────────────────────────


def test_a_new_name_is_kept_as_it_is():
    assert matching_name('LINKIN PARK', []) == 'LINKIN PARK'
    assert (
        matching_name('LINKIN PARK', ['Linkin Park Tribute', 'Muse'])
        == 'LINKIN PARK'
    )


def test_an_existing_folder_differing_only_in_case_is_reused():
    assert (
        matching_name('LINKIN PARK', ['Muse', 'Linkin Park']) == 'Linkin Park'
    )
    assert matching_name('MÖTLEY CRÜE', ['Mötley Crüe']) == ('Mötley Crüe')


def test_one_match_does_not_look_inside_it():
    def holds_next(_name):
        raise AssertionError('only consulted when several folders match')

    assert (
        matching_name('linkin park', ['Linkin Park'], holds_next)
        == 'Linkin Park'
    )


def test_several_matches_take_the_first_in_sorted_order():
    siblings = ['linkin park', 'Linkin Park']
    assert matching_name('LINKIN PARK', siblings) == 'Linkin Park'
    assert (
        matching_name('LINKIN PARK', siblings, lambda _name: False)
        == 'Linkin Park'
    )


def test_several_matches_prefer_the_song_s_own_spelling():
    siblings = ['linkin park', 'Linkin Park', 'LINKIN PARK']
    assert matching_name('linkin park', siblings) == 'linkin park'
    assert (
        matching_name('Linkin Park', siblings, lambda _name: False)
        == 'Linkin Park'
    )


def test_several_matches_prefer_the_one_holding_the_next_folder():
    siblings = ['linkin park', 'Linkin Park', 'LINKIN PARK']
    holding = {'linkin park', 'Linkin Park'}

    assert (
        matching_name('LINKIN PARK', siblings, holding.__contains__)
        == 'Linkin Park'
    )
    # The holder wins over the song's own spelling.
    assert (
        matching_name('LINKIN PARK', siblings, {'linkin park'}.__contains__)
        == 'linkin park'
    )
    # Among holders, the song's own spelling.
    assert (
        matching_name('linkin park', siblings, holding.__contains__)
        == 'linkin park'
    )


# ── Downloads ────────────────────────────────────────────────────────────


def test_a_second_spelling_lands_in_the_existing_folders(tmp_path, offline):
    (tmp_path / 'Linkin Park' / 'Meteora').mkdir(parents=True)

    stored = _organized(tmp_path).download(dict(FAINT))

    assert stored == f'Linkin Park/Meteora/{FILE}'
    assert (tmp_path / 'Linkin Park' / 'Meteora' / FILE).is_file()


def test_a_new_artist_gets_the_spelling_of_the_song(tmp_path, offline):
    (tmp_path / 'Muse').mkdir()

    stored = _organized(tmp_path).download(dict(FAINT))

    assert stored == f'LINKIN PARK/METEORA/{FILE}'


def test_off_keeps_the_spelling_of_the_song(tmp_path, offline):
    (tmp_path / 'Linkin Park' / 'Meteora').mkdir(parents=True)

    stored = _organized(tmp_path, match_folder_case=False).download(
        dict(FAINT)
    )

    assert stored == f'LINKIN PARK/METEORA/{FILE}'
    assert (tmp_path / 'LINKIN PARK' / 'METEORA' / FILE).is_file()


def test_template_folders_are_matched_too(tmp_path, offline):
    (tmp_path / 'Linkin Park').mkdir()
    loader = Downloader(tmp_path, output_template='{artist}/{title}')

    stored = loader.download({**FAINT, 'artists': ['LINKIN PARK']})

    assert stored == 'Linkin Park/Faint.mp3'


def test_a_playlist_folder_keeps_its_own_spelling(tmp_path, offline):
    # Its M3U, cover and deletion address it by the playlist's name.
    (tmp_path / 'chill').mkdir()

    stored = Downloader(tmp_path).download(dict(FAINT), subdir='Chill')

    assert stored == f'Chill/{FILE}'


def test_template_folders_below_a_playlist_folder_are_matched(
    tmp_path, offline
):
    (tmp_path / 'Mix' / 'Linkin Park').mkdir(parents=True)
    loader = Downloader(tmp_path, output_template='{artist}/{title}')

    stored = loader.download(
        {**FAINT, 'artists': ['LINKIN PARK']}, subdir='Mix'
    )

    assert stored == 'Mix/Linkin Park/Faint.mp3'


# ── Lookups agree with where downloads go ────────────────────────────────


def test_skip_existing_finds_the_song_in_the_existing_folder(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        downloader_mod.yt_dlp, 'YoutubeDL', _YoutubeDLMustNotRun
    )
    _place(tmp_path, f'Linkin Park/Meteora/{FILE}')
    loader = _organized(tmp_path, overwrite_existing_files=False)

    def no_scan(*_args, **_kwargs):
        raise AssertionError('found where it would be downloaded to')

    monkeypatch.setattr(loader, '_scan_library', no_scan)

    assert loader.download(dict(FAINT)) == f'Linkin Park/Meteora/{FILE}'


def test_existing_filename_for_uses_the_existing_spelling(tmp_path):
    _place(tmp_path, f'Linkin Park/Meteora/{FILE}')

    assert _organized(tmp_path).existing_filename_for(dict(FAINT)) == (
        f'Linkin Park/Meteora/{FILE}'
    )


def test_the_hand_replaced_check_looks_in_the_existing_folder(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        downloader_mod.yt_dlp, 'YoutubeDL', _YoutubeDLMustNotRun
    )
    _place(tmp_path, f'Linkin Park/Meteora/{FILE}')
    loader = _organized(tmp_path)  # overwriting existing files

    class _HandReplaced:
        @staticmethod
        def protected(filename):
            return filename == f'Linkin Park/Meteora/{FILE}'

    loader.hand_replaced = _HandReplaced()

    assert loader.download(dict(FAINT)) == f'Linkin Park/Meteora/{FILE}'


def test_a_playlist_summary_agrees_with_the_disk(tmp_path):
    _place(tmp_path, f'Linkin Park/Meteora/{FILE}')
    snapshot = LibrarySnapshot.build({}, [f'Linkin Park/Meteora/{FILE}'])
    loader = _organized(tmp_path)

    on_disk = split_tracks_by_library(
        [dict(FAINT)], downloader=loader, track_index=None
    )
    in_memory = split_tracks_by_library(
        [dict(FAINT)], downloader=loader, track_index=None, snapshot=snapshot
    )

    assert on_disk == in_memory == (1, [])


def test_a_playlist_summary_with_the_setting_off_wants_the_exact_folder(
    tmp_path,
):
    snapshot = LibrarySnapshot.build({}, [f'Linkin Park/Meteora/{FILE}'])
    loader = _organized(tmp_path, match_folder_case=False)

    assert split_tracks_by_library(
        [dict(FAINT)], downloader=loader, track_index=None, snapshot=snapshot
    ) == (0, [FAINT])


def test_a_downloader_built_without_the_setting_matches(tmp_path):
    # Code that builds a Downloader by hand (or copies one) gets the
    # default.
    (tmp_path / 'Linkin Park').mkdir()
    loader = Downloader.__new__(Downloader)

    assert loader._case_matched(tmp_path, ['LINKIN PARK', 'METEORA']) == [
        'Linkin Park',
        'METEORA',
    ]


# ── File names that differ only in case ──────────────────────────────────

# The same song, its title spelled another way by the source this time.
SHOUTED = 'Linkin Park - FAINT.mp3'


def _no_scan(*_args, **_kwargs):
    raise AssertionError('found where it would be downloaded to')


def test_existing_filename_for_finds_a_file_name_differing_only_in_case(
    tmp_path,
):
    _place(tmp_path, f'Linkin Park/Meteora/{SHOUTED}')

    assert _organized(tmp_path).existing_filename_for(dict(FAINT)) == (
        f'Linkin Park/Meteora/{SHOUTED}'
    )


def test_skip_existing_finds_a_file_name_differing_only_in_case(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        downloader_mod.yt_dlp, 'YoutubeDL', _YoutubeDLMustNotRun
    )
    _place(tmp_path, f'Linkin Park/Meteora/{SHOUTED}')
    loader = _organized(tmp_path, overwrite_existing_files=False)
    monkeypatch.setattr(loader, '_scan_library', _no_scan)

    assert loader.download(dict(FAINT)) == f'Linkin Park/Meteora/{SHOUTED}'


def test_download_again_rewrites_the_file_under_its_own_spelling(
    tmp_path, offline
):
    # "Download again if the file exists" on: the song's file is written
    # where it is, not saved a second time under the source's spelling.
    _place(tmp_path, f'Linkin Park/Meteora/{SHOUTED}')

    stored = _organized(tmp_path, overwrite_existing_files=True).download(
        dict(FAINT)
    )

    assert stored == f'Linkin Park/Meteora/{SHOUTED}'
    folder = tmp_path / 'Linkin Park' / 'Meteora'
    assert [p.name for p in folder.iterdir() if p.suffix == '.mp3'] == [
        SHOUTED
    ]


def test_a_playlist_summary_finds_a_file_name_differing_only_in_case(
    tmp_path,
):
    _place(tmp_path, f'Linkin Park/Meteora/{SHOUTED}')
    snapshot = LibrarySnapshot.build({}, [f'Linkin Park/Meteora/{SHOUTED}'])
    loader = _organized(tmp_path)

    on_disk = split_tracks_by_library(
        [dict(FAINT)], downloader=loader, track_index=None
    )
    in_memory = split_tracks_by_library(
        [dict(FAINT)], downloader=loader, track_index=None, snapshot=snapshot
    )

    assert on_disk == in_memory == (1, [])


def test_the_snapshot_wants_the_exact_file_name_without_the_setting():
    snapshot = LibrarySnapshot.build({}, [f'Linkin Park/Meteora/{SHOUTED}'])
    stem = 'Linkin Park/Meteora/Linkin Park - Faint'

    assert snapshot.file_for_stem(stem) is None
    assert snapshot.file_for_stem(stem, any_case=True) == (
        f'Linkin Park/Meteora/{SHOUTED}'
    )


# ── Several spellings already on disk (case-sensitive disks only) ────────


@_needs_case_sensitive_disk
def test_the_spelling_that_holds_the_album_wins(tmp_path, offline):
    (tmp_path / 'LINKIN PARK' / 'Hybrid Theory').mkdir(parents=True)
    (tmp_path / 'Linkin Park' / 'Meteora').mkdir(parents=True)
    loader = _organized(tmp_path, overwrite_existing_files=False)

    stored = loader.download({**FAINT, 'album_artist': 'linkin park'})

    assert stored == f'Linkin Park/Meteora/{FILE}'
    assert loader.existing_filename_for(dict(FAINT)) == stored
    assert not (tmp_path / 'linkin park').exists()


@_needs_case_sensitive_disk
def test_without_the_album_the_first_spelling_in_order_wins(tmp_path, offline):
    (tmp_path / 'Linkin Park').mkdir()
    (tmp_path / 'LINKIN PARK').mkdir()
    loader = _organized(tmp_path)

    stored = loader.download({**FAINT, 'album_artist': 'linkin park'})

    assert stored == f'LINKIN PARK/METEORA/{FILE}'
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        'LINKIN PARK',
        'Linkin Park',
    ]


@_needs_case_sensitive_disk
def test_off_creates_a_second_folder(tmp_path, offline):
    (tmp_path / 'Linkin Park' / 'Meteora').mkdir(parents=True)

    _organized(tmp_path, match_folder_case=False).download(dict(FAINT))

    assert sorted(p.name for p in tmp_path.iterdir()) == [
        'LINKIN PARK',
        'Linkin Park',
    ]


@_needs_case_sensitive_disk
def test_off_saves_a_second_file_under_the_song_s_spelling(tmp_path, offline):
    _place(tmp_path, f'LINKIN PARK/METEORA/{SHOUTED}')

    stored = _organized(
        tmp_path, match_folder_case=False, overwrite_existing_files=True
    ).download(dict(FAINT))

    assert stored == f'LINKIN PARK/METEORA/{FILE}'
    folder = tmp_path / 'LINKIN PARK' / 'METEORA'
    assert sorted(p.name for p in folder.iterdir()) == [SHOUTED, FILE]


# ── The setting ──────────────────────────────────────────────────────────


class _FakeRequest:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def test_the_setting_is_on_by_default(tmp_path):
    assert app_settings.DEFAULT_SETTINGS['match_folder_case'] is True
    assert Downloader(tmp_path).match_folder_case is True


@pytest.mark.parametrize(('sent', 'saved'), [(False, False), (True, True)])
def test_saving_the_setting_updates_the_downloader(
    monkeypatch, tmp_path, sent, saved
):
    loader = Downloader(tmp_path, match_folder_case=not saved)
    monkeypatch.setattr(app_state.state, 'downloader', loader)
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setitem(
        app_state.state.settings, 'match_folder_case', not saved
    )

    result = asyncio.run(
        settings_routes.update_settings_endpoint(
            _FakeRequest({'match_folder_case': sent})
        )
    )

    assert result['match_folder_case'] is saved
    assert loader.match_folder_case is saved
