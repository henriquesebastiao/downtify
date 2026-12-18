"""Files for media servers next to a saved music video.

Plex finds a song's music video by its name next to the track
(``<track>-video.mp4``, ``-live``, ``-lyrics``…), Jellyfin, Kodi and
Emby read a ``<video>.nfo`` (``<musicvideo>``) and a
``<video>-poster.jpg`` beside it, and players that only look inside the
file read the MP4's own tags. This module writes and removes those, and
nothing else: which song a video belongs to, and when to write, is up to
the caller (``services/downloads.write_media_files``: the tags first, as they
change the file the poster is taken from, then the sidecars). Offline and pure
apart from the files it is given.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from loguru import logger
from mutagen.mp4 import MP4, MP4Cover

# The video formats whose tags mutagen writes in place (hard links keep
# sharing the file); an MKV gets its .nfo and poster only.
TAGGED_SUFFIXES = ('.mp4', '.m4v')
NFO_SUFFIX = '.nfo'
POSTER_SUFFIX = '-poster.jpg'
_NO_ALBUM = {'', 'unknown'}
# Plex's name for a local music video of each kind, at the end of the
# file name (``-video`` is the default video file name's own).
_PLEX_SUFFIX = {'live': '-live', 'lyric': '-lyrics'}
_KIND_TAGS = {'live': 'Live', 'lyric': 'Lyric video'}
_WATCH = 'https://www.youtube.com/watch?v='
# What XML 1.0 can't hold (control characters, lone surrogates from a
# file name that isn't UTF-8, U+FFFE/U+FFFF): left out of the .nfo and
# the MP4 tags alike.
_NOT_TEXT = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')

#: What :func:`tag_video` did: the tags say so now (or said so already),
#: the format has none (MKV), or the write failed and the video is as it
#: was.
TAGGED = 'tagged'
NOT_TAGGED = 'not_tagged'
TAG_FAILED = 'failed'


@dataclass(frozen=True)
class VideoInfo:
    """What a music video's files say: its song's tags (title, artists,
    album, year, genre), what the video is (``kind``: ``video``,
    ``live``, ``lyric``… or ``''``), the YouTube video it came from and
    its length in seconds (``0`` when not known)."""

    title: str
    artists: tuple[str, ...]
    album: str
    year: str
    kind: str
    video_id: str
    seconds: int
    genre: str = ''


def _text(value: Any) -> str:
    """*value* as text a .nfo and an MP4 tag can hold."""

    return _NOT_TEXT.sub('', str(value or '')).strip()


def _album(info: VideoInfo) -> str:
    album = _text(info.album)
    return '' if album.casefold() in _NO_ALBUM else album


def nfo_xml(info: VideoInfo) -> str:
    """The Kodi/Jellyfin ``.nfo`` of a music video: ``<musicvideo>``
    with its title, one ``<artist>`` per artist, the album, the year,
    the genre, ``<tag>Live</tag>`` or ``<tag>Lyric video</tag>``, the
    length in minutes and the YouTube id; what isn't known is left
    out."""

    root = ET.Element('musicvideo')

    def add(tag: str, text: str, **attrs: str) -> None:
        if text:
            ET.SubElement(root, tag, attrs).text = text

    add('title', _text(info.title))
    for artist in info.artists:
        add('artist', _text(artist))
    add('album', _album(info))
    add('year', _text(info.year))
    add('genre', _text(info.genre))
    add('tag', _KIND_TAGS.get(info.kind, ''))
    seconds = int(info.seconds or 0)
    add('runtime', str(max(1, round(seconds / 60))) if seconds > 0 else '')
    add(
        'uniqueid',
        _text(info.video_id),
        type='youtube',
        default='true',
    )
    ET.indent(root, space='  ')
    body = ET.tostring(root, encoding='unicode')
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n{body}\n'


def sidecars(video: Path) -> tuple[Path, Path]:
    """The ``.nfo`` and the poster that belong next to *video*."""

    return (
        video.with_name(video.stem + NFO_SUFFIX),
        video.with_name(video.stem + POSTER_SUFFIX),
    )


def plex_name(name: str, kind: str) -> str:
    """*name* (a video file name without extension) as Plex names a
    video of *kind*: ``…-video`` becomes ``…-live`` for a live video and
    ``…-lyrics`` for a lyric video. A name that doesn't end in
    ``-video`` (a template of the user's own) is left as it is."""

    suffix = _PLEX_SUFFIX.get(kind)
    if not suffix or not name.endswith('-video'):
        return name
    return name[: -len('-video')] + suffix


def kind_name(name: str, kind: str) -> str:
    """*name* (without extension) for a video of *kind* kept beside the
    song's own: Plex's name for it (``…-live``, ``…-lyrics``) in place of
    ``-video``, the same added to a name of one's own."""

    suffix = _PLEX_SUFFIX.get(kind)
    if not suffix or name.endswith(suffix):
        return name
    if name.endswith('-video'):
        return name[: -len('-video')] + suffix
    return name + suffix


#: Where a live video's title names its concert: "Live at Summer Breeze
#: 2025", "[Live in Ghent]", "- Live from Wacken".
_CONCERT_RE = re.compile(
    r'\blive\s*(?:at|in|from|on|@)\s+([^()\[\]|]+)', re.IGNORECASE
)
#: What a file name can't hold.
_NOT_IN_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def describe(title: str) -> str:
    """What tells a video apart from another of its kind, from its
    YouTube *title*: the concert of a live video (``Live at Kanonenfest
    2026`` -> ``Kanonenfest 2026``), fit for a file name; ``''`` when the
    title doesn't say."""

    found = _CONCERT_RE.search(title or '')
    if not found:
        return ''
    label = _NOT_IN_NAME.sub('', found.group(1))
    return ' '.join(label.split()).strip(' .-')[:60].strip(' .-')


def other_name(name: str, kind: str, label: str) -> str:
    """*name* (without extension) for another video of *kind* beside one
    named :func:`kind_name`: *label* goes before the kind's suffix
    (``03 - Song - Kanonenfest 2026-live``), as Plex takes it - the
    track's file name first, the suffix last."""

    base = kind_name(name, kind)
    suffix = next(
        (
            end
            for end in (*_PLEX_SUFFIX.values(), '-video')
            if base.endswith(end)
        ),
        '',
    )
    stem = base[: len(base) - len(suffix)]
    return f'{stem} - {label}{suffix}'


def _cover(data: bytes) -> MP4Cover:
    kind = (
        MP4Cover.FORMAT_PNG
        if data.startswith(b'\x89PNG')
        else MP4Cover.FORMAT_JPEG
    )
    return MP4Cover(data, imageformat=kind)


def _set_tags(tags: Any, info: VideoInfo, cover: Optional[bytes]) -> bool:
    """Put *info* (and *cover*, when given) into the MP4 *tags*; whether
    anything changed."""

    video_id = _text(info.video_id)
    values = {
        '©nam': [_text(info.title)],
        '©ART': [_text(a) for a in info.artists],
        '©alb': [_album(info)],
        '©day': [_text(info.year)],
        '©gen': [_text(info.genre)],
        '©cmt': [f'{_WATCH}{video_id}' if video_id else ''],
    }
    changed = False
    for key, given in values.items():
        value = [v for v in given if v]
        if value and list(tags.get(key, [])) != value:
            tags[key] = value
            changed = True
        elif not value and key in tags:
            del tags[key]
            changed = True
    if cover and [bytes(c) for c in tags.get('covr', [])] != [cover]:
        tags['covr'] = [_cover(cover)]
        changed = True
    return changed


def tag_video(
    video: Path,
    info: VideoInfo,
    cover: Optional[bytes],
    *,
    links: Iterable[Path] = (),
) -> str:
    """Write the song's tags into the MP4 *video*: title, artists, album,
    year, genre, the cover when there is one, and the YouTube link as the
    comment; what the song no longer says is taken out. Tags that already
    say so leave the file alone.

    New tags often don't fit where the old ones were: in a video saved
    for streaming they sit before the picture data, which then moves. So
    they go into a copy, which takes the video's place once it is
    complete - a crash halfway leaves the video as it was. The copy keeps
    the video's date (media servers don't list it as new), and the
    *links* that were hard links to the video (other songs sharing it)
    are made links to the copy. :data:`TAGGED`, :data:`NOT_TAGGED` for
    another format, :data:`TAG_FAILED` when it couldn't be done."""

    if video.suffix.lower() not in TAGGED_SUFFIXES:
        return NOT_TAGGED
    try:
        mp4 = MP4(video)
        if mp4.tags is None:
            mp4.add_tags()
        if _set_tags(mp4.tags, info, cover):
            _save_copy(video, mp4, links)
    except Exception as exc:
        # A file mutagen can't read still keeps its .nfo and poster.
        logger.warning(f'Music video {video.name}: no tags written ({exc})')
        return TAG_FAILED
    return TAGGED


def _working_name(path: Path) -> Path:
    """A hidden name next to *path* for a file being written."""

    return path.with_name(f'.{path.name}.{uuid.uuid4().hex[:12]}.tmp')


def _save_copy(video: Path, mp4: MP4, links: Iterable[Path]) -> None:
    """*mp4*'s tags into a copy of *video*, which then replaces it."""

    before = video.stat()
    shared = [
        Path(link)
        for link in links
        if Path(link) != video and _same_file(Path(link), before)
    ]
    copy = _working_name(video)
    try:
        shutil.copyfile(video, copy)
        os.chmod(copy, stat.S_IMODE(before.st_mode))
        mp4.save(copy)
        with open(copy, 'rb+') as handle:
            os.fsync(handle.fileno())
        os.utime(copy, ns=(before.st_atime_ns, before.st_mtime_ns))
        copy.replace(video)
    except BaseException:
        copy.unlink(missing_ok=True)
        raise
    for link in shared:
        _link_again(video, link)


def _same_file(path: Path, known: os.stat_result) -> bool:
    try:
        now = path.stat()
    except OSError:
        return False
    return (now.st_dev, now.st_ino) == (known.st_dev, known.st_ino)


def _link_again(video: Path, link: Path) -> None:
    """*link* a hard link to *video* again (it was one before *video* was
    replaced); kept as it is - the old tags - when that fails."""

    temp = _working_name(link)
    try:
        os.link(video, temp)
        temp.replace(link)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        logger.warning(f'Music video {link.name}: kept its old tags ({exc})')


def _write(path: Path, data: bytes) -> None:
    """*data* into *path* at once (a reader never sees half a file)."""

    temp = path.with_name(f'.{path.name}.{uuid.uuid4().hex[:12]}.tmp')
    # Made as any other file is, the umask deciding who may read it (not
    # 0600, as tempfile makes it): a media server may run as another user.
    handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(handle, 'wb') as out:
            out.write(data)
        temp.replace(path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _write_changed(path: Path, data: bytes) -> None:
    """*data* into *path*, unless it holds that already."""

    try:
        if path.read_bytes() == data:
            return
    except OSError:
        pass
    _write(path, data)


def write_sidecars(
    video: Path, info: VideoInfo, poster: Optional[bytes]
) -> None:
    """*video*'s ``.nfo`` and poster (*poster* JPEG bytes; an old one
    goes when there is none). A file that says so already is left as it
    is."""

    nfo, poster_path = sidecars(video)
    _write_changed(nfo, nfo_xml(info).encode('utf-8'))
    if poster:
        _write_changed(poster_path, poster)
    else:
        poster_path.unlink(missing_ok=True)


def remove_files(video: Path) -> None:
    """Take *video*'s ``.nfo`` and poster away (with the video, or when
    it moves); missing ones are fine."""

    for path in sidecars(video):
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning(f'Could not remove {path.name}: {exc}')
