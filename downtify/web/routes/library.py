"""HTTP routes: library.

* ``GET  /api/library/summary`` (Home page: counts + recent albums)
* ``GET  /api/library/albums`` (Library albums tab: albums without tracks)
* ``GET  /api/library/albums/complete`` (``?artist=&album=``, an album as
  the Library groups it: ``{album, candidates, partial}`` - the editions
  Deezer, else YouTube Music, lists for it, best pick first, each with
  ``owned_count`` and its ``tracks`` marked ``owned`` when the library
  has them on this album (``kept_version`` too when an admin kept the
  library's own version), or with ``other_version`` (``{library_file,
  duration, codec, bitrate, sample_rate, source}``, ``source`` where the
  file's audio came from: ``{kind: youtube|link|'', id, url, replaced}``
  or ``null``) when it has them there in another version; tracks carry
  the album's own album, album artist and year so they can be queued as
  they are. ``404`` when the album isn't in the caller's library,
  ``502`` when no catalogue could be asked - see
  ``downtify/library/album_completion.py``)
* ``POST /api/library/albums/kept-versions`` (admin; ``{file, artist,
  album, title}``: keep a library file as the album's song in its own
  version, after comparing - ``{kept}``) and ``DELETE`` (``{files}`` or
  ``{all: true}``: offer them for comparing again - ``{forgotten}``); see
  ``downtify/library/kept_versions.py``
* ``GET  /api/library/artists`` (Library artists tab / Discover)
* ``POST /api/library/lookup`` (search/link songs already in the library;
  ``detailed: true`` answers per requested song, by catalog id or song key)
* ``POST /api/library/reconcile`` (fix stored library paths after files
  moved on disk, then refresh M3U/Navidrome playlists)
* ``POST /api/library/external/sync`` (start a background scan of
  extra folders) and ``GET /api/library/external/sync`` (running or
  last-finished status)
* ``POST /api/library/external/unmap`` (drop one extra folder from
  the library without deleting the audio files)
* ``GET  /api/library/usage`` (admin; ``?days=``, 1-365, default 30:
  ``{library, period, growth, downloads, duplicates, working, disk}`` -
  the library's size by provider, location and format, what came in
  during the period, its size per day or week (daily snapshots,
  estimated from file dates before the first one), how downloads ended,
  songs stored more than once and slskd's working copies, apart from
  the library - see ``downtify/library/usage.py``) and ``GET
  /api/library/usage/scan`` (``?refresh=``: what the downloads, slskd
  and lyrics folders hold by kind, leftover temporary files and orphaned
  sidecars - a walk of the folders, kept for a few minutes; see
  ``downtify/library/storage_scan.py``)
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import (
    Any,
    Optional,
)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
)
from loguru import logger

from downtify.library import album_completion
from downtify.library import visibility as library_visibility
from downtify.library.catalog import (
    LOOKUP_SONG_MAX,
    entry_content_key,
    library_album_index,
    library_artist_index,
    library_home_summary,
    listing_for_request,
    lookup_library_songs,
)
from downtify.library.external import (
    effective_external_library,
)
from downtify.library.external_sync import (
    ExternalSyncJob,
    run_external_sync,
)
from downtify.library.kept_versions import KeptVersions
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
)
from downtify.library.reconcile import (
    reconcile_and_refresh,
)
from downtify.library.visibility import HiddenRules, LibraryVisibility
from downtify.monitor.watch_stats import (
    DEFAULT_DAYS,
    clamp_days,
)
from downtify.playlists.likes import (
    remap_moved,
)
from downtify.services import access, library_events
from downtify.services import activity as activity_service
from downtify.services import artists as artist_service
from downtify.services import library as library_service
from downtify.services import likes as like_service
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.services import usage as usage_service
from downtify.services.state import state
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.post('/api/library/reconcile')
async def reconcile_library_endpoint() -> dict[str, Any]:
    """Detect moved files and refresh playlist M3U / Navidrome."""

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    download_dir = Path(state.downloader.download_dir)

    def _run() -> dict[str, Any]:
        result = reconcile_and_refresh(
            download_dir,
            state.settings,
            state.downloader,
            track_index=state.track_index,
            playlist_catalog=state.playlist_catalog,
            monitor_db=state.monitor_db,
            navidrome_index=state.navidrome_index,
            refresh_playlists=True,
            playlist_spotify_cache=state.playlist_spotify_cache,
            cover_cache=state.cover_cache,
            metadata_cache=state.metadata_cache,
        )
        invalidate_library_paths_cache()
        if state.likes is not None:
            moved = remap_moved(state.likes, app_state.library_context())
            result['likes_updated'] = moved
            if moved:
                like_service._sync_liked_playlist()
                like_service.announce_likes()
        return result

    return await asyncio.to_thread(_run)


def _require_external_sync() -> ExternalSyncJob:
    if state.external_sync is None:
        raise HTTPException(
            status_code=503, detail='Extra-folder sync is not ready'
        )
    return state.external_sync


def broadcast_external_sync(status: dict[str, Any]) -> None:
    """Push extra-folder sync status from a worker thread."""

    loop = state.loop
    if loop is None:
        return
    asyncio.run_coroutine_threadsafe(
        state.connections.broadcast({
            'type': 'external_sync',
            'sync': status,
        }),
        loop,
    )


@router.post('/api/library/external/sync')
async def sync_external_library_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Start a background scan of extra library folders.

    Optional JSON body ``{folders: ["/path", ...]}`` is saved into
    settings first (absolute paths only). The request returns the job
    status immediately; poll ``GET /api/library/external/sync`` or listen
    for ``external_sync`` WebSocket frames for the last-finished log.
    """

    payload = await deps.json_object(request)
    if 'folders' in payload:
        previous = dict(state.settings)
        state.settings['external_library'] = effective_external_library({
            'external_library': {
                **state.settings.get('external_library', {}),
                'folders': payload.get('folders'),
            }
        })
        if state.settings_path is not None:
            app_settings.save_settings(state.settings_path, state.settings)
        invalidate_library_paths_cache()
        library_service.unmap_removed_extra_folders(previous, state.settings)

    job = _require_external_sync()
    if not job.try_begin():
        raise HTTPException(
            status_code=409,
            detail='A folder sync is already running',
        )
    download_dir = (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )
    snapshot = job.snapshot()
    broadcast_external_sync(snapshot)

    async def _run() -> None:
        await asyncio.to_thread(
            run_external_sync,
            job,
            ctx=app_state.library_context(),
            download_dir=download_dir,
            settings=state.settings,
            lang=artist_service.ui_language(),
            image_kinds=artist_service.artist_image_kinds_to_save(
                state.settings
            ),
            lyrics_cache=state.lyrics_cache,
            cover_cache=state.cover_cache,
            on_update=broadcast_external_sync,
        )

    app_state.spawn_task(_run(), name='external-library-sync')
    return snapshot


@router.get('/api/library/external/sync')
def get_external_sync_endpoint() -> dict[str, Any]:
    """Running extra-folder sync, or the last finished log."""

    return _require_external_sync().snapshot()


@router.post('/api/library/external/unmap')
async def unmap_external_folder_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Stop mapping a folder: drop it from the library, keep the audio."""

    payload = await deps.json_object(request)
    raw = str(payload.get('folder') or '').strip()
    if not raw:
        raise HTTPException(status_code=400, detail='folder is required')
    root = Path(raw)
    previous = dict(state.settings)
    folders = [
        item
        for item in effective_external_library(state.settings)['folders']
        if Path(item) != root and str(item) != raw
    ]
    state.settings['external_library'] = effective_external_library({
        'external_library': {
            **state.settings.get('external_library', {}),
            'folders': folders,
        }
    })
    if state.settings_path is not None:
        app_settings.save_settings(state.settings_path, state.settings)
    result = library_service.unmap_extra_roots([root], previous)
    app_state.normalize_lyrics_location(state.settings)
    app_state.bind_lrc_resolver()
    return {
        **result,
        'folders': list(effective_external_library(state.settings)['folders']),
    }


@router.get('/api/library/summary')
def library_summary(request: Request) -> dict[str, Any]:
    """Home-page library stats and a short recent-album shelf.

    Avoids sending every ``GET /tracks`` row to the browser when the
    page only shows counts and a handful of albums. A user's counts leave
    out what an admin hid from users.
    """

    ctx = app_state.library_context()
    return library_home_summary(
        ctx,
        allowed_keys=access.allowed_entry_keys(request),
        music_videos=lambda files: usage_service.music_video_usage(ctx, files),
    )


@router.get('/api/library/albums')
def library_albums(request: Request) -> list[dict[str, Any]]:
    """Album tiles for the Library page, without every track row."""

    return library_album_index(
        app_state.library_context(),
        allowed_keys=access.allowed_entry_keys(request),
        hidden=access.admin_hidden_rules(request),
    )


@router.get('/api/library/albums/complete')
def library_album_completion(
    request: Request,
    artist: str = Query(''),
    album: str = Query(''),
) -> dict[str, Any]:
    """The songs a library album is missing (Complete album, #724): its
    editions, best pick first - see
    :func:`downtify.library.album_completion.complete_album`."""

    if not artist.strip() or not album.strip():
        raise HTTPException(
            status_code=400, detail='artist and album are required'
        )
    kept = state.kept_versions
    try:
        return album_completion.complete_album(
            app_state.library_context(),
            artist,
            album,
            allowed_keys=access.allowed_entry_keys(request),
            store=app_state.state.album_editions,
            kept=kept.files() if kept is not None else (),
            source_of=_file_source,
        )
    except album_completion.AlbumNotInLibrary as exc:
        raise HTTPException(
            status_code=404, detail='This album is not in your library'
        ) from exc
    except album_completion.LookupFailed as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


_VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')


def _file_source(file: str) -> Optional[dict[str, Any]]:
    """Where Downtify got *file*'s audio, for comparing it with the
    album's version: ``{kind, id, url, replaced}`` - ``kind``
    ``youtube`` (``id`` the video) or ``link`` (a SoundCloud page, say),
    ``''`` when Downtify didn't record it; ``replaced`` how an admin
    replaced it by hand (``youtube``, ``soundcloud``, ``file``, ``disk``)
    or ``''``. ``None`` when nothing is known."""

    sources = state.download_sources
    row = sources.get(file) if sources is not None else None
    origin = str((row or {}).get('source') or '').strip()
    found: dict[str, Any] = {'kind': '', 'id': '', 'url': '', 'replaced': ''}
    if _VIDEO_ID.fullmatch(origin):
        found.update(
            kind='youtube',
            id=origin,
            url=f'https://www.youtube.com/watch?v={origin}',
        )
    elif origin.startswith('https://'):
        found.update(kind='link', url=origin)
    hand = state.hand_replaced
    replaced = hand.get(file) if hand is not None else None
    if replaced:
        found['replaced'] = str(replaced.get('source') or '')
    return found if found['kind'] or found['replaced'] else None


#: Most characters of a library path the kept-versions routes take.
_PATH_MAX = 4000


def _kept_store() -> KeptVersions:
    store = state.kept_versions
    if store is None:
        raise HTTPException(
            status_code=503, detail='Kept versions are not available'
        )
    return store


@router.post('/api/library/albums/kept-versions')
async def library_album_keep_version(request: Request) -> dict[str, Any]:
    """Keep mine: the library file holding a song in another version
    counts as the album's song from now on (Complete album and the
    Doctor's check). Body: ``{file, artist, album, title}``, ``file`` as
    ``GET /tracks`` lists it. ``404`` when it isn't a library file."""

    payload = await deps.json_object(request)
    file = str(payload.get('file') or '').replace('\\', '/').strip('/')
    if not file or len(file) > _PATH_MAX:
        raise HTTPException(status_code=400, detail='file is required')
    store = _kept_store()
    listed = await asyncio.to_thread(
        lambda: any(
            str(row.get('file') or '').replace('\\', '/').strip('/') == file
            for row in listing_for_request(app_state.library_context())
        )
    )
    if not listed:
        raise HTTPException(
            status_code=404, detail='This song is not in the library'
        )
    kept = await asyncio.to_thread(
        lambda: store.keep(
            file,
            artist=str(payload.get('artist') or ''),
            album=str(payload.get('album') or ''),
            title=str(payload.get('title') or ''),
        )
    )
    return {'kept': kept}


@router.delete('/api/library/albums/kept-versions')
async def library_album_forget_versions(request: Request) -> dict[str, Any]:
    """Offer kept songs for comparing again: ``{files: [...]}``, or
    ``{all: true}`` for every one."""

    payload = await deps.json_object(request)
    store = _kept_store()
    if payload.get('all') is True:
        return {'forgotten': await asyncio.to_thread(store.forget_all)}
    files = payload.get('files')
    if not isinstance(files, list) or not files or len(files) > 500:
        raise HTTPException(
            status_code=400, detail='files (1-500) or all is required'
        )
    names = [str(file)[:_PATH_MAX] for file in files]
    return {'forgotten': await asyncio.to_thread(store.forget, names)}


@router.get('/api/library/artists')
def library_artists(request: Request) -> list[dict[str, Any]]:
    """Artist tiles for the Library page and Discover's library payload."""

    liked: set[str] = set()
    if state.likes is not None:
        liked = {
            str(path or '').replace('\\', '/')
            for path in state.likes.paths(like_service.likes_scope(request))
        }
    return library_artist_index(
        app_state.library_context(),
        liked,
        allowed_keys=access.allowed_entry_keys(request),
        hidden=access.admin_hidden_rules(request),
    )


#: Most items one visibility request may carry.
MAX_VISIBILITY_ITEMS = 2000


def _visibility_store() -> LibraryVisibility:
    store = state.library_visibility
    if store is None:
        raise HTTPException(
            status_code=503, detail='Library visibility is not ready'
        )
    return store


def _hidden_paths(rules: HiddenRules) -> set[str]:
    """Paths of the library rows *rules* hide from users right now."""

    return {
        str(entry.get('file') or '').replace('\\', '/')
        for entry in listing_for_request(app_state.library_context())
        if rules.hides(entry)
    }


def _apply_visibility_item(
    store: LibraryVisibility,
    action: str,
    item: dict[str, Any],
    by_path: dict[str, dict[str, Any]],
) -> str:
    """Hide or show one item. Its label when the rules changed, else ``''``."""

    kind = str(item.get('kind') or '')
    hide = action == 'hide'
    if kind == library_visibility.KIND_TRACK:
        file = str(item.get('file') or '').strip().replace('\\', '/')
        entry = by_path.get(file)
        title = (
            str(entry.get('title') or entry.get('name') or file)
            if entry
            else file
        )
        artist = str(entry.get('artist') or '') if entry else ''
        label = f'{artist} - {title}' if artist else title
        if not hide:
            key = (
                entry_content_key(entry)
                if entry
                else str(item.get('key') or '')
            )
            changed = store.show(kind, key) if key else False
            return (
                label if store.show_track_by_path(file) > 0 or changed else ''
            )
        if entry is None:
            raise HTTPException(status_code=404, detail='No such track')
        added = store.hide(
            kind,
            entry_content_key(entry),
            label=label,
            detail=str(entry.get('album') or ''),
            path=file,
        )
        return label if added else ''
    if kind == library_visibility.KIND_ALBUM:
        artist = str(item.get('artist') or '').strip()
        title = str(item.get('title') or '').strip()
        if not title:
            raise HTTPException(status_code=400, detail='Album needs a title')
        key = library_visibility.album_key(artist, title)
        if hide:
            changed = store.hide(kind, key, label=title, detail=artist)
        else:
            changed = store.show(kind, key)
        return title if changed else ''
    if kind == library_visibility.KIND_ARTIST:
        name = str(item.get('name') or '').strip()
        if not name:
            raise HTTPException(status_code=400, detail='Artist needs a name')
        key = library_visibility.artist_key(name)
        if hide:
            changed = store.hide(kind, key, label=name)
        else:
            changed = store.show(kind, key)
        return name if changed else ''
    raise HTTPException(status_code=400, detail='Unknown item kind')


@router.get('/api/library/visibility')
def library_visibility_list() -> dict[str, list[dict[str, Any]]]:
    """What admins hid from users: ``{tracks, albums, artists}``."""

    return _visibility_store().items()


@router.post('/api/library/visibility')
async def library_visibility_update(request: Request) -> dict[str, Any]:
    """Hide songs, albums or artists from users (or show them again).

    Body: ``{"action": "hide"|"show", "items": [...]}`` where an item is
    ``{"kind": "track", "file": <library path>}``, ``{"kind": "album",
    "artist", "title"}`` or ``{"kind": "artist", "name"}``. Admins keep
    seeing everything either way.
    """

    payload = await deps.json_object(request)
    action = str(payload.get('action') or '')
    items = payload.get('items')
    if action not in {'hide', 'show'} or not isinstance(items, list):
        raise HTTPException(
            status_code=400, detail='Needs an action and a list of items'
        )
    if len(items) > MAX_VISIBILITY_ITEMS:
        raise HTTPException(status_code=413, detail='Too many items')
    store = _visibility_store()
    result = await asyncio.to_thread(_update_visibility, store, action, items)
    labels = result.pop('labels')
    if labels:
        shown = ', '.join(labels[:3]) + (' …' if len(labels) > 3 else '')
        await activity_service.log_activity(
            request,
            'library_hidden' if action == 'hide' else 'library_shown',
            shown,
            {'count': len(labels)},
        )
    return result


def _update_visibility(
    store: LibraryVisibility, action: str, items: list[Any]
) -> dict[str, Any]:
    entries = listing_for_request(app_state.library_context())
    by_path = {
        str(entry.get('file') or '').replace('\\', '/'): entry
        for entry in entries
    }
    before = _hidden_paths(store.rules())
    labels: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        label = _apply_visibility_item(store, action, item, by_path)
        if label:
            labels.append(label)
    changed = len(labels)
    if changed:
        # Users' apps learn from the sync feed: poke every row whose
        # visibility flipped so the next sync drops or restores it.
        after = _hidden_paths(store.rules())
        if state.library_sync is not None:
            for path in before ^ after:
                try:
                    state.library_sync.touch(path)
                except Exception:
                    logger.opt(exception=True).debug(
                        'Could not poke the sync feed for {}', path
                    )
        library_events.announce_library_changed()
    return {'changed': changed, 'labels': labels, **store.items()}


@router.post('/api/library/lookup')
async def library_lookup(request: Request) -> Any:
    """Library rows for search/link songs that are already downloaded.

    With ``detailed: true``: ``{matches: [{input_index, id?, match, row}]}``,
    one per requested song the library has, matched by catalog id first,
    then by song key (see :mod:`downtify.library.match`).
    """

    payload = await deps.json_object(request)
    songs = payload.get('songs')
    if not isinstance(songs, list):
        songs = []
    if payload.get('detailed') is True:
        return await asyncio.to_thread(
            _lookup_detailed, request, songs[:LOOKUP_SONG_MAX]
        )
    return lookup_library_songs(
        app_state.library_context(),
        songs,
        allowed_keys=access.allowed_entry_keys(request),
    )


def _lookup_detailed(request: Request, songs: list[Any]) -> dict[str, Any]:
    matcher = library_service.library_matcher(request, songs)
    matches: list[dict[str, Any]] = []
    for index, raw in enumerate(songs):
        hit = matcher.match(raw)
        if hit is None:
            continue
        row, how = hit
        item: dict[str, Any] = {'input_index': index, 'match': how, 'row': row}
        if raw.get('id') is not None:
            item['id'] = raw['id']
        matches.append(item)
    return {'matches': matches}


@router.get('/api/library/usage')
async def library_usage(days: int = DEFAULT_DAYS) -> dict[str, Any]:
    """The library's size, growth, download outcomes, duplicates and
    working copies (admins) - see
    :func:`downtify.library.usage.usage_report`."""

    return await asyncio.to_thread(
        usage_service._library_usage, clamp_days(days)
    )


@router.get('/api/library/usage/scan')
async def library_usage_scan(refresh: bool = False) -> dict[str, Any]:
    """What Downtify's folders hold besides library songs, and what could
    be cleaned up (admins) - see :func:`downtify.library.storage_scan.scan_folders`.
    Kept for :data:`USAGE_SCAN_TTL` unless *refresh*."""

    return await asyncio.to_thread(usage_service._library_usage_scan, refresh)
