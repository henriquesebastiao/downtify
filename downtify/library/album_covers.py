"""An album folder's ``cover.jpg`` keeps up with its songs' covers.

With "Organize by album" on, the first song downloaded into an album's
folder also saves its cover there as ``cover.jpg``, and the file was
never written again. A library started years ago therefore kept 300 px
album pictures even after a later song (or **Upgrade library**) put a
1200 px cover into every song of the album.

:func:`follow_song_cover` replaces a saved ``cover.jpg`` with a song's
cover when that one is bigger. It is called when a download lands in
the folder and when the library upgrade writes a bigger cover into a
song; :func:`check_folder` is the same rule for a whole folder, for the
cover check (:mod:`downtify.playlists.cover_upgrade`).

Only a bigger picture is written, never a smaller or an equal one, so
running it twice changes nothing. The exception is a cover picked by hand
for every song of the folder (:func:`follow_picked_cover`).
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from loguru import logger

from downtify.library.catalog import AUDIO_EXTENSIONS
from downtify.tagging.cover_art import extract_embedded_cover
from downtify.tagging.image_size import image_short_side

COVER_NAME = 'cover.jpg'

_write_lock = threading.Lock()


def saved_size(folder: Path) -> int:
    """The short side of the folder's ``cover.jpg``; 0 when there is none
    or it can't be read."""

    try:
        return image_short_side((folder / COVER_NAME).read_bytes())
    except OSError:
        return 0


def _write(path: Path, data: bytes) -> bool:
    """Write *data* to *path* through a copy beside it, so a reader never
    sees half a picture."""

    temporary = path.with_name(f'.{path.name}.downtify-new')
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    except OSError:
        logger.opt(exception=True).warning(
            'Could not write album cover {}', path
        )
        temporary.unlink(missing_ok=True)
        return False
    return True


def follow_song_cover(folder: Path, data: Optional[bytes]) -> bool:
    """Replace the folder's ``cover.jpg`` with *data* (a song's cover)
    when that is bigger. Only a folder that already has a ``cover.jpg``
    is touched: whether to have one at all is the "Organize by album"
    download's decision. ``True`` when the file was replaced."""

    if not data:
        return False
    path = Path(folder) / COVER_NAME
    new = image_short_side(data)
    if not new:
        return False
    with _write_lock:
        if not path.is_file():
            return False
        old = saved_size(Path(folder))
        if new <= old:
            return False
        if not _write(path, data):
            return False
    logger.info('Album cover {} upgraded from {}px to {}px', path, old, new)
    return True


def follow_picked_cover(folder: Path, data: bytes, songs: set[Path]) -> bool:
    """Replace the folder's ``cover.jpg`` with a cover picked by hand for
    *songs*, whatever its size - when they are all the songs in it. A
    folder that also holds other songs keeps its picture, and one without
    a ``cover.jpg`` doesn't get one. ``True`` when it was replaced."""

    folder = Path(folder)
    path = folder / COVER_NAME
    with _write_lock:
        if not path.is_file():
            return False
        try:
            others = any(
                entry.suffix.lower() in AUDIO_EXTENSIONS
                and not entry.name.startswith('.')
                and entry not in songs
                for entry in folder.iterdir()
            )
        except OSError:
            return False
        if others or not _write(path, data):
            return False
    logger.info('Album cover {} follows the one picked by hand', path)
    return True


@dataclass
class FolderCheck:
    """What :func:`check_folder` found for one album folder."""

    folder: Path
    before: int
    after: int
    #: The song whose cover is the biggest, when it is bigger.
    song: Optional[Path] = None

    @property
    def can_upgrade(self) -> bool:
        return self.song is not None and self.after > self.before


def check_folder(
    folder: Path, songs: list[tuple[Path, int]]
) -> Optional[FolderCheck]:
    """How the folder's ``cover.jpg`` compares with its songs' covers.

    *songs* are the folder's audio files with each one's cover size as
    the library listing knows it (0 = unknown, then the file is read).
    ``None`` when the folder has no ``cover.jpg``."""

    if not (folder / COVER_NAME).is_file():
        return None
    before = saved_size(folder)
    best_px, best_song = 0, None
    for song, listed in songs:
        px = listed
        if not px:
            try:
                data, _ = extract_embedded_cover(song)
            except Exception:
                data = None
            px = image_short_side(data) if data else 0
        if px > best_px:
            best_px, best_song = px, song
    if best_song is None or best_px <= before:
        return FolderCheck(folder, before, before)
    return FolderCheck(folder, before, best_px, best_song)


def upgrade_folder(check: FolderCheck) -> bool:
    """Write the biggest song cover :func:`check_folder` found."""

    if not check.can_upgrade or check.song is None:
        return False
    try:
        data, _ = extract_embedded_cover(check.song)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the cover of {}', check.song
        )
        return False
    return follow_song_cover(check.folder, data)
