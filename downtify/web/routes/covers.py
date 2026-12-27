"""Change a song's or an album's cover by hand, and check and upgrade
playlist and album pictures (admins).

``GET /api/covers/search``
    ``?q=``: album covers to pick from, ``[{source, name, artist,
    image_url, thumb_url}]`` (see :func:`downtify.tagging.cover_sources.search_covers`).
``POST /api/covers/change``
    ``{files, image}``: make *image* - an ``https://`` address or a
    ``data:`` URL of a picture from the admin's device - the cover of
    those library songs -> ``{changed: [{file, added}], failed: [{file,
    error}]}`` (issue #856, see :mod:`downtify.tagging.cover_write`);
    ``added`` is the song's new time, as ``GET /tracks`` lists it.

The check of playlist and album pictures is the same job wherever it is
started: Settings (Downloads), the Doctor or the Maintenance page; see
:mod:`downtify.playlists.cover_upgrade`.

``GET /api/covers/check``
    The running or last check.
``POST /api/covers/check``
    ``{"look_only": true}`` lists what could be bigger and writes
    nothing; ``false`` also replaces those pictures. Takes its turn with
    the other big library jobs (202 while waiting).
``POST /api/covers/check/stop``
    Stop after the playlist or album in hand.
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from loguru import logger

from downtify.library import album_covers, library_only
from downtify.library.catalog import list_library_entries, resolve_library_file
from downtify.library.paths import locate_library_file
from downtify.maintenance import gate, jobs
from downtify.monitor import core as monitor
from downtify.playlists import cover_upgrade
from downtify.playlists.likes import content_key_for
from downtify.services import activity as activity_service
from downtify.services import library_events, ownership
from downtify.services import state as app_state
from downtify.tagging import cover_sources, cover_write
from downtify.web import deps
from downtify.web.admin_access import admin_user
from downtify.web.routes.library_tools import after_replacement

router = APIRouter(prefix='/api/covers', dependencies=[Depends(admin_user)])

#: Watches whose picture comes from a service that has one.
_SOURCES_WITH_PICTURES = (
    monitor.SOURCE_SPOTIFY,
    monitor.SOURCE_YOUTUBE_MUSIC,
    monitor.SOURCE_DEEZER,
)


#: Songs changed in one request: the largest box sets, not a library.
MAX_CHANGED_FILES = 500
#: The picture as base64 (a third larger), and the list of songs.
_MAX_CHANGE_BODY = cover_write.MAX_IMAGE_BYTES * 4 // 3 + 1024 * 1024
_FETCH_TIMEOUT = 20


async def _change_request(request: Request) -> tuple[list[str], str]:
    """The songs and the picture asked for, or the matching error."""

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > _MAX_CHANGE_BODY:
            raise HTTPException(status_code=413, detail='File is too large')
    try:
        payload = json.loads(bytes(body))
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail='Invalid request')
    files, image = payload.get('files'), payload.get('image')
    if (
        not isinstance(files, list)
        or not files
        or len(files) > MAX_CHANGED_FILES
        or not all(isinstance(file, str) and file.strip() for file in files)
    ):
        raise HTTPException(
            status_code=400,
            detail=f'files must list 1 to {MAX_CHANGED_FILES} songs',
        )
    if not isinstance(image, str) or not image.strip():
        raise HTTPException(status_code=400, detail='image is required')
    names = [file.strip().replace('\\', '/') for file in files]
    return list(dict.fromkeys(names)), image.strip()


def _picture_bytes(image: str) -> bytes:
    """The picture behind a ``data:`` URL or a web address."""

    if image.startswith('data:'):
        head, _, encoded = image.partition(',')
        if not head.endswith(';base64'):
            raise ValueError('Not a valid image')
        try:
            return base64.b64decode(encoded, validate=True)
        except ValueError as exc:
            raise ValueError('Not a valid image') from exc
    if not image.lower().startswith(('http://', 'https://')):
        raise ValueError('Not a valid image')
    with library_only.policy.external(app_state.state.settings):
        try:
            resp = httpx.get(
                image, timeout=_FETCH_TIMEOUT, follow_redirects=True
            )
            resp.raise_for_status()
        except Exception as exc:
            logger.opt(exception=True).debug(
                'Cover fetch failed for {}', image[:200]
            )
            raise ValueError('Could not fetch that image') from exc
    return resp.content


def _change_one(file: str, data: bytes) -> tuple[Path | None, str]:
    """Write *data* into one song: its path, or ``None`` and why not."""

    full = resolve_library_file(file, app_state.library_context())
    if full is None:
        return None, 'File not found'
    old_key = content_key_for(full) or ''
    try:
        cover_write.replace_cover(full, data)
    except PermissionError:
        return None, 'Read-only file'
    except ValueError as exc:
        return None, str(exc)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not change the cover of {}', file
        )
        return None, 'Could not rewrite the file'
    # Tags rewritten: what is keyed by the file's content (owners, hidden
    # rules) follows it, and so do the caches that describe it.
    new_key = content_key_for(full) or ''
    if old_key and new_key and new_key != old_key:
        ownership.rekey_file_owners(old_key, new_key, file)
    after_replacement(file, full)
    return full, ''


def _change(files: list[str], image: str) -> dict[str, Any]:
    data = cover_write.prepare(_picture_bytes(image))
    changed: dict[str, Path] = {}
    failed: list[dict[str, str]] = []
    for file in files:
        full, error = _change_one(file, data)
        if full is None:
            failed.append({'file': file, 'error': error})
        else:
            changed[file] = full
    songs = set(changed.values())
    for folder in {full.parent for full in songs}:
        album_covers.follow_picked_cover(folder, data, songs)
    return {
        'changed': [
            {'file': file, 'added': int(full.stat().st_mtime)}
            for file, full in changed.items()
        ],
        'failed': failed,
    }


@router.get('/search', dependencies=[Depends(deps.library_only_guard)])
def search_covers(q: str = Query('')) -> list[dict[str, str]]:
    query = q.strip()
    return cover_sources.search_covers(query) if query else []


@router.post('/change')
async def change_cover(request: Request) -> dict[str, Any]:
    files, image = await _change_request(request)
    try:
        result = await asyncio.to_thread(_change, files, image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result['changed']:
        library_events.announce_library_changed()
        await activity_service.log_activity(
            request,
            'cover_changed',
            result['changed'][0]['file'],
            {'count': len(result['changed'])},
        )
    return result


def _lookup(source: str, playlist_id: str) -> Callable[[], str]:
    def lookup() -> str:
        return monitor.fetch_playlist_cover_url(source, playlist_id)

    return lookup


def playlist_targets() -> list[cover_upgrade.PlaylistTarget]:
    """Every watched playlist with a picture saved beside its M3U."""

    state = app_state.state
    db, downloader = state.monitor_db, state.downloader
    if db is None or downloader is None:
        return []
    out: list[cover_upgrade.PlaylistTarget] = []
    seen: set[str] = set()
    for watch in db.list_playlists():
        if watch.kind != monitor.KIND_PLAYLIST:
            continue
        if watch.source not in _SOURCES_WITH_PICTURES:
            continue
        path = monitor.saved_watch_cover(watch, downloader)
        if path is None or str(path) in seen:
            continue
        seen.add(str(path))
        out.append(
            cover_upgrade.PlaylistTarget(
                name=watch.name,
                m3u_path=path,
                lookup=_lookup(watch.source, watch.spotify_id),
            )
        )
    return out


def album_targets() -> list[cover_upgrade.AlbumTarget]:
    """Every folder in the download folder that has a ``cover.jpg`` and
    songs, with each song's cover size as the library listing knows it.
    Folders of an existing music folder (Settings > Library) are the
    owner's and are left out."""

    ctx = app_state.library_context()
    root = Path(ctx.download_dir).resolve()
    folders: dict[Path, list[tuple[Path, int]]] = defaultdict(list)
    for entry in list_library_entries(ctx):
        stored = str(entry.get('file') or '')
        if not stored:
            continue
        full = locate_library_file(
            stored, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        if full is None:
            continue
        folder = full.parent
        try:
            inside = folder.resolve().is_relative_to(root)
        except OSError:
            inside = False
        if not inside or folder == root:
            continue
        folders[folder].append((full, int(entry.get('cover_px') or 0)))
    out: list[cover_upgrade.AlbumTarget] = []
    for folder, songs in folders.items():
        if not (folder / album_covers.COVER_NAME).is_file():
            continue
        try:
            name = folder.resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            name = folder.name
        out.append(cover_upgrade.AlbumTarget(folder, name, songs))
    out.sort(key=lambda target: target.name.casefold())
    return out


def _prepare() -> tuple[
    list[cover_upgrade.PlaylistTarget], list[cover_upgrade.AlbumTarget]
]:
    return playlist_targets(), album_targets()


def starter(look_only: bool) -> Callable[[], dict[str, Any]]:
    """Start a check (blocking): for the Maintenance page and the route."""

    def start() -> dict[str, Any]:
        try:
            return cover_upgrade.check.start(_prepare, look_only=look_only)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return start


def _build_cover_upgrade(options: dict[str, Any]) -> Callable[[], Any]:
    """The start of a run made from its saved options: one whose turn
    comes after a restart, or one the Maintenance page asked for (it
    sends none, and its button upgrades the covers)."""

    return starter(bool(options.get('look_only', False)))


# The coordinator only gives a turn to a kind it finds in the registry.
jobs.register(
    jobs.JobSpec(
        'cover_upgrade',
        'Upgrade playlist and album covers',
        'Maintenance',
        'covers',
        'Covers',
        # The Doctor shows the check (its "Covers" section).
        section='doctor',
        build=_build_cover_upgrade,
        # Listing the library can take a while: a worker thread.
        on_loop=False,
    )
)


def refuse_if_running() -> None:
    if cover_upgrade.check.active:
        raise HTTPException(
            status_code=409, detail='A cover check is already running'
        )


@router.get('/check')
async def check_status() -> dict[str, Any]:
    return cover_upgrade.check.status()


@router.post('/check')
async def check_start(payload: dict[str, Any] = Body(default={})) -> Any:
    refuse_if_running()
    look_only = bool((payload or {}).get('look_only', True))
    logger.info(
        'Cover check started ({})', 'look only' if look_only else 'upgrade'
    )
    return await gate.run(
        'cover_upgrade',
        starter(look_only),
        options={'look_only': look_only},
        on_loop=False,
    )


@router.post('/check/stop')
async def check_stop() -> dict[str, Any]:
    cover_upgrade.check.stop()
    return await asyncio.to_thread(cover_upgrade.check.status)
