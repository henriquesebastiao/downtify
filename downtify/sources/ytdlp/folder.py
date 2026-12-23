"""yt-dlp's own folder: songs from YouTube and SoundCloud are downloaded,
converted and tagged here, and only a finished file goes into the library.

Two folders under the root (``YTDLP_DIR``, default ``/data/ytdlp``):

* ``in-progress/`` - one folder per download, where yt-dlp writes its
  ``.part`` file, the upstream audio and the converted file. The folder
  goes when the download ends, however it ends, so a failed or stopped
  download never leaves a half-done or untagged file in the library.
* ``completed/`` - a finished, tagged song on its way into the library,
  at the same path it gets there. A song left here by a restart is moved
  into the library at the next start (:meth:`YtdlpFolder.recover`).

It sits outside the music folder on purpose: Navidrome and the library
scan never see an unfinished file.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Optional

from loguru import logger

from downtify.downloads.naming import temporary_name

IN_PROGRESS = 'in-progress'
COMPLETED = 'completed'
#: Marks a copy on its way into the library from another disk; it is
#: renamed into place once complete.
MOVING_SUFFIX = '.downtify-moving'


def move_into_place(source: Path, dest: Path) -> None:
    """Move *source* to *dest*, replacing it, without *dest* ever being a
    half-written file: a rename on the same disk; from another disk, a copy
    under a hidden name beside *dest*, renamed once complete."""

    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(source, dest)
        return
    except OSError:
        pass  # Another disk (EXDEV) - copy instead.
    partial = dest.with_name(temporary_name(dest.name, MOVING_SUFFIX))
    try:
        shutil.copy2(source, partial)
        with open(partial, 'rb+') as handle:
            os.fsync(handle.fileno())
        os.replace(partial, dest)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    source.unlink(missing_ok=True)


class YtdlpFolder:
    """The ``in-progress`` / ``completed`` folders under *root*."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.in_progress = self.root / IN_PROGRESS
        self.completed = self.root / COMPLETED

    @contextlib.contextmanager
    def job(self) -> Iterator[Path]:
        """A new, empty folder for one download, removed afterwards."""

        folder = self.in_progress / uuid.uuid4().hex
        folder.mkdir(parents=True, exist_ok=True)
        try:
            yield folder
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def deliver(
        self, source: Path, dest: Path, library_root: Optional[Path]
    ) -> None:
        """Move the finished *source* to *dest* in the library, through
        ``completed/`` (at *dest*'s path under *library_root*) so a restart
        part-way still gets it there."""

        staged = source
        rel = _relative(dest, library_root)
        if rel is not None:
            staged = self.completed / rel
            move_into_place(source, staged)
        move_into_place(staged, dest)
        if rel is not None:
            _prune_empty(staged.parent, self.completed)

    def recover(self, library_root: Path) -> tuple[int, int]:
        """At start-up: drop what unfinished downloads left in
        ``in-progress/`` and move what ``completed/`` holds into the
        library. ``(left-overs removed, songs moved in)``. A song the
        library already has a newer file for is not moved over it."""

        removed = 0
        if self.in_progress.is_dir():
            for entry in self.in_progress.iterdir():
                removed += 1
                if entry.is_dir():
                    shutil.rmtree(entry, ignore_errors=True)
                else:
                    entry.unlink(missing_ok=True)
        moved = 0
        if self.completed.is_dir():
            for path in sorted(self.completed.rglob('*')):
                if not path.is_file():
                    continue
                dest = library_root / path.relative_to(self.completed)
                try:
                    if dest.exists():
                        path.unlink()
                    else:
                        move_into_place(path, dest)
                        moved += 1
                except OSError:
                    logger.exception(
                        'Could not move {} into the library', path
                    )
            for folder in sorted(
                self.completed.rglob('*'), key=lambda p: -len(p.parts)
            ):
                if folder.is_dir():
                    with contextlib.suppress(OSError):
                        folder.rmdir()
        if removed or moved:
            logger.info(
                'yt-dlp folder: {} unfinished download(s) removed, '
                '{} finished song(s) moved into the library',
                removed,
                moved,
            )
        return removed, moved


def _relative(path: Path, root: Optional[Path]) -> Optional[Path]:
    if root is None:
        return None
    try:
        return path.resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return None


def _prune_empty(folder: Path, stop: Path) -> None:
    """Remove *folder* and its parents up to (not including) *stop* while
    they are empty."""

    while folder != stop and stop in folder.parents:
        try:
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent
