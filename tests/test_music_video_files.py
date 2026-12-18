"""Files for media servers next to a music video: the Kodi/Jellyfin
``.nfo``, the poster picture and the MP4's own tags."""

from __future__ import annotations

import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from mutagen.mp4 import MP4

from downtify.downloads.music_video_files import (
    NOT_TAGGED,
    TAG_FAILED,
    TAGGED,
    VideoInfo,
    nfo_xml,
    plex_name,
    remove_files,
    sidecars,
    tag_video,
    write_sidecars,
)

_JPEG = b'\xff\xd8\xff\xe0' + b'\x00' * 64 + b'\xff\xd9'

INFO = VideoInfo(
    title='Night Drive',
    artists=('Nora Vale', 'Ivo Brandt'),
    album='Harbor Lights',
    year='2021',
    kind='video',
    video_id='abc-EFG_ijk',
    seconds=212,
    genre='Synthwave',
)


def _root(info: VideoInfo) -> ET.Element:
    return ET.fromstring(nfo_xml(info).encode('utf-8'))


def _mp4(path: Path) -> Path:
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
            'testsrc=size=160x90:rate=5:duration=1',
            '-pix_fmt',
            'yuv420p',
            str(path),
        ],
        check=True,
    )
    return path


# ── .nfo ─────────────────────────────────────────────────────────────


def test_the_nfo_describes_the_music_video():
    root = _root(INFO)

    assert root.tag == 'musicvideo'
    assert root.findtext('title') == 'Night Drive'
    assert [a.text for a in root.findall('artist')] == [
        'Nora Vale',
        'Ivo Brandt',
    ]
    assert root.findtext('album') == 'Harbor Lights'
    assert root.findtext('year') == '2021'
    assert root.findtext('genre') == 'Synthwave'
    assert root.findtext('runtime') == '4'
    unique = root.find('uniqueid')
    assert unique is not None
    assert unique.text == 'abc-EFG_ijk'
    assert unique.get('type') == 'youtube'
    assert unique.get('default') == 'true'
    assert root.findall('tag') == []


def test_the_nfo_starts_with_an_xml_declaration():
    assert nfo_xml(INFO).startswith('<?xml version="1.0" encoding="UTF-8"')


@pytest.mark.parametrize(
    ('kind', 'tag'), [('live', 'Live'), ('lyric', 'Lyric video')]
)
def test_a_live_or_lyric_video_is_tagged_so(kind, tag):
    root = _root(VideoInfo(**{**INFO.__dict__, 'kind': kind}))
    assert [t.text for t in root.findall('tag')] == [tag]


@pytest.mark.parametrize('album', ['', 'unknown', 'Unknown'])
def test_no_album_is_left_out(album):
    root = _root(VideoInfo(**{**INFO.__dict__, 'album': album}))
    assert root.find('album') is None


def test_what_is_not_known_is_left_out():
    root = _root(
        VideoInfo(
            title='Night Drive',
            artists=('Nora Vale',),
            album='',
            year='',
            kind='',
            video_id='',
            seconds=0,
        )
    )
    assert [child.tag for child in root] == ['title', 'artist']


def test_write_sidecars_writes_the_nfo_and_the_poster(tmp_path):
    video = tmp_path / '03 - Night Drive-video.mkv'
    video.write_bytes(b'mkv')

    write_sidecars(video, INFO, b'poster')

    nfo, poster = sidecars(video)
    assert ET.fromstring(nfo.read_bytes()).findtext('title') == 'Night Drive'
    assert poster.read_bytes() == b'poster'
    assert video.read_bytes() == b'mkv'


def test_the_nfo_escapes_what_xml_would_choke_on():
    info = VideoInfo(**{
        **INFO.__dict__,
        'title': 'Rock & Roll <Live> "Edit"',
        'artists': ('Earth, Wind & Fire',),
    })
    root = _root(info)
    assert root.findtext('title') == 'Rock & Roll <Live> "Edit"'
    assert root.findtext('artist') == 'Earth, Wind & Fire'
    assert '&amp;' in nfo_xml(info)


# ── Names ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    'title',
    [
        'Night\x0bDrive\x07',
        # An undecodable file name, read as the title when the song has
        # none (os.fsdecode keeps its bytes as lone surrogates).
        'Nacht\udcfcDrive',
    ],
)
def test_the_nfo_stays_valid_xml_whatever_the_tags_hold(title):
    text = nfo_xml(VideoInfo(**{**INFO.__dict__, 'title': title}))

    body = text.encode('utf-8')
    assert ET.fromstring(body).find('title').text in {
        'NightDrive',
        'NachtDrive',
    }


def test_the_sidecars_sit_next_to_the_video():
    video = Path('/music/Nora Vale/Harbor/03 - Night Drive-video.mp4')
    assert sidecars(video) == (
        video.with_name('03 - Night Drive-video.nfo'),
        video.with_name('03 - Night Drive-video-poster.jpg'),
    )


@pytest.mark.parametrize(
    ('name', 'kind', 'expected'),
    [
        ('01 - A-video', 'live', '01 - A-live'),
        ('01 - A-video', 'lyric', '01 - A-lyrics'),
        ('01 - A-video', 'video', '01 - A-video'),
        ('01 - A-video', '', '01 - A-video'),
        ('01 - A-video', 'other', '01 - A-video'),
        ('Night Drive (clip)', 'live', 'Night Drive (clip)'),
    ],
)
def test_plex_names_a_live_or_lyric_video_by_its_kind(name, kind, expected):
    assert plex_name(name, kind) == expected


# ── MP4 tags ─────────────────────────────────────────────────────────


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_the_mp4_carries_the_songs_tags(tmp_path):
    video = _mp4(tmp_path / '03 - Night Drive-video.mp4')

    assert tag_video(video, INFO, _JPEG) == TAGGED

    tags = MP4(video).tags
    assert tags['©nam'] == ['Night Drive']
    assert tags['©ART'] == ['Nora Vale', 'Ivo Brandt']
    assert tags['©alb'] == ['Harbor Lights']
    assert tags['©day'] == ['2021']
    assert tags['©gen'] == ['Synthwave']
    assert tags['©cmt'] == ['https://www.youtube.com/watch?v=abc-EFG_ijk']
    assert bytes(tags['covr'][0]) == _JPEG


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_tagging_keeps_the_videos_date(tmp_path):
    video = _mp4(tmp_path / '03 - Night Drive-video.mp4')
    os.utime(video, (1_600_000_000, 1_600_000_000))

    tag_video(video, INFO, _JPEG)

    # Media servers list a video by its date: a retag isn't a new video.
    assert video.stat().st_mtime == 1_600_000_000


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_retagging_takes_away_what_the_song_no_longer_says(tmp_path):
    video = _mp4(tmp_path / '03 - Night Drive-video.mp4')
    tag_video(video, INFO, None)

    tag_video(
        video, VideoInfo(**{**INFO.__dict__, 'album': '', 'genre': ''}), None
    )

    tags = MP4(video).tags
    assert '©alb' not in tags
    assert '©gen' not in tags
    assert tags['©nam'] == ['Night Drive']


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_the_same_tags_again_leave_the_video_alone(tmp_path, monkeypatch):
    video = _mp4(tmp_path / '03 - Night Drive-video.mp4')
    tag_video(video, INFO, _JPEG)
    saves = []
    monkeypatch.setattr(MP4, 'save', lambda *a, **k: saves.append(a))

    # A song rewritten for its lyrics or loudness says the same: a big
    # video isn't rewritten for nothing.
    assert tag_video(video, INFO, _JPEG) == TAGGED
    assert saves == []
    tag_video(video, VideoInfo(**{**INFO.__dict__, 'year': '2022'}), _JPEG)
    assert len(saves) == 1


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_a_hard_linked_video_shares_its_tags(tmp_path):
    video = _mp4(tmp_path / 'a' / '01 - Night Drive-video.mp4')
    other = tmp_path / 'b' / '05 - Night Drive-video.mp4'
    other.parent.mkdir()
    os.link(video, other)

    tag_video(video, INFO, None, links=[other, video])

    assert os.stat(video).st_ino == os.stat(other).st_ino
    assert os.stat(video).st_nlink == 2
    assert MP4(other).tags['©nam'] == ['Night Drive']


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_tagging_writes_a_copy_and_puts_it_in_place(tmp_path):
    """mutagen moves the whole picture data of a "faststart" MP4 to make
    room for tags: done in the video itself, a crash halfway would leave
    it broken."""

    video = _mp4(tmp_path / '03 - Night Drive-video.mp4')
    before = os.stat(video).st_ino

    assert tag_video(video, INFO, _JPEG) == TAGGED

    assert os.stat(video).st_ino != before
    assert MP4(video).tags['©nam'] == ['Night Drive']
    assert sorted(p.name for p in tmp_path.iterdir()) == [video.name]


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_a_failed_tag_write_leaves_the_video_as_it_was(tmp_path, monkeypatch):
    video = _mp4(tmp_path / '03 - Night Drive-video.mp4')
    original = video.read_bytes()

    def refuse(self, *args, **kwargs):
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(MP4, 'save', refuse)

    assert tag_video(video, INFO, _JPEG) == TAG_FAILED
    assert video.read_bytes() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == [video.name]


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='needs ffmpeg')
def test_a_link_to_another_file_is_left_alone(tmp_path):
    video = _mp4(tmp_path / 'a' / '01 - Night Drive-video.mp4')
    other = _mp4(tmp_path / 'b' / '05 - Night Drive-video.mp4')
    other_bytes = other.read_bytes()

    tag_video(video, INFO, None, links=[other])

    assert other.read_bytes() == other_bytes


def test_an_mkv_gets_no_tags(tmp_path):
    video = tmp_path / '03 - Night Drive-video.mkv'
    video.write_bytes(b'\x1aE\xdf\xa3 not really')

    assert tag_video(video, INFO, _JPEG) == NOT_TAGGED
    assert video.read_bytes() == b'\x1aE\xdf\xa3 not really'


# ── Writing and removing ─────────────────────────────────────────────


def test_no_poster_takes_an_old_one_away(tmp_path):
    video = tmp_path / '03 - Night Drive-video.mkv'
    video.write_bytes(b'mkv')
    _, poster = sidecars(video)
    poster.write_bytes(b'old poster')

    write_sidecars(video, INFO, None)

    nfo, poster = sidecars(video)
    assert nfo.is_file()
    assert not poster.exists()


def test_the_same_sidecars_again_are_left_alone(tmp_path):
    video = tmp_path / '03 - Night Drive-video.mkv'
    video.write_bytes(b'mkv')
    write_sidecars(video, INFO, b'poster')
    for path in sidecars(video):
        os.utime(path, (1_600_000_000, 1_600_000_000))

    write_sidecars(video, INFO, b'poster')

    assert [p.stat().st_mtime for p in sidecars(video)] == [1_600_000_000] * 2
    write_sidecars(video, VideoInfo(**{**INFO.__dict__, 'year': '2022'}), None)
    nfo, poster = sidecars(video)
    assert nfo.stat().st_mtime != 1_600_000_000
    assert not poster.exists()


def test_the_sidecars_are_as_readable_as_any_other_file(tmp_path):
    video = tmp_path / '03 - Night Drive-video.mkv'
    video.write_bytes(b'mkv')
    old = os.umask(0o022)
    try:
        write_sidecars(video, INFO, b'poster')
    finally:
        os.umask(old)

    # A media server running as another user reads them, as the video.
    assert [p.stat().st_mode & 0o777 for p in sidecars(video)] == [0o644] * 2
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        '03 - Night Drive-video-poster.jpg',
        '03 - Night Drive-video.mkv',
        '03 - Night Drive-video.nfo',
    ]


def test_remove_files_takes_both_sidecars(tmp_path):
    video = tmp_path / '03 - Night Drive-video.mp4'
    nfo, poster = sidecars(video)
    nfo.write_text('<musicvideo/>')
    poster.write_bytes(b'poster')

    remove_files(video)

    assert not nfo.exists()
    assert not poster.exists()


def test_remove_files_minds_no_missing_sidecar(tmp_path):
    remove_files(tmp_path / '03 - Night Drive-video.mp4')
