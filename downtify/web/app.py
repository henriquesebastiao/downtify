"""The FastAPI app: start-up and shutdown (``lifespan``), middleware,
every router (:mod:`downtify.web.routers`) and the static mounts.

The metadata comes from the public ``open.spotify.com/embed``
endpoints (no Spotify Web API key), the audio from YouTube via
``yt-dlp``."""

from __future__ import annotations

import asyncio
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from starlette.middleware.gzip import GZipMiddleware

# Must stay the first downtify import: it puts the yt-dlp saved by
# Settings > Sources > YouTube on sys.path before anything imports
# yt-dlp (downtify/sources/ytdlp/boot.py).
import downtify.sources.ytdlp.boot  # noqa: F401
from downtify import __version__
from downtify.auth.activity import ActivityLog
from downtify.auth.core import (
    AuthMiddleware,
    AuthStore,
    auth_disabled_from_env,
)
from downtify.auth.oidc import (
    OIDCConfig,
    OIDCProvider,
    local_login_enabled_from_env,
)
from downtify.auth.storage_quota import StorageQuotas
from downtify.auth.traffic import (
    TrafficCounters,
    TrafficMiddleware,
    traffic_flush_loop,
)
from downtify.core import paths
from downtify.core.db import runtime as db_runtime
from downtify.core.db.config import resolve_database_url
from downtify.core.db.core import Database
from downtify.core.db.migrate_sqlite import (
    MARKER_NAME,
)
from downtify.core.mdns import Announcer, discovery_enabled
from downtify.core.server_identity import ServerIdentity
from downtify.core.server_port import (
    DEFAULT_PORT,
    request_restart,
)
from downtify.core.startup_timing import StartupTimings
from downtify.core.update_check import UpdateChecker, update_check_loop
from downtify.discovery import artist_art_sharpen
from downtify.discovery.discover import DiscoverStore
from downtify.downloads.download_sources import DownloadSources
from downtify.downloads.downloader import Downloader
from downtify.downloads.file_providers import FileProviders
from downtify.downloads.log import DownloadLog
from downtify.downloads.music_video import MusicVideos, probe
from downtify.downloads.queue import PendingDownloads, queue_pause
from downtify.integrations import notifications
from downtify.integrations.listenbrainz import ListenBrainz
from downtify.integrations.navidrome_index import NavidromeIndex
from downtify.integrations.navidrome_plays import NavidromePlays
from downtify.library.album_editions import AlbumEditions
from downtify.library.catalog import (
    list_library_entries,
)
from downtify.library.catalog_worker import start_catalog_worker
from downtify.library.external_sync import ExternalSyncJob
from downtify.library.metadata_cache import LibraryMetadataCache
from downtify.library.paths_cache import (
    bind_listing_store,
    invalidate_library_paths_cache,
    set_listing_refresh_fn,
    set_listing_refresh_gate,
)
from downtify.library.sync import LibrarySync
from downtify.library.track_index import TrackIndex
from downtify.library.track_owners import TrackOwners
from downtify.library.trash import trash_from_env
from downtify.library.usage import UsageSnapshots
from downtify.library.user_folders import UserFolders
from downtify.library.video_posters import VideoPosters
from downtify.library.visibility import LibraryVisibility
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import focus as maintenance_focus
from downtify.maintenance import gate as maintenance_gate
from downtify.maintenance import slots as maintenance_slots
from downtify.metadata import spotify_hashes
from downtify.monitor import reconcile_log, watch_reads
from downtify.monitor.core import (
    PlaylistMonitorDB,
    monitor_loop,
    reconcile_loop,
    share_download_slots,
)
from downtify.player.play_history import PlayHistory
from downtify.player.podcasts import PodcastStore
from downtify.player.stream import (
    stream_cache_from_env,
    video_preview_cache_from_env,
)
from downtify.player.transcode import transcoder_from_env
from downtify.playlists import cover_upgrade
from downtify.playlists.batches import PlaylistBatchStore, ensure_batch_records
from downtify.playlists.catalog import (
    ManualPlaylistOwners,
    PlaylistCatalog,
)
from downtify.playlists.external import ExternalPlaylistImports
from downtify.playlists.hidden import PlaylistHiddenSongs
from downtify.playlists.likes import LikedTracks
from downtify.playlists.saved_links import SavedLinks
from downtify.playlists.shares import PlaylistShares
from downtify.playlists.spotify_cache import (
    PlaylistSpotifyCache,
    playlist_spotify_cache_loop,
)
from downtify.services import artists as artist_service
from downtify.services import batches as batch_jobs
from downtify.services import discovery_cleanup, ownership
from downtify.services import downloads as download_service
from downtify.services import library as library_service
from downtify.services import likes as like_service
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.services import usage as usage_service
from downtify.sources import providers
from downtify.sources.slskd_misses import SlskdMisses
from downtify.sources.ytdlp import health as ytdlp_health
from downtify.sources.ytdlp import runtime as ytdlp_runtime
from downtify.sources.ytdlp.cookie_refresh import (
    bind_store as bind_cookie_store,
)
from downtify.sources.ytdlp.cookie_refresh import cookie_refresh_loop
from downtify.sources.ytdlp.cookies import CookiesStore
from downtify.sources.ytdlp.folder import YtdlpFolder
from downtify.sources.ytdlp.update import (
    DRAIN_SECONDS as YTDLP_DRAIN_SECONDS,
)
from downtify.sources.ytdlp.update import (
    YtdlpUpdater,
    version_key,
    ytdlp_update_loop,
)
from downtify.sources.ytdlp.update import (
    running_version as running_ytdlp_version,
)
from downtify.subsonic.credentials import SubsonicCredentials
from downtify.subsonic.store import SubsonicStore
from downtify.tagging.compilation import CompilationMarks
from downtify.tagging.cover_cache import CoverArtCache
from downtify.tagging.cover_thumbs import CoverThumbs
from downtify.tagging.loudness import LoudnessAnalyzer
from downtify.tagging.lyrics_cache import LyricsLookupCache
from downtify.upgrade import youtube_upgrade
from downtify.upgrade.deemix import DeemixLibraryUpgrade
from downtify.upgrade.deemix_store import AudioReplacementStore
from downtify.upgrade.hand_replaced import HandReplacedFiles
from downtify.upgrade.runner import LibraryUpgradeRunner, UpgradeDeps
from downtify.upgrade.store import LibraryUpgradeDB
from downtify.upgrade.youtube_store import YoutubeUpgradeStore
from downtify.web import routers
from downtify.web.etag import JsonETagMiddleware
from downtify.web.routes import acoustid as acoustid_routes
from downtify.web.routes import aurral as aurral_routes
from downtify.web.routes import backups as backup_routes
from downtify.web.routes import listenbrainz as listenbrainz_routes
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import navidrome_ratings as navidrome_ratings_routes
from downtify.web.routes import notifications as notification_routes
from downtify.web.routes import spotify_companion as spotify_companion_routes
from downtify.web.routes import trash as trash_routes
from downtify.web.static import (
    LibraryAudioFiles,
    SPAStaticFiles,
)


def _use_ytdlp_folder(downloader: Downloader) -> None:
    """Give *downloader* yt-dlp's folder (``YTDLP_DIR``) and finish what a
    restart interrupted: unfinished downloads go, finished songs move into
    the library. Without a usable folder, yt-dlp writes into the library
    as before."""

    folder = YtdlpFolder(paths.YTDLP_DIR)
    try:
        folder.in_progress.mkdir(parents=True, exist_ok=True)
        folder.completed.mkdir(parents=True, exist_ok=True)
        folder.recover(downloader.download_dir)
    except OSError:
        logger.exception(
            'yt-dlp folder {} is not usable; downloading into the library',
            paths.YTDLP_DIR,
        )
        return
    downloader.ytdlp_folder = folder


def _downloading() -> bool:
    return any(
        job.get('status') == 'downloading'
        for job in app_state.state.download_jobs.values()
    )


def _long_jobs_quiet() -> bool:
    """No long job (library upgrade, Doctor, ratings, backup...) runs."""

    runner = app_state.state.upgrade_runner
    if runner is not None and runner.busy():
        return False
    return not any(
        task.state == 'running'
        for task in notifications.dispatcher.read_tasks()
    )


def _downtify_quiet() -> bool:
    """Nothing is downloading and no long job runs: a restart (for a new
    yt-dlp) interrupts nothing."""

    if any(
        job.get('status') in {'queued', 'downloading'}
        for job in app_state.state.download_jobs.values()
    ):
        return False
    return _long_jobs_quiet()


def _ytdlp_updater() -> YtdlpUpdater:
    def cookies_file() -> Optional[str]:
        store = app_state.state.cookies_store
        path = store.active_path() if store is not None else None
        return str(path) if path else None

    def restart_while_failing(waited: float) -> bool:
        """YouTube downloads keep failing and a tested fix is ready: the
        queue is saved and carries on after a restart, so only long jobs
        hold it - and downloads still running get a few minutes."""

        if not _long_jobs_quiet():
            return False
        return not _downloading() or waited >= YTDLP_DRAIN_SECONDS

    def on_repaired() -> None:
        # Watch songs that failed meanwhile are tried at the next check.
        download_service.start_retry_waits_over('YouTube downloads repaired')

    ytdlp_runtime.configure(paths.DATABASE_DIR)
    updater = YtdlpUpdater(
        paths.DATABASE_DIR,
        cookies_file=cookies_file,
        is_idle=_downtify_quiet,
        is_failing=lambda: ytdlp_health.monitor.broken,
        restart_while_failing=restart_while_failing,
        on_repaired=on_repaired,
        restart=request_restart,
    )

    def update_hint() -> str:
        state = updater.load()
        latest = state['latest']
        newer = latest and version_key(latest) > version_key(
            running_ytdlp_version()
        )
        if state['enabled']:
            return 'Downtify is trying to repair it now. '
        if newer:
            return (
                f'Downtify is trying to repair it now. yt-dlp {latest} is '
                'out: turn on "Update yt-dlp by itself" in Settings > '
                'Sources so the repair can use it. '
            )
        return (
            'Downtify is trying to repair it now. Turn on "Update yt-dlp '
            'by itself" in Settings > Sources so the repair can also try '
            'newer yt-dlp builds. '
        )

    ytdlp_health.monitor.version = running_ytdlp_version
    ytdlp_health.monitor.on_broken = updater.ask_soon
    ytdlp_health.monitor.update_hint = update_hint
    return updater


DEFAULT_HOST = os.getenv('HOST', '0.0.0.0')


# Where the server listens, for the LAN announcement; set by main().
LISTEN: dict[str, Any] = {
    'host': DEFAULT_HOST,
    'port': DEFAULT_PORT,
    'source': 'default',
}


def _spotify_id_for_library_file(stored_path: str) -> str:
    """The Spotify track a library file was downloaded for, if known."""

    index = app_state.state.track_index
    if index is None:
        return ''
    return index.spotify_id_for_filename(stored_path) or ''


def _downloads_using_disk() -> bool:
    """True while a queue job is writing audio (yt-dlp / ffmpeg), or may
    start any moment. A held queue's waiting songs may wait for hours."""

    busy = (
        {'downloading'} if queue_pause.blocked else {'queued', 'downloading'}
    )
    return any(
        str(job.get('status') or '') in busy
        for job in app_state.state.download_jobs.values()
    )


def _warm_library_listing() -> None:
    """Build ``GET /tracks`` in the background so the first UI load is warm."""

    began = time.monotonic()
    try:
        ctx = app_state.library_context()
        set_listing_refresh_fn(lambda: list_library_entries(ctx))
        entries = list_library_entries(ctx)
    except Exception:
        logger.opt(exception=True).debug('Library listing warm failed')
        return
    # In the background, after start-up: the first library page waits
    # for it, so it gets its own line.
    logger.info(
        'Library listing ready: {} song(s) in {:.1f} s',
        len(entries),
        time.monotonic() - began,
    )


def _since(timings: Optional[StartupTimings], name: str, began: float) -> None:
    if timings is not None:
        timings.since(name, began)


def _open_library_stores(
    monitor_db_path: Path | Database,
    timings: Optional[StartupTimings] = None,
) -> None:
    """Open the library catalog/index/cache stores in /data and backfill the
    track index and playlist catalog from Playlist Monitor history.

    With *timings*, each part is timed for the start-up log."""

    stores_began = time.monotonic()
    library_db = db_runtime.db_target('library', paths.DATABASE_DIR)
    app_state.state.track_index = TrackIndex(library_db)
    app_state.state.navidrome_index = NavidromeIndex(library_db)
    app_state.state.metadata_cache = LibraryMetadataCache(library_db)
    bind_listing_store(library_db)
    set_listing_refresh_gate(_downloads_using_disk)
    app_state.state.playlist_catalog = PlaylistCatalog(library_db)
    app_state.state.manual_playlist_owners = ManualPlaylistOwners(library_db)
    app_state.state.playlist_shares = PlaylistShares(library_db)
    # Playlist and album links saved to stream (downtify/playlists/saved_links.py).
    app_state.state.saved_links = SavedLinks(library_db)
    # Each account's plays, for its Stats page
    # (downtify/player/play_history.py).
    app_state.state.play_history = PlayHistory(library_db)
    # Each account's plays, sent on to its ListenBrainz profile
    # (downtify/integrations/listenbrainz.py).
    if app_state.state.listenbrainz is not None:
        app_state.state.listenbrainz.stop()
    app_state.state.listenbrainz = ListenBrainz(
        paths.DATABASE_DIR / 'listenbrainz.json', version=__version__
    )
    app_state.state.listenbrainz.start()
    app_state.state.play_history.listeners.append(
        app_state.state.listenbrainz.note_play
    )
    # Plays made in Navidrome, added to one admin's play history
    # (downtify/integrations/navidrome_plays.py).
    if app_state.state.navidrome_plays is not None:
        app_state.state.navidrome_plays.stop()
    app_state.state.navidrome_plays = NavidromePlays(
        paths.DATABASE_DIR / 'navidrome_plays.json',
        app_state.state.play_history,
        lambda: app_state.state.settings or {},
        allowed=discovery_cleanup.is_admin,
    )
    app_state.state.navidrome_plays.start()
    # Stars, ratings and play queues of Subsonic apps
    # (downtify/subsonic/store.py).
    app_state.state.subsonic = SubsonicStore(library_db)
    app_state.state.playlist_hidden = PlaylistHiddenSongs(library_db)
    app_state.state.file_providers = FileProviders(library_db)
    app_state.state.download_log = DownloadLog(library_db)
    app_state.state.slskd_misses = SlskdMisses(library_db)
    # The editions found per library album (Complete album, the Doctor's
    # Incomplete albums; downtify/library/album_editions.py).
    app_state.state.album_editions = AlbumEditions(library_db)
    app_state.state.youtube_upgrade = YoutubeUpgradeStore(library_db)
    app_state.state.usage_snapshots = UsageSnapshots(library_db)
    app_state.state.external_playlist_imports = ExternalPlaylistImports(
        library_db
    )
    app_state.state.loudness_analyzer = LoudnessAnalyzer(
        library_db, app_state.library_context
    )
    app_state.state.playlist_batch_store = PlaylistBatchStore(library_db)
    app_state.state.pending_downloads = PendingDownloads(library_db)
    # Restore the gate before monitors or upgrade recovery can start work.
    if app_state.state.pending_downloads.paused():
        queue_pause.pause()
    else:
        queue_pause.resume()
    maintenance_focus.focus.restore()
    # Before any watch check: how long failing songs still wait, and
    # whether an update starts those waits over (downtify/monitor/retry_backoff.py).
    download_service.load_retry_waits()
    app_state.state.playlist_spotify_cache = PlaylistSpotifyCache(library_db)
    app_state.state.lyrics_cache = LyricsLookupCache(library_db)
    app_state.state.likes = LikedTracks(library_db)
    app_state.state.track_owners = TrackOwners(library_db)
    # Each song's music video (downtify/downloads/music_video.py, issue #680).
    app_state.state.music_videos = MusicVideos(library_db)
    # Their posters, for the Library's Videos tab.
    app_state.state.video_posters = VideoPosters(
        paths.DATABASE_DIR / 'video_posters', probe=probe
    )
    # Per-user storage quotas (downtify/auth/storage_quota.py).
    app_state.state.storage_quotas = StorageQuotas(library_db)
    # Each account's own folder (downtify/library/user_folders.py).
    app_state.state.user_folders = UserFolders(library_db)
    app_state.state.library_visibility = LibraryVisibility(library_db)
    app_state.state.traffic = TrafficCounters(library_db)
    # Albums an admin marked (or unmarked) as Various Artists by hand.
    app_state.state.compilation_marks = CompilationMarks(library_db)
    # Files whose audio an admin replaced by hand: downloads leave them be.
    app_state.state.hand_replaced = HandReplacedFiles(library_db)
    # Each file's upload, and uploads rejected per song (issue #582).
    app_state.state.download_sources = DownloadSources(library_db)
    app_state.state.podcasts = PodcastStore(library_db)
    # The music trash (downtify/library/trash.py), when the operator
    # turned it on. A configuration that doesn't load stops the server:
    # carrying on would quietly bring permanent deletion back.
    try:
        app_state.state.library_trash = trash_from_env(
            paths.DOWNLOAD_DIR, library_db
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error(
            'Music trash configuration unusable ({}): fix '
            'DOWNTIFY_TRASH_CONFIG or unset it',
            error,
        )
        raise
    if app_state.state.library_trash is not None:
        logger.info(
            'Music trash on ({} worker): {}',
            app_state.state.library_trash.worker,
            ', '.join(sorted(app_state.state.library_trash.roots)),
        )
    if app_state.state.downloader is not None:
        app_state.state.downloader.trash_store = app_state.state.library_trash
        app_state.state.downloader.hand_replaced = (
            app_state.state.hand_replaced
        )
        app_state.state.downloader.download_sources = (
            app_state.state.download_sources
        )
    # The mobile API (downtify/web/routes/mobile.py).
    app_state.state.library_sync = LibrarySync(library_db)
    app_state.state.transcoder = transcoder_from_env(paths.DATABASE_DIR)
    app_state.state.stream_cache = stream_cache_from_env(paths.DATABASE_DIR)
    # Music video previews on the search page (issue #680).
    app_state.state.video_preview_cache = video_preview_cache_from_env(
        paths.DATABASE_DIR
    )
    app_state.state.cover_thumbs = CoverThumbs(
        paths.DATABASE_DIR / 'cover_thumbs'
    )
    app_state.state.discover = DiscoverStore(library_db)
    app_state.state.cover_cache = CoverArtCache(
        paths.DATABASE_DIR / 'cover_cache'
    )
    app_state.state.audio_replacements = AudioReplacementStore(library_db)

    def publish_replacements() -> None:
        app_state.state.library_visibility.invalidate()
        invalidate_library_paths_cache(drop_entries=True)
        ctx = app_state.library_context()
        app_state.state.library_sync.refresh(list_library_entries(ctx))

    replacement = DeemixLibraryUpgrade(
        app_state.state.audio_replacements,
        app_state.library_context,
        lambda: app_state.state.settings,
        lambda: {
            str(p['track'].get('file') or '')
            for p in app_state.state.now_playing.active()
        },
        publish_replacements,
        rekey_owners=ownership.rekey_file_owners,
        lyrics_cache=app_state.state.lyrics_cache,
    )
    app_state.state.upgrade_runner = LibraryUpgradeRunner(
        LibraryUpgradeDB(library_db),
        UpgradeDeps(
            context=app_state.library_context,
            settings=lambda: app_state.state.settings,
            version=app_state.state.version,
            spotify_id_for=_spotify_id_for_library_file,
            lyrics_cache=app_state.state.lyrics_cache,
            publish=library_service.broadcast_upgrade_progress,
            rekey_owners=ownership.rekey_file_owners,
            audio_replacement=replacement,
            hand_replaced=app_state.state.hand_replaced,
            download_sources=app_state.state.download_sources,
            acoustid_key=acoustid_routes.current_key,
            loudness_info=app_state.state.loudness_analyzer.info,
            music_videos=app_state.state.music_videos,
            # Built further down: asked for when a video is downloaded.
            downloader=lambda: app_state.state.downloader,
        ),
    )
    app_state.state.external_sync = ExternalSyncJob(
        paths.DATABASE_DIR / 'external_sync.json'
    )
    _since(timings, 'opening the library stores', stores_began)
    ctx = app_state.library_context()
    # The library is unreachable until these two finish. They go through
    # every watch's download history on every start but write only what
    # changed, so a normal start is quick. They stay before the library
    # opens: watches and the restored queue must see old songs indexed,
    # or they would download them again.
    backfill_started = time.monotonic()
    try:
        imported = app_state.state.track_index.backfill_from_monitor_db(
            monitor_db_path
        )
        if imported:
            logger.info(
                'Track library index: imported {} path(s) from monitor '
                'history',
                imported,
            )
    except Exception:
        logger.exception('Track library backfill from monitor db failed')
    _since(timings, 'watch history: track index', backfill_started)
    catalog_began = time.monotonic()
    try:
        linked = app_state.state.playlist_catalog.backfill_from_monitor_db(
            monitor_db_path,
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
        )
        if linked:
            logger.info(
                'Playlist catalog: linked {} track(s) from monitor history',
                linked,
            )
    except Exception:
        logger.exception('Playlist catalog backfill from monitor db failed')
    _since(timings, 'watch history: playlist catalog', catalog_began)
    logger.info(
        'Watch history checked against the library in {:.1f} s',
        time.monotonic() - backfill_started,
    )
    batches_began = time.monotonic()
    try:
        registered = ensure_batch_records(
            app_state.state.playlist_batch_store,
            batch_jobs.collect_playlist_batch_sync_rows(),
        )
        if registered:
            logger.info(
                'Playlist batches: registered {} playlist(s) from library',
                registered,
            )
    except Exception:
        logger.exception('Playlist batch sync from library failed')
    _since(timings, 'playlist batches', batches_began)


def open_auth_store() -> AuthStore:
    """The sign-in store in /data (``downtify_auth.db``, ``.auth_secret``).

    The first start creates the admin ``admin`` / ``downtify``; on a
    server that ran an older version before (its files are in /data),
    the web app also tells whoever signs in next that accounts exist now.
    """

    paths.DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    existing = any(
        (paths.DATABASE_DIR / name).exists()
        for name in (
            'settings.json',
            'downtify_monitor.db',
            'downtify_auth.db',
        )
    )
    if os.getenv('DOWNTIFY_REQUIRE_SIGN_IN', '').strip():
        logger.warning(
            'DOWNTIFY_REQUIRE_SIGN_IN is no longer used: signing in is '
            'always required. Remove it from your configuration.'
        )
    disabled = auth_disabled_from_env()
    if disabled:
        logger.warning(
            'DOWNTIFY_DISABLE_AUTH is on: no sign-in, anyone who can reach '
            'this server uses it as the admin. Only for a server nobody '
            'else can reach.'
        )
    return AuthStore(
        db_runtime.db_target('auth', paths.DATABASE_DIR),
        paths.DATABASE_DIR / '.auth_secret',
        existing_install=existing,
        auth_disabled=disabled,
    )


def _warn_if_migrated_to_sqlite() -> None:
    """Warn when the server runs on SQLite although the data was migrated
    to PostgreSQL: the SQLite files are then stale."""

    if resolve_database_url():
        return
    data_dir = Path(os.getenv('DATABASE_DIR') or '/data')
    if not (data_dir / MARKER_NAME).exists():
        return
    logger.warning(
        'This data was migrated to PostgreSQL ({} exists), but no PostgreSQL '
        'connection is set (DATABASE_URL or POSTGRES_HOST), so the server is '
        'using the SQLite files in {}, which may be stale. To go back to the '
        'migrated data, set DATABASE_URL to the PostgreSQL URL.',
        MARKER_NAME,
        data_dir,
    )


def build_app() -> FastAPI:
    paths.DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    paths.DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    _warn_if_migrated_to_sqlite()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # The page answers once every step up to ``yield`` is done.
        timings = StartupTimings()
        loop = asyncio.get_running_loop()
        start_catalog_worker()
        app_state.state.loop = loop
        app_state.state.download_semaphore = asyncio.Semaphore(
            app_settings.clamp_parallel_downloads(
                app_state.state.settings.get('max_parallel_downloads', 3)
            )
        )
        app_state.state.maintenance_semaphore = maintenance_slots.build(
            app_state.state.settings
        )
        db_path = db_runtime.db_target('monitor', paths.DATABASE_DIR)
        with timings.step('opening the watch database'):
            app_state.state.monitor_db = PlaylistMonitorDB(db_path)
        # What the hourly sweep of downloaded songs forgot, or held
        # back (downtify/monitor/reconcile_log.py), kept across
        # restarts. Before the sweep starts, or its first result is lost.
        reconcile_log.configure(paths.DATABASE_DIR / reconcile_log.FILE_NAME)
        app_state.state.downloader.download_policy = (
            app_state.state.monitor_db.download_policy
        )
        app_state.state.downloader.download_policy_limit = lambda: (
            app_state.state.settings.get('download_retry_budget_minutes', 0)
        )
        _open_library_stores(db_path, timings)
        if app_state.state.library_trash is not None:
            app_state.spawn_task(
                trash_routes.watch_trash(), name='library-trash-events'
            )
        # Songs that left a ListenBrainz discovery watch, hourly
        # (downtify/services/discovery_cleanup.py).
        app_state.spawn_task(
            listenbrainz_routes.run_cleanup_loop(), name='discovery-cleanup'
        )
        # First start with per-user libraries: every file on disk
        # becomes the migration user's (plus their likes, playlists,
        # batches, shows, watches and history). Later arrivals record
        # their real downloader.
        try:
            with timings.step('ownership check'):
                await asyncio.to_thread(ownership.migrate_first_run_ownership)
        except Exception:
            logger.opt(exception=True).warning(
                'Ownership backfill failed; will retry on next start'
            )
        threading.Thread(
            target=_warm_library_listing,
            name='downtify-library-warm',
            daemon=True,
        ).start()
        # Keeps the cached Spotify track lists of known playlists fresh for
        # the playlist batch reports.
        app_state.spawn_task(
            playlist_spotify_cache_loop(
                app_state.state.playlist_spotify_cache,
                batch_jobs.known_spotify_playlist_ids,
                settings=app_state.state.settings,
            ),
            name='playlist-spotify-cache',
        )
        # The Spotify companion's store, before the monitor starts: with
        # it on, personal Spotify mixes are read by the companion, never
        # signed out (downtify/integrations/spotify_companion.py).
        with timings.step('Spotify companion'):
            spotify_companion_routes.store()
        app_state.spawn_task(
            spotify_companion_routes.run(), name='companion-loop'
        )
        # Watch downloads share the "Parallel downloads" limit.
        share_download_slots(lambda: app_state.state.download_semaphore)
        app_state.spawn_task(
            monitor_loop(
                db=app_state.state.monitor_db,
                get_downloader=lambda: app_state.state.downloader,
                broadcast=app_state.state.connections.broadcast,
                loop=loop,
                settings=app_state.state.settings,
                get_library=library_service.library_stores,
                get_podcasts=lambda: app_state.state.podcasts,
            ),
            name='monitor-loop',
        )
        # Keeps the YouTube cookies.txt signed in: rotates the session
        # cookies like the browser tab they came from would and saves the
        # new values (downtify/sources/ytdlp/cookie_refresh.py).
        if app_state.state.cookies_store is not None:
            app_state.spawn_task(
                cookie_refresh_loop(app_state.state.cookies_store),
                name='cookie-refresh-loop',
            )
        # Served bytes are counted in memory (an event-loop write per
        # response stalled every request); this saves them.
        app_state.spawn_task(
            traffic_flush_loop(lambda: app_state.state.traffic),
            name='traffic-flush',
        )
        # Separate hourly sweep that forgets a downloaded-track record once
        # its file is gone from the registered library folders — see
        # downtify/monitor/core.py:reconcile_loop for why this is a distinct,
        # slower cadence from the per-watch monitor_loop above.
        app_state.spawn_task(
            reconcile_loop(
                db=app_state.state.monitor_db,
                get_downloader=lambda: app_state.state.downloader,
                settings=app_state.state.settings,
            ),
            name='reconcile-loop',
        )
        # Hourly check against GitHub Releases (see
        # downtify/core/update_check.py) so the footer can tell the user a
        # newer Downtify is out. GET /api/check_update only ever reads
        # this loop's cached result — the request to GitHub never blocks
        # a page load.
        app_state.state.update_checker = UpdateChecker()
        app_state.spawn_task(
            update_check_loop(app_state.state.update_checker),
            name='update-check-loop',
        )
        # Settings > Sources > YouTube: yt-dlp updates itself when that
        # is on, and YouTube downloads that keep failing are reported
        # (downtify/sources/ytdlp/update.py, downtify/sources/ytdlp/health.py).
        app_state.state.ytdlp_updater = _ytdlp_updater()
        app_state.spawn_task(
            ytdlp_update_loop(app_state.state.ytdlp_updater),
            name='ytdlp-update-loop',
        )
        # The library's size once an hour, for the growth on the library
        # usage page (downtify/library/usage.py).
        app_state.spawn_task(
            usage_service.usage_snapshot_loop(), name='usage-snapshot-loop'
        )
        # Pause downloads before the disk is full (downtify/downloads/disk_guard.py).
        app_state.spawn_task(
            usage_service.disk_guard_loop(), name='disk-guard-loop'
        )
        # Heavy library jobs take turns under a memory budget
        # (downtify/maintenance/coordinator.py).
        try:
            maintenance_routes.configure()
        except Exception:
            logger.exception('Maintenance: could not start the coordinator')
            # No job can run, so downloads must not wait for one.
            await maintenance_focus.focus.turn_off('unavailable')
        app_state.spawn_task(
            maintenance_routes.maintenance_loop(), name='maintenance-loop'
        )
        # Saved artist photos/banners swapped for sharper copies once a
        # day (downtify/discovery/artist_art_sharpen.py).
        app_state.spawn_task(
            artist_art_sharpen.sharpen_loop(
                artist_service.artist_profile_download_dir,
                app_state.state.settings,
                artist_service.artist_image_kinds_to_save,
            ),
            name='artist-art-sharpen',
        )
        # Automatic backups (Settings > Server > Backups).
        app_state.spawn_task(
            backup_routes.schedule_loop(), name='backup-schedule'
        )
        # Settings > Notifications: off until turned on; reads the job
        # records above and sends what changed (downtify/integrations/notifications.py).
        app_state.spawn_task(
            notification_routes.run(), name='notifications-loop'
        )
        # Hand-over downloads for Aurral never outlive a restart
        # (downtify/integrations/aurral.py).
        aurral_routes.reset()
        # The repeat schedule of the Navidrome star ratings. Its name must
        # not start with "navidrome-ratings": that prefix is the
        # library-only lease a running job holds.
        app_state.spawn_task(
            navidrome_ratings_routes.schedule_loop(),
            name='ratings-schedule-loop',
        )
        # Upgrade YouTube downloads: the nightly run, when it is on
        # (downtify/upgrade/youtube_upgrade.py).
        app_state.spawn_task(
            youtube_upgrade.youtube_upgrade_nightly_loop(),
            name='youtube-upgrade-nightly',
        )
        # "Found on this network" in the apps (downtify/core/mdns.py).
        if discovery_enabled() and app_state.state.identity is not None:
            announcer = Announcer(
                app_state.state.identity,
                version=__version__,
                port=LISTEN['port'],
                host=LISTEN['host'],
            )
            with timings.step('network discovery'):
                if await announcer.start():
                    app_state.state.discovery = announcer
        # The liked songs playlist is a file; if it was deleted (or the
        # library moved) while Downtify was off, write it again.
        try:
            with timings.step('liked songs playlist'):
                like_service._sync_liked_playlist()
        except Exception:
            logger.exception('Liked songs playlist: could not sync')
        # A library upgrade can run for hours, so a restart in the
        # middle of one picks the queue back up where it stopped.
        if (
            app_state.state.upgrade_runner is not None
            and not app_state.state.settings.get('library_only')
        ):
            try:
                with timings.step('library upgrade resume'):
                    app_state.state.upgrade_runner.resume_after_restart()
            except Exception:
                logger.exception('Library upgrade: could not resume')
        # The download queue (and its pause switch) outlives a restart
        # or an update: unfinished jobs are queued again.
        try:
            with timings.step('download queue restore'):
                await download_service.restore_download_queue()
        except Exception:
            logger.exception('Download queue: could not restore')
        # Likewise a YouTube upgrade run the restart cut off: after the
        # queue, so it sees the restored downloads (and pause) and waits.
        try:
            with timings.step('YouTube upgrade resume'):
                youtube_upgrade.resume_after_restart()
        except Exception:
            logger.exception('YouTube upgrade: could not resume')
        timings.log_ready()

        yield

        # A later app in the same process starts clean.
        coordinator_module.coordinator = None
        maintenance_gate.set_loop(None)
        if app_state.state.discovery is not None:
            await app_state.state.discovery.stop()
            app_state.state.discovery = None
        await app_state.shutdown_resources()
        db_runtime.shutdown()

    app = FastAPI(
        lifespan=lifespan,
        title='Downtify',
        description=(
            'Download your Spotify playlists and songs along with album '
            'art and metadata in a self-hosted way via Docker.'
        ),
        version=__version__,
    )
    # Per-user served bytes (Settings → Users). Added before the auth
    # middleware so it runs inside it, seeing the principal it sets.
    app.add_middleware(
        TrafficMiddleware, get_counters=lambda: app_state.state.traffic
    )
    # Sign-in and paired apps (downtify/auth/core.py). Added before CORS so
    # CORS stays outermost and answers preflights without credentials.
    app_state.state.identity = ServerIdentity(paths.DATABASE_DIR)
    # Where this server listens (downtify/core/server_port.py), for Settings.
    app_state.state.listen = LISTEN
    app_state.state.auth = open_auth_store()
    # Subsonic app passwords (downtify/subsonic/credentials.py).
    app_state.state.subsonic_credentials = SubsonicCredentials(
        app_state.state.auth, paths.DATABASE_DIR / '.subsonic_secret'
    )
    oidc_config = OIDCConfig.from_env()
    app_state.state.local_login_enabled = local_login_enabled_from_env()
    if (
        not app_state.state.auth.auth_disabled
        and not app_state.state.local_login_enabled
        and oidc_config is None
    ):
        raise ValueError(
            'DOWNTIFY_DISABLE_LOCAL_LOGIN requires OIDC to be configured'
        )
    app_state.state.oidc = OIDCProvider(oidc_config) if oidc_config else None
    app_state.state.activity = ActivityLog(
        db_runtime.db_target('activity', paths.DATABASE_DIR)
    )
    app.add_middleware(
        AuthMiddleware,
        get_store=lambda: app_state.state.auth,
        get_tickets=lambda: app_state.state.ws_tickets,
    )
    # No credentials across origins: the web app is served from this same
    # origin, and apps send a token header. Allowing credentials with a
    # wildcard origin would let any website use a signed-in browser.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=['*'],
        allow_credentials=False,
        allow_methods=['*'],
        allow_headers=['*'],
        # What a Cast receiver (or any player on another origin) reading
        # a signed stream URL needs to see to seek.
        expose_headers=[
            'Accept-Ranges',
            'Content-Length',
            'Content-Range',
            'ETag',
            'X-Downtify-Transcoded',
        ],
    )
    # Inside the compression, so a 304 skips it. Large listings the web UI
    # reads again on every page load.
    app.add_middleware(
        JsonETagMiddleware,
        paths=(
            '/tracks',
            '/playlists',
            '/api/library/albums',
            '/api/library/artists',
            '/api/library/summary',
        ),
    )
    # Compress large JSON listings (``GET /tracks``) for the web UI. Level 4
    # is a fifth of the default 9's work for 6% more bytes, and it runs on
    # the event loop, where every other request waits for it.
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=4)

    settings_path = paths.DATABASE_DIR / 'settings.json'
    app_state.state.settings_path = settings_path
    app_state.state.settings = app_settings.load_settings(settings_path)

    # Lives alongside settings.json in the /data volume so an uploaded
    # cookies.txt survives container updates.
    # Watches whose playlist or artist keeps failing to read
    # (downtify/monitor/watch_reads.py), kept across restarts.
    watch_reads.configure(paths.DATABASE_DIR / watch_reads.FILE_NAME)
    # Spotify query codes learnt from its player after it changed them
    # (downtify/metadata/spotify_hashes.py), kept across restarts.
    spotify_hashes.configure(paths.DATABASE_DIR / spotify_hashes.FILE_NAME)
    # Which picture and size each saved playlist picture is
    # (downtify/playlists/cover_upgrade.py), so a smaller copy of the
    # same picture never replaces it.
    cover_upgrade.configure(paths.DATABASE_DIR)

    cookies_store = CookiesStore(paths.DATABASE_DIR / 'cookies.txt')
    app_state.state.cookies_store = cookies_store
    # yt-dlp's "cookies are no longer valid" / bot-check warnings land in
    # this store's health, shown on the settings page.
    bind_cookie_store(cookies_store)

    app_state.state.version = __version__
    app_state.state.downloader = Downloader(
        paths.DOWNLOAD_DIR,
        cookies_store=cookies_store,
        audio_format=app_state.state.settings['format'],
        audio_bitrate=app_state.state.settings.get('bitrate', '320'),
        output_template=app_state.state.settings['output'].replace(
            '.{output-ext}', ''
        ),
        lyrics_providers=app_settings.effective_lyrics_providers(
            app_state.state.settings
        ),
        lyrics_cache=app_state.state.lyrics_cache,
        organize_by_artist=bool(
            app_state.state.settings.get('organize_by_artist', False)
        ),
        organize_by_album=bool(
            app_state.state.settings.get('organize_by_album', False)
        ),
        match_folder_case=bool(
            app_state.state.settings.get('match_folder_case', True)
        ),
        download_cover_art=bool(
            app_state.state.settings.get('download_cover_art', True)
        ),
        cover_min_resolution=app_settings.clamp_cover_min_resolution(
            app_state.state.settings.get('cover_min_resolution', 0)
        ),
        cover_largest=app_state.state.settings.get('cover_largest') is True,
        write_isrc=bool(app_state.state.settings.get('write_isrc', True)),
        write_replaygain=app_state.state.settings.get('write_replaygain')
        is True,
        verify_downloaded_audio=bool(
            app_state.state.settings.get('verify_downloaded_audio', True)
        ),
        keep_youtube_original=app_state.state.settings.get(
            'keep_youtube_original'
        )
        is True,
        overwrite_existing_files=bool(
            app_state.state.settings.get('overwrite_existing_files', True)
        ),
        overwrite_keep_better=app_state.state.settings.get(
            'overwrite_keep_better'
        )
        is True,
        audio_providers=app_settings.effective_audio_providers(
            app_state.state.settings
        ),
        slskd_settings=app_settings.effective_slskd_settings(
            app_state.state.settings
        ),
        deemix_settings=app_settings.effective_deemix_settings(
            app_state.state.settings
        ),
        max_track_duration_seconds=app_state.max_track_duration_seconds(),
    )
    _use_ytdlp_folder(app_state.state.downloader)
    app_state.normalize_lyrics_location(app_state.state.settings)
    app_state.bind_lrc_resolver()
    # A finished download (from the UI or a monitor sweep alike) records
    # which provider fetched it and seeds its artist's profile; every
    # download, finished or not, is logged for the library usage page.
    app_state.state.downloader.on_downloaded = download_service.after_download
    app_state.state.downloader.on_outcome = (
        download_service.record_download_outcome
    )
    # A download gets the tags an admin set for its album by hand.
    app_state.state.downloader.album_override = (
        library_service.album_override_for
    )
    app_state.state.downloader.lyrics_synced_only = bool(
        app_state.state.settings.get('lyrics_synced_only')
    )
    providers.set_cover_minimum(
        app_settings.clamp_cover_min_resolution(
            app_state.state.settings.get('cover_min_resolution', 0)
        )
    )
    providers.set_cover_resolution(
        app_settings.clamp_cover_resolution(
            app_state.state.settings.get(
                'cover_resolution', providers.DEFAULT_COVER_RESOLUTION
            )
        )
    )
    from downtify.radio_routes import router as radio_router  # noqa: PLC0415

    app.include_router(radio_router)
    for api_router in routers.ROUTERS:
        app.include_router(api_router)

    app.mount(
        '/downloads',
        LibraryAudioFiles(directory=str(paths.DOWNLOAD_DIR)),
        name='downloads',
    )
    app.mount(
        '/',
        SPAStaticFiles(directory=paths.WEB_GUI_LOCATION, html=True),
        name='static',
    )
    return app
