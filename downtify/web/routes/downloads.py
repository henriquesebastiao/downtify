"""HTTP routes: downloads.

* ``POST /api/download/url`` (optional JSON body: resolved Spotify row so
  ``track_number`` / ``album_track_total`` survive re-fetch by URL; a
  ``"source": "deezer"`` body is taken as-is instead, see
  ``_song_from_download_request``)
* ``POST /api/download/batch`` (JSON body ``{songs, playlist_url,
  generate_m3u}``; instead of ``playlist_url`` a caller may pass an
  explicit ``playlist_name`` and ``cover_url`` - e.g. an artist's top
  songs selection, which isn't backed by a real playlist id; a Deezer
  ``playlist_url`` gets the same per-playlist folder, M3U and cover as a
  Spotify/YouTube Music one, but isn't tracked as a resumable batch;
  ``as_album: true`` saves the playlist as one album - see
  ``album_artist.as_playlist_album``)
  * ``skip_if_in_library: true`` (``/url`` body, ``/batch`` body, ``/album``
  query) leaves out songs the library already has and reports them as
  ``already_in_library`` - see ``downtify/library/match.py``
* ``POST /api/download/album`` (YouTube Music album/browse URL only;
  downloads every track from one shared, already-resolved tracklist so
  metadata stays consistent across the whole release; ``wait=false``
  queues the tracks and answers at once with their job ids)
* ``POST /api/download/csv`` (import a library-export CSV from Soundiiz,
  TuneMyMusic, Exportify, etc.; JSON body ``{csv, playlist_name,
  generate_m3u}`` - the raw CSV text, read client-side, not a multipart
  upload)
* ``GET  /api/music-video`` (``?file=`` a library song: ``{video,
  url}`` for its saved music video, ``404`` when it has none) and ``GET
  /api/music-video/file`` (``?file=``: that video, seekable) - see
  ``downtify/downloads/music_video.py``
"""

from __future__ import annotations

import asyncio
import mimetypes
import uuid
from typing import (
    Any,
    Optional,
)
from urllib.parse import urlencode

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    Request,
)
from fastapi.responses import FileResponse
from loguru import logger

from downtify.auth.storage_quota import (
    QUOTA_STATUS_CODE,
    QuotaExceededError,
)
from downtify.downloads import music_video
from downtify.downloads.downloader import (
    NoAudioMatchError,
    TrackTooLongError,
)
from downtify.library import csv_import as library_import
from downtify.library.catalog import (
    resolve_library_file,
    resolve_library_video,
)
from downtify.monitor.core import (
    SOURCE_SPOTIFY,
    parse_playlist_url,
)
from downtify.services import activity as activity_service
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.services import library as library_service
from downtify.services import playlist_sync, quota
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.sources import providers
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.get('/api/music-video')
def get_music_video(
    request: Request, file: str = Query(...)
) -> dict[str, Any]:
    """The music video saved for the library song *file*: ``{video,
    url, crop}`` (``url`` streams it; ``crop`` is the picture's box when
    black bars are burnt into it, else ``null``), ``404`` when it has
    none. A video saved before its bars were measured is measured now."""

    store = state.music_videos
    ctx = app_state.library_context()
    if store is None or resolve_library_file(file, ctx) is None:
        raise HTTPException(status_code=404, detail='No music video')
    video = store.get(file)
    full = resolve_library_video(video, ctx) if video else None
    if full is None:
        raise HTTPException(status_code=404, detail='No music video')
    crop = store.crop(file)
    if not crop:
        crop = music_video.format_crop(music_video.detect_crop(full))
        store.set_crop(file, crop)
    return {
        'video': video,
        'url': '/api/music-video/file?' + urlencode({'file': file}),
        'crop': music_video.parse_crop(crop),
    }


@router.get('/api/music-video/file')
def stream_music_video(file: str = Query(...)) -> FileResponse:
    """The music video of the library song *file* (seekable)."""

    store = state.music_videos
    ctx = app_state.library_context()
    video = store.get(file) if store is not None else None
    full = resolve_library_video(video, ctx) if video else None
    if full is None or resolve_library_file(file, ctx) is None:
        raise HTTPException(status_code=404, detail='No music video')
    return FileResponse(
        full,
        media_type=mimetypes.guess_type(str(full))[0] or 'video/mp4',
    )


@router.post('/api/download/url')
async def download_endpoint(
    request: Request,
    url: str = Query(...),
    client_id: str = Query(''),
    client_hints: Optional[dict[str, Any]] = Body(None),
):
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    skip_owned = (
        isinstance(client_hints, dict)
        and client_hints.get('skip_if_in_library') is True
    )
    if not skip_owned:
        # Out of space: say so before resolving anything.
        await quota.ensure_storage_quota(request)
    # Spotify/YouTube Music network calls: off the event loop, or every
    # other request and WebSocket stalls until they return.
    song = await asyncio.to_thread(
        download_service.song_from_download_request, url, client_hints
    )
    if skip_owned:
        _wanted, owned = await asyncio.to_thread(_split_owned, request, [song])
        if owned:
            return {
                'status': download_service.ALREADY_IN_LIBRARY,
                'filename': owned[0]['filename'],
                'match': owned[0]['match'],
            }
        await quota.ensure_storage_quota(request)
    # A retried track from a playlist carries its playlist in the hints,
    # so it lands in that playlist's folder and catalog.
    pl_ctx = await asyncio.to_thread(
        playlist_sync.playlist_context_from_hints, client_hints
    )
    logger.debug(
        'download/url: url={} body={} track_number={!r} year={!r} '
        'release_date={!r} playlist={!r}',
        url[:140],
        'json' if isinstance(client_hints, dict) else 'none',
        song.get('track_number'),
        song.get('year'),
        song.get('release_date'),
        pl_ctx.get('playlist_name'),
    )
    user_id = deps.request_user_id(request)
    # Waiting until it has a download slot, like a batch's rows: a retry
    # lands in Waiting, not In progress (issue #678).
    song_id = download_service.register_job(
        song, status='queued', user_id=user_id
    )
    await activity_service.log_activity(
        request,
        'download',
        activity_service.song_label(song) or url[:200],
        {'url': url[:500]},
    )

    try:
        filename = await download_service.run_download(
            song,
            song_id,
            subdir=pl_ctx.get('subdir'),
            playlist_name=pl_ctx.get('playlist_name'),
            spotify_playlist_id=pl_ctx.get('spotify_playlist_id'),
            track_order=int(pl_ctx.get('track_order') or 0),
            user_id=user_id,
        )
    except NoAudioMatchError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TrackTooLongError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=QUOTA_STATUS_CODE, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return filename


@router.post('/api/download/batch')
async def download_batch_endpoint(request: Request) -> dict[str, Any]:
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail='Invalid JSON') from exc

    songs = payload.get('songs') or []
    if not isinstance(songs, list) or not songs:
        raise HTTPException(
            status_code=400, detail='songs must be a non-empty list'
        )
    owned: list[dict[str, Any]] = []
    if payload.get('skip_if_in_library') is True:
        songs, owned = await asyncio.to_thread(_split_owned, request, songs)
        if not songs:
            return {
                'job_ids': [],
                'count': 0,
                download_service.ALREADY_IN_LIBRARY: owned,
            }
    await quota.ensure_storage_quota(request)
    playlist_url = str(payload.get('playlist_url') or '')
    generate_m3u = bool(payload.get('generate_m3u', True))
    # No real Spotify/YouTube Music playlist id backs this batch (e.g. an
    # artist's top songs) - the caller names the playlist and its cover
    # directly instead of us deriving them from playlist_url.
    playlist_name = str(payload.get('playlist_name') or '') or None
    cover_url = str(payload.get('cover_url') or '') or None
    # Save the playlist as one album (see album_artist.as_playlist_album).
    as_album = payload.get('as_album') is True
    first_song = next((s for s in songs if isinstance(s, dict)), {})
    await activity_service.log_activity(
        request,
        'download',
        playlist_name
        or str(first_song.get('album_name') or '')
        or activity_service.song_label(first_song),
        {'songs': len(songs), 'url': playlist_url[:500]},
    )

    # A Spotify playlist download is tracked as a playlist batch, so an
    # incomplete one can be finished later (see /api/playlists/incomplete).
    batch_id: Optional[int] = None
    target = parse_playlist_url(playlist_url) if playlist_url else None
    if (
        target is not None
        and target[0] == SOURCE_SPOTIFY
        and state.playlist_batch_store is not None
    ):
        first = next((s for s in songs if isinstance(s, dict)), {})
        batch_user_id = deps.request_user_id(request)
        batch_id = await asyncio.to_thread(
            state.playlist_batch_store.start_batch,
            target[1],
            str(first.get('album_name') or '').strip() or target[1],
            playlist_url,
            len(songs),
            user_id=batch_user_id,
        )

    result = await batch_jobs.submit_playlist_batch(
        songs,
        playlist_url,
        generate_m3u=generate_m3u,
        batch_id=batch_id,
        playlist_name=playlist_name,
        cover_url=cover_url,
        user_id=deps.request_user_id(request),
        as_album=as_album,
    )
    if payload.get('skip_if_in_library') is True:
        result[download_service.ALREADY_IN_LIBRARY] = owned
    return result


def _scope_csv_song_ids(songs: list[dict[str, Any]]) -> None:
    """Replace per-file ``csv:N`` ids with ids unique to this import.

    ``parse_library_csv`` numbers from zero on every call. Two imports
    would otherwise share ``csv:0`` and overwrite one ``download_jobs``
    entry. The token is only a queue key; it is not a Spotify track id.
    """
    token = uuid.uuid4().hex[:12]
    for index, song in enumerate(songs):
        song['song_id'] = f'csv:{token}:{index}'


@router.post('/api/download/csv')
async def download_csv_endpoint(request: Request) -> dict[str, Any]:
    """Import a library-export CSV (Soundiiz, TuneMyMusic, Exportify, ...).

    Body: ``{"csv": "<raw file text>", "playlist_name": "...",
    "generate_m3u": true}``. The CSV is read client-side and sent as
    plain text in the JSON body rather than as a multipart upload, to
    match every other endpoint here and avoid an extra dependency.

    Each row is resolved the same way a free-text search would be, via
    :func:`providers.find_match` inside :meth:`Downloader.download` -
    there is no Spotify/YouTube URL per row, only a title, artist, and
    album when the CSV has it.
    """
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    await quota.ensure_storage_quota(request)

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail='Invalid JSON') from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail='Invalid payload')

    csv_text = payload.get('csv')
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise HTTPException(
            status_code=400, detail='csv must be a non-empty string'
        )

    try:
        songs = await asyncio.to_thread(
            library_import.parse_library_csv, csv_text
        )
    except library_import.LibraryCsvError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    playlist_name = (
        str(payload.get('playlist_name') or '').strip() or 'Imported Library'
    )
    generate_m3u = bool(payload.get('generate_m3u', True))
    # Parser ids restart at csv:0 on every file. The queue is keyed by
    # song_id, so a second import would replace the first import's jobs
    # and the badge /queue tabs would count the longer file only.
    _scope_csv_song_ids(songs)

    user_id = deps.request_user_id(request)
    job_ids: list[str] = []
    for song in songs:
        song_id = download_service.register_job(
            song, status='queued', user_id=user_id
        )
        job_ids.append(song_id)

    # Same single reload as _submit_playlist_batch. The rows are already
    # in download_jobs; clients fetch them with GET /api/queue.
    await state.connections.broadcast({'type': 'queue_reload'})

    task = app_state.spawn_task(
        batch_jobs.process_batch(
            songs,
            job_ids,
            '',
            generate_m3u,
            playlist_name=playlist_name,
            user_id=user_id,
        ),
        name='csv-batch',
    )

    def _log_batch_failure(t: asyncio.Task) -> None:
        if t.cancelled():
            return
        exc = t.exception()
        if exc is not None:
            logger.opt(exception=exc).error('CSV batch processing crashed')

    task.add_done_callback(_log_batch_failure)
    return {
        'job_ids': job_ids,
        'count': len(job_ids),
        'playlist_name': playlist_name,
    }


def _songs_for_album_download(url: str) -> list[dict[str, Any]]:
    youtube_parsed = providers.parse_youtube_url(url)
    if youtube_parsed is None or youtube_parsed[0] != 'album':
        raise HTTPException(
            status_code=400,
            detail='Only YouTube Music album/browse URLs are supported here',
        )
    _, browse_id = youtube_parsed
    songs = providers.album_tracks_from_browse_id(browse_id)
    if not songs:
        raise HTTPException(
            status_code=404, detail='Album not found or has no tracks'
        )
    return songs


@router.post('/api/download/album')
async def download_album_endpoint(
    request: Request,
    url: str = Query(...),
    wait: bool = Query(True),
    skip_if_in_library: bool = Query(False),
) -> dict[str, Any]:
    """Download every track of a YouTube Music album/browse URL.

    Unlike ``POST /api/download/url`` (which only accepts a single video URL
    and therefore re-resolves catalog metadata independently, per track),
    this resolves the album's full tracklist once via
    :func:`providers.album_tracks_from_browse_id` and downloads each track
    using that shared, already-consistent metadata (track number, album
    name/artist, cover, year). This matters for compilations/"best of"
    albums, whose tracks would otherwise be re-matched one video at a time
    and can drift to their original, differently-tagged source album.

    Returns a mapping of ``song_id -> downloaded filename`` for every track
    that downloaded successfully (failed tracks are omitted, not raised).

    With ``wait=false`` it queues one job per track and answers at once:
    ``{album, album_artist, track_count, job_ids}``, progress then being
    ``GET /api/queue``'s. ``skip_if_in_library`` leaves out the tracks
    the library already has (issue #636): listed under
    ``already_in_library`` with ``wait=false``, mapped to their existing
    file otherwise.
    """
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    await quota.ensure_storage_quota(request)

    songs = await asyncio.to_thread(_songs_for_album_download, url)
    first_song = songs[0] if songs else {}
    await activity_service.log_activity(
        request,
        'download',
        str(first_song.get('album_name') or '') or url[:200],
        {'songs': len(songs), 'url': url[:500]},
    )
    total = len(songs)
    owned: list[dict[str, Any]] = []
    # ``is``: called directly (tests), the defaults are Query objects.
    skip = skip_if_in_library is True
    if skip:
        songs, owned = await asyncio.to_thread(_split_owned, request, songs)
    if wait is False:
        queued = (
            await batch_jobs.submit_playlist_batch(
                songs,
                '',
                generate_m3u=False,
                user_id=deps.request_user_id(request),
            )
            if songs
            else {'job_ids': []}
        )
        return {
            'album': str(first_song.get('album_name') or ''),
            'album_artist': str(
                first_song.get('album_artist')
                or first_song.get('artist')
                or ''
            ),
            'track_count': total,
            'job_ids': queued['job_ids'],
            **({download_service.ALREADY_IN_LIBRARY: owned} if skip else {}),
        }
    # See _process_batch: only meaningful when there's a "next" track to
    # wait for, so a single-track album never waits around for nothing.
    delay_seconds = (
        state.settings.get('download_delay_seconds', 0)
        if len(songs) > 1
        else 0
    )

    user_id = deps.request_user_id(request)

    async def _one(song: dict[str, Any]) -> tuple[str, Optional[str]]:
        song_id = str(song.get('song_id') or '')
        if not song_id:
            return '', None
        job_id = download_service.register_job(
            song, status='downloading', user_id=user_id
        )
        try:
            filename = await download_service.run_download(
                song, job_id, delay_seconds=delay_seconds, user_id=user_id
            )
        except Exception:
            logger.exception('Album track download failed for {}', song_id)
            return song_id, None
        return song_id, filename

    results = await asyncio.gather(*(_one(song) for song in songs))
    done = {
        song_id: filename
        for song_id, filename in results
        if song_id and filename
    }
    for item in owned:
        if item['song_id']:
            done[item['song_id']] = item['filename']
    return done


def _split_owned(
    request: Request, songs: list[Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """*songs* the library doesn't have yet, and an ``already_in_library``
    report for each it has: ``{input_index, song_id, filename, match}``
    (``skip_if_in_library``, issue #636)."""

    matcher = library_service.library_matcher(request, songs)
    wanted: list[dict[str, Any]] = []
    owned: list[dict[str, Any]] = []
    for index, song in enumerate(songs):
        if not isinstance(song, dict):
            continue
        hit = matcher.match(song)
        if hit is None:
            wanted.append(song)
            continue
        row, how = hit
        owned.append({
            'input_index': index,
            'song_id': str(song.get('song_id') or ''),
            'filename': str(row.get('file') or ''),
            'match': how,
        })
    return wanted, owned
