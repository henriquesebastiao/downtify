"""The API the Downtify apps use: ``/api/v1``.

Separate from the web app's routes (whose shapes the web app depends on
and which don't change) so this surface can be versioned on its own -
``api_version`` in ``GET /api/server/info`` says which one a server
speaks. Everything is addressed by **track id** (see
:mod:`downtify.library.sync`), never by file path. The full contract,
from discovery to reporting plays, is ``docs/mobile-client-contract.md``.
"""

from __future__ import annotations

import asyncio
import mimetypes
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from loguru import logger

from downtify.auth.core import (
    SIGNED_URL_DEFAULT_TTL,
    SIGNED_URL_MAX_TTL,
    Principal,
)
from downtify.discovery import artist_profile
from downtify.discovery.discover import album_key
from downtify.library import album_covers
from downtify.library.catalog import list_library_entries, resolve_library_file
from downtify.library.mobile_track_ids import resolve_mobile_track_ids
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.library.sync import split_artists
from downtify.player.transcode import (
    FORMATS,
    TranscodeError,
    normalize_bitrate,
    serve_original,
)
from downtify.playlists.likes import content_key_for, is_liked_playlist
from downtify.playlists.manual import (
    MAX_TRACKS_PER_EDIT,
    ManualPlaylistError,
    edit_manual_playlist,
    reorder_manual_playlist,
)
from downtify.services import access, library_events, ownership
from downtify.services import activity as activity_service
from downtify.services import artists as artist_service
from downtify.services import likes as like_service
from downtify.services import state as app_state
from downtify.sources import providers
from downtify.tagging.cover_embed import (
    _image_mime,
    clear_embedded_cover,
    set_embedded_cover,
)
from downtify.tagging.cover_sources import collect_candidate_urls
from downtify.tagging.cover_thumbs import normalize_size
from downtify.tagging.image_size import image_dimensions
from downtify.tagging.lyrics import read_track_lyrics
from downtify.tagging.metadata_edit import edit_file, validate_changes
from downtify.web import deps
from downtify.web.admin_access import admin_user
from downtify.web.routes import library_tools as library_tools_routes
from downtify.web.routes import likes as likes_routes
from downtify.web.routes import playlists as playlists_routes

router = APIRouter(prefix='/api/v1')

#: How long a phone may keep an audio file or cover without asking again.
_PRIVATE_CACHE = 'private, max-age=604800'


def _sync():
    if app_state.state.library_sync is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return app_state.state.library_sync


def _refresh() -> int:
    """Bring the track ids in line with what's on disk; the new cursor."""

    return _sync().refresh(list_library_entries(app_state.library_context()))


def _track_path(
    track_id: str, request: Request
) -> tuple[dict[str, Any], Path]:
    """A track's row and file, or 404."""

    sync = _sync()
    row = sync.row_for(track_id)
    if row is None:
        _refresh()
        row = sync.row_for(track_id)
    if row is None:
        raise HTTPException(status_code=404, detail='Track not found')
    principal = deps.principal_of(request)
    visibility_request = request
    if (
        principal is not None
        and principal.kind == 'signed'
        and app_state.state.auth
    ):
        device = app_state.state.auth.get_device(principal.device_id)
        if device is None or device.get('revoked_at'):
            raise HTTPException(status_code=404, detail='Track not found')
        user_id = int(device.get('user_id') or 0)
        user = app_state.state.auth.users.get(user_id)
        if user is None:
            raise HTTPException(status_code=404, detail='Track not found')
        state = dict(request.scope.get('state') or {})
        state['principal'] = Principal(
            'signed',
            principal.scope,
            principal.device_id,
            user_id,
            device.get('username') or user.get('username') or '',
            user.get('role') or '',
        )
        visibility_request = Request({**request.scope, 'state': state})
    if not access.filter_paths_for_request([row['file']], visibility_request):
        raise HTTPException(status_code=404, detail='Track not found')
    full = resolve_library_file(row['file'], app_state.library_context())
    if full is None:
        raise HTTPException(status_code=404, detail='File not found')
    return row, full


# ── The library ─────────────────────────────────────────────────────────


@router.get('/library')
async def library(
    request: Request,
    response: Response,
    since: int = Query(0, ge=0),
    refresh: bool = Query(False),
) -> Any:
    """Tracks added or changed since *since*, and ids of tracks removed.

    ``{cursor, full, tracks, deleted}``; keep ``cursor`` for next time.
    ``full: true`` means ``tracks`` is the whole library (a first sync, or
    a cursor too old to answer): replace everything you have with it.
    The folder scan behind it is cached for a minute or so;
    ``refresh=true`` (pull to refresh) rescans now - for files added to
    the folder by something other than Downtify.
    """

    if refresh:
        invalidate_library_paths_cache(notify=False, drop_entries=True)
    before = await asyncio.to_thread(_sync().cursor)
    cursor = await asyncio.to_thread(_refresh)
    if cursor != before:
        # Found something new on disk: other apps should sync too.
        library_events.announce_library_changed()
    allowed = access.allowed_entry_keys(request)
    scope = 'a' if allowed is None else deps.request_user_id(request)
    etag = f'"lib-{cursor}-{since}-{scope}"'
    if request.headers.get('if-none-match') == etag:
        return Response(status_code=304, headers={'ETag': etag})
    response.headers['ETag'] = etag
    response.headers['Cache-Control'] = 'private, no-cache'
    return await asyncio.to_thread(
        _sync().changes, since, allowed_keys=allowed
    )


@router.get('/tracks/{track_id}')
def track(track_id: str, request: Request) -> dict[str, Any]:
    row, _full = _track_path(track_id, request)
    return row


@router.get('/tracks/{track_id}/lyrics')
def track_lyrics(track_id: str, request: Request) -> dict[str, Any]:
    """``{synced, plain}``: the ``.lrc`` sidecar and the embedded lyrics."""

    _row, full = _track_path(track_id, request)
    return read_track_lyrics(full)


@router.get('/playlists')
async def playlists(request: Request) -> list[dict[str, Any]]:
    """Downloaded playlists as ``{name, liked, manual, count, track_ids,
    cover, owner, visibility, mine, followed, can_edit_tracks,
    shared_with_me, new, hidden_count}`` - ``cover`` is a path for
    ``GET /playlist-cover?file=`` or ``''``; ``hidden_count`` is how many
    songs the owner hid from an imported playlist (``0`` for everything
    else).

    A user sees their own playlists (and their own liked songs as the
    liked one), those shared with them (``shared_with_me``; ``new`` until
    opened) and public ones: the ones they follow, and - unless they
    switched *Show public playlists* off - the rest. ``mine`` says whether
    it is theirs to change, ``can_edit_tracks`` whether they may add and
    remove its songs (a Library playlist of theirs, or one shared with
    them as an editor), ``owner`` is the owner's username and
    ``visibility`` is ``private``, ``shared`` or ``public``. Own playlists
    also list ``shared_with`` and ``editors`` (usernames).
    """

    await asyncio.to_thread(_refresh)
    found = await asyncio.to_thread(access.playlists_for_request, request)
    paths = [f for p in found for f in p['files']]
    visible = set(
        await asyncio.to_thread(
            access.filter_paths_for_request, paths, request
        )
    )
    ids = await asyncio.to_thread(_sync().ids_for_paths, visible)
    return [
        {
            'name': p['name'],
            'display_name': p.get('display_name', p['name']),
            'liked': p['liked'],
            'manual': bool(p.get('manual')),
            'count': sum(f in visible for f in p['files']),
            'cover': p['cover'],
            'track_ids': [
                ids[f] for f in p['files'] if f in visible and f in ids
            ],
            'owner': p.get('owner', ''),
            'visibility': p.get('visibility', 'private'),
            'mine': bool(p.get('mine', True)),
            'followed': bool(p.get('followed')),
            'can_edit_tracks': bool(p.get('can_edit_tracks')),
            'favorite': bool(p.get('favorite')),
            'shared_with_me': bool(p.get('shared_with_me')),
            'new': bool(p.get('new')),
            'hidden_count': int(p.get('hidden_count') or 0),
            **(
                {'shared_with': p['shared_with']}
                if p.get('shared_with')
                else {}
            ),
            **({'editors': p['editors']} if p.get('editors') else {}),
        }
        for p in found
    ]


def _require_playlist_writer(request: Request) -> None:
    if not deps.request_user_id(request) and not deps.request_is_admin(
        request
    ):
        raise HTTPException(status_code=401, detail='Sign in required')


async def _mobile_playlist_result(
    result: dict[str, Any], request: Request
) -> dict[str, Any]:
    files = list(result.get('files') or [])
    files = await asyncio.to_thread(
        access.filter_paths_for_request, files, request
    )
    ids = await asyncio.to_thread(_sync().ids_for_paths, files)
    response = {
        'name': str(result.get('name') or ''),
        'manual': bool(result.get('manual')),
        'count': len(files),
        'track_ids': [ids[file] for file in files if file in ids],
    }
    for key in ('added', 'removed', 'already'):
        if key in result:
            value = result[key]
            if key == 'already':
                visible = await asyncio.to_thread(
                    access.filter_paths_for_request, value, request
                )
                response[key] = [ids[file] for file in visible if file in ids]
            else:
                response[key] = value
    return response


@router.post('/playlists')
async def create_mobile_playlist(request: Request) -> dict[str, Any]:
    _require_playlist_writer(request)
    _sync()
    payload = await deps.json_object(request)
    name = payload.get('name')
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=400, detail='name is required')
    result = await playlists_routes.create_library_playlist_endpoint(request)
    await playlists_routes.announce_playlists_changed()
    return await _mobile_playlist_result(result, request)


@router.delete('/playlists')
async def delete_mobile_playlist(request: Request) -> dict[str, Any]:
    """Delete a Library playlist (``?name=`` or ``{name}``).

    Only the list goes: its songs stay in the library. An imported
    playlist is refused (``403``) - deleting one deletes its songs from
    disk, which the web Library asks about first - and so is the liked
    one, which is the user's likes rather than a list.
    """

    _require_playlist_writer(request)
    _sync()
    name = await _playlist_name(request)
    entry = access.require_playlist_visible(name, request, manage=True)
    if not entry.get('manual') or is_liked_playlist(entry['name']):
        raise HTTPException(
            status_code=403, detail='Only a Library playlist can be deleted'
        )
    await playlists_routes.delete_playlist_by_name(request, entry['name'])
    return {'name': entry['name'], 'deleted': True}


@router.post('/playlists/rename')
async def rename_mobile_playlist(request: Request) -> dict[str, Any]:
    _require_playlist_writer(request)
    _sync()
    payload = await deps.json_object(request)
    name, new_name = payload.get('name'), payload.get('new_name')
    if (
        not isinstance(name, str)
        or not name.strip()
        or not isinstance(new_name, str)
        or not new_name.strip()
    ):
        raise HTTPException(
            status_code=400, detail='name and new_name are required'
        )
    entry = access.require_playlist_visible(name.strip(), request, manage=True)
    if not entry.get('manual'):
        raise HTTPException(
            status_code=403, detail='Only a Library playlist can be renamed'
        )
    result = await playlists_routes.rename_library_playlist_endpoint(request)
    out = await _mobile_playlist_result(result, request)
    out['previous'] = entry['name']
    return out


@router.post('/playlists/tracks')
async def edit_mobile_playlist_tracks(request: Request) -> dict[str, Any]:
    _require_playlist_writer(request)
    _sync()
    payload = await deps.json_object(request)
    name = payload.get('name')
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=400, detail='name is required')
    groups: dict[str, list[Any]] = {}
    for key in ('add', 'remove'):
        if key in payload and not isinstance(payload[key], list):
            raise HTTPException(
                status_code=400, detail=f'{key} must be a list'
            )
        groups[key] = payload.get(key, [])
    raw_refs = payload.get('remove_entries', [])
    if not isinstance(raw_refs, list):
        raise HTTPException(
            status_code=400, detail='remove_entries must be a list'
        )
    ref_occurrences = []
    for ref in raw_refs:
        if (
            not isinstance(ref, dict)
            or type(ref.get('occurrence', 0)) is not int
            or ref.get('occurrence', 0) < 0
        ):
            raise HTTPException(
                status_code=400, detail='Invalid remove_entries item'
            )
        ref_occurrences.append(ref.get('occurrence', 0))
    if 'allow_duplicates' in payload and not isinstance(
        payload['allow_duplicates'], bool
    ):
        raise HTTPException(
            status_code=400, detail='allow_duplicates must be a boolean'
        )
    total = sum(map(len, groups.values())) + len(raw_refs)
    if total > MAX_TRACKS_PER_EDIT:
        raise HTTPException(
            status_code=400, detail='Too many track references'
        )
    # Validate every id before any lookup, including ids in a later group.
    raw_ids = (
        groups['add']
        + groups['remove']
        + [ref.get('track_id') for ref in raw_refs]
    )
    for track_id in raw_ids:
        if not isinstance(track_id, str) or not track_id.strip():
            raise HTTPException(
                status_code=400, detail='track_ids must be strings'
            )

    entry = await asyncio.to_thread(
        access.require_playlist_visible, name.strip(), request
    )
    if not entry.get('manual'):
        raise HTTPException(
            status_code=403, detail='Only a Library playlist can be edited'
        )
    if not entry.get('mine', True) and not entry.get('can_edit_tracks'):
        raise HTTPException(
            status_code=403, detail='Only an editor can change this playlist'
        )
    resolved = await resolve_mobile_track_ids(
        _sync(),
        raw_ids,
        request,
        refresh=_refresh,
        filter_paths=access.filter_paths_for_request,
    )
    add_end = len(groups['add'])
    remove_end = add_end + len(groups['remove'])
    add_files = resolved[:add_end]
    remove_files = resolved[add_end:remove_end]
    refs = [
        {'file': path, 'occurrence': occurrence}
        for path, occurrence in zip(resolved[remove_end:], ref_occurrences)
    ]
    try:
        result = await asyncio.to_thread(
            edit_manual_playlist,
            app_state.library_context(),
            entry['name'],
            add=add_files,
            remove=remove_files,
            remove_entries=[
                (item['file'], item['occurrence']) for item in refs
            ],
            allow_duplicates=payload.get('allow_duplicates', False),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    if entry.get('visibility', 'private') != 'private':
        await playlists_routes.announce_playlists_changed()
    return await _mobile_playlist_result(result, request)


@router.put('/playlists/order')
async def reorder_mobile_playlist(request: Request) -> dict[str, Any]:
    _require_playlist_writer(request)
    _sync()
    payload = await deps.json_object(request)
    name, ids = payload.get('name'), payload.get('track_ids')
    if (
        not isinstance(name, str)
        or not name.strip()
        or not isinstance(ids, list)
    ):
        raise HTTPException(
            status_code=400, detail='name and track_ids are required'
        )
    if len(ids) > MAX_TRACKS_PER_EDIT:
        raise HTTPException(
            status_code=400, detail='Too many track references'
        )
    if any(not isinstance(item, str) or not item.strip() for item in ids):
        raise HTTPException(
            status_code=400, detail='track_ids must be strings'
        )
    entry = await asyncio.to_thread(
        access.require_playlist_visible, name.strip(), request
    )
    if not entry.get('manual'):
        raise HTTPException(
            status_code=403, detail='Only a Library playlist can be edited'
        )
    if not entry.get('mine', True) and not entry.get('can_edit_tracks'):
        raise HTTPException(
            status_code=403, detail='Only an editor can change this playlist'
        )
    paths = await resolve_mobile_track_ids(
        _sync(),
        ids,
        request,
        refresh=_refresh,
        filter_paths=access.filter_paths_for_request,
    )
    visible = await asyncio.to_thread(
        access.filter_paths_for_request,
        list(entry.get('files') or []),
        request,
    )
    try:
        result = await asyncio.to_thread(
            reorder_manual_playlist,
            app_state.library_context(),
            entry['name'],
            paths,
            visible=set(visible),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    if entry.get('visibility', 'private') != 'private':
        await playlists_routes.announce_playlists_changed()
    return await _mobile_playlist_result(result, request)


@router.get('/usernames')
async def usernames(request: Request) -> dict[str, Any]:
    """``{enabled, usernames}``: who a playlist can be shared with
    (everyone but you) - names only, since users can't list accounts.
    ``enabled`` is the admin's *Allow users to share playlists*."""

    me = deps.request_user_id(request)
    enabled = access.sharing_enabled()
    names = sorted(
        (name for uid, name in access._usernames().items() if uid != me),
        key=str.casefold,
    )
    return {'enabled': enabled, 'usernames': names if enabled else []}


@router.get('/tracks/{track_id}/loudness')
async def track_loudness(track_id: str, request: Request) -> dict[str, Any]:
    """The track's playback loudness profile (see downtify/tagging/loudness.py)."""

    row, _ = await asyncio.to_thread(_track_path, track_id, request)
    return await library_tools_routes.track_loudness(request, str(row['file']))


@router.put('/playlists/favorite')
async def favorite_playlist(request: Request) -> dict[str, Any]:
    """Set the same account preference as the web player."""
    return await playlists_routes.set_playlist_favorite_endpoint(request)


async def _playlist_name(request: Request) -> str:
    name = request.query_params.get('name', '')
    if not name:
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str((payload or {}).get('name') or '')
    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail='name is required')
    return name


def _shares():
    if app_state.state.playlist_shares is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return app_state.state.playlist_shares


@router.post('/playlists/follow')
async def follow_playlist(request: Request) -> dict[str, Any]:
    """Follow a public playlist (``{name}``): it stays in your list and
    follows its owner's changes, until they make it private."""

    name = await _playlist_name(request)
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    entry = access.require_playlist_visible(name, request)
    if entry.get('mine') or entry.get('visibility') != 'public':
        raise HTTPException(
            status_code=400, detail='Only public playlists can be followed'
        )
    await asyncio.to_thread(_shares().follow, user_id, entry['name'], True)
    await playlists_routes.announce_playlists_changed()
    return {'name': entry['name'], 'followed': True}


@router.delete('/playlists/follow')
async def unfollow_playlist(request: Request) -> dict[str, Any]:
    """Stop following a playlist (``?name=``). Idempotent."""

    name = await _playlist_name(request)
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    await asyncio.to_thread(_shares().follow, user_id, name, False)
    await playlists_routes.announce_playlists_changed()
    return {'name': name, 'followed': False}


@router.post('/playlists/seen')
async def playlist_seen(request: Request) -> dict[str, Any]:
    """Clear the *new* marker of a playlist shared with you (``{name}``)."""

    name = await _playlist_name(request)
    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    await asyncio.to_thread(_shares().mark_seen, name, user_id)
    return {'name': name, 'new': False}


@router.get('/playlists/hidden')
async def hidden_songs(request: Request) -> dict[str, Any]:
    """The songs hidden from an imported playlist of yours (``?name=``),
    most recently hidden first: ``{name, songs: [{key, label, track_id,
    hidden_at}]}``. ``track_id`` is ``''`` once the song's file is no
    longer in the library; ``key`` is what ``show`` takes."""

    name = await _playlist_name(request)
    found = await asyncio.to_thread(
        playlists_routes.hidden_playlist_songs, name, request
    )
    files = [song['file'] for song in found['songs'] if song['present']]
    ids = await asyncio.to_thread(_sync().ids_for_paths, files)
    return {
        'name': found['name'],
        'songs': [
            {
                'key': song['key'],
                'label': song['label'],
                'track_id': ids.get(song['file'], '')
                if song['present']
                else '',
                'hidden_at': song['hidden_at'],
            }
            for song in found['songs']
        ],
    }


@router.post('/playlists/hidden')
async def change_hidden_songs(request: Request) -> dict[str, Any]:
    """Hide tracks from an imported playlist of yours, or show hidden
    songs again: ``{name, hide: [track_ids], show: [keys]}``. A hidden
    song leaves the playlist and stays out when its watch or link brings
    it back; the track itself stays in the library. Answers ``{name,
    hidden, keys, shown, restored, count, track_ids}``: ``keys`` undo the
    hide (pass them as ``show``), ``track_ids`` are the playlist's tracks
    after the change."""

    try:
        payload = await request.json()
    except Exception:
        payload = {}
    payload = payload if isinstance(payload, dict) else {}
    name = str(payload.get('name') or '').strip()
    if not name:
        raise HTTPException(status_code=400, detail='name is required')
    paths = [
        (await asyncio.to_thread(_track_path, str(track_id), request))[0][
            'file'
        ]
        for track_id in _strings(payload.get('hide'))
    ]
    result = await playlists_routes.change_hidden_playlist_songs(
        request, name, paths, _strings(payload.get('show'))
    )
    files = list(result.get('files') or [])
    ids = await asyncio.to_thread(_sync().ids_for_paths, files)
    return {
        'name': result['name'],
        'hidden': result['hidden'],
        'keys': result['keys'],
        'shown': result['shown'],
        'restored': result['restored'],
        'count': len(files),
        'track_ids': [ids[f] for f in files if f in ids],
    }


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item or '').strip()]


@router.get('/likes')
async def likes(request: Request) -> dict[str, Any]:
    """The liked tracks, most recently liked first: ``{track_ids}``."""

    store = app_state.state.likes
    if store is None:
        raise HTTPException(status_code=503, detail='Starting up')
    paths = await asyncio.to_thread(
        store.paths, like_service.likes_scope(request)
    )
    ids = await asyncio.to_thread(_sync().ids_for_paths, paths)
    return {'track_ids': [ids[p] for p in paths if p in ids]}


@router.put('/likes')
async def set_like(request: Request) -> dict[str, Any]:
    """Like or unlike a track: ``{track_id, liked}``. Idempotent."""

    try:
        payload = await request.json()
    except Exception:
        payload = {}
    track_id = str((payload or {}).get('track_id') or '')
    if not track_id:
        raise HTTPException(status_code=400, detail='track_id is required')
    row = await asyncio.to_thread(_sync().row_for, track_id)
    if row is None:
        raise HTTPException(status_code=404, detail='Track not found')
    liked = bool(payload.get('liked', True))
    result = await likes_routes.apply_like(
        row['file'], liked, user_id=deps.request_user_id(request)
    )
    await activity_service.log_activity(
        request, 'like' if liked else 'unlike', row['file']
    )
    return {'track_id': track_id, 'liked': result['liked']}


# ── Streaming ───────────────────────────────────────────────────────────

# Players (Android's included) want the registered types, not the
# ``audio/x-flac`` some systems' mime tables give.
_AUDIO_TYPES = {
    '.mp3': 'audio/mpeg',
    '.flac': 'audio/flac',
    '.m4a': 'audio/mp4',
    '.mp4': 'audio/mp4',
    '.ogg': 'audio/ogg',
    '.opus': 'audio/ogg',
    '.wav': 'audio/wav',
}


def audio_media_type(path: Path) -> str:
    return (
        _AUDIO_TYPES.get(path.suffix.lower())
        or mimetypes.guess_type(path.name)[0]
        or 'application/octet-stream'
    )


def _download_name(row: dict[str, Any], extension: str) -> str:
    base = Path(row['file']).stem
    return f"attachment; filename*=UTF-8''{quote(base + extension)}"


async def _wait_or_disconnect(
    request: Request, job: asyncio.Future[Path]
) -> Optional[Path]:
    """The job's result, or ``None`` when the client went away first (the
    job is then cancelled, which stops ffmpeg if nobody else waits)."""

    while True:
        done, _pending = await asyncio.wait({job}, timeout=0.5)
        if done:
            return job.result()
        if await request.is_disconnected():
            job.cancel()
            return None


@router.api_route('/tracks/{track_id}/stream', methods=['GET', 'HEAD'])
async def stream(
    track_id: str,
    request: Request,
    fmt: str = Query('original', alias='format'),
    bitrate: int = Query(0),
    download: bool = Query(False),
) -> Response:
    """The track's audio, with HTTP Range support.

    ``format=original`` (default) is the file as it is. ``opus``, ``aac``
    or ``mp3`` with a ``bitrate`` (kbps) is a transcoded copy - unless the
    original is already lossy and no bigger than that, in which case the
    original comes back (``X-Downtify-Transcoded: no``). ``download=true``
    adds a ``Content-Disposition`` for saving the file.
    """

    row, full = await asyncio.to_thread(_track_path, track_id, request)
    fmt = fmt.lower()
    headers = {'Cache-Control': _PRIVATE_CACHE}
    if fmt != 'original':
        transcoder = app_state.state.transcoder
        kbps = normalize_bitrate(bitrate) or 160
        if fmt not in FORMATS:
            raise HTTPException(status_code=400, detail='Unknown format')
        if transcoder is None or not transcoder.available:
            raise HTTPException(
                status_code=501, detail='Transcoding is not available'
            )
        if not serve_original(row['codec'], int(row['bitrate']), kbps):
            job = asyncio.ensure_future(transcoder.get(full, fmt, kbps))
            try:
                target = await _wait_or_disconnect(request, job)
            except TranscodeError as exc:
                raise HTTPException(status_code=500, detail=str(exc)) from exc
            if target is None:
                logger.debug(
                    'Stream {}: client left during transcode', track_id
                )
                return Response(status_code=499)
            headers['X-Downtify-Transcoded'] = f'{fmt}/{kbps}'
            if download:
                headers['Content-Disposition'] = _download_name(
                    row, FORMATS[fmt].extension
                )
            return FileResponse(
                target, media_type=FORMATS[fmt].media_type, headers=headers
            )
        headers['X-Downtify-Transcoded'] = 'no'
    if download:
        headers['Content-Disposition'] = _download_name(row, full.suffix)
    return FileResponse(
        full, media_type=audio_media_type(full), headers=headers
    )


@router.api_route('/tracks/{track_id}/cover', methods=['GET', 'HEAD'])
async def cover(
    track_id: str, request: Request, size: str = Query('')
) -> Response:
    """The track's cover: ``size=150|300|600`` (longest side, px) or full
    size when omitted. Cached on the server, ETag for conditional GETs."""

    _row, full = await asyncio.to_thread(_track_path, track_id, request)
    thumbs = app_state.state.cover_thumbs
    if thumbs is None:
        raise HTTPException(status_code=503, detail='Starting up')
    found = await asyncio.to_thread(thumbs.get, full, normalize_size(size))
    if found is None:
        raise HTTPException(status_code=404, detail='No cover')
    data, mime, etag = found
    headers = {'ETag': etag, 'Cache-Control': _PRIVATE_CACHE}
    if request.headers.get('if-none-match') == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=data, media_type=mime, headers=headers)


# ── Signed URLs ─────────────────────────────────────────────────────────

_SIGNABLE = (
    '/api/v1/tracks/',
    '/downloads/',
    '/media/',
    '/cover',
    '/playlist-cover',
)


@router.post('/sign')
async def sign(request: Request) -> dict[str, Any]:
    """Signed URLs for players that can't send the device token (a Cast
    receiver): ``{items: [{path, params}], ttl}`` ->
    ``{urls: [...], expires_at}``. Only for a paired app, and only for
    audio and cover paths; ``ttl`` is seconds (default 1 h, at most 24 h).
    """

    principal: Optional[Principal] = (request.scope.get('state') or {}).get(
        'principal'
    )
    if principal is None or not principal.device_id:
        raise HTTPException(
            status_code=400, detail='Only a paired app can sign URLs'
        )
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    items = (payload or {}).get('items')
    if not isinstance(items, list) or not items or len(items) > 500:
        raise HTTPException(status_code=400, detail='items is required')
    try:
        ttl = int(payload.get('ttl') or SIGNED_URL_DEFAULT_TTL)
    except (TypeError, ValueError):
        ttl = SIGNED_URL_DEFAULT_TTL
    ttl = max(60, min(ttl, SIGNED_URL_MAX_TTL))
    signer = app_state.state.auth.signer if app_state.state.auth else None
    if signer is None:
        raise HTTPException(status_code=503, detail='Starting up')
    urls = []
    for item in items:
        path = str((item or {}).get('path') or '')
        params = (item or {}).get('params') or {}
        if not path.startswith(_SIGNABLE) or '..' in path:
            raise HTTPException(
                status_code=400, detail=f'Cannot sign {path!r}'
            )
        if not isinstance(params, dict):
            raise HTTPException(status_code=400, detail='Bad params')
        urls.append(
            signer.sign_url(
                path,
                [(str(k), str(v)) for k, v in params.items()],
                device_id=principal.device_id,
                ttl=ttl,
            )
        )
    return {'urls': urls, 'expires_at': int(time.time()) + ttl}


@router.patch('/tracks/{track_id}/metadata')
async def edit_track_metadata(
    track_id: str, request: Request
) -> dict[str, Any]:
    """Edit tags on one visible track; see the batch endpoint for details."""
    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail='Expected an object')
    results = await _edit_metadata(
        request,
        [track_id],
        payload.get('changes'),
        {track_id: payload.get('revision')},
    )
    result = results[0]
    if result.get('error'):
        raise HTTPException(
            status_code=result['status'], detail=result['error']
        )
    return result


@router.patch('/tracks/metadata/batch')
async def edit_tracks_metadata(request: Request) -> dict[str, Any]:
    """Apply common changes to track IDs, reporting success or failure per track."""
    payload = await request.json()
    if not isinstance(payload, dict) or not isinstance(
        payload.get('track_ids'), list
    ):
        raise HTTPException(status_code=422, detail='track_ids must be a list')
    ids = payload['track_ids']
    if (
        not ids
        or len(ids) > 500
        or any(not isinstance(i, str) or not i for i in ids)
        or len(set(ids)) != len(ids)
    ):
        raise HTTPException(
            status_code=422, detail='Provide 1 to 500 unique track IDs'
        )
    revisions = payload.get('revisions', {})
    if not isinstance(revisions, dict):
        raise HTTPException(
            status_code=422, detail='revisions must be an object'
        )
    return {
        'results': await _edit_metadata(
            request, ids, payload.get('changes'), revisions
        )
    }


async def _edit_metadata(
    request: Request, ids: list[str], changes: Any, revisions: dict[str, Any]
) -> list[dict[str, Any]]:
    principal = deps.principal_of(request)
    if (
        principal is None
        or principal.kind not in {'session', 'device', 'open'}
        or not deps.request_user_id(request)
    ):
        raise HTTPException(status_code=401, detail='Sign in required')
    try:
        changes = validate_changes(changes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await asyncio.to_thread(_refresh)
    results = []
    changed = False
    for track_id in ids:
        try:
            row, full = await asyncio.to_thread(_track_path, track_id, request)
            file = row['file']
            revision = revisions.get(track_id)
            if revision is not None and revision != row.get('revision'):
                raise HTTPException(
                    status_code=409,
                    detail='Track changed; reload and try again',
                )
            old_key = content_key_for(full) or ''
            await asyncio.to_thread(edit_file, full, changes)
            changed = True
            new_key = content_key_for(full) or ''
            if old_key and new_key and old_key != new_key:
                await asyncio.to_thread(
                    ownership.rekey_file_owners, old_key, new_key, file
                )
            await asyncio.to_thread(
                library_tools_routes.after_replacement, file, full
            )
            changed = True
            results.append({'id': track_id, 'ok': True})
        except HTTPException as exc:
            results.append({
                'id': track_id,
                'ok': False,
                'status': exc.status_code,
                'error': exc.detail,
            })
        except (OSError, ValueError, TypeError, KeyError) as exc:
            results.append({
                'id': track_id,
                'ok': False,
                'status': 422,
                'error': str(exc),
            })
        except Exception:
            logger.exception('Could not edit metadata for track {}', track_id)
            results.append({
                'id': track_id,
                'ok': False,
                'status': 500,
                'error': 'Could not edit metadata',
            })
    if changed:
        await asyncio.to_thread(_refresh)
        library_events.announce_library_changed()
    return results


# ── Cover and artist-photo editing ───────────────────────────────────────


_MAX_ALBUM_COVER_TRACKS = 200


def _song_dict_from_row(row: dict[str, Any]) -> dict[str, Any]:
    """The shape :mod:`downtify.tagging.cover_sources` expects."""

    artists = split_artists(
        str(row.get('artist') or ''), str(row.get('album_artist') or '')
    )
    return {
        'name': str(row.get('title') or ''),
        'artists': artists,
        'artist': artists[0] if artists else str(row.get('artist') or ''),
        'album_name': str(row.get('album') or ''),
        'cover_url': '',
        'song_id': '',
    }


def _file_not_writable_error(exc: OSError) -> HTTPException:
    """A 409 response carrying a stable error code for filesystem problems."""

    return HTTPException(
        status_code=409,
        detail={'code': 'file_not_writable', 'message': str(exc)},
    )


async def _read_limited_body(request: Request, limit: int) -> bytes:
    """Stream the request body, rejecting anything larger than *limit*.

    A ``Content-Length`` header above *limit* is rejected immediately
    without reading the body. Otherwise (or when the header is missing)
    the body is read incrementally and the call aborts as soon as more
    than *limit* bytes have arrived. At most ``limit + 1`` bytes are
    ever buffered.
    """

    content_length = request.headers.get('content-length')
    if content_length is not None:
        try:
            if int(content_length) > limit:
                raise HTTPException(status_code=413, detail='File is too large')
        except ValueError:
            pass
    body = bytearray()
    remaining = limit + 1
    async for chunk in request.stream():
        piece = chunk[:remaining] if len(chunk) > remaining else chunk
        body.extend(piece)
        remaining -= len(piece)
        if len(body) > limit:
            raise HTTPException(status_code=413, detail='File is too large')
    return bytes(body)


def _validate_uploaded_image(content: bytes) -> None:
    """Common format check for raw image uploads."""

    if image_dimensions(content) is None:
        raise HTTPException(status_code=422, detail='Not a valid image')


async def _cover_write_finalize(file: str, full: Path, old_key: str) -> None:
    """Ownership rekey + cache refresh after a file's cover changes."""

    new_key = await asyncio.to_thread(content_key_for, full) or ''
    if old_key and new_key and old_key != new_key:
        await asyncio.to_thread(
            ownership.rekey_file_owners, old_key, new_key, file
        )
    await asyncio.to_thread(
        library_tools_routes.after_replacement, file, full, old_key
    )


@router.get('/tracks/{track_id}/cover/candidates')
async def track_cover_candidates(
    track_id: str,
    request: Request,
    limit: int = Query(12, ge=1, le=50),
) -> dict[str, Any]:
    """Cover candidates for *track_id*, URL-only and best-first.

    Provider failures degrade to fewer items rather than a 500.
    """

    row, _full = await asyncio.to_thread(_track_path, track_id, request)
    song = _song_dict_from_row(row)
    try:
        items = await asyncio.to_thread(
            collect_candidate_urls,
            song,
            px=providers.cover_resolution(),
        )
    except Exception:
        logger.exception('Could not list cover candidates for {}', track_id)
        items = []
    return {'items': items[:limit]}


@router.put('/tracks/{track_id}/cover')
async def put_track_cover(
    track_id: str,
    request: Request,
    _admin: int = Depends(admin_user),
) -> dict[str, Any]:
    """Replace the embedded front cover of a single track."""

    content = await _read_limited_body(request, artist_profile.MAX_IMAGE_BYTES)
    _validate_uploaded_image(content)
    row, full = await asyncio.to_thread(_track_path, track_id, request)
    file = row['file']
    old_key = content_key_for(full) or ''
    downloads_root = artist_service.artist_profile_download_dir()
    try:
        await asyncio.to_thread(
            set_embedded_cover, full, content, downloads_root
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OSError as exc:
        raise _file_not_writable_error(exc) from exc
    await _cover_write_finalize(file, full, old_key)
    await asyncio.to_thread(_refresh)
    library_events.announce_library_changed()
    return {'ok': True, 'id': track_id, 'size': len(content)}


@router.delete('/tracks/{track_id}/cover')
async def delete_track_cover(
    track_id: str,
    request: Request,
    _admin: int = Depends(admin_user),
) -> dict[str, Any]:
    """Remove the embedded front cover of a single track."""

    row, full = await asyncio.to_thread(_track_path, track_id, request)
    file = row['file']
    old_key = content_key_for(full) or ''
    downloads_root = artist_service.artist_profile_download_dir()
    try:
        await asyncio.to_thread(clear_embedded_cover, full, downloads_root)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OSError as exc:
        raise _file_not_writable_error(exc) from exc
    await _cover_write_finalize(file, full, old_key)
    await asyncio.to_thread(_refresh)
    library_events.announce_library_changed()
    return {'ok': True, 'id': track_id}


@router.put('/albums/cover')
async def put_album_cover(
    request: Request,
    album: str = Query(...),
    album_artist: str = Query(''),
    _admin: int = Depends(admin_user),
) -> dict[str, Any]:
    """Embed a cover into every track of an album and refresh cover.jpg."""

    album = album.strip()
    if not album:
        raise HTTPException(status_code=400, detail='album is required')
    content = await _read_limited_body(request, artist_profile.MAX_IMAGE_BYTES)
    _validate_uploaded_image(content)

    wanted = album_key(album_artist, album)
    sync = _sync()
    tracks = [
        t
        for t in sync.changes(0)['tracks']
        if album_key(
            str(t.get('album_artist') or t.get('artist') or ''),
            str(t.get('album') or ''),
        )
        == wanted
    ]
    if not tracks:
        raise HTTPException(status_code=404, detail='Album not found')
    if len(tracks) > _MAX_ALBUM_COVER_TRACKS:
        raise HTTPException(
            status_code=400,
            detail=f'Album has more than {_MAX_ALBUM_COVER_TRACKS} tracks',
        )

    updated = 0
    failed: list[dict[str, Any]] = []
    changed = False
    folders: set[Path] = set()
    for t in tracks:
        track_id = t['id']
        try:
            row, full = await asyncio.to_thread(_track_path, track_id, request)
        except HTTPException as exc:
            failed.append({'id': track_id, 'error': exc.detail})
            continue
        file = row['file']
        folders.add(full.parent)
        old_key = content_key_for(full) or ''
        downloads_root = artist_service.artist_profile_download_dir()
        try:
            await asyncio.to_thread(
                set_embedded_cover, full, content, downloads_root
            )
        except (OSError, ValueError) as exc:
            failed.append({'id': track_id, 'error': str(exc)})
            continue
        await _cover_write_finalize(file, full, old_key)
        updated += 1
        changed = True

    for folder in folders:
        album_covers.save_folder_cover(folder, content)

    if changed:
        await asyncio.to_thread(_refresh)
        library_events.announce_library_changed()
    return {'updated': updated, 'failed': failed}


@router.get('/artists/{name}/photo')
async def get_artist_photo(
    name: str,
    v: Optional[str] = Query(None),
) -> Response:
    """Serve a stored artist photo to any signed-in client.

    The web UI's ``GET /api/artists/art`` still returns ``/downloads/...``
    paths, which work for browsers but not for paired devices that need a
    stable, token-authenticated route. This endpoint resolves the name with
    the same sanitisation the artist-image store uses, sniffs the actual
    image format, and streams the file with a private cache header. The
    optional ``?v=`` query parameter is ignored except as a cache buster.
    """

    name = name.strip()
    if not name:
        raise HTTPException(
            status_code=404,
            detail={'code': 'artist_photo_not_found'},
        )
    download_dir = artist_service.artist_profile_download_dir()
    path = artist_profile.image_path_for(
        download_dir, name, artist_profile.KIND_PHOTO
    )
    expected_dir = (
        Path(download_dir)
        / artist_profile._DIRNAMES[artist_profile.KIND_PHOTO]
    )
    if not path.resolve().is_relative_to(expected_dir.resolve()):
        raise HTTPException(
            status_code=404,
            detail={'code': 'artist_photo_not_found'},
        )
    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail={'code': 'artist_photo_not_found'},
        )
    head = await asyncio.to_thread(lambda p=path: p.open('rb').read(12))
    return FileResponse(
        path,
        media_type=_image_mime(head),
        headers={'Cache-Control': _PRIVATE_CACHE},
    )


@router.put('/artists/{name}/photo')
async def put_artist_photo(
    request: Request,
    name: str,
    _admin: int = Depends(admin_user),
) -> dict[str, Any]:
    """Upload a photo for *name* using the same storage as the web picker."""

    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail='name is required')
    content = await _read_limited_body(request, artist_profile.MAX_IMAGE_BYTES)
    _validate_uploaded_image(content)
    download_dir = artist_service.artist_profile_download_dir()
    try:
        await asyncio.to_thread(
            artist_profile.save_image,
            download_dir,
            name,
            artist_profile.KIND_PHOTO,
            content,
            source='upload',
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    version = artist_profile.image_version_for(
        download_dir, name, artist_profile.KIND_PHOTO
    )
    return {'ok': True, 'name': name, 'photo_version': version or 0}


@router.delete('/artists/{name}/photo')
async def delete_artist_photo(
    request: Request,
    name: str,
    _admin: int = Depends(admin_user),
) -> dict[str, Any]:
    """Delete the saved photo for *name*."""

    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail='name is required')
    download_dir = artist_service.artist_profile_download_dir()
    version = (
        artist_profile.image_version_for(
            download_dir, name, artist_profile.KIND_PHOTO
        )
        or 0
    )
    await asyncio.to_thread(
        artist_profile.delete_image,
        download_dir,
        name,
        artist_profile.KIND_PHOTO,
    )
    return {'ok': True, 'name': name, 'photo_version': version}
