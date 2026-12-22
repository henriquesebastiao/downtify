"""Set or clear only the front-cover picture of an audio file.

Other tags are left untouched. This is a narrow replacement for the
full tag rewrite the downloader does when it saves a new song.

Writes are atomic: the original file is copied to a hidden temp file in
the same directory, the tag change is applied to the temp copy and
verified, and only then the temp file replaces the original with
``os.replace``. If anything fails, the temp file is removed and the
original is left untouched. When *downloads_root* is supplied, the
previous front-cover bytes are saved under ``.metadata/CoverBackup/``
inside that root before the replacement happens.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from pathlib import Path

from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

from downtify.tagging.image_size import image_dimensions
from downtify.tagging.lyrics import can_mutate_audio

_COVER_BACKUP_DIRNAME = '.metadata/CoverBackup'

_lock = threading.RLock()


def _image_mime(data: bytes) -> str:
    """Best-effort MIME type from the first bytes of *data*."""

    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    if data[:6] in {b'GIF87a', b'GIF89a'}:
        return 'image/gif'
    return 'image/jpeg'


def _mp4_cover_format(data: bytes) -> int:
    """The :class:`MP4Cover` imageformat value for *data*."""

    return (
        MP4Cover.FORMAT_PNG
        if _image_mime(data) == 'image/png'
        else MP4Cover.FORMAT_JPEG
    )


def _keep_non_cover_id3(audio: MP3) -> list[APIC]:
    """APIC frames that are not the front cover, if any."""

    if audio.tags is None:
        return []
    return [f for f in audio.tags.getall('APIC') if f.type != 3]


def _ogg_class(suffix: str) -> type[OggOpus] | type[OggVorbis]:
    """Mutagen class for ``opus`` or ``ogg`` files."""

    return OggOpus if suffix == 'opus' else OggVorbis


def _cover_backup_path(path: Path, downloads_root: Path) -> Path:
    """Deterministic sidecar path for the previous front cover of *path*."""

    try:
        rel = path.resolve().relative_to(downloads_root.resolve()).as_posix()
    except ValueError:
        rel = str(path.resolve())
    digest = hashlib.sha256(rel.encode('utf-8')).hexdigest()[:32]
    return downloads_root / _COVER_BACKUP_DIRNAME / f'{digest}.bin'


def _front_cover_from_path(path: Path) -> bytes | None:
    """The current front-cover bytes of *path*, or ``None``."""

    suffix = path.suffix.lower().lstrip('.')
    try:
        if suffix == 'mp3':
            audio = MP3(str(path), ID3=ID3)
            if audio.tags:
                for frame in audio.tags.getall('APIC'):
                    if frame.type == 3:
                        return frame.data
        elif suffix in {'m4a', 'mp4', 'aac'}:
            audio = MP4(str(path))
            covr = audio.get('covr') or []
            if covr:
                return bytes(covr[0])
        elif suffix == 'flac':
            audio = FLAC(str(path))
            for pic in audio.pictures:
                if pic.type == 3:
                    return pic.data
        elif suffix in {'ogg', 'opus'}:
            audio = _ogg_class(suffix)(str(path))
            for raw in audio.get('metadata_block_picture') or []:
                try:
                    pic = Picture(raw)
                    if pic.type == 3:
                        return pic.data
                except Exception:
                    pass
    except Exception:
        pass
    return None


def _backup_original_cover(path: Path, downloads_root: Path) -> None:
    """Save the existing front cover of *path* to the sidecar area."""

    front = _front_cover_from_path(path)
    if front is None:
        return
    backup = _cover_backup_path(path, downloads_root)
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_bytes(front)


def _apply_cover(path: Path, image_bytes: bytes) -> None:
    """Write *image_bytes* as the front cover of *path* (in-place)."""

    suffix = path.suffix.lower().lstrip('.')

    if suffix == 'mp3':
        audio = MP3(str(path), ID3=ID3)
        if audio.tags is None:
            audio.add_tags()
        keep = _keep_non_cover_id3(audio)
        audio.tags.delall('APIC')
        for frame in keep:
            audio.tags.add(frame)
        audio.tags.add(
            APIC(
                encoding=3,
                mime=_image_mime(image_bytes),
                type=3,
                desc='Cover',
                data=image_bytes,
            )
        )
        audio.save(v2_version=4)
        return

    if suffix in {'m4a', 'mp4', 'aac'}:
        audio = MP4(str(path))
        audio['covr'] = [
            MP4Cover(image_bytes, imageformat=_mp4_cover_format(image_bytes))
        ]
        audio.save()
        return

    if suffix == 'flac':
        audio = FLAC(str(path))
        keep = [p for p in audio.pictures if p.type != 3]
        audio.clear_pictures()
        for pic in keep:
            audio.add_picture(pic)
        picture = Picture()
        picture.data = image_bytes
        picture.type = 3
        picture.mime = _image_mime(image_bytes)
        audio.add_picture(picture)
        audio.save()
        return

    if suffix in {'ogg', 'opus'}:
        audio = _ogg_class(suffix)(str(path))
        blocks: list[bytes] = []
        for raw in audio.get('metadata_block_picture') or []:
            try:
                pic = Picture(raw)
                if pic.type != 3:
                    blocks.append(raw)
            except Exception:
                pass
        picture = Picture()
        picture.data = image_bytes
        picture.type = 3
        picture.mime = _image_mime(image_bytes)
        blocks.append(picture.write())
        audio['metadata_block_picture'] = blocks
        audio.save()
        return

    raise ValueError(f'Unsupported audio format: {suffix}')


def _clear_cover(path: Path) -> None:
    """Remove the front cover of *path*, keeping other tags."""

    suffix = path.suffix.lower().lstrip('.')

    if suffix == 'mp3':
        audio = MP3(str(path), ID3=ID3)
        if audio.tags is None:
            return
        keep = _keep_non_cover_id3(audio)
        audio.tags.delall('APIC')
        for frame in keep:
            audio.tags.add(frame)
        audio.save(v2_version=4)
        return

    if suffix in {'m4a', 'mp4', 'aac'}:
        audio = MP4(str(path))
        if 'covr' in audio:
            del audio['covr']
        audio.save()
        return

    if suffix == 'flac':
        audio = FLAC(str(path))
        keep = [p for p in audio.pictures if p.type != 3]
        audio.clear_pictures()
        for pic in keep:
            audio.add_picture(pic)
        audio.save()
        return

    if suffix in {'ogg', 'opus'}:
        audio = _ogg_class(suffix)(str(path))
        blocks: list[bytes] = []
        for raw in audio.get('metadata_block_picture') or []:
            try:
                pic = Picture(raw)
                if pic.type != 3:
                    blocks.append(raw)
            except Exception:
                pass
        if blocks:
            audio['metadata_block_picture'] = blocks
        elif 'metadata_block_picture' in audio:
            del audio['metadata_block_picture']
        audio.save()
        return

    raise ValueError(f'Unsupported audio format: {suffix}')


def _verify_cover(path: Path, expected: bytes | None) -> None:
    """Check *path* opens and its front cover matches *expected*."""

    front = _front_cover_from_path(path)
    if expected is None:
        if front is not None:
            raise ValueError('Cover was not removed')
        return
    if front != expected:
        raise ValueError('Cover verification failed')


def _atomic_cover_edit(
    path: Path,
    image_bytes: bytes | None,
    downloads_root: Path | None,
) -> None:
    """Copy, mutate, verify and atomically replace *path*."""

    with _lock:
        if not can_mutate_audio(path):
            raise PermissionError('Audio file is read-only')
        suffix = path.suffix.lower().lstrip('.')
        if suffix not in {'mp3', 'm4a', 'mp4', 'aac', 'flac', 'ogg', 'opus'}:
            raise ValueError(f'Unsupported audio format: {suffix}')
        before = path.stat()
        fd, temp = tempfile.mkstemp(
            prefix='.downtify-cover-', suffix=path.suffix, dir=path.parent
        )
        os.close(fd)
        staged = Path(temp)
        try:
            shutil.copy2(path, staged)
            if image_bytes is not None:
                _apply_cover(staged, image_bytes)
            else:
                _clear_cover(staged)
            # Mutagen must be able to open the staged file; the format-specific
            # loader below also checks the front cover is as expected.
            MutagenFile(str(staged))
            _verify_cover(staged, image_bytes)
            current = path.stat()
            if (current.st_ino, current.st_size, current.st_mtime_ns) != (
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
            ):
                raise ValueError(
                    'File changed while editing; reload and try again'
                )
            if downloads_root is not None:
                _backup_original_cover(path, downloads_root)
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)


def set_embedded_cover(
    path: Path,
    image_bytes: bytes,
    downloads_root: Path | None = None,
) -> None:
    """Replace the front-cover picture of *path* with *image_bytes*.

    Raises :class:`ValueError` when *image_bytes* is not a supported image.
    Raises :class:`PermissionError` when *path* cannot be rewritten.

    If *downloads_root* is given, the previous front-cover bytes are saved
    under ``<downloads_root>/.metadata/CoverBackup/<hash-of-path>.bin``
    before the original file is replaced.
    """

    if image_dimensions(image_bytes) is None:
        raise ValueError('Not a valid image')
    _atomic_cover_edit(path, image_bytes, downloads_root)


def clear_embedded_cover(
    path: Path,
    downloads_root: Path | None = None,
) -> None:
    """Remove the front-cover picture from *path*, keeping other tags.

    Raises :class:`PermissionError` when *path* cannot be rewritten.

    If *downloads_root* is given, the removed front-cover bytes are saved
    under ``<downloads_root>/.metadata/CoverBackup/<hash-of-path>.bin``
    before the original file is replaced.
    """

    _atomic_cover_edit(path, None, downloads_root)
