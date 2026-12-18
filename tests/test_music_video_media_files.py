"""Files for media servers kept next to each saved music video
(services/downloads.write_media_files, music_video_media_files): written
when a video is saved, renamed for Plex by its kind, rewritten when the
song's tags change, and taken away with the video."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from mutagen.mp4 import MP4

from downtify.downloads import music_video
from downtify.downloads.downloader import embed_metadata
from downtify.downloads.music_video import MusicVideos
from downtify.downloads.music_video_files import (
    NOT_TAGGED,
    TAGGED,
    sidecars,
)
from downtify.library.catalog import LibraryContext
from downtify.library.delete import remove_music_video
from downtify.library.video_posters import VideoPosters
from downtify.services import downloads as download_service
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.web.routes import library_tools as library_tools_routes
from downtify.web.routes import settings as settings_routes

pytestmark = pytest.mark.skipif(
    shutil.which('ffmpeg') is None, reason='needs ffmpeg'
)

# A 1x1 JPEG (tests/test_audio_replace.py), the song's cover.
_JPEG = bytes.fromhex(
    'ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707'
    '070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c'
    '1c2837292c30313434341f27393d38323c2e333432ffc0000b080001000101011100'
    'ffc4001f0000010501010101010100000000000000000102030405060708090a0bff'
    'c400b5100002010303020403050504040000017d01020300041105122131410613'
    '516107227114328191a1082342b1c11552d1f02433627282090a161718191a2526'
    '2728292a3435363738393a434445464748494a535455565758595a636465666768'
    '696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7'
    'a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3'
    'e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbd3ffd9'
)
SONG = 'Nora Vale/Harbor Lights/03 - Night Drive.mp3'
VIDEO = 'Nora Vale/Harbor Lights/03 - Night Drive-video.mp4'
VIDEO_ID = 'abc-EFG_ijk'


def _ffmpeg(*args: str) -> None:
    subprocess.run(
        ['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', *args],
        check=True,
    )


def _song(path: Path, **tags: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ffmpeg(
        '-f',
        'lavfi',
        '-i',
        'sine=frequency=440:duration=1',
        '-c:a',
        'libmp3lame',
        '-b:a',
        '64k',
        str(path),
    )
    _tag(path, **tags)
    return path


def _tag(path: Path, **tags: Any) -> None:
    song = {
        'name': 'Night Drive',
        'artists': ['Nora Vale'],
        'album_name': 'Harbor Lights',
        'album_artist': 'Nora Vale',
        'year': '2021',
        'track_number': 3,
        **tags,
    }
    embed_metadata(path, song, download_cover=True, cover_bytes=_JPEG)


def _video(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ffmpeg(
        '-f',
        'lavfi',
        '-i',
        'testsrc=size=160x90:rate=5:duration=1',
        '-pix_fmt',
        'yuv420p',
        str(path),
    )
    return path


@pytest.fixture
def library(tmp_path: Path, monkeypatch: Any) -> SimpleNamespace:
    music = tmp_path / 'music'
    _song(music / SONG)
    _video(music / VIDEO)
    store = MusicVideos(tmp_path / 'lib.db')
    store.set(SONG, VIDEO, VIDEO_ID)
    store.review(SONG, 'video', 'Nora Vale - Night Drive (Official Video)')
    ctx = LibraryContext(download_dir=music, slskd_dir=None)
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    monkeypatch.setattr(
        app_state.state, 'settings', {'music_video_media_files': True}
    )
    monkeypatch.setattr(
        app_state.state,
        'video_posters',
        VideoPosters(tmp_path / 'posters', probe=music_video.probe),
    )
    asked: list[str] = []

    def youtube_title(video_id: str) -> str:
        asked.append(video_id)
        return ''

    monkeypatch.setattr(music_video, 'youtube_title', youtube_title)
    return SimpleNamespace(music=music, store=store, ctx=ctx, asked=asked)


def _nfo(video: Path) -> ET.Element:
    return ET.fromstring(sidecars(video)[0].read_bytes())


# ── The switch ───────────────────────────────────────────────────────


def test_the_files_are_off_by_default():
    assert app_settings.DEFAULT_SETTINGS['music_video_media_files'] is False


class _Payload:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def json(self) -> dict[str, Any]:
        return self._payload


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [(True, True), (False, False), ('true', False), (1, False)],
)
def test_only_a_real_yes_turns_the_files_on(monkeypatch, raw, expected):
    monkeypatch.setattr(
        app_state.state, 'settings', dict(app_settings.DEFAULT_SETTINGS)
    )
    monkeypatch.setattr(app_state.state, 'settings_path', None)

    result = asyncio.run(
        settings_routes.update_settings_endpoint(
            _Payload({'music_video_media_files': raw})
        )
    )

    assert result['music_video_media_files'] is expected


def test_nothing_is_written_with_the_switch_off(library):
    app_state.state.settings['music_video_media_files'] = False
    video = library.music / VIDEO

    assert not download_service.write_media_files(SONG)

    assert not any(path.exists() for path in sidecars(video))
    assert '©nam' not in (MP4(video).tags or {})


# ── What is written ──────────────────────────────────────────────────


def test_the_nfo_poster_and_tags_say_what_the_song_says(library):
    video = library.music / VIDEO

    assert download_service.write_media_files(SONG) == TAGGED

    root = _nfo(video)
    assert root.findtext('title') == 'Night Drive'
    assert [a.text for a in root.findall('artist')] == ['Nora Vale']
    assert root.findtext('album') == 'Harbor Lights'
    assert root.findtext('year') == '2021'
    assert root.findtext('runtime') == '1'
    assert root.findtext('uniqueid') == VIDEO_ID
    assert sidecars(video)[1].read_bytes()[:2] == b'\xff\xd8'
    tags = MP4(video).tags
    assert tags['©nam'] == ['Night Drive']
    assert tags['©alb'] == ['Harbor Lights']
    assert bytes(tags['covr'][0]) == _JPEG
    # Nothing asked of YouTube: the check said what the video is.
    assert library.asked == []


def test_a_song_without_a_video_gets_nothing(library):
    assert not download_service.write_media_files('Nora Vale/x.mp3')


def test_an_mkv_gets_its_nfo_but_no_tags(library):
    mkv = library.music / 'Nora Vale/Harbor Lights/03 - Night Drive-video.mkv'
    (library.music / VIDEO).rename(mkv)
    library.store.move(SONG, str(mkv.relative_to(library.music)))

    assert download_service.write_media_files(SONG) == NOT_TAGGED

    assert _nfo(mkv).findtext('title') == 'Night Drive'


def test_songs_sharing_one_video_each_name_their_own_album(library):
    other_song = 'Nora Vale/Night Drive - Single/01 - Night Drive.mp3'
    other_video = 'Nora Vale/Night Drive - Single/01 - Night Drive-video.mp4'
    _song(library.music / other_song, album_name='Night Drive - Single')
    os.link(library.music / VIDEO, library.music / other_video)
    library.store.set(other_song, other_video, VIDEO_ID)
    library.store.review(other_song, 'video', 'Night Drive (Official Video)')

    download_service.write_media_files(SONG)
    download_service.write_media_files(other_song)

    assert _nfo(library.music / VIDEO).findtext('album') == 'Harbor Lights'
    assert _nfo(library.music / other_video).findtext('album') == (
        'Night Drive - Single'
    )
    assert (library.music / VIDEO).samefile(library.music / other_video)


# ── Plex's names ─────────────────────────────────────────────────────


def test_a_live_video_is_renamed_for_plex(library):
    old = library.music / VIDEO
    download_service.write_media_files(SONG)
    assert old.exists()  # a plain video keeps its name

    library.store.review(SONG, 'live', 'Night Drive (Live at Harbor Hall)')
    assert download_service.write_media_files(SONG) == TAGGED

    live = old.with_name('03 - Night Drive-live.mp4')
    assert live.is_file()
    assert not old.exists()
    assert library.store.get(SONG) == (
        'Nora Vale/Harbor Lights/03 - Night Drive-live.mp4'
    )
    assert _nfo(live).findtext('tag') == 'Live'
    assert not any(path.exists() for path in sidecars(old))


def test_a_lyric_video_is_renamed_for_plex(library):
    library.store.review(SONG, 'lyric', 'Night Drive (Lyric Video)')

    download_service.write_media_files(SONG)

    assert library.store.get(SONG).endswith('03 - Night Drive-lyrics.mp4')


def test_a_name_of_ones_own_is_kept(library):
    app_state.state.settings['music_video_name'] = '{title} (clip)'
    library.store.review(SONG, 'live', 'Night Drive (Live at Harbor Hall)')

    download_service.write_media_files(SONG)

    assert library.store.get(SONG) == VIDEO


def test_a_video_not_yet_told_apart_is_asked_about_once(library, monkeypatch):
    library.store.review(SONG, '', '')
    asked: list[str] = []

    def youtube_title(video_id: str) -> str:
        # Asked with no file being written: other songs' writes go on.
        assert not download_service._MEDIA_FILES_LOCK.locked()
        asked.append(video_id)
        return 'Nora Vale - Night Drive (Live at Harbor Hall)'

    monkeypatch.setattr(music_video, 'youtube_title', youtube_title)

    download_service.write_media_files(SONG, ask=True)
    download_service.write_media_files(SONG, ask=True)

    assert asked == [VIDEO_ID]
    assert library.store.get(SONG).endswith('-live.mp4')
    assert [row['kind'] for row in library.store.all()] == ['live']


def test_a_tag_edit_never_asks_youtube(library):
    """YouTube may not answer (a private video, no connection): each tag
    edit asking again would wait for it, every time."""

    library.store.review(SONG, '', '')

    for _ in range(3):
        download_service.write_media_files(SONG)

    assert library.asked == []
    assert _nfo(library.music / VIDEO).findtext('title') == 'Night Drive'


def test_a_video_another_song_names_keeps_its_name(library):
    """Two songs of one name in a folder (an .opus and a .flac) can
    share one video file: renamed for one, the other would lose it."""

    twin = 'Nora Vale/Harbor Lights/03 - Night Drive.flac'
    (library.music / twin).write_bytes(b'fLaC')
    library.store.set(twin, VIDEO, VIDEO_ID)
    library.store.review(SONG, 'live', 'Night Drive (Live at Harbor Hall)')

    download_service.write_media_files(SONG)

    assert (library.music / VIDEO).is_file()
    assert library.store.get(SONG) == VIDEO
    assert library.store.get(twin) == VIDEO


# ── Kept up to date ──────────────────────────────────────────────────


def test_editing_the_songs_tags_rewrites_its_files(library):
    download_service.write_media_files(SONG)
    _tag(library.music / SONG, name='Night Drive (2024 Mix)')

    library_tools_routes.after_replacement(SONG, library.music / SONG)

    video = library.music / VIDEO
    assert _nfo(video).findtext('title') == 'Night Drive (2024 Mix)'
    assert MP4(video).tags['©nam'] == ['Night Drive (2024 Mix)']


def test_removing_the_video_takes_its_files(library):
    download_service.write_media_files(SONG)
    video = library.music / VIDEO

    assert remove_music_video(library.store, SONG, library.ctx) is True

    assert not video.exists()
    assert not any(path.exists() for path in sidecars(video))


def test_a_video_chosen_in_its_place_takes_the_old_ones_files(library):
    library.store.review(SONG, 'live', 'Night Drive (Live at Harbor Hall)')
    download_service.write_media_files(SONG)
    live = library.music / library.store.get(SONG)
    other_song = 'Nora Vale/Harbor Lights/04 - Low Tide.mp3'
    other_video = 'Nora Vale/Harbor Lights/04 - Low Tide-video.mp4'
    _song(library.music / other_song, name='Low Tide')
    _video(library.music / other_video)
    library.store.set(other_song, other_video, 'zyxwvutsrqp')

    music_video.fetch_chosen(
        video_id='zyxwvutsrqp',
        song={'name': 'Night Drive'},
        stored=SONG,
        full=library.music / SONG,
        downloader=None,
        store=library.store,
        settings={},
        stored_of=lambda path: str(path.relative_to(library.music)),
        resolve_video=lambda video: library.music / video,
    )

    assert library.store.get(SONG) == VIDEO
    assert not live.exists()
    assert not any(path.exists() for path in sidecars(live))


# ── Where it is called ───────────────────────────────────────────────


def _written(monkeypatch: Any) -> list[tuple[str, bool]]:
    written: list[tuple[str, bool]] = []
    monkeypatch.setattr(
        download_service,
        'write_media_files',
        lambda stored, ask=False: written.append((stored, ask)) or TAGGED,
    )
    return written


def test_a_video_saved_with_a_download_gets_its_files(library, monkeypatch):
    written = _written(monkeypatch)
    monkeypatch.setattr(app_state.state, 'downloader', object())
    monkeypatch.setattr(music_video, 'fetch_for_track', lambda **_kw: VIDEO)

    assert download_service._fetch_music_video({}, SONG) == VIDEO

    # Just saved: YouTube may be asked what it is.
    assert written == [(SONG, True)]


def test_no_video_saved_writes_nothing(library, monkeypatch):
    written = _written(monkeypatch)
    monkeypatch.setattr(app_state.state, 'downloader', object())
    monkeypatch.setattr(music_video, 'fetch_for_track', lambda **_kw: None)

    download_service._fetch_music_video({}, SONG)

    assert written == []


def test_a_video_chosen_by_hand_gets_its_files(library, monkeypatch):
    written = _written(monkeypatch)
    monkeypatch.setattr(app_state.state, 'upgrade_runner', None)

    download_service.note_chosen_video(
        SONG, VIDEO_ID, {'title': 'Night Drive', 'artist': 'Nora Vale'}
    )

    assert written == [(SONG, True)]


def test_a_tag_edit_writes_the_files_without_asking(library, monkeypatch):
    written = _written(monkeypatch)

    library_tools_routes.after_replacement(SONG, library.music / SONG)

    assert written == [(SONG, False)]


def test_a_failure_never_reaches_the_caller(library, monkeypatch):
    def broken(*_a: Any, **_kw: Any) -> None:
        raise OSError('disk gone')

    monkeypatch.setattr(download_service, 'read_audio_metadata', broken)

    assert not download_service.write_media_files(SONG)


# ── The live video beside the official one ───────────────────────────


def test_the_live_video_beside_gets_its_files_too(library):
    live = 'Nora Vale/Harbor Lights/03 - Night Drive-live.mp4'
    _video(library.music / live)
    store = library.store
    store.set(SONG, live, 'live0000001')
    store.review(SONG, 'live', 'Night Drive (Live at Harbor Hall)')
    store.demote(SONG, live)
    store.set(SONG, VIDEO, VIDEO_ID)
    store.review(SONG, 'video', 'Nora Vale - Night Drive (Official Video)')

    assert download_service.write_media_files(SONG) == TAGGED

    assert _nfo(library.music / VIDEO).findtext('tag') is None
    assert _nfo(library.music / live).findtext('tag') == 'Live'
    assert _nfo(library.music / live).findtext('uniqueid') == 'live0000001'
    assert MP4(library.music / live).tags['©nam'] == ['Night Drive']
    # Its name says what it is already: nothing renamed.
    assert store.extras(SONG)[0]['video'] == live
