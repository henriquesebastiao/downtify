"""The ZIP download's MP3 copies (downtify/library/archive_mp3.py)."""

from __future__ import annotations

import io
import threading
import time
import zipfile
from pathlib import Path

import pytest

from downtify.library import archive_mp3
from downtify.library.archive import stream_library_zip
from downtify.library.archive_mp3 import (
    NOT_CONVERTED_NAME,
    mp3_entries,
    mp3_names,
)
from downtify.upgrade.format_convert import ConvertError


@pytest.fixture
def temp_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Where the converted copies go, so a test can look for leftovers."""

    root = tmp_path / 'temp'
    root.mkdir()
    monkeypatch.setattr(archive_mp3.tempfile, 'tempdir', str(root))
    return root


@pytest.fixture
def fake_convert(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    """Stands in for ffmpeg: an "MP3" that names its source."""

    calls: list[tuple[str, int]] = []

    def write(source: Path, target: Path, bitrate: int) -> Path:
        if source.name.startswith('broken'):
            raise ConvertError('failed')
        calls.append((source.name, bitrate))
        target.write_bytes(b'mp3 of ' + source.read_bytes())
        return target

    monkeypatch.setattr(archive_mp3, 'write_mp3', write)
    return calls


def _file(folder: Path, name: str) -> tuple[str, Path]:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(name.encode())
    return name, path


def _wait_until_empty(root: Path) -> None:
    deadline = time.monotonic() + 5
    while any(root.iterdir()) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not list(root.iterdir())


def test_names_become_mp3_and_keep_their_folders() -> None:
    assert mp3_names(['Gojira/Fortitude/Amazonia.opus', 'Song.mp3']) == [
        'Gojira/Fortitude/Amazonia.mp3',
        'Song.mp3',
    ]
    # Only the extension goes: "Vol. 2" is not one.
    assert mp3_names(['Mr. Big/Vol. 2/A.b.flac']) == ['Mr. Big/Vol. 2/A.b.mp3']


def test_two_files_never_share_a_name() -> None:
    # The MP3 keeps its name wherever it stands in the selection, and a
    # disk that ignores case doesn't lose a song either.
    assert mp3_names(['a/Song.opus', 'a/song.flac', 'a/Song.mp3']) == [
        'a/Song (2).mp3',
        'a/song (3).mp3',
        'a/Song.mp3',
    ]


def test_songs_are_converted_and_mp3s_left_alone(
    tmp_path: Path, temp_root: Path, fake_convert: list[tuple[str, int]]
) -> None:
    library = tmp_path / 'library'
    entries = [
        _file(library, 'A/one.opus'),
        _file(library, 'A/two.mp3'),
        _file(library, 'A/three.flac'),
    ]

    data = b''.join(stream_library_zip(mp3_entries(entries, 192)))

    archive = zipfile.ZipFile(io.BytesIO(data))
    assert archive.namelist() == ['A/one.mp3', 'A/two.mp3', 'A/three.mp3']
    assert archive.read('A/one.mp3') == b'mp3 of A/one.opus'
    assert archive.read('A/two.mp3') == b'A/two.mp3'
    assert sorted(fake_convert) == [('one.opus', 192), ('three.flac', 192)]
    _wait_until_empty(temp_root)
    assert sorted(p.name for p in (library / 'A').iterdir()) == [
        'one.opus',
        'three.flac',
        'two.mp3',
    ]


def test_a_song_that_fails_is_listed_in_the_zip(
    tmp_path: Path, temp_root: Path, fake_convert: list[tuple[str, int]]
) -> None:
    entries = [
        _file(tmp_path, 'A/broken.opus'),
        _file(tmp_path, 'A/fine.opus'),
        ('A/gone.opus', tmp_path / 'A' / 'gone.opus'),
    ]

    data = b''.join(stream_library_zip(mp3_entries(entries, 320)))

    archive = zipfile.ZipFile(io.BytesIO(data))
    assert archive.namelist() == ['A/fine.mp3', NOT_CONVERTED_NAME]
    listed = archive.read(NOT_CONVERTED_NAME).decode('utf-8')
    assert 'A/broken.opus' in listed
    assert 'A/gone.opus' in listed
    assert 'A/fine' not in listed


def test_a_cancelled_download_stops_and_cleans_up(
    tmp_path: Path, temp_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[str] = []
    release = threading.Event()

    def write(source: Path, target: Path, bitrate: int) -> Path:
        started.append(source.name)
        if source.name != '0.opus':
            release.wait(5)
        target.write_bytes(b'mp3')
        return target

    monkeypatch.setattr(archive_mp3, 'write_mp3', write)
    entries = [_file(tmp_path, f'{n}.opus') for n in range(20)]
    songs = mp3_entries(entries, 320)
    assert next(songs)[0] == '0.mp3'

    songs.close()
    release.set()

    _wait_until_empty(temp_root)
    # Only what was already being converted ran to its end.
    assert len(started) <= 1 + archive_mp3.WORKERS


def test_only_a_few_copies_wait_on_disk(
    tmp_path: Path, temp_root: Path, fake_convert: list[tuple[str, int]]
) -> None:
    entries = [_file(tmp_path, f'{n:02}.opus') for n in range(20)]
    most = 0

    for _name, _path in mp3_entries(entries, 320):
        time.sleep(0.005)
        most = max(most, sum(1 for p in temp_root.rglob('*.mp3')))

    assert most <= archive_mp3.AHEAD + 1
    assert len(fake_convert) == 20
