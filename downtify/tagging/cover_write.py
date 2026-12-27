"""Put a picture somebody picked into a song as its cover (issue #856).

**Change cover** in the song and album menus ends here: the picture is
made fit for a tag (:func:`prepare`) and written into the file through a
copy beside it (:func:`replace_cover`), leaving every other tag as it was.

A song whose cover was picked by hand also carries a small mark in its
tags (:data:`PICKED_TAG`). *Upgrade library* replaces small covers with the
biggest one it finds, which for these songs is often the very picture that
was wrong, so it leaves marked files alone. The mark is in the file rather
than in the database: it then follows the song through a rename, a move or
a merge, and is gone when the song is downloaded again with a new cover.
"""

from __future__ import annotations

import base64
import shutil
import subprocess
from pathlib import Path

from loguru import logger
from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, TXXX
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

from downtify.tagging.cover_art import extract_embedded_cover
from downtify.tagging.image_size import image_dimensions
from downtify.tagging.metadata_edit import rewrite

#: The largest picture accepted, as for artist pictures.
MAX_IMAGE_BYTES = 15 * 1024 * 1024
#: What goes into a song as it is; anything above is made smaller. Every
#: song of an album carries its own copy.
MAX_SIDE = 3000
MAX_KEPT_BYTES = 5 * 1024 * 1024

PICKED_TAG = 'DOWNTIFY_COVER'
_PICKED = 'picked'
_MP4_PICKED = f'----:com.apple.iTunes:{PICKED_TAG}'

_JPEG = 'image/jpeg'
_PNG = 'image/png'


def _mime(data: bytes) -> str:
    """The type of a JPEG or PNG; ``''`` for anything else."""

    if data.startswith(b'\xff\xd8\xff'):
        return _JPEG
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return _PNG
    return ''


def prepare(data: bytes) -> bytes:
    """*data* as a cover every player can show: a JPEG or PNG of a sane
    size stays as it is; a WebP or GIF, or a picture over
    :data:`MAX_SIDE` or :data:`MAX_KEPT_BYTES`, becomes a JPEG.

    :class:`ValueError` when it isn't a picture that can be used."""

    size = image_dimensions(data)
    if size is None or len(data) > MAX_IMAGE_BYTES:
        raise ValueError('Not a valid image')
    if _mime(data) and max(size) <= MAX_SIDE and len(data) <= MAX_KEPT_BYTES:
        return data
    return _to_jpeg(data)


def _to_jpeg(data: bytes) -> bytes:
    ffmpeg = shutil.which('ffmpeg')
    if ffmpeg is None:
        raise ValueError('Use a JPEG or PNG image of at most 3000 px')
    side = f"'min({MAX_SIDE},i{{}})'"
    scale = (
        f'scale={side.format("w")}:{side.format("h")}'
        ':force_original_aspect_ratio=decrease'
    )
    command = [ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error']
    command += ['-i', 'pipe:0', '-vf', scale, '-frames:v', '1', '-q:v', '2']
    command += ['-f', 'image2', '-c:v', 'mjpeg', 'pipe:1']
    try:
        result = subprocess.run(
            command, input=data, capture_output=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('Could not convert that image') from exc
    if result.returncode or image_dimensions(result.stdout) is None:
        logger.debug('Cover conversion failed: {}', result.stderr[:300])
        raise ValueError('Could not convert that image')
    return result.stdout


def _picture(data: bytes) -> Picture:
    picture = Picture()
    picture.data = data
    picture.type = 3
    picture.mime = _mime(data) or _JPEG
    size = image_dimensions(data)
    if size is not None:
        picture.width, picture.height = size
    return picture


def _write_mp3(path: Path, data: bytes) -> None:
    audio = MP3(str(path))
    if audio.tags is None:
        audio.add_tags()
    audio.tags.delall('APIC')
    audio.tags.add(
        APIC(
            encoding=3,
            mime=_mime(data) or _JPEG,
            type=3,
            desc='Cover',
            data=data,
        )
    )
    audio.tags.delall(f'TXXX:{PICKED_TAG}')
    audio.tags.add(TXXX(encoding=3, desc=PICKED_TAG, text=[_PICKED]))
    # v2.4 like every other write (see downloader._tag_mp3).
    audio.save(v2_version=4)


def _write_mp4(path: Path, data: bytes) -> None:
    audio = MP4(str(path))
    if audio.tags is None:
        audio.add_tags()
    kind = MP4Cover.FORMAT_PNG if _mime(data) == _PNG else MP4Cover.FORMAT_JPEG
    audio['covr'] = [MP4Cover(data, imageformat=kind)]
    audio[_MP4_PICKED] = [MP4FreeForm(_PICKED.encode())]
    audio.save()


def _write_flac(path: Path, data: bytes) -> None:
    audio = FLAC(str(path))
    if audio.tags is None:
        audio.add_tags()
    audio.clear_pictures()
    audio.add_picture(_picture(data))
    audio[PICKED_TAG] = _PICKED
    audio.save()


def _write_ogg(path: Path, data: bytes) -> None:
    kind = OggOpus if path.suffix.lower() == '.opus' else OggVorbis
    audio = kind(str(path))
    block = base64.b64encode(_picture(data).write()).decode('ascii')
    audio['metadata_block_picture'] = [block]
    audio[PICKED_TAG] = _PICKED
    audio.save()


_WRITERS = {
    '.mp3': _write_mp3,
    '.m4a': _write_mp4,
    '.mp4': _write_mp4,
    '.aac': _write_mp4,
    '.flac': _write_flac,
    '.ogg': _write_ogg,
    '.opus': _write_ogg,
}


def replace_cover(path: Path, data: bytes) -> None:
    """Make *data* (see :func:`prepare`) the one cover of *path*.

    The file is only swapped in once the cover reads back from the
    rewritten copy. :class:`PermissionError` for a file that can't be
    rewritten, :class:`ValueError` for a format without cover tags."""

    write = _WRITERS.get(path.suffix.lower())
    if write is None:
        raise ValueError('This file format has no cover')

    def change(staged: Path) -> None:
        write(staged, data)
        if extract_embedded_cover(staged)[0] != data:
            raise ValueError('The new cover could not be read back')

    rewrite(path, change)


def picked_by_hand(path: Path) -> bool:
    """Whether *path*'s cover was picked by hand."""

    try:
        audio = MutagenFile(str(path))
        tags = audio.tags if audio is not None else None
        if not tags:
            return False
        if path.suffix.lower() == '.mp3':
            return bool(tags.getall(f'TXXX:{PICKED_TAG}'))
        return _MP4_PICKED in tags or PICKED_TAG in tags
    except Exception:
        logger.opt(exception=True).debug('Could not read the tags of {}', path)
        return False
