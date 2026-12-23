"""Periodic playlist monitoring and automatic downloading."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import os
import re
import sqlite3
import threading
import weakref
from collections.abc import AsyncIterator, Awaitable, Iterable, Iterator
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from time import monotonic
from typing import Any, Callable, Optional

from loguru import logger

from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database
from downtify.core.db.dialect import insert_returning_id
from downtify.downloads.downloader import (
    ATTEMPT_REJECTED,
    DOWNLOAD_EXECUTOR,
    MAX_PARALLEL_DOWNLOADS,
    Downloader,
    ProgressCallback,
    save_playlist_cover,
    source_attempts,
)
from downtify.downloads.naming import file_name_key
from downtify.downloads.policy import DownloadPolicy, DownloadPolicyBlocked
from downtify.downloads.queue import queue_pause
from downtify.integrations import notifications, spotify_companion
from downtify.integrations.navidrome import (
    _effective_navidrome_settings,
    cache_navidrome_song_id,
    enrich_song_from_library_file,
    follow_playlist_rename,
    sync_playlist_to_navidrome,
)
from downtify.integrations.navidrome_index import NavidromeIndex
from downtify.library import user_folders
from downtify.library.cache_keys import file_content_key
from downtify.library.external import extra_dirs_from_settings
from downtify.library.library_only import enabled, policy
from downtify.library.metadata_cache import LibraryMetadataCache
from downtify.library.paths import (
    locate_library_file,
    slskd_dir_from_downloader,
)
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.library.songs import LibrarySongs, same_recording, song_identity
from downtify.library.track_index import TrackIndex, normalize_spotify_track_id
from downtify.library.track_owners import TrackOwners
from downtify.metadata import (
    apple_catalogue,
    deezer,
    deezer_access,
    listenbrainz_playlists,
    musicbrainz,
    spotify,
    spotify_throttle,
)
from downtify.monitor import reconcile_log, retry_backoff, watch_reads
from downtify.monitor.artist_catalogue import (
    ArtistCatalogue,
    release_day,
    release_key,
    upcoming,
    watch_kinds,
)
from downtify.monitor.artist_catalogue import wanted as release_wanted
from downtify.monitor.artist_release_store import ArtistReleaseStore
from downtify.monitor.discovery_rotation import DiscoveryRotation
from downtify.monitor.release_files import matches_release
from downtify.monitor.watch_history import (
    OUTCOME_DOWNLOADED,
    OUTCOME_LINKED,
    WatchHistoryStore,
)
from downtify.player.podcasts import PodcastStore, sync_show
from downtify.playlists import cover_upgrade, m3u
from downtify.playlists import names as playlist_names
from downtify.playlists.catalog import PlaylistCatalog
from downtify.playlists.hidden import HiddenSongs, PlaylistHiddenSongs
from downtify.playlists.spotify_cache import PlaylistSpotifyCache
from downtify.sources import providers
from downtify.tagging.cover_cache import CoverArtCache

MONITOR_LOOP_INTERVAL = 60  # seconds between loop sweeps
# Let queued downloads get going before watches list releases, then
# bring the hourly filesystem scan back last.
_WATCH_RESUME_DELAY = 8
_RECONCILE_RESUME_DELAY = 15
_RECONCILE_PAGE = 500
#: How long the scheduler spends downloading for one watch before it
#: moves on to the next. The scheduler checks watches one at a time, so a
#: big backfill or a slow source would otherwise hold up every other
#: watch for hours. The watch stays due and carries on at the next sweep,
#: after the others had their turn.
WATCH_CHECK_BUDGET_SECONDS = 30 * 60


class CheckBudget:
    """The time one scheduled check may spend starting downloads."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.deadline = monotonic() + seconds
        self.ran_out = False

    def start(self) -> None:
        """Start the clock now: time spent waiting for a turn (see
        :data:`CHECKS_AT_ONCE`) isn't the check's."""

        self.deadline = monotonic() + self.seconds

    def spent(self) -> bool:
        if not self.ran_out and monotonic() >= self.deadline:
            self.ran_out = True
        return self.ran_out


#: The running scheduled check's budget; ``None`` for a check someone
#: started (it runs on its own, beside the scheduler).
_check_budget: ContextVar[Optional[CheckBudget]] = ContextVar(
    '_check_budget', default=None
)


def _budget_spent() -> bool:
    budget = _check_budget.get()
    return budget is not None and budget.spent()


def _checked_now() -> dict[str, Any]:
    """``last_checked`` for the end of a check - left out when the check
    ran out of time, so the watch is still due and carries on."""

    budget = _check_budget.get()
    if budget is not None and budget.ran_out:
        return {}
    return {'last_checked': _now_iso()}


# Seconds between filesystem reconciliation sweeps (see reconcile_loop).
RECONCILE_LOOP_INTERVAL = 3600
MINUTES_PER_DAY = 1440

SYNC_TIME_ENV_VAR = 'DOWNTIFY_MONITOR_SYNC_TIME'


@dataclass
class LibraryStores:
    """The library stores a sweep keeps up to date (see ``api.state``)."""

    track_index: Optional[TrackIndex] = None
    playlist_catalog: Optional[PlaylistCatalog] = None
    navidrome_index: Optional[NavidromeIndex] = None
    metadata_cache: Optional[LibraryMetadataCache] = None
    cover_cache: Optional[CoverArtCache] = None
    playlist_spotify_cache: Optional[PlaylistSpotifyCache] = None
    track_owners: Optional[TrackOwners] = None
    # Songs the owner hid from a playlist: never listed or fetched again.
    playlist_hidden: Optional[PlaylistHiddenSongs] = None
    # The library listing rows (file, artist, title, duration): an artist
    # watch links a song the library already holds under another name
    # instead of downloading it again (see downtify.library.songs).
    listing: Optional[Callable[[], list[dict[str, Any]]]] = None
    # What else follows a playlist renamed on its source (see
    # follow_source_name): its sharing, its import record, its owner,
    # and whether someone gave it a name of their own in Downtify.
    playlist_shares: Optional[Any] = None
    external_playlist_imports: Optional[Any] = None
    manual_playlist_owners: Optional[Any] = None
    named_by_user: Optional[Callable[[str], bool]] = None
    # The folder a watch owner's downloads go into (issue #695); ``None``
    # (or answering ``None``): the music folder itself.
    user_folder: Optional[Callable[[int], Optional[str]]] = None
    # Queues the music video of a song a watch just downloaded, given the
    # song and its library path (with **Download music videos** on, see
    # downtify.downloads.music_video). It only queues: videos are saved
    # one at a time on their own thread, so the sweep never waits.
    music_video: Optional[Callable[[dict[str, Any], str], Any]] = None


def _for_owner(
    song: dict[str, Any], library: Optional[LibraryStores], owner_id: int
) -> dict[str, Any]:
    """*song*, to be saved in the watch owner's own folder when they
    have one (see :mod:`downtify.library.user_folders`)."""

    hook = library.user_folder if library is not None else None
    if hook is None or not owner_id:
        return song
    try:
        folder = hook(owner_id)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not pick the folder of user {}', owner_id
        )
        return song
    return user_folders.with_folder(song, folder)


def _queue_music_video(
    library: Optional[LibraryStores],
    song: dict[str, Any],
    filename: str,
    observed: dict[str, Any],
) -> None:
    """Hand a song a watch just downloaded to ``library.music_video``
    (best effort). Only a download gets its video: a song the downloader
    found already there (*observed* has ``reused``) is left as it is."""

    hook = library.music_video if library is not None else None
    if hook is None or not filename or observed.get('reused'):
        return
    try:
        hook(song, filename)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not queue the music video of {}', filename
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sync_anchor_time() -> Optional[time]:
    """Parse ``DOWNTIFY_MONITOR_SYNC_TIME`` (``HH:MM``, 24h, local time).

    Returns ``None`` when unset or malformed, in which case scheduling
    falls back to the plain ``last_checked + interval`` behavior. Only
    read from the environment at call time (not cached) so it can be
    changed without a restart of the whole process in tests, and so a
    typo doesn't get baked in for the process lifetime.
    """
    raw = os.getenv(SYNC_TIME_ENV_VAR, '').strip()
    if not raw:
        return None
    hour_str, _, minute_str = raw.partition(':')
    try:
        hour = int(hour_str)
        minute = int(minute_str) if minute_str else 0
        return time(hour, minute)
    except ValueError:
        logger.warning(
            '{}={!r} is not a valid HH:MM time; ignoring it.',
            SYNC_TIME_ENV_VAR,
            raw,
        )
        return None


def _next_due_at(last: datetime, interval_minutes: int) -> datetime:
    """Compute when *last*'s next check is due.

    For sub-day intervals this is simply ``last + interval``. For
    intervals that are a whole number of days (daily, weekly, every 2
    weeks, monthly), the result is additionally snapped to the
    :data:`SYNC_TIME_ENV_VAR` time-of-day when it's set, so all
    day-or-longer playlists sync at the same configured hour (e.g.
    ``03:00``) instead of at whatever time the playlist happened to be
    added or last checked. The date component always advances by at
    least one full interval, so the snap never moves the due time
    earlier than an unsnapped ``last + interval`` would allow.
    """
    due = last + timedelta(minutes=interval_minutes)
    if interval_minutes % MINUTES_PER_DAY != 0:
        return due
    anchor = _sync_anchor_time()
    if anchor is None:
        return due
    local_due = due.astimezone()
    anchored_local = local_due.replace(
        hour=anchor.hour, minute=anchor.minute, second=0, microsecond=0
    )
    return anchored_local.astimezone(timezone.utc)


def _is_due(last_checked: Optional[str], interval_minutes: int) -> bool:
    if last_checked is None:
        return True
    try:
        last = datetime.fromisoformat(last_checked)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= _next_due_at(
            last, interval_minutes
        )
    except ValueError:
        return True


KIND_PLAYLIST = 'playlist'
KIND_ARTIST = 'artist'
#: A podcast watch. ``spotify_id`` (the watch table's generic unique-key
#: column) holds the show's RSS feed URL for this kind — there is no
#: Spotify id involved. See ``downtify.player.podcasts`` for everything else
#: about the show (retention, episodes, tags): this table only knows
#: how to schedule the check.
KIND_PODCAST = 'podcast'

SOURCE_SPOTIFY = 'spotify'
SOURCE_YOUTUBE_MUSIC = 'youtube_music'
SOURCE_DEEZER = 'deezer'
DEEZER_PLAYLIST_PREFIX = 'deezer:playlist:'
SOURCE_MUSICBRAINZ = 'musicbrainz'
#: A ListenBrainz playlist: one playlist by its id, or the newest
#: Weekly Exploration / Weekly Jams / Daily Jams made for a listener
#: (:mod:`downtify.metadata.listenbrainz_playlists`).
SOURCE_LISTENBRAINZ = 'listenbrainz'
#: The key (``spotify_id`` column) of an artist watch followed through
#: MusicBrainz alone - an artist YouTube Music doesn't have - before the
#: artist's MusicBrainz id. Every other artist watch is keyed by its
#: YouTube Music channel id (``UC...``).
MUSICBRAINZ_ARTIST_PREFIX = 'musicbrainz:artist:'


def musicbrainz_artist_key(artist_id: str) -> str:
    """The watch key of an artist followed through MusicBrainz alone."""

    return MUSICBRAINZ_ARTIST_PREFIX + artist_id


def musicbrainz_artist_of(watch_key: str) -> str:
    """The MusicBrainz artist id of a MusicBrainz-only artist watch's
    key, else ``''`` (the key is a YouTube Music channel id)."""

    key = str(watch_key or '')
    if key.startswith(MUSICBRAINZ_ARTIST_PREFIX):
        return key[len(MUSICBRAINZ_ARTIST_PREFIX) :]
    return ''


#: The kinds of release an artist watch can download (YouTube Music's own
#: 'Album' / 'Single' / 'EP' split). A watch stores the ones it wants as a
#: comma-separated list, in this order.
RELEASE_ALBUM = 'album'
RELEASE_SINGLE = 'single'
RELEASE_EP = 'ep'
RELEASE_TYPES = (RELEASE_ALBUM, RELEASE_SINGLE, RELEASE_EP)
ALL_RELEASE_TYPES = ','.join(RELEASE_TYPES)


def normalize_release_types(value: Any) -> str:
    """*value* (a list or a comma-separated string) as the stored form:
    the known release types it names, in :data:`RELEASE_TYPES` order.
    ``""`` when it names none - callers treat that as invalid rather than
    silently watching nothing."""

    if isinstance(value, str):
        items = value.split(',')
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        return ''
    wanted = {str(item).strip().lower() for item in items}
    return ','.join(t for t in RELEASE_TYPES if t in wanted)


def release_type_of(album: dict[str, Any]) -> str:
    """The :data:`RELEASE_TYPES` entry of a discography release. YouTube
    Music labels each one 'Album', 'Single' or 'EP'; anything else (or no
    label) counts as an album, which is what the albums shelf defaults
    to."""

    label = str(album.get('release_type') or '').strip().lower()
    return label if label in {RELEASE_SINGLE, RELEASE_EP} else RELEASE_ALBUM


def watch_source(url: str) -> str:
    """The service a watch was added from, read off the URL it was added with.

    Anything that isn't a YouTube Music or Deezer URL is Spotify, which is
    what every watch was before the other services existed, so older rows
    need no migration.
    """
    if providers.parse_youtube_url(url or '') is not None:
        return SOURCE_YOUTUBE_MUSIC
    if deezer.parse_deezer_url(url or '') is not None:
        return SOURCE_DEEZER
    if musicbrainz.parse_artist_url(url or ''):
        return SOURCE_MUSICBRAINZ
    if listenbrainz_playlists.parse_url(url or '') is not None:
        return SOURCE_LISTENBRAINZ
    return SOURCE_SPOTIFY


def parse_playlist_url(url: str) -> Optional[tuple[str, str]]:
    """``(source, playlist_id)`` for a supported public playlist URL."""
    parsed = spotify.parse_spotify_url(url or '')
    if parsed is not None and parsed[0] == 'playlist':
        return SOURCE_SPOTIFY, parsed[1]
    youtube_parsed = providers.parse_youtube_url(url or '')
    if youtube_parsed is not None and youtube_parsed[0] == 'playlist':
        return SOURCE_YOUTUBE_MUSIC, youtube_parsed[1]
    deezer_parsed = deezer.parse_deezer_url(url or '')
    if deezer_parsed is not None and deezer_parsed[0] == 'playlist':
        return SOURCE_DEEZER, deezer_parsed[1]
    listenbrainz_parsed = listenbrainz_playlists.parse_url(url or '')
    if listenbrainz_parsed is not None:
        return SOURCE_LISTENBRAINZ, listenbrainz_parsed[1]
    return None


def playlist_watch_key(source: str, playlist_id: str) -> str:
    """The key (``spotify_id`` column) a playlist watch is stored under:
    the playlist's own id, namespaced for Deezer, whose ids are bare
    numbers. :func:`fetch_playlist` and friends accept either form."""

    if source == SOURCE_DEEZER:
        return DEEZER_PLAYLIST_PREFIX + playlist_id
    if source == SOURCE_LISTENBRAINZ:
        return listenbrainz_playlists.KEY_PREFIX + playlist_id.removeprefix(
            listenbrainz_playlists.KEY_PREFIX
        )
    return playlist_id


def fetch_playlist(
    source: str, playlist_id: str
) -> tuple[str, list[dict[str, Any]]]:
    """``(name, tracks)`` of a public playlist (blocking)."""
    if source == SOURCE_LISTENBRAINZ:
        key = playlist_watch_key(source, playlist_id)
        name, tracks, _id = listenbrainz_playlists.read_watch(key)
        return listenbrainz_playlists.watch_name(key, name), tracks
    if source == SOURCE_YOUTUBE_MUSIC:
        return providers.playlist_info_and_tracks_from_id(playlist_id)
    if source == SOURCE_DEEZER:
        return deezer.playlist_info_and_tracks(
            playlist_id.removeprefix(DEEZER_PLAYLIST_PREFIX)
        )
    return spotify.playlist_info_and_tracks(playlist_id)


def fetch_playlist_tracks(
    source: str, playlist_id: str
) -> list[dict[str, Any]]:
    """Every track of a public playlist (blocking)."""
    if source == SOURCE_SPOTIFY:
        return spotify.playlist_tracks_from_id(playlist_id)
    if source in {SOURCE_DEEZER, SOURCE_LISTENBRAINZ}:
        return fetch_playlist(source, playlist_id)[1]
    return providers.playlist_tracks_from_id(playlist_id)


def fetch_playlist_named(
    source: str, playlist_id: str
) -> tuple[str, list[dict[str, Any]]]:
    """``(name, tracks)`` of a watched playlist (blocking), with no more
    requests than :func:`fetch_playlist_tracks`: the name comes with the
    songs. ``''`` when the service gave none."""

    if source == SOURCE_DEEZER:
        name, tracks = fetch_playlist(source, playlist_id)
        return ('' if name == playlist_id else name), tracks
    if source == SOURCE_LISTENBRAINZ:
        # A "newest Weekly Exploration" watch has no name of its own (each
        # week's playlist is dated), so it is never followed as a rename.
        name, tracks, _id = listenbrainz_playlists.read_watch(
            playlist_watch_key(source, playlist_id)
        )
        return name, tracks
    tracks = fetch_playlist_tracks(source, playlist_id)
    service = 'spotify' if source == SOURCE_SPOTIFY else 'youtube_music'
    return playlist_names.seen(service, playlist_id), tracks


def fetch_playlist_cover_url(source: str, playlist_id: str) -> str:
    """Largest playlist cover art available on its service (blocking)."""
    if source == SOURCE_LISTENBRAINZ:
        # ListenBrainz playlists have no picture of their own.
        return ''
    if source == SOURCE_YOUTUBE_MUSIC:
        return providers.playlist_cover_url_from_id(playlist_id)
    if source == SOURCE_DEEZER:
        return deezer.playlist_cover_url_from_id(
            playlist_id.removeprefix(DEEZER_PLAYLIST_PREFIX)
        )
    return spotify.playlist_cover_url_from_id(playlist_id)


def download_playlist_cover(
    source: str,
    playlist_id: str,
    m3u_path: Path,
    settings: dict[str, Any],
) -> Optional[Path]:
    """Save the playlist's cover art beside *m3u_path*, when enabled.

    No-ops when ``download_cover_art_playlists`` is off. A cover
    fetch/write failure is logged and swallowed — it must never fail
    the playlist download itself, which has already succeeded by the
    time this runs.
    """
    if not settings.get('download_cover_art_playlists'):
        return None
    try:
        cover_url = fetch_playlist_cover_url(source, playlist_id)
    except Exception:
        logger.opt(exception=True).warning(
            'Failed to resolve playlist cover art for {} ({})',
            playlist_id,
            source,
        )
        return None
    if not cover_url:
        return None
    return save_playlist_cover(cover_url, m3u_path)


@dataclass
class MonitoredPlaylist:
    id: int
    spotify_id: str
    name: str
    url: str
    interval_minutes: int
    enabled: bool
    last_checked: Optional[str]
    last_track_count: int
    created_at: str
    # 'playlist' watches a playlist's tracks; 'artist' watches a YouTube
    # Music artist's discography for new releases. ``spotify_id`` is just
    # the unique key a watch is addressed by: the Spotify or YouTube Music
    # playlist id, or for an artist the YouTube Music channel id.
    # Who watches (``0``: before accounts could own anything).
    user_id: int = 0
    kind: str = KIND_PLAYLIST
    # Artist watches only: which release types to download (see
    # :data:`RELEASE_TYPES`), and whether to skip everything the artist
    # had already released when the watch started ("new releases only").
    release_types: str = ALL_RELEASE_TYPES
    new_only: bool = False
    # Set while a "new releases only" watch still has to record the
    # artist's current discography as already there (see check_artist).
    baseline_pending: bool = False
    # Artist watches: the artist's Deezer id, whose discography is read
    # alongside YouTube Music's ('' until found).
    deezer_id: str = ''
    # Artist watches: the artist's Apple Music id, whose releases are read
    # once Deezer has closed its public API ('' until found).
    apple_id: str = ''
    # Artist watches: the artist's MusicBrainz id, whose release groups
    # fill in what the other catalogues miss ('' until found).
    musicbrainz_id: str = ''
    # Artist watches: the MusicBrainz secondary types this watch lets in
    # (``musicbrainz.KINDS`` names, comma-separated); ``None`` follows
    # the ``artist_watch_musicbrainz_kinds`` setting.
    musicbrainz_kinds: Optional[str] = None

    @property
    def source(self) -> str:
        return watch_source(self.url)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop('baseline_pending')
        data['release_types'] = [t for t in self.release_types.split(',') if t]
        return {**data, 'source': self.source}


class PlaylistMonitorDB:
    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'monitor')
        self._path = None if self.db.path is None else str(self.db.path)
        self._init_db()
        self.releases = ArtistReleaseStore(self._connect)
        # Each artist's whole catalogue, and the user's per-release choice.
        self.catalogue = ArtistCatalogue(self._connect)
        self.download_policy = DownloadPolicy(self._connect)
        # What each watch added and failed to (provenance and statistics).
        self.history = WatchHistoryStore(self._connect)
        # ListenBrainz discovery watches: songs that left the playlist
        # and what happens to them (downtify/monitor/discovery_rotation.py).
        self.discovery = DiscoveryRotation(self._connect)

    @contextlib.contextmanager
    def _connect(self) -> Iterator[Connection]:
        with self.db.connect() as conn:
            # SQLite needs this per connection for ON DELETE CASCADE.
            # PostgreSQL always enforces foreign keys.
            if conn.dialect is Dialect.SQLITE:
                conn.execute('PRAGMA foreign_keys = ON')
            yield conn

    def _init_db(self) -> None:
        # PostgreSQL gets the final schema from the migrations.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS monitored_playlists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    spotify_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    url TEXT NOT NULL,
                    interval_minutes INTEGER NOT NULL DEFAULT 60,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_checked TEXT,
                    last_track_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(spotify_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS downloaded_tracks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    playlist_id INTEGER NOT NULL,
                    track_spotify_id TEXT NOT NULL,
                    downloaded_at TEXT NOT NULL,
                    FOREIGN KEY (playlist_id) REFERENCES monitored_playlists(id)
                        ON DELETE CASCADE,
                    UNIQUE(playlist_id, track_spotify_id)
                );
                CREATE TABLE IF NOT EXISTS seen_albums (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    playlist_id INTEGER NOT NULL,
                    album_id TEXT NOT NULL,
                    name TEXT,
                    seen_at TEXT NOT NULL,
                    FOREIGN KEY (playlist_id) REFERENCES monitored_playlists(id)
                        ON DELETE CASCADE,
                    UNIQUE(playlist_id, album_id)
                );
            """)
            # Migrations: artist watch options, and releases a "new
            # releases only" watch skipped (as opposed to downloaded).
            for statement in (
                'ALTER TABLE monitored_playlists ADD COLUMN release_types '
                f"TEXT NOT NULL DEFAULT '{ALL_RELEASE_TYPES}'",
                'ALTER TABLE monitored_playlists ADD COLUMN new_only '
                'INTEGER NOT NULL DEFAULT 0',
                'ALTER TABLE monitored_playlists ADD COLUMN baseline_pending '
                'INTEGER NOT NULL DEFAULT 0',
                'ALTER TABLE seen_albums ADD COLUMN skipped '
                'INTEGER NOT NULL DEFAULT 0',
            ):
                try:
                    conn.execute(statement)
                except sqlite3.OperationalError:
                    pass
            # Migration: add filename column if it doesn't exist yet
            try:
                conn.execute(
                    'ALTER TABLE downloaded_tracks ADD COLUMN filename TEXT'
                )
            except Exception:
                pass
            # Migration: watches used to be playlists only.
            try:
                conn.execute(
                    'ALTER TABLE monitored_playlists ADD COLUMN kind TEXT '
                    f"NOT NULL DEFAULT '{KIND_PLAYLIST}'"
                )
            except Exception:
                pass
            # Migration: one watch per URL became one watch per URL and
            # owner, so two accounts can follow the same playlist.
            columns = {
                row[1]
                for row in conn.execute(
                    'PRAGMA table_info(monitored_playlists)'
                )
            }
            if 'user_id' not in columns:
                conn.execute('PRAGMA foreign_keys = OFF')
                try:
                    # Same shape as above, plus the owner (keep in sync;
                    # 'album,single,ep' is ALL_RELEASE_TYPES).
                    conn.execute("""
                        CREATE TABLE monitored_playlists_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            spotify_id TEXT NOT NULL,
                            name TEXT NOT NULL,
                            url TEXT NOT NULL,
                            interval_minutes INTEGER NOT NULL DEFAULT 60,
                            enabled INTEGER NOT NULL DEFAULT 1,
                            last_checked TEXT,
                            last_track_count INTEGER NOT NULL DEFAULT 0,
                            created_at TEXT NOT NULL,
                            kind TEXT NOT NULL DEFAULT 'playlist',
                            release_types TEXT NOT NULL
                                DEFAULT 'album,single,ep',
                            new_only INTEGER NOT NULL DEFAULT 0,
                            baseline_pending INTEGER NOT NULL DEFAULT 0,
                            user_id INTEGER NOT NULL DEFAULT 0,
                            UNIQUE(spotify_id, user_id)
                        )
                    """)
                    conn.execute("""
                        INSERT INTO monitored_playlists_new
                        (id, spotify_id, name, url, interval_minutes,
                         enabled, last_checked, last_track_count,
                         created_at, kind, release_types, new_only,
                         baseline_pending, user_id)
                        SELECT id, spotify_id, name, url, interval_minutes,
                               enabled, last_checked, last_track_count,
                               created_at, kind, release_types, new_only,
                               baseline_pending, 0
                        FROM monitored_playlists ORDER BY id
                    """)
                    conn.execute('DROP TABLE monitored_playlists')
                    conn.execute(
                        'ALTER TABLE monitored_playlists_new '
                        'RENAME TO monitored_playlists'
                    )
                finally:
                    conn.execute('PRAGMA foreign_keys = ON')
            # Migration: an artist watch's same artist on Deezer (see
            # _deezer_releases), found by name on its first check. After
            # the rebuild above, which only knows the older columns.
            try:
                conn.execute(
                    'ALTER TABLE monitored_playlists ADD COLUMN deezer_id '
                    "TEXT NOT NULL DEFAULT ''"
                )
            except sqlite3.OperationalError:
                pass
            # Migration: the same artist on MusicBrainz (see
            # _musicbrainz_releases).
            try:
                conn.execute(
                    'ALTER TABLE monitored_playlists ADD COLUMN '
                    "musicbrainz_id TEXT NOT NULL DEFAULT ''"
                )
            except sqlite3.OperationalError:
                pass
            # Migration: the same artist on Apple Music (see
            # _apple_releases).
            try:
                conn.execute(
                    'ALTER TABLE monitored_playlists ADD COLUMN apple_id '
                    "TEXT NOT NULL DEFAULT ''"
                )
            except sqlite3.OperationalError:
                pass
            # Migration: a watch's own MusicBrainz release kinds (NULL:
            # the setting's).
            try:
                conn.execute(
                    'ALTER TABLE monitored_playlists ADD COLUMN '
                    'musicbrainz_kinds TEXT'
                )
            except sqlite3.OperationalError:
                pass

    def add_playlist(
        self,
        spotify_id: str,
        name: str,
        url: str,
        interval_minutes: int = 60,
        kind: str = KIND_PLAYLIST,
        release_types: str = ALL_RELEASE_TYPES,
        new_only: bool = False,
        user_id: int = 0,
    ) -> MonitoredPlaylist:
        with self._connect() as conn:
            new_id = insert_returning_id(
                conn,
                """INSERT INTO monitored_playlists
                   (spotify_id, name, url, interval_minutes, enabled,
                    created_at, kind, release_types, new_only,
                    baseline_pending, user_id)
                   VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)""",
                (
                    spotify_id,
                    name,
                    url,
                    interval_minutes,
                    _now_iso(),
                    kind,
                    release_types or ALL_RELEASE_TYPES,
                    int(new_only),
                    int(new_only),
                    int(user_id or 0),
                ),
            )
            row = conn.execute(
                'SELECT * FROM monitored_playlists WHERE id = ?',
                (new_id,),
            ).fetchone()
            return _row_to_playlist(row)

    def reassign_legacy(self, user_id: int) -> int:
        """Give pre-feature watches (``user_id`` ``0``) to *user_id*."""

        if not user_id:
            return 0
        with self._connect() as conn:
            cur = conn.execute(
                'UPDATE monitored_playlists SET user_id = ? WHERE user_id = 0',
                (int(user_id),),
            )
            return cur.rowcount

    def list_playlists(
        self, user_id: Optional[int] = None
    ) -> list[MonitoredPlaylist]:
        with self._connect() as conn:
            if user_id is None:
                rows = conn.execute(
                    'SELECT * FROM monitored_playlists '
                    'ORDER BY created_at DESC'
                ).fetchall()
            else:
                rows = conn.execute(
                    'SELECT * FROM monitored_playlists WHERE user_id = ? '
                    'ORDER BY created_at DESC',
                    (int(user_id),),
                ).fetchall()
        return [_row_to_playlist(r) for r in rows]

    def get_playlist(self, playlist_id: int) -> Optional[MonitoredPlaylist]:
        with self._connect() as conn:
            row = conn.execute(
                'SELECT * FROM monitored_playlists WHERE id = ?',
                (playlist_id,),
            ).fetchone()
            return _row_to_playlist(row) if row else None

    def get_by_spotify_id(
        self, spotify_id: str, user_id: Optional[int] = None
    ) -> Optional[MonitoredPlaylist]:
        with self._connect() as conn:
            if user_id is None:
                row = conn.execute(
                    'SELECT * FROM monitored_playlists WHERE spotify_id = ? '
                    'ORDER BY id LIMIT 1',
                    (spotify_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    'SELECT * FROM monitored_playlists WHERE spotify_id = ? '
                    'AND user_id = ?',
                    (spotify_id, int(user_id)),
                ).fetchone()
            return _row_to_playlist(row) if row else None

    def delete_playlist(self, playlist_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                'DELETE FROM monitored_playlists WHERE id = ?',
                (playlist_id,),
            )
            deleted = cur.rowcount > 0
        if deleted:
            watch_reads.reads.forget(playlist_id)
        return deleted

    def update_playlist(
        self, playlist_id: int, **kwargs: Any
    ) -> Optional[MonitoredPlaylist]:
        allowed = {
            'interval_minutes',
            'enabled',
            'last_checked',
            'last_track_count',
            'name',
            'url',
            'release_types',
            'new_only',
            'baseline_pending',
            'deezer_id',
            'apple_id',
            'musicbrainz_id',
            'musicbrainz_kinds',
        }
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return self.get_playlist(playlist_id)
        set_clause = ', '.join(f'{k} = ?' for k in updates)
        # Flags are BIGINT columns; PostgreSQL rejects a bool for them.
        values = [
            int(v) if isinstance(v, bool) else v for v in updates.values()
        ]
        values.append(playlist_id)
        with self._connect() as conn:
            conn.execute(
                f'UPDATE monitored_playlists SET {set_clause} WHERE id = ?',
                values,
            )
            row = conn.execute(
                'SELECT * FROM monitored_playlists WHERE id = ?',
                (playlist_id,),
            ).fetchone()
            return _row_to_playlist(row) if row else None

    def retarget_playlist(
        self, playlist_id: int, spotify_id: str, name: str, url: str
    ) -> Optional[MonitoredPlaylist]:
        """Point a watch at a different playlist or artist.

        Keeps its id, interval and enabled state, but starts over like a
        new watch: the name follows the new target, and the download and
        release history of the old one is dropped. Files already in the
        library stay; ones the new target shares are reused when it's
        checked. Its ``watch_events`` stay too, naming the old target, so
        the songs it brought in keep their origin.
        """
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE monitored_playlists
                   SET spotify_id = ?, name = ?, url = ?,
                       last_checked = NULL, last_track_count = 0,
                       baseline_pending = new_only, deezer_id = '',
                       apple_id = '', musicbrainz_id = ''
                   WHERE id = ?""",
                (spotify_id, name, url, playlist_id),
            )
            if cur.rowcount == 0:
                return None
            # The old target's failures don't concern the new one.
            conn.execute(
                'DELETE FROM watch_failures WHERE playlist_id = ?',
                (playlist_id,),
            )
            conn.execute(
                'DELETE FROM downloaded_tracks WHERE playlist_id = ?',
                (playlist_id,),
            )
            conn.execute(
                'DELETE FROM seen_albums WHERE playlist_id = ?',
                (playlist_id,),
            )
            conn.execute(
                'DELETE FROM artist_release_tracks WHERE playlist_id = ?',
                (playlist_id,),
            )
            conn.execute(
                'DELETE FROM artist_catalogue WHERE playlist_id = ?',
                (playlist_id,),
            )
            conn.execute(
                'DELETE FROM artist_catalogue_tracks WHERE playlist_id = ?',
                (playlist_id,),
            )
            row = conn.execute(
                'SELECT * FROM monitored_playlists WHERE id = ?',
                (playlist_id,),
            ).fetchone()
            return _row_to_playlist(row)

    def get_track_filenames(
        self, playlist_id: int
    ) -> dict[str, Optional[str]]:
        """Return ``{track_spotify_id: filename}`` for all known tracks."""
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT track_spotify_id, filename FROM downloaded_tracks WHERE playlist_id = ?',
                (playlist_id,),
            ).fetchall()
            return {r['track_spotify_id']: r['filename'] for r in rows}

    def get_seen_album_ids(self, playlist_id: int) -> set[str]:
        """Return the album ids already processed for an artist watch."""
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT album_id FROM seen_albums WHERE playlist_id = ?',
                (playlist_id,),
            ).fetchall()
            return {r['album_id'] for r in rows}

    def mark_album_seen(
        self,
        playlist_id: int,
        album_id: str,
        name: Optional[str] = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO seen_albums
                   (playlist_id, album_id, name, seen_at, last_attempt)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(playlist_id, album_id) DO UPDATE SET
                   name=excluded.name, skipped=0,last_attempt=excluded.last_attempt""",
                (playlist_id, album_id, name, _now_iso(), _now_iso()),
            )

    def mark_albums_skipped(
        self, playlist_id: int, albums: list[dict[str, Any]]
    ) -> int:
        """Record *albums* as already there when a "new releases only"
        watch starts, without downloading them. A release that was
        downloaded before keeps its row as is. Returns how many were
        added."""

        now = _now_iso()
        added = 0
        with self._connect() as conn:
            for album in albums:
                album_id = album.get('album_id')
                if not album_id:
                    continue
                cur = conn.execute(
                    """INSERT INTO seen_albums
                       (playlist_id, album_id, name, seen_at, skipped)
                       VALUES (?, ?, ?, ?, 1)
                       ON CONFLICT(playlist_id, album_id) DO NOTHING""",
                    (playlist_id, album_id, album.get('name'), now),
                )
                added += cur.rowcount
        return added

    def forget_skipped_albums(self, playlist_id: int) -> int:
        """Drop the releases a "new releases only" watch skipped, so the
        next check downloads them - turning the option off. Returns how
        many."""

        with self._connect() as conn:
            cur = conn.execute(
                'DELETE FROM seen_albums WHERE playlist_id = ? AND skipped = 1',
                (playlist_id,),
            )
            return cur.rowcount

    def set_new_only(
        self, playlist_id: int, new_only: bool
    ) -> Optional[MonitoredPlaylist]:
        """Turn "new releases only" on or off for an artist watch.

        On: the next check records whatever the artist has released by
        then as already there (see :func:`check_artist`), so only later
        releases download. Off: the releases it skipped are forgotten, so
        the next check downloads the back catalog after all.
        """

        current = self.get_playlist(playlist_id)
        if current is None or current.new_only == new_only:
            return current
        if new_only:
            return self.update_playlist(
                playlist_id, new_only=1, baseline_pending=1
            )
        self.forget_skipped_albums(playlist_id)
        return self.update_playlist(
            playlist_id, new_only=0, baseline_pending=0
        )

    def playlists_for_track(self, track_spotify_id: str) -> set[str]:
        """Names of the watched playlists that downloaded this track."""

        tid = str(track_spotify_id or '').strip()
        if not tid:
            return set()
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT DISTINCT p.name FROM downloaded_tracks dt
                   JOIN monitored_playlists p ON p.id = dt.playlist_id
                   WHERE dt.track_spotify_id = ?""",
                (tid,),
            ).fetchall()
        return {str(row['name']) for row in rows}

    def update_filename_for_spotify(
        self, track_spotify_id: str, filename: str
    ) -> set[str]:
        """Point every watch's record of this track at ``filename``.

        Used when the track is downloaded again elsewhere (another
        playlist, a single download), so a watch doesn't keep a stale
        path. Returns the playlists that have the track.
        """

        tid = str(track_spotify_id or '').strip()
        name = str(filename or '').strip().replace('\\', '/')
        if not tid or not name:
            return set()
        with self._connect() as conn:
            conn.execute(
                """UPDATE downloaded_tracks SET filename = ?
                   WHERE track_spotify_id = ?
                   AND (filename IS NULL OR filename != ?)""",
                (name, tid, name),
            )
        self.history.rename_file(tid, name)
        return self.playlists_for_track(tid)

    def mark_track_downloaded(
        self,
        playlist_id: int,
        track_spotify_id: str,
        filename: Optional[str] = None,
        *,
        outcome: Optional[str] = None,
        provider: str = '',
        initial: bool = False,
    ) -> None:
        """Record that the watch has the track (in *filename*).

        With an *outcome* (see ``OUTCOME_*``) the addition is also logged
        in the watch's history (:mod:`downtify.monitor.watch_history`) - which
        provider fetched it, and whether it came with the watch's first
        check (*initial*, its backfill) - and any failure recorded for
        the track is cleared.
        """
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO downloaded_tracks
                   (playlist_id, track_spotify_id, downloaded_at, filename)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(playlist_id, track_spotify_id) DO UPDATE SET
                   downloaded_at=excluded.downloaded_at,
                   filename=excluded.filename""",
                (playlist_id, track_spotify_id, _now_iso(), filename),
            )
        if outcome:
            self.history.record_added(
                playlist_id,
                track_spotify_id,
                filename,
                outcome=outcome,
                provider=provider,
                initial=initial,
            )

    def list_all_downloaded_tracks(self) -> list[dict[str, Any]]:
        """Every ``downloaded_tracks`` row that has a filename, across
        every watch.

        For reports that need the full list. The hourly sweep reads
        bounded pages instead.
        """
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT playlist_id, track_spotify_id, filename
                   FROM downloaded_tracks
                   WHERE filename IS NOT NULL"""
            ).fetchall()
            return [dict(r) for r in rows]

    def _downloaded_track_page(self, after: int, through: int) -> list[Any]:
        """Read one page without holding a transaction across file I/O."""
        with self._connect() as conn:
            return conn.execute(
                """SELECT id, playlist_id, track_spotify_id, filename,
                          downloaded_at
                   FROM downloaded_tracks
                   WHERE id > ? AND id <= ? AND filename IS NOT NULL
                   ORDER BY id LIMIT ?""",
                (after, through, _RECONCILE_PAGE),
            ).fetchall()

    def _last_downloaded_track_id(self) -> int:
        with self._connect() as conn:
            return conn.execute(
                'SELECT COALESCE(MAX(id), 0) FROM downloaded_tracks'
            ).fetchone()[0]

    def _forget_missing_files(
        self, missing: list[tuple[int, str, str]]
    ) -> int:
        """Keep a track that was replaced or moved during the check."""
        with self._connect() as conn:
            return conn.executemany(
                """DELETE FROM downloaded_tracks
                   WHERE id = ? AND filename = ? AND downloaded_at = ?""",
                missing,
            ).rowcount

    def remove_downloaded_tracks(self, pairs: list[tuple[int, str]]) -> int:
        """Delete the given ``(playlist_id, track_spotify_id)`` rows.

        The track becomes eligible for the watch's next check.
        """
        if not pairs:
            return 0
        with self._connect() as conn:
            conn.executemany(
                """DELETE FROM downloaded_tracks
                   WHERE playlist_id = ? AND track_spotify_id = ?""",
                pairs,
            )
        return len(pairs)


def delete_user_watches(db: PlaylistMonitorDB, user_id: int) -> None:
    """Drop a deleted account's watches (downloaded files stay put)."""

    for watch in db.list_playlists(user_id):
        db.delete_playlist(watch.id)


def repoint_downloaded_file(db: PlaylistMonitorDB, old: str, new: str) -> int:
    """Point every record naming the file *old* at *new*: the tracks
    watches downloaded, the artist releases they recorded and the watch
    history. For a merged duplicate (see downtify.doctor.duplicate_merge), so a
    watch doesn't take its track for missing and download it again.
    Returns how many downloaded tracks moved."""

    old_name = str(old or '').strip().replace('\\', '/')
    new_name = str(new or '').strip().replace('\\', '/')
    if not old_name or not new_name or old_name == new_name:
        return 0
    with db._connect() as conn:
        moved = conn.execute(
            'UPDATE downloaded_tracks SET filename = ? WHERE filename = ?',
            (new_name, old_name),
        ).rowcount
        conn.execute(
            'UPDATE artist_release_tracks SET filename = ? WHERE filename = ?',
            (new_name, old_name),
        )
        conn.execute(
            'UPDATE watch_events SET filename = ? WHERE filename = ?',
            (new_name, old_name),
        )
    return moved


def _row_to_playlist(row: Any) -> MonitoredPlaylist:
    keys = row.keys()
    return MonitoredPlaylist(
        id=row['id'],
        spotify_id=row['spotify_id'],
        name=row['name'],
        url=row['url'],
        interval_minutes=row['interval_minutes'],
        enabled=bool(row['enabled']),
        last_checked=row['last_checked'],
        last_track_count=row['last_track_count'],
        created_at=row['created_at'],
        # Rows written before the kind migration have no column at all
        # when reading from a stale connection/schema cache.
        kind=(row['kind'] if 'kind' in keys else KIND_PLAYLIST)
        or KIND_PLAYLIST,
        user_id=int(row['user_id']) if 'user_id' in keys else 0,
        release_types=(row['release_types'] if 'release_types' in keys else '')
        or ALL_RELEASE_TYPES,
        new_only=bool(row['new_only']) if 'new_only' in keys else False,
        baseline_pending=(
            bool(row['baseline_pending'])
            if 'baseline_pending' in keys
            else False
        ),
        deezer_id=str(row['deezer_id'] or '') if 'deezer_id' in keys else '',
        apple_id=str(row['apple_id'] or '') if 'apple_id' in keys else '',
        musicbrainz_id=(
            str(row['musicbrainz_id'] or '')
            if 'musicbrainz_id' in keys
            else ''
        ),
        musicbrainz_kinds=(
            row['musicbrainz_kinds'] if 'musicbrainz_kinds' in keys else None
        ),
    )


async def _fill_from_spotify_track(song: dict[str, Any]) -> None:
    """Top up a Spotify playlist row from the track's own embed.

    Playlist embed entries are missing release year and use the playlist
    cover instead of the album cover; the per-track embed has both. The
    playlist values stay as a fallback if the per-track fetch fails.
    """
    try:
        full = await asyncio.to_thread(spotify.track_from_id, song['song_id'])
    except Exception:
        logger.opt(exception=True).warning(
            'Per-track Spotify fetch failed for {}; '
            'falling back to playlist data',
            song['song_id'],
        )
        return
    for key in ('cover_url', 'year', 'release_date', 'album_name', 'artists'):
        value = full.get(key)
        if value:
            song[key] = value
    for key in ('track_number', 'album_track_total'):
        if not song.get(key) and full.get(key):
            song[key] = full[key]
    # The track's own page is the surer word on explicit lyrics.
    if full.get('explicit'):
        song['explicit'] = True


class _ReadWhileLimited(Exception):
    """Spotify limited requests while a watch was read."""


async def _read_watch(fn: Callable[..., Any], *args: Any) -> Any:
    """``fn(*args)`` in a thread; raises :class:`_ReadWhileLimited` when
    Spotify limited requests meanwhile: the answer may be missing pages,
    so the watch is left unchecked and read again once Spotify allows,
    instead of waiting its whole interval or taking songs as removed."""

    before = spotify_throttle.limited_count()
    try:
        result = await asyncio.to_thread(fn, *args)
    except Exception as exc:
        if spotify_throttle.limited_count() != before:
            raise _ReadWhileLimited from exc
        raise
    if spotify_throttle.limited_count() != before:
        raise _ReadWhileLimited
    return result


def _limited_note(playlist: MonitoredPlaylist) -> int:
    logger.info(
        'Watch "{}": Spotify limited requests while reading it; '
        'checking it again once Spotify allows',
        playlist.name,
    )
    return 0


async def check_playlist(  # noqa: PLR0914  # one sweep: fetch, rename, songs, files
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    settings: Optional[dict[str, Any]] = None,
    library: Optional[LibraryStores] = None,
) -> int:
    """Fetch playlist, detect new tracks, download them. Returns count downloaded.

    With ``library`` stores, new tracks already in the library (by Spotify
    id, when *Overwrite existing files* is off) are linked instead of
    downloaded, every downloaded track is registered in them, and the
    playlist's catalog and Navidrome playlist are synced after the sweep.
    """
    logger.info(
        'Checking monitored playlist "{}" ({})',
        playlist.name,
        playlist.spotify_id,
    )

    from_spotify = playlist.source == SOURCE_SPOTIFY
    # The first check backfills whatever the playlist already had; the
    # statistics keep that apart from what it adds over time.
    initial = playlist.last_checked is None
    try:
        source_name, tracks = await _read_watch(
            fetch_playlist_named, playlist.source, playlist.spotify_id
        )
    except _ReadWhileLimited:
        return _limited_note(playlist)
    except spotify_companion.CompanionWaiting:
        # A personal mix the Spotify companion hasn't read yet (a new
        # watch): ask it to read this one next. Not marked as checked, so
        # nothing counts it as done.
        logger.info(
            'Watch "{}" waits for the Spotify companion to read it',
            playlist.name,
        )
        store = spotify_companion.current()
        if store is not None:
            await asyncio.to_thread(store.request, playlist.id)
        return 0
    except Exception as exc:
        logger.exception('Failed to fetch playlist {}', playlist.spotify_id)
        await asyncio.to_thread(
            db.update_playlist, playlist.id, last_checked=_now_iso()
        )
        await asyncio.to_thread(watch_reads.note_failure, playlist, exc)
        return 0
    await asyncio.to_thread(watch_reads.note_ok, playlist)
    library = library or LibraryStores()
    # Renamed on its service: the watch, the playlist and everything kept
    # under its name follow (its files further down, after the songs).
    renamed = await asyncio.to_thread(
        follow_source_name, playlist, source_name, db, downloader, library
    )
    renamed_from = playlist.name if renamed is not None else None
    playlist = renamed or playlist
    if renamed is not None:
        # Open pages list the playlists again (as after a Library rename).
        await broadcast({'type': 'playlists_changed'})
    if from_spotify and library.playlist_spotify_cache is not None:
        await asyncio.to_thread(
            library.playlist_spotify_cache.store,
            playlist.spotify_id,
            playlist.name,
            tracks,
        )
    if library.playlist_catalog is not None:
        await asyncio.to_thread(
            library.playlist_catalog.ensure_playlist,
            playlist.name,
            spotify_id=_catalog_spotify_id(playlist),
            user_id=playlist.user_id or None,
        )

    known_tracks = await asyncio.to_thread(db.get_track_filenames, playlist.id)
    # Songs the owner hid from the playlist are left out from here on:
    # not downloaded (even once their file is gone), not in the M3U.
    tracks = _without_hidden(
        tracks, _hidden_songs(library, playlist.name), known_tracks
    )
    old_m3u = ''
    if renamed_from is not None:
        old_m3u = await asyncio.to_thread(
            _move_renamed_playlist_files,
            renamed_from,
            playlist,
            tracks,
            downloader,
            known_tracks,
            settings,
        )

    pl_subdir = m3u.sanitize_playlist_name(playlist.name)

    # Filenames already known from earlier sweeps, keyed by track id,
    # topped up as each new track lands. Lets the M3U be rewritten after
    # every single download without re-resolving the whole playlist
    # against the filesystem each time (which is O(tracks) globs per
    # write, and quadratic over a large sweep).
    #
    # A track already in `downloaded_tracks` is trusted as downloaded
    # without checking whether its file is still on disk — the file may
    # have been moved elsewhere in the filesystem outside the downloads
    # directory (e.g. into a separate media library), which must not
    # cause a re-download on every single sweep. A file that's actually
    # gone (deleted, not just moved) is instead noticed and forgotten by
    # the hourly :func:`reconcile_downloaded_tracks` sweep, which is what
    # makes such a track eligible for re-download again.
    resolved: dict[str, str] = {}

    new_tracks, linked_from_library = await _split_new_tracks(
        playlist,
        tracks,
        db,
        downloader,
        library,
        known_tracks,
        resolved,
        initial=initial,
        settings=settings or {},
    )
    new_tracks = await _without_waiting_failures(db, playlist, new_tracks)

    if new_tracks:
        logger.info(
            'Found {} track(s) to download in playlist "{}"',
            len(new_tracks),
            playlist.name,
        )
    cover_changed = False
    if settings is None or settings.get('generate_m3u', True):
        # Every check, before the tracks: a picture changed on the
        # service (one uploaded in place of Spotify's four-song mosaic)
        # replaces the saved one even when no song is new.
        cover_changed = await asyncio.to_thread(
            _download_cover_for_watch, playlist, downloader, settings or {}
        )

    delay_seconds = (settings or {}).get('download_delay_seconds', 0) or 0
    track_positions = {id(t): i for i, t in enumerate(tracks)}

    downloaded = 0
    # As many songs at once as "Parallel downloads" allows (see
    # :func:`_side_by_side`); a song listed twice waits for its first copy.
    song_locks = _SongLocks()
    m3u_lock = asyncio.Lock()

    async def playlist_track(job: tuple[int, dict[str, Any]]) -> None:
        async with song_locks.hold(job[1]):
            await fetch_playlist_track(*job)

    async def fetch_playlist_track(index: int, song: dict[str, Any]) -> None:
        nonlocal downloaded
        track_id = song['song_id']
        # A paused download queue holds the sweep before each track.
        await queue_pause.wait()

        # YouTube Music rows already carry their own video's metadata.
        if from_spotify:
            await _fill_from_spotify_track(song)

        filename = None
        try:
            filename = await _fetch_watch_track(
                await asyncio.to_thread(
                    _for_owner, song, library, playlist.user_id
                ),
                playlist,
                db,
                downloader,
                broadcast,
                loop,
                subdir=pl_subdir,
                initial=initial,
                library=library,
            )
            invalidate_library_paths_cache()
            downloaded += 1
            if filename:
                resolved[track_id] = filename
                await asyncio.to_thread(
                    _register_monitored_download,
                    song,
                    filename,
                    downloader,
                    library,
                    settings or {},
                    playlist_name=playlist.name,
                    track_order=track_positions[id(song)],
                    owner_id=playlist.user_id,
                )
            if settings is None or settings.get('generate_m3u', True):
                # Rewrite the M3U after every track rather than once the
                # whole sweep finishes, so the playlist grows as it
                # downloads and a slow/hung track further down the list
                # never holds up what's already on disk. One write at a
                # time, from a copy: other songs finish meanwhile.
                async with m3u_lock:
                    await asyncio.to_thread(
                        _regenerate_m3u,
                        playlist,
                        tracks,
                        downloader,
                        dict(resolved),
                        settings=settings,
                    )
            if delay_seconds > 0 and index != len(new_tracks) - 1:
                await asyncio.sleep(delay_seconds)
        except Exception as exc:
            logger.exception('Failed to auto-download track {}', track_id)
            # Only the download itself failing makes it a failed track.
            if filename is None:
                await asyncio.to_thread(
                    _record_failure, db, playlist.id, song, exc
                )
                await broadcast(
                    _failure_event(
                        song, exc, playlist.name, 'Watch download failed'
                    )
                )

    await _side_by_side(
        enumerate(new_tracks), playlist_track, _parallel_limit(settings)
    )

    await asyncio.to_thread(
        db.update_playlist,
        playlist.id,
        last_track_count=len(tracks),
        **_checked_now(),
    )
    await asyncio.to_thread(
        _forget_stale_failures,
        db,
        playlist.id,
        {str(t.get('song_id')) for t in tracks if t.get('song_id')},
    )
    # A discovery watch (the newest Weekly Exploration...) holds this
    # week's songs: last week's leave its playlist, and are noted for
    # what its owner chose to happen to them.
    rotated = 0
    if is_discovery_watch(playlist):
        rotated = await asyncio.to_thread(
            _note_discovery, db, playlist, tracks
        )

    if (
        downloaded > 0
        or linked_from_library > 0
        or cover_changed
        or renamed_from is not None
        or rotated > 0
    ):
        known_tracks = await asyncio.to_thread(
            db.get_track_filenames, playlist.id
        )
        if (downloaded > 0 or linked_from_library > 0 or rotated > 0) and (
            settings is None or settings.get('generate_m3u', True)
        ):
            await asyncio.to_thread(
                _regenerate_m3u,
                playlist,
                tracks,
                downloader,
                None,
                known_tracks,
                settings=settings,
            )
        if renamed_from is not None and _navidrome_sync_on(settings):
            await asyncio.to_thread(
                follow_playlist_rename,
                renamed_from,
                playlist.name,
                settings or {},
                old_m3u=old_m3u,
            )
        await asyncio.to_thread(
            _sync_library_playlist,
            playlist,
            tracks,
            downloader,
            known_tracks,
            library,
            settings,
            # Navidrome imports the renamed M3U on a scan.
            trigger_scan=True if renamed_from is not None else None,
        )
    return downloaded


def follow_source_name(
    playlist: MonitoredPlaylist,
    source_name: str,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    library: LibraryStores,
) -> Optional[MonitoredPlaylist]:
    """Rename a watched playlist that was renamed on its service.

    The watch and what is kept under the playlist's name - its catalog
    rows, hidden songs, sharing, import record and owner - move to the
    new name; the M3U and Navidrome follow later in the check
    (:func:`_move_renamed_playlist_files`, :func:`follow_playlist_rename`).
    Audio files stay where they are, so nothing is downloaded again and
    Navidrome keeps their plays and ratings.

    The old name stays when someone named the playlist themselves in
    Downtify (that name is theirs), or when another playlist already has
    the new name (they are never merged). Returns the renamed watch, or
    ``None`` when nothing changed.
    """

    new = str(source_name or '').strip()
    old = playlist.name
    if playlist.kind != KIND_PLAYLIST or new in {'', old, playlist.spotify_id}:
        return None
    reason = _rename_blocked(playlist, new, db, downloader, library)
    if reason:
        logger.info(
            'Watch "{}" is called "{}" on its service now; keeping its '
            'name: {}',
            old,
            new,
            reason,
        )
        return None
    catalog = library.playlist_catalog
    if catalog is not None:
        catalog.rename_playlist(old, new)
    if library.playlist_hidden is not None:
        library.playlist_hidden.rename(old, new)
    for store, method in (
        (library.playlist_shares, 'rename'),
        (library.external_playlist_imports, 'rename'),
        (library.manual_playlist_owners, 'rename_owner'),
    ):
        if store is None:
            continue
        try:
            getattr(store, method)(old, new)
        except Exception:
            logger.opt(exception=True).warning(
                'Could not move "{}" to its new name "{}"', old, new
            )
    updated = db.update_playlist(playlist.id, name=new)
    logger.info('Watch "{}" was renamed on its service: now "{}"', old, new)
    invalidate_library_paths_cache()
    return updated


def _rename_blocked(
    playlist: MonitoredPlaylist,
    new: str,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    library: LibraryStores,
) -> str:
    """Why *playlist* can't take the name *new* (``''`` when it can)."""

    if library.named_by_user is not None:
        try:
            if library.named_by_user(playlist.name):
                return 'it has a name someone gave it in Downtify'
        except Exception:
            logger.opt(exception=True).debug(
                'Could not read the display name of "{}"', playlist.name
            )
    own = _file_key(playlist.name)
    want = _file_key(new)
    if want == own:
        # Only letter case or characters a file name can't hold changed:
        # same M3U, same keys, just the name shown.
        return ''
    for other in db.list_playlists():
        if (
            other.id != playlist.id
            and other.kind == KIND_PLAYLIST
            and _file_key(other.name) == want
        ):
            return f'the watch "{other.name}" already has that name'
    if library.playlist_catalog is not None:
        for name in library.playlist_catalog.list_playlist_names():
            if _file_key(name) == want:
                return f'the playlist "{name}" already has that name'
    found = m3u.find_m3u_for_name(
        Path(downloader.download_dir), m3u.sanitize_playlist_name(new)
    )
    if found is not None:
        return f'{found.name} already exists'
    return ''


def _file_key(name: str) -> str:
    """A playlist name as its M3U is called, case-insensitively."""

    return m3u.sanitize_playlist_name(str(name or '').strip()).casefold()


def _move_renamed_playlist_files(
    old_name: str,
    playlist: MonitoredPlaylist,
    tracks: list[dict[str, Any]],
    downloader: Downloader,
    known_tracks: dict[str, Optional[str]],
    settings: Optional[dict[str, Any]],
) -> str:
    """Give the M3U of a playlist renamed on its source (see
    :func:`follow_source_name`) the new name, and its cover with it.

    The M3U is written afresh under the new name - its folder may differ,
    so its relative paths are worked out again - and the old one goes.
    New songs land in the new name's folder; songs already downloaded
    stay where they are. Returns the old M3U's path relative to the
    downloads folder (``''`` when there was none), for Navidrome to drop
    its import of it.
    """

    download_dir = Path(downloader.download_dir)
    old = m3u.find_m3u_for_name(
        download_dir, m3u.sanitize_playlist_name(old_name)
    )
    if old is None:
        return ''
    try:
        old_rel = old.relative_to(download_dir).as_posix()
    except ValueError:
        old_rel = ''
    if settings is not None and not settings.get('generate_m3u', True):
        return ''
    new = _regenerate_m3u(
        playlist, tracks, downloader, None, known_tracks, settings=settings
    )
    if new is None or _same_file(new, old):
        # Only the letter case changed, on a file system that ignores it.
        return ''
    cover = old.with_suffix('.jpg')
    new_cover = new.with_suffix('.jpg')
    try:
        if cover.is_file() and not new_cover.exists():
            cover.replace(new_cover)
        old.unlink(missing_ok=True)
        if cover.is_file() and new_cover.is_file():
            cover.unlink(missing_ok=True)
    except OSError:
        logger.opt(exception=True).warning(
            'Could not remove the old playlist file {}', old
        )
        return ''
    logger.info('Playlist file {} is now {}', old.name, new.name)
    return old_rel


def _same_file(one: Path, other: Path) -> bool:
    try:
        return os.path.samefile(one, other)
    except OSError:
        return one.resolve() == other.resolve()


def _hidden_songs(library: LibraryStores, name: str) -> HiddenSongs:
    if library.playlist_hidden is None:
        return HiddenSongs()
    try:
        return library.playlist_hidden.songs(name)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the hidden songs of "{}"', name
        )
        return HiddenSongs()


def _without_hidden(
    tracks: list[dict[str, Any]],
    hidden: HiddenSongs,
    known_tracks: dict[str, Optional[str]],
) -> list[dict[str, Any]]:
    """*tracks* minus the songs hidden from the playlist - by source id,
    or by the file the watch recorded for them."""

    if not hidden:
        return tracks
    return [
        track
        for track in tracks
        if not hidden.hides_song(track)
        and not hidden.hides_file(known_tracks.get(track.get('song_id') or ''))
    ]


def _catalog_spotify_id(playlist: MonitoredPlaylist) -> Optional[str]:
    """The playlist catalog keys playlists by Spotify id; a YouTube Music
    watch has none."""

    return playlist.spotify_id if playlist.source == SOURCE_SPOTIFY else None


async def _split_new_tracks(
    playlist: MonitoredPlaylist,
    tracks: list[dict[str, Any]],
    db: PlaylistMonitorDB,
    downloader: Downloader,
    library: LibraryStores,
    known_tracks: dict[str, Optional[str]],
    resolved: dict[str, str],
    *,
    initial: bool = False,
    settings: Optional[dict[str, Any]] = None,
) -> tuple[list[dict[str, Any]], int]:
    """``(tracks to download, number linked from the library)``.

    Tracks the watch already recorded are skipped (and their filenames
    added to ``resolved``). With *Overwrite existing files* off, a new
    track the library already holds is recorded for the watch instead of
    being downloaded again (as :data:`OUTCOME_LINKED`): by its Spotify id
    in the track index, else as the same song (:func:`_same_song_in_library`).

    The second lookup is what stops a long-finished playlist from growing
    (issue #573): Spotify swaps a playlist entry for the same song under
    a new id (a re-release, a remaster, another market's copy), the new
    id is unknown to the watch and to the index, and the name-based check
    misses a title that changed (``… - Remastered 2011``).
    """

    new_tracks: list[dict[str, Any]] = []
    linked = 0
    link_existing = not getattr(downloader, 'overwrite_existing_files', True)
    settings = settings or {}
    # The library by song, read once per sweep and only when needed.
    songs: list[Optional[LibrarySongs]] = []
    for track in tracks:
        tid = track.get('song_id')
        if not tid:
            continue
        if tid in known_tracks:
            stored = known_tracks[tid]
            if stored is not None:
                resolved[tid] = stored
            continue
        existing = (
            await asyncio.to_thread(
                _library_file_for, track, downloader, library, settings
            )
            if link_existing
            else None
        )
        if not existing and link_existing:
            if not songs:
                songs.append(await asyncio.to_thread(_library_songs, library))
            existing = await asyncio.to_thread(
                _same_song_in_library,
                track,
                songs[0],
                downloader,
                library,
                settings,
            )
        if not existing:
            logger.debug(
                'Watch "{}": {} ({}) is new to the watch and not in the '
                'library; downloading it',
                playlist.name,
                track.get('name'),
                tid,
            )
            new_tracks.append(track)
            continue
        await asyncio.to_thread(
            functools.partial(
                db.mark_track_downloaded,
                playlist.id,
                tid,
                existing,
                outcome=OUTCOME_LINKED,
                initial=initial,
            )
        )
        resolved[tid] = existing
        linked += 1
    if linked:
        logger.info(
            'Linked {} track(s) already in the library into playlist "{}"',
            linked,
            playlist.name,
        )
    return new_tracks, linked


async def _without_waiting_failures(
    db: PlaylistMonitorDB,
    playlist: MonitoredPlaylist,
    tracks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """*tracks* without the failing songs that wait for their next try
    (:mod:`downtify.monitor.retry_backoff`)."""

    if not tracks:
        return tracks
    waiting = await asyncio.to_thread(
        retry_backoff.waiting_for_watch,
        getattr(db, 'history', None),
        playlist.id,
    )
    if not waiting:
        return tracks
    kept = [t for t in tracks if str(t.get('song_id') or '') not in waiting]
    if len(kept) < len(tracks):
        logger.info(
            'Watch "{}": {} failing song(s) wait for their next try '
            '(the next at {})',
            playlist.name,
            len(tracks) - len(kept),
            min(waiting.values()).isoformat(timespec='minutes'),
        )
    return kept


async def _fetch_watch_track(
    song: dict[str, Any],
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    *,
    subdir: str,
    initial: bool,
    library: Optional[LibraryStores] = None,
) -> str:
    """Download one new track of a playlist watch and record it, with
    how it went (see :func:`_outcome_of`), then queue its music video
    (see :func:`_queue_music_video`). Raises when it failed."""

    observed: dict[str, Any] = {}
    progress = _progress_cb(song, playlist.name, broadcast, loop, observed)
    async with (
        _download_slot(song, playlist.name, broadcast),
        queue_pause.running(),
    ):
        filename = await loop.run_in_executor(
            DOWNLOAD_EXECUTOR,
            lambda: downloader.download(song, progress, subdir=subdir),
        )
    await asyncio.to_thread(
        functools.partial(
            db.mark_track_downloaded,
            playlist.id,
            song['song_id'],
            filename,
            outcome=_outcome_of(observed),
            provider=observed.get('provider', ''),
            initial=initial,
        )
    )
    _queue_music_video(library, song, filename, observed)
    return filename


def _outcome_of(observed: dict[str, Any]) -> str:
    """What a finished download was, from its progress messages: the
    downloader found the song already on disk, or fetched it."""

    return OUTCOME_LINKED if observed.get('reused') else OUTCOME_DOWNLOADED


def _record_failure(
    db: PlaylistMonitorDB,
    playlist_id: int,
    song: dict[str, Any],
    error: BaseException,
) -> None:
    """Best effort: a failure that can't be recorded is only logged."""

    try:
        db.history.record_failure(playlist_id, song, str(error))
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record the failure of {}', song.get('song_id')
        )


class ReleaseMismatchError(ValueError):
    """A watched artist's song downloaded, but the file it gave doesn't
    match the release it was fetched for (see ``matches_release``)."""


def _failure_event(
    song: dict[str, Any],
    error: BaseException,
    playlist_name: str,
    message: str,
    observed: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """The queue's ``error`` message for a watch song that failed: the
    headline *message*, the error itself (``detail``) and what each audio
    source did (``sources``, see :func:`downloader.source_attempts`)."""

    sources = source_attempts(error)
    provider = str((observed or {}).get('provider') or '')
    if isinstance(error, ReleaseMismatchError) and provider:
        # The download worked; the release check refused the file.
        sources.append({
            'provider': provider,
            'result': ATTEMPT_REJECTED,
            'reason': 'release_mismatch',
            'detail': str(error),
        })
    event = {
        'song': song,
        'status': 'error',
        'message': message,
        'detail': str(error)[:300],
        'sources': sources,
        'playlist_name': playlist_name,
    }
    if sources:
        # The badge names the last source tried.
        event['provider'] = sources[-1]['provider']
    return event


def is_discovery_watch(playlist: MonitoredPlaylist) -> bool:
    """Whether *playlist* follows the newest Weekly Exploration (or
    Weekly Jams, Daily Jams) ListenBrainz made for someone."""

    if playlist.kind != KIND_PLAYLIST:
        return False
    if playlist.source != SOURCE_LISTENBRAINZ:
        return False
    kind, _user = listenbrainz_playlists.split_key(playlist.spotify_id)
    return bool(kind)


def _note_discovery(
    db: PlaylistMonitorDB,
    playlist: MonitoredPlaylist,
    tracks: list[dict[str, Any]],
) -> int:
    """Note which songs left a discovery watch's playlist; how many
    left it with this check."""

    try:
        known = db.get_track_filenames(playlist.id)
        return db.discovery.note_check(
            playlist.id,
            {str(t.get('song_id')) for t in tracks if t.get('song_id')},
            known,
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Could not note the songs that left watch "{}"', playlist.name
        )
        return 0


def _forget_stale_failures(
    db: PlaylistMonitorDB, playlist_id: int, track_ids: set[str]
) -> None:
    try:
        db.history.forget_failures_except(playlist_id, track_ids)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not prune the failures of watch {}', playlist_id
        )


def _library_file_for(
    song: dict[str, Any],
    downloader: Downloader,
    library: LibraryStores,
    settings: Optional[dict[str, Any]] = None,
) -> Optional[str]:
    """The library path already holding ``song`` per the track index.

    The configured external music folders count (an ``ext/…`` entry is
    found there, not forgotten as missing); an entry whose file is gone
    everywhere is forgotten."""

    tid = normalize_spotify_track_id(song)
    if not tid or library.track_index is None:
        return None
    stored = library.track_index.lookup(tid)
    if not stored:
        return None
    if _locate(stored, downloader, settings or {}):
        return stored
    library.track_index.forget(tid)
    return None


def _same_song_in_library(
    song: dict[str, Any],
    songs: Optional[LibrarySongs],
    downloader: Downloader,
    library: LibraryStores,
    settings: Optional[dict[str, Any]] = None,
) -> Optional[str]:
    """The library file holding ``song`` under another id: the same ISRC,
    else the same song key and length (:mod:`downtify.library.songs`).

    The file is then indexed under ``song``'s Spotify id too, so the next
    sweep (and the playlist catalog) finds it straight away."""

    if songs is None:
        return None
    found = songs.find(song)
    if not found:
        return None
    full = _locate(found, downloader, settings or {})
    if full is None:
        return None
    logger.info(
        'Linking {!r} ({}) to {} already in the library (same song under '
        'another id)',
        song.get('name'),
        song.get('song_id'),
        found,
    )
    if library.track_index is not None:
        try:
            library.track_index.register_song(song, found, full_path=full)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not index {} for {}', found, song.get('song_id')
            )
    return found


def _record_sweep_owner(
    library: LibraryStores,
    full: Path,
    owner_id: int,
    stored_path: str = '',
) -> None:
    """Attribute a sweep download to the watch owner (best effort)."""

    if not owner_id or library.track_owners is None:
        return
    try:
        key = file_content_key(full)
        if key:
            library.track_owners.add(key, owner_id, stored_path)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record sweep owner for {}', full
        )


def _record_artist_sweep_owner(
    library: LibraryStores,
    filename: str,
    downloader: Downloader,
    owner_id: int,
) -> None:
    """Attribute an artist-watch download (best effort)."""

    if not owner_id or library.track_owners is None:
        return
    try:
        full = locate_library_file(
            filename,
            Path(downloader.download_dir),
            slskd_dir_from_downloader(downloader),
        )
        if full is None:
            return
        key = file_content_key(full)
        if key:
            library.track_owners.add(key, owner_id, filename)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record sweep owner for {}', filename
        )


def _register_monitored_download(
    song: dict[str, Any],
    filename: str,
    downloader: Downloader,
    library: LibraryStores,
    settings: dict[str, Any],
    *,
    playlist_name: str,
    track_order: int,
    owner_id: int = 0,
) -> None:
    """Record a track a sweep downloaded in the library stores."""

    download_dir = Path(downloader.download_dir)
    slskd_dir = slskd_dir_from_downloader(downloader)
    full = locate_library_file(filename, download_dir, slskd_dir)
    if full is None:
        return
    _record_sweep_owner(library, full, owner_id, filename)
    try:
        if library.track_index is not None:
            library.track_index.register_song(song, filename, full_path=full)
        if library.playlist_catalog is not None:
            library.playlist_catalog.upsert_track(
                playlist_name, song, filename, full, track_order=track_order
            )
        if library.navidrome_index is not None:
            cache_navidrome_song_id(
                settings,
                song,
                filename,
                library.navidrome_index,
                download_dir=download_dir,
                slskd_dir=slskd_dir,
            )
        if library.metadata_cache is not None:
            library.metadata_cache.refresh_stored_path(
                filename, download_dir=download_dir, slskd_dir=slskd_dir
            )
        if settings.get('cache_cover_art') and library.cover_cache:
            library.cover_cache.refresh_stored_path(
                filename, download_dir=download_dir, slskd_dir=slskd_dir
            )
    except Exception:
        logger.exception('Could not register {} in the library', filename)


def _sync_library_playlist(
    playlist: MonitoredPlaylist,
    tracks: list[dict[str, Any]],
    downloader: Downloader,
    known_tracks: dict[str, Optional[str]],
    library: LibraryStores,
    settings: Optional[dict[str, Any]],
    *,
    trigger_scan: Optional[bool] = None,
) -> None:
    """After a sweep: mirror the playlist's on-disk tracks into the
    catalog and, when Navidrome sync is on, update its Navidrome playlist
    (*trigger_scan*: see :func:`sync_playlist_to_navidrome`)."""

    download_dir = Path(downloader.download_dir)
    slskd_dir = slskd_dir_from_downloader(downloader)
    # A song linked from an Existing music folder (``ext/…``) belongs to
    # the playlist too: the library may live there while new downloads
    # land in the downloads folder (issue #560).
    extras = extra_dirs_from_settings(settings or {}, download_dir, slskd_dir)
    rows: list[tuple[dict[str, Any], str, Path]] = []
    for song in tracks:
        filename = known_tracks.get(song.get('song_id') or '')
        full = (
            locate_library_file(filename, download_dir, slskd_dir, extras)
            if filename
            else None
        )
        if full is not None:
            rows.append((song, filename, full))

    if library.playlist_catalog is not None and rows:
        try:
            library.playlist_catalog.replace_playlist_tracks(
                playlist.name,
                rows,
                spotify_id=_catalog_spotify_id(playlist),
                user_id=playlist.user_id or None,
            )
        except Exception:
            logger.exception(
                'Playlist catalog sync failed for "{}"', playlist.name
            )

    if not _navidrome_sync_on(settings):
        return
    songs = [
        enrich_song_from_library_file(
            {**song, 'filename': filename},
            download_dir,
            slskd_dir,
            extra_dirs=extras,
        )
        for song, filename, _full in rows
    ]
    if not songs:
        logger.warning(
            'Navidrome sync skip for "{}": no tracks on disk', playlist.name
        )
        return
    try:
        sync_playlist_to_navidrome(
            playlist.name,
            songs,
            settings,
            navidrome_index=library.navidrome_index,
            download_dir=download_dir,
            cover=saved_watch_cover(playlist, downloader),
            trigger_scan=trigger_scan,
        )
    except Exception:
        logger.exception('Navidrome sync failed for "{}"', playlist.name)


def _navidrome_sync_on(settings: Optional[dict[str, Any]]) -> bool:
    return bool(
        settings
        and settings.get('sync_navidrome', True) is not False
        and _effective_navidrome_settings(settings).get('enabled')
    )


#: Where the "Parallel downloads" limit lives (``api.state
#: .download_semaphore``, replaced when the setting changes), set by
#: :func:`share_download_slots`. A watch's downloads take a slot from it
#: like every other download, so a burst of checks - a hundred watches
#: added at once each starting its first check, "Check now", "Download
#: all missing" - never runs more downloads than the setting allows.
def _no_download_limit() -> Optional[asyncio.Semaphore]:
    return None


_download_slots: Callable[[], Optional[asyncio.Semaphore]] = _no_download_limit


def share_download_slots(
    get: Callable[[], Optional[asyncio.Semaphore]],
) -> None:
    """Make watch downloads wait for the limit *get* returns."""

    global _download_slots
    _download_slots = get


@contextlib.asynccontextmanager
async def _download_slot(
    song: dict[str, Any],
    label: str,
    broadcast: Callable[[dict[str, Any]], Any],
) -> AsyncIterator[None]:
    """Hold one "Parallel downloads" slot for a watch's download.

    While every slot is taken the song shows in the queue as waiting
    (``queued``), as a pasted link would; once it has one it shows as
    downloading.
    """

    sem = _download_slots()
    if sem is None:
        yield
        return
    if sem.locked():
        await broadcast({
            'song': song,
            'progress': 0,
            'message': '',
            'status': 'queued',
            'playlist_name': label,
        })
    async with sem:
        await queue_pause.wait_for_start()
        # It has a slot: In progress, not waiting, from now on - the
        # lookups before its first progress report take a slot too.
        await broadcast({
            'song': song,
            'progress': 0,
            'message': '',
            'status': 'downloading',
            'playlist_name': label,
        })
        yield


def _parallel_limit(settings: Optional[dict[str, Any]]) -> int:
    """How many songs one watch downloads at once: the "Parallel
    downloads" setting. The shared limit (:func:`_download_slot`) still
    bounds every download together; this only keeps one watch from
    filling the queue with waiting songs. One at a time when there is no
    shared limit to wait on."""

    if _download_slots() is None:
        return 1
    try:
        count = int((settings or {}).get('max_parallel_downloads') or 3)
    except (TypeError, ValueError):
        count = 3
    return max(1, min(count, MAX_PARALLEL_DOWNLOADS))


_DONE = object()


async def _side_by_side(
    jobs: Iterable[Any] | AsyncIterator[Any],
    work: Callable[[Any], Awaitable[None]],
    limit: int,
) -> None:
    """Run *work* on every job, at most *limit* at a time, in order.

    A watch used to download its songs one after another, so it held one
    of the "Parallel downloads" slots however many were free. *jobs* may
    be an async generator (an artist's releases are listed while their
    songs download); a job whose *work* raises is logged and the others
    go on.
    """

    queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=max(1, limit))

    async def worker() -> None:
        while True:
            job = await queue.get()
            if job is _DONE:
                return
            if _budget_spent():
                # Out of time (a scheduled check, see CheckBudget): no
                # new song starts; those running finish.
                continue
            try:
                await work(job)
            except Exception:
                logger.exception('Watch download failed')

    workers = [asyncio.create_task(worker()) for _ in range(max(1, limit))]
    try:
        # Once out of time, nothing more is lined up either.
        if hasattr(jobs, '__aiter__'):
            async for job in jobs:  # type: ignore[union-attr]
                if _budget_spent():
                    break
                await queue.put(job)
        else:
            for job in jobs:  # type: ignore[union-attr]
                if _budget_spent():
                    break
                await queue.put(job)
        for _ in workers:
            await queue.put(_DONE)
        await asyncio.gather(*workers)
    except BaseException:
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
        raise


class _SongLocks:
    """One lock per song (:func:`song_identity`), so two copies of a
    song in one sweep never download at the same time: the second waits,
    then finds the first one's file."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}

    @contextlib.asynccontextmanager
    async def hold(self, song: dict[str, Any]) -> AsyncIterator[None]:
        key = song_identity(song) or f'id:{song.get("song_id")}'
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            yield


@dataclass
class _ReleaseRun:
    """One release of an artist sweep while its songs download."""

    album: dict[str, Any]
    complete: bool
    release_tracks: dict[Any, Any]
    pending: int = 0


def _progress_cb(
    song: dict[str, Any],
    label: str,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    observed: Optional[dict[str, Any]] = None,
) -> ProgressCallback:
    """Build a downloader progress callback that broadcasts over the WS."""

    def _cb(pct: float, message: str, provider: Optional[str] = None) -> None:
        if observed is not None:
            observed['message'] = message
            observed['reused'] = message == 'Already downloaded'
            if provider:
                observed['provider'] = provider
        asyncio.run_coroutine_threadsafe(
            broadcast({
                'song': song,
                'progress': pct,
                'message': message,
                'provider': provider or '',
                'playlist_name': label,
            }),
            loop,
        )

    return _cb


#: Prefix of a release id from Deezer, telling it apart from a YouTube
#: Music browse id in ``seen_albums`` and ``artist_release_tracks``.
DEEZER_RELEASE = 'deezer:'
#: Prefix of a release id from MusicBrainz (a release group's id).
MUSICBRAINZ_RELEASE = 'mb:'
#: Prefix of a release id from Apple Music.
APPLE_RELEASE = 'apple:'


def _artist_discography(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    """Every release of a watched artist that a catalogue lists.

    YouTube Music's artist page doesn't always list everything - it
    leaves out Drake's *Views* - so, with ``artist_watch_deezer`` on,
    Deezer's discography of the same artist is read too - Apple Music's
    once Deezer has closed its public API (:func:`_apple_releases`) - and
    with ``artist_watch_musicbrainz`` on, MusicBrainz's release groups that
    neither of them lists (mixtapes, older or rarer releases - see
    :func:`_musicbrainz_releases`). A release two catalogues list is
    processed twice, but its songs are downloaded once: the sweep links
    a song the library (or this sweep) already has. Raises only when no
    source answered.

    An artist YouTube Music doesn't have is watched through MusicBrainz
    (its watch key is :func:`musicbrainz_artist_key`): YouTube Music is
    skipped and MusicBrainz is read whatever the setting says, since it
    is the watch's own catalogue.
    """

    found: list[dict[str, Any]] = []
    asked = failed = 0
    musicbrainz_only = bool(musicbrainz_artist_of(playlist.spotify_id))
    sources = []
    if not musicbrainz_only:
        sources.append((
            'YouTube Music',
            lambda: providers.artist_albums_from_channel_id(
                playlist.spotify_id
            ),
        ))
    if musicbrainz_only or settings.get('artist_watch_musicbrainz'):
        sources.append((
            'MusicBrainz',
            lambda: _musicbrainz_releases(playlist, db, settings, found),
        ))
    # Before MusicBrainz, which leaves out what the others list. Apple
    # Music needs another catalogue's list first, to know its artist by.
    if settings.get('artist_watch_deezer'):
        if not deezer_access.closed():
            first = ('Deezer', lambda: _deezer_releases(playlist, db))
            sources.insert(int(not musicbrainz_only), first)
        else:
            sources.insert(
                1,
                (
                    'Apple Music',
                    lambda: _apple_releases(playlist, db, found),
                ),
            )
    for name, read in sources:
        asked += 1
        try:
            found += read()
        except Exception:
            failed += 1
            logger.opt(exception=True).warning(
                '{} discography failed for artist "{}"', name, playlist.name
            )
    if failed == asked:
        raise RuntimeError('No discography source answered')
    return found


def _deezer_releases(
    playlist: MonitoredPlaylist, db: PlaylistMonitorDB
) -> list[dict[str, Any]]:
    """The watched artist's Deezer discography, as release summaries.

    The Deezer artist is found by name on the first check (the most
    followed artist of exactly that name) and kept on the watch. When a
    "new releases only" watch gets it, everything Deezer lists at that
    point is recorded as already there - it was out before the watch
    started, like the YouTube Music releases its baseline recorded.
    """

    artist_id = playlist.deezer_id
    linked = False
    if not artist_id:
        artist_id = deezer.lookup_artist_id(playlist.name) or ''
        if not artist_id:
            logger.info('No Deezer artist named "{}"', playlist.name)
            return []
        linked = True
    _name, _cover, rows = deezer.artist_page_from_id(artist_id)
    releases = [
        {**row, 'album_id': DEEZER_RELEASE + str(row['album_id'])}
        for row in rows
        if row.get('album_id')
    ]
    if linked:
        db.update_playlist(playlist.id, deezer_id=artist_id)
        playlist.deezer_id = artist_id
        logger.info(
            'Artist "{}" is Deezer artist {} ({} releases)',
            playlist.name,
            artist_id,
            len(releases),
        )
        if playlist.new_only and not playlist.baseline_pending:
            db.mark_albums_skipped(playlist.id, out_already(releases))
    return releases


def out_already(albums: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*albums* without the announced ones: a "new releases only" watch
    records what is out as already there, never what is still to come."""

    return [a for a in albums if not upcoming(a)]


def spread_release_dates(albums: list[dict[str, Any]]) -> None:
    """Give every listing of a release the date one catalogue has for
    it (YouTube Music gives a year at most), so an announced album that
    another catalogue lists already waits for its release day too."""

    dates: dict[tuple[str, str], str] = {}
    for album in albums:
        day = release_day(album)
        key = (
            release_key(str(album.get('name') or '')),
            release_type_of(album),
        )
        if len(day) > len(dates.get(key, '')):
            dates[key] = day
    for album in albums:
        key = (
            release_key(str(album.get('name') or '')),
            release_type_of(album),
        )
        if len(dates.get(key, '')) > len(release_day(album)):
            album['release_date'] = dates[key]


def _musicbrainz_releases(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    settings: dict[str, Any],
    listed: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """The watched artist's MusicBrainz release groups that the other
    catalogues (*listed*) don't have, as release summaries.

    The MusicBrainz artist is found on the first check - through the
    Deezer artist found just before, the YouTube Music channel, or an
    unambiguous name (:func:`musicbrainz.artist_id_for`) - and kept on
    the watch. Only the artist's own groups are kept, not the ones they
    are a guest on. Groups of every kind are listed; the sweep downloads
    those whose secondary types the watch lets in (``musicbrainz_kinds``,
    else ``artist_watch_musicbrainz_kinds``: mixtapes and soundtracks by
    default) or the user switched on (see :mod:`downtify.monitor.artist_catalogue`).

    A group another catalogue lists under the same name and type is left
    to that catalogue: MusicBrainz fills gaps, it doesn't fetch every
    release a third time. When a "new releases only" watch first finds
    the artist, every group is recorded as already there, as for Deezer.
    """

    artist_id = playlist.musicbrainz_id or musicbrainz_artist_of(
        playlist.spotify_id
    )
    linked = False
    if artist_id and not playlist.musicbrainz_id:
        # A MusicBrainz-only watch: its key names the artist.
        db.update_playlist(playlist.id, musicbrainz_id=artist_id)
        playlist.musicbrainz_id = artist_id
    if not artist_id:
        artist_id = musicbrainz.artist_id_for(
            playlist.name,
            deezer_id=playlist.deezer_id,
            channel_id=playlist.spotify_id,
        )
        if not artist_id:
            logger.info(
                'No MusicBrainz artist settled for "{}" (none, or several '
                'of that name)',
                playlist.name,
            )
            return []
        linked = True
    # Every kind is listed (the watch's page shows them all); which ones
    # download is the sweep's call (artist_catalogue.wanted).
    every_kind = set(musicbrainz.KINDS.values())
    releases = [
        {
            **musicbrainz.release_summary(group),
            'album_id': MUSICBRAINZ_RELEASE + group['id'],
        }
        for group in musicbrainz.release_groups(artist_id)
        if musicbrainz.wanted(
            group, artist_id, musicbrainz.PRIMARY_TYPES, every_kind
        )
    ]
    if linked:
        db.update_playlist(playlist.id, musicbrainz_id=artist_id)
        playlist.musicbrainz_id = artist_id
        logger.info(
            'Artist "{}" is MusicBrainz artist {} ({} release groups)',
            playlist.name,
            artist_id,
            len(releases),
        )
        if playlist.new_only and not playlist.baseline_pending:
            db.mark_albums_skipped(playlist.id, out_already(releases))
    known = {
        (release_key(str(a.get('name') or '')), release_type_of(a))
        for a in listed
    }
    return [
        r
        for r in releases
        if (release_key(r['name']), release_type_of(r)) not in known
    ]


def _apple_releases(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    listed: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """The watched artist's Apple Music releases that the other
    catalogues (*listed*) don't have, as release summaries: read in
    Deezer's place once it has closed its public API.

    The Apple Music artist is the one of that name with the most releases
    the watch already lists (:func:`downtify.metadata.apple_catalogue.
    find_artist_id`), found on the first check and kept on the watch;
    until one is found, Apple Music adds nothing. Only releases the
    artist is the main artist of count, and those Apple Music flags as a
    compilation - labels put out dozens - or names as a soundtrack, live
    album or remix follow the watch's kinds, as MusicBrainz's do.

    A release *listed* has too only gets its exact date from Apple Music.
    A watch that was checked before Apple Music took over keeps what it
    has: everything out by then is recorded as already there, whatever
    the watch downloads, so the change never fetches a back catalogue.
    """

    linked = not playlist.apple_id
    if linked:
        # What the last checks listed counts too, Deezer's releases among
        # them: YouTube Music may not answer just now.
        kept = [
            row for row in db.catalogue.rows(playlist.id) if not row['not_own']
        ]
        artist_id = apple_catalogue.find_artist_id(
            playlist.name,
            [str(row.get('name') or '') for row in [*listed, *kept]],
        )
        if not artist_id:
            logger.info(
                'No Apple Music artist "{}" with the releases of the watch',
                playlist.name,
            )
            return []
    else:
        artist_id = playlist.apple_id
    releases = [
        {**row, 'album_id': APPLE_RELEASE + row['album_id']}
        for row in apple_catalogue.artist_releases(artist_id)
    ]
    if linked:
        db.update_playlist(playlist.id, apple_id=artist_id)
        playlist.apple_id = artist_id
        logger.info(
            'Artist "{}" is Apple Music artist {} ({} releases)',
            playlist.name,
            artist_id,
            len(releases),
        )
        if playlist.last_checked is not None or playlist.baseline_pending:
            db.mark_albums_skipped(playlist.id, out_already(releases))
    spread_release_dates([*listed, *releases])
    known = {
        (release_key(str(a.get('name') or '')), release_type_of(a))
        for a in listed
    }
    return [
        r
        for r in releases
        if (release_key(r['name']), release_type_of(r)) not in known
    ]


def _release_tracks(
    album: dict[str, Any], artist_name: str
) -> Optional[list[dict[str, Any]]]:
    """A release's tracks, from the catalogue that listed it.

    ``None`` for a release not to download, recorded as skipped: a
    Deezer release that isn't this artist's (Deezer lists the singles an
    artist is a guest on among their own - see :func:`_credited_release`),
    or a MusicBrainz group without an official edition (a bootleg).
    MusicBrainz groups and Apple Music's releases were already narrowed
    to the artist's own (:func:`musicbrainz.wanted`,
    :func:`_apple_releases`).
    """

    album_id = str(album['album_id'])
    if album_id.startswith(MUSICBRAINZ_RELEASE):
        edition, songs = musicbrainz.release_group_tracks(
            album_id[len(MUSICBRAINZ_RELEASE) :]
        )
        return songs if edition else None
    if album_id.startswith(APPLE_RELEASE):
        found = apple_catalogue.album(album_id[len(APPLE_RELEASE) :])
        return found['tracks'] if found else []
    if not album_id.startswith(DEEZER_RELEASE):
        return providers.album_tracks_from_browse_id(album_id)
    owner, main, songs = deezer.album_credits_from_id(
        album_id[len(DEEZER_RELEASE) :]
    )
    name = str(album.get('name') or '')
    titles = [name, *(str(s.get('name') or '') for s in songs)]
    if not _credited_release(artist_name, owner, main, titles):
        return None
    return [
        {**song, 'album_name': song.get('album_name') or name}
        for song in songs
    ]


#: The catalogue whose tracklist is read first for a release several of
#: them list: Deezer's API is the quickest (unless it is closed), Apple
#: Music's and MusicBrainz's the slowest (one request a second).
_TRACKLIST_ORDER = ('deezer', 'youtube', 'applemusic', 'musicbrainz')


def take_inventory(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    *,
    progress: Optional[Callable[[int, int], None]] = None,
    stop: Optional[Callable[[], bool]] = None,
) -> dict[str, int]:
    """Read the tracklist of every release in an artist watch's catalogue
    that has none kept yet ("Check what I have"), so its page can count
    what the library has of each - downloading nothing.

    A release two catalogues list is read once, from the quickest
    (:data:`_TRACKLIST_ORDER`). One that turns out not to be the
    artist's own (a guest spot, a bootleg) is marked so. A release a
    catalogue fails on is left for the next check. ``{checked, failed,
    total}``; *progress* hears ``(done, total)`` after each release and
    *stop* can end it early."""

    kept = set(db.catalogue.tracks(playlist.id))
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in db.catalogue.rows(playlist.id):
        key = (release_key(row['name']), release_type_of(row))
        groups.setdefault(key, []).append(row)
    order = list(_TRACKLIST_ORDER)
    if deezer_access.closed():
        order.append(order.pop(0))
    todo = []
    for rows in groups.values():
        if any(r['album_id'] in kept or r['not_own'] for r in rows):
            continue
        rows.sort(
            key=lambda r: (
                order.index(r['source'])
                if r['source'] in order
                else len(order)
            )
        )
        todo.append(rows[0])
    checked = failed = 0
    for row in todo:
        if stop is not None and stop():
            break
        album = {'album_id': row['album_id'], 'name': row['name']}
        try:
            tracks = _release_tracks(album, playlist.name)
        except Exception:
            failed += 1
            logger.opt(exception=True).info(
                'Could not read the tracks of {} ({})',
                row['name'],
                row['album_id'],
            )
        else:
            if tracks is None:
                db.catalogue.set_not_own(playlist.id, row['album_id'])
            else:
                db.catalogue.store_tracks(playlist.id, row['album_id'], tracks)
            checked += 1
        if progress is not None:
            progress(checked + failed, len(todo))
    logger.info(
        'Artist "{}": read the tracks of {} release(s), {} failed',
        playlist.name,
        checked,
        failed,
    )
    return {'checked': checked, 'failed': failed, 'total': len(todo)}


def _credited_release(
    artist: str, owner: str, main: list[str], titles: list[str]
) -> bool:
    """Whether a Deezer release is *artist*'s own: credited to them, or
    a joint release (*$ome $exy $ongs 4 U* is PARTYNEXTDOOR's and
    Drake's) - they are one of its ``Main`` contributors and no title
    names them as a guest. Deezer gives a guest the ``Main`` role too,
    so a ``(feat. Drake)`` single is told apart by its title alone."""

    wanted = file_name_key(artist)
    if not owner or file_name_key(owner) == wanted:
        return True
    if wanted not in {file_name_key(m) for m in main}:
        return False
    guest = re.compile(
        r'\b(?:feat|ft|featuring|with)\b\.?[^)\]]*?(?<!\w)'
        + re.escape(artist.casefold())
        + r'(?!\w)'
    )
    return not any(guest.search(title.casefold()) for title in titles)


def _release_count(albums: list[dict[str, Any]]) -> int:
    """Distinct releases, by name: one listed by both catalogues counts
    once."""

    return len({
        file_name_key(str(a.get('name') or '')) or str(a.get('album_id'))
        for a in albums
    })


def _locate(
    filename: str, downloader: Downloader, settings: dict[str, Any]
) -> Optional[Path]:
    root = Path(downloader.download_dir)
    slskd = slskd_dir_from_downloader(downloader)
    extras = extra_dirs_from_settings(settings, root, slskd)
    return locate_library_file(filename, root, slskd, extras)


def _release_file_present(
    filename: str,
    song: dict[str, Any],
    downloader: Downloader,
    settings: dict[str, Any],
) -> bool:
    path = _locate(filename, downloader, settings)
    return path is not None and matches_release(
        path, song, getattr(downloader, 'slskd_settings', None)
    )


def _library_file_exists(
    filename: str, downloader: Downloader, settings: dict[str, Any]
) -> bool:
    return _locate(filename, downloader, settings) is not None


def _library_songs(library: Optional[LibraryStores]) -> Optional[LibrarySongs]:
    """The library by song, for an artist sweep; ``None`` without it."""

    if library is None or library.listing is None:
        return None
    try:
        return LibrarySongs(library.listing())
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the library to match artist watch tracks'
        )
        return None


def _same_release_files(
    db: PlaylistMonitorDB,
    playlist_id: int,
    album: dict[str, Any],
    albums: list[dict[str, Any]],
) -> set[str]:
    """The files recorded for the other listings of *album* in the
    discography *albums*: the same release (name and type, see
    :func:`release_key`) as another catalogue lists it - YouTube Music's
    and Deezer's *Certified Lover Boy*."""

    key = (release_key(str(album.get('name') or '')), release_type_of(album))
    files: set[str] = set()
    for other in albums:
        other_id = other.get('album_id')
        if (
            not other_id
            or other_id == album.get('album_id')
            or (
                release_key(str(other.get('name') or '')),
                release_type_of(other),
            )
            != key
        ):
            continue
        files.update(db.releases.tracks(playlist_id, str(other_id)).values())
    return files


def _file_at(
    release_tracks: dict[tuple[int, str], str], position: int
) -> Optional[str]:
    """The file a release has recorded at *position*, under whatever id
    the catalogue listed the song with then."""

    return next(
        (name for (at, _id), name in release_tracks.items() if at == position),
        None,
    )


def _download_release_track(
    downloader: Downloader,
    song: dict[str, Any],
    album: dict[str, Any],
    progress: Optional[ProgressCallback],
    observed: dict[str, Any],
    *,
    complete_albums: bool = False,
) -> str:
    """Download one track of a watched artist's release.

    Its file name can already be taken by another release's file, which
    the downloader refuses rather than overwrite. When that file holds
    this very song (a single that is also on the album, a deluxe
    edition) it is linked: *observed* gets ``reused`` and ``other_release``
    and its name is returned. When it is a *different* recording of the
    same name - another album's ``Intro``, with files organized by
    artist but not by album - the track is saved as ``<name> (<album>)``
    instead, so both songs are kept and the release can be completed.
    With *complete_albums* the same recording is saved that way too, so
    every release keeps a copy of its own (issue #546).
    """

    try:
        return downloader.download(song, progress)
    except FileExistsError:
        taken = downloader.existing_filename_for(song)
        if (
            not complete_albums
            and taken
            and same_recording(Path(downloader.download_dir) / taken, song)
        ):
            observed.update(reused=True, other_release=True)
            return taken
        suffix = str(album.get('name') or song.get('album_name') or '').strip()
        if not suffix:
            raise
        logger.info(
            'The file name of "{}" is taken by another recording; '
            'saving this one with "({})" added',
            song.get('name', ''),
            suffix,
        )
        return downloader.download(
            {**song, '_output_suffix': suffix}, progress
        )


async def check_artist(  # noqa: PLR0914  # one sweep: discography, releases, tracks
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    settings: Optional[dict[str, Any]] = None,
    library: Optional[LibraryStores] = None,
    *,
    fill_missing: bool = False,
) -> int:
    """Download every release of a watched artist that isn't known yet.

    With *fill_missing* ("Download missing" on the watch's page), every
    release the watch downloads is gone through again, known or not, so
    the songs missing from it - deleted since, or never fetched - are
    downloaded (or linked when the library has them under another name).
    Releases out before a "new releases only" watch stay skipped unless
    switched on.

    ``playlist.spotify_id`` is the artist's YouTube Music channel id (or,
    for an artist YouTube Music doesn't have, :func:`musicbrainz_artist_key`
    - then MusicBrainz is the catalogue). The
    discography is listed once per sweep - YouTube Music's, plus Deezer's
    (Apple Music's once Deezer has closed its public API) with
    ``artist_watch_deezer`` on (see :func:`_artist_discography`);
    only releases missing from ``seen_albums`` have their tracklists
    fetched, so a steady-state sweep costs a request per source. A song
    the library already has, from another release or another source, is
    linked rather than downloaded again. Returns the number of tracks
    downloaded.

    Only releases of the watch's ``release_types`` are downloaded; one of
    another type is left unmarked, so turning that type on later picks it
    up. A "new releases only" watch first records everything already out
    as skipped (``baseline_pending``) and downloads nothing that sweep -
    but only once the discography actually came back non-empty, since an
    empty answer is as likely a YouTube Music hiccup as an artist with no
    releases, and taking it at face value would download the whole back
    catalog on the next sweep.
    """
    logger.info(
        'Checking monitored artist "{}" ({})',
        playlist.name,
        playlist.spotify_id,
    )

    try:
        albums = await _read_watch(
            _artist_discography, playlist, db, settings or {}
        )
    except _ReadWhileLimited:
        return _limited_note(playlist)
    except Exception as exc:
        logger.exception(
            'Failed to fetch discography for artist {}', playlist.spotify_id
        )
        await asyncio.to_thread(
            db.update_playlist, playlist.id, last_checked=_now_iso()
        )
        await asyncio.to_thread(watch_reads.note_failure, playlist, exc)
        return 0
    await asyncio.to_thread(watch_reads.note_ok, playlist)
    spread_release_dates(albums)
    # The watch's page lists the whole catalogue from this listing.
    await asyncio.to_thread(db.catalogue.record, playlist.id, albums)

    if playlist.baseline_pending:
        if not albums:
            logger.info(
                'Artist "{}": no releases listed yet; will record the '
                'existing ones on the next check',
                playlist.name,
            )
            await asyncio.to_thread(
                db.update_playlist, playlist.id, last_checked=_now_iso()
            )
            return 0
        skipped = await asyncio.to_thread(
            db.mark_albums_skipped, playlist.id, out_already(albums)
        )
        logger.info(
            'Artist "{}" watches new releases only: {} existing release(s) '
            'skipped',
            playlist.name,
            skipped,
        )
        await asyncio.to_thread(
            db.update_playlist,
            playlist.id,
            baseline_pending=0,
            last_checked=_now_iso(),
            last_track_count=_release_count(albums),
        )
        return 0

    wanted_types = set(
        (playlist.release_types or ALL_RELEASE_TYPES).split(',')
    )
    seen = await asyncio.to_thread(db.get_seen_album_ids, playlist.id)
    # Going through a release again is no news: one processed before
    # (the oldest each sweep, or all of them for "Download missing"), or
    # one announced before that never completed - a song keeps failing,
    # or the catalogue lists fewer songs than the release has.
    known = set(seen) | await asyncio.to_thread(
        db.catalogue.announced, playlist.id
    )
    seen.discard(
        await asyncio.to_thread(db.releases.next_release, playlist.id)
    )
    if fill_missing:
        processed = await asyncio.to_thread(db.catalogue.seen, playlist.id)
        seen = {album_id for album_id, skipped in processed.items() if skipped}
    # The watch's types (and MusicBrainz kinds), unless the user switched
    # a release on or off on the watch's page.
    kinds = watch_kinds(playlist, settings or {})
    choices = await asyncio.to_thread(db.catalogue.choices, playlist.id)
    new_albums = [
        a
        for a in albums
        if a.get('album_id')
        and a['album_id'] not in seen
        and release_wanted(a, wanted_types, kinds, choices)
        # Announced, not out yet: downloaded on its release day.
        and not upcoming(a)
    ]
    fresh = [a for a in new_albums if a['album_id'] not in known]
    if fresh:
        logger.info(
            'Found {} new release(s) for artist "{}"',
            len(fresh),
            playlist.name,
        )
        notifications.emit(
            'new_releases',
            playlist.name,
            ', '.join(str(a.get('name') or '') for a in fresh[:5])
            + (f' +{len(fresh) - 5}' if len(fresh) > 5 else ''),
        )
        await asyncio.to_thread(
            db.catalogue.mark_announced,
            playlist.id,
            [a['album_id'] for a in fresh],
        )
    if len(new_albums) > len(fresh):
        logger.info(
            'Going through {} known release(s) of artist "{}" again',
            len(new_albums) - len(fresh),
            playlist.name,
        )

    delay_seconds = (settings or {}).get('download_delay_seconds', 0) or 0
    complete_albums = bool(
        (settings or {}).get('artist_watch_complete_albums')
    )
    known_tracks = await asyncio.to_thread(db.get_track_filenames, playlist.id)
    # Songs the library already holds under another name - a playlist
    # download named from Spotify, another release of this artist - are
    # linked rather than downloaded again.
    songs = (
        await asyncio.to_thread(_library_songs, library)
        if new_albums
        else None
    )

    downloaded = 0
    # A watch downloads as many songs at once as "Parallel downloads"
    # allows (see :func:`_side_by_side`); two that may be the same
    # recording - a song on an album and on its deluxe edition - wait
    # for each other, so the second is linked rather than downloaded.
    song_locks = _SongLocks()

    # Failing songs waiting for their next try (downtify/monitor/retry_backoff.py).
    waiting = (
        await asyncio.to_thread(
            retry_backoff.waiting_for_watch,
            getattr(db, 'history', None),
            playlist.id,
        )
        if new_albums
        else {}
    )
    held = 0

    async def release_jobs() -> AsyncIterator[
        tuple[_ReleaseRun, int, dict[str, Any]]
    ]:
        nonlocal held
        for album in new_albums:
            album_id = album['album_id']
            await asyncio.to_thread(db.releases.attempt, playlist.id, album_id)
            try:
                tracks = await asyncio.to_thread(
                    _release_tracks, album, playlist.name
                )
            except Exception:
                logger.exception(
                    'Failed to fetch tracks for release {} ({})',
                    album.get('name'),
                    album_id,
                )
                continue
            if tracks is None:
                # Another artist's release this one is only featured on, or
                # a bootleg.
                await asyncio.to_thread(
                    db.mark_albums_skipped, playlist.id, [album]
                )
                await asyncio.to_thread(
                    db.catalogue.set_not_own, playlist.id, album_id
                )
                continue
            # The watch's page counts what the library has of it from this.
            await asyncio.to_thread(
                db.catalogue.store_tracks, playlist.id, album_id, tracks
            )

            complete = bool(tracks) and max(
                (int(s.get('album_track_total') or 0) for s in tracks),
                default=0,
            ) <= len(tracks)
            release_tracks = await asyncio.to_thread(
                db.releases.tracks, playlist.id, album_id
            )
            run = _ReleaseRun(album, complete, release_tracks)
            jobs = []
            for position, song in enumerate(tracks, start=1):
                if not song.get('song_id'):
                    run.complete = False
                    continue
                if str(song['song_id']) in waiting:
                    # Tried on a later check; the release stays unfinished.
                    run.complete = False
                    held += 1
                    continue
                jobs.append((run, position, song))
            run.pending = len(jobs)
            if not jobs:
                await finish_release(run)
            for job in jobs:
                yield job

    async def finish_release(run: _ReleaseRun) -> None:
        # Only remember the release once every track is accounted for,
        # so a transient failure is retried on the next sweep instead of
        # being silently skipped forever. Tracks that already succeeded
        # are cheap to skip via `known_tracks`.
        if run.complete:
            await asyncio.to_thread(
                db.mark_album_seen,
                playlist.id,
                run.album['album_id'],
                run.album.get('name'),
            )

    async def release_track(
        job: tuple[_ReleaseRun, int, dict[str, Any]],
    ) -> None:
        run, _position, song = job
        try:
            async with song_locks.hold(song):
                if not await fetch_release_track(*job):
                    run.complete = False
        except Exception:
            run.complete = False
            raise
        finally:
            run.pending -= 1
            if run.pending == 0:
                await finish_release(run)

    async def fetch_release_track(
        run: _ReleaseRun, position: int, song: dict[str, Any]
    ) -> bool:
        """One song of a release: linked, downloaded or failed. Returns
        whether it is accounted for."""

        nonlocal downloaded
        album = run.album
        album_id = album['album_id']
        release_tracks = run.release_tracks
        track_id = song['song_id']
        ok = True
        filename = release_tracks.get(
            (position, track_id), known_tracks.get(track_id)
        )
        if filename and await asyncio.to_thread(
            _release_file_present,
            filename,
            song,
            downloader,
            settings or {},
        ):
            await asyncio.to_thread(
                db.releases.record,
                playlist.id,
                album_id,
                position,
                track_id,
                filename,
            )
            return ok
        # A catalogue doesn't always list a song under the id it did
        # when the release got its file: YouTube Music gives a track with
        # a music video that video's id at one check and its official
        # audio's at another. The file is still this release's own song,
        # linked under the new id rather than downloaded over itself.
        own = _file_at(release_tracks, position)
        if own == filename or not (
            own
            and await asyncio.to_thread(
                _release_file_present, own, song, downloader, settings or {}
            )
        ):
            own = None
        # "Keep every album complete": each release gets its own copy
        # of a song it shares with another (a greatest hits, a deluxe
        # edition, a single) instead of linking the one already there -
        # but not a second copy for another listing of the same one.
        same = own or (songs.find(song) if songs is not None else None)
        # "Keep every album complete" is about different releases: the
        # files another catalogue's listing of this very release brought
        # in are still linked (issue #669). Read now, not when the release
        # was listed: that listing's songs may have finished meanwhile.
        if (
            complete_albums
            and same
            and same != own
            and same
            not in await asyncio.to_thread(
                _same_release_files, db, playlist.id, album, albums
            )
        ):
            same = None
        if same and await asyncio.to_thread(
            _library_file_exists, same, downloader, settings or {}
        ):
            await asyncio.to_thread(
                functools.partial(
                    db.mark_track_downloaded,
                    playlist.id,
                    track_id,
                    same,
                    outcome=OUTCOME_LINKED,
                    initial=playlist.last_checked is None,
                )
            )
            await asyncio.to_thread(
                db.releases.record,
                playlist.id,
                album_id,
                position,
                track_id,
                same,
            )
            known_tracks[track_id] = same
            return ok
        if await asyncio.to_thread(db.download_policy.blocked, song):
            ok = False
            return ok
        await queue_pause.wait()
        try:
            observed: dict[str, Any] = {}
            async with (
                _download_slot(song, playlist.name, broadcast),
                queue_pause.running(),
            ):
                filename = await loop.run_in_executor(
                    DOWNLOAD_EXECUTOR,
                    lambda s=song, a=album, progress_state=observed: (
                        _download_release_track(
                            downloader,
                            {
                                **_for_owner(s, library, playlist.user_id),
                                '_monitor_release': a['album_id'],
                            },
                            a,
                            _progress_cb(
                                s,
                                playlist.name,
                                broadcast,
                                loop,
                                progress_state,
                            ),
                            progress_state,
                            complete_albums=complete_albums,
                        )
                    ),
                )
            if not filename or not (
                observed.get('other_release')
                or await asyncio.to_thread(
                    _release_file_present,
                    filename,
                    song,
                    downloader,
                    settings or {},
                )
            ):
                raise ReleaseMismatchError(
                    'Downloaded file does not validate against the requested release'
                )
            await asyncio.to_thread(
                functools.partial(
                    db.mark_track_downloaded,
                    playlist.id,
                    track_id,
                    filename,
                    outcome=_outcome_of(observed),
                    provider=observed.get('provider', ''),
                    # The first check downloads the back catalog.
                    initial=playlist.last_checked is None,
                )
            )
            await asyncio.to_thread(
                db.releases.record,
                playlist.id,
                album_id,
                position,
                track_id,
                filename,
            )
            await asyncio.to_thread(db.download_policy.succeeded, song)
            invalidate_library_paths_cache()
            known_tracks[track_id] = filename
            if songs is not None:
                songs.add(filename, song)
            downloaded += int(not observed.get('reused'))
            if library is not None and filename:
                await asyncio.to_thread(
                    _record_artist_sweep_owner,
                    library,
                    filename,
                    downloader,
                    playlist.user_id,
                )
            _queue_music_video(library, song, filename, observed)
            await broadcast({
                'song': song,
                'progress': 100,
                'message': 'Already downloaded'
                if observed.get('reused')
                else 'Done',
                'status': 'done',
                'filename': filename,
                'playlist_name': playlist.name,
                'reused': bool(observed.get('reused')),
                'provider': observed.get('provider', ''),
            })
            if delay_seconds > 0 and not observed.get('reused'):
                await asyncio.sleep(delay_seconds)
        except DownloadPolicyBlocked:
            ok = False
            await broadcast({
                'song': song,
                'status': 'failed',
                'progress': 0,
                'message': 'download_excluded',
                'playlist_name': playlist.name,
            })
        except Exception as exc:
            ok = False
            logger.exception(
                'Failed to auto-download track {} of release {}',
                track_id,
                album.get('name'),
            )
            await asyncio.to_thread(
                _record_failure, db, playlist.id, song, exc
            )
            await broadcast(
                _failure_event(
                    song,
                    exc,
                    playlist.name,
                    'Artist release download or validation failed',
                    observed,
                )
            )
        return ok

    await _side_by_side(
        release_jobs(), release_track, _parallel_limit(settings)
    )
    if held:
        logger.info(
            'Artist "{}": {} failing song(s) wait for their next try '
            '(the next at {})',
            playlist.name,
            held,
            min(waiting.values()).isoformat(timespec='minutes'),
        )

    await asyncio.to_thread(
        db.update_playlist,
        playlist.id,
        last_track_count=_release_count(albums),
        **_checked_now(),
    )
    return downloaded


def _regenerate_m3u(
    playlist: MonitoredPlaylist,
    tracks: list[dict[str, Any]],
    downloader: Downloader,
    resolved: Optional[dict[str, str]] = None,
    known_tracks: Optional[dict[str, Optional[str]]] = None,
    *,
    settings: Optional[dict[str, Any]] = None,
) -> Optional[Path]:
    """Rewrite the playlist's M3U, in playlist order. Returns its path,
    or ``None`` when nothing was written.

    Walks the full ordered track list (not just the freshly downloaded
    ones) and hands the entries to :func:`m3u.write_m3u`. Tracks with no
    file are dropped, so a partially-downloaded playlist still yields a
    valid, correctly-ordered M3U.

    With *resolved* (``{track_id: filename}``) filenames are taken from
    that map alone — the cheap path used for the rewrite after each
    individual download. Without it every track is resolved against the
    filesystem instead, which is the authoritative view used for the
    final rewrite at the end of a sweep: the watch's recorded filename
    (``known_tracks``) when that file exists — it may be a track linked
    from elsewhere in the library, e.g. an slskd download — else the
    track's expected path in the playlist folder.

    Songs linked from the Existing music folders in *settings* are kept
    (issue #560); without *settings* only the downloads and slskd
    folders count.
    """

    pl_subdir = m3u.sanitize_playlist_name(playlist.name)
    download_dir = Path(downloader.download_dir)
    slskd_dir = slskd_dir_from_downloader(downloader)
    extras = extra_dirs_from_settings(settings or {}, download_dir, slskd_dir)
    entries: list[dict[str, Any]] = []
    for song in tracks:
        if resolved is not None:
            filename = resolved.get(song.get('song_id') or '')
        else:
            filename = (known_tracks or {}).get(song.get('song_id') or '')
            if not (
                filename
                and locate_library_file(
                    filename, download_dir, slskd_dir, extras
                )
            ):
                filename = downloader.existing_filename_for(
                    song, subdir=pl_subdir
                )
        if not filename:
            continue
        entries.append({
            'filename': filename,
            'title': song.get('name', ''),
            'artist': ', '.join(song.get('artists') or []),
            'duration': song.get('duration', 0),
        })
    if not entries:
        logger.warning(
            'M3U skip for monitored playlist "{}": no tracks on disk',
            playlist.name,
        )
        return None
    # When organize-by-artist/album is on the tracks live in those folders
    # rather than the per-playlist subfolder, so the M3U goes to the legacy
    # Playlists/ directory where its relative paths still resolve.
    organize = downloader.organize_by_artist or downloader.organize_by_album
    path, _kept = m3u.write_m3u(
        downloader.download_dir,
        playlist.name,
        entries,
        playlist_subdir=None if organize else pl_subdir,
        slskd_dir=slskd_dir,
        extra_dirs=extras,
    )
    return path


def _download_cover_for_watch(
    playlist: MonitoredPlaylist,
    downloader: Downloader,
    settings: dict[str, Any],
) -> bool:
    """Save a watched playlist's cover where its M3U lives, or bring the
    saved one up to date.

    Called on every check, before its first download — the path is
    resolved from the playlist's name rather than read back from a
    written M3U, so the artwork is in place while the folder fills up.
    A picture changed on the service (one uploaded in Spotify in place
    of its four-song mosaic, a mix's new picture) replaces the saved
    one; a picture already saved isn't downloaded again. ``True`` when
    the saved picture is new or changed.
    """

    if not settings.get('download_cover_art_playlists'):
        return False
    organize = downloader.organize_by_artist or downloader.organize_by_album
    pl_subdir = m3u.sanitize_playlist_name(playlist.name)
    m3u_path = m3u.m3u_path_for(
        downloader.download_dir,
        playlist.name,
        playlist_subdir=None if organize else pl_subdir,
    )
    cover_path = Path(m3u_path).with_suffix('.jpg')
    # Spotify's page was just read for the songs: its picture comes along.
    url = ''
    if playlist.source == SOURCE_SPOTIFY:
        url = spotify.seen_playlist_cover(playlist.spotify_id)
    if not url:
        try:
            url = fetch_playlist_cover_url(
                playlist.source, playlist.spotify_id
            )
        except spotify.PlaylistNotPublic:
            # A private playlist the Spotify companion reads: its picture
            # isn't public either.
            return False
        except Exception:
            logger.opt(exception=True).warning(
                'Failed to resolve playlist cover art for {} ({})',
                playlist.spotify_id,
                playlist.source,
            )
            return False
    if not url:
        return False
    key = str(cover_path)
    if _saved_watch_covers.get(key) == url and cover_path.is_file():
        return False
    # The biggest size the service has, and never a smaller copy of the
    # picture already saved (see cover_upgrade.decide).
    saved = cover_upgrade.save_watch_cover(url, m3u_path)
    if saved.path is None:
        return False
    if not saved.kept_bigger:
        # A bigger saved picture kept over a smaller answer is asked
        # for again next time; otherwise this picture is done.
        _saved_watch_covers[key] = url
    _watch_cover_urls[(playlist.source, playlist.spotify_id)] = (
        monotonic(),
        url,
    )
    if saved.changed and saved.before:
        if saved.after > saved.before:
            logger.info(
                'Playlist "{}" picture upgraded from {}px to {}px',
                playlist.name,
                saved.before,
                saved.after,
            )
        else:
            logger.info(
                'Playlist "{}" has a new picture on {}; saved it',
                playlist.name,
                playlist.source,
            )
    return saved.changed


#: The cover address last saved beside each watched playlist's M3U (by
#: the picture's path), so a check whose playlist kept its picture skips
#: the download. Empty after a restart: the first check then downloads
#: the picture once and leaves the file alone when it is the same.
_saved_watch_covers: dict[str, str] = {}


# Ids of watches with a check running right now. Adding a watch starts its
# first check immediately, and the background sweep would otherwise start
# a second one for the same never-checked watch while the first is still
# downloading — both then fetch the same tracks into the same files.
_checks_running: set[int] = set()


def check_running(watch_id: int) -> bool:
    """Whether a check of the watch is running right now."""

    return watch_id in _checks_running


#: Watch checks that run at the same time; the others wait their turn.
#: "Try all again" on the Queue's Still missing list (or "Check now" on
#: many watches) started every watch's check at once: hundreds of
#: listings fought the songs already downloading for Spotify's and
#: Deezer's request limits, so the "Parallel downloads" slots sat in
#: lookups while the queue filled with waiting songs and nothing
#: finished. Two keep every slot busy (one watch lists while the other
#: downloads) and leave the request limits to the downloads.
CHECKS_AT_ONCE = 2

_check_turns: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, asyncio.Semaphore
] = weakref.WeakKeyDictionary()


#: Checks past their turn and working (not those still lined up).
_checks_active = 0
#: How often a check held back by the memory guard looks again.
_MEMORY_CHECK_POLL = 2.0


def checks_active() -> int:
    """Watch checks working right now (for the memory figures)."""

    return _checks_active


@contextlib.asynccontextmanager
async def _memory_check_room() -> AsyncIterator[None]:
    """While memory is high (the guard's ``careful``), one check at a
    time instead of :data:`CHECKS_AT_ONCE`."""

    global _checks_active
    while queue_pause.memory_level != 'normal' and _checks_active >= 1:
        await asyncio.sleep(_MEMORY_CHECK_POLL)
    _checks_active += 1
    try:
        yield
    finally:
        _checks_active -= 1


def _check_turn() -> asyncio.Semaphore:
    """This event loop's share of :data:`CHECKS_AT_ONCE`."""

    loop = asyncio.get_running_loop()
    turns = _check_turns.get(loop)
    if turns is None:
        turns = asyncio.Semaphore(CHECKS_AT_ONCE)
        _check_turns[loop] = turns
    return turns


async def check_podcast_watch(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    podcasts: PodcastStore,
    download_dir: Path,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
) -> int:
    """Sync one podcast watch: ``playlist.spotify_id`` is its feed URL.

    Only the scheduling row lives here; the show itself, its retention
    policy and its episodes are ``podcasts.py``'s job — this is just the
    glue ``check_watch`` needs to treat a podcast like any other kind of
    watch. Returns the number of episodes downloaded.
    """

    show = await asyncio.to_thread(
        podcasts.get_show_by_feed_url, playlist.spotify_id
    )
    if show is None:
        logger.warning(
            'Podcast watch "{}" has no matching show row (feed {})',
            playlist.name,
            playlist.spotify_id,
        )
        await asyncio.to_thread(
            db.update_playlist, playlist.id, last_checked=_now_iso()
        )
        return 0

    def _progress(info: dict[str, Any]) -> None:
        asyncio.run_coroutine_threadsafe(
            broadcast({'type': 'podcast_progress', **info}), loop
        )

    try:
        async with queue_pause.running():
            count = await asyncio.to_thread(
                sync_show,
                podcasts,
                show,
                download_dir,
                progress=_progress,
                should_continue=lambda: not queue_pause.blocked,
            )
    except Exception:
        logger.exception('Podcast sync failed for "{}"', playlist.name)
        count = 0
    await asyncio.to_thread(
        db.update_playlist, playlist.id, last_checked=_now_iso()
    )
    if count:
        asyncio.run_coroutine_threadsafe(broadcast({'type': 'podcasts'}), loop)
    return count


async def check_watch(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    settings: Optional[dict[str, Any]] = None,
    library: Optional[LibraryStores] = None,
    podcasts: Optional[PodcastStore] = None,
    *,
    fill_missing: bool = False,
) -> int:
    saved = settings if settings is not None else {}
    if enabled(saved):
        return 0
    await queue_pause.wait()
    # Only a "Download missing" check carries the option.
    extra = {'fill_missing': True} if fill_missing else {}
    with policy.external(saved):
        return await _check_watch_online(
            playlist,
            db,
            downloader,
            broadcast,
            loop,
            settings,
            library,
            podcasts,
            **extra,
        )


def _watch_cover_file(
    playlist: MonitoredPlaylist, downloader: Downloader
) -> str:
    """Where a watched playlist's cover is saved (see
    :func:`_download_cover_for_watch`), relative to the download folder -
    what ``/playlist-cover?file=`` takes. ``''`` for an artist (the page
    shows the artist's photo) or when the path can't be worked out."""

    if playlist.kind != KIND_PLAYLIST:
        return ''
    try:
        organize = (
            downloader.organize_by_artist or downloader.organize_by_album
        )
        root = Path(downloader.download_dir)
        m3u_path = m3u.m3u_path_for(
            root,
            playlist.name,
            playlist_subdir=None
            if organize
            else m3u.sanitize_playlist_name(playlist.name),
        )
        return Path(m3u_path).with_suffix('.jpg').relative_to(root).as_posix()
    except Exception:
        return ''


def saved_watch_cover(
    playlist: MonitoredPlaylist, downloader: Downloader
) -> Optional[Path]:
    """The cover saved beside a watched playlist's M3U, when it is there
    (see :func:`_download_cover_for_watch`); ``None`` otherwise."""

    relative = _watch_cover_file(playlist, downloader)
    if not relative:
        return None
    root = Path(downloader.download_dir)
    path = root / relative
    try:
        if path.is_file() and path.resolve().is_relative_to(root.resolve()):
            return path
    except OSError:
        pass
    return None


#: How long a watched playlist's cover address is remembered: a day once
#: found (Spotify's mixes get a new picture now and then), an hour when
#: the service had none or didn't answer.
WATCH_COVER_TTL_SECONDS = 24 * 60 * 60
WATCH_COVER_MISS_TTL_SECONDS = 60 * 60
_watch_cover_urls: dict[tuple[str, str], tuple[float, str]] = {}
# Two lookups at a time: a page of covers opening at once must not send
# a burst of requests to Spotify.
_watch_cover_lookups = threading.BoundedSemaphore(2)


def _remembered_cover_url(key: tuple[str, str]) -> Optional[str]:
    hit = _watch_cover_urls.get(key)
    if hit is None:
        return None
    found_at, url = hit
    ttl = WATCH_COVER_TTL_SECONDS if url else WATCH_COVER_MISS_TTL_SECONDS
    return url if monotonic() - found_at < ttl else None


def watch_cover_url(playlist: MonitoredPlaylist) -> str:
    """The cover a watched playlist has on its service (Spotify, YouTube
    Music or Deezer), for the Monitor page to show; ``''`` for an artist
    or when there is none. Remembered for a while (blocking)."""

    if playlist.kind != KIND_PLAYLIST or not playlist.spotify_id:
        return ''
    key = (playlist.source, playlist.spotify_id)
    remembered = _remembered_cover_url(key)
    if remembered is not None:
        return remembered
    with _watch_cover_lookups:
        remembered = _remembered_cover_url(key)
        if remembered is not None:
            return remembered
        try:
            url = fetch_playlist_cover_url(
                playlist.source, playlist.spotify_id
            )
        except Exception:
            logger.opt(exception=True).debug(
                'No cover for watched playlist {} ({})',
                playlist.name,
                playlist.source,
            )
            url = ''
        url = str(url or '')
        if not url.startswith('https://'):
            url = ''
        _watch_cover_urls[key] = (monotonic(), url)
        return url


def queue_watch(
    playlist: MonitoredPlaylist, downloader: Downloader
) -> dict[str, Any]:
    """The watch a download came from, as the queue shows it."""

    return {
        'id': playlist.id,
        'name': playlist.name,
        'kind': playlist.kind,
        'url': playlist.url,
        'source': playlist.source,
        'cover_file': _watch_cover_file(playlist, downloader),
    }


def with_watch(
    broadcast: Callable[[dict[str, Any]], Any], watch: dict[str, Any]
) -> Callable[[dict[str, Any]], Any]:
    """*broadcast*, adding ``watch`` to every song event, so the queue can
    say which watch is downloading each song."""

    def send(message: dict[str, Any]) -> Any:
        if isinstance(message, dict) and 'song' in message:
            message = {**message, 'watch': watch}
        return broadcast(message)

    return send


async def _check_watch_online(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    settings: Optional[dict[str, Any]] = None,
    library: Optional[LibraryStores] = None,
    podcasts: Optional[PodcastStore] = None,
    *,
    fill_missing: bool = False,
) -> int:
    """Run the right check for a watch by kind, unless one is already running."""
    if playlist.id in _checks_running:
        logger.info('Watch "{}" is already being checked', playlist.name)
        return 0
    _checks_running.add(playlist.id)
    try:
        # Lined up behind the checks already running (see
        # CHECKS_AT_ONCE); still "being checked" while it waits, so
        # asking again does not line it up twice.
        async with _check_turn():
            # The queue may have been held while this one was lined up.
            await queue_pause.wait(after_resume=_WATCH_RESUME_DELAY)
            async with _memory_check_room():
                return await _run_watch_check(
                    playlist,
                    db,
                    downloader,
                    broadcast,
                    loop,
                    settings,
                    library,
                    podcasts,
                    fill_missing=fill_missing,
                )
    finally:
        _checks_running.discard(playlist.id)


async def _run_watch_check(
    playlist: MonitoredPlaylist,
    db: PlaylistMonitorDB,
    downloader: Downloader,
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    settings: Optional[dict[str, Any]],
    library: Optional[LibraryStores],
    podcasts: Optional[PodcastStore],
    *,
    fill_missing: bool,
) -> int:
    """The check itself, once it has its turn."""

    budget = _check_budget.get()
    if budget is not None:
        budget.start()
    if playlist.kind != KIND_PODCAST:
        broadcast = with_watch(broadcast, queue_watch(playlist, downloader))
    if playlist.kind == KIND_PODCAST:
        if podcasts is None:
            logger.warning(
                'Podcast watch "{}" but podcast store not ready',
                playlist.name,
            )
            return 0
        return await check_podcast_watch(
            playlist,
            db,
            podcasts,
            Path(downloader.download_dir),
            broadcast,
            loop,
        )
    if playlist.kind == KIND_ARTIST:
        return await check_artist(
            playlist,
            db,
            downloader,
            broadcast,
            loop,
            settings,
            library,
            fill_missing=fill_missing,
        )
    return await check_playlist(
        playlist, db, downloader, broadcast, loop, settings, library
    )


def companion_reads(playlist: MonitoredPlaylist) -> bool:
    """Whether the Spotify companion, not this loop, decides when
    *playlist* is checked (a personal Spotify mix with the companion on;
    see downtify/integrations/spotify_companion.py)."""

    return (
        playlist.kind == KIND_PLAYLIST
        and playlist.source == SOURCE_SPOTIFY
        and spotify_companion.manages(playlist.spotify_id)
    )


async def monitor_loop(
    db: PlaylistMonitorDB,
    get_downloader: Callable[[], Optional[Downloader]],
    broadcast: Callable[[dict[str, Any]], Any],
    loop: asyncio.AbstractEventLoop,
    settings: Optional[dict[str, Any]] = None,
    get_library: Optional[Callable[[], LibraryStores]] = None,
    get_podcasts: Optional[Callable[[], Optional[PodcastStore]]] = None,
) -> None:
    """Background task: sweep all enabled playlists that are due for checking."""
    while True:
        try:
            await queue_pause.wait(after_resume=_WATCH_RESUME_DELAY)
            playlists = await asyncio.to_thread(db.list_playlists)
            for pl in playlists:
                await queue_pause.wait(after_resume=_WATCH_RESUME_DELAY)
                if not pl.enabled:
                    continue
                if (
                    pl.source == SOURCE_SPOTIFY
                    and spotify_throttle.held_for() > 0
                ):
                    # Spotify asked to wait: its due watches are read once
                    # it allows (see downtify.metadata.spotify_throttle).
                    continue
                if companion_reads(pl):
                    # The Spotify companion reads this mix in its own
                    # time slots and starts the check itself.
                    continue
                if not _is_due(pl.last_checked, pl.interval_minutes) and not (
                    pl.kind == KIND_ARTIST
                    and await asyncio.to_thread(
                        db.catalogue.release_day_arrived,
                        pl.id,
                        pl.last_checked,
                    )
                ):
                    continue
                downloader = get_downloader()
                if downloader is None:
                    continue
                budget = CheckBudget(WATCH_CHECK_BUDGET_SECONDS)
                token = _check_budget.set(budget)
                try:
                    count = await check_watch(
                        pl,
                        db,
                        downloader,
                        broadcast,
                        loop,
                        settings,
                        get_library() if get_library else None,
                        get_podcasts() if get_podcasts else None,
                    )
                    if budget.ran_out:
                        logger.info(
                            'Watch "{}" used its {} minutes; the rest of '
                            'its songs download at the next sweep, after '
                            'the other watches',
                            pl.name,
                            WATCH_CHECK_BUDGET_SECONDS // 60,
                        )
                    if count > 0:
                        logger.info(
                            'Auto-downloaded {} new track(s) from "{}"',
                            count,
                            pl.name,
                        )
                        notifications.emit(
                            'watch_done', pl.name, f'{count} new song(s)'
                        )
                except Exception:
                    logger.exception(
                        'Error while checking watch "{}"', pl.name
                    )
                finally:
                    _check_budget.reset(token)
        except Exception:
            logger.exception('Unexpected error in monitor loop')
        await asyncio.sleep(MONITOR_LOOP_INTERVAL)


async def reconcile_downloaded_tracks(
    db: PlaylistMonitorDB,
    downloader: Downloader,
    *,
    settings: Optional[dict[str, Any]] = None,
    allow_many: bool = False,
) -> int:
    """Drop ``downloaded_tracks`` rows absent from the registered library.

    ``check_playlist`` trusts a row in ``downloaded_tracks`` as proof a
    track was already downloaded without re-checking the filesystem (see
    its docstring) — otherwise a file moved elsewhere on disk would be
    re-downloaded on every single sweep. This is the other half of that
    trade-off: a track whose file has genuinely disappeared (deleted,
    not just moved) is still noticed here and forgotten, so it becomes
    eligible for re-download again on the watch's next check. Returns
    the number of rows removed. Configured external music folders are
    checked alongside downloads and the slskd source folder.

    So many missing at once that it looks like a folder that is away
    (:func:`reconcile_log.should_hold`) forgets nothing unless
    *allow_many* (an admin said so on the Monitor page); the result,
    held or not, is kept for that page (:mod:`downtify.monitor.reconcile_log`).
    """
    async with _reconcile_lock:
        return await _reconcile_downloaded_tracks(
            db, downloader, settings=settings, allow_many=allow_many
        )


#: One sweep at a time: the hourly one and one an admin starts.
_reconcile_lock = asyncio.Lock()


async def _reconcile_downloaded_tracks(
    db: PlaylistMonitorDB,
    downloader: Downloader,
    *,
    settings: Optional[dict[str, Any]],
    allow_many: bool,
) -> int:
    async def queue_turn() -> None:
        # The hourly sweep only looks at files, so Focus doesn't hold
        # it, and it comes back last after a Resume. One an admin asked
        # for runs at once.
        if not allow_many:
            await queue_pause.wait(
                maintenance=True, after_resume=_RECONCILE_RESUME_DELAY
            )

    await queue_turn()
    through = await asyncio.to_thread(db._last_downloaded_track_id)
    slskd_dir = slskd_dir_from_downloader(downloader)
    extra_dirs = await asyncio.to_thread(
        extra_dirs_from_settings,
        settings or {},
        Path(downloader.download_dir),
        slskd_dir,
    )

    # One stat() per downloaded track — thousands of them on a slow disk
    # or network mount — so off the event loop, a page at a time and
    # without holding a database connection over the file checks.
    def check_page(after: int) -> tuple[int, int, list[dict[str, Any]]]:
        rows = db._downloaded_track_page(after, through)
        missing = [
            dict(row)
            for row in rows
            if locate_library_file(
                row['filename'],
                downloader.download_dir,
                slskd_dir,
                extra_dirs,
            )
            is None
        ]
        return (rows[-1]['id'] if rows else through), len(rows), missing

    gone: list[dict[str, Any]] = []
    after = checked = 0
    while after < through:
        await queue_turn()
        after, count, missing = await asyncio.to_thread(check_page, after)
        checked += count
        gone.extend(missing)
    listed = await asyncio.to_thread(_forgotten_rows, db, gone)
    if (
        gone
        and not allow_many
        and reconcile_log.should_hold(len(gone), checked)
    ):
        logger.warning(
            '{} of {} downloaded songs are missing from the library '
            'folders. Not forgetting them: a folder may be away (not '
            'mounted). Monitor page: Forget them, once the folder is back '
            'or they really are gone.',
            len(gone),
            checked,
        )
        await asyncio.to_thread(reconcile_log.log.held, checked, listed)
        return 0
    removed = 0
    if gone:
        removed = await asyncio.to_thread(
            db._forget_missing_files,
            [
                (row['id'], row['filename'], row['downloaded_at'])
                for row in gone
            ],
        )
    await asyncio.to_thread(reconcile_log.log.swept, checked, listed)
    return removed


def _forgotten_rows(
    db: PlaylistMonitorDB, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """*rows* (``downloaded_tracks``) as the Monitor page lists them:
    with the watch's name and kind."""

    if not rows:
        return []
    watches = {w.id: w for w in db.list_playlists(None)}
    out = []
    for row in rows:
        watch = watches.get(row['playlist_id'])
        out.append({
            'watch_id': row['playlist_id'],
            'watch': watch.name if watch else '',
            'kind': watch.kind if watch else '',
            'track_id': row['track_spotify_id'],
            'filename': str(row['filename'] or ''),
        })
    return out


async def reconcile_loop(
    db: PlaylistMonitorDB,
    get_downloader: Callable[[], Optional[Downloader]],
    interval_seconds: int = RECONCILE_LOOP_INTERVAL,
    *,
    settings: Optional[dict[str, Any]] = None,
) -> None:
    """Background task: hourly, prune downloaded-track records for files
    that are no longer in any registered library folder.

    Runs independently of :func:`monitor_loop` and its per-watch
    schedule — this sweep always checks every known downloaded track
    across every watch, on its own fixed cadence. External folder settings
    are resolved again each sweep, so changes need no restart.
    """
    while True:
        try:
            # It only looks at files, so Focus doesn't hold it.
            await queue_pause.wait(maintenance=True)
            downloader = get_downloader()
            if downloader is not None:
                removed = await reconcile_downloaded_tracks(
                    db, downloader, settings=settings
                )
                if removed:
                    logger.info(
                        '{} downloaded-track record(s) removed: file no '
                        'longer found in the registered library folders',
                        removed,
                    )
        except Exception:
            logger.exception('Unexpected error in reconcile loop')
        await asyncio.sleep(interval_seconds)
