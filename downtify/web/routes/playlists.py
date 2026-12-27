"""HTTP routes: playlists.

* ``POST /api/playlist/m3u``
* ``DELETE /api/library/playlist`` (delete a downloaded playlist's
  tracks, M3U and catalog entry; a manual playlist only loses the M3U)
* ``POST /api/library/playlists`` (create an empty editable playlist)
* ``POST /api/library/playlists/tracks`` (add or remove tracks on a
  manual playlist - its owner's, or one shared with you as an editor;
  ``allow_duplicates`` adds a song it already has again,
  ``remove_entries`` takes out one copy of a repeated song)
* ``PUT  /api/library/playlists/order`` (put a manual playlist's songs in
  a new order: ``{name, files}``, every song in its new place)
* ``POST /api/library/playlists/rename`` (rename a manual playlist)
* ``PUT  /api/library/playlists/visibility`` (share a playlist you own:
  private, with named users - some of them editors of a Library
  playlist - or public),
  ``POST /api/library/playlists/copy`` (save a copy of a playlist you can
  open) and ``POST /api/library/playlists/detach`` (turn an imported
  playlist into an editable one)
* ``GET  /api/library/playlists/details`` (what the playlist page
  filters by: ``{name, providers: {file: provider}, navidrome: {enabled,
  unmatched}}`` - see ``downtify/downloads/file_providers.py``)
* ``GET|POST /api/library/playlists/hidden`` (songs hidden from an
  imported playlist - ``POST`` body ``{name, hide, show}``: library
  paths to hide, hidden song keys to show again; a hidden song stays
  out of the playlist when its watch or link brings it back - see
  ``downtify/playlists/hidden.py``)
* ``GET|PUT|DELETE /api/library/saved-links`` (the signed-in account's
  saved Spotify, Deezer and YouTube Music playlist and album links,
  newest first, ``?url=`` for just that link; ``PUT`` body ``{url,
  name, cover}`` saves one under its canonical URL, ``DELETE ?url=``
  forgets it. Bookmarks only: nothing is downloaded - see
  ``downtify/playlists/saved_links.py``)
* ``GET  /api/playlists/batches`` and
  ``GET|DELETE /api/playlists/batches/{spotify_playlist_id}`` (Spotify
  playlist downloads and their completeness against Spotify);
  ``POST /api/playlists/batches/{spotify_playlist_id}/link-existing``
  (add the playlist's songs the library already holds, ``{linked,
  missing_count, playlist_name}``)
* ``GET  /api/playlists/incomplete`` and
  ``POST /api/playlists/incomplete/download-missing`` (queue only the
  tracks a downloaded playlist is still missing)
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import (
    Any,
    Optional,
)

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    Request,
)
from loguru import logger

from downtify.downloads.file_providers import providers_for
from downtify.integrations.navidrome import (
    NavidromeClient,
    _effective_navidrome_settings,
    enrich_song_from_library_file,
    sync_playlist_to_navidrome,
)
from downtify.library.catalog import (
    entry_content_key,
    listing_for_request,
    resolve_library_file,
)
from downtify.library.delete import (
    delete_library_files,
    delete_playlist_from_library,
    files_used_outside_playlist,
    remove_playlist_shell,
)
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
)
from downtify.library.reconcile import (
    playlist_refresh_enabled,
    refresh_playlists_after_moves,
)
from downtify.metadata import spotify
from downtify.monitor.core import (
    KIND_PLAYLIST,
    download_playlist_cover,
    fetch_playlist,
    parse_playlist_url,
)
from downtify.playlists import m3u
from downtify.playlists.diagnostics import (
    PlaylistDiagnosticsContext,
    build_playlist_diagnostics,
)
from downtify.playlists.external import (
    discover_external_playlists,
)
from downtify.playlists.hidden import (
    HiddenSongsError,
    PlaylistHiddenSongs,
    catalog_names_for,
    hide_playlist_songs,
    show_playlist_songs,
    source_track_ids,
)
from downtify.playlists.manual import (
    ManualPlaylistError,
    copy_playlist,
    create_manual_playlist,
    detach_imported_playlist,
    edit_manual_playlist,
    existing_playlist_names,
    remove_manual_playlist_cover,
    rename_manual_playlist,
    reorder_manual_playlist,
    save_manual_playlist_cover,
)
from downtify.playlists.mosaic import (
    MAX_PLAYLIST_COVER_BYTES,
    keep_explicit_cover,
)
from downtify.playlists.reserved import (
    is_liked_playlist,
    is_radar_playlist,
    is_reserved_playlist,
)
from downtify.playlists.saved_links import (
    MAX_SAVED_LINKS,
    LinkTarget,
    SavedLinks,
    SavedLinksFull,
    saved_link_target,
)
from downtify.playlists.shares import (
    PRIVATE,
    SHARED,
    VISIBILITIES,
    share_key,
)
from downtify.services import (
    access,
    ownership,
    playlist_sync,
    release_radar,
)
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.services import likes as like_service
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.post('/api/library/playlists')
async def create_library_playlist_endpoint(request: Request) -> dict[str, Any]:
    """Create an empty playlist the user can edit in the Library."""

    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    ctx = app_state.library_context()
    try:
        result = await asyncio.to_thread(
            create_manual_playlist,
            ctx,
            name,
            state.manual_playlist_owners,
            deps.request_user_id(request),
            state.playlist_shares,
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    return result


@router.put('/api/library/playlists/cover')
async def upload_library_playlist_cover_endpoint(
    request: Request, name: str = Query(...)
) -> dict[str, Any]:
    """Set a manual playlist's own cover (owner or admin only)."""

    entry = access.require_playlist_visible(name, request, manage=True)
    if not entry.get('manual'):
        raise HTTPException(
            status_code=403,
            detail='Only a Library playlist can change its cover',
        )
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_PLAYLIST_COVER_BYTES:
            raise HTTPException(
                status_code=413, detail='Cover image is too large'
            )
    content_type = request.headers.get('content-type', '').split(';', 1)[0]
    try:
        await asyncio.to_thread(
            save_manual_playlist_cover,
            app_state.library_context(),
            str(entry.get('name') or name),
            bytes(data),
            content_type.lower(),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    await announce_playlists_changed()
    return {'ok': True}


@router.delete('/api/library/playlists/cover')
async def remove_library_playlist_cover_endpoint(
    request: Request, name: str = Query(...)
) -> dict[str, Any]:
    """Remove a manual playlist's own cover (owner or admin only)."""

    entry = access.require_playlist_visible(name, request, manage=True)
    if not entry.get('manual'):
        raise HTTPException(
            status_code=403,
            detail='Only a Library playlist can change its cover',
        )
    try:
        await asyncio.to_thread(
            remove_manual_playlist_cover,
            app_state.library_context(),
            str(entry.get('name') or name),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    await announce_playlists_changed()
    return {'ok': True}


@router.get('/api/library/playlists/external')
async def external_playlist_candidates(request: Request) -> dict[str, Any]:
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    store = state.external_playlist_imports
    if store is None:
        raise HTTPException(status_code=503, detail='Starting up')
    candidates, warnings, truncated = await asyncio.to_thread(
        discover_external_playlists, app_state.library_context()
    )
    imported = await asyncio.to_thread(store.imported, user_id)
    rows = []
    for candidate in candidates:
        files = access.filter_paths_for_request(list(candidate.files), request)
        if (
            not files
            and candidate.files
            and not deps.request_is_admin(request)
        ):
            continue
        rows.append({
            'source_id': candidate.source_id,
            'revision': candidate.revision,
            'name': candidate.name,
            'folder': candidate.folder,
            'files': files,
            'count': len(files),
            'missing': candidate.missing + len(candidate.files) - len(files),
            'duplicates': candidate.duplicates,
            'imported_name': imported.get(candidate.source_id, ''),
        })
    return {'playlists': rows, 'warnings': warnings, 'truncated': truncated}


@router.post('/api/library/playlists/external')
async def import_external_playlists_endpoint(
    request: Request,
) -> dict[str, Any]:
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    payload = await deps.json_object(request)
    selected = payload.get('selected')
    if (
        not isinstance(selected, list)
        or not 1 <= len(selected) <= 50
        or not all(isinstance(item, dict) for item in selected)
    ):
        raise HTTPException(
            status_code=400, detail='Choose between 1 and 50 playlists'
        )
    store = state.external_playlist_imports
    if store is None:
        raise HTTPException(status_code=503, detail='Starting up')
    ctx = app_state.library_context()
    candidates, _, _ = await asyncio.to_thread(
        discover_external_playlists, ctx
    )
    by_id = {item.source_id: item for item in candidates}
    results = []
    for wanted in selected:
        candidate = by_id.get(str(wanted.get('source_id') or ''))
        if candidate is None or wanted.get('revision') != candidate.revision:
            results.append({
                'source_id': wanted.get('source_id'),
                'status': 'changed',
                'detail': 'Refresh the preview before importing',
            })
            continue
        files = access.filter_paths_for_request(list(candidate.files), request)
        if not files:
            results.append({
                'source_id': candidate.source_id,
                'status': 'unavailable',
                'detail': 'No accessible tracks found',
            })
            continue
        try:
            result = await asyncio.to_thread(
                store.import_snapshot, ctx, user_id, candidate, files
            )
            results.append(result)
        except (ManualPlaylistError, OSError):
            results.append({
                'source_id': candidate.source_id,
                'status': 'error',
                'detail': 'Playlist could not be imported',
            })
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return {'results': results}


@router.post('/api/library/playlists/tracks')
async def edit_library_playlist_tracks_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Add or remove library files on a manual playlist: its owner's (or
    an admin's) to change, and its editors' - songs only: the source
    artwork (``source_playlist_url``) stays with the owner."""

    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = access.require_playlist_visible(name, request)
    mine = bool(entry.get('mine', True))
    source_url = str(payload.get('source_playlist_url') or '').strip()
    if not mine and (not entry.get('can_edit_tracks') or source_url):
        raise HTTPException(
            status_code=403,
            detail='Only the owner can change this playlist',
        )
    cover_target = parse_playlist_url(source_url) if source_url else None
    if source_url and cover_target is None:
        raise HTTPException(
            status_code=400, detail='Invalid playlist source URL'
        )
    add = payload.get('add') if isinstance(payload.get('add'), list) else []
    remove = (
        payload.get('remove')
        if isinstance(payload.get('remove'), list)
        else []
    )
    remove_entries = _playlist_entry_refs(payload.get('remove_entries'))
    ctx = app_state.library_context()
    # Only songs they can see: one an admin hid is as good as missing.
    added = [path for path in (str(item).strip() for item in add) if path]
    if added:
        allowed = set(
            await asyncio.to_thread(
                access.filter_paths_for_request, added, request
            )
        )
        for path in added:
            if path not in allowed:
                raise HTTPException(
                    status_code=400, detail=f'Track not in the library: {path}'
                )
    try:
        result = await asyncio.to_thread(
            edit_manual_playlist,
            ctx,
            name,
            add=[str(item) for item in add],
            remove=[str(item) for item in remove],
            remove_entries=remove_entries,
            allow_duplicates=payload.get('allow_duplicates') is True,
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    if cover_target is not None:
        path = m3u.find_m3u_for_name(ctx.download_dir, name)
        if path is not None:
            saved = await asyncio.to_thread(
                batch_jobs.download_playlist_cover_for_batch,
                *cover_target,
                path,
                state.settings,
            )
            if saved:
                await asyncio.to_thread(keep_explicit_cover, path)
    invalidate_library_paths_cache()
    if entry.get('visibility', PRIVATE) != PRIVATE:
        # Others have it open: the owner and its other editors.
        await announce_playlists_changed()
    return result


def _playlist_entry_refs(raw: object) -> list[tuple[str, int]]:
    """``[{file, occurrence}]`` from a request as ``(file, occurrence)``:
    one copy of a song a playlist may hold more than once."""

    if not isinstance(raw, list):
        return []
    refs: list[tuple[str, int]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        file = str(item.get('file') or '').strip()
        occurrence = item.get('occurrence', 0)
        if file and isinstance(occurrence, int) and occurrence >= 0:
            refs.append((file, occurrence))
    return refs


@router.put('/api/library/playlists/order')
async def reorder_library_playlist_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Put a manual playlist's songs in a new order: ``{name, files}``,
    every song the caller sees (repeats included) in its new place. For
    its owner (or an admin) and its editors; ``409`` when the playlist
    changed since the caller loaded it."""

    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = access.require_playlist_visible(name, request)
    if not entry.get('mine', True) and not entry.get('can_edit_tracks'):
        raise HTTPException(
            status_code=403,
            detail='Only the owner can change this playlist',
        )
    files = payload.get('files')
    if not isinstance(files, list):
        raise HTTPException(status_code=400, detail='Send the new order')
    try:
        result = await asyncio.to_thread(
            reorder_manual_playlist,
            app_state.library_context(),
            name,
            [str(item) for item in files],
            # What the caller was shown: songs hidden from them keep
            # their places.
            visible=set(entry.get('files') or []),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    if entry.get('visibility', PRIVATE) != PRIVATE:
        await announce_playlists_changed()
    return result


@router.post('/api/library/playlists/rename')
async def rename_library_playlist_endpoint(request: Request) -> dict[str, Any]:
    """Rename a playlist the user created in the Library."""

    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    new_name = str(payload.get('new_name') or '').strip()
    entry = access.require_playlist_visible(name, request, manage=True)
    if not entry.get('manual'):
        if entry.get('liked') or entry.get('radar'):
            raise HTTPException(
                status_code=403, detail='This playlist cannot be renamed'
            )
        reset = payload.get('reset_display_name') is True
        if not reset and (not new_name or len(new_name) > 120):
            raise HTTPException(
                status_code=400,
                detail='Enter a name of at most 120 characters',
            )
        if not reset and is_reserved_playlist(new_name):
            raise HTTPException(
                status_code=409, detail='That playlist name is reserved'
            )
        for other in access.playlists_for_request(request):
            if other['name'] != entry['name'] and share_key(
                other.get('display_name', other['name'])
            ) == share_key(new_name):
                raise HTTPException(
                    status_code=409,
                    detail='A playlist with that name already exists',
                )
        if state.playlist_shares is None:
            raise HTTPException(status_code=503, detail='Starting up')
        await asyncio.to_thread(
            state.playlist_shares.set_display_name,
            access.playlist_display_identity(entry),
            '' if reset else new_name,
        )
        await announce_playlists_changed()
        return {**entry, 'display_name': entry['name'] if reset else new_name}
    ctx = app_state.library_context()
    try:
        result = await asyncio.to_thread(
            rename_manual_playlist, ctx, name, new_name
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    if state.manual_playlist_owners is not None:
        try:
            await asyncio.to_thread(
                state.manual_playlist_owners.rename_owner,
                name,
                str(result.get('name') or new_name),
            )
        except Exception:
            logger.opt(exception=True).debug(
                'Could not move owner for playlist {!r}', name
            )
    if state.external_playlist_imports is not None:
        await asyncio.to_thread(
            state.external_playlist_imports.rename,
            name,
            str(result.get('name') or new_name),
        )
    if state.playlist_shares is not None:
        try:
            await asyncio.to_thread(
                state.playlist_shares.rename,
                name,
                str(result.get('name') or new_name),
            )
        except Exception:
            logger.opt(exception=True).debug(
                'Could not move sharing for playlist {!r}', name
            )
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return result


async def announce_playlists_changed() -> None:
    """Tell connected clients playlists were shared, followed, copied,
    detached, renamed or deleted, so they list them again."""

    await state.connections.broadcast({'type': 'playlists_changed'})


@router.put('/api/library/playlists/favorite')
async def set_playlist_favorite_endpoint(request: Request) -> dict[str, Any]:
    """Pin an accessible playlist for the signed-in account only."""
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    favorite = payload.get('favorite')
    if not isinstance(favorite, bool):
        raise HTTPException(
            status_code=400, detail='favorite must be a boolean'
        )
    if state.playlist_shares is None:
        raise HTTPException(status_code=503, detail='Starting up')
    if favorite:
        entry = access.require_playlist_visible(name, request)
        name = str(entry['name'])
    elif not name:
        raise HTTPException(status_code=400, detail='name is required')
    await asyncio.to_thread(
        state.playlist_shares.set_favorite,
        user_id,
        access.playlist_favorite_identity({'name': name}),
        favorite,
    )
    await announce_playlists_changed()
    return {'name': name, 'favorite': favorite}


def _saved_links_for(request: Request) -> tuple[int, SavedLinks]:
    """The signed-in account behind *request* and the saved-links store."""

    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    if state.saved_links is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return user_id, state.saved_links


def _saved_link_target(url: Any) -> LinkTarget:
    """The playlist or album *url* points at, or ``400``."""

    target = saved_link_target(url)
    if target is None:
        raise HTTPException(
            status_code=400,
            detail='Only Spotify, Deezer and YouTube Music playlist and '
            'album links can be saved',
        )
    return target


@router.get('/api/library/saved-links')
async def list_saved_links_endpoint(
    request: Request, url: str = Query('')
) -> dict[str, Any]:
    """The signed-in account's saved links, newest first; with ``url``,
    only the saved link that is that playlist or album (none when it
    isn't saved)."""

    user_id, store = _saved_links_for(request)
    if url:
        link = await asyncio.to_thread(
            store.get, user_id, _saved_link_target(url).url
        )
        links = [link] if link else []
    else:
        links = await asyncio.to_thread(store.list, user_id)
    return {'links': links, 'limit': MAX_SAVED_LINKS}


@router.put('/api/library/saved-links')
async def save_link_endpoint(request: Request) -> dict[str, Any]:
    """Save a playlist or album link for the signed-in account only.
    Saving it again refreshes its name and cover. Nothing is
    downloaded."""

    user_id, store = _saved_links_for(request)
    payload = await deps.json_object(request)
    target = _saved_link_target(payload.get('url'))
    name = payload.get('name', '')
    cover = payload.get('cover', '')
    if not isinstance(name, str) or not isinstance(cover, str):
        raise HTTPException(
            status_code=400, detail='name and cover must be text'
        )
    try:
        return await asyncio.to_thread(
            store.save, user_id, target, name, cover
        )
    except SavedLinksFull as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete('/api/library/saved-links')
async def remove_saved_link_endpoint(
    request: Request, url: str = Query(...)
) -> dict[str, Any]:
    """Forget one of the signed-in account's saved links."""

    user_id, store = _saved_links_for(request)
    canonical = _saved_link_target(url).url
    removed = await asyncio.to_thread(store.remove, user_id, canonical)
    return {'url': canonical, 'removed': removed}


def _owner_of(entry: dict[str, Any]) -> int:
    """The user id that owns the playlist *entry* (``0``: nobody)."""

    if entry.get('owner_id') is not None:
        return int(entry['owner_id'] or 0)
    catalog_names, manual_owners = access.playlist_owner_maps()
    owners = manual_owners if entry.get('manual') else catalog_names
    return int(owners.get(share_key(str(entry.get('name') or '')), 0))


@router.put('/api/library/playlists/visibility')
async def set_playlist_visibility_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Share a playlist you own: ``{name, visibility, shared_with,
    editors?}`` with ``visibility`` ``private`` (the default), ``shared``
    (with the usernames in ``shared_with``) or ``public`` (everyone on
    the server). Viewers only play it; ``editors`` - some of
    ``shared_with``, on a Library playlist - may also add and remove its
    songs (left out: the current editors still on the list stay).
    Liked songs and the Release Radar are never shareable."""

    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    visibility = str(payload.get('visibility') or '').strip().lower()
    if visibility not in VISIBILITIES:
        raise HTTPException(status_code=400, detail='Unknown visibility')
    if is_reserved_playlist(name):
        raise HTTPException(
            status_code=400, detail='This playlist cannot be shared'
        )
    entry = access.require_playlist_visible(name, request, manage=True)
    shares = state.playlist_shares
    if shares is None:
        raise HTTPException(status_code=503, detail='Starting up')
    if visibility != PRIVATE and not access.sharing_enabled():
        raise HTTPException(
            status_code=403, detail='Sharing playlists is turned off'
        )
    owner_id = _owner_of(entry)
    if not owner_id:
        raise HTTPException(
            status_code=400, detail='This playlist has no owner to share it'
        )
    wanted = payload.get('shared_with')
    by_name = {
        username.casefold(): uid
        for uid, username in access._usernames().items()
    }
    user_ids: list[int] = []
    for raw in wanted if isinstance(wanted, list) else []:
        uid = by_name.get(str(raw or '').strip().casefold())
        if uid is None:
            raise HTTPException(status_code=400, detail=f'Unknown user {raw}')
        if uid != owner_id and uid not in user_ids:
            user_ids.append(uid)
    if visibility == SHARED and not user_ids:
        raise HTTPException(
            status_code=400, detail='Choose who to share the playlist with'
        )
    editor_ids = _playlist_editor_ids(
        payload, entry, visibility, user_ids, by_name
    )
    stored = str(entry.get('name') or name)
    await asyncio.to_thread(
        shares.set_visibility, stored, visibility, user_ids, editor_ids
    )
    await announce_playlists_changed()
    usernames = access._usernames()
    editors = (await asyncio.to_thread(shares.editors)).get(
        share_key(stored), []
    )
    return {
        'name': stored,
        'visibility': visibility,
        'shared_with': [
            usernames[uid] for uid in user_ids if uid in usernames
        ],
        'editors': [usernames[uid] for uid in editors if uid in usernames],
    }


def _playlist_editor_ids(
    payload: dict[str, Any],
    entry: dict[str, Any],
    visibility: str,
    user_ids: list[int],
    by_name: dict[str, int],
) -> Optional[list[int]]:
    """The ``editors`` of a visibility change as user ids (``None`` when
    left out: the current ones stay); 400 unless each is on the share
    list of a Library playlist."""

    if 'editors' not in payload:
        return None
    raw = payload['editors']
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail='editors must be a list')
    editor_ids: list[int] = []
    for value in raw:
        uid = by_name.get(str(value or '').strip().casefold())
        if uid is None:
            raise HTTPException(
                status_code=400, detail=f'Unknown user {value}'
            )
        if uid not in editor_ids:
            editor_ids.append(uid)
    if not editor_ids:
        return editor_ids
    if not entry.get('manual'):
        raise HTTPException(
            status_code=400,
            detail='Only playlists made in the Library can have editors',
        )
    if visibility != SHARED or not set(editor_ids) <= set(user_ids):
        raise HTTPException(
            status_code=400,
            detail='Editors must be among the people it is shared with',
        )
    return editor_ids


@router.post('/api/library/playlists/copy')
async def copy_library_playlist_endpoint(request: Request) -> dict[str, Any]:
    """Save a copy of a playlist you can open (your own, one shared with
    you or a public one) as a new playlist of yours, which you can edit.
    ``{name, new_name?}``; songs an admin hid from users are left out."""

    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = access.require_playlist_visible(name, request)
    ctx = app_state.library_context()
    files = await asyncio.to_thread(
        access.filter_paths_for_request,
        list(entry.get('files') or []),
        request,
    )
    taken = existing_playlist_names(ctx.download_dir)
    new_name = str(payload.get('new_name') or '').strip()
    if not new_name:
        base = f'{entry.get("name") or name} (copy)'
        new_name = base
        number = 2
        while new_name.casefold() in taken:
            new_name = f'{base} {number}'
            number += 1
    try:
        result = await asyncio.to_thread(
            copy_playlist,
            ctx,
            files,
            new_name,
            state.manual_playlist_owners,
            deps.request_user_id(request),
            state.playlist_shares,
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return result


def _unlink_imported_playlist(entry: dict[str, Any], name: str) -> None:
    """Forget where an imported playlist came from: its catalog row (and
    cached Spotify tracks and batches), its watch, and move its owner to
    the Library playlists'."""

    owner_id = _owner_of(entry)
    key = share_key(name)
    sid = ''
    catalog = state.playlist_catalog
    if catalog is not None:
        exact = next(
            (n for n in catalog.list_playlist_names() if share_key(n) == key),
            None,
        )
        if exact is not None:
            sid = catalog.spotify_id_for_playlist(exact) or ''
            catalog.delete_playlist(exact)
    if state.manual_playlist_owners is not None and owner_id:
        state.manual_playlist_owners.set_owner(name, owner_id)
    # Nothing rewrites it from a source any more: hidden songs simply
    # aren't in it, and can be added back like any other song.
    if state.playlist_hidden is not None:
        state.playlist_hidden.forget(name)
    if state.monitor_db is not None:
        for watch in state.monitor_db.list_playlists(owner_id or None):
            if watch.kind == KIND_PLAYLIST and (
                share_key(watch.name) == key
                or (sid and watch.spotify_id == sid)
            ):
                state.monitor_db.delete_playlist(watch.id)
    if not sid:
        return
    if state.playlist_batch_store is not None:
        state.playlist_batch_store.delete_for_spotify_playlist(
            sid, user_id=owner_id
        )
    still_used = catalog is not None and any(
        row['spotify_id'] == sid
        for row in catalog.list_playlists_with_spotify_id()
    )
    if state.playlist_spotify_cache is not None and not still_used:
        state.playlist_spotify_cache.delete_playlist(sid)


@router.post('/api/library/playlists/detach')
async def detach_library_playlist_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Make an imported (Spotify / YouTube Music) playlist a Library one
    so it can be edited: tracks and owner stay, the link to its source
    and its watch go. ``{name}``."""

    payload = await deps.json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = access.require_playlist_visible(name, request, manage=True)
    if entry.get('manual'):
        raise HTTPException(
            status_code=409, detail='This playlist can already be edited'
        )
    if is_reserved_playlist(entry['name']):
        raise HTTPException(
            status_code=409, detail='Downtify writes this playlist itself'
        )
    ctx = app_state.library_context()
    try:
        result = await asyncio.to_thread(
            detach_imported_playlist, ctx, str(entry.get('name') or name)
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    try:
        await asyncio.to_thread(
            _unlink_imported_playlist, entry, str(result['name'])
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Could not unlink {!r} from its source', result['name']
        )
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return result


def _require_playlist_hidden() -> PlaylistHiddenSongs:
    if state.playlist_hidden is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return state.playlist_hidden


def _imported_playlist_to_change(
    name: str, request: Optional[Request]
) -> dict[str, Any]:
    """Imported playlist *name*'s entry, when *request* may change it -
    the owner's or, for an admin, anyone's. 409 for a Library playlist
    (it is edited instead) and for the ones Downtify writes itself."""

    entry = access.require_playlist_visible(name, request, manage=True)
    if entry.get('manual') or is_reserved_playlist(entry['name']):
        raise HTTPException(
            status_code=409,
            detail='Songs are removed from a Library playlist, not hidden',
        )
    return entry


def hidden_playlist_songs(
    name: str, request: Optional[Request]
) -> dict[str, Any]:
    """``{name, songs}``: the songs hidden from imported playlist *name*,
    most recently hidden first, each ``{key, label, file, present,
    hidden_at}`` - ``present`` while its file is still in the library."""

    entry = _imported_playlist_to_change(name, request)
    rows = _require_playlist_hidden().items(entry['name'])
    ctx = app_state.library_context()
    return {
        'name': entry['name'],
        'songs': [
            {
                'key': row['key'],
                'label': row['label'],
                'file': row['file'],
                'present': bool(row['file'])
                and resolve_library_file(row['file'], ctx) is not None,
                'hidden_at': row['hidden_at'],
            }
            for row in rows
        ],
    }


async def change_hidden_playlist_songs(
    request: Request, name: str, hide: list[str], show: list[str]
) -> dict[str, Any]:
    """Hide the library files *hide* from imported playlist *name* and
    show the hidden songs *show* (their ``key``) again - for the web page
    and the apps alike. ``{name, hidden, keys, shown, restored, files,
    count}``: ``keys`` are the hidden songs' (what *show* takes to undo
    it); ``restored`` of the ``shown`` songs went back into the playlist
    (the others' files are gone; the source brings them back)."""

    if not hide and not show:
        raise HTTPException(status_code=400, detail='Nothing to hide or show')
    entry = _imported_playlist_to_change(name, request)
    store = _require_playlist_hidden()
    ctx = app_state.library_context()
    stored = str(entry['name'])
    result: dict[str, Any] = {
        'name': stored,
        'hidden': 0,
        'keys': [],
        'shown': 0,
        'restored': 0,
    }
    try:
        if show:
            result.update(
                await asyncio.to_thread(
                    show_playlist_songs,
                    ctx,
                    store,
                    stored,
                    show,
                    catalog=state.playlist_catalog,
                )
            )
        if hide:
            ids = await asyncio.to_thread(
                source_track_ids,
                stored,
                hide,
                catalog=state.playlist_catalog,
                monitor_db=state.monitor_db,
            )
            result.update(
                await asyncio.to_thread(
                    hide_playlist_songs,
                    ctx,
                    store,
                    stored,
                    hide,
                    track_ids=ids,
                    catalog=state.playlist_catalog,
                )
            )
    except HiddenSongsError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    if _navidrome_playlist_sync_on():
        app_state.spawn_task(
            asyncio.to_thread(_sync_navidrome_playlist, stored),
            name='navidrome-sync-hidden-songs',
        )
    await announce_playlists_changed()
    return result


def _navidrome_playlist_sync_on() -> bool:
    settings = state.settings
    return settings.get('sync_navidrome', True) is not False and bool(
        _effective_navidrome_settings(settings).get('enabled')
    )


def _sync_navidrome_playlist(name: str) -> None:
    """Mirror playlist *name*'s M3U into its Navidrome playlist (best
    effort)."""

    settings = state.settings
    ctx = app_state.library_context()
    path = m3u.find_m3u_for_name(ctx.download_dir, name)
    if path is None:
        return
    files = m3u.read_m3u_tracks(
        path, ctx.download_dir, ctx.slskd_dir, tuple(ctx.extra_dirs or ())
    )
    songs = [
        enrich_song_from_library_file(
            {'filename': stored}, ctx.download_dir, ctx.slskd_dir
        )
        for stored in files
    ]
    # A watch named its Navidrome playlist with the source's own name.
    synced = next(iter(catalog_names_for(state.playlist_catalog, name)), name)
    try:
        sync_playlist_to_navidrome(
            synced,
            songs,
            settings,
            navidrome_index=state.navidrome_index,
            download_dir=ctx.download_dir,
            trigger_scan=False,
            cover=path.with_suffix('.jpg'),
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Navidrome sync failed for {!r}', synced
        )


@router.get('/api/library/playlists/details')
async def playlist_details_endpoint(
    request: Request, name: str = Query(..., min_length=1)
) -> dict[str, Any]:
    """What the playlist page filters its songs by, for a playlist the
    caller can open: ``{name, providers, navidrome}`` - ``providers`` is
    ``{file: provider}`` for the songs whose provider is known, and
    ``navidrome`` is ``{enabled, unmatched}``: while Navidrome sync is on,
    the songs that have no Navidrome song id yet."""

    entry = access.require_playlist_visible(name, request)
    files = await asyncio.to_thread(
        access.filter_paths_for_request,
        list(entry.get('files') or []),
        request,
    )
    return await asyncio.to_thread(
        _playlist_details, str(entry['name']), files
    )


@router.get('/api/library/playlists/diagnostics')
async def playlist_diagnostics_endpoint(
    request: Request, name: str = Query(..., min_length=1)
) -> dict[str, Any]:
    """Compare a Spotify playlist with its local and Navidrome records."""

    entry = access.require_playlist_visible(name, request)
    files = await asyncio.to_thread(
        access.filter_paths_for_request,
        list(entry.get('files') or []),
        request,
    )
    return await asyncio.to_thread(
        _playlist_diagnostics, str(entry['name']), files, request
    )


def _playlist_diagnostics(
    name: str, files: list[str], request: Request
) -> dict[str, Any]:
    ctx = app_state.library_context()
    return build_playlist_diagnostics(
        name,
        files,
        PlaylistDiagnosticsContext(
            catalog=state.playlist_catalog,
            spotify_cache=state.playlist_spotify_cache,
            track_index=state.track_index,
            navidrome_index=state.navidrome_index,
            monitor_db=state.monitor_db,
            hidden=state.playlist_hidden,
            settings=state.settings,
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
            is_admin=deps.request_is_admin(request),
            user_id=deps.request_user_id(request),
            navidrome_client=NavidromeClient,
        ),
    )


def _playlist_details(name: str, files: list[str]) -> dict[str, Any]:
    by_file = {
        str(row.get('file') or '').replace('\\', '/'): row
        for row in listing_for_request(app_state.library_context())
    }
    keys = {
        path: entry_content_key(by_file[path]) if path in by_file else ''
        for path in dict.fromkeys(files)
    }
    enabled = (
        _navidrome_playlist_sync_on() and state.navidrome_index is not None
    )
    unmatched: list[str] = []
    if enabled:
        try:
            matched = state.navidrome_index.matched_files(keys)
        except Exception:
            logger.opt(exception=True).warning(
                'Could not read the Navidrome matches of {!r}', name
            )
            matched = set(keys)
        unmatched = [path for path in keys if path not in matched]
    return {
        'name': name,
        'providers': providers_for(state.file_providers, keys),
        'navidrome': {'enabled': enabled, 'unmatched': unmatched},
    }


@router.get('/api/library/playlists/hidden')
async def hidden_playlist_songs_endpoint(
    request: Request, name: str = Query(..., min_length=1)
) -> dict[str, Any]:
    """The songs hidden from an imported playlist you can change."""

    return await asyncio.to_thread(hidden_playlist_songs, name, request)


@router.post('/api/library/playlists/hidden')
async def change_hidden_playlist_songs_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Hide songs from an imported playlist - and keep them out of it
    when its watch or its link brings them back - or show them again:
    ``{name, hide: [library paths], show: [hidden song keys]}``. The
    audio files stay in the library; the source playlist is untouched."""

    payload = await deps.json_object(request)
    return await change_hidden_playlist_songs(
        request,
        str(payload.get('name') or '').strip(),
        _string_list(payload.get('hide')),
        _string_list(payload.get('show')),
    )


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item or '').strip()]


@router.delete('/api/library/playlist')
async def delete_library_playlist_endpoint(
    request: Request,
    playlist_name: str = Query(..., min_length=1),
) -> dict[str, Any]:
    """Delete all tracks in a playlist, its M3U, and catalog entry.

    A user deletes their own playlist only: files others still own
    stay on disk (losing just this owner's row), files nobody else
    owns go like a single delete. The playlists Downtify writes itself
    never take a song with them: deleting the liked one unlikes
    everything, deleting the Release Radar switches it off.
    """

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    if is_liked_playlist(playlist_name):
        # Deleting a playlist deletes its tracks from disk. Here that must
        # only ever mean "unlike everything": the songs are the user's
        # library, the playlist merely lists the ones they hearted.
        await asyncio.to_thread(
            like_service.clear_likes, like_service.likes_scope(request)
        )
        return {
            'ok': True,
            'playlist': playlist_name,
            'files': [],
            'deleted_count': 0,
            'failed_count': 0,
            'failed': [],
            'playlists_affected': [],
            'playlists_refresh_scheduled': False,
        }
    if is_radar_playlist(playlist_name):
        # Likewise: the songs came with the artist watches. Deleting the
        # radar switches it off for whoever does it.
        await release_radar.switch_off(deps.request_user_id(request))
        return {
            'ok': True,
            'playlist': playlist_name,
            'files': [],
            'deleted_count': 0,
            'failed_count': 0,
            'failed': [],
            'playlists_affected': [],
            'playlists_refresh_scheduled': False,
        }

    return await delete_playlist_by_name(request, playlist_name)


async def delete_playlist_by_name(
    request: Request, playlist_name: str
) -> dict[str, Any]:
    """Shared core of both playlist delete endpoints."""

    if is_reserved_playlist(playlist_name):
        # Their songs are the library's, never the playlist's to delete.
        raise HTTPException(
            status_code=409, detail='Downtify writes this playlist itself'
        )
    if deps.request_is_admin(request):

        def _run() -> dict[str, Any]:
            assert state.downloader is not None
            return delete_playlist_from_library(
                playlist_name,
                Path(state.downloader.download_dir),
                state.settings,
                state,
            )

        result = await asyncio.to_thread(_run)
    else:
        match = access.require_playlist_visible(
            playlist_name, request, manage=True
        )
        result = await _delete_owned_playlist(request, match)
    if not result.get('ok'):
        raise HTTPException(
            status_code=400,
            detail=str(result.get('error') or 'Playlist delete failed'),
        )
    affected = set(result.get('playlists_affected') or [])
    if affected:
        await playlist_sync.schedule_playlist_refresh_after_delete(affected)
    result['playlists_refresh_scheduled'] = bool(affected)
    if state.playlist_shares is not None:
        await asyncio.to_thread(state.playlist_shares.forget, playlist_name)
    if state.playlist_hidden is not None:
        await asyncio.to_thread(state.playlist_hidden.forget, playlist_name)
    if state.external_playlist_imports is not None:
        await asyncio.to_thread(
            state.external_playlist_imports.forget, playlist_name
        )
    await announce_playlists_changed()
    return result


async def _delete_owned_playlist(
    request: Request, match: dict[str, Any]
) -> dict[str, Any]:
    """One user's playlist delete (see
    :func:`delete_library_playlist_endpoint`)."""

    name = str(match.get('name') or '')
    user_id = deps.request_user_id(request)

    def _run() -> dict[str, Any]:
        assert state.downloader is not None
        download_dir = Path(state.downloader.download_dir)
        if state.library_trash is not None:
            result = delete_playlist_from_library(
                name, download_dir, state.settings, state
            )
            if state.manual_playlist_owners is not None:
                state.manual_playlist_owners.forget_owner(name)
            return result
        if match.get('manual'):
            result = delete_playlist_from_library(
                name, download_dir, state.settings, state
            )
            if state.manual_playlist_owners is not None:
                state.manual_playlist_owners.forget_owner(name)
            return result
        files = [
            str(item or '').strip().replace('\\', '/')
            for item in (match.get('files') or [])
            if str(item or '').strip()
        ]
        organize = bool(
            state.settings.get('organize_by_artist', False)
            or state.settings.get('organize_by_album', False)
        )
        ctx = app_state.library_context()
        protected = files_used_outside_playlist(
            name, ctx, state, organized=organize
        )
        to_delete: list[str] = []
        released = 0
        for stored in files:
            if stored in protected:
                continue
            action, key = ownership.ownership_action(stored, request)
            if action == 'delete' and key:
                to_delete.append(stored)
            elif action == 'release' and key:
                ownership.release_file_ownership(stored, key, user_id)
                released += 1
        keys = {
            stored: ownership.stored_content_key(stored)
            for stored in to_delete
        }
        batch = delete_library_files(to_delete, ctx, state, log_failures=False)
        for gone in batch.get('deleted') or []:
            if keys.get(gone):
                ownership.forget_deleted_file(gone, keys[gone])
        if state.playlist_catalog is not None:
            state.playlist_catalog.delete_playlist(name)
        shell = remove_playlist_shell(
            name, download_dir, organize_by_artist=organize
        )
        affected = set(batch.get('playlists_affected') or [])
        affected.add(name)
        failed = list(batch.get('failed') or [])
        logger.info(
            'Playlist delete finished for {!r}: {} audio file(s) '
            'removed, {} released, {} failed, {} M3U file(s)',
            name,
            len(batch.get('deleted') or []),
            released,
            len(failed),
            shell['m3u_removed'],
        )
        return {
            'ok': True,
            'playlist': name,
            'files': list(batch.get('deleted') or []),
            'deleted_count': len(batch.get('deleted') or []),
            'released_count': released,
            'failed_count': len(failed),
            'failed': failed,
            'playlists_affected': sorted(affected),
        }

    result = await asyncio.to_thread(_run)
    return result


@router.get('/api/playlists/batches')
async def list_playlist_batches_endpoint(request: Request) -> dict[str, Any]:
    """Tracked Spotify playlist batches (summary from Spotify cache)."""

    scope = batch_jobs.batch_scope(request)
    reports = await asyncio.to_thread(
        batch_jobs.build_playlist_batch_reports, user_id=scope
    )
    return {'playlists': reports, 'count': len(reports)}


@router.get('/api/playlists/batches/{spotify_playlist_id}')
async def get_playlist_batch_detail_endpoint(
    request: Request,
    spotify_playlist_id: str,
    tracks: bool = Query(default=True),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """Completeness for one playlist using cached Spotify track list."""

    scope = batch_jobs.batch_scope(request)
    report = await asyncio.to_thread(
        batch_jobs.report_for_spotify_playlist,
        spotify_playlist_id,
        mode='spotify',
        include_missing_tracks=tracks,
        refresh=refresh,
        user_id=scope,
    )
    if report is None:
        raise HTTPException(status_code=404, detail='Playlist not found')
    return report


@router.post('/api/playlists/batches/{spotify_playlist_id}/link-existing')
async def link_existing_playlist_tracks_endpoint(
    request: Request,
    spotify_playlist_id: str,
) -> dict[str, Any]:
    """Add the playlist's songs the library already holds to it.

    A downloaded Spotify playlist lists a song as missing when no file was
    downloaded *for it*, even if the library has the very same song from
    another download or an existing music folder (issue #550). This links
    each such song - the same ISRC, else the same lead artist, title and
    length - into the playlist (catalog, M3U, Navidrome) without
    downloading anything. ``{linked, missing_count, playlist_name}``.
    """

    if state.downloader is None or state.playlist_catalog is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    sid = str(spotify_playlist_id or '').strip()
    scope = batch_jobs.batch_scope(request)
    meta = (
        batch_jobs.known_spotify_playlist_sources(scope).get(sid)
        if sid
        else None
    )
    if meta is None:
        raise HTTPException(status_code=404, detail='Playlist not found')
    name = str(meta.get('playlist_name') or '').strip()
    added = await _link_library_songs(name, sid)
    report = await asyncio.to_thread(
        batch_jobs.report_for_spotify_playlist,
        sid,
        mode='spotify',
        include_missing_tracks=False,
        refresh=False,
        user_id=scope,
    )
    return {
        'linked': added,
        'missing_count': int((report or {}).get('missing_count') or 0),
        'playlist_name': name,
    }


async def _link_library_songs_for(request: Request, sid: str) -> int:
    """:func:`_link_library_songs` for a playlist *request* may see
    (``0`` for one it can't)."""

    if state.playlist_catalog is None:
        return 0
    meta = batch_jobs.known_spotify_playlist_sources(
        batch_jobs.batch_scope(request)
    ).get(sid)
    if meta is None:
        return 0
    return await _link_library_songs(
        str(meta.get('playlist_name') or '').strip(), sid
    )


async def _link_library_songs(name: str, sid: str) -> int:
    """Link playlist *sid*'s songs the library already holds into its
    catalog and rewrite its M3U / Navidrome playlist when that added
    any. Returns how many songs joined it."""

    before = await asyncio.to_thread(_catalog_track_count, name)
    await asyncio.to_thread(
        batch_jobs.rebuild_playlist_catalog_from_library, name or sid, sid
    )
    added = max(
        0, await asyncio.to_thread(_catalog_track_count, name) - before
    )
    if added:
        await _refresh_playlist_outputs(name)
    logger.info(
        'Playlist {!r}: {} song(s) added from the library', name, added
    )
    return added


def _catalog_track_count(playlist_name: str) -> int:
    if state.playlist_catalog is None or not playlist_name:
        return 0
    return len(state.playlist_catalog.list_tracks(playlist_name))


async def _refresh_playlist_outputs(playlist_name: str) -> None:
    """Rewrite a playlist's M3U and Navidrome playlist from its catalog,
    when those are on."""

    do_m3u, do_navidrome = playlist_refresh_enabled(state.settings)
    if not playlist_name or not (do_m3u or do_navidrome):
        return
    await asyncio.to_thread(
        refresh_playlists_after_moves,
        {playlist_name},
        settings=state.settings,
        downloader=state.downloader,
        playlist_catalog=state.playlist_catalog,
        track_index=state.track_index,
        monitor_db=state.monitor_db,
        navidrome_index=state.navidrome_index,
        navidrome_scan=bool(
            state.settings.get('navidrome', {}).get(
                'scan_after_download', True
            )
        ),
        playlist_spotify_cache=state.playlist_spotify_cache,
        cover_cache=state.cover_cache,
        metadata_cache=state.metadata_cache,
    )


def _purge_playlist_tracking(spotify_playlist_id: str) -> None:
    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        return
    batches_removed = 0
    if state.playlist_batch_store is not None:
        batches_removed = (
            state.playlist_batch_store.delete_for_spotify_playlist(sid)
        )
    if state.playlist_spotify_cache is not None:
        state.playlist_spotify_cache.delete_playlist(sid)
    monitor_removed = False
    if state.monitor_db is not None:
        monitored = state.monitor_db.get_by_spotify_id(sid)
        if monitored is not None:
            state.monitor_db.delete_playlist(monitored.id)
            monitor_removed = True
    logger.info(
        'Playlist delete: cleared tracking for {} '
        '(batch_rows={}, spotify_cache=yes, monitor={})',
        sid,
        batches_removed,
        'removed' if monitor_removed else 'none',
    )


@router.delete('/api/playlists/batches/{spotify_playlist_id}')
async def delete_playlist_batch_endpoint(
    request: Request,
    spotify_playlist_id: str,
) -> dict[str, Any]:
    """Delete playlist audio, catalog, M3U, and batch/monitor/cache tracking."""

    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        raise HTTPException(
            status_code=400, detail='spotify_playlist_id required'
        )
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    scope = batch_jobs.batch_scope(request)
    meta = batch_jobs.known_spotify_playlist_sources(scope).get(sid)
    if meta is None:
        raise HTTPException(status_code=404, detail='Playlist not found')

    playlist_name = str(meta.get('playlist_name') or sid).strip() or sid
    logger.info(
        'Playlist batch delete requested for {!r} (spotify_id={})',
        playlist_name,
        sid,
    )

    if deps.request_is_admin(request):

        def _run() -> dict[str, Any]:
            assert state.downloader is not None
            result = delete_playlist_from_library(
                playlist_name,
                Path(state.downloader.download_dir),
                state.settings,
                state,
            )
            _purge_playlist_tracking(sid)
            return result

        result = await asyncio.to_thread(_run)
    else:
        batch = meta.get('batch')
        if not isinstance(batch, dict) or not batch.get('id'):
            raise HTTPException(status_code=404, detail='Playlist not found')
        result = await delete_playlist_by_name(request, playlist_name)
        if state.playlist_batch_store is not None:
            await asyncio.to_thread(
                state.playlist_batch_store.delete_for_spotify_playlist,
                sid,
                deps.request_user_id(request),
            )
    if not result.get('ok'):
        raise HTTPException(
            status_code=400,
            detail=str(result.get('error') or 'Playlist delete failed'),
        )
    affected = set(result.get('playlists_affected') or [])
    if affected:
        await playlist_sync.schedule_playlist_refresh_after_delete(affected)
    result['spotify_playlist_id'] = sid
    result['playlists_refresh_scheduled'] = bool(affected)
    return result


@router.get('/api/playlists/incomplete')
async def list_incomplete_playlists_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Playlist batches that are still missing tracks vs Spotify."""

    scope = batch_jobs.batch_scope(request)
    reports = await asyncio.to_thread(
        batch_jobs.build_incomplete_playlist_reports, user_id=scope
    )
    return {'playlists': reports, 'count': len(reports)}


@router.post('/api/playlists/incomplete/download-missing')
async def download_missing_playlist_tracks_endpoint(
    request: Request,
    body: dict[str, Any] = Body(...),
) -> dict[str, Any]:
    """Queue only tracks from a Spotify playlist that are not in the library."""

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    spotify_playlist_id = str(body.get('spotify_playlist_id') or '').strip()
    playlist_url = str(body.get('playlist_url') or '').strip()
    if not spotify_playlist_id and playlist_url:
        parsed = spotify.parse_spotify_url(playlist_url)
        if parsed is not None and parsed[0] == 'playlist':
            spotify_playlist_id = parsed[1]
    if not spotify_playlist_id:
        raise HTTPException(
            status_code=400,
            detail='spotify_playlist_id or playlist_url required',
        )

    # Songs the library already holds join the playlist rather than
    # being downloaded a second time (issue #550).
    linked_first = (
        0
        if state.downloader.overwrite_existing_files
        else await _link_library_songs_for(request, spotify_playlist_id)
    )

    playlist_name, resolved_url, missing = await asyncio.to_thread(
        batch_jobs.missing_tracks_for_playlist,
        spotify_playlist_id,
        user_id=batch_jobs.batch_scope(request),
    )
    if not missing:
        if state.playlist_batch_store is not None:
            for batch in state.playlist_batch_store.list_open_batches():
                if batch['spotify_playlist_id'] == spotify_playlist_id:
                    state.playlist_batch_store.mark_complete(batch['id'])
        linked = await asyncio.to_thread(
            batch_jobs.rebuild_playlist_catalog_from_library,
            playlist_name,
            spotify_playlist_id,
        )
        do_m3u, do_navidrome = playlist_refresh_enabled(state.settings)
        if linked and (do_m3u or do_navidrome):
            await asyncio.to_thread(
                refresh_playlists_after_moves,
                {playlist_name},
                settings=state.settings,
                downloader=state.downloader,
                playlist_catalog=state.playlist_catalog,
                track_index=state.track_index,
                monitor_db=state.monitor_db,
                navidrome_index=state.navidrome_index,
                navidrome_scan=bool(
                    state.settings.get('navidrome', {}).get(
                        'scan_after_download', True
                    )
                ),
                playlist_spotify_cache=state.playlist_spotify_cache,
                cover_cache=state.cover_cache,
                metadata_cache=state.metadata_cache,
            )
        return {
            'count': 0,
            'message': 'Playlist already complete',
            'catalog_linked': linked,
            'linked_from_library': linked_first,
            'playlist_refresh': bool(linked and (do_m3u or do_navidrome)),
        }

    generate_m3u = bool(body.get('generate_m3u', True))
    batch_id: Optional[int] = None
    if state.playlist_batch_store is not None:
        batch_id = await asyncio.to_thread(
            state.playlist_batch_store.start_batch,
            spotify_playlist_id,
            playlist_name,
            resolved_url,
            len(missing),
            user_id=deps.request_user_id(request),
        )

    songs: list[dict[str, Any]] = []
    for index, track in enumerate(missing):
        song = dict(track)
        song['downtify_playlist_url'] = resolved_url
        song['downtify_track_order'] = index
        # Named here: the batch works the name out itself, later.
        download_service.mark_queued_by(
            song, 'playlist', playlist_name or '', resolved_url
        )
        songs.append(song)

    result = await batch_jobs.submit_playlist_batch(
        songs,
        resolved_url,
        generate_m3u=generate_m3u,
        batch_id=batch_id,
        user_id=deps.request_user_id(request),
    )
    result['missing_count'] = len(missing)
    result['playlist_name'] = playlist_name
    result['linked_from_library'] = linked_first
    return result


@router.post('/api/playlist/m3u')
async def write_playlist_m3u_endpoint(request: Request) -> dict[str, Any]:
    """Write an M3U for the playlist after the per-track downloads.

    The frontend POSTs ``{playlist_url, tracks: [{filename, title,
    artist, duration}, ...]}``, where ``playlist_url`` is a Spotify,
    Deezer or YouTube Music playlist. The playlist name is resolved server-side
    via :func:`monitor.fetch_playlist` so the existing ``/api/song/url``
    shape stays untouched.
    """

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail='Invalid JSON') from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail='Invalid payload')

    playlist_url = str(payload.get('playlist_url') or '').strip()
    if not playlist_url:
        raise HTTPException(status_code=400, detail='Missing playlist_url')
    source_and_id = parse_playlist_url(playlist_url)
    if source_and_id is None:
        raise HTTPException(
            status_code=400,
            detail='Not a Spotify, Deezer or YouTube Music playlist URL',
        )

    tracks = payload.get('tracks') or []
    if not isinstance(tracks, list):
        raise HTTPException(status_code=400, detail='tracks must be a list')

    try:
        playlist_name, _ = await asyncio.to_thread(
            fetch_playlist, *source_and_id
        )
    except Exception as exc:
        logger.exception('Failed to resolve playlist {}', playlist_url)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    hidden = batch_jobs.hidden_songs_for(playlist_name)
    entries = [
        t
        for t in tracks
        if isinstance(t, dict) and not hidden.hides_file(t.get('filename'))
    ]
    playlist_subdir = m3u.sanitize_playlist_name(playlist_name)
    organize = app_state.organize_enabled()
    target, kept = m3u.write_m3u(
        state.downloader.download_dir,
        playlist_name,
        entries,
        playlist_subdir=None if organize else playlist_subdir,
    )
    if target is None:
        raise HTTPException(
            status_code=400, detail='No tracks resolved to a file on disk'
        )
    await asyncio.to_thread(
        download_playlist_cover,
        *source_and_id,
        target,
        state.settings,
    )
    return {'path': str(target), 'count': kept}
