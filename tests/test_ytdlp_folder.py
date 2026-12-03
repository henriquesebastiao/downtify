"""yt-dlp's own folder (downtify/sources/ytdlp/folder.py): songs are downloaded,
converted and tagged outside the library, and only a finished song moves
in. An interrupted download leaves nothing in the library."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from mutagen import File as MutagenFile

from downtify.downloads.downloader import Downloader, _LookupResults
from downtify.sources.ytdlp.folder import YtdlpFolder, move_into_place
from downtify.tagging.lyrics import Lyrics
from downtify.upgrade import audio_replace

_needs_ffmpeg = pytest.mark.skipif(
    shutil.which('ffmpeg') is None, reason='no ffmpeg'
)

SONG = {
    'song_id': 'abc',
    'name': 'Roads',
    'artists': ['Portishead'],
    'album_name': 'Dummy',
    'duration': 3,
}


def _mp3(path: Path, seconds: float = 2) -> Path:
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


def _downloader(tmp_path: Path) -> tuple[Downloader, YtdlpFolder]:
    loader = Downloader(download_dir=tmp_path / 'library')
    folder = YtdlpFolder(tmp_path / 'ytdlp')
    loader.ytdlp_folder = folder
    loader.lyrics_providers = []
    return loader, folder


def _files(root: Path) -> list[str]:
    if not root.exists():
        return []
    return sorted(
        p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()
    )


def _no_lookups(monkeypatch, lyrics=None) -> None:
    found = _LookupResults(None, None, lyrics)

    class _Lookups:
        def __init__(self, *_a) -> None:
            self.found = found

        def collect(self) -> _LookupResults:
            return self.found

        def cancel(self) -> None:
            self.found = found

    monkeypatch.setattr(
        'downtify.downloads.downloader._MetadataLookups', _Lookups
    )


# ── The folder ──────────────────────────────────────────────────────────


def test_a_job_folder_goes_however_the_download_ends(tmp_path):
    folder = YtdlpFolder(tmp_path)

    def download() -> None:
        with folder.job() as work:
            (work / 'Song.webm.part').write_bytes(b'half')
            raise RuntimeError('YouTube said no')

    with pytest.raises(RuntimeError):
        download()
    assert not any(folder.in_progress.iterdir())


def test_deliver_moves_through_completed_into_the_library(tmp_path):
    folder = YtdlpFolder(tmp_path / 'ytdlp')
    library = tmp_path / 'library'
    with folder.job() as work:
        song = work / 'Song.mp3'
        song.write_bytes(b'audio')
        dest = library / 'Artist' / 'Song.mp3'
        folder.deliver(song, dest, library)
    assert dest.read_bytes() == b'audio'
    assert _files(folder.root) == []


def test_a_copy_from_another_disk_is_renamed_into_place(tmp_path, monkeypatch):
    real_replace = __import__('os').replace
    calls = []

    def replace(src, dst):
        calls.append(Path(dst).name)
        if len(calls) == 1:
            raise OSError(18, 'Invalid cross-device link')
        return real_replace(src, dst)

    monkeypatch.setattr('downtify.sources.ytdlp.folder.os.replace', replace)
    source = tmp_path / 'a' / 'Song.mp3'
    source.parent.mkdir()
    source.write_bytes(b'audio')
    dest = tmp_path / 'b' / 'Song.mp3'

    move_into_place(source, dest)

    assert dest.read_bytes() == b'audio'
    assert not source.exists()
    # The copy had a hidden name until it was complete.
    assert calls == ['Song.mp3', 'Song.mp3']
    assert _files(dest.parent) == ['Song.mp3']


def test_recover_finishes_what_a_restart_interrupted(tmp_path):
    folder = YtdlpFolder(tmp_path / 'ytdlp')
    library = tmp_path / 'library'
    (folder.in_progress / 'job1').mkdir(parents=True)
    (folder.in_progress / 'job1' / 'Song.webm').write_bytes(b'half')
    done = folder.completed / 'Artist' / 'Done.mp3'
    done.parent.mkdir(parents=True)
    done.write_bytes(b'finished')
    # The library got a newer file meanwhile: it stays.
    newer = folder.completed / 'Newer.mp3'
    newer.write_bytes(b'old copy')
    (library).mkdir()
    (library / 'Newer.mp3').write_bytes(b'newer')

    assert folder.recover(library) == (1, 1)

    assert (library / 'Artist' / 'Done.mp3').read_bytes() == b'finished'
    assert (library / 'Newer.mp3').read_bytes() == b'newer'
    assert _files(folder.root) == []


# ── Downloads ───────────────────────────────────────────────────────────


@_needs_ffmpeg
def test_a_song_is_tagged_before_it_reaches_the_library(tmp_path, monkeypatch):
    loader, folder = _downloader(tmp_path)
    _no_lookups(monkeypatch, Lyrics(synced='[00:01.00]Oh', plain='Oh'))
    seen_in_library_while_downloading = []

    def fetch_audio(self, video_id, target_dir, basename, **_kw):
        assert folder.in_progress in Path(target_dir).parents
        seen_in_library_while_downloading.extend(_files(loader.download_dir))
        return _mp3(Path(target_dir) / f'{basename}.mp3')

    monkeypatch.setattr(Downloader, 'fetch_audio', fetch_audio)

    name = loader._fetch_and_tag(dict(SONG), 'vid', None, None)

    assert seen_in_library_while_downloading == []
    assert _files(loader.download_dir) == [
        'Portishead - Roads.lrc',
        'Portishead - Roads.mp3',
    ]
    assert name == 'Portishead - Roads.mp3'
    tags = MutagenFile(loader.download_dir / name, easy=True)
    assert tags['title'] == ['Roads']
    assert _files(folder.root) == []


def test_a_failed_download_leaves_nothing_in_the_library(
    tmp_path, monkeypatch
):
    loader, folder = _downloader(tmp_path)
    _no_lookups(monkeypatch)

    def fetch_audio(self, video_id, target_dir, basename, **_kw):
        (Path(target_dir) / f'{basename}.m4a').write_bytes(b'')
        (Path(target_dir) / f'{basename}.webm.part').write_bytes(b'x')
        raise RuntimeError('Sign in to confirm you are not a bot')

    monkeypatch.setattr(Downloader, 'fetch_audio', fetch_audio)

    with pytest.raises(RuntimeError):
        loader._fetch_and_tag(dict(SONG), 'vid', None, None)

    assert _files(loader.download_dir) == []
    assert _files(folder.root) == []


def test_unreadable_audio_never_reaches_the_library(tmp_path, monkeypatch):
    loader, folder = _downloader(tmp_path)
    _no_lookups(monkeypatch)

    def fetch_audio(self, video_id, target_dir, basename, **_kw):
        out = Path(target_dir) / f'{basename}.mp3'
        out.write_bytes(b'not audio at all')
        return out

    monkeypatch.setattr(Downloader, 'fetch_audio', fetch_audio)

    with pytest.raises(RuntimeError, match='could not be read'):
        loader._fetch_and_tag(dict(SONG), 'vid', None, None)

    assert _files(loader.download_dir) == []


def test_an_empty_leftover_is_not_the_song(tmp_path):
    loader = Downloader(download_dir=tmp_path)
    loader.overwrite_existing_files = False
    (tmp_path / 'Portishead - Roads.m4a').write_bytes(b'')
    (tmp_path / 'Other').mkdir()
    (tmp_path / 'Other' / 'Portishead - Roads.mp3').write_bytes(b'')

    assert loader.existing_filename_for(SONG) is None
    assert loader.find_existing_download(SONG) is None


@_needs_ffmpeg
def test_replacing_audio_works_in_the_ytdlp_folder(tmp_path, monkeypatch):
    loader, folder = _downloader(tmp_path)
    target = _mp3(loader.download_dir / 'Song.mp3', 2)
    seen = []

    def fetch_audio(video_id, target_dir, basename, *, audio_format, **_kw):
        seen.append(Path(target_dir))
        return _mp3(Path(target_dir) / f'{basename}.{audio_format}', 5)

    monkeypatch.setattr(loader, 'fetch_audio', fetch_audio)

    result = audio_replace.replace_audio(loader, target, 'vid', song=SONG)

    assert folder.in_progress in seen[0].parents
    assert round(result['duration_after']) == 5
    assert _files(loader.download_dir) == ['Song.mp3']
    assert _files(folder.root) == []
