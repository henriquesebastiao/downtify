"""Music videos saved next to their songs (issue #680). Offline: the
YouTube Music search and yt-dlp are replaced by fakes."""

from __future__ import annotations

import errno
import os
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
import yt_dlp
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from downtify.auth.core import CLIENT, classify
from downtify.core import paths as core_paths
from downtify.core.db.migrations import versions as migration_versions
from downtify.downloads import music_video
from downtify.downloads.music_video import (
    DEFAULT_NAME,
    OFFICIAL_TYPE,
    MusicVideos,
    clean_format,
    clean_template,
    clean_video_title,
    pick_video,
    render_name,
)
from downtify.library.catalog import (
    AUDIO_EXTENSIONS,
    VIDEO_EXTENSIONS,
    LibraryContext,
)
from downtify.library.delete import delete_library_file
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.services import downloads as download_service
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.sources import providers
from downtify.web import app as web_app
from downtify.web.routes import downloads as downloads_routes
from downtify.web.routes import library as library_routes

SONG = {
    'name': 'Night Drive',
    'artists': ['Nora Vale'],
    'album_name': 'Harbor Nights',
    'track_number': 3,
    'duration': 200,
}


def _row(title: str, **values: Any) -> dict[str, Any]:
    row = {
        'videoId': values.pop('vid', title[:11]),
        'title': title,
        'artists': [{'name': values.pop('artist', 'Nora Vale')}],
        'duration_seconds': values.pop('seconds', 205),
    }
    row.update(values)
    return row


def _pick(rows: list[dict[str, Any]], **song: Any) -> Any:
    return pick_video(
        rows,
        title=song.get('title', 'Night Drive'),
        artists=song.get('artists', ['Nora Vale']),
        duration=song.get('duration', 200),
        titles_match=providers.titles_match,
        artists_overlap=providers.artists_overlap,
    )


# ── Names ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        ('', DEFAULT_NAME),
        (None, DEFAULT_NAME),
        ('{filename}-live', '{filename}-live'),
        ('{nope}-video', DEFAULT_NAME),
        ('../{title}/x', '..{title}x'),
        ('plain', DEFAULT_NAME),
    ],
)
def test_clean_template(value, expected):
    assert clean_template(value) == expected


def test_clean_format():
    assert clean_format('MKV') == 'mkv'
    assert clean_format('.mp4') == 'mp4'
    assert clean_format('avi') == 'mp4'


def test_render_name_follows_the_song_file():
    track = Path('/music/Nora Vale/Harbor Nights/03 - Night Drive.mp3')
    assert render_name(DEFAULT_NAME, track, SONG) == '03 - Night Drive-video'
    assert (
        render_name('{track_number} {artist} - {title}', track, SONG)
        == '03 Nora Vale - Night Drive'
    )
    # Never the song's own name (it would be overwritten), never a slash.
    assert render_name('{filename}', track, SONG) == '03 - Night Drive-video'
    assert '/' not in render_name('{title}', track, {'name': 'A/B'})


# ── Picking the video ────────────────────────────────────────────────


def test_clean_video_title():
    assert (
        clean_video_title('Night Drive (Official Music Video)')
        == 'Night Drive'
    )
    assert clean_video_title('Night Drive [4K Remaster]') == 'Night Drive'
    assert clean_video_title('Night Drive (Remix)') == 'Night Drive (Remix)'


def test_official_video_beats_a_closer_upload():
    rows = [
        _row('Night Drive', vid='fan', seconds=200),
        _row(
            'Night Drive (Official Video)',
            vid='official',
            seconds=230,
            videoType=OFFICIAL_TYPE,
        ),
    ]
    assert _pick(rows)['videoId'] == 'official'


def test_other_versions_and_other_songs_are_left_out():
    rows = [
        _row('Night Drive (Acoustic)', vid='acoustic'),
        _row('Night Drive (Drum Playthrough)', vid='playthrough'),
        _row('Night Drive (Lyric Video)', vid='lyric'),
        _row('Night Drive (Official Audio)', vid='audio'),
        _row('Night Drive', vid='other', artist='Someone Else'),
        _row('Day Drive (Official Video)', vid='title'),
        _row('Night Drive', vid='short', seconds=60),
    ]
    assert _pick(rows) is None


def test_a_live_song_may_have_a_live_video():
    rows = [_row('Night Drive (Live)', vid='live')]
    assert _pick(rows, title='Night Drive (Live)')['videoId'] == 'live'


def test_closest_length_wins_among_equals():
    rows = [
        _row('Night Drive', vid='far', seconds=300),
        _row('Night Drive', vid='near', seconds=210),
    ]
    assert _pick(rows)['videoId'] == 'near'


# ── Store and download ───────────────────────────────────────────────


def test_store_round_trip(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    assert store.get('a.mp3') is None
    store.set('a.mp3', 'a-video.mp4', 'vid')
    store.set('a.mp3', 'a-video.mkv', 'vid2')
    assert store.get('a.mp3') == 'a-video.mkv'
    assert store.count() == 1
    assert store.forget('a.mp3') == 'a-video.mkv'
    assert store.forget('a.mp3') is None


FIND = {
    'video_id': 'abcdefghijk',
    'video_title': 'Night Drive (Official Video)',
    'video_artist': 'Nora Vale',
    'seconds': 205,
    'official': True,
    'kind': 'video',
    'song_title': 'Night Drive',
    'song_artist': 'Nora Vale',
}


def test_a_found_video_is_remembered_until_the_song_has_one(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    assert store.find('a.mp3') is None
    store.remember_find('a.mp3', FIND)
    found = store.find('a.mp3')
    assert {key: found[key] for key in FIND} == FIND
    assert found['file'] == 'a.mp3'
    assert found['found_at']
    assert store.count_finds() == 1
    # Found again later: the newer answer replaces the older one.
    store.remember_find('a.mp3', {**FIND, 'video_id': 'zyxwvutsrqp'})
    assert store.find('a.mp3')['video_id'] == 'zyxwvutsrqp'
    assert store.count_finds() == 1
    # Once the song has a video, however it got it, nothing is left to do.
    store.set('a.mp3', 'a-video.mp4', 'zyxwvutsrqp')
    assert store.find('a.mp3') is None
    assert store.count_finds() == 0


def test_found_videos_are_listed_by_song_path(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.remember_find('b/2.mp3', FIND)
    store.remember_find('a/1.mp3', {**FIND, 'official': False, 'seconds': 0})
    listed = store.finds()
    assert [row['file'] for row in listed] == ['a/1.mp3', 'b/2.mp3']
    assert listed[0]['official'] is False
    assert listed[0]['seconds'] == 0
    assert listed[1]['official'] is True


def test_found_videos_can_be_dropped_one_by_one_or_all(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    for name in ('a.mp3', 'b.mp3', 'c.mp3'):
        store.remember_find(name, FIND)
    assert store.forget_finds(['a.mp3', 'nope.mp3']) == 1
    assert [row['file'] for row in store.finds()] == ['b.mp3', 'c.mp3']
    assert store.forget_finds() == 2
    assert store.finds() == []


def test_a_deleted_song_takes_its_found_video_along(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.remember_find('a.mp3', FIND)
    # No video was saved yet, so there is no file to name.
    assert store.forget('a.mp3') is None
    assert store.find('a.mp3') is None


def test_found_videos_of_songs_that_are_gone_are_pruned(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.remember_find('here.mp3', FIND)
    store.remember_find('gone.mp3', FIND)
    assert store.prune_finds({'here.mp3', 'other.mp3'}) == 1
    assert [row['file'] for row in store.finds()] == ['here.mp3']


class _FakeYDL:
    def __init__(self, opts: dict[str, Any]) -> None:
        self.opts = opts
        _FakeYDL.seen.append(opts)

    seen: list[dict[str, Any]] = []

    def __enter__(self) -> _FakeYDL:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def download(self, urls: list[str]) -> None:
        out = Path(self.opts['outtmpl'].replace('%(ext)s', 'mp4'))
        out.write_bytes(b'video')
        _FakeYDL.urls.extend(urls)

    urls: list[str] = []


def _downloader() -> MagicMock:
    downloader = MagicMock()
    downloader._ydl_options.side_effect = lambda out, hook: (
        {'outtmpl': out, 'format': 'bestaudio/best', 'cookiefile': 'c'},
        True,
    )
    downloader._private_cookiefile.return_value = MagicMock(
        __enter__=lambda self: None, __exit__=lambda *a: None
    )
    return downloader


def test_fetch_saves_the_video_next_to_the_song(tmp_path, monkeypatch):
    folder = tmp_path / 'Nora Vale' / 'Harbor Nights'
    folder.mkdir(parents=True)
    track = folder / '03 - Night Drive.mp3'
    track.write_bytes(b'audio')
    store = MusicVideos(tmp_path / 'lib.db')
    _FakeYDL.seen.clear()
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(
        music_video,
        'find_video',
        lambda song, **_kw: {'videoId': 'abc123'},
    )

    video = music_video.fetch_for_track(
        song=SONG,
        stored='Nora Vale/Harbor Nights/03 - Night Drive.mp3',
        full=track,
        downloader=_downloader(),
        store=store,
        settings={'music_video_name': DEFAULT_NAME},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
    )

    assert video == 'Nora Vale/Harbor Nights/03 - Night Drive-video.mp4'
    assert (folder / '03 - Night Drive-video.mp4').is_file()
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abc123']
    opts = _FakeYDL.seen[0]
    assert opts['merge_output_format'] == 'mp4'
    assert 'height<=1080' in opts['format']
    assert opts['cookiefile'] == 'c'
    assert store.get('Nora Vale/Harbor Nights/03 - Night Drive.mp3') == video

    # Asked again: nothing more is downloaded.
    again = music_video.fetch_for_track(
        song=SONG,
        stored='Nora Vale/Harbor Nights/03 - Night Drive.mp3',
        full=track,
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
    )
    assert again is None
    assert len(_FakeYDL.urls) == 1


def test_fetch_without_a_match_saves_nothing(tmp_path, monkeypatch):
    track = tmp_path / 'a.mp3'
    track.write_bytes(b'audio')
    store = MusicVideos(tmp_path / 'lib.db')
    monkeypatch.setattr(music_video, 'find_video', lambda song, **_kw: None)
    assert (
        music_video.fetch_for_track(
            song=SONG,
            stored='a.mp3',
            full=track,
            downloader=_downloader(),
            store=store,
            settings={},
            stored_of=lambda path: path.name,
        )
        is None
    )
    assert store.count() == 0


def test_an_existing_video_file_is_adopted(tmp_path, monkeypatch):
    track = tmp_path / 'a.mp3'
    track.write_bytes(b'audio')
    (tmp_path / 'a-video.mkv').write_bytes(b'video')
    store = MusicVideos(tmp_path / 'lib.db')
    monkeypatch.setattr(music_video, 'find_video', pytest.fail)
    video = music_video.fetch_for_track(
        song=SONG,
        stored='a.mp3',
        full=track,
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: path.name,
    )
    assert video == 'a-video.mkv'


@pytest.mark.parametrize('name', ['a-live.mp4', 'a-lyrics.mp4'])
def test_a_video_renamed_for_plex_is_adopted(tmp_path, monkeypatch, name):
    """Files for media servers rename a live or lyric video; a later save
    for the song (its row lost to a format change) finds it all the same,
    rather than saving a second video beside it."""

    track = tmp_path / 'a.mp3'
    track.write_bytes(b'audio')
    (tmp_path / name).write_bytes(b'video')
    store = MusicVideos(tmp_path / 'lib.db')
    monkeypatch.setattr(music_video, 'find_video', pytest.fail)

    video = music_video.fetch_for_track(
        song=SONG,
        stored='a.mp3',
        full=track,
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: path.name,
    )

    assert video == name
    assert sorted(p.name for p in tmp_path.glob('a-*')) == [name]


# ── Looked up first, saved later (library upgrade) ───────────────────


def test_a_search_row_becomes_a_found_video():
    row = _row(
        'Night Drive (Official Video)',
        vid='abcdefghijk',
        videoType=OFFICIAL_TYPE,
    )
    assert music_video.found_video(row, SONG) == FIND
    # A fan's upload isn't marked official; a row naming no video is none.
    assert (
        music_video.found_video({**row, 'videoType': 'x'}, SONG)['official']
        is False
    )
    assert music_video.found_video({**row, 'videoId': 'nope'}, SONG) is None


class _Unreachable:
    @staticmethod
    def search(*_a: Any, **_kw: Any) -> list[dict[str, Any]]:
        raise OSError('timed out')


def test_a_failed_search_is_not_taken_for_no_video(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _Unreachable)
    # A download carries on without a video, as before...
    assert music_video.find_video(SONG) is None
    # ...but a lookup that remembers its answer must know the difference.
    with pytest.raises(OSError, match='timed out'):
        music_video.find_video(SONG, strict=True)


def _save_found(tmp_path: Path, store: MusicVideos, video_id: str) -> Any:
    return music_video.save_found(
        video_id=video_id,
        song=SONG,
        stored='a.mp3',
        full=tmp_path / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: path.name,
    )


def test_a_found_video_is_saved_without_searching_again(tmp_path, monkeypatch):
    (tmp_path / 'a.mp3').write_bytes(b'audio')
    store = MusicVideos(tmp_path / 'lib.db')
    store.remember_find('a.mp3', FIND)
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(music_video, 'find_video', pytest.fail)

    assert _save_found(tmp_path, store, 'abcdefghijk') == 'a-video.mp4'

    assert (tmp_path / 'a-video.mp4').is_file()
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abcdefghijk']
    assert store.get('a.mp3') == 'a-video.mp4'
    assert store.video_id('a.mp3') == 'abcdefghijk'
    # Saved: it leaves the list of found videos.
    assert store.find('a.mp3') is None


def test_a_song_with_a_video_keeps_it(tmp_path, monkeypatch):
    (tmp_path / 'a.mp3').write_bytes(b'audio')
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-video.mkv', 'zyxwvutsrqp')
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)
    assert _save_found(tmp_path, store, 'abcdefghijk') is None
    assert store.video_id('a.mp3') == 'zyxwvutsrqp'


def test_a_video_file_already_there_is_adopted_not_downloaded(
    tmp_path, monkeypatch
):
    (tmp_path / 'a.mp3').write_bytes(b'audio')
    (tmp_path / 'a-video.mkv').write_bytes(b'video')
    store = MusicVideos(tmp_path / 'lib.db')
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)
    assert _save_found(tmp_path, store, 'abcdefghijk') == 'a-video.mkv'
    assert store.get('a.mp3') == 'a-video.mkv'


def test_saving_a_found_video_needs_a_video_id(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    with pytest.raises(ValueError, match='YouTube video id'):
        _save_found(tmp_path, store, 'not an id')


# ── One download per video ───────────────────────────────────────────

_BARS = '1920:800:0:140:1920:1080'


def _shared_library(tmp_path: Path) -> tuple[Path, MusicVideos]:
    """An album song with its video saved (bars measured), and a
    single of the same song in another folder, without one."""

    for folder in ('Album', 'Single'):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / 'a.mp3').write_bytes(b'audio')
    (tmp_path / 'Album' / 'a-video.mp4').write_bytes(b'the video')
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('Album/a.mp3', 'Album/a-video.mp4', 'abcdefghijk')
    store.set_crop('Album/a.mp3', _BARS)
    return tmp_path / 'Album' / 'a-video.mp4', store


def _in_library(tmp_path: Path) -> Any:
    """*resolve_video* for a library at *tmp_path*."""

    def resolve(video: str) -> Any:
        path = tmp_path / video
        return path if path.is_file() else None

    return resolve


def _no_download(monkeypatch: Any) -> None:
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)
    # Measured once, for the copy that was downloaded.
    monkeypatch.setattr(music_video, 'detect_crop', pytest.fail)


def test_a_video_another_song_has_is_linked_not_downloaded(
    tmp_path, monkeypatch
):
    first, store = _shared_library(tmp_path)
    _no_download(monkeypatch)
    monkeypatch.setattr(
        music_video,
        'find_video',
        lambda song, **_kw: {'videoId': FIND['video_id']},
    )

    video = music_video.fetch_for_track(
        song=SONG,
        stored='Single/a.mp3',
        full=tmp_path / 'Single' / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    assert video == 'Single/a-video.mp4'
    second = tmp_path / 'Single' / 'a-video.mp4'
    # One file on disk under two names: no room taken twice.
    assert second.samefile(first)
    assert first.stat().st_nlink == 2
    assert store.get('Single/a.mp3') == 'Single/a-video.mp4'
    assert store.video_id('Single/a.mp3') == 'abcdefghijk'
    assert store.crop('Single/a.mp3') == _BARS
    # Each song keeps its own: taking one away leaves the other.
    second.unlink()
    assert first.read_bytes() == b'the video'


def test_a_video_is_copied_where_it_cannot_be_linked(tmp_path, monkeypatch):
    first, store = _shared_library(tmp_path)
    _no_download(monkeypatch)

    def cross_device(_src: Any, _dst: Any) -> None:
        raise OSError(errno.EXDEV, 'Invalid cross-device link')

    monkeypatch.setattr(music_video.os, 'link', cross_device)

    video = music_video.save_found(
        video_id=FIND['video_id'],
        song=SONG,
        stored='Single/a.mp3',
        full=tmp_path / 'Single' / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    second = tmp_path / 'Single' / 'a-video.mp4'
    assert video == 'Single/a-video.mp4'
    assert second.read_bytes() == b'the video'
    assert not second.samefile(first)
    assert store.crop('Single/a.mp3') == _BARS


def test_a_video_whose_file_is_gone_is_downloaded_again(tmp_path, monkeypatch):
    first, store = _shared_library(tmp_path)
    first.unlink()
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(music_video, 'detect_crop', lambda path: None)

    video = music_video.save_found(
        video_id=FIND['video_id'],
        song=SONG,
        stored='Single/a.mp3',
        full=tmp_path / 'Single' / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    assert video == 'Single/a-video.mp4'
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abcdefghijk']


def test_a_hand_picked_video_another_song_has_is_linked(tmp_path, monkeypatch):
    first, store = _shared_library(tmp_path)
    (tmp_path / 'Single' / 'a-video.mkv').write_bytes(b'an older one')
    store.set('Single/a.mp3', 'Single/a-video.mkv', 'zyxwvutsrqp')
    _no_download(monkeypatch)

    video = music_video.fetch_chosen(
        video_id=FIND['video_id'],
        song=SONG,
        stored='Single/a.mp3',
        full=tmp_path / 'Single' / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    assert video == 'Single/a-video.mp4'
    assert (tmp_path / 'Single' / 'a-video.mp4').samefile(first)
    assert not (tmp_path / 'Single' / 'a-video.mkv').exists()
    assert store.video_id('Single/a.mp3') == 'abcdefghijk'
    assert store.crop('Single/a.mp3') == _BARS
    # The other song's video is as it was.
    assert first.read_bytes() == b'the video'
    assert store.get('Album/a.mp3') == 'Album/a-video.mp4'


def test_the_songs_with_a_video_are_known_by_its_id(tmp_path):
    _first, store = _shared_library(tmp_path)
    store.set('Live/a.mp3', 'Live/a-video.mp4', 'zyxwvutsrqp')

    assert store.saved_as('abcdefghijk') == [
        {'file': 'Album/a.mp3', 'video': 'Album/a-video.mp4', 'crop': _BARS}
    ]
    assert store.saved_as('') == []


_EACH_SONG = {'music_video_shared': 'download'}


def _downloading(monkeypatch: Any) -> None:
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(music_video, 'detect_crop', lambda path: None)


def test_a_shared_video_is_downloaded_again_when_links_are_off(
    tmp_path, monkeypatch
):
    first, store = _shared_library(tmp_path)
    _downloading(monkeypatch)

    video = music_video.save_found(
        video_id=FIND['video_id'],
        song=SONG,
        stored='Single/a.mp3',
        full=tmp_path / 'Single' / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings=_EACH_SONG,
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    assert video == 'Single/a-video.mp4'
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abcdefghijk']
    assert not (tmp_path / 'Single' / 'a-video.mp4').samefile(first)
    assert first.stat().st_nlink == 1


def test_a_new_download_gets_its_own_video_when_links_are_off(
    tmp_path, monkeypatch
):
    first, store = _shared_library(tmp_path)
    _downloading(monkeypatch)
    monkeypatch.setattr(
        music_video,
        'find_video',
        lambda song, **_kw: {'videoId': FIND['video_id']},
    )

    music_video.fetch_for_track(
        song=SONG,
        stored='Single/a.mp3',
        full=tmp_path / 'Single' / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings=_EACH_SONG,
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abcdefghijk']
    assert not (tmp_path / 'Single' / 'a-video.mp4').samefile(first)


def test_a_hand_picked_video_is_downloaded_when_links_are_off(
    tmp_path, monkeypatch
):
    first, store = _shared_library(tmp_path)
    _downloading(monkeypatch)

    video = music_video.fetch_chosen(
        video_id=FIND['video_id'],
        song=SONG,
        stored='Single/a.mp3',
        full=tmp_path / 'Single' / 'a.mp3',
        downloader=_downloader(),
        store=store,
        settings=_EACH_SONG,
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    assert video == 'Single/a-video.mp4'
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abcdefghijk']
    assert not (tmp_path / 'Single' / 'a-video.mp4').samefile(first)


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [
        ('link', 'link'),
        ('download', 'download'),
        (' Download ', 'download'),
        ('', 'link'),
        (None, 'link'),
        ('symlink', 'link'),
        (False, 'link'),
    ],
)
def test_how_a_shared_video_is_saved(raw, expected):
    assert music_video.clean_shared(raw) == expected
    assert music_video.links_shared({'music_video_shared': raw}) is (
        expected == 'link'
    )


def test_links_are_the_default_for_a_shared_video():
    assert app_settings.DEFAULT_SETTINGS['music_video_shared'] == 'link'
    assert music_video.links_shared({})


def test_music_videos_on_disk_count_a_shared_file_once(tmp_path):
    first, store = _shared_library(tmp_path)
    os.link(first, tmp_path / 'Single' / 'a-video.mp4')
    store.set('Single/a.mp3', 'Single/a-video.mp4', 'abcdefghijk')
    (tmp_path / 'Live').mkdir()
    (tmp_path / 'Live' / 'a-video.mkv').write_bytes(b'live!')
    store.set('Live/a.mp3', 'Live/a-video.mkv', 'zyxwvutsrqp')
    # A row whose file is gone takes no room and counts for nothing.
    store.set('Gone/a.mp3', 'Gone/a-video.mp4', 'qwertyuiopa')
    resolve = _in_library(tmp_path)

    assert music_video.disk_usage(store, resolve) == {
        'files': 2,
        'songs': 3,
        'bytes': len(b'the video') + len(b'live!'),
    }
    # Only the songs a user may see.
    assert music_video.disk_usage(
        store, resolve, files={'Single/a.mp3', 'Live/a.mp3'}
    ) == {'files': 2, 'songs': 2, 'bytes': len(b'the video') + len(b'live!')}
    assert music_video.disk_usage(store, resolve, files=set()) == {
        'files': 0,
        'songs': 0,
        'bytes': 0,
    }


# ── API ──────────────────────────────────────────────────────────────


@pytest.fixture
def library(tmp_path, monkeypatch):
    music = tmp_path / 'music'
    music.mkdir()
    (music / 'a.mp3').write_bytes(b'audio')
    (music / 'a-video.mp4').write_bytes(b'video')
    store = MusicVideos(tmp_path / 'lib.db')
    ctx = LibraryContext(download_dir=music, slskd_dir=None)
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    return music, store, ctx


def test_the_home_summary_counts_the_music_videos(library, monkeypatch):
    music, store, _ctx = library
    (music / 'b.mp3').write_bytes(b'audio')
    os.link(music / 'a-video.mp4', music / 'b-video.mp4')
    store.set('a.mp3', 'a-video.mp4', 'abcdefghijk')
    store.set('b.mp3', 'b-video.mp4', 'abcdefghijk')
    invalidate_library_paths_cache()
    monkeypatch.setattr(
        library_routes.access, 'allowed_entry_keys', lambda request: None
    )

    summary = library_routes.library_summary(_request())

    assert summary['music_video_count'] == 1
    assert summary['music_video_songs'] == 2
    assert summary['music_video_bytes'] == len(b'video')


def test_the_home_summary_counts_only_the_videos_of_songs_one_sees(
    library, monkeypatch
):
    _music, store, _ctx = library
    store.set('a.mp3', 'a-video.mp4', 'abcdefghijk')
    invalidate_library_paths_cache()
    monkeypatch.setattr(
        library_routes.access, 'allowed_entry_keys', lambda request: set()
    )

    summary = library_routes.library_summary(_request())

    assert summary['music_video_count'] == 0
    assert summary['music_video_songs'] == 0
    assert summary['music_video_bytes'] == 0


def _request() -> Request:
    return Request({'type': 'http', 'headers': []})


def test_the_player_finds_a_songs_video(library):
    _music, store, _ctx = library
    with pytest.raises(HTTPException):
        downloads_routes.get_music_video(_request(), file='a.mp3')
    store.set('a.mp3', 'a-video.mp4')
    found = downloads_routes.get_music_video(_request(), file='a.mp3')
    assert found['video'] == 'a-video.mp4'
    assert found['url'] == '/api/music-video/file?file=a.mp3'
    # Not a real video: no bars measured, and the answer is kept.
    assert found['crop'] is None
    assert store.crop('a.mp3') == 'full'
    response = downloads_routes.stream_music_video(file='a.mp3')
    assert str(response.path).endswith('a-video.mp4')
    # Only a library song's own video, never any path.
    with pytest.raises(HTTPException):
        downloads_routes.get_music_video(_request(), file='../etc/passwd')


def test_a_new_download_links_the_video_another_song_has(library, monkeypatch):
    music, store, _ctx = library
    (music / 'b.mp3').write_bytes(b'audio')
    store.set('a.mp3', 'a-video.mp4', 'abcdefghijk')
    store.set_crop('a.mp3', 'full')
    monkeypatch.setattr(app_state.state, 'downloader', _downloader())
    monkeypatch.setattr(app_state.state, 'settings', {})
    monkeypatch.setattr(
        music_video,
        'find_video',
        lambda song, **_kw: {'videoId': 'abcdefghijk'},
    )
    _no_download(monkeypatch)

    assert download_service._fetch_music_video(SONG, 'b.mp3') == (
        'b-video.mp4'
    )
    assert (music / 'b-video.mp4').samefile(music / 'a-video.mp4')
    assert store.crop('b.mp3') == 'full'


def test_deleting_one_of_two_songs_keeps_the_others_video(library):
    music, store, ctx = library
    (music / 'b.mp3').write_bytes(b'audio')
    (music / 'b-video.mp4').hardlink_to(music / 'a-video.mp4')
    store.set('a.mp3', 'a-video.mp4', 'abcdefghijk')
    store.set('b.mp3', 'b-video.mp4', 'abcdefghijk')

    delete_library_file('b.mp3', ctx, music_videos=store)

    assert not (music / 'b-video.mp4').exists()
    assert (music / 'a-video.mp4').read_bytes() == b'video'
    assert store.get('a.mp3') == 'a-video.mp4'


def test_deleting_the_song_deletes_its_video(library):
    music, store, ctx = library
    store.set('a.mp3', 'a-video.mp4')
    result = delete_library_file('a.mp3', ctx, music_videos=store)
    assert result['deleted'] is True
    assert not (music / 'a-video.mp4').exists()
    assert store.get('a.mp3') is None


def test_scheduling_follows_the_setting(monkeypatch, library):
    _music, _store, _ctx = library
    submitted: list[Any] = []
    monkeypatch.setattr(
        music_video,
        'executor',
        lambda: MagicMock(submit=lambda *a: submitted.append(a)),
    )
    monkeypatch.setattr(
        app_state.state, 'settings', {'download_music_videos': False}
    )
    assert download_service.schedule_music_video(SONG, 'a.mp3') is False
    app_state.state.settings['download_music_videos'] = True
    assert download_service.schedule_music_video(SONG, 'a.mp3') is True
    assert (
        download_service.schedule_music_video({**SONG, 'replace': {}}, 'a.mp3')
        is False
    )
    assert len(submitted) == 1


def test_off_by_default():
    assert app_settings.DEFAULT_SETTINGS['download_music_videos'] is False
    assert app_settings.DEFAULT_SETTINGS['music_video_name'] == DEFAULT_NAME
    assert app_settings.DEFAULT_SETTINGS['music_video_format'] == 'mp4'


def test_music_video_routes_are_for_clients():
    assert classify('GET', '/api/music-video') == CLIENT
    assert classify('GET', '/api/music-video/file') == CLIENT


def test_the_listing_never_takes_a_video_for_a_song():
    assert not (AUDIO_EXTENSIONS & VIDEO_EXTENSIONS)


# ── Black bars burnt into the picture ────────────────────────────────


def test_typical_and_picture_crop():
    # Two samples agree on a 4:3 picture; one bright transition reaches
    # wider and one dark scene seems smaller: neither decides.
    boxes = [
        (464, 360, 88, 0),
        (464, 360, 88, 0),
        (610, 360, 14, 0),
        (300, 200, 170, 80),
        (462, 360, 90, 0),
    ]
    assert music_video.typical_crop(boxes) == (464, 360, 88, 0)
    assert music_video.typical_crop([]) is None
    # Bars worth zooming for: the picture box and the frame.
    assert music_video.picture_crop((640, 272, 0, 44), 640, 360) == (
        640,
        272,
        0,
        44,
        640,
        360,
    )
    # A picture that (nearly) fills the frame has none.
    assert music_video.picture_crop((640, 356, 0, 2), 640, 360) is None
    assert music_video.picture_crop(None, 640, 360) is None


def test_crop_round_trip():
    crop = (480, 360, 80, 0, 640, 360)
    assert music_video.format_crop(crop) == '480:360:80:0:640:360'
    assert music_video.format_crop(None) == 'full'
    assert music_video.parse_crop('480:360:80:0:640:360') == {
        'width': 480,
        'height': 360,
        'x': 80,
        'y': 0,
        'video_width': 640,
        'video_height': 360,
    }
    assert music_video.parse_crop('full') is None
    assert music_video.parse_crop('') is None


@pytest.mark.skipif(
    not (shutil.which('ffmpeg') and shutil.which('ffprobe')),
    reason='needs ffmpeg',
)
def test_detect_crop_finds_burnt_in_bars(tmp_path):
    letterboxed = tmp_path / 'bars.mp4'
    # A 640x360 frame with a 640x240 moving picture in the middle.
    subprocess.run(
        [
            'ffmpeg',
            '-loglevel',
            'error',
            '-f',
            'lavfi',
            '-i',
            'testsrc2=size=640x240:rate=10:duration=6',
            '-vf',
            'pad=640:360:0:60:black',
            '-pix_fmt',
            'yuv420p',
            str(letterboxed),
        ],
        check=True,
    )
    crop = music_video.detect_crop(letterboxed)
    assert crop is not None
    w, h, x, y, width, height = crop
    assert (width, height) == (640, 360)
    assert w >= 630
    assert 230 <= h <= 244
    assert 56 <= y <= 64
    full = tmp_path / 'full.mp4'
    subprocess.run(
        [
            'ffmpeg',
            '-loglevel',
            'error',
            '-f',
            'lavfi',
            '-i',
            'testsrc2=size=640x360:rate=10:duration=6',
            '-pix_fmt',
            'yuv420p',
            str(full),
        ],
        check=True,
    )
    assert music_video.detect_crop(full) is None


def test_store_keeps_the_crop(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-video.mp4')
    assert not store.crop('a.mp3')
    store.set_crop('a.mp3', 'full')
    assert store.crop('a.mp3') == 'full'


# ── A still image is not a music video ───────────────────────────────

needs_ffmpeg = pytest.mark.skipif(
    not shutil.which('ffmpeg'), reason='needs ffmpeg'
)
# conftest keeps every test off YouTube's image host by replacing this.
_preview_frames = music_video.preview_frames


def test_every_candidate_is_ranked_the_likeliest_first():
    rows = [
        _row('Night Drive', vid='fan_upload1', seconds=201),
        _row('Night Drive (Live at the Pier)', vid='live_take01'),
        _row(
            'Night Drive (Official Video)',
            vid='official_01',
            seconds=215,
            videoType=OFFICIAL_TYPE,
        ),
        _row(
            'Night Drive',
            vid='official_02',
            seconds=203,
            videoType=OFFICIAL_TYPE,
        ),
    ]
    ranked = music_video.rank_videos(
        rows,
        title='Night Drive',
        artists=['Nora Vale'],
        duration=200,
        titles_match=providers.titles_match,
        artists_overlap=providers.artists_overlap,
    )
    assert [row['videoId'] for row in ranked] == [
        'official_02',
        'official_01',
        'fan_upload1',
        # Filmed on stage: after every music video.
        'live_take01',
    ]
    assert _pick(rows)['videoId'] == 'official_02'


def _searched(
    monkeypatch: Any, rows: list[dict[str, Any]], stills: Any = ()
) -> list[str]:
    """Fake the search and the still-image check; the videos checked."""

    checked: list[str] = []

    def is_still_image(video_id: str) -> bool:
        checked.append(video_id)
        return video_id in stills

    monkeypatch.setattr(
        providers, 'search_music_videos', lambda *_a, **_kw: rows
    )
    monkeypatch.setattr(music_video, 'is_still_image', is_still_image)
    return checked


def test_a_still_image_is_passed_over_for_the_next_video(monkeypatch):
    rows = [
        # The artist's upload of the song over its cover: official, and
        # exactly as long as the song, so it ranks first.
        _row(
            'Night Drive',
            vid='still_00001',
            seconds=200,
            videoType=OFFICIAL_TYPE,
        ),
        _row(
            'Night Drive (Official Video)',
            vid='moving_0001',
            seconds=215,
            videoType=OFFICIAL_TYPE,
        ),
    ]
    checked = _searched(monkeypatch, rows, stills={'still_00001'})

    assert music_video.find_video(SONG)['videoId'] == 'moving_0001'
    assert checked == ['still_00001', 'moving_0001']


def test_a_song_with_only_a_still_image_has_no_music_video(monkeypatch):
    rows = [_row('Night Drive', vid='still_00001', seconds=200)]
    _searched(monkeypatch, rows, stills={'still_00001'})

    assert music_video.find_video(SONG) is None
    assert music_video.find_video(SONG, strict=True) is None


def test_only_the_likeliest_few_hits_are_looked_at(monkeypatch):
    rows = [
        _row('Night Drive', vid=f'still_0000{n}', seconds=200 + n)
        for n in range(6)
    ]
    checked = _searched(
        monkeypatch, rows, stills={row['videoId'] for row in rows}
    )

    assert music_video.find_video(SONG) is None
    assert checked == ['still_00000', 'still_00001', 'still_00002']
    assert len(checked) == music_video.STILL_TRIES


def test_a_hit_listed_twice_is_looked_at_once(monkeypatch):
    still = _row('Night Drive', vid='still_00001', seconds=200)
    rows = [still, dict(still), _row('Night Drive', vid='moving_0001')]
    checked = _searched(monkeypatch, rows, stills={'still_00001'})

    assert music_video.find_video(SONG)['videoId'] == 'moving_0001'
    assert checked == ['still_00001', 'moving_0001']


def _frames(monkeypatch: Any, frames: list[bytes]) -> None:
    monkeypatch.setattr(music_video, 'preview_frames', lambda video_id: frames)


def test_the_same_frame_three_times_is_a_still_image(monkeypatch):
    _frames(monkeypatch, [b'logo'] * 3)
    # Identical frames need no ffmpeg to tell.
    monkeypatch.setattr(music_video.subprocess, 'run', pytest.fail)

    assert music_video.is_still_image('abcdefghijk')


def test_a_video_is_kept_when_its_frames_cannot_be_had(monkeypatch):
    monkeypatch.setattr(music_video.subprocess, 'run', pytest.fail)
    for frames in ([], [b'logo'], [b'logo', b'logo']):
        _frames(monkeypatch, frames)
        assert not music_video.is_still_image('abcdefghijk')


def test_a_video_is_kept_when_ffmpeg_cannot_compare(monkeypatch):
    _frames(monkeypatch, [b'one', b'two', b'three'])

    def run(*_a: Any, **_kw: Any) -> Any:
        raise OSError('no ffmpeg here')

    monkeypatch.setattr(music_video.subprocess, 'run', run)
    assert not music_video.is_still_image('abcdefghijk')

    # ffmpeg ran, but said nothing that can be read.
    monkeypatch.setattr(
        music_video.subprocess,
        'run',
        lambda *_a, **_kw: MagicMock(stderr='Invalid data found'),
    )
    assert not music_video.is_still_image('abcdefghijk')


@pytest.mark.parametrize(
    ('pairs', 'still'),
    [
        # One picture with dust drifting over it.
        ((0.964, 0.970), True),
        ((0.950, 0.962), True),
        # Words changing on a backdrop that stays: a lyric video.
        ((0.976, 0.938), False),
        # A filmed video.
        ((0.54, 0.53), False),
    ],
)
def test_a_picture_with_something_drifting_over_it_is_a_still_image(
    monkeypatch, pairs, still
):
    _frames(monkeypatch, [b'one', b'two', b'three'])
    measured = iter(pairs)
    monkeypatch.setattr(
        music_video, '_likeness', lambda first, second: next(measured)
    )

    assert music_video.is_still_image('abcdefghijk') is still


def _jpeg(folder: Path, source: str, quality: int = 3) -> bytes:
    """One 120x90 frame of ffmpeg's test picture *source*, as YouTube's
    small preview frames are."""

    path = folder / f'{source}-{quality}.jpg'
    subprocess.run(
        [
            'ffmpeg',
            '-v',
            'error',
            '-f',
            'lavfi',
            '-i',
            f'{source}=size=120x90',
            '-frames:v',
            '1',
            '-q:v',
            str(quality),
            str(path),
        ],
        check=True,
        timeout=60,
    )
    return path.read_bytes()


@needs_ffmpeg
def test_one_picture_saved_three_times_is_a_still_image(tmp_path, monkeypatch):
    # What YouTube keeps of a logo held for a whole song: the same
    # picture, not byte for byte the same file.
    frames = [_jpeg(tmp_path, 'testsrc', quality) for quality in (2, 3, 4)]
    assert len(set(frames)) == len(frames)
    _frames(monkeypatch, frames)

    assert music_video.is_still_image('abcdefghijk')


@needs_ffmpeg
def test_three_different_frames_are_a_video(tmp_path, monkeypatch):
    frames = [
        _jpeg(tmp_path, source)
        for source in ('testsrc', 'mandelbrot', 'smptebars')
    ]
    _frames(monkeypatch, frames)

    assert not music_video.is_still_image('abcdefghijk')


@needs_ffmpeg
def test_a_picture_that_changes_once_is_a_video(tmp_path, monkeypatch):
    logo = _jpeg(tmp_path, 'testsrc')
    _frames(monkeypatch, [logo, logo, _jpeg(tmp_path, 'mandelbrot')])

    assert not music_video.is_still_image('abcdefghijk')


class _Reply:
    def __init__(self, content: bytes, status_code: int = 200) -> None:
        self.content = content
        self.status_code = status_code


def test_the_frames_are_the_three_youtube_keeps_of_a_video(monkeypatch):
    asked: list[str] = []

    def get(url: str, **_kw: Any) -> _Reply:
        asked.append(url)
        return _Reply(url.encode())

    monkeypatch.setattr(music_video.httpx, 'get', get)

    frames = _preview_frames('abc-EFG_ijk')

    assert asked == [
        f'https://i.ytimg.com/vi/abc-EFG_ijk/{number}.jpg'
        for number in (1, 2, 3)
    ]
    assert frames == [url.encode() for url in asked]


def test_a_missing_frame_ends_the_fetch(monkeypatch):
    replies = [_Reply(b'first'), _Reply(b'not found', 404), _Reply(b'x')]
    asked: list[str] = []

    def get(url: str, **_kw: Any) -> _Reply:
        asked.append(url)
        return replies[len(asked) - 1]

    monkeypatch.setattr(music_video.httpx, 'get', get)

    assert _preview_frames('abcdefghijk') == [b'first']
    assert len(asked) == 2


def test_an_unreachable_image_host_gives_no_frames(monkeypatch):
    def get(url: str, **_kw: Any) -> _Reply:
        raise httpx.ConnectError('no route to host')

    monkeypatch.setattr(music_video.httpx, 'get', get)

    assert _preview_frames('abcdefghijk') == []


@pytest.mark.parametrize('video_id', ['', 'short', '../../../etc', 'a' * 12])
def test_only_a_video_id_is_asked_about(monkeypatch, video_id):
    monkeypatch.setattr(music_video.httpx, 'get', pytest.fail)

    assert _preview_frames(video_id) == []


# ── Lyric videos and "official audio" ────────────────────────────────

# conftest keeps every test off YouTube by replacing this.
_youtube_title = music_video.youtube_title


@pytest.mark.parametrize(
    ('video_title', 'song_title', 'kind'),
    [
        ('Night Drive (Official Video)', 'Night Drive', 'video'),
        ('', 'Night Drive', 'video'),
        (
            'Nora Vale - "Night Drive" (Official Lyric Video)',
            'Night Drive',
            'lyric',
        ),
        ('Nora Vale - Night Drive (Lyrics)', 'Night Drive', 'lyric'),
        ('Night Drive (Letra)', 'Night Drive', 'lyric'),
        # A lyric video first, whatever else the title calls it.
        (
            '"Night Drive" (Official Lyric Video & Audio)',
            'Night Drive',
            'lyric',
        ),
        ('Nora Vale - "Night Drive" (Official Audio)', 'Night Drive', 'audio'),
        ('Night Drive (Visualizer)', 'Night Drive', 'audio'),
        ('Night Drive [Official Visualiser]', 'Night Drive', 'audio'),
        # The song's own words say nothing about the video.
        ('Audio (Official Video)', 'Audio', 'video'),
        ('Lyrics to Live By (Official Video)', 'Lyrics to Live By', 'video'),
        # A cover is another take, not another picture: not read here.
        ('Night Drive (Official Epic Cover)', 'Night Drive', 'video'),
        # Someone playing along, a look behind the scenes, a talk: a
        # video about the song, not its music video.
        (
            'Kanonenfieber - Meine Lieben Drum Playthrough',
            'Meine Lieben',
            'other',
        ),
        (
            'Kanonenfieber - Heizer Tenner Playthrough',
            'Heizer Tenner',
            'other',
        ),
        (
            'Let\'s jam "FLYING MONKEY" | Full band play-through',
            'Flying Monkey',
            'other',
        ),
        ('Night Drive (Guitar Cam)', 'Night Drive', 'other'),
        ('Night Drive - Drumcam', 'Night Drive', 'other'),
        ('Night Drive (Making-of)', 'Night Drive', 'other'),
        ('The Making of Night Drive', 'Night Drive', 'other'),
        ('Night Drive (Behind the Scenes)', 'Night Drive', 'other'),
        ('Night Drive - Rehearsal', 'Night Drive', 'other'),
        ('Nora Vale about Night Drive (Interview)', 'Night Drive', 'other'),
        ('Studio Diary #3: Night Drive', 'Night Drive', 'other'),
        ('Studio Report - Night Drive', 'Night Drive', 'other'),
        ('Night Drive Guitar Lesson', 'Night Drive', 'other'),
        ('Night Drive (Isolated Vocals)', 'Night Drive', 'other'),
        ('Night Drive (Snippet)', 'Night Drive', 'other'),
        ('Interview (Official Video)', 'Interview', 'video'),
        # Filmed on stage: still the song, as a live video.
        ('Night Drive (Live at Wembley)', 'Night Drive', 'live'),
        (
            'Kanonenfieber - Z-Vor! (Live at Summer Breeze 2025)',
            'Z-Vor!',
            'live',
        ),
        ('Der Maulwurf Live in Oberhausen', 'Der Maulwurf', 'live'),
        (
            'Kanonenfieber - Dicke Bertha (Live Musicvideo)',
            'Dicke Bertha',
            'live',
        ),
        (
            'Kanonenfieber - Die Schlacht bei Tannenberg '
            '(Live-Musicvideo at Rockharz)',
            'Die Schlacht bei Tannenberg',
            'live',
        ),
        (
            'Electric Callboy - NEON live in STUTTGART - TANZNEID WORLD TOUR '
            '(ON STAGE ONE SHOT)',
            'NEON',
            'live',
        ),
        # A live song's live video is a live video too...
        ('Night Drive (Live at Wembley)', 'Night Drive (Live)', 'live'),
        # ...but "Live" in the song's own name says nothing.
        ('Live Forever (Official Video)', 'Live Forever', 'video'),
        ('Live Forever (Live)', 'Live Forever', 'live'),
    ],
)
def test_a_title_says_what_a_video_shows(video_title, song_title, kind):
    assert music_video.title_kind(video_title, song_title) == kind


class _Json:
    def __init__(self, payload: Any, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self) -> Any:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def test_a_videos_own_title_is_read_from_youtube(monkeypatch):
    asked: list[tuple[str, Any]] = []

    def get(url: str, **kw: Any) -> _Json:
        asked.append((url, kw.get('params')))
        return _Json({'title': ' Nora Vale - Night Drive (Lyrics) '})

    monkeypatch.setattr(music_video.httpx, 'get', get)

    assert _youtube_title('abc-EFG_ijk') == 'Nora Vale - Night Drive (Lyrics)'
    assert asked == [
        (
            'https://www.youtube.com/oembed',
            {
                'format': 'json',
                'url': 'https://www.youtube.com/watch?v=abc-EFG_ijk',
            },
        )
    ]


@pytest.mark.parametrize(
    'reply',
    [
        _Json({'title': 'x'}, 401),  # embedding switched off
        _Json({'title': 'x'}, 404),
        _Json(ValueError('not JSON')),
        _Json(['not', 'an', 'object']),
        _Json({'title': None}),
        httpx.ConnectError('no route to host'),
    ],
)
def test_a_title_that_cannot_be_read_is_empty(monkeypatch, reply):
    def get(url: str, **_kw: Any) -> Any:
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(music_video.httpx, 'get', get)

    assert not _youtube_title('abcdefghijk')


@pytest.mark.parametrize('video_id', ['', 'short', '../../../etc', 'a' * 12])
def test_only_a_video_ids_title_is_asked_for(monkeypatch, video_id):
    monkeypatch.setattr(music_video.httpx, 'get', pytest.fail)

    assert not _youtube_title(video_id)


def _titled(monkeypatch: Any, titles: dict[str, str]) -> list[str]:
    """Fake the videos' own YouTube titles; the videos asked about."""

    asked: list[str] = []

    def youtube_title(video_id: str) -> str:
        asked.append(video_id)
        return titles.get(video_id, '')

    monkeypatch.setattr(music_video, 'youtube_title', youtube_title)
    return asked


# YouTube Music lists both under the song's plain name, as the artist's
# official music video: only the video's own title tells them apart.
LYRIC_ROW = _row(
    'Night Drive', vid='lyric_00001', seconds=200, videoType=OFFICIAL_TYPE
)
FILMED_ROW = _row(
    'Night Drive', vid='filmed_0001', seconds=215, videoType=OFFICIAL_TYPE
)
LYRIC_TITLE = 'Nora Vale - "Night Drive" (Official Lyric Video)'


def test_a_lyric_video_is_passed_over_for_the_music_video(monkeypatch):
    checked = _searched(monkeypatch, [LYRIC_ROW, FILMED_ROW])
    asked = _titled(monkeypatch, {'lyric_00001': LYRIC_TITLE})

    found = music_video.find_video(SONG)

    assert found['videoId'] == 'filmed_0001'
    assert found['kind'] == 'video'
    assert asked == ['lyric_00001', 'filmed_0001']
    # Its title settled it: no frames were fetched for the lyric video.
    assert checked == ['filmed_0001']


def test_a_song_with_only_a_lyric_video_has_no_music_video(monkeypatch):
    _searched(monkeypatch, [LYRIC_ROW])
    _titled(monkeypatch, {'lyric_00001': LYRIC_TITLE})

    assert music_video.find_video(SONG) is None


def test_a_lyric_video_is_taken_when_they_are_wanted(monkeypatch):
    checked = _searched(monkeypatch, [LYRIC_ROW])
    _titled(monkeypatch, {'lyric_00001': LYRIC_TITLE})

    found = music_video.find_video(SONG, lyric_videos=True)

    assert found['videoId'] == 'lyric_00001'
    assert found['kind'] == 'lyric'
    # A lyric video can be one picture too.
    assert checked == ['lyric_00001']


def test_the_music_video_still_comes_before_a_lyric_video(monkeypatch):
    _searched(monkeypatch, [LYRIC_ROW, FILMED_ROW])
    _titled(monkeypatch, {'lyric_00001': LYRIC_TITLE})

    found = music_video.find_video(SONG, lyric_videos=True)

    assert found['videoId'] == 'filmed_0001'
    assert found['kind'] == 'video'


def test_a_lyric_video_that_is_a_still_image_is_not_taken(monkeypatch):
    _searched(monkeypatch, [LYRIC_ROW], stills={'lyric_00001'})
    _titled(monkeypatch, {'lyric_00001': LYRIC_TITLE})

    assert music_video.find_video(SONG, lyric_videos=True) is None


@pytest.mark.parametrize('lyric_videos', [False, True])
def test_official_audio_is_never_a_music_video(monkeypatch, lyric_videos):
    checked = _searched(monkeypatch, [LYRIC_ROW])
    _titled(
        monkeypatch,
        {'lyric_00001': 'Nora Vale - "Night Drive" (Official Audio)'},
    )

    assert music_video.find_video(SONG, lyric_videos=lyric_videos) is None
    assert checked == []


def test_a_lyric_video_named_so_in_the_search_is_ranked_last(monkeypatch):
    rows = [
        _row('Night Drive (Lyric Video)', vid='lyric_00002', seconds=200),
        _row('Night Drive (Official Audio)', vid='audio_00001', seconds=200),
        _row('Night Drive', vid='fan_upload1', seconds=230),
    ]

    def ranked(**kw: Any) -> list[str]:
        return [
            row['videoId']
            for row in music_video.rank_videos(
                rows,
                title='Night Drive',
                artists=['Nora Vale'],
                duration=200,
                titles_match=providers.titles_match,
                artists_overlap=providers.artists_overlap,
                **kw,
            )
        ]

    assert ranked() == ['fan_upload1']
    assert ranked(lyric_videos=True) == ['fan_upload1', 'lyric_00002']

    _searched(monkeypatch, rows[:2])
    found = music_video.find_video(SONG, lyric_videos=True)
    assert found['videoId'] == 'lyric_00002'
    assert found['kind'] == 'lyric'


# ── Playthroughs and live videos ─────────────────────────────────────


def _ranked(rows: list[dict[str, Any]], **kw: Any) -> list[str]:
    return [
        row['videoId']
        for row in music_video.rank_videos(
            rows,
            title=kw.pop('title', 'Night Drive'),
            artists=['Nora Vale'],
            duration=200,
            titles_match=providers.titles_match,
            artists_overlap=providers.artists_overlap,
            **kw,
        )
    ]


def test_a_live_video_comes_after_the_music_video():
    rows = [
        _row(
            'Night Drive (Live at Wembley)',
            vid='live_000001',
            seconds=200,
            videoType=OFFICIAL_TYPE,
        ),
        _row('Night Drive (Lyric Video)', vid='lyric_00003', seconds=200),
        _row(
            'Night Drive (Official Video)',
            vid='filmed_0002',
            seconds=230,
            videoType=OFFICIAL_TYPE,
        ),
    ]

    assert _ranked(rows) == ['filmed_0002', 'live_000001']
    assert _ranked(rows, lyric_videos=True) == [
        'filmed_0002',
        'live_000001',
        'lyric_00003',
    ]
    # Only a live one: that is the song's video then.
    assert _pick(rows[:1])['videoId'] == 'live_000001'


@pytest.mark.parametrize(
    'title',
    [
        'Night Drive LIVE (Offenbach ON STAGE POV)',
        'Night Drive live in STUTTGART - WORLD TOUR (ON STAGE ONE SHOT)',
        'Night Drive (Live-Musicvideo at Rockharz)',
        'Night Drive Live in Oberhausen 2024',
    ],
)
def test_a_live_video_is_the_song_whatever_the_stage(title):
    assert _ranked([_row(title, vid='live_000002', seconds=210)]) == [
        'live_000002'
    ]


def test_a_live_song_takes_only_a_live_video():
    rows = [
        _row('Night Drive (Live)', vid='live_000003', seconds=200),
        _row('Night Drive', vid='studio_0001', seconds=200),
    ]

    assert _ranked(rows, title='Night Drive (Live)') == ['live_000003']


def test_another_take_filmed_live_is_still_another_version():
    rows = [_row('Night Drive (Acoustic Live)', vid='acoustic_01')]

    assert _ranked(rows) == []


SONG_DE = {
    'name': 'Meine Lieben',
    'artists': ['Kanonenfieber'],
    'duration': 270,
}


def test_a_playthrough_named_so_on_youtube_is_passed_over(monkeypatch):
    # YouTube Music lists the drum playthrough under the song's plain
    # name, as the artist's music video, nearer the song's length than
    # the lyric video, which it lists likewise.
    rows = [
        _row(
            'Meine Lieben',
            vid='6KmlC4DGLMo',
            seconds=272,
            artist='Kanonenfieber',
            videoType=OFFICIAL_TYPE,
        ),
        _row(
            'Meine Lieben',
            vid='Q8blCOFqdVo',
            seconds=290,
            artist='Kanonenfieber',
            videoType=OFFICIAL_TYPE,
        ),
    ]
    checked = _searched(monkeypatch, rows)
    _titled(
        monkeypatch,
        {
            '6KmlC4DGLMo': 'Kanonenfieber - Meine Lieben Drum Playthrough',
            'Q8blCOFqdVo': 'Kanonenfieber - Meine Lieben (Lyric Video)',
        },
    )

    assert music_video.find_video(SONG_DE) is None
    found = music_video.find_video(SONG_DE, lyric_videos=True)
    assert found['videoId'] == 'Q8blCOFqdVo'
    assert found['kind'] == 'lyric'
    # Its title settled it: no frames were fetched for the playthrough.
    assert '6KmlC4DGLMo' not in checked


def test_a_live_video_named_so_on_youtube_waits_for_the_music_video(
    monkeypatch,
):
    live = _row(
        'Night Drive', vid='live_000004', seconds=200, videoType=OFFICIAL_TYPE
    )
    _searched(monkeypatch, [live, FILMED_ROW])
    _titled(monkeypatch, {'live_000004': 'Night Drive (Live at Wembley)'})

    found = music_video.find_video(SONG)
    assert found['videoId'] == 'filmed_0001'
    assert found['kind'] == 'video'


def test_a_live_video_is_taken_when_there_is_no_music_video(monkeypatch):
    live = _row(
        'Night Drive', vid='live_000004', seconds=200, videoType=OFFICIAL_TYPE
    )
    _searched(monkeypatch, [LYRIC_ROW, live])
    _titled(
        monkeypatch,
        {
            'lyric_00001': LYRIC_TITLE,
            'live_000004': 'Nora Vale - Night Drive (Live Musicvideo)',
        },
    )

    # Before a lyric video too, when those are wanted.
    for lyric_videos in (False, True):
        found = music_video.find_video(SONG, lyric_videos=lyric_videos)
        assert found['videoId'] == 'live_000004'
        assert found['kind'] == 'live'


def test_a_live_songs_live_video_is_named_live(monkeypatch):
    rows = [_row('Night Drive (Live)', vid='live_000003', seconds=200)]
    _searched(monkeypatch, rows)
    _titled(monkeypatch, {'live_000003': 'Night Drive (Live at Wembley)'})

    found = music_video.find_video({**SONG, 'name': 'Night Drive (Live)'})
    assert found['videoId'] == 'live_000003'
    assert found['kind'] == 'live'


def test_a_band_called_live_makes_no_live_video(monkeypatch):
    rows = [
        _row(
            'Lightning Crashes',
            vid='crashes_001',
            seconds=200,
            artist='Live',
            videoType=OFFICIAL_TYPE,
        )
    ]
    _searched(monkeypatch, rows)
    _titled(
        monkeypatch,
        {'crashes_001': 'Live - Lightning Crashes (Official Music Video)'},
    )

    found = music_video.find_video({
        'name': 'Lightning Crashes',
        'artists': ['Live'],
        'duration': 200,
    })
    assert found['kind'] == 'video'


def test_a_found_live_video_stays_one(tmp_path):
    found = music_video.found_video({**FILMED_ROW, 'kind': 'live'}, SONG)
    assert found['kind'] == 'live'

    store = MusicVideos(tmp_path / 'lib.db')
    store.remember_find('a.mp3', found)
    assert store.find('a.mp3')['kind'] == 'live'


@pytest.mark.parametrize(
    ('video_title', 'reason'),
    [
        (
            'Kanonenfieber - Meine Lieben Drum Playthrough',
            'The video is about the song, not its music video',
        ),
        (
            'Meine Lieben (Official Audio)',
            'The video is only the song with a picture',
        ),
        ('Meine Lieben (Live at Summer Breeze 2025)', ''),
    ],
)
def test_a_list_made_under_older_rules_is_checked_again(video_title, reason):
    find = {
        'video_id': '6KmlC4DGLMo',
        'video_title': video_title,
        'video_artist': 'Kanonenfieber',
        'seconds': 280,
        'official': True,
        'song_title': 'Meine Lieben',
        'song_artist': 'Kanonenfieber',
    }
    song = {'name': 'Meine Lieben', 'artist': 'Kanonenfieber', 'duration': 270}

    assert music_video.find_mismatch(find, song) == reason


def test_what_a_saved_videos_title_says_is_kept_with_it(tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    for name, video_id in (
        ('a', 'aaaaaaaaaaa'),
        ('b', 'bbbbbbbbbbb'),
        ('c', 'ccccccccccc'),
        ('d', 'ddddddddddd'),
    ):
        store.set(f'{name}.mp3', f'{name}-video.mp4', video_id)
    store.review('a.mp3', 'other', 'Night Drive Drum Playthrough')
    store.review('b.mp3', 'live', 'Night Drive (Live at Wembley)')
    store.review('c.mp3', 'audio', 'Night Drive (Official Audio)')

    # Not the song's video: listed for a look. A live one is named.
    assert store.flagged() == [
        {
            'file': 'a.mp3',
            'video': 'a-video.mp4',
            'video_id': 'aaaaaaaaaaa',
            'video_title': 'Night Drive Drum Playthrough',
            'kind': 'other',
        },
        {
            'file': 'c.mp3',
            'video': 'c-video.mp4',
            'video_id': 'ccccccccccc',
            'video_title': 'Night Drive (Official Audio)',
            'kind': 'audio',
        },
    ]
    assert store.count_flagged() == 2
    assert {row['file']: row['kind'] for row in store.all()} == {
        'a.mp3': 'other',
        'b.mp3': 'live',
        'c.mp3': 'audio',
        'd.mp3': '',
    }

    # Kept as it is: off the list, until another video takes its place.
    assert store.keep(['c.mp3', 'b.mp3', 'gone.mp3']) == 1
    assert [row['file'] for row in store.flagged()] == ['a.mp3']
    store.set('a.mp3', 'a-video.mkv', 'eeeeeeeeeee')
    assert store.count_flagged() == 0
    assert not {row['file']: row['kind'] for row in store.all()}['a.mp3']


def test_saved_videos_from_before_the_check_still_open(tmp_path):
    path = tmp_path / 'lib.db'
    with sqlite3.connect(path) as db:
        db.execute("""
            CREATE TABLE music_videos (
                file TEXT PRIMARY KEY,
                video TEXT NOT NULL,
                video_id TEXT NOT NULL DEFAULT '',
                added_at TEXT NOT NULL,
                crop TEXT NOT NULL DEFAULT ''
            )
        """)
        db.execute(
            'INSERT INTO music_videos VALUES '
            "('a.mp3', 'a-video.mp4', 'aaaaaaaaaaa', '2026-01-01', '')"
        )

    store = MusicVideos(path)

    assert not store.all()[0]['kind']
    assert store.count_flagged() == 0
    store.review('a.mp3', 'audio', 'Night Drive (Official Audio)')
    assert store.count_flagged() == 1


def test_a_found_video_says_when_it_is_a_lyric_video(tmp_path):
    found = music_video.found_video({**LYRIC_ROW, 'kind': 'lyric'}, SONG)
    assert found['kind'] == 'lyric'
    assert music_video.found_video(FILMED_ROW, SONG)['kind'] == 'video'

    store = MusicVideos(tmp_path / 'lib.db')
    store.remember_find('a.mp3', found)
    store.remember_find('b.mp3', FIND)
    assert store.find('a.mp3')['kind'] == 'lyric'
    assert [row['kind'] for row in store.finds()] == ['lyric', 'video']


def test_a_list_from_before_kinds_were_told_apart_still_opens(tmp_path):
    path = tmp_path / 'lib.db'
    with sqlite3.connect(path) as db:
        db.execute("""
            CREATE TABLE music_video_finds (
                file TEXT PRIMARY KEY,
                video_id TEXT NOT NULL,
                video_title TEXT NOT NULL DEFAULT '',
                video_artist TEXT NOT NULL DEFAULT '',
                seconds INTEGER NOT NULL DEFAULT 0,
                official INTEGER NOT NULL DEFAULT 0,
                song_title TEXT NOT NULL DEFAULT '',
                song_artist TEXT NOT NULL DEFAULT '',
                found_at TEXT NOT NULL
            )
        """)
        db.execute(
            'INSERT INTO music_video_finds (file, video_id, found_at) '
            "VALUES ('old.mp3', 'abcdefghijk', '2026-12-16T23:00:00+00:00')"
        )

    store = MusicVideos(path)

    assert store.find('old.mp3')['kind'] == 'video'
    store.remember_find('new.mp3', {**FIND, 'kind': 'lyric'})
    assert store.find('new.mp3')['kind'] == 'lyric'


def test_the_lyric_video_setting_reaches_the_search(tmp_path, monkeypatch):
    asked: list[bool] = []

    def find_video(song: dict[str, Any], **kw: Any) -> None:
        asked.append(kw.get('lyric_videos'))

    monkeypatch.setattr(music_video, 'find_video', find_video)
    track = tmp_path / 'a.mp3'
    track.write_bytes(b'audio')
    for settings in ({}, {'music_video_lyric_videos': True}):
        music_video.fetch_for_track(
            song=SONG,
            stored='a.mp3',
            full=track,
            downloader=_downloader(),
            store=MusicVideos(tmp_path / 'lib.db'),
            settings=settings,
            stored_of=lambda path: path.name,
        )

    assert asked == [False, True]


# ── Only for some artists ────────────────────────────────────────────


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        (None, []),
        ('', []),
        (
            ['  Nora Vale ', 'nora vale', '', 'Kite & Co'],
            ['Nora Vale', 'Kite & Co'],
        ),
        (
            'Nora Vale; Earth, Wind & Fire;;',
            ['Nora Vale', 'Earth, Wind & Fire'],
        ),
        ('Nora Vale\nKite & Co', ['Nora Vale', 'Kite & Co']),
        ([7, None, {'name': 'x'}], []),
        ({'not': 'a list'}, []),
    ],
)
def test_the_artist_list_is_tidied(value, expected):
    assert music_video.clean_artists(value) == expected


def test_no_artist_list_means_every_artist():
    assert music_video.artist_wanted([], SONG)
    assert music_video.artist_wanted(None, {})


@pytest.mark.parametrize(
    ('song', 'wanted'),
    [
        ({'artists': ['Nora Vale', 'Kite & Co']}, True),
        ({'artists': ['Kite & Co'], 'album_artist': 'NORA VALE'}, True),
        # A file's artist tag, joined the way Downtify writes it.
        ({'artist': 'Kite & Co; Nora Vale'}, True),
        ({'artist': 'Kite & Co, Nora Vale'}, True),
        ({'artist': 'Kite & Co'}, False),
        ({'artists': ['Nora Valentine']}, False),
        ({}, False),
    ],
)
def test_a_song_is_wanted_when_one_of_its_artists_is_listed(song, wanted):
    assert music_video.artist_wanted(['nora vale'], song) is wanted


def test_scheduling_follows_the_artist_list(monkeypatch, library):
    submitted: list[Any] = []
    monkeypatch.setattr(
        music_video,
        'executor',
        lambda: MagicMock(submit=lambda *a: submitted.append(a)),
    )
    monkeypatch.setattr(
        app_state.state,
        'settings',
        {'download_music_videos': True, 'music_video_artists': ['Kite & Co']},
    )

    assert download_service.schedule_music_video(SONG, 'a.mp3') is False
    # A video picked by hand on the search page is not held back.
    picked = {**SONG, 'music_video_id': 'abcdefghijk'}
    assert download_service.schedule_music_video(picked, 'a.mp3') is True
    app_state.state.settings['music_video_artists'] = ['NORA VALE']
    assert download_service.schedule_music_video(SONG, 'a.mp3') is True
    assert len(submitted) == 2


def test_every_kind_and_every_artist_by_default():
    assert app_settings.DEFAULT_SETTINGS['music_video_lyric_videos'] is False
    assert app_settings.DEFAULT_SETTINGS['music_video_artists'] == []


# ── How tall a video is saved (music_video_quality) ─────────────────────


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        ('720', '720'),
        ('1080', '1080'),
        ('1440', '1440'),
        ('2160', '2160'),
        ('best', 'best'),
        (' BEST ', 'best'),
        (2160, '2160'),
        ('1080p', '1080'),
        ('4k', '1080'),
        ('', '1080'),
        (None, '1080'),
        (True, '1080'),
    ],
)
def test_the_quality_setting_is_tidied(value, expected):
    assert music_video.clean_quality(value) == expected


def test_videos_are_1080p_unless_asked_otherwise():
    assert app_settings.DEFAULT_SETTINGS['music_video_quality'] == '1080'
    assert music_video.DEFAULT_QUALITY == '1080'


def _stream(format_id: str, height: int, vcodec: str, **more: Any) -> dict:
    return {
        'format_id': format_id,
        'url': f'https://video.test/{format_id}',
        'ext': 'webm' if vcodec.startswith('vp') else 'mp4',
        'vcodec': vcodec,
        'acodec': 'none',
        'height': height,
        'width': height * 16 // 9,
        'fps': 25,
        'dynamic_range': 'SDR',
        'protocol': 'https',
        **more,
    }


def _sound(format_id: str, ext: str, acodec: str, abr: int) -> dict:
    return {
        'format_id': format_id,
        'url': f'https://video.test/{format_id}',
        'ext': ext,
        'vcodec': 'none',
        'acodec': acodec,
        'abr': abr,
        'protocol': 'https',
    }


#: What YouTube has for a video uploaded in 4K: H.264 up to 1080p, VP9
#: all the way up (with an HDR twin), sound as AAC and as Opus.
_UP_TO_4K = [
    _stream('avc-720', 720, 'avc1.64001F'),
    _stream('avc-1080', 1080, 'avc1.640028'),
    _stream('vp9-1080', 1080, 'vp09.00.40.08'),
    _stream('vp9-1440', 1440, 'vp09.00.50.08'),
    _stream('vp9-2160', 2160, 'vp09.00.51.08'),
    _stream('vp9-2160-hdr', 2160, 'vp09.02.51.10', dynamic_range='HDR10'),
    _sound('aac', 'm4a', 'mp4a.40.2', 128),
    _sound('opus', 'webm', 'opus', 160),
]


def _picked(quality: str, formats: list[dict]) -> list[str]:
    """The streams yt-dlp's own selection takes with the options a video
    of *quality* is downloaded with (nothing is downloaded)."""

    opts = music_video.ydl_video_options(
        {'quiet': True, 'no_warnings': True}, 'mp4', quality
    )
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.process_video_result(
            {
                'id': 'abc123def45',
                'title': 'Night Drive',
                'extractor': 'youtube',
                'extractor_key': 'Youtube',
                'webpage_url': 'https://video.test/watch',
                'formats': [dict(row) for row in formats],
            },
            download=False,
        )
    return [row['format_id'] for row in info['requested_formats']]


@pytest.mark.parametrize(
    ('quality', 'expected'),
    [
        ('720', ['avc-720', 'aac']),
        ('1080', ['avc-1080', 'aac']),
        ('1440', ['vp9-1440', 'aac']),
        ('2160', ['vp9-2160', 'aac']),
        ('best', ['vp9-2160', 'aac']),
    ],
)
def test_the_quality_decides_which_picture_is_taken(quality, expected):
    assert _picked(quality, _UP_TO_4K) == expected


def test_a_video_that_ends_at_1080p_stays_h264_at_the_best_quality():
    # The tallest picture wins; at the same height the one every player
    # shows does.
    formats = [row for row in _UP_TO_4K if row.get('height', 0) <= 1080]

    assert _picked('best', formats) == ['avc-1080', 'aac']
    assert _picked('2160', formats) == ['avc-1080', 'aac']


def test_the_default_quality_asks_yt_dlp_exactly_as_before():
    base = {'outtmpl': 'x', 'postprocessors': [{'key': 'FFmpegMetadata'}]}

    assert music_video.ydl_video_options(
        base, 'mp4'
    ) == music_video.ydl_video_options(base, 'mp4', '1080')
    opts = music_video.ydl_video_options(base, 'mkv', '1080')
    assert opts['format'] == (
        'bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/'
        'b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b[height<=1080]/b'
    )
    assert opts['merge_output_format'] == 'mkv'
    assert 'format_sort' not in opts
    assert 'postprocessors' not in opts


def test_best_quality_has_no_height_limit():
    opts = music_video.ydl_video_options({'outtmpl': 'x'}, 'mp4', 'best')

    assert opts['format'] == 'bv*+ba[ext=m4a]/bv*+ba/b'


def test_above_1080p_the_last_resort_is_any_video():
    opts = music_video.ydl_video_options({'outtmpl': 'x'}, 'mp4', '2160')

    assert opts['format'] == (
        'bv*[height<=2160]+ba[ext=m4a]/bv*[height<=2160]+ba/b[height<=2160]/b'
    )


def _fetch_with(settings: dict[str, Any], tmp_path, monkeypatch) -> dict:
    folder = tmp_path / 'Nora Vale'
    folder.mkdir(parents=True)
    track = folder / 'Night Drive.mp3'
    track.write_bytes(b'audio')
    _FakeYDL.seen.clear()
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(music_video, 'detect_crop', lambda path: None)
    monkeypatch.setattr(
        music_video, 'find_video', lambda song, **_kw: {'videoId': 'abc123'}
    )
    music_video.fetch_for_track(
        song=SONG,
        stored='Nora Vale/Night Drive.mp3',
        full=track,
        downloader=_downloader(),
        store=MusicVideos(tmp_path / 'lib.db'),
        settings=settings,
        stored_of=lambda path: str(path.relative_to(tmp_path)),
    )
    return _FakeYDL.seen[0]


def test_the_quality_setting_reaches_a_songs_video(tmp_path, monkeypatch):
    opts = _fetch_with({'music_video_quality': '2160'}, tmp_path, monkeypatch)

    assert 'height<=2160' in opts['format']


def test_a_video_picked_by_hand_follows_the_quality_setting(
    tmp_path, monkeypatch
):
    track = tmp_path / 'a.mp3'
    track.write_bytes(b'audio')
    _FakeYDL.seen.clear()
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(music_video, 'detect_crop', lambda path: None)

    music_video.fetch_chosen(
        video_id='newnewnewne',
        song={'name': 'Night Drive'},
        stored='a.mp3',
        full=track,
        downloader=_downloader(),
        store=MusicVideos(tmp_path / 'lib.db'),
        settings={'music_video_quality': 'best'},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=lambda video: None,
    )

    assert 'height' not in _FakeYDL.seen[0]['format']


@pytest.fixture
def settings_client(tmp_path, monkeypatch):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html>Downtify</html>')
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', tmp_path / 'downloads')
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path / 'data')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    for name in ('auth', 'activity', 'identity', 'downloader', 'settings'):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name)
        )
    client = TestClient(web_app.build_app(), base_url='http://testserver')
    response = client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    assert response.status_code == 200, response.text
    return client


@pytest.mark.parametrize(
    ('sent', 'kept'),
    [('best', 'best'), ('2160', '2160'), (1440, '1440'), ('8k', '1080')],
)
def test_saving_the_quality_keeps_only_a_known_one(
    settings_client, sent, kept
):
    saved = settings_client.post(
        '/api/settings/update', json={'music_video_quality': sent}
    )

    assert saved.status_code == 200, saved.text
    assert app_state.state.settings['music_video_quality'] == kept
    assert (
        settings_client.get('/api/settings').json()['music_video_quality']
        == kept
    )


@pytest.mark.parametrize(
    ('sent', 'kept'),
    [('download', 'download'), ('link', 'link'), ('copy', 'link')],
)
def test_saving_how_a_shared_video_is_saved_keeps_a_known_choice(
    settings_client, sent, kept
):
    saved = settings_client.post(
        '/api/settings/update', json={'music_video_shared': sent}
    )

    assert saved.status_code == 200, saved.text
    assert app_state.state.settings['music_video_shared'] == kept
    assert (
        settings_client.get('/api/settings').json()['music_video_shared']
        == kept
    )


# ── Another version of the song, or another length ──────────────────


@pytest.mark.parametrize(
    ('song', 'video'),
    [
        # Found on a real library's list, each with the wrong video.
        ('Zeit (RMX by Robot Koch)', 'Zeit'),
        ('Adieu (RMX by Andrea Marino)', 'Adieu'),
        ('Mein Herz brennt (Boys Noize RMX)', 'Mein Herz brennt'),
        ('Mutter (Vocoder Mix)', 'Mutter'),
        ('Spiel mit mir (2023 Mix)', 'Spiel mit mir'),
        ('Komm mit', 'dArtagnan - Komm mit (Original & Unheilig Rmx)'),
        (
            'A LIGHT THAT NEVER COMES',
            'A LIGHT THAT NEVER COMES (Rick Rubin Reboot)',
        ),
        ('Memento Mori (Intrumental)', 'Memento Mori'),
        (
            'Rausch der Barbarei feat. Hämatom',
            'Rausch der Barbarei (Intrumental)',
        ),
        ('My Will Be Done (Instrumental Version)', 'My Will Be Done'),
        ('Supernova [Bonus track] (Piano Version)', 'Supernova'),
        ('Was ihr wollt (Akustik Version)', 'Was ihr wollt'),
        ('Nebelmeer', 'dArtagnan - Nebelmeer (Akustisch)'),
        ('Amen & Attack (Orchestral Version)', 'Amen & Attack'),
        ('Sermon of Swords', 'Sermon of Swords (Orchestral Version)'),
        ('Race to the Sea (Symphonic Version)', 'Race to the Sea'),
        ('The Emptiness Machine (A Cappella)', 'The Emptiness Machine'),
        ('LOST IN THE ECHO (Acapella)', 'LOST IN THE ECHO'),
        ('Ready for War (Slowed & Reverbed)', 'Ready for War'),
        ('Stossgebet (Live at Wacken 2019)', 'Stossgebet'),
        ('Night Drive', 'Night Drive (Live)'),
        ('Night Drive (Demo)', 'Night Drive'),
        # A version with a name of its own is one too.
        ('Christmas Truce', 'Christmas Truce (History Edition)'),
        ('Feuerkind (Nackt III Version)', 'Feuerkind'),
        ('Night Drive (English Version)', 'Night Drive'),
        ('Night Drive', 'Night Drive - Black Metal Version'),
    ],
)
def test_another_version_of_the_song_is_not_its_video(song, video):
    assert music_video.other_version(video, song)


@pytest.mark.parametrize(
    ('song', 'video'),
    [
        ('Night Drive', 'Night Drive'),
        ('Night Drive', 'Night Drive (Official Music Video)'),
        (
            'Stossgebet (Live at Wacken 2019)',
            'Stossgebet (Live at Wacken 2019)',
        ),
        (
            'Wollt ihr das Bett in Flammen sehen (Live)',
            'Wollt ihr das Bett in Flammen Sehen (Live)',
        ),
        # Another pressing, cut or credit of the same recording.
        ('Benzin (Single Version)', 'Benzin'),
        ('Mein Land', 'Mein Land (Single Version)'),
        ('Best Day (Radio Edit)', 'Best Day (feat. Sido)'),
        ('Night Drive (Radio Mix)', 'Night Drive'),
        ('Night Drive (Remastered 2011)', 'Night Drive'),
        ('Night Drive (2011 Remaster)', 'Night Drive'),
        ('Darkenguard (Extended Version)', 'Darkenguard'),
        ('Night Drive (Deluxe Edition)', 'Night Drive'),
        ('The Catalyst (feat. DJ Endorphin)', 'The Catalyst'),
        ('Rausch der Barbarei feat. Hämatom', 'Rausch der Barbarei'),
        # The same named version on both sides.
        (
            'SGFRD Dragonslayer (English Version)',
            'SGFRD Dragonslayer (English Version)',
        ),
        (
            'Lady Of The Dark (History Edition)',
            'Lady of the Dark (History Edition)',
        ),
        ('Amen & Attack (Orchestral Version)', 'Amen & Attack (Orchestral)'),
        ('Night Drive (Re-Mix)', 'Night Drive (Remix)'),
        # A word of the song's own name is no version.
        ('Mixtape', 'Mixtape'),
        ('Live Forever', 'Live Forever'),
        ('Piano Man', 'Piano Man'),
    ],
)
def test_the_same_version_written_differently_still_matches(song, video):
    assert not music_video.other_version(video, song)


@pytest.mark.parametrize(
    ('video', 'song', 'artist'),
    [
        (
            'Little Mix - Shout Out to My Ex',
            'Shout Out to My Ex',
            'Little Mix',
        ),
        (
            'Electric Light Orchestra - Mr. Blue Sky',
            'Mr. Blue Sky',
            'Electric Light Orchestra',
        ),
        ('Live - Lightning Crashes', 'Lightning Crashes', 'Live'),
    ],
)
def test_an_artist_named_like_a_version_is_no_version(video, song, artist):
    assert not music_video.other_version(video, song, names=[artist])
    # Read as a version without knowing whose it is.
    assert music_video.other_version(video, song)


# YouTube Music lists a video under its album's edition when the
# uploader's own title names none ("(History Edition)", "(Gold
# Edition)"): the listing, the song, the video's own YouTube title.
LISTED_ONLY = [
    (
        'Hellfighters (History Edition)',
        'Hellfighters',
        'SABATON - Hellfighters (Official Lyric Video)',
    ),
    (
        'The Unkillable Soldier (History Edition)',
        'The Unkillable Soldier',
        'SABATON - The Unkillable Soldier (Official Music Video)',
    ),
    (
        'Christmas Truce (History Edition)',
        'Christmas Truce',
        'SABATON - Christmas Truce (Official Music Video)',
    ),
    (
        'Night Drive (Gold Edition)',
        'Night Drive',
        'Nora Vale - Night Drive (Official Video)',
    ),
    (
        'Night Drive - Kanonenfest Version',
        'Night Drive',
        'Nora Vale - Night Drive [Official Video]',
    ),
]


@pytest.mark.parametrize(('listed', 'song', 'youtube'), LISTED_ONLY)
def test_a_version_only_the_listing_names_is_no_other_version(
    listed, song, youtube
):
    names = ['Sabaton', 'Nora Vale']
    # By the listing alone it is one, as before.
    assert music_video.another_take(listed, song, names=names)
    assert not music_video.listed_as_another_take(
        listed, song, youtube, names=names
    )


@pytest.mark.parametrize(
    ('listed', 'song', 'youtube'),
    [
        # The uploader names the version too.
        (
            'Night Drive (English Version)',
            'Night Drive',
            'Nora Vale - Night Drive (English Version) [Official Video]',
        ),
        (
            'Race to the Sea (Symphonic Version)',
            'Race to the Sea',
            'Race to the Sea (Symphonic Version)',
        ),
        ('Zeit (RMX by Robot Koch)', 'Zeit', 'Zeit (RMX by Robot Koch)'),
        # The song is another version than the video says it is.
        (
            'Night Drive',
            'Night Drive (Demo)',
            'Nora Vale - Night Drive (Official Video)',
        ),
        # Its YouTube title can't be read: the listing decides.
        ('Hellfighters (History Edition)', 'Hellfighters', ''),
    ],
)
def test_a_version_the_uploader_names_too_is_another_one(
    listed, song, youtube
):
    assert music_video.listed_as_another_take(
        listed, song, youtube, names=['Nora Vale']
    )


def test_a_song_of_the_edition_the_listing_names_keeps_its_video():
    # The edition's own track is listed under it, as before; the
    # uploader's plain title doesn't make it another version.
    assert not music_video.listed_as_another_take(
        'Hellfighters (History Edition)',
        'Hellfighters (History Edition)',
        'SABATON - Hellfighters (Official Lyric Video)',
        names=['Sabaton'],
    )


def test_a_story_video_is_about_the_song():
    assert (
        music_video.title_kind(
            'SABATON - Lady of the Dark (Animated Story Video)',
            'Lady of the Dark',
            names=['Sabaton'],
        )
        == music_video.KIND_OTHER
    )


def test_the_search_asks_youtube_before_leaving_out_a_listed_edition(
    monkeypatch,
):
    rows = [
        _row(
            'Hellfighters (History Edition)',
            vid='QoFy6mNtdpo',
            artist='Sabaton',
            seconds=207,
            videoType=OFFICIAL_TYPE,
        ),
        # Nearer the song's length, but its uploader names the edition
        # too.
        _row(
            'Hellfighters (Gold Edition)',
            vid='gold_000001',
            artist='Sabaton',
            seconds=206,
            videoType=OFFICIAL_TYPE,
        ),
        # Ruled out by its title before anyone is asked.
        _row(
            'Hellfighters (English Version)',
            vid='english_001',
            artist='Sabaton',
            seconds=206,
            videoType=OFFICIAL_TYPE,
        ),
    ]
    asked = _titled(
        monkeypatch,
        {
            'QoFy6mNtdpo': 'SABATON - Hellfighters (Official Music Video)',
            'gold_000001': 'SABATON - Hellfighters (Gold Edition)',
            'english_001': 'SABATON - Hellfighters (English Version)',
        },
    )
    _searched(monkeypatch, rows)

    found = music_video.find_video({
        'name': 'Hellfighters',
        'artists': ['Sabaton'],
        'duration': 206,
    })

    assert found['videoId'] == 'QoFy6mNtdpo'
    assert found['kind'] == music_video.KIND_VIDEO
    # Each video's title is read once, and only for a version the
    # listing names.
    assert sorted(asked) == ['QoFy6mNtdpo', 'gold_000001']
    # Without a way to ask, the listing decides, as before.
    assert (
        music_video.rank_videos(
            rows,
            title='Hellfighters',
            artists=['Sabaton'],
            duration=206,
            titles_match=providers.titles_match,
            artists_overlap=providers.artists_overlap,
        )
        == []
    )


def test_a_listed_edition_is_checked_against_the_uploaders_title():
    find = {
        **FIND,
        'video_title': 'Hellfighters (History Edition)',
        'video_artist': 'Sabaton',
        'song_artist': 'Sabaton',
        'seconds': 207,
    }
    song = {'name': 'Hellfighters', 'artist': 'Sabaton', 'duration': 206}

    assert music_video.find_mismatch(find, song) == music_video.ANOTHER_VERSION
    assert not music_video.find_mismatch(
        find, song, 'SABATON - Hellfighters (Official Lyric Video)'
    )
    assert (
        music_video.find_mismatch(
            find, song, 'SABATON - Hellfighters (History Edition)'
        )
        == music_video.ANOTHER_VERSION
    )


@pytest.mark.parametrize(
    ('song', 'video', 'official', 'fits'),
    [
        # Anyone's upload: the song's own length, give or take 30 s.
        (200, 200, False, True),
        (200, 230, False, True),
        (200, 231, False, False),
        (200, 170, False, True),
        (200, 169, False, False),
        # "Song by Song" talk about the song, 41 s shorter.
        (282, 241, False, False),
        # The artist's own: a single edit up to 45 s shorter, or a story
        # around the song up to twice as long and 45 s more.
        (269, 228, True, True),
        (322, 563, True, True),
        (200, 154, True, False),
        (200, 445, True, True),
        (200, 446, True, False),
        # A length that isn't known says nothing.
        (0, 300, False, True),
        (200, 0, False, True),
    ],
)
def test_how_far_the_video_may_be_from_the_songs_length(
    song, video, official, fits
):
    assert music_video.length_fits(song, video, official=official) is fits


def test_a_remix_gets_no_video_of_the_original():
    rows = [_row('Night Drive', vid='original_01', videoType=OFFICIAL_TYPE)]

    assert _pick(rows, title='Night Drive (Neon RMX)') is None
    assert _pick(rows, title='Night Drive (Piano Version)') is None
    assert _pick(rows)['videoId'] == 'original_01'


def test_a_song_gets_no_video_of_a_remix():
    rows = [
        _row(
            'Night Drive (Neon Rmx)',
            vid='remix_00001',
            videoType=OFFICIAL_TYPE,
        ),
        _row(
            'Night Drive (Akustisch)',
            vid='acoustic_01',
            videoType=OFFICIAL_TYPE,
        ),
        _row(
            'Night Drive (Orchestral Version)',
            vid='orchestra01',
            videoType=OFFICIAL_TYPE,
        ),
    ]

    assert _pick(rows) is None


def test_an_upload_not_by_the_artist_must_be_as_long_as_the_song():
    far = [_row('Night Drive', vid='fan_upload1', seconds=245)]
    official = [
        _row(
            'Night Drive',
            vid='official_01',
            seconds=245,
            videoType=OFFICIAL_TYPE,
        )
    ]

    assert _pick(far) is None
    assert _pick(official)['videoId'] == 'official_01'


def test_a_listed_video_is_checked_by_the_rules_in_force():
    remix = {**FIND, 'video_title': 'Zeit', 'seconds': 380}
    song = {'name': 'Zeit (RMX by Robot Koch)', 'duration': 283}
    assert music_video.find_mismatch(remix, song) == (
        'The video is another version of the song'
    )

    fan = {
        **FIND,
        'official': False,
        'seconds': 245,
        'video_title': 'Night Drive',
    }
    assert music_video.find_mismatch(fan, {**SONG, 'duration': 200}) == (
        'The video is 4:05 long, the song 3:20'
    )
    # The artist's own upload says "official" in its title when YouTube
    # Music doesn't type it so.
    titled = {**fan, 'video_title': 'Night Drive (Official Video)'}
    assert not music_video.find_mismatch(titled, {**SONG, 'duration': 200})
    german = {**fan, 'video_title': 'Night Drive (Offizielles Video)'}
    assert not music_video.find_mismatch(german, {**SONG, 'duration': 200})
    # Whose song it is doesn't count as a version.
    band = {
        **FIND,
        'video_title': 'Little Mix - Night Drive',
        'video_artist': 'Little Mix',
    }
    assert not music_video.find_mismatch(band, SONG)
    assert not music_video.find_mismatch(FIND, SONG)
    # The song's own title from its tags, else the one it was found for.
    assert not music_video.find_mismatch(remix, {'duration': 283})


def _migration_ddl() -> str:
    folder = Path(migration_versions.__file__).parent
    return '\n'.join(path.read_text() for path in sorted(folder.glob('0*.py')))


def test_postgres_gets_every_column_the_store_adds_on_sqlite():
    """SQLite stores add their columns themselves; PostgreSQL only has
    what the migrations make."""

    ddl = re.sub(r'\s+', ' ', _migration_ddl())
    created = re.search(
        r'CREATE TABLE IF NOT EXISTS music_videos \((.*?)\) ?"""', ddl
    )
    assert created is not None
    for column, _definition in music_video._SAVED_COLUMNS:
        assert re.search(rf'\b{column} ', created.group(1)) or re.search(
            rf'ALTER TABLE music_videos ADD COLUMN IF NOT EXISTS {column} ',
            ddl,
        ), column
