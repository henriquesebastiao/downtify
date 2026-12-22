"""The download queue at work: one job per song, from the request to the tagged file, plus what happens after a download and restoring the queue after a restart."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import threading
from collections import Counter
from collections.abc import Awaitable
from pathlib import Path
from typing import (
    Any,
    Callable,
    Collection,
    NamedTuple,
    Optional,
)

from fastapi import (
    HTTPException,
)
from loguru import logger

from downtify.auth.storage_quota import (
    QuotaExceededError,
)
from downtify.discovery import artist_profile
from downtify.downloads import disk_guard, music_video, music_video_files
from downtify.downloads.downloader import (
    DOWNLOAD_EXECUTOR,
    NoAudioMatchError,
    TrackTooLongError,
    source_attempts,
)
from downtify.downloads.log import (
    OUTCOME_COMPLETED,
    OUTCOME_SKIPPED,
)
from downtify.downloads.queue import (
    PendingDownload,
    PendingDownloads,
    queue_pause,
)
from downtify.integrations import (
    notifications,
)
from downtify.integrations.navidrome import (
    cache_navidrome_song_id,
)
from downtify.library import library_only
from downtify.library.catalog import (
    merge_library_listing_file,
    resolve_library_file,
    resolve_library_video,
)
from downtify.library.metadata import read_audio_metadata
from downtify.library.paths import (
    library_stored_path,
    locate_library_file,
    slskd_dir_from_downloader,
)
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
)
from downtify.library.track_index import (
    resolve_existing_download,
)
from downtify.metadata import deezer, spotify
from downtify.monitor import retry_backoff
from downtify.playlists.likes import (
    content_key_for,
)
from downtify.services import activity as activity_service
from downtify.services import artists as artist_service
from downtify.services import ownership, playlist_sync, quota
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.services.settings import clamp_parallel_downloads
from downtify.services.state import state
from downtify.sources import providers, slskd_outage
from downtify.sources.slskd import (
    SlskdClient,
)
from downtify.tagging.album_artist import PLAYLIST_ALBUM
from downtify.tagging.cover_art import extract_cover_art
from downtify.upgrade import runner as library_upgrade


def after_download(song: dict[str, Any], filename: str) -> None:
    """``Downloader.on_downloaded`` (set in ``downtify/web/app.py``): remember which
    provider fetched the new file, then seed its artist's profile. Runs on
    the download's own thread; never raises."""

    record_download_provider(song, filename)
    enrich_artist_after_download(song, filename)


def record_download_provider(song: dict[str, Any], filename: str) -> None:
    """Store ``song['download_provider']`` for *filename*, and the slskd
    transfer it was copied from (``song['download_source']``), see
    :mod:`downtify.downloads.file_providers` - best effort."""

    provider = str(song.get('download_provider') or '').strip()
    if not provider or state.file_providers is None:
        return
    try:
        state.file_providers.record(
            ownership.stored_content_key(filename),
            filename,
            provider,
            str(song.get('download_source') or ''),
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record the provider of {}', filename
        )


def enrich_artist_after_download(song: dict[str, Any], filename: str) -> None:
    """``Downloader.on_downloaded``: a track just finished, so its artist's
    profile (bio, genre, origin, social links, platform ids) is seeded in the
    background if they have none yet - the same seeding as opening their
    Library page, see ``artist_profile.profile_seed_enqueue``.

    Photo and banner are saved only if the user's settings allow it, read
    now rather than at startup so a change applies to the very next track.
    The artist's top songs are deliberately left alone: they are made when
    their page is opened. Returns at once and never raises - this runs on
    the download's own thread.
    """

    try:
        artist_profile.profile_seed_enqueue(
            artist_service.artist_profile_download_dir(),
            song,
            artist_service.ui_language(),
            artist_service.artist_image_kinds_to_save(state.settings),
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not queue the artist profile of {}', filename
        )


def record_download_outcome(
    song: dict[str, Any], outcome: str, filename: str = ''
) -> None:
    """``Downloader.on_outcome`` (set in ``downtify/web/app.py``), and the queue's own
    "already in library" check: log how a download ended, with the new
    file's size and provider (see :mod:`downtify.downloads.log`). Runs on
    the download's own thread; never raises."""

    _record_slskd_miss(song, outcome)
    _note_slskd_outage(song, outcome)
    log = state.download_log
    if log is None:
        return
    completed = outcome == OUTCOME_COMPLETED
    size = 0
    try:
        if completed and filename:
            full = resolve_library_file(filename, app_state.library_context())
            size = full.stat().st_size if full is not None else 0
        log.record(
            outcome,
            provider=str(song.get('download_provider') or '')
            if completed
            else '',
            size=size,
            filename=filename,
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not log the download of {}', song.get('name')
        )


def _note_slskd_outage(song: dict[str, Any], outcome: str) -> None:
    """Count the downloads in a row slskd couldn't search for, and pause
    the queue once there are ``slskd.outage_pause_after`` of them (see
    :mod:`downtify.sources.slskd_outage`). Runs on the download's own thread."""

    if outcome not in {OUTCOME_COMPLETED, 'failed'}:
        return
    slskd = state.settings.get('slskd') or {}
    if not slskd.get('enabled'):
        return
    miss = song.get('slskd_miss')
    if not isinstance(miss, dict):
        if str(song.get('download_provider') or '') == 'slskd':
            slskd_outage.watch.reset()
        return
    reason = str(miss.get('reason') or '')
    if not slskd_outage.watch.note(reason, slskd_outage.pause_after(slskd)):
        return
    loop = state.loop
    if loop is None or loop.is_closed():
        return
    try:
        asyncio.run_coroutine_threadsafe(_pause_for_slskd_outage(), loop)
    except Exception:
        logger.opt(exception=True).debug('Could not pause for slskd')


async def _pause_for_slskd_outage() -> None:
    """Pause the queue for an slskd outage, say so, and wait for slskd."""

    if queue_pause.paused:
        return
    watch = slskd_outage.watch
    count = watch.streak
    why = slskd_outage.reason_text(watch.last_reason)
    # Before the pause: nobody may take it for the user's own.
    watch.paused_by_outage = True
    await set_queue_paused(True)
    logger.warning(
        'slskd: {} downloads in a row could not use slskd ({}); '
        'download queue paused until slskd is back',
        count,
        why,
    )
    notifications.emit(
        'slskd_outage',
        'downloads paused',
        f'{count} songs in a row could not use slskd: {why}. '
        'Downloads resume by themselves once slskd is logged in to '
        'Soulseek again, or press Resume on the queue to carry on now.',
    )
    app_state.spawn_task(watch_slskd_outage(), name='slskd-outage-watch')


def _slskd_is_back(settings: dict[str, Any]) -> bool:
    client = SlskdClient(settings)
    if not client.configured():
        return False
    logged_in = client.logged_in()
    if logged_in is None:
        # An slskd that doesn't report its Soulseek login: its web API
        # answering is all that can be told.
        return client.can_connect()
    return logged_in


async def watch_slskd_outage() -> None:
    """Resume the queue paused by :func:`_pause_for_slskd_outage` once
    slskd is logged in again; stop if an admin took over."""

    watch = slskd_outage.watch
    while watch.paused_by_outage and queue_pause.paused:
        await asyncio.sleep(slskd_outage.CHECK_SECONDS)
        if not (watch.paused_by_outage and queue_pause.paused):
            return
        slskd = state.settings.get('slskd') or {}
        if not slskd.get('enabled'):
            continue
        try:
            back = await asyncio.to_thread(_slskd_is_back, slskd)
        except Exception:
            back = False
        if not back or not watch.paused_by_outage:
            continue
        watch.paused_by_outage = False
        watch.reset()
        await set_queue_paused(False)
        logger.info('slskd: back on the Soulseek network; queue resumed')
        focused = queue_pause.focused
        notifications.emit(
            'slskd_outage',
            'slskd is back' if focused else 'downloads resumed',
            'slskd is logged in to Soulseek again.'
            + (f' {FOCUS_HOLDS}' if focused else ''),
        )
        return


def _record_slskd_miss(song: dict[str, Any], outcome: str) -> None:
    """Keep why slskd had nothing for a download another source fetched,
    or that failed everywhere (see :mod:`downtify.sources.slskd_misses`)."""

    miss = song.get('slskd_miss')
    store = state.slskd_misses
    if not isinstance(miss, dict) or store is None:
        return
    provider = str(song.get('download_provider') or '')
    if outcome == OUTCOME_COMPLETED and provider == 'slskd':
        return
    if outcome not in {OUTCOME_COMPLETED, 'failed'}:
        return
    try:
        store.record(
            str(miss.get('reason') or 'unknown'),
            detail=str(miss.get('detail') or ''),
            fallback=provider if outcome == OUTCOME_COMPLETED else '',
            title=str(song.get('name') or ''),
            artist=', '.join(str(a) for a in song.get('artists') or []),
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record why slskd missed {}', song.get('name')
        )


def _merge_client_track_hints(
    base: dict[str, Any],
    hints: Optional[dict[str, Any]],
) -> None:
    """Copy tagging fields from the client-resolved Spotify row.

    ``POST /api/download/url`` re-fetches metadata from the URL only, which loses
    ``track_number`` and the album for rows that came from an album/playlist
    browse or an artist watch's release.
    """

    if not isinstance(hints, dict) or not hints:
        return
    tn = hints.get('track_number')
    if tn is not None:
        try:
            iv = int(tn)
        except (TypeError, ValueError):
            pass
        else:
            if iv > 0:
                base['track_number'] = iv
    tt = hints.get('album_track_total')
    if tt is not None:
        try:
            tv = int(tt)
        except (TypeError, ValueError):
            pass
        else:
            if tv > 0:
                base['album_track_total'] = tv
    # The search row says whether *that* upload has explicit lyrics, which
    # the URL alone (a bare video id) can't. It only ever adds the mark.
    if hints.get('explicit') is True:
        base['explicit'] = True
    rd = hints.get('release_date')
    if isinstance(rd, str) and rd.strip():
        base['release_date'] = rd.strip()
    yr = hints.get('year')
    if isinstance(yr, str) and yr.strip():
        base['year'] = yr.strip()
    # The album artist of the album/playlist the row was listed in, so a
    # track downloaded on its own is filed and tagged like its album-mates
    # (see album_artist.py) - unless re-resolving the URL already found one.
    album_artist = hints.get('album_artist')
    if (
        isinstance(album_artist, str)
        and album_artist.strip()
        and not str(base.get('album_artist') or '').strip()
    ):
        base['album_artist'] = album_artist.strip()
        if hints.get('compilation') is True:
            base['compilation'] = True
    # The album the row was listed in (an album browse, an artist watch's
    # release), unless re-resolving the URL found one: a video alone names
    # none, so a failed watch song retried from the queue was filed under
    # "unknown" with no album tag.
    album_name = hints.get('album_name')
    if (
        isinstance(album_name, str)
        and album_name.strip()
        and not str(base.get('album_name') or '').strip()
    ):
        base['album_name'] = album_name.strip()
    # A video id or SoundCloud track the user pasted to retry a failed
    # track: download exactly that audio instead of matching again. One
    # replaces the other, so a stale one can't win the provider order.
    soundcloud = providers.parse_soundcloud_url(
        str(hints.get('soundcloud_url') or '')
    )
    ytid = str(hints.get('youtube_id') or '').strip()
    if soundcloud is not None:
        base['soundcloud_url'] = soundcloud[1]
        base['soundcloud_url_override'] = True
        base.pop('youtube_id', None)
    elif ytid:
        base['youtube_id'] = ytid
        base['youtube_id_override'] = True
        base.pop('soundcloud_url', None)


_CLIENT_RESOLVED_SOURCES = {'text_search', 'deezer'}


#: The status of a song ``skip_if_in_library`` didn't download (#636).
ALREADY_IN_LIBRARY = 'already_in_library'


def song_from_download_request(
    url: str, client_hints: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """The song to download for ``POST /api/download/url``.

    A slskd search stub (``source == 'text_search'``, see
    :func:`search_endpoint`), a YouTube Music search row marked for
    metadata matching, or a Deezer chart/Finder row (``source == 'deezer'``,
    see :func:`discover_chart_endpoint` and
    :func:`finder_search_endpoint`) has no URL this app
    can resolve on its own - these rows are taken from the request body as-is,
    already-resolved metadata that :func:`downtify.sources.providers.find_match`
    can search YouTube/YouTube Music for directly.
    """

    if (
        isinstance(client_hints, dict)
        and client_hints.get('download_by_metadata') is True
    ):
        song = dict(client_hints)
        song.pop('download_by_metadata', None)
        song['_match_by_metadata'] = True
        return song
    if (
        isinstance(client_hints, dict)
        and client_hints.get('source') in _CLIENT_RESOLVED_SOURCES
    ):
        return dict(client_hints)
    song = _song_for_download(url)
    _merge_client_track_hints(song, client_hints)
    return song


def _song_for_download(url: str) -> dict[str, Any]:
    parsed = spotify.parse_spotify_url(url)
    if parsed is not None:
        kind, sid = parsed
        if kind == 'track':
            return spotify.track_from_id(sid, with_album=True)
        raise HTTPException(
            status_code=400,
            detail='Only Spotify track URLs are supported here',
        )
    youtube_parsed = providers.parse_youtube_url(url)
    if youtube_parsed is not None:
        kind, yid = youtube_parsed
        if kind == 'track':
            return providers.song_from_video_id(yid)
        raise HTTPException(
            status_code=400,
            detail='Only single YouTube video URLs are supported here',
        )
    deezer_parsed = deezer.parse_deezer_url(url)
    if deezer_parsed is not None:
        kind, did = deezer_parsed
        if kind == 'track':
            return deezer.track_from_id(did)
        raise HTTPException(
            status_code=400,
            detail='Only Deezer track URLs are supported here',
        )
    soundcloud_parsed = providers.parse_soundcloud_url(url)
    if soundcloud_parsed is not None:
        try:
            return providers.soundcloud_track_from_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception(
                'Failed to resolve SoundCloud download URL {}', url
            )
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail='Unsupported URL')


#: One lock per song id, so two accounts asking for the same track at
#: once share one download instead of writing one file twice.
_download_locks: dict[str, asyncio.Lock] = {}

#: Song key saying what put a job in the queue (#394, item 8):
#: ``{kind, name?, url?}``. Kept on the song itself, so every job event,
#: ``GET /api/queue``, the saved pending and failed copies and a
#: restart all carry it without a field of their own. Monitor's songs
#: say it with ``watch`` instead (see ``monitor.with_watch``).
QUEUED_BY = 'queued_by'

#: The kinds the queue knows how to name.
QUEUED_BY_KINDS = frozenset({
    'song',  # one song (a link, search, Discover, Retry)
    'playlist',  # a playlist download
    'album',  # an album download
    'csv',  # a CSV import
    'doctor',  # Doctor → Complete albums
    'backup',  # songs missing after a backup restore
    'replace',  # Replace audio
    'low_bitrate',  # Low-bitrate report → Replace
    'app',  # a music app, through the Subsonic API
})


def mark_queued_by(
    song: dict[str, Any], kind: str, name: str = '', url: str = ''
) -> dict[str, Any]:
    """Say on *song* what queued it, unless it already says: a retried
    song keeps what first queued it. Returns *song*."""

    if kind in QUEUED_BY_KINDS and not isinstance(song.get(QUEUED_BY), dict):
        origin: dict[str, str] = {'kind': kind}
        if str(name or '').strip():
            origin['name'] = str(name).strip()[:200]
        if str(url or '').startswith('https://'):
            origin['url'] = str(url)[:500]
        song[QUEUED_BY] = origin
    return song


def register_job(
    song: dict[str, Any], status: str = 'queued', user_id: int = 0
) -> str:
    """Register a queue job, joining the running one when there is one.

    Two accounts asking for the same track share one job row (keyed by
    the song id as before): the requester joins ``user_ids``, an active
    job is never reset by a newcomer, and a finished one restarts fresh
    - the retry/re-download behavior stays exactly as it was.
    """

    song_id = str(song.get('song_id') or song.get('url') or id(song))
    job = state.download_jobs.get(song_id)
    if job is None:
        job = {
            'song': song,
            'status': status,
            'progress': 0,
            'message': '',
            'provider': '',
            'filename': None,
            'user_ids': set(),
        }
        state.download_jobs[song_id] = job
    elif job.get('status') not in {'queued', 'downloading'}:
        job.update(
            status=status,
            progress=0,
            message='',
            provider='',
            filename=None,
        )
    if user_id:
        users = job.setdefault('user_ids', set())
        if isinstance(users, set):
            users.add(user_id)
        else:
            job['user_ids'] = set(users) | {user_id}
    return song_id


def job_users(job: dict[str, Any]) -> set[int]:
    """The accounts waiting on a job row (any shape it comes in)."""

    users = job.get('user_ids')
    if isinstance(users, set):
        return {int(uid) for uid in users if uid}
    if job.get('user_id'):
        return {int(job['user_id'])}
    return set()


def _note_download_owner(
    stored_path: str,
    user_id: int,
    song: Optional[dict[str, Any]] = None,
    subdir: Optional[str] = None,
) -> str:
    """Record *user_id* as an owner of an on-disk download (best effort)
    and return the file as theirs.

    Called for fresh downloads and for dedup hits alike, so two users
    asking for the same track share the one file with one row each -
    or, with a folder of their own for each account, each gets the file
    linked into their folder (:mod:`downtify.services.user_folders`) and
    owns that copy. Never fails the download it runs next to.
    """

    if user_id:
        stored_path = user_folder_service.place_for(
            stored_path, user_id, song, subdir
        )
    if not user_id or state.track_owners is None or state.downloader is None:
        return stored_path
    try:
        full = locate_library_file(
            stored_path,
            Path(state.downloader.download_dir),
            slskd_dir_from_downloader(state.downloader),
        )
        if full is None:
            return
        key = content_key_for(full)
        if not key:
            return
        name = str(stored_path or '').strip().replace('\\', '/')
        added = state.track_owners.add(key, user_id, name)
        # New to this user: poke the mobile feed so their next
        # incremental sync picks the track up.
        if added and state.library_sync is not None:
            state.library_sync.touch(name)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record owner for {}', stored_path
        )
    return stored_path


def _note_download_owners(
    stored_path: str,
    user_ids: Collection[int],
    song: Optional[dict[str, Any]] = None,
    subdir: Optional[str] = None,
) -> dict[int, str]:
    """Claim one finished file for every account waiting on its job:
    ``{user id: the file as theirs}``."""

    return {
        waiter: _note_download_owner(stored_path, waiter, song, subdir)
        for waiter in sorted(set(user_ids))
        if waiter
    }


def pending_download(
    song: dict[str, Any],
    song_id: str,
    *,
    user_id: int = 0,
    subdir: Optional[str] = None,
    delay_seconds: float = 0,
    playlist_name: Optional[str] = None,
    spotify_playlist_id: Optional[str] = None,
    track_order: int = 0,
) -> PendingDownload:
    """The saved copy of a job, with what ``_run_download`` was given."""

    job = state.download_jobs.get(song_id) or {}
    users = job_users(job) | ({user_id} if user_id else set())
    return PendingDownload(
        song_id=song_id,
        song=song,
        options={
            'subdir': subdir,
            'delay_seconds': delay_seconds,
            'playlist_name': playlist_name,
            'spotify_playlist_id': spotify_playlist_id,
            'track_order': track_order,
        },
        user_ids=sorted(users),
    )


def drop_pending(song_ids: Optional[Collection[str]] = None) -> None:
    """Forget saved jobs (every one when *song_ids* is ``None``)."""

    store = state.pending_downloads
    if store is None:
        return
    try:
        if song_ids is None:
            store.clear()
        else:
            store.forget(song_ids)
    except Exception:
        logger.exception('Could not update the saved download queue')


def drop_failed(song_ids: Optional[Collection[str]] = None) -> None:
    """Forget saved failed jobs (every one when *song_ids* is ``None``)."""

    store = state.pending_downloads
    if store is None:
        return
    try:
        if song_ids is None:
            store.clear_failed()
        else:
            store.forget_failed(song_ids)
    except Exception:
        logger.exception('Could not update the saved failed downloads')


#: Marks a job whose failure is saved (:meth:`PendingDownloads.save_failed`)
#: so retrying it forgets the saved copy - and only then.
SAVED_FAILED = 'saved_failed'


async def _remember_failed(
    job: dict[str, Any], row: PendingDownload, message: str
) -> None:
    """Keep a failed job so the Failed tab survives a restart (#678)."""

    store = state.pending_downloads
    # A job taken off the queue meanwhile isn't brought back.
    if store is None or state.download_jobs.get(row.song_id) is not job:
        return
    try:
        await asyncio.to_thread(store.save_failed, row, message)
        job[SAVED_FAILED] = True
    except Exception:
        logger.exception('Could not save the failed download')


async def remember_pending(rows: list[PendingDownload]) -> None:
    """Save unfinished jobs so a restart queues them again (best effort)."""

    store = state.pending_downloads
    if store is None or not rows:
        return
    try:
        await asyncio.to_thread(store.add, rows)
    except Exception:
        logger.exception('Could not save the download queue')


async def _forget_pending(song_ids: Collection[str]) -> None:
    if state.pending_downloads is not None:
        await asyncio.to_thread(drop_pending, song_ids)


async def broadcast_queue_state() -> None:
    """Tell open pages the queue's state (the memory guard's level
    changed, for one)."""

    await _broadcast_queue_state()


async def _broadcast_queue_state() -> None:
    await state.connections.broadcast({
        'type': 'queue_state',
        **global_queue_status(),
    })


# Everyone learns the moment a paused queue's last download ends.
queue_pause.on_drained = _broadcast_queue_state


async def queue_turn(
    song_id: str,
    job: dict[str, Any],
    song: dict[str, Any],
    *,
    maintenance: bool = False,
) -> bool:
    """Wait while the queue is paused; whether the job should still run.

    Focus holds a job like a pause does, except a *maintenance* one,
    which waits only for the ordinary pause.

    The paused job keeps its concurrency slot and shows as waiting again
    (every job waits as ``queued`` until it has a slot). A job taken off
    the queue meanwhile (``DELETE /api/queue...``) is dropped here
    instead of started.
    """

    if queue_pause.paused if maintenance else queue_pause.blocked:
        if job.get('status') != 'queued':
            job['status'] = 'queued'
            await state.connections.broadcast_job(
                job_users(job),
                {
                    'song': song,
                    'progress': 0,
                    'message': '',
                    'status': 'queued',
                },
            )
    await queue_pause.wait_for_start(maintenance=maintenance)
    if state.download_jobs.get(song_id) is job:
        return True
    logger.info('Skipping download (removed from the queue): {}', song_id)
    return False


async def run_download(
    song: dict[str, Any],
    song_id: str,
    subdir: Optional[str] = None,
    delay_seconds: float = 0,
    *,
    playlist_name: Optional[str] = None,
    spotify_playlist_id: Optional[str] = None,
    track_order: int = 0,
    refresh_playlists: bool = True,
    user_id: int = 0,
    pending_saved: bool = False,
) -> Optional[str]:
    """Run a single download to completion, updating jobs state and broadcasting WS events.

    The concurrency slot is acquired before the existing-file check and
    before the ``downloading`` broadcast, including for batch rows. When
    *delay_seconds* is positive, that same slot stays held for that long
    after a successful download, so the next row can't start until the
    delay has elapsed. This is only meant for multi-song orchestration
    (playlist/album batches); single manual downloads should pass
    ``delay_seconds=0`` so a one-off download never waits around for
    nothing.

    With *Overwrite existing files* off, a song already in the library is
    not downloaded again: by its Spotify id in the track index (wherever it
    was saved, slskd folder included) or by its filename at the
    destination.

    A finished file is registered in the track index, the playlist catalog
    (for ``playlist_name``, at ``track_order``) and the caches. Unless
    ``refresh_playlists`` is off (a batch refreshes once at the end), the
    M3U/Navidrome playlists that contain the track are refreshed in the
    background.

    The job is saved (:class:`PendingDownloads`) until it ends, unless
    the caller already did (*pending_saved*): a shutdown mid-queue keeps
    it for the next start. A paused queue holds it before it starts
    (:func:`_queue_turn`).
    """

    if library_only.enabled(state.settings):
        raise HTTPException(status_code=409, detail=library_only.DETAIL)
    if state.downloader is None:
        raise RuntimeError('Downloader not ready')
    loop = state.loop or asyncio.get_running_loop()
    job = state.download_jobs.get(song_id)
    if pending_saved and job is None:
        # A deferred batch row was removed before a worker reached it.
        return None
    # Resolve the folder only after capturing the job that was queued.
    song = await asyncio.to_thread(user_folder_service.for_user, song, user_id)
    if pending_saved and state.download_jobs.get(song_id) is not job:
        return None
    if job is None:
        song_id = register_job(song, status='downloading', user_id=user_id)
        job = state.download_jobs[song_id]
    elif user_id:
        users = job.setdefault('user_ids', set())
        if isinstance(users, set):
            users.add(user_id)
        else:
            job['user_ids'] = job_users(job) | {user_id}

    if job.pop(SAVED_FAILED, False):
        # Retried: it is no longer a failure to bring back after a restart.
        await asyncio.to_thread(drop_failed, [song_id])

    if not pending_saved:
        await remember_pending([
            pending_download(
                song,
                song_id,
                user_id=user_id,
                subdir=subdir,
                delay_seconds=delay_seconds,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=track_order,
            )
        ])

    # One download per track no matter how many accounts asked for it:
    # a second caller waits here, then shares the finished file (and
    # its ownership) instead of fetching the same bytes twice.
    lock = _download_locks.setdefault(song_id, asyncio.Lock())
    keep_pending = False
    try:
        async with lock:
            if job.get('status') == 'done' and job.get('filename'):
                sharers = job_users(job)
                placed: dict[int, str] = {}
                if sharers:
                    placed = await asyncio.to_thread(
                        _note_download_owners,
                        job['filename'],
                        sharers,
                        song,
                        subdir,
                    )
                return placed.get(user_id) or job['filename']
            return await _run_download_locked(
                song,
                song_id,
                job,
                loop,
                subdir=subdir,
                delay_seconds=delay_seconds,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=track_order,
                refresh_playlists=refresh_playlists,
                user_id=user_id,
            )
    except asyncio.CancelledError:
        # Shutting down mid-queue: the saved job stays, so the next
        # start downloads it again.
        keep_pending = True
        raise
    finally:
        if not lock.locked():
            _download_locks.pop(song_id, None)
        # Clear completed can hide a finished job during its delay.
        # Only a replacement job still needs the saved row.
        if not keep_pending and state.download_jobs.get(song_id, job) is job:
            await _forget_pending([song_id])


async def _finish_with_existing(
    song: dict[str, Any],
    job: dict[str, Any],
    subdir: Optional[str],
    user_id: int = 0,
) -> Optional[str]:
    """With *Overwrite existing files* off, end *job* with the song's
    copy already in the library - its stored path (as *user_id* has it,
    linked into their own folder when they have one), or ``None``."""

    if getattr(state.downloader, 'overwrite_existing_files', True):
        return None
    existing_hit = await asyncio.to_thread(
        resolve_existing_download,
        state.downloader,
        song,
        subdir=subdir,
        # A playlist saved as an album wants its own copy of a song the
        # library has elsewhere: only a file already in the album counts.
        track_index=None if song.get(PLAYLIST_ALBUM) else state.track_index,
    )
    if not existing_hit:
        return None
    existing, skip_message = existing_hit
    logger.info(
        'Skipping download ({}): {}',
        skip_message.lower(),
        existing,
    )
    await asyncio.to_thread(
        record_download_outcome, song, OUTCOME_SKIPPED, existing
    )
    job.update(
        status='done',
        filename=existing,
        progress=100,
        message=skip_message,
    )
    sharers = job_users(job)
    placed: dict[int, str] = {}
    if sharers:
        # The file is shared, the ownership isn't: everyone waiting on
        # this job asked for it too.
        placed = await asyncio.to_thread(
            _note_download_owners, existing, sharers, song, subdir
        )
    existing = placed.get(user_id) or existing
    job['filename'] = existing
    await state.connections.broadcast_job(
        job_users(job),
        {
            'song': song,
            'progress': 100,
            'message': skip_message,
            'status': 'done',
            'filename': existing,
        },
    )
    return existing


async def _run_download_locked(
    song: dict[str, Any],
    song_id: str,
    job: dict[str, Any],
    loop: asyncio.AbstractEventLoop,
    *,
    subdir: Optional[str] = None,
    delay_seconds: float = 0,
    playlist_name: Optional[str] = None,
    spotify_playlist_id: Optional[str] = None,
    track_order: int = 0,
    refresh_playlists: bool = True,
    user_id: int = 0,
) -> Optional[str]:
    """Single execution of a download job, for one owner of the lock.

    Shares the exact semantics the old ``_run_download`` body had: the
    concurrency slot is held across the existing-file check and the
    ``downloading`` broadcast, the post-download delay, and the
    skip-if-present path - except every broadcast and every ownership
    claim now covers all accounts waiting on the shared job, not just
    the caller that won the race to start it.
    """

    sem = state.download_semaphore
    try:
        async with sem if sem is not None else contextlib.nullcontext():
            if not await queue_turn(song_id, job, song):
                return None
            async with queue_pause.running():
                existing = await _finish_with_existing(
                    song, job, subdir, user_id
                )
                if existing:
                    return existing
                # Checked as it starts, not only when it was asked for:
                # a long queue would otherwise run past the quota.
                refusal = await asyncio.to_thread(
                    quota.storage_quota_refusal, job_users(job)
                )
                if refusal:
                    raise QuotaExceededError(refusal)

                job['status'] = 'downloading'

                await state.connections.broadcast_job(
                    job_users(job),
                    {
                        'song': song,
                        'progress': 0,
                        'message': '',
                        'status': 'downloading',
                    },
                )

                def progress(
                    pct: float, message: str, provider: Optional[str] = None
                ) -> None:
                    j = state.download_jobs.get(song_id)
                    if j:
                        j['progress'] = pct
                        j['message'] = message
                        if provider:
                            j['provider'] = provider
                    asyncio.run_coroutine_threadsafe(
                        state.connections.broadcast_job(
                            job_users(j or {}),
                            {
                                'song': song,
                                'progress': pct,
                                'message': message,
                                'provider': provider
                                or (j or {}).get('provider', ''),
                                'status': 'downloading',
                            },
                        ),
                        loop,
                    )

                filename = await loop.run_in_executor(
                    DOWNLOAD_EXECUTOR,
                    lambda: state.downloader.download(
                        song, progress, subdir=subdir
                    ),
                )
                job['status'] = 'done'
                job['filename'] = filename
                job['progress'] = 100
                if filename:
                    notifications.emit(
                        'download_done', activity_service.song_label(song)
                    )
                    await _record_finished_download(
                        song,
                        filename,
                        playlist_name=playlist_name,
                        spotify_playlist_id=spotify_playlist_id,
                        track_order=track_order,
                        refresh_playlists=refresh_playlists,
                        user_id=user_id,
                    )
                    others = job_users(job) - ({user_id} if user_id else set())
                    if others:
                        # The leader is recorded inside
                        # _record_finished_download; everyone else waiting
                        # on the shared job claims the same file too.
                        await asyncio.to_thread(
                            _note_download_owners,
                            filename,
                            others,
                            song,
                            subdir,
                        )
                invalidate_library_paths_cache()
                await state.connections.broadcast_job(
                    job_users(job),
                    {
                        'song': song,
                        'progress': 100,
                        'message': 'Done',
                        'status': 'done',
                        'filename': filename,
                    },
                )
            if delay_seconds > 0:
                await asyncio.sleep(delay_seconds)
    except Exception as exc:
        if isinstance(
            exc, (NoAudioMatchError, TrackTooLongError, QuotaExceededError)
        ):
            # An expected outcome, not a crash: no traceback in the log.
            logger.warning('{} ({})', exc, song_id)
            message = str(exc)
        else:
            logger.exception('Download failed for {}', song_id)
            message = f'Error: {exc}'
        # What each audio source did: the Failed tab's per-source view.
        sources = source_attempts(exc)
        job['status'] = 'error'
        job['message'] = message
        job['sources'] = sources
        if sources:
            # The badge names the last source tried, not the last one
            # that reported progress (slskd's "Trying next source").
            job['provider'] = sources[-1]['provider']
        saved = pending_download(
            song,
            song_id,
            user_id=user_id,
            subdir=subdir,
            delay_seconds=delay_seconds,
            playlist_name=playlist_name,
            spotify_playlist_id=spotify_playlist_id,
            track_order=track_order,
        )
        saved.options['sources'] = sources
        await _remember_failed(job, saved, message)
        notifications.emit(
            'download_failed', activity_service.song_label(song), message
        )
        await state.connections.broadcast_job(
            job_users(job),
            {
                'song': song,
                'progress': 0,
                'message': message,
                'status': 'error',
                'sources': sources,
                **({'provider': sources[-1]['provider']} if sources else {}),
            },
        )
        raise
    return filename


async def _record_finished_download(
    song: dict[str, Any],
    filename: str,
    *,
    playlist_name: Optional[str],
    spotify_playlist_id: Optional[str],
    track_order: int,
    refresh_playlists: bool,
    user_id: int = 0,
) -> None:
    """Register a downloaded file in the library stores (best effort)."""

    downloader = state.downloader
    if downloader is None:
        return

    def _record() -> set[str]:
        # Ownership first, and every step isolated: a hiccup in one
        # store (a locked sqlite under parallel downloads) must never
        # hide a finished download from the account that ordered it,
        # or from the library listing. Claiming is best-effort itself
        # and never raises.
        _note_download_owner(filename, user_id)
        try:
            affected = playlist_sync.register_download_playlists_on_disk(
                song,
                filename,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=track_order,
                user_id=user_id,
            )
        except Exception:
            logger.exception('Playlist bookkeeping failed for {}', filename)
            affected = set()
        ownership.record_download_traffic(filename, user_id)
        download_dir = Path(downloader.download_dir)
        slskd_dir = slskd_dir_from_downloader(downloader)
        if state.navidrome_index is not None:
            cache_navidrome_song_id(
                state.settings,
                song,
                filename,
                state.navidrome_index,
                download_dir=download_dir,
                slskd_dir=slskd_dir,
            )
        if state.metadata_cache is not None:
            state.metadata_cache.refresh_stored_path(
                filename, download_dir=download_dir, slskd_dir=slskd_dir
            )
        merge_library_listing_file(app_state.library_context(), filename)
        if state.settings.get('cache_cover_art') and state.cover_cache:
            state.cover_cache.refresh_stored_path(
                filename, download_dir=download_dir, slskd_dir=slskd_dir
            )
        return affected

    try:
        affected = await asyncio.to_thread(_record)
    except Exception:
        logger.exception('Could not register {} in the library', filename)
        return
    schedule_music_video(song, filename)
    if refresh_playlists and affected:
        await playlist_sync.schedule_playlist_refresh_after_download(affected)


def _fetch_music_video(song: dict[str, Any], stored: str) -> Optional[str]:
    """Blocking body of :func:`schedule_music_video`; never raises."""

    downloader = state.downloader
    store = state.music_videos
    if downloader is None or store is None:
        return None
    try:
        ctx = app_state.library_context()
        full = locate_library_file(
            stored, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        if full is None:
            return None
        chosen = music_video.valid_video_id(song.get('music_video_id'))
        if chosen:
            video = _fetch_chosen_video(song, stored, full, chosen)
        else:
            video = music_video.fetch_for_track(
                song=song,
                stored=stored,
                full=full,
                downloader=downloader,
                store=store,
                settings=state.settings,
                stored_of=lambda path: library_stored_path(
                    path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
                ),
                resolve_video=lambda video: resolve_library_video(video, ctx),
            )
        if video:
            write_media_files(stored, ask=True)
            return store.get(stored) or video
        return video
    except Exception as exc:
        logger.warning('Could not save the music video of {}: {}', stored, exc)
        return None


def _fetch_chosen_video(
    song: dict[str, Any],
    stored: str,
    full: Path,
    video_id: str,
    *,
    target: str = '',
) -> Optional[str]:
    """Blocking: save the hand-picked video *video_id* for the library
    song *stored* (at *full*), in place of the video *target* names
    (:func:`music_video.fetch_chosen`). Another video is named for what
    its YouTube title says it is (network)."""

    kind = title = ''
    if target:
        title = music_video.youtube_title(video_id)
        kind = (
            music_video.title_kind(
                title, song.get('name'), names=[song.get('artist')]
            )
            if title
            else ''
        )
    ctx = app_state.library_context()
    return music_video.fetch_chosen(
        target=target,
        kind=kind,
        video_title=title,
        video_id=video_id,
        song=song,
        stored=stored,
        full=full,
        downloader=state.downloader,
        store=state.music_videos,
        settings=state.settings,
        stored_of=lambda path: library_stored_path(
            path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        ),
        resolve_video=lambda video: resolve_library_video(video, ctx),
    )


def schedule_music_video(song: dict[str, Any], stored: str) -> bool:
    """Queue the music video of the song just saved at *stored* (one at
    a time, apart from the download queue): the video picked on the
    search page when the song row names one (``music_video_id``), else
    the one looked up with *Download music videos* on - for every
    artist, or the ones the setting names. Whether one was queued."""

    if not stored or state.music_videos is None or 'replace' in song:
        return False
    chosen = music_video.valid_video_id(song.get('music_video_id'))
    if not chosen and not _looks_up_video_for(song):
        return False
    music_video.executor().submit(_fetch_music_video, dict(song), stored)
    return True


def _looks_up_video_for(song: dict[str, Any]) -> bool:
    """Whether a new download of *song* has its music video looked up:
    with *Download music videos* on, and when the setting names artists
    (``music_video_artists``), for one of theirs."""

    settings = state.settings
    return bool(settings.get('download_music_videos')) and (
        music_video.artist_wanted(settings.get('music_video_artists'), song)
    )


async def save_chosen_music_video(
    entry: dict[str, Any], video_id: str, *, target: str = ''
) -> Optional[str]:
    """Save the video *video_id* for the library song *entry* (a listing
    row) - in place of the video it plays, or as *target* says
    (:func:`music_video.fetch_chosen`) - and wait for it: the video's
    library path, ``None`` when YouTube gave no file. Raises what the
    download raised (yt-dlp errors) and :class:`LookupError` when the
    song's file or the video *target* names is gone."""

    stored = str(entry.get('file') or '').replace('\\', '/')
    if state.downloader is None or state.music_videos is None:
        raise LookupError('Music videos are not ready yet')
    ctx = app_state.library_context()
    full = locate_library_file(
        stored, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    )
    if full is None:
        raise LookupError('Song not found in the library')
    song = {
        'name': entry.get('title') or '',
        'artist': entry.get('artist') or '',
        'album': entry.get('album') or '',
        'track_number': entry.get('track_number') or '',
    }
    future = music_video.submit_chosen(
        stored,
        video_id,
        lambda: _fetch_chosen_video(
            song, stored, full, video_id, target=target
        ),
    )
    return await asyncio.wrap_future(future)


def note_chosen_video(
    stored: str, video_id: str, song: dict[str, Any], *, target: str = ''
) -> None:
    """Blocking: the video *video_id* was chosen by hand for the library
    song *stored* (*song*: its listing row) and is saved. Keep it as it
    is: note what its YouTube title says it is (network), so a check
    never lists it; drop the song's pending find, so *Download all*
    doesn't replace it; and mark the song looked up and checked. Another
    of the song's videos (*target*) was noted as it was saved: only its
    media server files are left. Never raises: the video is saved either
    way."""

    store = state.music_videos
    if store is None:
        return
    if target:
        try:
            if store.video_id(stored) == video_id:
                # It took the first place (an official video): a video
                # found and waiting for *Download all* must not replace it.
                store.forget_finds([stored])
        except Exception:
            logger.opt(exception=True).warning(
                'Could not note the added music video of {}', stored
            )
        write_media_files(stored)
        return
    try:
        title = music_video.youtube_title(video_id)
        kind = (
            music_video.title_kind(
                title, song.get('title'), names=[song.get('artist')]
            )
            if title
            else ''
        )
        store.chosen(stored, kind, title)
        store.forget_finds([stored])
        runner = state.upgrade_runner
        if runner is not None:
            runner.db.record_checks(
                [
                    (
                        stored,
                        [
                            library_upgrade.CHECK_VIDEO,
                            library_upgrade.CHECK_VIDEO_TITLE,
                        ],
                    )
                ],
                app_version=runner.deps.version,
            )
    except Exception:
        logger.opt(exception=True).warning(
            'Could not note the chosen music video of {}', stored
        )
    write_media_files(stored, ask=True)


#: One writer at a time: songs sharing a video share its MP4 tags.
_MEDIA_FILES_LOCK = threading.Lock()


def write_media_files(stored: str, *, ask: bool = False) -> str:
    """Blocking: with *Files for media servers* on
    (``music_video_media_files``), write the files media servers read
    next to the library song *stored*'s music video - its ``.nfo`` and
    poster, and the song's tags in the MP4 - after renaming a live or
    lyric video to Plex's name for it (only with the default video name).
    Run whenever the video is saved and whenever the song's tags change;
    what already says so is left alone.

    *ask*: YouTube may be asked for the video's title when nothing has
    said yet what the video is - for a video just saved and by the
    Maintenance run, never on a tag edit (an answer YouTube doesn't give
    would be waited for on every edit). Asked before the files are
    written, so other songs' writes don't wait for it.

    What came of the MP4 tags (``music_video_files.TAGGED``,
    ``NOT_TAGGED``, ``TAG_FAILED``), ``''`` when nothing was written;
    never raises."""

    store = state.music_videos
    if store is None or not state.settings.get('music_video_media_files'):
        return ''
    try:
        if ask:
            _learn_kind(store, stored)
        with _MEDIA_FILES_LOCK:
            return _write_media_files(store, stored)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not write the media server files of {}', stored
        )
        return ''


def _song_file(stored: str) -> Optional[Path]:
    ctx = app_state.library_context()
    return locate_library_file(
        stored, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    )


def _write_media_files(store: Any, stored: str) -> str:
    row = store.saved(stored)
    if row is None:
        return ''
    ctx = app_state.library_context()
    song = _song_file(stored)
    video = resolve_library_video(row['video'], ctx)
    if song is None or video is None:
        return ''
    meta = read_audio_metadata(song)
    artists = [str(a) for a in meta.get('artists') or [] if a]
    info = music_video_files.VideoInfo(
        title=str(meta.get('title') or song.stem),
        artists=tuple(artists or [str(meta.get('artist') or '')]),
        album=str(meta.get('album') or ''),
        year=str(meta.get('year') or '')[:4],
        kind=row['kind'],
        video_id=row['video_id'],
        seconds=0,
        genre=str(meta.get('genre') or ''),
    )
    video = _plex_named(store, stored, video, info.kind, ctx)
    cover = extract_cover_art(song)[0]
    tagged = _write_video_files(store, video, info, cover, row, ctx)
    # The song's other videos (the live one beside the official video)
    # are named for their kind already.
    for extra in store.extras(stored):
        path = resolve_library_video(extra['video'], ctx)
        if path is None:
            continue
        other = dataclasses.replace(
            info, kind=extra['kind'], video_id=extra['video_id']
        )
        if _write_video_files(store, path, other, cover, extra, ctx) == (
            music_video_files.TAG_FAILED
        ):
            tagged = music_video_files.TAG_FAILED
    return tagged


def _write_video_files(
    store: Any,
    video: Path,
    info: Any,
    cover: Optional[bytes],
    row: dict[str, str],
    ctx: Any,
) -> str:
    """*video*'s MP4 tags (and those of its hard links), then its .nfo
    and poster; what came of the tags."""

    tagged = music_video_files.tag_video(
        video, info, cover, links=_shared_with(store, row['video_id'], ctx)
    )
    # After the tags: they change the file the poster is taken from.
    poster, seconds = _poster_of(video, row['crop'])
    music_video_files.write_sidecars(
        video, dataclasses.replace(info, seconds=seconds), poster
    )
    return tagged


def _shared_with(store: Any, video_id: str, ctx: Any) -> list[Path]:
    """The videos other songs saved of *video_id* - hard links to this
    one, when it was shared (:func:`music_video.saved_copy`)."""

    paths = (
        resolve_library_video(row['video'], ctx)
        for row in store.saved_as(video_id)
    )
    return [path for path in paths if path is not None]


def _learn_kind(store: Any, stored: str) -> None:
    """When nothing has said yet what *stored*'s video is, ask YouTube
    for its title and note what it says, as the check would."""

    row = store.saved(stored)
    if row is None or row['kind'] or not row['video_id']:
        return
    title = music_video.youtube_title(row['video_id'])
    if not title:
        return
    song = _song_file(stored)
    meta = read_audio_metadata(song) if song is not None else {}
    kind = music_video.title_kind(
        title, meta.get('title'), names=meta.get('artists') or []
    )
    store.review(stored, kind, title)


def _plex_named(
    store: Any, stored: str, video: Path, kind: str, ctx: Any
) -> Path:
    """*video* under Plex's name for a video of *kind* (``-live``,
    ``-lyrics``), when it carries the default name; its old files for
    media servers go, and the song's row follows."""

    template = music_video.clean_template(
        state.settings.get('music_video_name')
    )
    name = music_video_files.plex_name(video.stem, kind)
    if template != music_video.DEFAULT_NAME or name == video.stem:
        return video
    target = video.with_name(f'{name}{video.suffix}')
    if target.exists() or _named_by_another(store, stored):
        return video
    music_video_files.remove_files(video)
    video.replace(target)
    store.move(
        stored,
        library_stored_path(
            target, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        ),
    )
    logger.info('Music video renamed for Plex: {}', target.name)
    return target


def _named_by_another(store: Any, stored: str) -> bool:
    """Another song's row names the very file *stored*'s does (two songs
    of one name in a folder): renamed, that song would lose its video."""

    video = store.get(stored)
    return any(
        row['video'] == video and row['file'] != stored for row in store.all()
    )


def _poster_of(video: Path, crop: str) -> tuple[Optional[bytes], int]:
    """*video*'s poster (JPEG bytes) and its length in seconds, from the
    poster cache the Videos tab uses; ``(None, 0)`` without one."""

    posters = state.video_posters
    if posters is None:
        return None, 0
    made = posters.poster(video, music_video.parse_crop(crop))
    if made is None:
        return None, 0
    info = posters.info(video) or {}
    return made.read_bytes(), round(float(info.get('duration') or 0))


def global_queue_status() -> dict[str, Any]:
    """The pause switch's status, with a library upgrade still finishing
    its track counted as running. Only an ordinary pause stops that one:
    Focus lets it go on, so there it isn't waited for."""

    status = queue_pause.status()
    runner = state.upgrade_runner
    if queue_pause.paused and runner is not None and runner.busy():
        status['active'] += 1
        status['state'] = 'pausing'
    return status


class _PauseOwner(NamedTuple):
    holding: Callable[[], bool]
    let_go: Callable[[], None]


_pause_owners: dict[str, _PauseOwner] = {}


def register_pause_owner(
    name: str, holding: Callable[[], bool], let_go: Callable[[], None]
) -> None:
    """A feature that pauses the queue by itself. *holding*: the pause is
    its own. *let_go*: it will not resume the queue any more."""

    _pause_owners[name] = _PauseOwner(holding, let_go)


def paused_by_feature() -> bool:
    """Whether a feature, not the user, holds the queue's pause."""

    return any(owner.holding() for owner in _pause_owners.values())


def admin_took_over() -> None:
    """The pause is the user's from now on: no feature lifts it."""

    for owner in _pause_owners.values():
        owner.let_go()


def _disk_guard_lets_go() -> None:
    disk_guard.guard.admin_took_over()


def _slskd_outage_lets_go() -> None:
    slskd_outage.watch.admin_took_over()


register_pause_owner(
    'disk_guard', lambda: disk_guard.guard.holding, _disk_guard_lets_go
)
register_pause_owner(
    'slskd_outage',
    lambda: slskd_outage.watch.paused_by_outage,
    _slskd_outage_lets_go,
)

#: Added to what a guard says when it lets go of the queue while Focus
#: mode (downtify/maintenance/focus.py) still holds normal downloads.
FOCUS_HOLDS = 'Downloads resume when Focus mode ends, unless you paused them.'


class FailureLog:
    """A save that is tried again and again: the first failure is logged
    in full, the next ones at debug level, until one works."""

    def __init__(self, message: str) -> None:
        self._message = message
        self._failing = False

    def failed(self, exc: Exception) -> None:
        if self._failing:
            logger.debug('{}, still: {}', self._message, exc)
            return
        self._failing = True
        logger.opt(exception=exc).error(self._message)

    def worked(self) -> None:
        self._failing = False


_pause_save_lock = threading.Lock()
_pause_save_log = FailureLog('Could not save the queue pause')


def _save_pause(store: PendingDownloads) -> None:
    # The switch as it is now, one write at a time: two quick changes
    # never leave the older one in the database.
    with _pause_save_lock:
        store.set_paused(queue_pause.paused)


async def save_pause() -> bool:
    """Save the ordinary pause as it is now; whether that worked."""

    store = state.pending_downloads
    if store is None:
        return True
    try:
        await asyncio.to_thread(_save_pause, store)
    except Exception as exc:
        _pause_save_log.failed(exc)
        return False
    _pause_save_log.worked()
    return True


async def set_queue_paused(paused: bool) -> dict[str, Any]:
    """Set the ordinary pause, save it and tell everyone. Pausing also
    pauses a running Library upgrade."""

    if paused:
        queue_pause.pause()
        runner = state.upgrade_runner
        if runner is not None and runner.busy():
            runner.pause()
    else:
        queue_pause.resume(
            slots=clamp_parallel_downloads(
                state.settings.get('max_parallel_downloads')
            )
        )
    return await queue_pause_changed()


async def queue_pause_changed() -> dict[str, Any]:
    """Save the ordinary pause as it is now and tell everyone."""

    await save_pause()
    logger.info(
        'Download queue {}', 'paused' if queue_pause.paused else 'resumed'
    )
    await _broadcast_queue_state()
    return global_queue_status()


#: Saved in ``download_queue_state``: the versions of the last start, and
#: when the waits of failing watch songs last started over.
_RETRY_FINGERPRINT_KEY = 'retry_fingerprint'


_RETRY_STARTED_OVER_KEY = 'retry_started_over'


def start_retry_waits_over(reason: str) -> None:
    """Every failing watch song is tried on its watch's next check."""

    moment = retry_backoff.start_over()
    logger.info('Failing watch songs are tried again: {}', reason)
    store = state.pending_downloads
    if store is None:
        return
    try:
        store.set_state_value(_RETRY_STARTED_OVER_KEY, moment.isoformat())
    except Exception:
        logger.exception('Could not save when the retries started over')


def load_retry_waits() -> bool:
    """At startup, before any watch check: when the waits last started
    over. Another Downtify or yt-dlp version than on the last start
    starts them over, and makes the saved failed downloads run again
    (:func:`restore_download_queue`). Whether the version changed."""

    store = state.pending_downloads
    if store is None:
        return False
    try:
        retry_backoff.set_started_over(
            store.state_value(_RETRY_STARTED_OVER_KEY)
        )
        current = retry_backoff.fingerprint()
        saved = store.state_value(_RETRY_FINGERPRINT_KEY)
        if saved == current:
            return False
        store.set_state_value(_RETRY_FINGERPRINT_KEY, current)
    except Exception:
        logger.exception('Could not read the retry state')
        return False
    if saved is None:
        # The first start that keeps it: nothing to compare with.
        return False
    start_retry_waits_over('Downtify or yt-dlp was updated')
    state.retry_failed_after_update = True
    return True


async def restore_download_queue() -> int:
    """Pick the saved queue back up after a restart; how many jobs.

    The pause switch comes back first, so a queue paused before an
    update stays paused. Jobs run with today's settings and provider
    order. Each playlist's M3U/Navidrome playlist is refreshed once its
    rows are done (as a batch does), loose songs one by one. Nothing is
    started in library-only mode: the rows wait for a later start.
    """

    store = state.pending_downloads
    if store is None:
        return 0
    if await asyncio.to_thread(store.paused):
        queue_pause.pause()
    if state.retry_failed_after_update:
        # A new version may download what failed: the saved failed
        # jobs run again, once, as if each was retried.
        state.retry_failed_after_update = False
        requeued = await asyncio.to_thread(store.requeue_failed)
        if requeued:
            logger.info(
                'Download queue: {} failed job(s) retried after the update',
                requeued,
            )
    rows = await asyncio.to_thread(store.rows)
    await _restore_failed_jobs(store, {row.song_id for row in rows})
    if not rows or state.downloader is None:
        return 0
    if library_only.enabled(state.settings):
        logger.info(
            'Library-only mode: {} saved download(s) left for later',
            len(rows),
        )
        return 0
    for row in rows:
        song = row.song
        if not (song.get('song_id') or song.get('url')):
            song['song_id'] = row.song_id
        for uid in row.user_ids or [0]:
            register_job(song, status='queued', user_id=uid)
    logger.info(
        'Download queue: {} unfinished job(s) restored{}',
        len(rows),
        ' (paused)' if queue_pause.paused else '',
    )
    if not queue_pause.paused:
        # Coming back up is a Resume too: the first wave of searches is
        # spread out, and watch checks and the file check wait for it.
        queue_pause.stagger(
            clamp_parallel_downloads(
                state.settings.get('max_parallel_downloads')
            )
        )
    jobs = [state.download_jobs.get(row.song_id) for row in rows]
    app_state.spawn_task(_run_restored_queue(rows, jobs), name='queue-restore')
    return len(rows)


async def _restore_failed_jobs(
    store: PendingDownloads, skip: Collection[str]
) -> int:
    """Put the saved failed jobs back on the queue as failed - with
    their message, for the same accounts - so **Retry failed** still
    works after a restart (#678). They never run on their own."""

    try:
        failed = await asyncio.to_thread(store.failed_rows)
    except Exception:
        logger.exception('Could not read the saved failed downloads')
        return 0
    restored = 0
    for row in failed:
        if row.song_id in skip or row.song_id in state.download_jobs:
            continue
        song = row.song
        if not (song.get('song_id') or song.get('url')):
            song['song_id'] = row.song_id
        song_id = ''
        for uid in row.user_ids or [0]:
            song_id = register_job(song, status='error', user_id=uid)
        job = state.download_jobs.get(song_id)
        if job is None:
            continue
        job['message'] = row.message
        sources = row.options.get('sources')
        job['sources'] = sources if isinstance(sources, list) else []
        if job['sources']:
            job['provider'] = str(job['sources'][-1].get('provider') or '')
        job[SAVED_FAILED] = True
        restored += 1
    if restored:
        logger.info('Download queue: {} failed job(s) restored', restored)
    return restored


async def run_queue_workers(
    count: int, work: Callable[[int], Awaitable[None]]
) -> None:
    """Take rows in order without creating a task and a lock per song.

    The shared download semaphore still limits simultaneous batches,
    watches and single downloads together.
    """
    await queue_pause.wait()
    limit = clamp_parallel_downloads(
        state.settings.get('max_parallel_downloads')
    )
    indices = iter(range(count))

    async def worker() -> None:
        for index in indices:
            await queue_pause.wait()
            await work(index)

    async with asyncio.TaskGroup() as group:
        for _ in range(min(count, limit)):
            group.create_task(worker())


async def _run_restored_queue(
    rows: list[PendingDownload], jobs: list[Optional[dict[str, Any]]]
) -> None:
    # One pool for the entire saved queue, even with thousands of playlists.
    def name(row: PendingDownload) -> str:
        return str(row.options.get('playlist_name') or '')

    remaining = Counter(map(name, rows))
    changed: set[str] = set()

    async def _one(index: int) -> None:
        row = rows[index]
        playlist_name = name(row)
        options = row.options
        try:
            if state.download_jobs.get(row.song_id) is not jobs[index]:
                return
            filename = await run_download(
                row.song,
                row.song_id,
                subdir=options.get('subdir') or None,
                delay_seconds=float(options.get('delay_seconds') or 0),
                playlist_name=playlist_name or None,
                spotify_playlist_id=options.get('spotify_playlist_id') or None,
                track_order=int(options.get('track_order') or 0),
                refresh_playlists=not playlist_name,
                user_id=row.user_ids[0] if row.user_ids else 0,
                pending_saved=True,
            )
            if filename and playlist_name:
                changed.add(playlist_name)
        except Exception:
            # Already marked failed on the queue (and logged).
            pass
        finally:
            remaining[playlist_name] -= 1
            if not remaining[playlist_name] and playlist_name in changed:
                await playlist_sync.schedule_playlist_refresh_after_download(
                    {playlist_name}, wait=True
                )

    await run_queue_workers(len(rows), _one)
