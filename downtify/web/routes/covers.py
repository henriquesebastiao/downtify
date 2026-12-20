"""Check and upgrade playlist and album pictures (admins).

The same job is started from Settings (Downloads), the Doctor and the
Maintenance page; see :mod:`downtify.playlists.cover_upgrade`.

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
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Body, Depends, HTTPException
from loguru import logger

from downtify.library import album_covers
from downtify.library.catalog import list_library_entries
from downtify.library.paths import locate_library_file
from downtify.maintenance import gate, jobs
from downtify.monitor import core as monitor
from downtify.playlists import cover_upgrade
from downtify.services import state as app_state
from downtify.web.admin_access import admin_user

router = APIRouter(prefix='/api/covers', dependencies=[Depends(admin_user)])

#: Watches whose picture comes from a service that has one.
_SOURCES_WITH_PICTURES = (
    monitor.SOURCE_SPOTIFY,
    monitor.SOURCE_YOUTUBE_MUSIC,
    monitor.SOURCE_DEEZER,
    monitor.SOURCE_APPLE_MUSIC,
)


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
