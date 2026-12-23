"""Names longer than a file system allows (issue 902): one file or folder
name holds 255 bytes, which is 255 English letters but 85 Hindi ones."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from downtify.downloads.downloader import Downloader
from downtify.downloads.naming import (
    NAME_BYTES,
    sanitize_file_name,
    shorten_name,
)
from downtify.player.podcasts import EpisodeInfo, episode_filename
from downtify.playlists.m3u import (
    m3u_path_for,
    sanitize_playlist_name,
    write_playlist_text,
)
from downtify.sources.ytdlp.folder import YtdlpFolder, move_into_place

SINGERS = [
    'अरिजीत सिंह',
    'श्रेया घोषाल',
    'सोनू निगम',
    'सुनिधि चौहान',
    'शंकर महादेवन',
    'मोहित चौहान',
    'शिल्पा राव',
    'अमित त्रिवेदी',
]
TITLE = 'तुम ही हो'
ZALGO = ''.join(letter + '\u0301\u0316\u0317' * 11 for letter in 'Sectum')


def _bytes(name: str) -> int:
    return len(name.encode('utf-8'))


def _downloader(root: Path, **options) -> Downloader:
    loader = Downloader.__new__(Downloader)
    loader.download_dir = root
    loader.audio_format = 'mp3'
    loader.output_template = '{artists} - {title}.{output-ext}'
    loader.organize_by_artist = False
    loader.organize_by_album = False
    for name, value in options.items():
        setattr(loader, name, value)
    return loader


def _song(**fields) -> dict:
    return {
        'name': TITLE,
        'artists': SINGERS,
        'album_name': 'आशिक़ी २',
        **fields,
    }


# ── One name ────────────────────────────────────────────────────────────


@pytest.mark.parametrize('name', ['Song', 'a' * 250, 'क' * 83])
def test_a_name_that_fits_is_left_alone(name):
    assert shorten_name(name) == name


def test_a_long_name_leaves_room_for_the_endings_added_to_it():
    assert _bytes(shorten_name('क' * 100)) <= 200


def test_two_long_names_that_start_alike_stay_two_names():
    live, remix = ('क' * 100 + end for end in (' (Live)', ' (Remix)'))
    assert shorten_name(live) != shorten_name(remix)


def test_a_long_name_is_the_same_name_in_another_case():
    name = 'Ab' * 200
    assert (
        shorten_name(name).casefold() == shorten_name(name.upper()).casefold()
    )


@pytest.mark.parametrize('letters', [' कि', 'e\u0301', '👩‍🚀'])
def test_a_name_is_cut_between_whole_letters(letters):
    # Every offset, so the cut falls on each byte of a letter once.
    for offset in range(len(letters.encode('utf-8'))):
        kept = shorten_name('x' * offset + letters * 100).rpartition(' [')[0]
        rest = kept[offset:].rstrip()
        assert rest
        assert (letters * 100).startswith(rest)
        assert len(rest) % len(letters) in {0, len(letters.rstrip())}


def test_one_letter_with_endless_accents_still_gives_a_name():
    assert 0 < _bytes(shorten_name('e' + '\u0301' * 300)) <= 200


def test_a_folder_name_always_fits():
    assert _bytes(sanitize_file_name(ZALGO)) <= NAME_BYTES


# ── Songs ───────────────────────────────────────────────────────────────


def test_a_song_with_many_singers_keeps_its_title(tmp_path):
    stem = _downloader(tmp_path).expected_stem_for(_song())
    assert _bytes(stem) <= 200
    assert stem.startswith('अरिजीत सिंह, श्रेया घोषाल')
    assert f' - {TITLE} [' in stem


def test_songs_that_differ_only_in_a_dropped_singer_stay_two_files(tmp_path):
    loader = _downloader(tmp_path)
    other = _song(artists=[*SINGERS[:-1], 'प्रीतम चक्रवर्ती'])
    assert loader.expected_stem_for(_song()) != loader.expected_stem_for(other)


def test_the_album_added_to_a_long_name_is_not_lost(tmp_path):
    loader = _downloader(tmp_path)
    one, two = (
        loader.expected_stem_for(_song(_output_suffix=album))
        for album in ('First', 'Second')
    )
    assert one != two
    assert _bytes(one) <= 200


def test_an_album_folder_that_is_too_long(tmp_path):
    loader = _downloader(tmp_path, organize_by_album=True)
    folder, _slash, stem = loader.expected_stem_for(
        _song(artists=['GU1T4R'], name='MAG3NMAG0T', album_name=ZALGO)
    ).partition('/')
    assert _bytes(folder) <= NAME_BYTES
    assert stem == 'GU1T4R - MAG3NMAG0T'


def test_a_folder_of_the_template_that_is_too_long(tmp_path):
    loader = _downloader(tmp_path, output_template='{artists}/{title}')
    folder, _slash, stem = loader.expected_stem_for(_song()).partition('/')
    assert _bytes(folder) <= NAME_BYTES
    assert stem == TITLE


def test_a_long_file_the_library_already_has_is_still_found(tmp_path):
    song = _song(artists=['A' * 110, 'B' * 110], name='Song')
    stem = f'{"A" * 110}, {"B" * 110} - Song'
    assert 200 < _bytes(stem) <= 250
    assert _downloader(tmp_path).expected_stem_for(song) == stem


# ── On the way into the library ─────────────────────────────────────────


@pytest.fixture
def names_written(monkeypatch):
    """The names files are renamed from and to."""

    names: list[str] = []
    real = os.replace

    def replace(src, dst):
        names.extend((Path(src).name, Path(dst).name))
        if len(names) == 2 and Path(src).parent != Path(dst).parent:
            raise OSError(18, 'Invalid cross-device link')
        return real(src, dst)

    monkeypatch.setattr(os, 'replace', replace)
    return names


def test_a_copy_from_another_disk_has_a_temporary_name_that_fits(
    tmp_path, names_written
):
    name = 'अ' * 80 + '.mp3'  # 244 bytes: the song itself fits.
    source = tmp_path / 'a' / name
    source.parent.mkdir()
    source.write_bytes(b'audio')

    move_into_place(source, tmp_path / 'b' / name)

    assert (tmp_path / 'b' / name).read_bytes() == b'audio'
    assert max(map(_bytes, names_written)) <= NAME_BYTES


def test_ytdlp_downloads_a_long_name_under_a_shorter_one(
    tmp_path, monkeypatch
):
    loader = _downloader(tmp_path / 'library')
    loader.ytdlp_folder = YtdlpFolder(tmp_path / 'ytdlp')
    loader.lyrics_providers = []
    asked: list[str] = []

    def fetch_audio(_self, _video, work_dir, basename, **_options) -> Path:
        asked.append(basename)
        made = work_dir / f'{basename}.mp3'
        made.write_bytes(b'audio')
        return made

    class _NoLookups:
        def __init__(self, *_a) -> None:
            pass

        collect = cancel = lambda self: None

    where = 'downtify.downloads.downloader.'
    monkeypatch.setattr(Downloader, 'fetch_audio', fetch_audio)
    monkeypatch.setattr(Downloader, '_tag_file', lambda *_a, **_k: None)
    monkeypatch.setattr(f'{where}_MetadataLookups', _NoLookups)
    monkeypatch.setattr(f'{where}_valid_imported_audio', lambda _p: True)
    title = 'क' * 80  # 240 bytes, and "A - " before it.

    stored = loader._fetch_and_tag(
        _song(artists=['A'], name=title), 'video', None, None
    )

    assert stored == f'A - {title}.mp3'
    assert (tmp_path / 'library' / stored).read_bytes() == b'audio'
    # yt-dlp adds the most to a name: ".downtify-upgrade.webm.part-Frag1234"
    assert max(map(_bytes, asked)) <= 200


# ── Playlists and podcasts ──────────────────────────────────────────────


def test_a_long_playlist_name(tmp_path, names_written):
    target = m3u_path_for(tmp_path, 'क' * 100)
    target.parent.mkdir()
    write_playlist_text(target, '#EXTM3U\n')
    assert target.read_text(encoding='utf-8') == '#EXTM3U\n'
    assert max(map(_bytes, names_written)) <= NAME_BYTES


def test_a_playlist_whose_temporary_name_was_too_long(tmp_path, names_written):
    name = 'क' * 80
    assert sanitize_playlist_name(name) == name
    target = m3u_path_for(tmp_path, name)
    target.parent.mkdir()
    write_playlist_text(target, '#EXTM3U\n')
    assert max(map(_bytes, names_written)) <= NAME_BYTES


@pytest.mark.parametrize('letters', [70, 79, 82, 200])
def test_a_long_podcast_episode(letters):
    name = episode_filename(
        EpisodeInfo(
            guid='1',
            title='क' * letters,
            description='',
            published_at='2026-12-22T08:00:00+00:00',
            duration_seconds=60.0,
            season_number=None,
            episode_number=None,
            enclosure_url='https://example.com/a.mp3',
            enclosure_type='audio/mpeg',
        )
    )
    assert name.startswith('2026-12-22 - क')
    assert name.endswith('.mp3')
    assert _bytes(f'{name}.part') <= NAME_BYTES
