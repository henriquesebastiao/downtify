"""Set or clear only the front-cover picture of an audio file.

Other tags are left untouched. This is a narrow replacement for the
full tag rewrite the downloader does when it saves a new song.
"""

from __future__ import annotations

from pathlib import Path

from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

from downtify.tagging.image_size import image_dimensions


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


def set_embedded_cover(path: Path, image_bytes: bytes) -> None:
    """Replace the front-cover picture of *path* with *image_bytes*.

    Raises :class:`ValueError` when *image_bytes* is not a supported image.
    """

    if image_dimensions(image_bytes) is None:
        raise ValueError('Not a valid image')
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


def clear_embedded_cover(path: Path) -> None:
    """Remove the front-cover picture from *path*, keeping other tags."""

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
