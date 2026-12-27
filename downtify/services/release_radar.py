"""The Release Radar playlist: the newest songs of the watched artists.

:mod:`downtify.monitor.release_radar` decides what is on it; this module
reads the artist watches and the library, and keeps the playlist in step:

* Each account switches it on for itself (``release_radar`` in its
  preferences, off by default) and gets the artists it watches.
* The admins' radar is an M3U file, so Navidrome and other media servers
  show it - one file, like the liked songs. It holds the artists of every
  admin who switched it on, and of the watches that belong to nobody.
* Everyone else's is kept in memory only (``state.release_radar``) and
  listed in Downtify and the apps, so nobody finds another user's
  playlist in the shared music folder.

It is brought up to date after an artist check, when the switch is
turned, and once an hour: songs drop off by themselves. The play counts of
the releases on it are read from YouTube Music once a day, one request per
album.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from loguru import logger

from downtify.library.catalog import LibraryContext
from downtify.library.paths import library_stored_path, locate_library_file
from downtify.library.paths_cache import forget_cached_playlists
from downtify.monitor import release_radar as radar
from downtify.monitor.core import PlaylistMonitorDB
from downtify.playlists import m3u
from downtify.playlists.reserved import RADAR_PLAYLIST_NAME
from downtify.services import batches
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.sources import providers

PREFERENCE = 'release_radar'

REFRESH_SECONDS = 3600.0
FIRST_DELAY_SECONDS = 5.0
#: After an artist check: the next artist's is likely on its way.
SETTLE_SECONDS = 30.0
#: Play counts are read again after this.
PLAYS_MAX_AGE = timedelta(hours=20)
#: At most this many albums a time, one request each.
PLAYS_PER_ROUND = 40
PLAYS_PAUSE_SECONDS = 1.0

_LOCK = threading.Lock()


def _accounts() -> tuple[set[int], set[int]]:
    """Who switched the radar on: ``(admins, everyone else)``."""

    admins: set[int] = set()
    users: set[int] = set()
    store = state.auth.users if state.auth is not None else None
    for user in store.list() if store is not None else []:
        user_id = int(user['id'])
        if store.preferences(user_id).get(PREFERENCE):
            (admins if user.get('role') == 'admin' else users).add(user_id)
    return admins, users


class _Songs:
    """The songs of a release that the library has, read once each."""

    def __init__(self, db: PlaylistMonitorDB, ctx: LibraryContext) -> None:
        self._db = db
        self._ctx = ctx
        self._tracks: dict[int, dict[str, list[dict[str, Any]]]] = {}
        self._files: dict[int, dict[str, dict[int, str]]] = {}
        self._library: Any = None
        self._library_read = False

    def _located(self, stored: Optional[str]) -> str:
        """*stored* as the Library lists it, ``''`` when it is gone."""

        if not stored:
            return ''
        ctx = self._ctx
        full = locate_library_file(
            stored, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        if full is None:
            return ''
        return library_stored_path(
            full, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )

    def _found(self, song: dict[str, Any]) -> str:
        """The file of a song the watch's record has lost: moved, or in
        another format since."""

        if not self._library_read:
            self._library = batches.library_songs()
            self._library_read = True
        if self._library is None:
            return ''
        return self._located(self._library.find(song))

    def of(self, release: radar.RadarRelease) -> list[dict[str, Any]]:
        watch = release.playlist_id
        if watch not in self._tracks:
            self._tracks[watch] = self._db.catalogue.tracks(watch)
            self._files[watch] = self._db.releases.files(watch)
        best: list[dict[str, Any]] = []
        for album_id in release.album_ids:
            recorded = self._files[watch].get(album_id, {})
            if not recorded:
                # Nothing of it was downloaded or linked by the watch.
                continue
            songs = []
            for track in self._tracks[watch].get(album_id, []):
                file = self._located(
                    recorded.get(track['position'])
                ) or self._found(track)
                if file:
                    songs.append({**track, 'file': file})
            if len(songs) > len(best):
                best = songs
        return best


def _releases(
    db: PlaylistMonitorDB, accounts: Iterable[int], today: date
) -> list[radar.RadarRelease]:
    wanted = set(accounts)
    rows = [
        row
        for row in db.catalogue.all_rows()
        if int(row['user_id'] or 0) in wanted
    ]
    return radar.recent_releases(rows, today)


def _write(songs: list[dict[str, Any]], ctx: LibraryContext) -> bool:
    """Bring the admins' M3U in line with *songs*; whether it changed."""

    path = m3u.m3u_path_for(ctx.download_dir, RADAR_PLAYLIST_NAME)
    if not songs:
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        forget_cached_playlists()
        return True
    if path.is_file() and m3u.read_m3u_tracks(
        path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    ) == [song['file'] for song in songs]:
        # Media servers read a file again whose date changed.
        return False
    m3u.write_m3u(
        ctx.download_dir,
        RADAR_PLAYLIST_NAME,
        [
            {
                'filename': song['file'],
                'title': song['name'],
                'artist': ', '.join(song['artists']),
                'duration': song['duration'],
            }
            for song in songs
        ],
        slskd_dir=ctx.slskd_dir,
        extra_dirs=ctx.extra_dirs,
    )
    return True


def refresh(today: Optional[date] = None) -> bool:
    """Bring every radar up to date; whether one changed."""

    db = state.monitor_db
    if db is None or state.downloader is None:
        return False
    today = today or date.today()
    with _LOCK:
        admins, users = _accounts()
        ctx = app_state.library_context()
        songs = _Songs(db, ctx)
        shared: list[dict[str, Any]] = []
        if admins:
            # Watches from before accounts belong to nobody, like likes.
            shared = radar.pick_songs(
                _releases(db, admins | {0}, today), songs.of, today
            )
        changed = _write(shared, ctx)
        own = {
            user_id: [
                song['file']
                for song in radar.pick_songs(
                    _releases(db, {user_id}, today), songs.of, today
                )
            ]
            for user_id in users
        }
        changed = changed or own != state.release_radar
        state.release_radar = own
    return changed


def _plays_due(row: radar.RadarRelease, now: datetime) -> bool:
    try:
        read = datetime.fromisoformat(row.plays_read_at)
    except ValueError:
        return True
    return now - read > PLAYS_MAX_AGE


def read_plays(today: Optional[date] = None) -> int:
    """Read how often the songs of the albums and EPs on a radar are
    played, where that is a day old. Returns how many were read."""

    db = state.monitor_db
    if db is None or state.settings.get('library_only'):
        return 0
    today = today or date.today()
    admins, users = _accounts()
    accounts = admins | users | ({0} if admins else set())
    if not accounts:
        return 0
    now = datetime.now(timezone.utc)
    due: dict[str, list[int]] = {}
    for release in _releases(db, accounts, today):
        if (
            release.release_type != 'single'
            and release.youtube_id
            and radar.on_radar(release, today)
            and _plays_due(release, now)
        ):
            due.setdefault(release.youtube_id, []).append(release.playlist_id)
    read = 0
    for album_id, watches in list(due.items())[:PLAYS_PER_ROUND]:
        if read:
            time.sleep(PLAYS_PAUSE_SECONDS)
        plays: dict[str, int] = {}
        for title, count in providers.album_play_counts(album_id):
            key = radar.play_key(title)
            plays[key] = max(count, plays.get(key, 0))
        for watch in watches:
            db.catalogue.store_plays(watch, album_id, plays)
        read += 1
    return read


async def update() -> None:
    """:func:`refresh`, and tell open pages when a radar changed."""

    try:
        changed = await asyncio.to_thread(refresh)
    except Exception:
        # The loop tries again; a folder that can't be written must not
        # fail the request that turned the switch.
        logger.exception('Release Radar: could not be updated')
        return
    if changed:
        await state.connections.broadcast({'type': 'playlists_changed'})


async def switched() -> None:
    """Someone turned the switch: show it at once, and have the loop read
    the play counts it goes by."""

    await update()
    radar.changed()


async def switch_off(user_id: int) -> None:
    """Take *user_id*'s radar away; its songs stay in the library."""

    if state.auth is not None and user_id:
        await asyncio.to_thread(
            state.auth.users.set_preferences, user_id, {PREFERENCE: False}
        )
    await update()


async def release_radar_loop() -> None:
    """Background task: keep the radars up to date."""

    wake = asyncio.Event()
    loop = asyncio.get_running_loop()

    def changed() -> None:
        loop.call_soon_threadsafe(wake.set)

    radar.on_change(changed)
    try:
        await asyncio.sleep(FIRST_DELAY_SECONDS)
        while True:
            wake.clear()
            try:
                await update()
                if await asyncio.to_thread(read_plays):
                    await update()
            except Exception:
                logger.exception('Release Radar: play counts not read')
            try:
                await asyncio.wait_for(wake.wait(), REFRESH_SECONDS)
            except asyncio.TimeoutError:
                continue
            await asyncio.sleep(SETTLE_SECONDS)
    finally:
        radar.on_change(None)
