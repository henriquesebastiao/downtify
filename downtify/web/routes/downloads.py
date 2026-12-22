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
  url, crop, video_id}`` for its saved music video, ``404`` when it has
  none) and ``GET /api/music-video/file`` (``?file=``: that video,
  seekable) - see ``downtify/downloads/music_video.py``
* ``GET  /api/music-videos`` (the Library's Videos tab: every saved
  music video whose song the caller can see, most recently added first,
  as ``{videos: [{file, video, video_id, added_at, url, poster,
  duration, width, height, crop, song}]}`` - ``song`` is the song's
  library row, ``duration``/``width``/``height`` are ``null`` until the
  poster was made) and ``GET /api/music-video/poster`` (``?file=`` a
  library song: a JPEG taken from its video, made on first ask)
* ``GET  /api/music-video/search`` (``?query=&limit=``: YouTube Music's
  video results as ``[{video_id, title, song_title, artists,
  song_artists, duration, duration_seconds, thumbnail_url, official,
  views, url, library}]`` (``artists`` uploaded it, ``song_artists``
  sing it - a fan's upload names them in its title);
  ``library`` is the library song the video belongs to - ``{file,
  title, artist, has_video, saved}``, ``saved`` when this very video is
  the one saved for it - or ``null``)
* ``GET  /api/music-video/preview`` (``?video_id=&duration=``: a small
  MP4 of that video, fetched once into ``/data/video_preview_cache`` and
  served seekable, like ``/api/stream/file``)
* ``GET  /api/music-video/song`` (``?title=&artist=&duration=`` of a
  video: the song row to download it with, carrying ``music_video_id``
  when ``video_id`` is given - the video is saved next to the song once
  the song is downloaded; ``404`` when YouTube Music has no such song)
* ``GET  /api/music-video/choices`` (``?file=&query=``: the videos the
  "Choose music video" dialog offers for the library song ``file`` -
  YouTube Music's search for ``query``, by default the song's artist
  and title, or the one video a pasted link names; ``{song, choices}``,
  each choice a search card with ``kind``, ``note`` (why it may not be
  the song's video) and ``saved``; ``400`` for a link that names no
  single video, ``404`` for a song the caller can't see)
* ``POST /api/music-video/download`` (body ``{video_id, file}``: save
  that video as the music video of the library song ``file``, replacing
  the one it had - only admins replace one - and answer once it is
  saved: ``{file, video, video_id}``; a video chosen by hand is kept as
  it is: a check never lists it, and a lookup doesn't replace it)
"""

from __future__ import annotations

import asyncio
import functools
import mimetypes
import re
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
from downtify.downloads import music_video, music_video_files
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
from downtify.player import stream
from downtify.services import access, ownership, playlist_sync, quota
from downtify.services import activity as activity_service
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.services import library as library_service
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.sources import providers
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


def _other_videos(
    store: Any, file: str, ctx: Any, *, posters: bool = False
) -> list[dict[str, Any]]:
    """The song *file*'s other videos whose files are there (the live one
    its official video took the place of, more added by hand): ``{video,
    kind, label, video_title, url, crop, video_id}`` - *label* tells two
    of a kind apart (the concert) - and ``poster`` with *posters*."""

    others: list[dict[str, Any]] = []
    for extra in store.extras(file):
        if resolve_library_video(extra['video'], ctx) is None:
            continue
        query = {'file': file, 'video': extra['video']}
        other: dict[str, Any] = {
            'video': extra['video'],
            'kind': extra['kind'],
            'label': music_video_files.describe(extra['video_title']),
            'video_title': extra['video_title'],
            'url': '/api/music-video/file?' + urlencode(query),
            'crop': music_video.parse_crop(extra['crop']),
            'video_id': extra['video_id'],
        }
        if posters:
            version = extra['video_id'] or extra['added_at']
            other['poster'] = '/api/music-video/poster?' + urlencode({
                **query,
                'v': version,
            })
        others.append(other)
    return others


def _other_of(
    store: Any, file: str, kind: str, video: str
) -> Optional[dict[str, str]]:
    """The song *file*'s other video *video* (a library path), else its
    first of *kind*; ``None`` for one it doesn't have."""

    if video:
        key = video.strip().replace('\\', '/')
        return next(
            (row for row in store.extras(file) if row['video'] == key), None
        )
    return next(
        (row for row in store.extras(file) if row['kind'] == kind), None
    )


def _video_of(
    store: Any, file: str, kind: str, video: str = ''
) -> Optional[str]:
    """The library path of the song *file*'s video: its other video
    *video* or of *kind* (:func:`_other_of`), else the one it plays."""

    if store is None:
        return None
    if not kind and not video:
        return store.get(file)
    other = _other_of(store, file, kind, video)
    return other['video'] if other else None


@router.get('/api/music-video')
def get_music_video(
    request: Request, file: str = Query(...)
) -> dict[str, Any]:
    """The music video saved for the library song *file*: ``{video,
    url, crop, video_id, kind, others}`` (``url`` streams it; ``crop`` is
    the picture's box when black bars are burnt into it, else ``null``;
    ``kind`` what a check found it is, ``''`` before one; ``others`` the
    song's other videos, as the live one beside its official video:
    ``{kind, url, crop, video_id}``), ``404`` when it has none. A video
    saved before its bars were measured is measured now."""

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
    saved = store.saved(file) or {}
    return {
        'video': video,
        'url': '/api/music-video/file?' + urlencode({'file': file}),
        'crop': music_video.parse_crop(crop),
        'video_id': store.video_id(file) or '',
        'kind': saved.get('kind', ''),
        'others': _other_videos(store, file, ctx),
    }


@router.get('/api/music-video/file')
def stream_music_video(
    file: str = Query(...), kind: str = '', video: str = ''
) -> FileResponse:
    """The music video of the library song *file* (seekable); with
    *video* (a library path, ``others`` of ``GET /api/music-video``) that
    other video of the song's, with *kind* its first of that kind."""

    store = state.music_videos
    ctx = app_state.library_context()
    video = _video_of(store, file, kind, video)
    full = resolve_library_video(video, ctx) if video else None
    if full is None or resolve_library_file(file, ctx) is None:
        raise HTTPException(status_code=404, detail='No music video')
    return FileResponse(
        full,
        media_type=mimetypes.guess_type(str(full))[0] or 'video/mp4',
    )


def _saved_videos(request: Request) -> list[dict[str, Any]]:
    store = state.music_videos
    posters = state.video_posters
    if store is None:
        return []
    ctx = app_state.library_context()
    songs = {
        str(entry.get('file') or '').replace('\\', '/'): entry
        for entry in access.entries_for_request(request)
    }
    videos: list[dict[str, Any]] = []
    to_warm: list[tuple[Any, Optional[dict[str, int]]]] = []
    with_others = {row['file'] for row in store.all_extras()}
    for row in store.all():
        song = songs.get(row['file'])
        full = resolve_library_video(row['video'], ctx) if song else None
        if full is None:
            continue
        info = (posters.info(full) if posters is not None else None) or {}
        crop = music_video.parse_crop(row['crop'])
        if not info:
            to_warm.append((full, crop))
        query = {'file': row['file']}
        version = row['video_id'] or row['added_at']
        videos.append({
            **row,
            'crop': crop,
            'url': '/api/music-video/file?' + urlencode(query),
            'poster': '/api/music-video/poster?'
            + urlencode({**query, 'v': version}),
            'duration': info.get('duration'),
            'width': info.get('width'),
            'height': info.get('height'),
            'song': song,
            'others': _other_videos(store, row['file'], ctx, posters=True)
            if row['file'] in with_others
            else [],
        })
    if posters is not None and to_warm:
        posters.warm(to_warm)
    return videos


@router.get('/api/music-videos')
async def list_music_videos(request: Request) -> dict[str, Any]:
    """Every saved music video whose song *request* may see, the most
    recently added first (the Library's Videos tab)."""

    return {'videos': await asyncio.to_thread(_saved_videos, request)}


@router.get('/api/music-video/poster')
async def music_video_poster(
    file: str = Query(...),
    v: str = Query(''),
    kind: str = '',
    video: str = '',
) -> FileResponse:
    """A picture of the library song *file*'s music video (JPEG), taken
    from the video itself the first time; with *video* or *kind*, of that
    other video of the song's (as :func:`stream_music_video`). ``404``
    when the song has no such video or ffmpeg couldn't take one. *v*
    only tells versions apart in the browser's cache."""

    store = state.music_videos
    posters = state.video_posters
    ctx = app_state.library_context()
    path = _video_of(store, file, kind, video)
    full = resolve_library_video(path, ctx) if path else None
    if full is None or posters is None:
        raise HTTPException(status_code=404, detail='No music video')
    other = _other_of(store, file, kind, video) if kind or video else None
    crop = music_video.parse_crop(other['crop'] if other else store.crop(file))
    poster = await asyncio.to_thread(posters.poster, full, crop)
    if poster is None:
        raise HTTPException(status_code=404, detail='No poster')
    headers = {'Cache-Control': 'private, max-age=604800'} if v else {}
    return FileResponse(poster, media_type='image/jpeg', headers=headers)


def _video_library_row(
    matcher: Any, card: dict[str, Any]
) -> Optional[dict[str, Any]]:
    """The library song the video *card* belongs to, as the search
    result's ``library``: the video's own upload first (a song downloaded
    from it), then title + each credited artist."""

    store = state.music_videos
    tries = [{'youtube_id': card['video_id']}] + [
        {'title': card['song_title'], 'artist': artist}
        for artist in card['song_artists'] or ['']
    ]
    for wanted in tries:
        hit = matcher.match(wanted)
        if hit is None:
            continue
        row = hit[0]
        file = str(row.get('file') or '')
        saved_id = store.video_id(file) if store is not None else None
        return {
            'file': file,
            'title': str(row.get('title') or ''),
            'artist': str(row.get('artist') or ''),
            'has_video': saved_id is not None,
            'saved': bool(saved_id) and saved_id == card['video_id'],
        }
    return None


def _video_search(
    request: Request, query: str, limit: int
) -> list[dict[str, Any]]:
    cards = music_video.search_videos(query, limit=limit)
    if not cards:
        return []
    matcher = library_service.library_matcher(
        request, [{'youtube_id': c['video_id']} for c in cards]
    )
    return [
        {**card, 'library': _video_library_row(matcher, card)}
        for card in cards
    ]


@router.get('/api/music-video/search')
async def search_music_videos(
    request: Request,
    query: str = Query(''),
    limit: int = Query(12, ge=1, le=30),
) -> list[dict[str, Any]]:
    """YouTube Music's music videos for *query*, each with the library
    song it belongs to (see the module docstring)."""

    if not query.strip():
        return []
    return await asyncio.to_thread(_video_search, request, query, limit)


@router.get('/api/music-video/preview')
async def preview_music_video(
    request: Request,
    video_id: str = Query(..., min_length=1, max_length=64),
    duration: float = Query(0, ge=0),
) -> FileResponse:
    """A small MP4 of the YouTube video *video_id*, to watch before
    saving it: fetched once into the preview cache, then served from
    disk with seeking. ``400`` for a malformed id or a video past the
    length limit (Settings > Downloads), ``503`` when YouTube can't
    provide it."""

    vid = music_video.valid_video_id(video_id)
    if not vid:
        raise HTTPException(status_code=400, detail='Not a YouTube video id')
    limit = app_state.max_track_duration_seconds()
    if limit and duration > limit:
        raise HTTPException(
            status_code=400, detail=stream.too_long_detail(limit)
        )
    cache = state.video_preview_cache
    if cache is None:
        raise HTTPException(
            status_code=503, detail='Video previews are not ready yet'
        )
    cookies = stream.resolve_cookies_file(state.cookies_store)
    was_cached = await asyncio.to_thread(cache.cached_path, vid) is not None
    try:
        path = await cache.get(vid, cookies_file=cookies, max_seconds=limit)
    except TrackTooLongError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not was_cached:
        ownership.record_stream_fetch_traffic(
            path, deps.request_user_id(request)
        )
    return FileResponse(
        str(path),
        media_type=stream.media_type_for(path, video=True),
        filename=f'{vid}{path.suffix}',
    )


@router.get('/api/music-video/song')
async def music_video_song(
    title: str = Query(..., min_length=1, max_length=300),
    artist: list[str] = Query(default=[]),
    duration: float = Query(0, ge=0),
    video_id: str = Query(''),
) -> dict[str, Any]:
    """The song a music video belongs to, as a row ``POST
    /api/download/url`` takes; with *video_id*, the row carries it as
    ``music_video_id``, so the video is saved next to the song once the
    song is downloaded. ``404`` when YouTube Music has no such song."""

    artists = [a.strip() for a in artist if a and a.strip()][:5]
    song = await asyncio.to_thread(
        music_video.find_song, title, artists, duration or None
    )
    if song is None:
        raise HTTPException(
            status_code=404, detail='No song matches this music video'
        )
    row: dict[str, Any] = {**song, 'download_by_metadata': True}
    chosen = music_video.valid_video_id(video_id)
    if chosen:
        row['music_video_id'] = chosen
    return row


# Text that is a link (to search for it would find nothing useful).
_LINK_RE = re.compile(r'^\s*(?:https?://|www\.)|\.(?:com|be)/', re.I)


def _choices(entry: dict[str, Any], query: str) -> dict[str, Any]:
    """Blocking body of :func:`music_video_choices`."""

    store = state.music_videos
    stored = str(entry.get('file') or '')
    saved_id = (store.video_id(stored) if store is not None else '') or ''
    videos = _song_videos(store, stored)
    saved_ids = {row['video_id'] for row in videos if row['video_id']}
    song = {
        'file': stored,
        'title': str(entry.get('title') or ''),
        'artist': str(entry.get('artist') or ''),
        'album': str(entry.get('album') or ''),
        'duration': entry.get('duration') or 0,
        'video_id': saved_id,
    }
    linked = music_video.video_id_from_link(query)
    if linked:
        cards = [music_video.link_card(linked)]
    elif _LINK_RE.search(query):
        raise HTTPException(
            status_code=400, detail='That link is not a YouTube video'
        )
    else:
        cards = music_video.search_videos(
            query or music_video.search_query(song), limit=12
        )
    return {
        'song': song,
        'choices': [
            {
                **card,
                **music_video.judge_choice(card, song),
                'saved': card['video_id'] in saved_ids,
            }
            for card in cards
        ],
        'videos': videos,
    }


def _song_videos(store: Any, stored: str) -> list[dict[str, Any]]:
    """The song *stored*'s videos, the one it plays first: ``{video,
    video_id, kind, label, video_title, playing}`` (*label*: the concert
    that tells two of a kind apart) - what a choice can take the place
    of."""

    if store is None:
        return []
    playing = store.saved(stored)
    rows = [playing] if playing else []
    rows += store.extras(stored)
    return [
        {
            'video': row['video'],
            'video_id': row['video_id'],
            'kind': row['kind'] or music_video.KIND_VIDEO,
            'label': music_video_files.describe(row['video_title']),
            'video_title': row['video_title'],
            'playing': row is playing,
        }
        for row in rows
    ]


@router.get('/api/music-video/choices')
async def music_video_choices(
    request: Request,
    file: str = Query(..., min_length=1),
    query: str = Query('', max_length=500),
) -> dict[str, Any]:
    """The videos to choose the library song *file*'s music video from
    (see the module docstring)."""

    entry = await asyncio.to_thread(_visible_entry, request, file)
    if entry is None:
        raise HTTPException(status_code=404, detail='Song not found')
    return await asyncio.to_thread(_choices, entry, query.strip())


def _visible_entry(request: Request, file: str) -> Optional[dict[str, Any]]:
    key = str(file or '').strip().replace('\\', '/')
    for entry in access.entries_for_request(request):
        if str(entry.get('file') or '').replace('\\', '/') == key:
            return entry
    return None


@router.post('/api/music-video/download')
async def download_music_video(request: Request) -> dict[str, Any]:
    """Save the video ``video_id`` for the library song ``file`` (JSON
    body) and answer once it is saved: ``{file, video, video_id,
    target}``. ``target`` says where it goes: ``''`` in place of the
    video the song plays, ``'add'`` beside the song's videos, or the
    library path of one of its other videos (``videos`` of the choices)
    to replace that one (``400`` for any other). Replacing or adding to
    a song's videos is for admins (``403`` otherwise); ``404`` for a
    song the caller can't see, ``502`` when YouTube gave no video."""

    payload = await deps.json_object(request)
    vid = music_video.valid_video_id(payload.get('video_id'))
    if not vid:
        raise HTTPException(status_code=400, detail='Not a YouTube video id')
    store = state.music_videos
    if state.downloader is None or store is None:
        raise HTTPException(status_code=503, detail='Downloader not ready')
    file = str(payload.get('file') or '').strip()
    entry = (
        await asyncio.to_thread(_visible_entry, request, file)
        if file
        else None
    )
    if entry is None:
        raise HTTPException(status_code=404, detail='Song not found')
    stored = str(entry.get('file') or '')
    target = str(payload.get('target') or '').strip()
    saved_id = await asyncio.to_thread(store.video_id, stored)
    if target not in {'', music_video.ADD_VIDEO}:
        others = await asyncio.to_thread(store.extras, stored)
        if target not in {row['video'] for row in others}:
            raise HTTPException(
                status_code=400, detail='Not one of the song’s videos'
            )
    if (
        saved_id is not None
        and (target or saved_id != vid)
        and not deps.request_is_admin(request)
    ):
        raise HTTPException(
            status_code=403,
            detail="Only an admin can replace a song's music video",
        )
    await quota.ensure_storage_quota(request)
    label = activity_service.song_label({
        'name': entry.get('title') or '',
        'artists': [entry.get('artist')] if entry.get('artist') else [],
    })
    await activity_service.log_activity(
        request,
        'download',
        f'{label or stored[:200]} (music video)',
        {'video_id': vid, 'file': stored[:500]},
    )
    try:
        video = await download_service.save_chosen_music_video(
            entry, vid, target=target
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.warning('Music video {} for {} failed: {}', vid, stored, exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if video is None:
        raise HTTPException(
            status_code=502, detail='YouTube gave no file for this video'
        )
    await asyncio.to_thread(
        functools.partial(
            download_service.note_chosen_video,
            stored,
            vid,
            entry,
            target=target,
        )
    )
    return {'file': stored, 'video': video, 'video_id': vid, 'target': target}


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
    if pl_ctx.get('playlist_name'):
        download_service.mark_queued_by(
            song, 'playlist', str(pl_ctx.get('playlist_name') or '')
        )
    else:
        download_service.mark_queued_by(song, 'song')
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
    for song in songs:
        download_service.mark_queued_by(song, 'csv', playlist_name)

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
    for song in songs:
        download_service.mark_queued_by(
            song, 'album', str(song.get('album_name') or ''), url
        )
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
