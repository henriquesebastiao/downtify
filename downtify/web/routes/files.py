"""Library files over HTTP: listings (``/list``, ``/tracks``,
``/playlists``), ``/media``, ZIP archives, deletes, lyrics and
covers. The routes the web app has served from the start, at the
paths it has always used (outside ``/api``)."""

from __future__ import annotations

import asyncio
import mimetypes
from collections.abc import Iterable
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse, Response
from loguru import logger

from downtify.core import paths
from downtify.library.archive import (
    MAX_ARCHIVE_FILES,
    ArchiveResponse,
    ArchiveTicketStore,
    archive_filename,
    stream_library_zip,
)
from downtify.library.archive_mp3 import mp3_entries
from downtify.library.catalog import (
    TRACK_QUERY_LIMIT_MAX,
    filter_library_entries,
    list_entries_for_playlist,
    list_library_paths,
    resolve_library_file,
    resolve_library_image,
)
from downtify.library.delete import (
    MAX_BATCH_DELETE,
    delete_track_file,
)
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
)
from downtify.services import access, ownership
from downtify.services import activity as activity_service
from downtify.services import state as app_state
from downtify.tagging.cover_art import extract_cover_art
from downtify.tagging.cover_thumbs import (
    normalize_size as normalize_cover_size,
)
from downtify.tagging.lyrics import read_track_lyrics
from downtify.upgrade.format_convert import (
    BITRATES,
    DEFAULT_BITRATE,
    ffmpeg,
)
from downtify.web import deps
from downtify.web.static import (
    read_library_file,
)

router = APIRouter()

#: Prepared "download these tracks as a ZIP" selections, claimed by the
#: browser navigation that follows (see downtify/library/archive.py).
ARCHIVE_TICKETS = ArchiveTicketStore()


@router.get('/list')
def list_downloads(request: Request, refresh: bool = False) -> list[str]:
    """Every playable library file: the downloads folder (recursively,
    so per-playlist folders show up), slskd downloads left in place
    (``slskd/...``), extra folders from Settings (``ext/<id>/...``)
    and files known to the track index.

    The directory scan is cached briefly; ``?refresh=true`` forces a
    rescan. A user sees every file but those an admin hid from users.
    """
    if refresh:
        invalidate_library_paths_cache(drop_entries=True)
    return access.filter_paths_for_request(
        list_library_paths(app_state.library_context()), request
    )


@router.get('/playlists')
def list_playlists(request: Request) -> list[dict]:
    """List downloaded playlists - see
    ``downtify.playlists.listing.list_library_playlists``.

    A user sees their own playlists (and their own liked songs as
    the liked one) only; the tracks inside leave out hidden songs.
    """
    return access.playlists_for_request(request)


@router.get('/tracks')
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
    ctx = app_state.library_context()
    name = str(playlist or '').strip()
    if name:
        # A playlist nobody may open reads as unknown (no oracle
        # for other users' collections).
        match = access.playlist_entry_for_request(name, request)
        files = list(match.get('files') or []) if match else []
        tracks = access.visible_entries(
            list_entries_for_playlist(ctx, files), request
        )
    else:
        tracks = access.entries_for_request(request)
        tracks.sort(key=lambda t: t['file'])
    if artist or album or q or limit:
        tracks = filter_library_entries(
            tracks, artist=artist, album=album, q=q, limit=limit
        )
    return tracks


@router.get('/media/{file_path:path}')
def serve_media(file_path: str) -> FileResponse:
    """Serve a library file by its library path.

    Covers what the ``/downloads`` static mount can't: slskd downloads
    left in place under the slskd folder (``slskd/...``) and extra
    library folders (``ext/<id>/...``).
    """
    full = read_library_file(file_path)
    if full is None:
        raise HTTPException(status_code=404, detail='File not found')
    return FileResponse(
        full,
        media_type=mimetypes.guess_type(str(full))[0]
        or 'application/octet-stream',
    )


def _archive_mp3_bitrate(fmt: str, bitrate: int) -> int:
    """The MP3 bitrate a ZIP request asks for, ``0`` for the original
    files; ``400`` for anything else, ``501`` without ffmpeg."""

    if fmt == 'original':
        return 0
    if fmt != 'mp3':
        raise HTTPException(status_code=400, detail='Unknown format')
    if bitrate not in BITRATES:
        raise HTTPException(
            status_code=400,
            detail='bitrate is one of: ' + ', '.join(map(str, BITRATES)),
        )
    if not ffmpeg():
        raise HTTPException(
            status_code=501, detail='Converting to MP3 needs ffmpeg'
        )
    return bitrate


@router.post('/api/library/archive')
async def prepare_library_archive(
    request: Request,
    files: list[str] = Body(..., embed=True),
    fmt: str = Body('original', embed=True, alias='format'),
    bitrate: int = Body(DEFAULT_BITRATE, embed=True),
) -> dict:
    """Prepare a ZIP of several library tracks for download.

    Powers the Library page's "Download selected": saving a
    multi-track selection to the machine in front of the user used
    to be one click per track. Returns a single-use ticket the
    browser then navigates to - the file list is too long for a URL,
    and a fetch would have to hold the whole archive in memory. A
    user cannot pack what an admin hid from users.

    ``format`` is ``original`` (the files as they are) or ``mp3``:
    everything that isn't an MP3 is converted to one of ``bitrate`` kbps
    while the ZIP downloads (see downtify/library/archive_mp3.py).
    """

    if not files:
        raise HTTPException(status_code=400, detail='No files selected')
    mp3_bitrate = _archive_mp3_bitrate(fmt, bitrate)
    if len(files) > MAX_ARCHIVE_FILES:
        raise HTTPException(
            status_code=413,
            detail=(
                f'Cannot archive more than {MAX_ARCHIVE_FILES} files '
                'in one request'
            ),
        )
    if not deps.request_is_admin(request):
        allowed = access.allowed_entry_keys(request)
        if allowed is not None:
            files = [
                name
                for name in files
                if ownership.stored_content_key(
                    str(name or '').strip().replace('\\', '/')
                )
                in allowed
            ]
            if not files:
                raise HTTPException(status_code=404, detail='No files found')

    ctx = app_state.library_context()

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
    token = ARCHIVE_TICKETS.create(entries, mp3_bitrate)
    logger.info(
        'Library archive: prepared {} of {} requested file(s){}',
        len(entries),
        len(files),
        f' as MP3 {mp3_bitrate} kbps' if mp3_bitrate else '',
    )
    return {
        'token': token,
        'count': len(entries),
        'filename': archive_filename(),
    }


@router.get('/api/library/archive/{token}')
def download_library_archive(token: str) -> ArchiveResponse:
    """Stream a prepared selection as one ZIP (single use)."""

    selection = ARCHIVE_TICKETS.pop(token)
    if selection is None:
        raise HTTPException(
            status_code=404, detail='Archive expired or already downloaded'
        )
    entries: Iterable[tuple[str, Path]] = selection.entries
    if selection.mp3_bitrate:
        entries = mp3_entries(selection.entries, selection.mp3_bitrate)
    return ArchiveResponse(stream_library_zip(entries), archive_filename())


@router.delete('/delete')
async def delete_download(file: str, request: Request) -> dict:
    """Delete one track: off disk (an admin, or the last owner), or
    out of one's own library when others still have it."""

    if app_state.state.library_trash is not None:
        raise HTTPException(
            409, detail={'code': 'trash_confirmation_required'}
        )
    ctx = app_state.library_context()
    principal = deps.principal_of(request)
    user_id = int(getattr(principal, 'user_id', 0) or 0)
    action, key = await asyncio.to_thread(
        ownership.ownership_action, file, request
    )
    if action == 'foreign':
        result = {'deleted': False, 'error': ownership.NOT_YOURS_ERROR}
    elif action == 'release':
        result = await asyncio.to_thread(
            ownership.release_file_ownership, file, key, user_id
        )
    else:
        result = await asyncio.to_thread(
            delete_track_file,
            file,
            paths.DOWNLOAD_DIR.resolve(),
            ctx.slskd_dir,
            ctx.extra_dirs,
        )
        if result.get('deleted') and key:
            await asyncio.to_thread(ownership.forget_deleted_file, file, key)
    await activity_service.log_activity(request, 'delete', file)
    return await ownership.after_library_delete(
        {file: result}, result, user_id
    )


@router.delete('/delete/batch')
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
    if app_state.state.library_trash is not None:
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
        ctx = app_state.library_context()
        principal = deps.principal_of(request)
        user_id = int(getattr(principal, 'user_id', 0) or 0)
        results: dict[str, dict] = {}
        for name in ordered:
            action, key = await asyncio.to_thread(
                ownership.ownership_action, name, request
            )
            if action == 'foreign':
                results[name] = {
                    'deleted': False,
                    'error': ownership.NOT_YOURS_ERROR,
                }
            elif action == 'release':
                results[name] = await asyncio.to_thread(
                    ownership.release_file_ownership, name, key, user_id
                )
            else:
                results[name] = await asyncio.to_thread(
                    delete_track_file,
                    name,
                    paths.DOWNLOAD_DIR.resolve(),
                    ctx.slskd_dir,
                    ctx.extra_dirs,
                )
                if results[name].get('deleted') and key:
                    await asyncio.to_thread(
                        ownership.forget_deleted_file, name, key
                    )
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
    await activity_service.log_activity(
        request,
        'delete',
        files[0] if len(files) == 1 else f'{len(files)} files',
        {'files': files[:50]},
    )
    return await ownership.after_library_delete(results, result, user_id)


@router.get('/lyrics')
def get_lyrics(file: str) -> dict:
    """Lyrics saved with a library track, for the player.

    ``{"synced": "<LRC text>", "plain": "<text>"}`` - the ``.lrc``
    sidecar and the lyrics embedded in the file's tags; either may be
    empty.
    """
    full = read_library_file(file)
    if full is None:
        raise HTTPException(status_code=404, detail='File not found')
    return read_track_lyrics(full)


@router.get('/cover')
def get_cover(file: str, size: str = ''):
    """A library track's cover. ``size=150|300|600`` (longest side,
    px) serves a scaled copy cached under ``<data>/cover_thumbs``, for
    lists and grids that show it small; without it, the full image."""
    # Resolved and confined to the downloads or slskd folder, which
    # prevents path traversal.
    full = read_library_file(file)
    if full is None:
        raise HTTPException(status_code=404, detail='File not found')

    thumbs = app_state.state.cover_thumbs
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
    cache = app_state.state.cover_cache
    if cache is not None:
        hit = cache.lookup(file, full)
        if hit is not None:
            data, mime = hit
    if data is None:
        data, mime = extract_cover_art(full)
        if data is None:
            raise HTTPException(status_code=404, detail='No embedded cover')
        if (
            app_state.state.settings.get('cache_cover_art')
            and cache is not None
        ):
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


@router.get('/playlist-cover')
def get_playlist_cover(file: str) -> FileResponse:
    """Serve a playlist's own cover art.

    Unlike ``/cover``, which reads a cover out of an audio file's
    tags, this serves the sidecar image saved next to a playlist's
    M3U — the path ``GET /playlists`` reports as ``cover``. Resolved
    and confined to the library folders, which prevents path
    traversal.
    """
    full = resolve_library_image(file, app_state.library_context())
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
