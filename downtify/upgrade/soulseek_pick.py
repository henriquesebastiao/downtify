"""Pick a Soulseek file by hand to replace a track's audio with.

Automatic Soulseek matching offers only files it is sure about, and only
better ones. *Replace audio* (:mod:`downtify.upgrade.audio_replace`) is for
when that went wrong, so here the admin sees **every** audio file the
search found - whose it is, its folder, format, bitrate, length and size -
and picks one:

* :func:`search_files` asks slskd, for the track's own tags (the searches a
  download would run, until one finds something) or for the admin's words
  exactly as typed. Files whose names pass Downtify's own matching come
  first and are marked, the others follow; nothing is hidden for being a
  different version. The track's length plays no part in that: its audio
  may be the wrong one. The page shows how far each file is from it.
* :func:`replace_with_file` downloads the one file picked and swaps the
  track's audio for it, exactly as an uploaded file does: same path, tags
  and date, used as it is in the track's own format and converted
  otherwise. A failure leaves the track untouched.

:class:`Searches` keeps each track's latest search for the dialog, and the
files found, so that the page only ever sends back an id: a peer or file
name it made up is never asked for.
"""

from __future__ import annotations

import shutil
import threading
import time
from collections import OrderedDict
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Optional

from downtify.sources import slskd
from downtify.upgrade import audio_replace
from downtify.upgrade import low_bitrate as lb

#: Files listed per search.
FILE_LIMIT = 60
#: Formats listed: what :mod:`downtify.upgrade.audio_replace` can use.
FORMATS = frozenset(audio_replace.UPLOAD_FORMATS)
LOSSLESS_FORMATS = frozenset({'flac', 'wav', 'aiff', 'aif'})
#: A lossy file this good is as good as its format gets (kbps).
FULL_KBPS = 320
#: Searches and files remembered; the oldest go first.
KEPT_SEARCHES = 20
KEPT_FILES = 2000
#: A file modified longer than this before the download began can't be it
#: (seconds; file systems round times).
MTIME_SLACK = 2.0


class Superseded(Exception):
    """A newer search for the same track, or closing the dialog, ended
    this one."""


def _name(row: dict[str, Any]) -> str:
    path = str(row.get('filename') or '').replace('\\', '/')
    return PurePosixPath(path).name


def _files(responses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every audio file in *responses* that its peer would send, with the
    peer's name, slot, queue and speed."""

    rows = []
    for resp in responses:
        username = str(resp.get('username') or '').strip()
        locked = slskd._locked_filenames(resp)
        for row in resp.get('files') or []:
            filename = str(row.get('filename') or '').strip()
            if (
                not username
                or not filename
                or slskd._file_is_locked(row)
                or filename.casefold() in locked
                or lb._extension(filename) not in FORMATS
            ):
                continue
            rows.append({
                **row,
                'username': username,
                'filename': filename,
                'uploadSpeed': resp.get('uploadSpeed') or 0,
            })
    return rows


def _quality_rank(row: dict[str, Any], fmt: str) -> int:
    """0 full quality in the track's own format (used as it is), 1 other
    lossless files (converted), 2 the rest."""

    ext = lb._extension(row['filename'])
    lossless = ext in LOSSLESS_FORMATS
    if ext == fmt and (lossless or lb._row_kbps(row) >= FULL_KBPS):
        return 0
    return 1 if lossless else 2


def _accepted(
    song: dict[str, Any],
    responses: list[dict[str, Any]],
    settings: dict[str, Any],
) -> dict[str, int]:
    """The files whose names Downtify's own matching accepts for *song*:
    ``{id: score}``. Every file counts as exactly as long as the song, so
    that lengths decide nothing (a short title needs one to match)."""

    length = 200
    alike = [
        {**resp, 'files': [{**row, 'length': length} for row in resp['files']]}
        for resp in responses
    ]
    return {
        lb.candidate_id(row): int(row.get('match_score') or 0)
        for row in slskd._rank_slskd_candidates(
            {**song, 'duration': length}, alike, settings, include_busy=True
        )
        if int(row.get('match_score') or 0) >= slskd._match_min_score(settings)
    }


def order_files(
    song: dict[str, Any],
    responses: list[dict[str, Any]],
    settings: dict[str, Any],
    fmt: str = '',
) -> list[dict[str, Any]]:
    """The files of a search, best guess first: the ones whose names
    Downtify's own matching accepts (marked), then who can send now, then
    the better quality for a track in format *fmt*."""

    responses = lb._responses_with_slots(responses)
    accepted = _accepted(song, responses, settings)
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for row in _files(responses):
        row['match_score'] = accepted.get(lb.candidate_id(row), 0)
        # An album shared twice by one peer is listed once.
        rows.setdefault((row['username'], _name(row)), row)

    def key(row: dict[str, Any]) -> tuple:
        return (
            not row['match_score'],
            not row.get('hasFreeUploadSlot'),
            _quality_rank(row, fmt),
            -lb._row_kbps(row),
            int(row.get('queueLength') or 0),
        )

    return sorted(rows.values(), key=key)[:FILE_LIMIT]


def public_file(row: dict[str, Any], length: float) -> dict[str, Any]:
    """What the page shows of a file."""

    shown = lb.public_candidate(row, length)
    return {
        **{k: v for k, v in shown.items() if k not in {'score', 'best'}},
        'matches': bool(row.get('match_score')),
        'speed': int(row.get('uploadSpeed') or 0),
    }


def search_files(
    entry: dict[str, Any],
    settings: dict[str, Any],
    query: str = '',
    *,
    fmt: str = '',
    client: Any = None,
    cancel_check: Optional[Callable[[], None]] = None,
) -> list[dict[str, Any]]:
    """The files slskd finds for a library track (*entry*: its tags, *fmt*
    its format), or for *query* when the admin typed their own words. ``[]`` when nobody
    shares any; :class:`~downtify.upgrade.low_bitrate.UpgradeError` when
    slskd can't be asked."""

    client = client or slskd.SlskdClient(settings)
    if not settings.get('enabled') or not client.configured():
        raise lb.UpgradeError('slskd_off')
    if not client.can_connect():
        raise lb.UpgradeError('slskd_unreachable')
    song = lb.song_for_entry(entry)
    typed = slskd._soulseek_words(query)
    queries = (
        [typed]
        if typed
        else slskd._slskd_search_queries(slskd.snapshot_spotify_metadata(song))
    )
    if not queries:
        raise lb.UpgradeError('no_tags')
    asked = False
    with slskd.maintenance_slot(settings, cancel_check):
        deadline = slskd._slskd_deadline(settings)
        for text in queries:
            if cancel_check:
                cancel_check()
            if slskd._past_deadline(deadline):
                break
            search_id = client.start_search(text) or ''
            if not search_id:
                continue
            try:
                done = client.wait_search_complete(
                    search_id,
                    text,
                    deadline=deadline,
                    cancel_check=cancel_check,
                )
                if not done:
                    empty = getattr(client, 'last_search_empty', False)
                    asked = asked or empty is True
                    continue
                asked = True
                found = order_files(
                    song, client.search_responses(search_id), settings, fmt
                )
            finally:
                client.delete_search(search_id)
            if found:
                return found
    if not asked:
        raise lb.UpgradeError('search_failed')
    return []


class Searches:
    """Each track's latest search, and the files they found."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._searches: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._files: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def begin(self, file: str, query: str) -> Callable[[], None]:
        """Start a search for *file*, ending the one before it; its cancel
        check, which raises :class:`Superseded` once it isn't wanted."""

        mine = {'state': 'searching', 'query': query, 'files': [], 'error': ''}
        with self._lock:
            self._searches.pop(file, None)
            self._searches[file] = mine
            while len(self._searches) > KEPT_SEARCHES:
                self._searches.popitem(last=False)

        def check() -> None:
            if self._searches.get(file) is not mine:
                raise Superseded

        return check

    def finish(
        self,
        file: str,
        check: Callable[[], None],
        rows: list[dict[str, Any]],
        length: float = 0,
        error: str = '',
    ) -> None:
        """Keep what the search *check* belongs to found."""

        with self._lock:
            try:
                check()
            except Superseded:
                return
            for row in rows:
                key = lb.candidate_id(row)
                self._files.pop(key, None)
                self._files[key] = {
                    'username': row['username'],
                    'filename': row['filename'],
                    'size': int(row.get('size') or 0),
                }
            while len(self._files) > KEPT_FILES:
                self._files.popitem(last=False)
            self._searches[file].update(
                state='error' if error else 'done',
                error=error,
                files=[public_file(row, length) for row in rows],
            )

    def view(self, file: str) -> dict[str, Any]:
        """``{state, query, files, error}``; ``state`` is ``none``,
        ``searching``, ``done`` or ``error``."""

        with self._lock:
            found = self._searches.get(file)
            if found is None:
                return {'state': 'none', 'query': '', 'files': [], 'error': ''}
            return dict(found)

    def forget(self, file: str) -> bool:
        """End *file*'s search. The files stay known, for a retry."""

        with self._lock:
            return self._searches.pop(file, None) is not None

    def file(self, file_id: str) -> Optional[dict[str, Any]]:
        """``{username, filename, size}`` of a file a search found."""

        with self._lock:
            row = self._files.get(file_id)
            return dict(row) if row else None


def _not_the_transfer(target: Path) -> Callable[[Path], bool]:
    """slskd's folder can hold the library too: the track itself, and any
    file older than this download, is never taken for the file asked for."""

    started = time.time() - MTIME_SLACK
    own = target.resolve()

    def skip(path: Path) -> bool:
        try:
            return path.resolve() == own or path.stat().st_mtime < started
        except OSError:
            return True

    return skip


def replace_with_file(
    target: Path,
    row: dict[str, Any],
    settings: dict[str, Any],
    *,
    bitrate: str = '320',
    write_replaygain: bool = False,
    progress_cb: Optional[lb.ProgressCallback] = None,
    client: Any = None,
) -> dict[str, Any]:
    """Download the file *row* names and replace *target*'s audio with it
    (:func:`downtify.upgrade.audio_replace.replace_from_file`, whose answer
    this is). Raises :class:`~downtify.upgrade.audio_replace.ReplaceError`
    with *target* untouched."""

    # The picked file's own name, not the track's: that is what lands in
    # slskd's folder, and the admin chose it whatever its tags say.
    song = {'name': Path(_name(row)).stem, 'artists': []}
    try:
        found = lb.fetch_candidate(
            song,
            settings,
            row,
            client=client,
            progress_cb=progress_cb,
            skip=_not_the_transfer(target),
            check_tags=False,
        )
    except lb.UpgradeError as exc:
        raise audio_replace.ReplaceError(
            FETCH_ERRORS.get(exc.code, FETCH_ERRORS['transfer_failed'])
        ) from exc
    if progress_cb is not None:
        progress_cb(96.0, 'Checking the new audio', 'slskd')
    staged = audio_replace.upload_staging_path(
        target, audio_replace.upload_format(found.name), unique=True
    )
    try:
        shutil.copyfile(found, staged)
        return audio_replace.replace_from_file(
            target,
            staged,
            bitrate=bitrate,
            write_replaygain=write_replaygain,
        )
    finally:
        staged.unlink(missing_ok=True)
        # The track has its own copy, or refused this one: slskd's goes, so
        # it doesn't join the library as a second song.
        lb.discard_transfer(found, settings)


#: What the queue says when the file can't be had.
FETCH_ERRORS = {
    'slskd_off': 'Soulseek (slskd) is off or not set up',
    'slskd_unreachable': 'Soulseek (slskd) did not answer',
    'enqueue_failed': 'This user did not accept the download: pick another',
    'transfer_failed': 'The file did not arrive in time: pick another',
}
