"""The running server's state: one :class:`AppState` (settings, stores, the downloader and the WebSocket connections), background tasks and shutdown.

Everything here is created once by :func:`downtify.web.app.build_app`; routers and services read it through ``state``.
"""

from __future__ import annotations

import asyncio
import concurrent.futures.thread as cf_thread
import contextlib
import json
import threading
from pathlib import Path
from typing import (
    Any,
    Collection,
    Optional,
)

from fastapi import (
    HTTPException,
    WebSocket,
)
from loguru import logger

from downtify.auth.activity import ActivityLog, NowPlaying
from downtify.auth.core import (
    AuthStore,
    PairingStore,
    RateLimiter,
    TicketStore,
)
from downtify.auth.storage_quota import (
    StorageQuotas,
)
from downtify.auth.traffic import TrafficCounters
from downtify.core.server_identity import ServerIdentity
from downtify.core.update_check import UpdateChecker
from downtify.discovery.discover import (
    DiscoverStore,
)
from downtify.downloads import music_video
from downtify.downloads.downloader import (
    DOWNLOAD_EXECUTOR,
    Downloader,
)
from downtify.downloads.file_providers import FileProviders
from downtify.downloads.log import (
    DownloadLog,
)
from downtify.downloads.queue import (
    PendingDownloads,
)
from downtify.integrations.listenbrainz import ListenBrainz
from downtify.integrations.navidrome_index import NavidromeIndex
from downtify.library import catalog_worker, library_only
from downtify.library.album_editions import AlbumEditions
from downtify.library.catalog import (
    LibraryContext,
    library_context_from_state,
)
from downtify.library.external import extra_dirs_from_settings
from downtify.library.external_sync import (
    ExternalSyncJob,
)
from downtify.library.metadata_cache import LibraryMetadataCache
from downtify.library.paths import slskd_dir_from_downloader
from downtify.library.sync import LibrarySync
from downtify.library.track_index import (
    TrackIndex,
)
from downtify.library.track_owners import TrackOwners
from downtify.library.usage import (
    UsageSnapshots,
)
from downtify.library.user_folders import UserFolders
from downtify.library.video_posters import VideoPosters
from downtify.library.visibility import LibraryVisibility
from downtify.monitor.core import (
    PlaylistMonitorDB,
)
from downtify.player.play_history import PlayHistory
from downtify.player.podcasts import (
    PodcastStore,
)
from downtify.player.stream import StreamCache
from downtify.player.sync import SyncGroups
from downtify.player.transcode import Transcoder
from downtify.playlists.batches import (
    PlaylistBatchStore,
)
from downtify.playlists.catalog import ManualPlaylistOwners, PlaylistCatalog
from downtify.playlists.external import (
    ExternalPlaylistImports,
)
from downtify.playlists.hidden import (
    PlaylistHiddenSongs,
)
from downtify.playlists.likes import (
    LikedTracks,
)
from downtify.playlists.saved_links import (
    SavedLinks,
)
from downtify.playlists.shares import (
    PlaylistShares,
)
from downtify.playlists.spotify_cache import (
    PlaylistSpotifyCache,
)
from downtify.services import settings as app_settings
from downtify.sources.slskd_misses import SlskdMisses
from downtify.sources.ytdlp.cookies import (
    CookiesStore,
)
from downtify.subsonic.credentials import SubsonicCredentials
from downtify.subsonic.store import SubsonicStore
from downtify.tagging import compilation, lyrics
from downtify.tagging.cover_cache import CoverArtCache
from downtify.tagging.cover_thumbs import CoverThumbs
from downtify.tagging.loudness import LoudnessAnalyzer
from downtify.tagging.lyrics_cache import LyricsLookupCache
from downtify.upgrade import runner as library_upgrade
from downtify.upgrade.youtube_store import YoutubeUpgradeStore


class ConnectionManager:
    """Tracks the active WebSocket clients keyed by ``client_id``."""

    def __init__(self) -> None:
        self._clients: dict[str, WebSocket] = {}
        # client_id -> the paired device it belongs to, if any, so a
        # revoked device's socket can be closed at once.
        self._devices: dict[str, str] = {}
        # client_id -> the signed-in user, so a user signed out
        # everywhere (or deleted) is disconnected too.
        self._users: dict[str, int] = {}
        # client_id -> the name the activity log would give it.
        self._labels: dict[str, str] = {}
        # client_id -> the name its user chose (web players only).
        self._names: dict[str, str] = {}
        # Sockets that see every download job event (admins).
        self._admins: set[str] = set()

    async def connect(
        self,
        client_id: str,
        ws: WebSocket,
        device_id: str = '',
        user_id: int = 0,
        is_admin: bool = False,
        label: str = '',
    ) -> None:
        await ws.accept()
        self._clients[client_id] = ws
        self._labels[client_id] = label
        if device_id:
            self._devices[client_id] = device_id
        else:
            self._devices.pop(client_id, None)
        if user_id:
            self._users[client_id] = user_id
        else:
            self._users.pop(client_id, None)
        if is_admin:
            self._admins.add(client_id)
        else:
            self._admins.discard(client_id)

    def device_of(self, client_id: str) -> str:
        """The paired device a socket belongs to (``''``: a browser)."""

        return self._devices.get(client_id, '')

    def label_of(self, client_id: str) -> str:
        """The device name: the one its user chose, else the one given
        when the socket connected."""

        return self._names.get(client_id) or self._labels.get(client_id, '')

    def set_name(self, client_id: str, name: str) -> None:
        """The name the user gave a web player (``''``: none)."""

        if client_id not in self._clients:
            return
        if name:
            self._names[client_id] = name
        else:
            self._names.pop(client_id, None)

    def disconnect(
        self, client_id: str, ws: Optional[WebSocket] = None
    ) -> bool:
        """Forget a client. With *ws*, only if that socket is still the
        client's: a reloaded page is back under the same id, sometimes
        before its old socket is seen to close. Whether it was forgotten."""

        current = self._clients.get(client_id)
        if ws is not None and current is not None and current is not ws:
            return False
        self._clients.pop(client_id, None)
        self._labels.pop(client_id, None)
        self._names.pop(client_id, None)
        self._devices.pop(client_id, None)
        self._users.pop(client_id, None)
        self._admins.discard(client_id)
        return True

    async def send_user(self, user_id: int, message: dict[str, Any]) -> None:
        """Send *message* to every socket of *user_id*."""

        for cid in [c for c, uid in self._users.items() if uid == user_id]:
            await self.send(cid, message)

    async def close_user(self, user_id: int) -> None:
        """Close every socket of *user_id*, browsers and apps (``4401``)."""

        doomed = [cid for cid, uid in self._users.items() if uid == user_id]
        sockets = [self._clients.pop(cid, None) for cid in doomed]
        for cid in doomed:
            self._users.pop(cid, None)
            self._devices.pop(cid, None)
        await asyncio.gather(
            *(ws.close(code=4401) for ws in sockets if ws is not None),
            return_exceptions=True,
        )

    async def close_device(self, device_id: str = '') -> None:
        """Close the sockets of *device_id* - every paired device's when
        it's empty (``4401``: signed out)."""

        doomed = [
            cid
            for cid, dev in self._devices.items()
            if dev and (not device_id or dev == device_id)
        ]
        sockets = [self._clients.pop(cid, None) for cid in doomed]
        for cid in doomed:
            self._devices.pop(cid, None)
        await asyncio.gather(
            *(ws.close(code=4401) for ws in sockets if ws is not None),
            return_exceptions=True,
        )

    async def send(self, client_id: str, message: dict[str, Any]) -> None:
        ws = self._clients.get(client_id)
        if ws is None:
            return
        try:
            await ws.send_text(json.dumps(message))
        except Exception:
            self._clients.pop(client_id, None)

    async def broadcast_job(
        self, user_ids: Collection[int], message: dict[str, Any]
    ) -> None:
        """A download job event: its waiters and the admins, nobody else.

        The titles in job events would otherwise tell every connected
        client what someone else is downloading (``GET /api/queue`` is
        filtered the same way). Ownerless jobs keep the old broadcast.
        """

        targets_set = {int(uid) for uid in user_ids if uid}
        if not targets_set:
            await self.broadcast(message)
            return
        targets = [
            cid for cid, uid in self._users.items() if uid in targets_set
        ]
        targets += [cid for cid in self._admins if cid not in targets]
        for client_id in targets:
            await self.send(client_id, message)

    async def broadcast(self, message: dict[str, Any]) -> None:
        # Serialized once, sent to every client concurrently: one slow
        # client (a phone on a weak connection) no longer delays the rest.
        clients = list(self._clients.items())
        if not clients:
            return
        text = json.dumps(message)
        results = await asyncio.gather(
            *(ws.send_text(text) for _, ws in clients),
            return_exceptions=True,
        )
        for (client_id, ws), result in zip(clients, results):
            # Only drop that exact socket: the client may have reconnected
            # under the same id while the sends were in flight.
            if isinstance(result, Exception) and (
                self._clients.get(client_id) is ws
            ):
                self._clients.pop(client_id, None)

    async def close_all(self, code: int = 1012) -> None:
        """Close every tracked socket (``1012`` = service restart).

        Cleared before awaiting so a concurrent reconnect cannot land in
        the map we are tearing down. Safe if uvicorn already closed the
        transport.
        """
        clients = list(self._clients.items())
        self._clients.clear()
        self._devices.clear()
        self._admins.clear()
        if not clients:
            return
        await asyncio.gather(
            *(ws.close(code=code) for _, ws in clients),
            return_exceptions=True,
        )


class AppState:
    version: str = '0.0.0'
    downloader: Optional[Downloader] = None
    connections: ConnectionManager = ConnectionManager()
    settings: dict[str, Any] = dict(app_settings.DEFAULT_SETTINGS)
    settings_path: Optional[Path] = None
    cookies_store: Optional[CookiesStore] = None
    update_checker: Optional[UpdateChecker] = None
    loop: Optional[asyncio.AbstractEventLoop] = None
    monitor_db: Optional[PlaylistMonitorDB] = None
    download_jobs: dict[str, dict[str, Any]] = {}
    download_semaphore: Optional[asyncio.Semaphore] = None
    # Slots only maintenance downloads use (Settings > Downloads > "Slots
    # for maintenance"); None while they share download_semaphore
    # (downtify/maintenance/slots.py).
    maintenance_semaphore: Optional[asyncio.Semaphore] = None
    # The unfinished jobs and the pause switch, for the next start
    # (downtify/downloads/queue.py).
    pending_downloads: Optional[PendingDownloads] = None
    # A new version started: the saved failed jobs run again once.
    retry_failed_after_update: bool = False
    # Fire-and-forget work owned by the process (import batches, monitor
    # loops, playlist refresh). Cancelled in :func:`shutdown_resources`.
    background_tasks: set[asyncio.Task[Any]] = set()
    # Library stores in /data/downtify_library.db (opened at startup).
    track_index: Optional[TrackIndex] = None
    navidrome_index: Optional[NavidromeIndex] = None
    metadata_cache: Optional[LibraryMetadataCache] = None
    cover_cache: Optional[CoverArtCache] = None
    playlist_catalog: Optional[PlaylistCatalog] = None
    playlist_batch_store: Optional[PlaylistBatchStore] = None
    playlist_spotify_cache: Optional[PlaylistSpotifyCache] = None
    lyrics_cache: Optional[LyricsLookupCache] = None
    upgrade_runner: Optional[library_upgrade.LibraryUpgradeRunner] = None
    audio_replacements: Any = None
    # Files whose audio an admin replaced by hand (downtify/upgrade/hand_replaced.py).
    hand_replaced: Any = None
    # Each file's upload and the uploads rejected per song
    # (downtify/downloads/download_sources.py).
    download_sources: Any = None
    external_sync: Optional[ExternalSyncJob] = None
    likes: Optional[LikedTracks] = None
    track_owners: Optional[TrackOwners] = None
    music_videos: Optional[music_video.MusicVideos] = None
    #: Posters of the saved music videos (the Library's Videos tab).
    video_posters: Optional[VideoPosters] = None
    storage_quotas: Optional[StorageQuotas] = None
    # Each account's own folder in the music folder
    # (downtify/library/user_folders.py, issue #695).
    user_folders: Optional[UserFolders] = None
    library_visibility: Optional[LibraryVisibility] = None
    manual_playlist_owners: Optional[ManualPlaylistOwners] = None
    playlist_shares: Optional[PlaylistShares] = None
    # Each account's saved playlist / album links (downtify/playlists/saved_links.py).
    saved_links: Optional[SavedLinks] = None
    playlist_hidden: Optional[PlaylistHiddenSongs] = None
    # Which audio provider fetched each file (downtify/downloads/file_providers.py).
    file_providers: Optional[FileProviders] = None
    # How each download ended and the library's size day by day, for the
    # library usage page (downtify/downloads/log.py, library_usage.py).
    download_log: Optional[DownloadLog] = None
    # Why slskd wasn't used (downtify/sources/slskd_misses.py).
    slskd_misses: Optional[SlskdMisses] = None
    # The editions found per library album, kept for weeks
    # (downtify/library/album_editions.py).
    album_editions: Optional[AlbumEditions] = None
    # What became of each file that came from YouTube
    # (downtify/upgrade/youtube_store.py).
    youtube_upgrade: Optional[YoutubeUpgradeStore] = None
    usage_snapshots: Optional[UsageSnapshots] = None
    external_playlist_imports: Optional[ExternalPlaylistImports] = None
    loudness_analyzer: Optional[LoudnessAnalyzer] = None
    traffic: Optional[TrafficCounters] = None
    compilation_marks: Optional[compilation.CompilationMarks] = None
    podcasts: Optional[PodcastStore] = None
    discover: Optional[DiscoverStore] = None
    # Each account's plays, for its Stats page
    # (downtify/player/play_history.py).
    play_history: Optional[PlayHistory] = None
    # Each account's plays sent to its ListenBrainz profile
    # (downtify/integrations/listenbrainz.py).
    listenbrainz: Optional[ListenBrainz] = None
    # Stars, ratings and play queues of Subsonic apps
    # (downtify/subsonic/store.py).
    subsonic: Optional[SubsonicStore] = None
    # Sign-in and paired apps (see downtify/auth/core.py and auth_routes.py).
    auth: Optional[AuthStore] = None
    # Subsonic app passwords (downtify/subsonic/credentials.py).
    subsonic_credentials: Optional[SubsonicCredentials] = None
    pairing: PairingStore = PairingStore()
    ws_tickets: TicketStore = TicketStore()
    login_limiter: RateLimiter = RateLimiter()
    pair_limiter: RateLimiter = RateLimiter()
    identity: Optional[ServerIdentity] = None
    # {host, port, source}: where the server listens and what chose the
    # port (downtify/core/server_port.py).
    listen: dict[str, Any] = {}
    # What users do (downtify/auth/activity.py), for admins.
    activity: Optional[ActivityLog] = None
    now_playing: NowPlaying = NowPlaying()
    # Synchronized playback groups (downtify/player/sync.py).
    sync_groups: SyncGroups = SyncGroups()
    # The mobile API (downtify/web/routes/mobile.py).
    library_sync: Optional[LibrarySync] = None
    library_trash: Any = None
    transcoder: Optional[Transcoder] = None
    stream_cache: Optional[StreamCache] = None
    #: Music video previews of the search page (``player.stream``).
    video_preview_cache: Optional[StreamCache] = None
    cover_thumbs: Optional[CoverThumbs] = None
    discovery: Any = None


state = AppState()


_shutdown_done = False


def spawn_task(coro: Any, *, name: Optional[str] = None) -> asyncio.Task[Any]:
    """Create a task and track it for :func:`shutdown_resources`."""
    if name and name.startswith((
        'playlist-batch',
        'csv-batch',
        'stream-prefetch-',
        'replace-',
        'monitor-initial-check',
        'monitor-manual-check',
        'monitor-wanted',
        'queue-restore',
        'navidrome-ratings',
    )):
        lease = contextlib.ExitStack()
        try:
            lease.enter_context(library_only.policy.external(state.settings))
        except HTTPException:
            coro.close()
            raise

        async def guarded() -> Any:
            try:
                return await coro
            finally:
                lease.close()

        task = asyncio.create_task(guarded(), name=name)

        def release(finished: asyncio.Task[Any]) -> None:
            lease.close()
            if finished.cancelled():
                coro.close()

        task.add_done_callback(release)
    else:
        task = asyncio.create_task(coro, name=name)
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)
    return task


_SHUTDOWN_TASK_TIMEOUT_SECONDS = 1.0


def _skip_threadpool_join() -> None:
    """Stop CPython from joining every ThreadPoolExecutor on exit.

    Python 3.9+ registers ``concurrent.futures.thread._python_exit`` with
    ``threading._register_atexit``, not ``atexit``. That hook ``join()``s
    every worker still in ``_threads_queues`` — download, metadata, and
    ``asyncio.to_thread`` pools. Setting ``daemon=True`` does not skip it.
    A second Ctrl+C during shutdown was interrupting that join.
    """
    try:
        threading._threading_atexits.clear()
    except Exception:
        pass
    try:
        for thread in list(getattr(cf_thread, '_threads_queues', {})):
            try:
                thread.daemon = True
            except Exception:
                pass
    except Exception:
        pass
    for thread in threading.enumerate():
        if thread is threading.main_thread():
            continue
        try:
            thread.daemon = True
        except Exception:
            pass


def release_thread_pools() -> None:
    """Stop accepting pool work and do not join in-flight workers."""
    DOWNLOAD_EXECUTOR.shutdown(wait=False, cancel_futures=True)
    _skip_threadpool_join()


async def shutdown_resources() -> None:
    """Close WebSockets, cancel background work, release the download pool.

    Idempotent: lifespan and ``main``'s ``finally`` may both call this.
    """
    global _shutdown_done
    if _shutdown_done:
        return
    _shutdown_done = True

    logger.info('Downtify shutdown: closing WebSockets and background tasks')
    if state.loudness_analyzer is not None:
        await asyncio.to_thread(state.loudness_analyzer.close)
    await state.connections.close_all()

    tasks = list(state.background_tasks)
    for task in tasks:
        task.cancel()
    if tasks:
        try:
            await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=_SHUTDOWN_TASK_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            still = sum(1 for task in tasks if not task.done())
            logger.warning(
                'Shutdown: {} background task(s) still running, continuing',
                still,
            )

    if state.upgrade_runner is not None:
        try:
            state.upgrade_runner.pause()
        except Exception:
            logger.exception('Library upgrade: could not pause on shutdown')

    await asyncio.to_thread(catalog_worker.stop_catalog_worker)

    if state.traffic is not None:
        try:
            await asyncio.to_thread(state.traffic.flush)
        except Exception:
            logger.exception('Traffic counters: could not save on shutdown')

    try:
        loop = asyncio.get_running_loop()
        await asyncio.wait_for(
            loop.shutdown_default_executor(),
            timeout=_SHUTDOWN_TASK_TIMEOUT_SECONDS,
        )
    except Exception:
        pass

    release_thread_pools()
    logger.info('Downtify shutdown: complete')


def library_context() -> LibraryContext:
    """Where library files live (downloads + slskd folder) and the
    stores that describe them."""

    download_dir = (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )
    # Songs in the music trash (or waiting to go there) are no longer
    # part of the library, for anyone.
    hidden_files, hidden_resolved = (
        state.library_trash.hidden()
        if state.library_trash is not None
        else (frozenset(), frozenset())
    )
    return library_context_from_state(
        download_dir,
        state.settings,
        state.track_index,
        metadata_cache=state.metadata_cache,
        playlist_catalog=state.playlist_catalog,
        hidden_files=hidden_files,
        hidden_resolved=hidden_resolved,
    )


def max_track_duration_seconds() -> int:
    """The live duration bound (downloads and streams share it)."""

    return app_settings.clamp_track_duration(
        state.settings.get(
            'max_track_duration_seconds',
            app_settings.DEFAULT_SETTINGS['max_track_duration_seconds'],
        )
    )


def organize_enabled() -> bool:
    """True when tracks are routed into per-artist/per-album folders.

    In that case per-playlist folders are bypassed, so the M3U must be
    written to the legacy ``Playlists/`` directory where its relative
    track paths still resolve.
    """

    d = state.downloader
    return bool(d and (d.organize_by_artist or d.organize_by_album))


def _library_dirs() -> tuple[Path, Optional[Path]]:
    download_dir = (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )
    slskd_dir = (
        slskd_dir_from_downloader(state.downloader)
        if state.downloader is not None
        else None
    )
    return download_dir, slskd_dir


def normalize_lyrics_location(settings: dict[str, Any]) -> None:
    """Keep ``lyrics_lrc_*`` keys valid against the current music trees."""

    download_dir, slskd_dir = _library_dirs()
    extra = extra_dirs_from_settings(settings, download_dir, slskd_dir)
    settings['lyrics_lrc_beside'] = lyrics.coerce_bool(
        settings.get('lyrics_lrc_beside'), True
    )
    settings['lyrics_lrc_dir'] = lyrics.sanitize_lyrics_lrc_dir(
        settings.get('lyrics_lrc_dir'),
        download_dir=download_dir,
        slskd_dir=slskd_dir,
        extra_dirs=extra,
    )


def bind_lrc_resolver() -> None:
    """Point sidecar writes at the live settings (folder vs beside)."""

    def _resolve(audio: Path) -> Path:
        ctx = library_context()
        deemix = app_settings.effective_deemix_settings(state.settings)
        if deemix['enabled']:
            try:
                audio.resolve().relative_to(
                    Path(deemix['source_dir']).resolve()
                )
                beside = audio.with_suffix('.lrc')
                if beside.is_file():
                    return beside
            except (OSError, ValueError):
                pass
        return lyrics.lrc_sidecar_path(
            audio,
            settings=state.settings,
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
            extra_dirs=ctx.extra_dirs,
        )

    def _root() -> Optional[Path]:
        return Path(
            str(
                state.settings.get('lyrics_lrc_dir')
                or lyrics.DEFAULT_LYRICS_LRC_DIR
            )
        )

    def _search(audio: Path) -> list[Path]:
        ctx = library_context()
        dedicated = lyrics.lrc_sidecar_path(
            audio,
            settings={**state.settings, 'lyrics_lrc_beside': False},
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
            extra_dirs=ctx.extra_dirs,
        )
        return [dedicated]

    lyrics.set_lrc_resolver(_resolve, tree_root=_root, search=_search)
