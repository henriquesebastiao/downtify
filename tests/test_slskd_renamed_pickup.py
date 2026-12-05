"""An upgrade asks slskd for a file whose name is often already in slskd's
folder (the old copy being upgraded, or an earlier try). slskd then saves
the new transfer as ``<stem>_<digits><ext>``. The upgrade skips the old
file, so that renamed copy must be found instead - newest first. Normal
downloads (no *skip*) keep looking only for the exact name.
"""

from __future__ import annotations

import os
from pathlib import Path

from downtify.sources.slskd import _find_on_disk, _find_on_disk_for_song

REQUESTED = '@@abcd\\Music\\Nirvana\\Nevermind\\01 Smells Like Teen Spirit.mp3'
SIZE = 9_000_000


def _file(path: Path, size: int = SIZE, *, age: int = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('wb') as stream:
        stream.truncate(size)
    stamp = path.stat().st_mtime - age
    os.utime(path, (stamp, stamp))
    return path


def _not(*paths: Path):
    return lambda candidate: candidate in paths


def test_the_renamed_copy_beside_the_skipped_one_is_found(tmp_path):
    old = _file(tmp_path / 'Nevermind' / '01 Smells Like Teen Spirit.mp3')
    _file(tmp_path / 'Nevermind' / '01 Smells Like Teen Spirit_1.mp3', age=600)
    newest = _file(
        tmp_path / 'Nevermind' / '01 Smells Like Teen Spirit_639011.mp3'
    )

    found = _find_on_disk(
        [tmp_path], REQUESTED, username='peer', skip=_not(old)
    )

    assert found == newest


def test_a_renamed_copy_in_another_folder_is_found_by_the_deep_scan(
    tmp_path,
):
    old = _file(tmp_path / 'Nevermind' / '01 Smells Like Teen Spirit.mp3')
    landed = _file(
        tmp_path / 'elsewhere' / '01 Smells Like Teen Spirit_42.mp3'
    )

    found = _find_on_disk(
        [tmp_path], REQUESTED, username='peer', skip=_not(old)
    )

    assert found == landed


def test_another_song_with_a_longer_name_is_not_taken(tmp_path):
    old = _file(tmp_path / 'Nevermind' / '01 Smells Like Teen Spirit.mp3')
    _file(tmp_path / 'Nevermind' / '01 Smells Like Teen Spirit_live_2.mp3')

    found = _find_on_disk(
        [tmp_path], REQUESTED, username='peer', skip=_not(old)
    )

    assert found is None


def test_without_skip_only_the_exact_name_counts(tmp_path):
    """Pin: normal downloads are unchanged."""
    _file(tmp_path / 'Nevermind' / '01 Smells Like Teen Spirit_639011.mp3')

    assert _find_on_disk([tmp_path], REQUESTED, username='peer') is None

    exact = _file(
        tmp_path / 'elsewhere' / '01 Smells Like Teen Spirit.mp3', age=600
    )
    assert _find_on_disk([tmp_path], REQUESTED, username='peer') == exact


SONG = {'name': 'Smells Like Teen Spirit', 'artists': ['Nirvana']}
OTHER = '@@abcd\\Music\\Nirvana\\Nevermind\\track01.mp3'


def test_an_upgrade_reads_underscores_in_names_as_spaces(tmp_path):
    landed = _file(
        tmp_path / 'x' / 'Nirvana_-_Smells_Like_Teen_Spirit_(Remaster).mp3'
    )

    found = _find_on_disk_for_song(
        [tmp_path],
        SONG,
        OTHER,
        username='peer',
        expected_size=SIZE,
        skip=lambda candidate: False,
    )

    assert found == landed


def test_a_normal_download_still_reads_underscores_as_is(tmp_path):
    _file(tmp_path / 'x' / 'Nirvana_-_Smells_Like_Teen_Spirit_(Remaster).mp3')

    found = _find_on_disk_for_song(
        [tmp_path], SONG, OTHER, username='peer', expected_size=SIZE
    )

    assert found is None
