"""Playlist and album pictures at the best size there is.

A watched playlist's picture is saved beside its M3U, and an album's as
``cover.jpg`` in its folder. Older downloads kept whatever size was
asked for then: Spotify's 300 px picture, or 320 px for a mix whose page
only listed that one. Two things bring them up to date:

* **By itself.** Every watch check saves the playlist's picture at the
  biggest size its service has (:func:`save_watch_cover`, with
  :mod:`downtify.tagging.cover_variants` asking for the sizes the page
  doesn't list), and an album's ``cover.jpg`` follows a bigger song
  cover (:mod:`downtify.library.album_covers`).
* **On request.** :class:`CoverCheck` goes through every watched
  playlist and every album folder at once: **Check covers** only lists
  what could be bigger, **Upgrade covers** also replaces those pictures.
  It is started from Settings, the Doctor or the Maintenance page.

A saved picture is never swapped for a smaller copy of the same picture
(a bigger size that didn't answer this time). A new picture on the
service replaces the old one whatever its size, as before.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger

from downtify.downloads.naming import temporary_name
from downtify.library import album_covers
from downtify.tagging import cover_variants
from downtify.tagging.image_size import image_short_side

RECORD_FILE = 'playlist_covers.json'
#: Items listed in a check's result; the counts cover them all.
ITEMS_MAX = 500
#: Pause between two playlists, so a check of hundreds of watches never
#: sends Spotify a burst of page requests.
LOOKUP_PAUSE_SECONDS = 1.0

REPLACE = 'replace'
KEEP = 'keep'


class CoverRecords:
    """Which picture (its address without the size) and what size each
    saved playlist picture is, by the picture file's path. Kept in the
    data folder: after a restart a check still knows that a smaller
    answer is the same picture."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._rows: Optional[dict[str, dict[str, Any]]] = None

    def configure(self, path: Optional[Path]) -> None:
        with self._lock:
            self._path = path
            self._rows = None

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._rows is not None:
            return self._rows
        rows: dict[str, dict[str, Any]] = {}
        if self._path is not None:
            try:
                raw = json.loads(self._path.read_text(encoding='utf-8'))
                if isinstance(raw, dict):
                    rows = {
                        str(k): v
                        for k, v in raw.items()
                        if isinstance(v, dict)
                    }
            except (OSError, ValueError):
                rows = {}
        self._rows = rows
        return rows

    def get(self, cover_path: Path) -> Optional[dict[str, Any]]:
        with self._lock:
            return self._load().get(str(cover_path))

    def put(self, cover_path: Path, picture: str, px: int) -> None:
        with self._lock:
            rows = self._load()
            row = {'picture': picture, 'px': int(px)}
            if rows.get(str(cover_path)) == row:
                return
            rows[str(cover_path)] = row
            if self._path is None:
                return
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self._path.with_suffix('.tmp')
                temporary.write_text(json.dumps(rows), encoding='utf-8')
                temporary.replace(self._path)
            except OSError:
                logger.opt(exception=True).warning(
                    'Could not save {}', self._path
                )


records = CoverRecords()


def configure(data_dir: Path) -> None:
    """Keep the records in *data_dir* (at startup)."""

    records.configure(Path(data_dir) / RECORD_FILE)


def decide(
    saved_px: int,
    record: Optional[dict[str, Any]],
    picture: str,
    new_px: int,
) -> str:
    """Whether a newly fetched playlist picture replaces the saved one.

    * Nothing saved, or the new one is bigger: replace.
    * The same picture as recorded, not bigger: keep (a bigger size that
      failed this time must not make the picture smaller).
    * Another picture than recorded: replace, whatever its size - the
      playlist got a new picture on its service.
    * No record (saved before this was kept): a smaller one is kept, so
      a picture is never made smaller on a guess; the same size replaces
      it, as before.
    """

    if saved_px <= 0 or new_px > saved_px:
        return REPLACE
    if record:
        return KEEP if record.get('picture') == picture else REPLACE
    return KEEP if new_px < saved_px else REPLACE


@dataclass
class SavedCover:
    path: Optional[Path]
    changed: bool = False
    before: int = 0
    after: int = 0
    #: The saved picture is bigger than what was fetched and was kept:
    #: worth asking again on the next check.
    kept_bigger: bool = False


def _download(url: str) -> Optional[bytes]:
    # Late import: the downloader imports most of Downtify.
    from downtify.downloads import downloader  # noqa: PLC0415

    return downloader._download_cover(url)


def fetch_best(url: str) -> tuple[Optional[bytes], int]:
    """The picture at *url* at the biggest size its service has, and that
    size (short side, px)."""

    data = _download(url)
    if not data:
        return None, 0
    return data, image_short_side(data)


def save_watch_cover(
    url: str,
    m3u_path: Path,
    *,
    fetched: Optional[tuple[Optional[bytes], int]] = None,
) -> SavedCover:
    """Save the playlist picture at *url* beside *m3u_path*, biggest size
    first, by the :func:`decide` rule. ``path`` is ``None`` when nothing
    could be fetched or written."""

    cover_path = Path(m3u_path).with_suffix('.jpg')
    data, new_px = fetched if fetched is not None else fetch_best(url)
    if not data:
        return SavedCover(None)
    picture = cover_variants.picture_id(url)
    try:
        old = cover_path.read_bytes() if cover_path.is_file() else b''
    except OSError:
        old = b''
    saved_px = image_short_side(old) if old else 0
    if old == data:
        records.put(cover_path, picture, new_px)
        return SavedCover(cover_path, False, saved_px, saved_px)
    if decide(saved_px, records.get(cover_path), picture, new_px) == KEEP:
        return SavedCover(
            cover_path, False, saved_px, saved_px, new_px < saved_px
        )
    try:
        # The cover can land before the first track, so the playlist's
        # folder may not exist yet.
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = cover_path.with_name(
            temporary_name(cover_path.name, '.downtify-new')
        )
        temporary.write_bytes(data)
        temporary.replace(cover_path)
    except OSError:
        logger.opt(exception=True).warning(
            'Could not write playlist cover {}', cover_path
        )
        return SavedCover(None)
    records.put(cover_path, picture, new_px)
    return SavedCover(cover_path, True, saved_px, new_px)


# ── Check covers / Upgrade covers ─────────────────────────────────────


@dataclass
class PlaylistTarget:
    """A watched playlist whose picture the check looks at."""

    name: str
    m3u_path: Path
    #: Asks the service for the picture's address (blocking). Raises or
    #: returns '' when there is none.
    lookup: Callable[[], str]


@dataclass
class AlbumTarget:
    folder: Path
    name: str
    #: The folder's songs, each with its cover size as listed (0 = read).
    songs: list[tuple[Path, int]] = field(default_factory=list)


ITEM_UPGRADED = 'upgraded'
ITEM_CAN_UPGRADE = 'can_upgrade'
ITEM_FAILED = 'failed'


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _blank_counts() -> dict[str, int]:
    return {
        'upgraded': 0,
        'can_upgrade': 0,
        'best': 0,
        'none': 0,
        'failed': 0,
    }


class CoverCheck:
    """One check of every watched playlist's and album folder's picture,
    run in a thread. ``look_only`` lists what could be bigger and writes
    nothing."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._status: dict[str, Any] = {'state': 'idle'}
        self.on_finish: Optional[Callable[[dict[str, Any]], None]] = None

    @property
    def active(self) -> bool:
        return self._status.get('state') == 'running'

    def status(self) -> dict[str, Any]:
        with self._lock:
            out = dict(self._status)
            out['counts'] = dict(out.get('counts') or {})
            out['items'] = list(out.get('items') or [])
            return out

    def stop(self) -> None:
        self._stop.set()

    def start(
        self,
        prepare: Callable[[], tuple[list[PlaylistTarget], list[AlbumTarget]]],
        *,
        look_only: bool,
        sleep: Callable[[float], None] = time.sleep,
        wait: bool = False,
    ) -> dict[str, Any]:
        """Run a check in a thread. *prepare* lists what to look at; it
        runs in that thread too, since listing a big library takes a
        while."""

        with self._lock:
            if self._status.get('state') == 'running':
                raise ValueError('A cover check is already running')
            self._stop.clear()
            self._status = {
                'state': 'running',
                'look_only': look_only,
                'phase': 'listing',
                'done': 0,
                'total': 0,
                'playlists': 0,
                'albums': 0,
                'counts': _blank_counts(),
                'items': [],
                'started_at': _now(),
                'finished_at': None,
                'error': None,
            }
        thread = threading.Thread(
            target=self._run,
            args=(prepare, look_only, sleep),
            name='cover-check',
            daemon=True,
        )
        self._thread = thread
        thread.start()
        if wait:
            thread.join()
        return self.status()

    # The run ------------------------------------------------------------

    def _count(self, key: str, item: Optional[dict[str, Any]] = None) -> None:
        with self._lock:
            self._status['counts'][key] += 1
            self._status['done'] += 1
            if item is not None and len(self._status['items']) < ITEMS_MAX:
                self._status['items'].append(item)

    def _run(
        self,
        prepare: Callable[[], tuple[list[PlaylistTarget], list[AlbumTarget]]],
        look_only: bool,
        sleep: Callable[[float], None],
    ) -> None:
        state = 'done'
        error = None
        try:
            playlists, albums = prepare()
            with self._lock:
                self._status.update(
                    phase='playlists',
                    total=len(playlists) + len(albums),
                    playlists=len(playlists),
                    albums=len(albums),
                )
            for index, target in enumerate(playlists):
                if index:
                    sleep(LOOKUP_PAUSE_SECONDS)
                if self._stop.is_set():
                    state = 'stopped'
                    break
                self._playlist(target, look_only)
            if state != 'stopped':
                with self._lock:
                    self._status['phase'] = 'albums'
                for target in albums:
                    if self._stop.is_set():
                        state = 'stopped'
                        break
                    self._album(target, look_only)
        except Exception as exc:
            logger.opt(exception=True).warning('Cover check failed')
            state, error = 'failed', str(exc)[:200]
        with self._lock:
            self._status['state'] = state
            self._status['error'] = error
            self._status['finished_at'] = _now()
            # Biggest gains first.
            self._status['items'].sort(
                key=lambda i: (i.get('state') == ITEM_FAILED, -i['gain'])
            )
            final = dict(self._status)
        counts = final['counts']
        logger.info(
            'Cover check {} ({}): {} upgraded, {} could be bigger, {} '
            'already the best, {} without a picture, {} failed',
            state,
            'look only' if look_only else 'upgrade',
            counts['upgraded'],
            counts['can_upgrade'],
            counts['best'],
            counts['none'],
            counts['failed'],
        )
        if self.on_finish is not None:
            try:
                self.on_finish(final)
            except Exception:
                logger.opt(exception=True).debug('cover check: on_finish')

    @staticmethod
    def _item(
        kind: str, name: str, before: int, after: int, state: str
    ) -> dict[str, Any]:
        return {
            'kind': kind,
            'name': name,
            'before': before,
            'after': after,
            'gain': max(0, after - before),
            'state': state,
        }

    def _playlist(self, target: PlaylistTarget, look_only: bool) -> None:
        cover_path = target.m3u_path.with_suffix('.jpg')
        try:
            url = target.lookup()
        except Exception:
            logger.opt(exception=True).debug(
                'cover check: no picture address for {}', target.name
            )
            url = ''
        if not url:
            self._count('none')
            return
        data, new_px = fetch_best(url)
        if not data:
            self._count(
                'failed',
                self._item('playlist', target.name, 0, 0, ITEM_FAILED),
            )
            return
        try:
            saved_px = (
                image_short_side(cover_path.read_bytes())
                if cover_path.is_file()
                else 0
            )
        except OSError:
            saved_px = 0
        if new_px <= saved_px:
            self._count('best')
            return
        if look_only:
            self._count(
                'can_upgrade',
                self._item(
                    'playlist',
                    target.name,
                    saved_px,
                    new_px,
                    ITEM_CAN_UPGRADE,
                ),
            )
            return
        saved = save_watch_cover(url, target.m3u_path, fetched=(data, new_px))
        if saved.path is None or not saved.changed:
            self._count(
                'failed',
                self._item(
                    'playlist', target.name, saved_px, saved_px, ITEM_FAILED
                ),
            )
            return
        self._count(
            'upgraded',
            self._item(
                'playlist',
                target.name,
                saved.before,
                saved.after,
                ITEM_UPGRADED,
            ),
        )

    def _album(self, target: AlbumTarget, look_only: bool) -> None:
        found = album_covers.check_folder(target.folder, target.songs)
        if found is None:
            self._count('none')
            return
        if not found.can_upgrade:
            self._count('best')
            return
        if look_only:
            self._count(
                'can_upgrade',
                self._item(
                    'album',
                    target.name,
                    found.before,
                    found.after,
                    ITEM_CAN_UPGRADE,
                ),
            )
            return
        if album_covers.upgrade_folder(found):
            self._count(
                'upgraded',
                self._item(
                    'album',
                    target.name,
                    found.before,
                    found.after,
                    ITEM_UPGRADED,
                ),
            )
        else:
            self._count(
                'failed',
                self._item(
                    'album',
                    target.name,
                    found.before,
                    found.before,
                    ITEM_FAILED,
                ),
            )


check = CoverCheck()
