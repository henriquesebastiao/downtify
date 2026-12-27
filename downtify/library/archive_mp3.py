"""MP3 copies for the ZIP download.

A car stereo or an old player often reads MP3 and nothing else, while a
library may be Opus, M4A or FLAC. :func:`mp3_entries` stands between the
picked files and :func:`downtify.library.archive.stream_library_zip`: an
MP3 passes through as it is, everything else is converted on the way,
with its tags, cover and lyrics (:func:`downtify.upgrade.format_convert.
write_mp3`).

The library is only read. The copies are made in a temp folder just ahead
of the download, at most :data:`AHEAD` at a time, and each is deleted once
it has been sent, so a ZIP of 2000 songs needs the room of a few. All ZIP
downloads together convert at most :data:`WORKERS` songs at once.
"""

from __future__ import annotations

import shutil
import tempfile
import threading
from collections import deque
from collections.abc import Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from pathlib import Path, PurePosixPath

from loguru import logger

from downtify.upgrade.format_convert import ConvertError, write_mp3

#: Songs converted at once, by all ZIP downloads together.
WORKERS = 2
#: Songs of one download converted before they are needed.
AHEAD = 3

#: The text file that lists what is missing from the ZIP.
NOT_CONVERTED_NAME = 'Not converted.txt'

_POOL = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix='zip-mp3')


def _is_mp3(name: str) -> bool:
    return PurePosixPath(name).suffix.lower() == '.mp3'


def mp3_names(names: Sequence[str]) -> list[str]:
    """The names the files get in the ZIP: the same folders and titles,
    ending in ``.mp3``. An MP3 keeps its name; a converted song that would
    take a name already there gets ``(2)``, ``(3)``... Names that differ
    only in case count as the same: some disks can't hold both."""

    taken = {name.casefold() for name in names if _is_mp3(name)}
    found: list[str] = []
    for name in names:
        if _is_mp3(name):
            found.append(name)
            continue
        base = str(PurePosixPath(name).with_suffix(''))
        candidate = f'{base}.mp3'
        number = 2
        while candidate.casefold() in taken:
            candidate = f'{base} ({number}).mp3'
            number += 1
        taken.add(candidate.casefold())
        found.append(candidate)
    return found


def mp3_entries(
    entries: Sequence[tuple[str, Path]], bitrate: int
) -> Iterator[tuple[str, Path]]:
    """Yield ``(name in the ZIP, file)`` for every one of *entries*, as
    MP3s of *bitrate* kbps where they aren't MP3s already.

    A yielded copy is gone once the next one is asked for. A song that
    can't be converted is left out; the last entry is then a text file
    that names them. Closing the iterator early (the browser cancelled
    the download) drops what is still waiting to be converted.
    """

    names = mp3_names([name for name, _path in entries])
    folder = Path(tempfile.mkdtemp(prefix='downtify-zip-'))
    jobs: deque[tuple[int, Future[Path] | None]] = deque()
    failed: list[str] = []
    upcoming = iter(range(len(entries)))

    def queue_more() -> None:
        while sum(1 for _i, job in jobs if job is not None) < AHEAD:
            index = next(upcoming, None)
            if index is None:
                return
            name, path = entries[index]
            job = None
            if not _is_mp3(name):
                job = _POOL.submit(
                    write_mp3, path, folder / f'{index}.mp3', bitrate
                )
            jobs.append((index, job))

    try:
        queue_more()
        while jobs:
            index, job = jobs.popleft()
            name, path = entries[index]
            if job is None:
                yield names[index], path
            else:
                try:
                    copy = job.result()
                except (ConvertError, OSError) as exc:
                    logger.warning(
                        'Library archive: {} not converted: {}', name, exc
                    )
                    failed.append(name)
                else:
                    yield names[index], copy
                    copy.unlink(missing_ok=True)
            queue_more()
        if failed:
            note = folder / 'failed.txt'
            note.write_text(_not_converted_text(failed), encoding='utf-8')
            yield NOT_CONVERTED_NAME, note
    finally:
        _clean_up(folder, [job for _i, job in jobs if job is not None])


def _not_converted_text(names: Sequence[str]) -> str:
    lines = [
        'These songs could not be converted to MP3 and are not in this ZIP:',
        '',
        *names,
        '',
    ]
    return '\r\n'.join(lines)


def _clean_up(folder: Path, jobs: Sequence[Future[Path]]) -> None:
    """Delete the temp folder, after the conversions still writing into
    it. Those are waited for in a thread of their own: a cancelled
    download may be cleaned up on the event loop."""

    running = [job for job in jobs if not job.cancel()]
    if not running:
        shutil.rmtree(folder, ignore_errors=True)
        return

    def finish() -> None:
        wait(running)
        shutil.rmtree(folder, ignore_errors=True)

    threading.Thread(target=finish, name='zip-mp3-clean', daemon=True).start()
