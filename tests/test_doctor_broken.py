"""Doctor: broken songs (empty or unreadable files) and leftovers of
unfinished downloads (downtify/doctor/broken_songs.py, doctor_routes /broken)."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi import HTTPException

from downtify.doctor import broken_songs
from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import (
    Downloader,
    embed_metadata,
)
from downtify.downloads.downloader import (
    _decode_audio as _real_decode_audio,  # conftest stubs the module's
)
from downtify.metadata import deezer
from downtify.services import state as app_state
from downtify.web.routes import doctor as doctor_routes

_needs_ffmpeg = pytest.mark.skipif(
    shutil.which('ffmpeg') is None, reason='no ffmpeg'
)

OLD = time.time() - 3600


def _mp3(path: Path, seconds: float = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            'ffmpeg',
            '-nostdin',
            '-loglevel',
            'error',
            '-y',
            '-f',
            'lavfi',
            '-i',
            f'sine=frequency=440:duration={seconds}',
            '-c:a',
            'libmp3lame',
            '-b:a',
            '64k',
            str(path),
        ],
        check=True,
    )
    return path


def _flac(path: Path, seconds: int = 20) -> Path:
    subprocess.run(
        [
            'ffmpeg',
            '-nostdin',
            '-loglevel',
            'error',
            '-y',
            '-f',
            'lavfi',
            '-i',
            f'sine=frequency=440:duration={seconds}',
            '-c:a',
            'flac',
            str(path),
        ],
        check=True,
    )
    return path


def _file(path: Path, data: bytes = b'', *, recent: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if not recent:
        os.utime(path, (OLD, OLD))
    return path


# ── The scan ────────────────────────────────────────────────────────────


@_needs_ffmpeg
def test_the_scan_finds_broken_songs_and_leftovers(tmp_path):
    _mp3(tmp_path / 'Good - Song.mp3')
    os.utime(tmp_path / 'Good - Song.mp3', (OLD, OLD))
    _file(tmp_path / 'Artist - Empty.mp3')
    _file(tmp_path / 'Mix' / 'Artist - Junk.m4a', b'not audio at all')
    _file(tmp_path / 'Artist - Song.webm', b'x' * 10)
    _file(tmp_path / 'Artist - Song.mp3.part', b'x' * 5)
    _file(tmp_path / 'Artist - Song.temp.mp3', b'x')
    _file(tmp_path / 'Artist - Song.ytdl', b'{}')
    # Still being written: left alone.
    _file(tmp_path / 'Artist - Now.mp3', recent=True)
    _file(tmp_path / 'Artist - Now.webm.part', recent=True)
    # Hidden folders and Downtify's own working copies aren't the library.
    _file(tmp_path / '.trash' / 'Gone.mp3')
    _file(tmp_path / '.Artist - Aside.mp3.downtify-broken')
    _file(tmp_path / 'Notes.txt', b'hello')

    broken, leftovers = broken_songs.scan(tmp_path, now=time.time())

    assert [(f.file, f.reason) for f in broken] == [
        ('Artist - Empty.mp3', 'empty'),
        ('Mix/Artist - Junk.m4a', 'unreadable'),
    ]
    assert sorted(f.file for f in leftovers) == [
        'Artist - Song.mp3.part',
        'Artist - Song.temp.mp3',
        'Artist - Song.webm',
        'Artist - Song.ytdl',
    ]
    assert {f.size for f in leftovers if f.file.endswith('.webm')} == {10}


@_needs_ffmpeg
def test_the_thorough_scan_also_lists_songs_that_decode_damaged(tmp_path):
    for name in ('A - Fine.mp3', 'A - Damaged.mp3', 'A - Odd.mp3'):
        _mp3(tmp_path / name)
        os.utime(tmp_path / name, (OLD, OLD))
    _file(tmp_path / 'A - Empty.mp3')
    decoded = []

    def decode(path):
        decoded.append(path.name)
        if path.name == 'A - Odd.mp3':
            raise RuntimeError('ffmpeg timed out')
        if path.name == 'A - Damaged.mp3':
            return '0:01 of 59:29 decoded, 0 decoding errors'
        return ''

    quick, _ = broken_songs.scan(tmp_path, now=time.time())
    steps = []
    thorough, _ = broken_songs.scan(
        tmp_path,
        now=time.time(),
        decode=decode,
        progress=lambda done, total: steps.append(done),
    )

    # The normal scan doesn't decode: these files all read.
    assert [f.file for f in quick] == ['A - Empty.mp3']
    assert [(f.file, f.reason, f.detail) for f in thorough] == [
        (
            'A - Damaged.mp3',
            'damaged',
            '0:01 of 59:29 decoded, 0 decoding errors',
        ),
        ('A - Empty.mp3', 'empty', ''),
    ]
    # A file that can't be checked isn't listed; an unreadable one isn't
    # decoded at all.
    assert sorted(decoded) == [
        'A - Damaged.mp3',
        'A - Fine.mp3',
        'A - Odd.mp3',
    ]
    # Decoding is slow: progress for every file.
    assert steps == [0, 1, 2, 3, 4]


@_needs_ffmpeg
def test_a_corrupted_song_that_reads_is_found_by_decoding_it(
    tmp_path, monkeypatch
):
    # The real decode (conftest makes every download decode cleanly).
    monkeypatch.setattr(downloader_mod, '_decode_audio', _real_decode_audio)
    clean = tmp_path / 'A - Clean.flac'
    _flac(clean)
    flac = bytearray(_flac(tmp_path / 'tmp.flac').read_bytes())
    (tmp_path / 'tmp.flac').unlink()
    # Bytes flipped all through the frames: the header still says 20 s,
    # so it reads, but every broken frame prints decoding errors.
    for i in range(len(flac) // 10, len(flac), 101):
        flac[i] ^= 0x55
    _file(tmp_path / 'A - Corrupted.flac', bytes(flac))
    os.utime(clean, (OLD, OLD))

    broken, _ = broken_songs.scan(
        tmp_path, now=time.time(), decode=downloader_mod.audio_damage
    )

    assert not broken_songs.broken_reason(tmp_path / 'A - Corrupted.flac')
    assert [(f.file, f.reason) for f in broken] == [
        ('A - Corrupted.flac', 'damaged')
    ]
    assert 'decoding errors' in broken[0].detail


def test_the_scan_can_be_stopped(tmp_path):
    for n in range(3):
        _file(tmp_path / f'A - {n}.mp3')
    broken, _ = broken_songs.scan(
        tmp_path, now=time.time(), should_stop=lambda: True
    )
    assert broken == []


# ── Which song it is ────────────────────────────────────────────────────


def test_the_song_comes_from_downtifys_record_first(tmp_path):
    path = _file(tmp_path / 'Whatever.mp3')

    song, how = broken_songs.song_for(
        path,
        'a' * 22,
        lambda tid: {'song_id': tid, 'name': 'Roads', 'artists': ['P']},
    )

    assert how == 'spotify'
    assert song['song_id'] == 'a' * 22


def test_then_from_the_file_name(tmp_path):
    path = _file(tmp_path / '03 - Portishead, Beth - Roads.mp3')

    song, how = broken_songs.song_for(path, 'x' * 22, lambda _t: {})

    assert how == 'name'
    assert song == {'name': 'Roads', 'artists': ['Portishead', 'Beth']}


def test_a_name_only_song_gets_its_album_from_an_exact_match(tmp_path):
    path = _file(tmp_path / 'Portishead - Roads.mp3')
    full = {'song_id': 'deezer-1', 'name': 'Roads', 'album_name': 'Dummy'}
    asked = []

    def find(title, artist):
        asked.append((title, artist))
        return full

    song, how = broken_songs.song_for(path, None, lambda _t: {}, find)

    assert (song, how) == (full, 'name+deezer')
    assert asked == [('Roads', 'Portishead')]


def test_without_a_match_the_name_is_used_as_it_is(tmp_path):
    path = _file(tmp_path / 'Portishead - Roads.mp3')

    song, how = broken_songs.song_for(
        path, None, lambda _t: {}, lambda t, a: None
    )

    assert (song, how) == (
        {'name': 'Roads', 'artists': ['Portishead']},
        'name',
    )


def test_deezer_only_takes_the_exact_song(monkeypatch):
    rows = [
        {'id': 1, 'title': 'Roads (Live)', 'artist': {'name': 'Portishead'}},
        {'id': 2, 'title': 'Roads', 'artist': {'name': 'Someone Else'}},
        {'id': 3, 'title': 'ROADS', 'artist': {'name': 'portishead'}},
    ]
    monkeypatch.setattr(deezer, '_get_json', lambda url, **_p: {'data': rows})
    monkeypatch.setattr(
        deezer, 'track_from_id', lambda tid: {'song_id': tid, 'name': 'Roads'}
    )

    assert deezer.find_track('Roads', 'Portishead') == {
        'song_id': '3',
        'name': 'Roads',
    }
    assert deezer.find_track('Glory Box', 'Portishead') is None


def test_a_file_that_tells_nothing_is_unknown(tmp_path):
    path = _file(tmp_path / 'track01.mp3')

    assert broken_songs.song_for(path, None, lambda _t: {}) == (None, '')


@_needs_ffmpeg
def test_tags_a_cut_off_file_still_has_are_used(tmp_path):
    path = _mp3(tmp_path / 'x.mp3')
    embed_metadata(
        path,
        {'name': 'Roads', 'artists': ['Portishead'], 'album_name': 'Dummy'},
        download_cover=False,
    )

    song = broken_songs.song_from_tags(path)

    assert song == {
        'name': 'Roads',
        'artists': ['Portishead'],
        'album_name': 'Dummy',
    }


# ── Downloading again ───────────────────────────────────────────────────


class _Index:
    def __init__(self, ids=None) -> None:
        self.ids = ids or {}

    def spotify_id_for_filename(self, name):
        return self.ids.get(name)


@pytest.fixture
def library(tmp_path, monkeypatch):
    loader = Downloader(download_dir=tmp_path)
    monkeypatch.setattr(app_state.state, 'downloader', loader)
    monkeypatch.setattr(app_state.state, 'track_index', _Index())
    monkeypatch.setattr(doctor_routes, '_state', {})
    monkeypatch.setattr(doctor_routes, '_stale', set())
    # Offline: Deezer knows no song unless a test says so.
    monkeypatch.setattr(doctor_routes.deezer, 'find_track', lambda t, a: None)
    return loader


def _again(root: Path, name: str):
    return asyncio.run(
        doctor_routes._redownload_one(root, name, None, None, 1)
    )


@_needs_ffmpeg
def test_a_broken_song_downloads_again_into_its_place(
    tmp_path, library, monkeypatch
):
    _file(tmp_path / 'Mix' / 'Portishead - Roads.mp3')
    asked = []

    def download(song, progress_cb=None, subdir=None):
        asked.append((song, subdir))
        # The broken file is out of the way meanwhile.
        assert not (tmp_path / 'Mix' / 'Portishead - Roads.mp3').exists()
        _mp3(tmp_path / 'Mix' / 'Portishead - Roads.mp3')
        return 'Mix/Portishead - Roads.mp3'

    monkeypatch.setattr(library, 'download', download)

    done = _again(tmp_path, 'Mix/Portishead - Roads.mp3')

    assert done['new_file'] == 'Mix/Portishead - Roads.mp3'
    # Back into its playlist folder, as the song it was.
    assert asked == [({'name': 'Roads', 'artists': ['Portishead']}, 'Mix')]
    roads = tmp_path / 'Mix' / 'Portishead - Roads.mp3'
    assert not broken_songs.broken_reason(roads)
    assert sorted(p.name for p in (tmp_path / 'Mix').iterdir()) == [
        'Portishead - Roads.mp3'
    ]


def test_a_failed_download_leaves_the_file_as_it_was(
    tmp_path, library, monkeypatch
):
    _file(tmp_path / 'Portishead - Roads.mp3', b'junk')

    def download(song, progress_cb=None, subdir=None):
        raise RuntimeError('No audio match')

    monkeypatch.setattr(library, 'download', download)

    with pytest.raises(doctor_routes._Skip) as err:
        _again(tmp_path, 'Portishead - Roads.mp3')

    assert err.value.code == 'broken_download_failed'
    assert (tmp_path / 'Portishead - Roads.mp3').read_bytes() == b'junk'
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        'Portishead - Roads.mp3'
    ]


@_needs_ffmpeg
def test_a_damaged_song_is_decoded_again_before_it_downloads_again(
    tmp_path, library, monkeypatch
):
    song = _mp3(tmp_path / 'Portishead - Roads.mp3')
    doctor_routes._state['damaged'] = {'Portishead - Roads.mp3'}
    verdict = {'Portishead - Roads.mp3': '0:01 of 59:29 decoded'}
    monkeypatch.setattr(
        downloader_mod, 'audio_damage', lambda p: verdict.get(p.name, '')
    )
    asked = []

    def download(song, progress_cb=None, subdir=None):
        asked.append(song['name'])
        raise RuntimeError('stop here')

    monkeypatch.setattr(library, 'download', download)

    # Still damaged: it reads, but downloads again all the same.
    with pytest.raises(doctor_routes._Skip) as err:
        _again(tmp_path, 'Portishead - Roads.mp3')
    assert err.value.code == 'broken_download_failed'
    assert asked == ['Roads']

    # Replaced by a good copy since the scan: left alone.
    verdict.clear()
    with pytest.raises(doctor_routes._Skip) as err:
        _again(tmp_path, 'Portishead - Roads.mp3')
    assert err.value.code == 'broken_plays'
    assert asked == ['Roads']
    assert song.is_file()


def test_the_thorough_scan_needs_ffmpeg(library, monkeypatch):
    monkeypatch.setattr(downloader_mod, 'can_decode_check', lambda: False)

    with pytest.raises(HTTPException) as err:
        asyncio.run(
            doctor_routes.broken_scan(doctor_routes.BrokenScan(thorough=True))
        )

    assert err.value.status_code == 503
    assert err.value.detail['code'] == 'broken_no_ffmpeg'


def test_a_song_nobody_can_tell_is_not_touched(tmp_path, library):
    _file(tmp_path / 'track01.mp3', b'junk')

    with pytest.raises(doctor_routes._Skip) as err:
        _again(tmp_path, 'track01.mp3')

    assert err.value.code == 'broken_unknown'
    assert (tmp_path / 'track01.mp3').read_bytes() == b'junk'


def test_a_new_file_elsewhere_takes_the_broken_ones_place(
    tmp_path, library, monkeypatch
):
    _file(tmp_path / 'Portishead - Roads.mp3', b'junk')
    handed = []

    def download(song, progress_cb=None, subdir=None):
        _file(tmp_path / 'Portishead - Roads.flac', b'flac')
        return 'Portishead - Roads.flac'

    async def hand_over(new_name, name, *_rest):
        # The broken file is back at its name for the hand-over.
        assert (tmp_path / name).read_bytes() == b'junk'
        handed.append((new_name, name))
        return {'Mix'}

    monkeypatch.setattr(library, 'download', download)
    monkeypatch.setattr(doctor_routes, '_hand_over', hand_over)

    done = _again(tmp_path, 'Portishead - Roads.mp3')

    assert handed == [('Portishead - Roads.flac', 'Portishead - Roads.mp3')]
    assert done == {
        'file': 'Portishead - Roads.mp3',
        'new_file': 'Portishead - Roads.flac',
        'playlists': {'Mix'},
    }


def test_the_spotify_record_is_the_song_downloaded(
    tmp_path, library, monkeypatch
):
    _file(tmp_path / 'Old name.mp3', b'junk')
    monkeypatch.setattr(
        app_state.state, 'track_index', _Index({'Old name.mp3': 'b' * 22})
    )
    monkeypatch.setattr(
        doctor_routes.spotify,
        'track_from_id',
        lambda tid, with_album=False: {
            'song_id': tid,
            'name': 'Roads',
            'artists': ['Portishead'],
        },
    )
    asked = []

    def download(song, progress_cb=None, subdir=None):
        asked.append(song['song_id'])
        raise RuntimeError('stop here')

    monkeypatch.setattr(library, 'download', download)

    with pytest.raises(doctor_routes._Skip):
        _again(tmp_path, 'Old name.mp3')

    assert asked == ['b' * 22]


# ── Leftovers and guards ────────────────────────────────────────────────


def test_only_leftovers_are_removed(tmp_path, library):
    _file(tmp_path / 'A - B.webm.part', b'xx')
    _file(tmp_path / 'A - B.mp3', b'song')

    result = doctor_routes._clean_leftovers(
        {}, tmp_path, ['A - B.webm.part', 'A - B.mp3']
    )

    assert result == {'removed': ['A - B.webm.part'], 'bytes': 2}
    assert (tmp_path / 'A - B.mp3').exists()


def test_acting_needs_files_from_the_last_scan(library, monkeypatch):
    monkeypatch.setattr(doctor_routes, '_state', {'broken': {'a.mp3'}})

    assert doctor_routes._known_only('broken', ['a.mp3', 'a.mp3']) == ['a.mp3']
    with pytest.raises(HTTPException) as err:
        doctor_routes._known_only('broken', ['b.mp3'])
    assert err.value.detail['code'] == 'rescan_first'

    monkeypatch.setattr(doctor_routes, '_stale', {'broken'})
    with pytest.raises(HTTPException):
        doctor_routes._known_only('broken', ['a.mp3'])
