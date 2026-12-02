"""Downtify entry point.

Boots the FastAPI app that powers the web UI. The previous incarnation
relied on the Spotify Web API (via ``spotdl`` + ``spotipy``); since that
path now requires a Spotify Premium account, this version resolves
metadata directly from the public ``open.spotify.com/embed`` endpoints
and pulls the audio from YouTube via ``yt-dlp``.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import mimetypes
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from load_dotenv import load_dotenv
from loguru import logger
from starlette.exceptions import HTTPException as StaticHTTPException
from starlette.middleware.gzip import GZipMiddleware
from uvicorn import Config, Server

# Must stay the first downtify import: it puts the yt-dlp saved by
# Settings > Sources > YouTube on sys.path before anything imports
# yt-dlp (downtify/ytdlp_boot.py).
import downtify.ytdlp_boot  # noqa: F401
from downtify import (
    __version__,
    account_routes,
    acoustid_routes,
    api,
    aurral_routes,
    auth_routes,
    backup_routes,
    doctor_ai_routes,
    doctor_routes,
    download_policy_routes,
    low_bitrate_routes,
    mobile_routes,
    navidrome_ratings_routes,
    notification_routes,
    notifications,
    spotify_companion_routes,
    spotify_hashes,
    stats_routes,
    storage_quota_routes,
    trash_routes,
    wanted_routes,
    watch_reads,
    ytdlp_health,
    ytdlp_routes,
)
from downtify.activity import ActivityLog
from downtify.auth import AuthMiddleware, AuthStore, auth_disabled_from_env
from downtify.catalog_worker import start_catalog_worker
from downtify.compilation import CompilationMarks
from downtify.cookie_refresh import bind_store as bind_cookie_store
from downtify.cookie_refresh import cookie_refresh_loop
from downtify.cookies import CookiesStore
from downtify.cover_art import extract_cover_art
from downtify.cover_cache import CoverArtCache
from downtify.cover_thumbs import CoverThumbs
from downtify.cover_thumbs import normalize_size as normalize_cover_size
from downtify.db import runtime as db_runtime
from downtify.db.config import DbConfig
from downtify.db.core import Database
from downtify.db.migrate_sqlite import (
    MARKER_NAME,
    MigrationError,
    format_report,
    migrate,
)
from downtify.deemix_upgrade import DeemixLibraryUpgrade, alias_file
from downtify.deemix_upgrade_store import AudioReplacementStore
from downtify.discover import DiscoverStore
from downtify.discovery import Announcer, discovery_enabled
from downtify.download_log import DownloadLog
from downtify.download_queue import PendingDownloads, queue_pause
from downtify.download_sources import DownloadSources
from downtify.downloader import Downloader
from downtify.external_playlists import ExternalPlaylistImports
from downtify.external_sync import ExternalSyncJob
from downtify.file_providers import FileProviders
from downtify.hand_replaced import HandReplacedFiles
from downtify.http_etag import JsonETagMiddleware
from downtify.library_archive import (
    MAX_ARCHIVE_FILES,
    ArchiveTicketStore,
    archive_filename,
    stream_library_zip,
)
from downtify.library_catalog import (
    TRACK_QUERY_LIMIT_MAX,
    filter_library_entries,
    list_entries_for_playlist,
    list_library_entries,
    list_library_paths,
    resolve_library_file,
    resolve_library_image,
)
from downtify.library_cleanup import remove_track_leftovers
from downtify.library_metadata_cache import LibraryMetadataCache
from downtify.library_paths import library_file_root
from downtify.library_paths_cache import (
    bind_listing_store,
    set_listing_refresh_fn,
    set_listing_refresh_gate,
)
from downtify.library_sync import LibrarySync
from downtify.library_trash import trash_from_env
from downtify.library_upgrade import LibraryUpgradeRunner, UpgradeDeps
from downtify.library_upgrade_db import LibraryUpgradeDB
from downtify.library_usage import UsageSnapshots
from downtify.library_visibility import LibraryVisibility
from downtify.likes import LikedTracks
from downtify.loudness import LoudnessAnalyzer
from downtify.lyrics import read_track_lyrics
from downtify.lyrics_cache import LyricsLookupCache
from downtify.monitor import (
    PlaylistMonitorDB,
    monitor_loop,
    reconcile_loop,
    share_download_slots,
)
from downtify.music_video import MusicVideos
from downtify.navidrome_index import NavidromeIndex
from downtify.oidc import (
    OIDCConfig,
    OIDCProvider,
    local_login_enabled_from_env,
)
from downtify.play_history import PlayHistory
from downtify.playlist_batches import PlaylistBatchStore, ensure_batch_records
from downtify.playlist_catalog import (
    ManualPlaylistOwners,
    PlaylistCatalog,
)
from downtify.playlist_hidden import PlaylistHiddenSongs
from downtify.playlist_shares import PlaylistShares
from downtify.playlist_spotify_cache import (
    PlaylistSpotifyCache,
    playlist_spotify_cache_loop,
)
from downtify.podcasts import PodcastStore
from downtify.proxy_config import configure_outbound_proxy
from downtify.saved_links import SavedLinks
from downtify.server_identity import ServerIdentity
from downtify.server_port import (
    DEFAULT_PORT,
    request_restart,
    resolve_port,
    restart_wanted,
    set_restart_handler,
    write_runtime_port,
)
from downtify.slskd_misses import SlskdMisses
from downtify.startup_timing import StartupTimings
from downtify.storage_quota import StorageQuotas
from downtify.stream import stream_cache_from_env
from downtify.telemetry import redact_url_secrets
from downtify.track_index import TrackIndex
from downtify.track_owners import TrackOwners
from downtify.traffic import (
    TrafficCounters,
    TrafficMiddleware,
    traffic_flush_loop,
)
from downtify.transcode import transcoder_from_env
from downtify.update_check import UpdateChecker, update_check_loop
from downtify.ytdlp_folder import YtdlpFolder
from downtify.ytdlp_update import (
    YtdlpUpdater,
    version_key,
    ytdlp_update_loop,
)
from downtify.ytdlp_update import running_version as running_ytdlp_version

load_dotenv()


class _Server(Server):
    """Close tracked WebSockets before uvicorn waits on open connections.

    Uvicorn's shutdown order is: stop accepting, ask connections to
    close, *wait* for them, then run lifespan. The SPA keeps a
    WebSocket plus HTTP keep-alive (queue poll). Waiting on those is
    why the first Ctrl+C still served requests until a second press
    set ``force_exit``.
    """

    async def shutdown(self, sockets=None):
        try:
            await api.state.connections.close_all()
        except Exception:
            logger.exception('Could not close WebSockets on shutdown')
        await super().shutdown(sockets)


class _InterceptHandler(logging.Handler):
    """Redirect all stdlib logging records into loguru."""

    @staticmethod
    def emit(record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back  # type: ignore[assignment]
            depth += 1
        # Request lines (uvicorn.access) may carry a signed URL's
        # signature or a WebSocket ticket.
        logger.opt(depth=depth, exception=record.exc_info).log(
            level, redact_url_secrets(record.getMessage())
        )


def _setup_logging(level: str) -> None:
    logger.remove()
    logger.add(
        sys.stderr,
        format=(
            '<green>{time:YYYY-MM-DD HH:mm:ss}</green> | '
            '<level>{level: <8}</level> | '
            '<cyan>{name}</cyan> - '
            '<level>{message}</level>'
        ),
        level=level.upper(),
        colorize=None,
    )
    logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
    # Explicitly override uvicorn's loggers before it starts — uvicorn will
    # still write to these logger names, and we want them flowing through
    # loguru rather than being printed raw by uvicorn's default handler.
    for _name in ('uvicorn', 'uvicorn.error', 'uvicorn.access', 'fastapi'):
        _log = logging.getLogger(_name)
        _log.handlers = [_InterceptHandler()]
        _log.propagate = False
        _log.setLevel(level.upper())
    for _name in ('httpx', 'httpcore'):
        logging.getLogger(_name).setLevel(logging.WARNING)
    logging.getLogger('uvicorn.access').setLevel(
        logging.DEBUG if level.upper() == 'DEBUG' else logging.WARNING
    )


DOWNLOAD_DIR = Path(os.getenv('DOWNLOAD_DIR', '/downloads'))
DATABASE_DIR = Path(os.getenv('DATABASE_DIR', '/data'))
#: yt-dlp downloads, converts and tags here (``in-progress/``) and moves
#: a finished song into the library through ``completed/``; outside the
#: music folder so nothing half-done is ever in the library.
YTDLP_DIR = Path(os.getenv('YTDLP_DIR') or DATABASE_DIR / 'ytdlp')
WEB_GUI_LOCATION = os.getenv('WEB_GUI_LOCATION', '/downtify/frontend/dist')


def _use_ytdlp_folder(downloader: Downloader) -> None:
    """Give *downloader* yt-dlp's folder (``YTDLP_DIR``) and finish what a
    restart interrupted: unfinished downloads go, finished songs move into
    the library. Without a usable folder, yt-dlp writes into the library
    as before."""

    folder = YtdlpFolder(YTDLP_DIR)
    try:
        folder.in_progress.mkdir(parents=True, exist_ok=True)
        folder.completed.mkdir(parents=True, exist_ok=True)
        folder.recover(downloader.download_dir)
    except OSError:
        logger.exception(
            'yt-dlp folder {} is not usable; downloading into the library',
            YTDLP_DIR,
        )
        return
    downloader.ytdlp_folder = folder


def _downtify_quiet() -> bool:
    """Nothing is downloading and no long job runs: a restart (for a new
    yt-dlp) interrupts nothing."""

    if any(
        job.get('status') in {'queued', 'downloading'}
        for job in api.state.download_jobs.values()
    ):
        return False
    runner = api.state.upgrade_runner
    if runner is not None and runner.busy():
        return False
    return not any(
        task.state == 'running'
        for task in notifications.dispatcher.read_tasks()
    )


def _ytdlp_updater() -> YtdlpUpdater:
    def cookies_file() -> Optional[str]:
        store = api.state.cookies_store
        path = store.active_path() if store is not None else None
        return str(path) if path else None

    updater = YtdlpUpdater(
        DATABASE_DIR,
        cookies_file=cookies_file,
        is_idle=_downtify_quiet,
        restart=request_restart,
    )

    def update_hint() -> str:
        state = updater.load()
        latest = state['latest']
        newer = latest and version_key(latest) > version_key(
            running_ytdlp_version()
        )
        if state['enabled']:
            return 'Checking for a newer yt-dlp now. '
        if newer:
            return (
                f'yt-dlp {latest} is out: turn on "Update yt-dlp by '
                'itself" in Settings > Sources. '
            )
        return (
            'Turn on "Update yt-dlp by itself" in Settings > Sources to '
            'get fixes without waiting for a Downtify release. '
        )

    ytdlp_health.monitor.version = running_ytdlp_version
    ytdlp_health.monitor.on_broken = updater.ask_soon
    ytdlp_health.monitor.update_hint = update_hint
    return updater


#: ``Cache-Control`` for the hashed files under ``assets/``.
IMMUTABLE_ASSET = 'public, max-age=31536000, immutable'
DEFAULT_HOST = os.getenv('HOST', '0.0.0.0')
# Where the server listens, for the LAN announcement; set by main().
_LISTEN: dict[str, Any] = {
    'host': DEFAULT_HOST,
    'port': DEFAULT_PORT,
    'source': 'default',
}


def _read_library_file(stored: str) -> Optional[Path]:
    ctx = api.library_context()
    full = resolve_library_file(stored, ctx)
    if full is None and api.state.audio_replacements is not None:
        full = alias_file(stored, api.state.audio_replacements, ctx)
    if full is not None and (
        '.downtify-trash' in full.resolve().parts
        or str(full.resolve()) in ctx.hidden_resolved
    ):
        return None
    return full


class LibraryAudioFiles(StaticFiles):
    """Old playback URLs survive a verified audio replacement."""

    async def get_response(self, path: str, scope: dict) -> Any:
        ctx = api.library_context()
        candidate = (DOWNLOAD_DIR / path).resolve()
        if (
            '.downtify-trash' in candidate.parts
            or path in ctx.hidden_files
            or str(candidate) in ctx.hidden_resolved
        ):
            raise StaticHTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except StaticHTTPException as exc:
            if exc.status_code != 404 or scope['method'] not in {
                'GET',
                'HEAD',
            }:
                raise
            full = _read_library_file(path)
            if full is None:
                raise
            return FileResponse(full)


class SPAStaticFiles(StaticFiles):
    """Serve ``index.html`` for unknown paths so SPA routing works.

    Vite puts a content hash in the name of everything under ``assets/``, so
    the browser may keep those for good. ``index.html`` names the current
    ones, so it is checked on every load: that is what lets an upgrade reach
    the browser without a forced reload.
    """

    async def get_response(self, path: str, scope):
        try:
            response = await super().get_response(path, scope)
        except Exception:
            response = await super().get_response('index.html', scope)
        else:
            if path.startswith('assets/'):
                response.headers['Cache-Control'] = IMMUTABLE_ASSET
                return response
        if response.headers.get('content-type', '').startswith('text/html'):
            response.headers['Cache-Control'] = 'no-cache'
        return response


def _fix_mime_types() -> None:
    mimetypes.add_type('application/javascript', '.js')
    mimetypes.add_type('application/javascript', '.mjs')
    mimetypes.add_type('text/css', '.css')


def _extract_cover(path: Path) -> tuple[bytes | None, str | None]:
    """Return ``(image_bytes, mime)`` for a track's cover, or ``(None, None)``.

    Embedded art first (ID3 APIC, FLAC Picture, MP4 ``covr``, Vorbis
    METADATA_BLOCK_PICTURE), then a ``cover.jpg``/``folder.jpg`` next to
    the file. The reader lives in ``downtify/cover_art.py`` so the library
    catalog's ``has_cover`` flag and the cover cache use the same logic.
    """

    return extract_cover_art(path)


#: Hard cap on a single batch-delete request, so an accidental
#: "select everything" on a huge library can't tie up a request
#: forever or send a payload that's obviously not a real selection.
MAX_BATCH_DELETE = 2000

#: Prepared "download these tracks as a ZIP" selections, claimed by the
#: browser navigation that follows (see downtify/library_archive.py).
_ARCHIVE_TICKETS = ArchiveTicketStore()


def _library_root_for(
    file: str,
    base: Path,
    slskd_dir: Optional[Path],
    extra_dirs: tuple[Path, ...] = (),
) -> tuple[Path, str]:
    """``(root, path relative to root)`` for a library path.

    ``slskd/...`` paths are slskd downloads left in place under the slskd
    folder; ``ext/<id>/...`` paths are extra library folders. Everything
    else is relative to the downloads folder.
    """
    return library_file_root(file, base, slskd_dir, extra_dirs)


def _delete_track_file(
    file: str,
    base: Path,
    slskd_dir: Optional[Path] = None,
    extra_dirs: tuple[Path, ...] = (),
) -> dict:
    """Delete one track (``file``, relative to ``base``) plus its
    sidecars, and prune the folder it leaves behind if it's now empty.

    ``slskd/...`` paths are resolved against ``slskd_dir`` instead, with the
    same cleanup, and pruning stops at the slskd folder. Extra-folder
    tracks (``ext/<id>/...``) resolve against ``extra_dirs``.

    Returns ``{'deleted': True}`` or ``{'deleted': False, 'error': str}``
    — this is the exact shape ``DELETE /delete`` has always returned;
    ``DELETE /delete/batch`` reuses it per file.
    """
    root, relative = _library_root_for(file, base, slskd_dir, extra_dirs)
    # Resolve and confine to its root to prevent path traversal.
    try:
        full = (root / relative).resolve()
        full.relative_to(root)
    except (ValueError, RuntimeError):
        return {'deleted': False, 'error': 'Invalid path'}
    if not full.is_file():
        return {'deleted': False, 'error': 'File not found'}
    try:
        full.unlink()
    except Exception as exc:
        return {'deleted': False, 'error': str(exc)}
    remove_track_leftovers(full, root)
    return {'deleted': True}


def _delete_tracks_batch(
    files: list[str],
    base: Path,
    slskd_dir: Optional[Path] = None,
    extra_dirs: tuple[Path, ...] = (),
) -> dict:
    """Delete every file in ``files`` (each relative to ``base``).

    Each file is handled independently through :func:`_delete_track_file`
    — one bad path or an already-gone file doesn't stop the rest.
    Raises :class:`ValueError` if ``files`` is larger than
    :data:`MAX_BATCH_DELETE`, so an accidental "select everything" on a
    huge library can't tie up a request forever.
    """
    # Dedupe (order-preserving) so a client sending the same path twice
    # can't have the second attempt report a spurious "File not found"
    # for a file the first attempt already removed.
    files = list(dict.fromkeys(files))
    if len(files) > MAX_BATCH_DELETE:
        raise ValueError(
            f'Cannot delete more than {MAX_BATCH_DELETE} files in one request'
        )
    results = {
        f: _delete_track_file(f, base, slskd_dir, extra_dirs) for f in files
    }
    deleted = sum(1 for r in results.values() if r['deleted'])
    return {
        'deleted_count': deleted,
        'failed_count': len(files) - deleted,
        'results': results,
    }


def _spotify_id_for_library_file(stored_path: str) -> str:
    """The Spotify track a library file was downloaded for, if known."""

    index = api.state.track_index
    if index is None:
        return ''
    return index.spotify_id_for_filename(stored_path) or ''


def _downloads_using_disk() -> bool:
    """True while a queue job is writing audio (yt-dlp / ffmpeg)."""

    return any(
        str(job.get('status') or '') in {'queued', 'downloading'}
        for job in api.state.download_jobs.values()
    )


def _warm_library_listing() -> None:
    """Build ``GET /tracks`` in the background so the first UI load is warm."""

    began = time.monotonic()
    try:
        ctx = api.library_context()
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
    library_db = db_runtime.db_target('library', DATABASE_DIR)
    api.state.track_index = TrackIndex(library_db)
    api.state.navidrome_index = NavidromeIndex(library_db)
    api.state.metadata_cache = LibraryMetadataCache(library_db)
    bind_listing_store(library_db)
    set_listing_refresh_gate(_downloads_using_disk)
    api.state.playlist_catalog = PlaylistCatalog(library_db)
    api.state.manual_playlist_owners = ManualPlaylistOwners(library_db)
    api.state.playlist_shares = PlaylistShares(library_db)
    # Playlist and album links saved to stream (downtify/saved_links.py).
    api.state.saved_links = SavedLinks(library_db)
    # Each account's plays, for its Stats page (downtify/play_history.py).
    api.state.play_history = PlayHistory(library_db)
    api.state.playlist_hidden = PlaylistHiddenSongs(library_db)
    api.state.file_providers = FileProviders(library_db)
    api.state.download_log = DownloadLog(library_db)
    api.state.slskd_misses = SlskdMisses(library_db)
    api.state.usage_snapshots = UsageSnapshots(library_db)
    api.state.external_playlist_imports = ExternalPlaylistImports(library_db)
    api.state.loudness_analyzer = LoudnessAnalyzer(
        library_db, api.library_context
    )
    api.state.playlist_batch_store = PlaylistBatchStore(library_db)
    api.state.pending_downloads = PendingDownloads(library_db)
    # Restore the gate before monitors or upgrade recovery can start work.
    if api.state.pending_downloads.paused():
        queue_pause.pause()
    else:
        queue_pause.resume()
    # Before any watch check: how long failing songs still wait, and
    # whether an update starts those waits over (downtify/retry_backoff.py).
    api.load_retry_waits()
    api.state.playlist_spotify_cache = PlaylistSpotifyCache(library_db)
    api.state.lyrics_cache = LyricsLookupCache(library_db)
    api.state.likes = LikedTracks(library_db)
    api.state.track_owners = TrackOwners(library_db)
    # Each song's music video (downtify/music_video.py, issue #680).
    api.state.music_videos = MusicVideos(library_db)
    # Per-user storage quotas (downtify/storage_quota.py).
    api.state.storage_quotas = StorageQuotas(library_db)
    api.state.library_visibility = LibraryVisibility(library_db)
    api.state.traffic = TrafficCounters(library_db)
    # Albums an admin marked (or unmarked) as Various Artists by hand.
    api.state.compilation_marks = CompilationMarks(library_db)
    # Files whose audio an admin replaced by hand: downloads leave them be.
    api.state.hand_replaced = HandReplacedFiles(library_db)
    # Each file's upload, and uploads rejected per song (issue #582).
    api.state.download_sources = DownloadSources(library_db)
    api.state.podcasts = PodcastStore(library_db)
    # The music trash (downtify/library_trash.py), when the operator
    # turned it on. A configuration that doesn't load stops the server:
    # carrying on would quietly bring permanent deletion back.
    try:
        api.state.library_trash = trash_from_env(DOWNLOAD_DIR, library_db)
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error(
            'Music trash configuration unusable ({}): fix '
            'DOWNTIFY_TRASH_CONFIG or unset it',
            error,
        )
        raise
    if api.state.library_trash is not None:
        logger.info(
            'Music trash on ({} worker): {}',
            api.state.library_trash.worker,
            ', '.join(sorted(api.state.library_trash.roots)),
        )
    if api.state.downloader is not None:
        api.state.downloader.trash_store = api.state.library_trash
        api.state.downloader.hand_replaced = api.state.hand_replaced
        api.state.downloader.download_sources = api.state.download_sources
    # The mobile API (downtify/mobile_routes.py).
    api.state.library_sync = LibrarySync(library_db)
    api.state.transcoder = transcoder_from_env(DATABASE_DIR)
    api.state.stream_cache = stream_cache_from_env(DATABASE_DIR)
    api.state.cover_thumbs = CoverThumbs(DATABASE_DIR / 'cover_thumbs')
    api.state.discover = DiscoverStore(library_db)
    api.state.cover_cache = CoverArtCache(DATABASE_DIR / 'cover_cache')
    api.state.audio_replacements = AudioReplacementStore(library_db)

    def publish_replacements() -> None:
        api.state.library_visibility.invalidate()
        api.invalidate_library_paths_cache(drop_entries=True)
        ctx = api.library_context()
        api.state.library_sync.refresh(list_library_entries(ctx))

    replacement = DeemixLibraryUpgrade(
        api.state.audio_replacements,
        api.library_context,
        lambda: api.state.settings,
        lambda: {
            str(p['track'].get('file') or '')
            for p in api.state.now_playing.active()
        },
        publish_replacements,
        rekey_owners=api.rekey_file_owners,
        lyrics_cache=api.state.lyrics_cache,
    )
    api.state.upgrade_runner = LibraryUpgradeRunner(
        LibraryUpgradeDB(library_db),
        UpgradeDeps(
            context=api.library_context,
            settings=lambda: api.state.settings,
            version=api.state.version,
            spotify_id_for=_spotify_id_for_library_file,
            lyrics_cache=api.state.lyrics_cache,
            publish=api.broadcast_upgrade_progress,
            rekey_owners=api.rekey_file_owners,
            audio_replacement=replacement,
            hand_replaced=api.state.hand_replaced,
            download_sources=api.state.download_sources,
            acoustid_key=acoustid_routes.current_key,
            loudness_info=api.state.loudness_analyzer.info,
        ),
    )
    api.state.external_sync = ExternalSyncJob(
        DATABASE_DIR / 'external_sync.json'
    )
    _since(timings, 'opening the library stores', stores_began)
    ctx = api.library_context()
    # The library is unreachable until these two finish. They go through
    # every watch's download history on every start but write only what
    # changed, so a normal start is quick. They stay before the library
    # opens: watches and the restored queue must see old songs indexed,
    # or they would download them again.
    backfill_started = time.monotonic()
    try:
        imported = api.state.track_index.backfill_from_monitor_db(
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
        linked = api.state.playlist_catalog.backfill_from_monitor_db(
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
            api.state.playlist_batch_store,
            api.collect_playlist_batch_sync_rows(),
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

    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    existing = any(
        (DATABASE_DIR / name).exists()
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
        db_runtime.db_target('auth', DATABASE_DIR),
        DATABASE_DIR / '.auth_secret',
        existing_install=existing,
        auth_disabled=disabled,
    )


def build_app() -> FastAPI:
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    _warn_if_migrated_to_sqlite()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # The page answers once every step up to ``yield`` is done.
        timings = StartupTimings()
        loop = asyncio.get_running_loop()
        start_catalog_worker()
        api.state.loop = loop
        api.state.download_semaphore = asyncio.Semaphore(
            api._clamp_parallel_downloads(
                api.state.settings.get('max_parallel_downloads', 3)
            )
        )
        db_path = db_runtime.db_target('monitor', DATABASE_DIR)
        with timings.step('opening the watch database'):
            api.state.monitor_db = PlaylistMonitorDB(db_path)
        api.state.downloader.download_policy = (
            api.state.monitor_db.download_policy
        )
        api.state.downloader.download_policy_limit = lambda: (
            api.state.settings.get('download_retry_budget_minutes', 0)
        )
        _open_library_stores(db_path, timings)
        if api.state.library_trash is not None:
            api.spawn_task(
                trash_routes.watch_trash(), name='library-trash-events'
            )
        # First start with per-user libraries: every file on disk
        # becomes the migration user's (plus their likes, playlists,
        # batches, shows, watches and history). Later arrivals record
        # their real downloader.
        try:
            with timings.step('ownership check'):
                await asyncio.to_thread(api.migrate_first_run_ownership)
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
        api.spawn_task(
            playlist_spotify_cache_loop(
                api.state.playlist_spotify_cache,
                api.known_spotify_playlist_ids,
                settings=api.state.settings,
            ),
            name='playlist-spotify-cache',
        )
        # The Spotify companion's store, before the monitor starts: with
        # it on, personal Spotify mixes are read by the companion, never
        # signed out (downtify/spotify_companion.py).
        with timings.step('Spotify companion'):
            spotify_companion_routes.store()
        api.spawn_task(spotify_companion_routes.run(), name='companion-loop')
        # Watch downloads share the "Parallel downloads" limit.
        share_download_slots(lambda: api.state.download_semaphore)
        api.spawn_task(
            monitor_loop(
                db=api.state.monitor_db,
                get_downloader=lambda: api.state.downloader,
                broadcast=api.state.connections.broadcast,
                loop=loop,
                settings=api.state.settings,
                get_library=api.library_stores,
                get_podcasts=lambda: api.state.podcasts,
            ),
            name='monitor-loop',
        )
        # Keeps the YouTube cookies.txt signed in: rotates the session
        # cookies like the browser tab they came from would and saves the
        # new values (downtify/cookie_refresh.py).
        if api.state.cookies_store is not None:
            api.spawn_task(
                cookie_refresh_loop(api.state.cookies_store),
                name='cookie-refresh-loop',
            )
        # Served bytes are counted in memory (an event-loop write per
        # response stalled every request); this saves them.
        api.spawn_task(
            traffic_flush_loop(lambda: api.state.traffic),
            name='traffic-flush',
        )
        # Separate hourly sweep that forgets a downloaded-track record once
        # its file is gone from the registered library folders — see
        # downtify/monitor.py:reconcile_loop for why this is a distinct,
        # slower cadence from the per-watch monitor_loop above.
        api.spawn_task(
            reconcile_loop(
                db=api.state.monitor_db,
                get_downloader=lambda: api.state.downloader,
                settings=api.state.settings,
            ),
            name='reconcile-loop',
        )
        # Hourly check against GitHub Releases (see
        # downtify/update_check.py) so the footer can tell the user a
        # newer Downtify is out. GET /api/check_update only ever reads
        # this loop's cached result — the request to GitHub never blocks
        # a page load.
        api.state.update_checker = UpdateChecker()
        api.spawn_task(
            update_check_loop(api.state.update_checker),
            name='update-check-loop',
        )
        # Settings > Sources > YouTube: yt-dlp updates itself when that
        # is on, and YouTube downloads that keep failing are reported
        # (downtify/ytdlp_update.py, downtify/ytdlp_health.py).
        api.state.ytdlp_updater = _ytdlp_updater()
        api.spawn_task(
            ytdlp_update_loop(api.state.ytdlp_updater),
            name='ytdlp-update-loop',
        )
        # The library's size once an hour, for the growth on the library
        # usage page (downtify/library_usage.py).
        api.spawn_task(api.usage_snapshot_loop(), name='usage-snapshot-loop')
        # Pause downloads before the disk is full (downtify/disk_guard.py).
        api.spawn_task(api.disk_guard_loop(), name='disk-guard-loop')
        # Automatic backups (Settings > Server > Backups).
        api.spawn_task(backup_routes.schedule_loop(), name='backup-schedule')
        # Settings > Notifications: off until turned on; reads the job
        # records above and sends what changed (downtify/notifications.py).
        api.spawn_task(notification_routes.run(), name='notifications-loop')
        # Hand-over downloads for Aurral never outlive a restart
        # (downtify/aurral.py).
        aurral_routes.reset()
        # The repeat schedule of the Navidrome star ratings. Its name must
        # not start with "navidrome-ratings": that prefix is the
        # library-only lease a running job holds.
        api.spawn_task(
            navidrome_ratings_routes.schedule_loop(),
            name='ratings-schedule-loop',
        )
        # "Found on this network" in the apps (downtify/discovery.py).
        if discovery_enabled() and api.state.identity is not None:
            announcer = Announcer(
                api.state.identity,
                version=__version__,
                port=_LISTEN['port'],
                host=_LISTEN['host'],
            )
            with timings.step('network discovery'):
                if await announcer.start():
                    api.state.discovery = announcer
        # The liked songs playlist is a file; if it was deleted (or the
        # library moved) while Downtify was off, write it again.
        try:
            with timings.step('liked songs playlist'):
                api._sync_liked_playlist()
        except Exception:
            logger.exception('Liked songs playlist: could not sync')
        # A library upgrade can run for hours, so a restart in the
        # middle of one picks the queue back up where it stopped.
        if api.state.upgrade_runner is not None and not api.state.settings.get(
            'library_only'
        ):
            try:
                with timings.step('library upgrade resume'):
                    api.state.upgrade_runner.resume_after_restart()
            except Exception:
                logger.exception('Library upgrade: could not resume')
        # The download queue (and its pause switch) outlives a restart
        # or an update: unfinished jobs are queued again.
        try:
            with timings.step('download queue restore'):
                await api.restore_download_queue()
        except Exception:
            logger.exception('Download queue: could not restore')
        timings.log_ready()

        yield

        if api.state.discovery is not None:
            await api.state.discovery.stop()
            api.state.discovery = None
        await api.shutdown_resources()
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
        TrafficMiddleware, get_counters=lambda: api.state.traffic
    )
    # Sign-in and paired apps (downtify/auth.py). Added before CORS so
    # CORS stays outermost and answers preflights without credentials.
    api.state.identity = ServerIdentity(DATABASE_DIR)
    # Where this server listens (downtify/server_port.py), for Settings.
    api.state.listen = _LISTEN
    api.state.auth = open_auth_store()
    oidc_config = OIDCConfig.from_env()
    api.state.local_login_enabled = local_login_enabled_from_env()
    if (
        not api.state.auth.auth_disabled
        and not api.state.local_login_enabled
        and oidc_config is None
    ):
        raise ValueError(
            'DOWNTIFY_DISABLE_LOCAL_LOGIN requires OIDC to be configured'
        )
    api.state.oidc = OIDCProvider(oidc_config) if oidc_config else None
    api.state.activity = ActivityLog(
        db_runtime.db_target('activity', DATABASE_DIR)
    )
    app.add_middleware(
        AuthMiddleware,
        get_store=lambda: api.state.auth,
        get_tickets=lambda: api.state.ws_tickets,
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

    settings_path = DATABASE_DIR / 'settings.json'
    api.state.settings_path = settings_path
    api.state.settings = api._load_settings(settings_path)

    # Lives alongside settings.json in the /data volume so an uploaded
    # cookies.txt survives container updates.
    # Watches whose playlist or artist keeps failing to read
    # (downtify/watch_reads.py), kept across restarts.
    watch_reads.configure(DATABASE_DIR / watch_reads.FILE_NAME)
    # Spotify query codes learnt from its player after it changed them
    # (downtify/spotify_hashes.py), kept across restarts.
    spotify_hashes.configure(DATABASE_DIR / spotify_hashes.FILE_NAME)

    cookies_store = CookiesStore(DATABASE_DIR / 'cookies.txt')
    api.state.cookies_store = cookies_store
    # yt-dlp's "cookies are no longer valid" / bot-check warnings land in
    # this store's health, shown on the settings page.
    bind_cookie_store(cookies_store)

    api.state.version = __version__
    api.state.downloader = Downloader(
        DOWNLOAD_DIR,
        cookies_store=cookies_store,
        audio_format=api.state.settings['format'],
        audio_bitrate=api.state.settings.get('bitrate', '320'),
        output_template=api.state.settings['output'].replace(
            '.{output-ext}', ''
        ),
        lyrics_providers=api._effective_lyrics_providers(api.state.settings),
        lyrics_cache=api.state.lyrics_cache,
        organize_by_artist=bool(
            api.state.settings.get('organize_by_artist', False)
        ),
        organize_by_album=bool(
            api.state.settings.get('organize_by_album', False)
        ),
        match_folder_case=bool(
            api.state.settings.get('match_folder_case', True)
        ),
        download_cover_art=bool(
            api.state.settings.get('download_cover_art', True)
        ),
        cover_min_resolution=api._clamp_cover_min_resolution(
            api.state.settings.get('cover_min_resolution', 0)
        ),
        cover_largest=api.state.settings.get('cover_largest') is True,
        write_isrc=bool(api.state.settings.get('write_isrc', True)),
        write_replaygain=api.state.settings.get('write_replaygain') is True,
        verify_downloaded_audio=bool(
            api.state.settings.get('verify_downloaded_audio', True)
        ),
        overwrite_existing_files=bool(
            api.state.settings.get('overwrite_existing_files', True)
        ),
        overwrite_keep_better=api.state.settings.get('overwrite_keep_better')
        is True,
        audio_providers=api._effective_audio_providers(api.state.settings),
        slskd_settings=api._effective_slskd_settings(api.state.settings),
        deemix_settings=api._effective_deemix_settings(api.state.settings),
        max_track_duration_seconds=api._max_track_duration_seconds(),
    )
    _use_ytdlp_folder(api.state.downloader)
    api.normalize_lyrics_location(api.state.settings)
    api.bind_lrc_resolver()
    # A finished download (from the UI or a monitor sweep alike) records
    # which provider fetched it and seeds its artist's profile; every
    # download, finished or not, is logged for the library usage page.
    api.state.downloader.on_downloaded = api.after_download
    api.state.downloader.on_outcome = api.record_download_outcome
    # A download gets the tags an admin set for its album by hand.
    api.state.downloader.album_override = api.album_override_for
    api.state.downloader.lyrics_synced_only = bool(
        api.state.settings.get('lyrics_synced_only')
    )
    api.providers.set_cover_minimum(
        api._clamp_cover_min_resolution(
            api.state.settings.get('cover_min_resolution', 0)
        )
    )
    api.providers.set_cover_resolution(
        api._clamp_cover_resolution(
            api.state.settings.get(
                'cover_resolution', api.providers.DEFAULT_COVER_RESOLUTION
            )
        )
    )
    app.include_router(api.router)
    app.include_router(auth_routes.router)
    app.include_router(account_routes.router)
    app.include_router(storage_quota_routes.router)
    app.include_router(stats_routes.router)
    app.include_router(mobile_routes.router)
    app.include_router(trash_routes.router)
    app.include_router(doctor_routes.router)
    app.include_router(doctor_ai_routes.router)
    app.include_router(doctor_ai_routes.mcp_router)
    app.include_router(low_bitrate_routes.router)
    app.include_router(navidrome_ratings_routes.router)
    app.include_router(acoustid_routes.router)
    app.include_router(download_policy_routes.router)
    app.include_router(wanted_routes.router)
    app.include_router(backup_routes.router)
    app.include_router(notification_routes.router)
    app.include_router(spotify_companion_routes.router)
    app.include_router(aurral_routes.router)
    app.include_router(ytdlp_routes.router)

    @app.get('/list')
    def list_downloads(request: Request, refresh: bool = False) -> list[str]:
        """Every playable library file: the downloads folder (recursively,
        so per-playlist folders show up), slskd downloads left in place
        (``slskd/...``), extra folders from Settings (``ext/<id>/...``)
        and files known to the track index.

        The directory scan is cached briefly; ``?refresh=true`` forces a
        rescan. A user sees every file but those an admin hid from users.
        """
        if refresh:
            api.invalidate_library_paths_cache(drop_entries=True)
        return api.filter_paths_for_request(
            list_library_paths(api.library_context()), request
        )

    @app.get('/playlists')
    def list_playlists(request: Request) -> list[dict]:
        """List downloaded playlists - see
        ``downtify.playlist_listing.list_library_playlists``.

        A user sees their own playlists (and their own liked songs as
        the liked one) only; the tracks inside leave out hidden songs.
        """
        return api.playlists_for_request(request)

    @app.get('/tracks')
    def list_tracks(request: Request) -> list[dict]:
        """List library tracks with metadata read from embedded tags.

        Powers the player's and Library's "only this artist" / "only
        this album" filters — ``/list`` only has filenames, and album in
        particular isn't reliably derivable from the filename or folder
        layout unless *Organize by artist/album* is on.

        ``?playlist=``, ``?artist=``, ``?album=`` and ``?q=`` return a
        subset so pages that show one list do not download the whole
        library - ``?artist=`` is every track that artist is credited on
        (a guest too) or, for an album's page, every track of that album
        artist's albums ("Various Artists" included). ``?limit=`` caps
        that subset (search picker). The filters come from the query
        string (one handler argument) so a user never sees a row an admin
        hid from users.

        Each row has ``file``, ``artist`` (the tag's text), ``artists``
        (every credited artist, one per entry - see
        ``library_metadata.read_audio_metadata``) and ``album``, plus
        ``title``,
        ``has_cover`` and, when the file belongs to a downloaded
        playlist, ``playlists``. Tags are cached in /data per file and
        re-read only when the file's modification time or size changes.
        The assembled listing is reused until audio files are added or
        removed, and is snapshotted so a restart does not walk every
        file again.
        """
        query = request.query_params
        playlist = str(query.get('playlist') or '')
        artist = str(query.get('artist') or '')
        album = str(query.get('album') or '')
        q = str(query.get('q') or '')
        try:
            limit = int(query.get('limit') or 0)
        except (TypeError, ValueError):
            limit = 0
        limit = max(0, min(limit, TRACK_QUERY_LIMIT_MAX))
        ctx = api.library_context()
        name = str(playlist or '').strip()
        if name:
            # A playlist nobody may open reads as unknown (no oracle
            # for other users' collections).
            match = api.playlist_entry_for_request(name, request)
            files = list(match.get('files') or []) if match else []
            tracks = api.visible_entries(
                list_entries_for_playlist(ctx, files), request
            )
        else:
            tracks = api.entries_for_request(request)
            tracks.sort(key=lambda t: t['file'])
        if artist or album or q or limit:
            tracks = filter_library_entries(
                tracks, artist=artist, album=album, q=q, limit=limit
            )
        return tracks

    @app.get('/media/{file_path:path}')
    def serve_media(file_path: str) -> FileResponse:
        """Serve a library file by its library path.

        Covers what the ``/downloads`` static mount can't: slskd downloads
        left in place under the slskd folder (``slskd/...``) and extra
        library folders (``ext/<id>/...``).
        """
        full = _read_library_file(file_path)
        if full is None:
            raise HTTPException(status_code=404, detail='File not found')
        return FileResponse(
            full,
            media_type=mimetypes.guess_type(str(full))[0]
            or 'application/octet-stream',
        )

    @app.post('/api/library/archive')
    async def prepare_library_archive(
        request: Request,
        files: list[str] = Body(..., embed=True),
    ) -> dict:
        """Prepare a ZIP of several library tracks for download.

        Powers the Library page's "Download selected": saving a
        multi-track selection to the machine in front of the user used
        to be one click per track. Returns a single-use ticket the
        browser then navigates to - the file list is too long for a URL,
        and a fetch would have to hold the whole archive in memory. A
        user cannot pack what an admin hid from users.
        """

        if not files:
            raise HTTPException(status_code=400, detail='No files selected')
        if len(files) > MAX_ARCHIVE_FILES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f'Cannot archive more than {MAX_ARCHIVE_FILES} files '
                    'in one request'
                ),
            )
        if not api.request_is_admin(request):
            allowed = api.allowed_entry_keys(request)
            if allowed is not None:
                files = [
                    name
                    for name in files
                    if api.stored_content_key(
                        str(name or '').strip().replace('\\', '/')
                    )
                    in allowed
                ]
                if not files:
                    raise HTTPException(
                        status_code=404, detail='No files found'
                    )

        ctx = api.library_context()

        def _resolve() -> list[tuple[str, Path]]:
            entries: list[tuple[str, Path]] = []
            seen: set[str] = set()
            for raw in files:
                name = str(raw or '').strip().replace('\\', '/')
                if not name or name in seen:
                    continue
                seen.add(name)
                # Resolved and confined to the library roots, which
                # prevents path traversal.
                full = resolve_library_file(name, ctx)
                if full is not None:
                    entries.append((name, full))
            return entries

        entries = await asyncio.to_thread(_resolve)
        if not entries:
            raise HTTPException(status_code=404, detail='No files found')
        token = _ARCHIVE_TICKETS.create(entries)
        logger.info(
            'Library archive: prepared {} of {} requested file(s)',
            len(entries),
            len(files),
        )
        return {
            'token': token,
            'count': len(entries),
            'filename': archive_filename(),
        }

    @app.get('/api/library/archive/{token}')
    def download_library_archive(token: str) -> StreamingResponse:
        """Stream a prepared selection as one ZIP (single use)."""

        entries = _ARCHIVE_TICKETS.pop(token)
        if entries is None:
            raise HTTPException(
                status_code=404, detail='Archive expired or already downloaded'
            )
        name = archive_filename()
        return StreamingResponse(
            stream_library_zip(entries),
            media_type='application/zip',
            headers={
                'Content-Disposition': f'attachment; filename="{name}"',
                # Built on the fly: no length up front, never cached.
                'Cache-Control': 'no-store',
            },
        )

    @app.delete('/delete')
    async def delete_download(file: str, request: Request) -> dict:
        """Delete one track: off disk (an admin, or the last owner), or
        out of one's own library when others still have it."""

        if api.state.library_trash is not None:
            raise HTTPException(
                409, detail={'code': 'trash_confirmation_required'}
            )
        ctx = api.library_context()
        principal = api.principal_of(request)
        user_id = int(getattr(principal, 'user_id', 0) or 0)
        action, key = await asyncio.to_thread(
            api.ownership_action, file, request
        )
        if action == 'foreign':
            result = {'deleted': False, 'error': api.NOT_YOURS_ERROR}
        elif action == 'release':
            result = await asyncio.to_thread(
                api.release_file_ownership, file, key, user_id
            )
        else:
            result = await asyncio.to_thread(
                _delete_track_file,
                file,
                DOWNLOAD_DIR.resolve(),
                ctx.slskd_dir,
                ctx.extra_dirs,
            )
            if result.get('deleted') and key:
                await asyncio.to_thread(api.drop_file_owners, key)
        await api.log_activity(request, 'delete', file)
        return await api.after_library_delete({file: result}, result, user_id)

    @app.delete('/delete/batch')
    async def delete_downloads_batch(
        request: Request,
        files: list[str] = Body(..., embed=True),
    ) -> dict:
        """Delete several tracks in one request.

        Powers the Library page's multi-select — selecting every track
        matching the active playlist/artist/album filter (including
        ones on other pages) and deleting them all is impractical one
        file at a time. Each file is deleted independently: one bad
        path or a file that's already gone doesn't stop the rest. Files
        others still own are only released, and reported as such.
        """
        if api.state.library_trash is not None:
            raise HTTPException(
                409, detail={'code': 'trash_confirmation_required'}
            )
        # Dedupe (order-preserving) so a client sending the same path
        # twice can't have the second attempt report a spurious
        # "File not found" for a file the first attempt already removed.
        ordered = list(dict.fromkeys(files))
        if len(ordered) > MAX_BATCH_DELETE:
            raise HTTPException(
                status_code=413,
                detail=(
                    'Cannot delete more than '
                    f'{MAX_BATCH_DELETE} files in one request'
                ),
            )
        try:
            ctx = api.library_context()
            principal = api.principal_of(request)
            user_id = int(getattr(principal, 'user_id', 0) or 0)
            results: dict[str, dict] = {}
            for name in ordered:
                action, key = await asyncio.to_thread(
                    api.ownership_action, name, request
                )
                if action == 'foreign':
                    results[name] = {
                        'deleted': False,
                        'error': api.NOT_YOURS_ERROR,
                    }
                elif action == 'release':
                    results[name] = await asyncio.to_thread(
                        api.release_file_ownership, name, key, user_id
                    )
                else:
                    results[name] = await asyncio.to_thread(
                        _delete_track_file,
                        name,
                        DOWNLOAD_DIR.resolve(),
                        ctx.slskd_dir,
                        ctx.extra_dirs,
                    )
                    if results[name].get('deleted') and key:
                        await asyncio.to_thread(api.drop_file_owners, key)
            deleted = sum(1 for r in results.values() if r.get('deleted'))
            released = sum(1 for r in results.values() if r.get('released'))
            result = {
                'deleted_count': deleted,
                'released_count': released,
                'failed_count': len(results) - deleted - released,
                'results': results,
            }
        except ValueError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        await api.log_activity(
            request,
            'delete',
            files[0] if len(files) == 1 else f'{len(files)} files',
            {'files': files[:50]},
        )
        return await api.after_library_delete(results, result, user_id)

    @app.get('/lyrics')
    def get_lyrics(file: str) -> dict:
        """Lyrics saved with a library track, for the player.

        ``{"synced": "<LRC text>", "plain": "<text>"}`` - the ``.lrc``
        sidecar and the lyrics embedded in the file's tags; either may be
        empty.
        """
        full = _read_library_file(file)
        if full is None:
            raise HTTPException(status_code=404, detail='File not found')
        return read_track_lyrics(full)

    @app.get('/cover')
    def get_cover(file: str, size: str = ''):
        """A library track's cover. ``size=150|300|600`` (longest side,
        px) serves a scaled copy cached under ``<data>/cover_thumbs``, for
        lists and grids that show it small; without it, the full image."""
        # Resolved and confined to the downloads or slskd folder, which
        # prevents path traversal.
        full = _read_library_file(file)
        if full is None:
            raise HTTPException(status_code=404, detail='File not found')

        thumbs = api.state.cover_thumbs
        wanted = normalize_cover_size(size) if size else 0
        # A cover only known to the cover cache (read-only extra folders)
        # has nothing to scale: it falls through to the full image below.
        found = thumbs.get(full, wanted) if wanted and thumbs else None
        if found is not None:
            thumb, thumb_mime, etag = found
            return Response(
                content=thumb,
                media_type=thumb_mime,
                headers={
                    'Cache-Control': 'public, max-age=86400',
                    'ETag': etag,
                },
            )

        data: bytes | None = None
        mime: str | None = None
        cache = api.state.cover_cache
        if cache is not None:
            hit = cache.lookup(file, full)
            if hit is not None:
                data, mime = hit
        if data is None:
            data, mime = _extract_cover(full)
            if data is None:
                raise HTTPException(
                    status_code=404, detail='No embedded cover'
                )
            if api.state.settings.get('cache_cover_art') and cache is not None:
                cache.store(file, full, data, mime or 'image/jpeg')
        return Response(
            content=data,
            media_type=mime or 'image/jpeg',
            headers={
                # Cache by mtime — clients fetch once per file revision.
                'Cache-Control': 'public, max-age=86400',
                'ETag': f'"{int(full.stat().st_mtime)}"',
            },
        )

    @app.get('/playlist-cover')
    def get_playlist_cover(file: str) -> FileResponse:
        """Serve a playlist's own cover art.

        Unlike ``/cover``, which reads a cover out of an audio file's
        tags, this serves the sidecar image saved next to a playlist's
        M3U — the path ``GET /playlists`` reports as ``cover``. Resolved
        and confined to the library folders, which prevents path
        traversal.
        """
        full = resolve_library_image(file, api.library_context())
        if full is None:
            raise HTTPException(status_code=404, detail='File not found')
        return FileResponse(
            full,
            media_type=mimetypes.guess_type(str(full))[0] or 'image/jpeg',
            headers={
                'Cache-Control': 'no-cache',
                'ETag': f'"{full.stat().st_mtime_ns}"',
            },
        )

    app.mount(
        '/downloads',
        LibraryAudioFiles(directory=str(DOWNLOAD_DIR)),
        name='downloads',
    )
    app.mount(
        '/',
        SPAStaticFiles(directory=WEB_GUI_LOCATION, html=True),
        name='static',
    )
    return app


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog='downtify')
    # The legacy entrypoint passed ``web`` as the subcommand plus a few
    # spotdl-only flags. We accept and ignore the unsupported ones so
    # existing Docker images keep starting cleanly.
    parser.add_argument('mode', nargs='?', default='web')
    parser.add_argument('--host', default=DEFAULT_HOST)
    # Unset: DOWNTIFY_PORT, then the port chosen in Settings, then 8000
    # (downtify/server_port.py).
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--log-level', default='info')
    parser.add_argument('--keep-alive', action='store_true')
    parser.add_argument('--keep-sessions', action='store_true')
    parser.add_argument('--web-use-output-dir', action='store_true')
    # db-migrate only: copy an SQLite install into PostgreSQL.
    parser.add_argument('--from-sqlite', default=str(DATABASE_DIR))
    parser.add_argument(
        '--to', default=os.getenv('DATABASE_URL') or '', metavar='URL'
    )
    parser.add_argument('--force', action='store_true')
    args, _ = parser.parse_known_args()
    return args


def _auth_reset() -> None:
    """``python main.py auth-reset``: the way back in after a forgotten
    password - the admin ``admin`` gets the password ``downtify`` again
    (and is created, as an admin, if it was deleted or renamed). Other
    users and paired apps are left alone."""

    store = open_auth_store()
    store.reset()
    logger.info(
        'Sign-in reset: sign in as "admin" with the password "downtify", '
        'then change it in Settings.'
    )


def _db_migrate(args: argparse.Namespace) -> int:
    """``python main.py db-migrate --from-sqlite DIR --to URL [--force]``:
    copy an SQLite install into the PostgreSQL database at URL. Returns the
    exit status: 0 when every table checks out, 1 otherwise."""

    url = (args.to or '').strip()
    if not url:
        logger.error(
            'db-migrate needs a PostgreSQL URL: pass --to or set DATABASE_URL.'
        )
        return 1
    data_dir = Path(args.from_sqlite)
    try:
        cfg = DbConfig.from_env({**os.environ, 'DATABASE_URL': url})
    except ValueError as exc:
        logger.error('db-migrate: {}', exc)
        return 1
    db = Database.for_group(cfg, 'library')
    try:
        report = migrate(data_dir, db, force=args.force)
    except MigrationError as exc:
        logger.error('db-migrate failed: {}', exc)
        return 1
    finally:
        db_runtime.shutdown()
        db.close()
    print(format_report(report))
    if not report.ok:
        logger.error('db-migrate: verification failed, see the report above')
        return 1
    logger.info(
        'db-migrate done. Set DATABASE_URL to use PostgreSQL; the SQLite '
        'files in {} are left as they were.',
        data_dir,
    )
    return 0


def _warn_if_migrated_to_sqlite() -> None:
    """Warn when the server runs on SQLite although the data was migrated
    to PostgreSQL: the SQLite files are then stale."""

    if (os.getenv('DATABASE_URL') or '').strip():
        return
    data_dir = Path(os.getenv('DATABASE_DIR') or '/data')
    if not (data_dir / MARKER_NAME).exists():
        return
    logger.warning(
        'This data was migrated to PostgreSQL ({} exists), but DATABASE_URL '
        'is not set, so the server is using the SQLite files in {}, which '
        'may be stale. To go back to the migrated data, set DATABASE_URL to '
        'the PostgreSQL URL.',
        MARKER_NAME,
        data_dir,
    )


def main() -> None:
    args = _parse_args()
    _setup_logging(args.log_level)
    if args.mode == 'auth-reset':
        _auth_reset()
        return None
    if args.mode == 'db-migrate':
        sys.exit(_db_migrate(args))

    configure_outbound_proxy()
    _fix_mime_types()
    port, source = resolve_port(args.port, ServerIdentity(DATABASE_DIR).port)
    _LISTEN.update(host=args.host, port=port, source=source)
    write_runtime_port(port)
    app = build_app()

    loop = (
        asyncio.new_event_loop()
        if sys.platform != 'win32'
        else asyncio.ProactorEventLoop()  # type: ignore[attr-defined]
    )
    config = Config(
        app=app,
        host=args.host,
        port=port,
        loop=loop,  # type: ignore[arg-type]
        # _setup_logging owns per-logger levels, including quiet access logs.
        log_level=None,
        log_config=None,
        workers=1,
        # Do not wait on the SPA's keep-alive HTTP / leftover WS.
        # A long wait is what kept answering requests after the first
        # Ctrl+C until a second press set force_exit.
        timeout_graceful_shutdown=1,
    )
    server = _Server(config)

    def stop_for_restart() -> None:
        # serve() returns after a graceful shutdown; __main__ then starts
        # the process again on the new port.
        server.should_exit = True

    set_restart_handler(stop_for_restart)

    logger.info(
        'Starting Downtify {} on http://{}:{}',
        __version__,
        args.host,
        port,
    )
    logger.info('Application log level (Loguru): {}', args.log_level.upper())
    loop.run_until_complete(server.serve())
    return loop


if __name__ == '__main__':
    exit_code = 0
    loop = None
    try:
        loop = main()
    except KeyboardInterrupt:
        # uvicorn.capture_signals re-raises the captured SIGINT after a
        # clean serve(); treat that as a normal exit, not a crash.
        logger.info('Interrupted — exiting')
    except Exception:
        logger.exception('Server exited with an error')
        exit_code = 1
    finally:
        # Force-exit (second Ctrl+C) can skip lifespan; still release the
        # download pool so interpreter exit does not hang on yt-dlp.
        # Idempotent when lifespan already ran shutdown_resources.
        try:
            if loop is not None:
                loop.run_until_complete(api.shutdown_resources())
        except Exception:
            logger.exception('Shutdown cleanup failed')
        api.release_thread_pools()
        db_runtime.shutdown()
        if exit_code == 0 and restart_wanted():
            # A new port from Settings: the same process starts over.
            logger.info('Restarting Downtify')
            os.execv(sys.executable, [sys.executable, *sys.argv])
        # Skip threading._python_exit joins on in-flight yt-dlp / iTunes
        # / cover-fetch workers. Without this the process stays alive
        # (and can look like it is still serving) until a second Ctrl+C.
        # Do not loop.close() first — that waits on the same pools.
        os._exit(exit_code)
