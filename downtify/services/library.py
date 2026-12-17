"""Library workflows shared by several routers: external folders, matching songs against the library, album overrides and upgrade progress."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import (
    Any,
)

from fastapi import (
    Request,
)

from downtify.library.catalog import listing_for_request
from downtify.library.external import (
    extra_dirs_from_settings,
)
from downtify.library.external_sync import (
    folders_removed,
    unmap_extra_folder,
)
from downtify.library.match import (
    LibraryMatcher,
    build_matcher,
    request_sources,
)
from downtify.library.paths import (
    slskd_dir_from_downloader,
)
from downtify.monitor.core import LibraryStores
from downtify.services import access, ownership
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.services.state import state


def unmap_extra_roots(
    roots: list[Path], settings_for_dirs: dict[str, Any]
) -> dict[str, Any]:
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
    extra = extra_dirs_from_settings(
        settings_for_dirs, download_dir, slskd_dir
    )
    unmapped = 0
    folder_ids: list[str] = []
    for root in roots:
        info = unmap_extra_folder(
            root,
            download_dir=download_dir,
            slskd_dir=slskd_dir,
            extra_dirs=extra,
            cover_cache=state.cover_cache,
            metadata_cache=state.metadata_cache,
            playlist_catalog=state.playlist_catalog,
            track_index=state.track_index,
            likes=state.likes,
            navidrome_index=state.navidrome_index,
        )
        unmapped += int(info.get('unmapped') or 0)
        folder_ids.append(str(info.get('folder_id') or ''))
    return {'unmapped': unmapped, 'folder_ids': folder_ids}


def unmap_removed_extra_folders(
    before: dict[str, Any], after: dict[str, Any]
) -> None:
    roots = folders_removed(before, after)
    if roots:
        unmap_extra_roots(roots, before)


def album_override_for(song: dict[str, Any]) -> dict[str, Any]:
    """What an admin set by hand for *song*'s album (see
    ``compilation.CompilationMarks``) - the downloader's
    ``album_override``."""

    marks = state.compilation_marks
    return marks.override_for(song) if marks is not None else {}


def broadcast_upgrade_progress(status: dict[str, Any]) -> None:
    """Push upgrade progress to connected clients from the worker thread."""

    loop = state.loop
    if loop is None:
        return
    asyncio.run_coroutine_threadsafe(
        state.connections.broadcast({
            'type': 'library_upgrade',
            'upgrade': status,
        }),
        loop,
    )


def library_matcher(request: Request, songs: list[Any]) -> LibraryMatcher:
    return build_matcher(
        app_state.library_context(),
        allowed_keys=access.allowed_entry_keys(request),
        track_index=state.track_index,
        download_sources=state.download_sources,
        sources=request_sources(songs),
    )


def library_stores() -> LibraryStores:
    """The library stores Playlist Monitor sweeps keep up to date."""

    return LibraryStores(
        track_index=state.track_index,
        playlist_catalog=state.playlist_catalog,
        navidrome_index=state.navidrome_index,
        metadata_cache=state.metadata_cache,
        cover_cache=state.cover_cache,
        playlist_spotify_cache=state.playlist_spotify_cache,
        track_owners=state.track_owners,
        playlist_hidden=state.playlist_hidden,
        listing=lambda: listing_for_request(app_state.library_context()),
        playlist_shares=state.playlist_shares,
        external_playlist_imports=state.external_playlist_imports,
        manual_playlist_owners=state.manual_playlist_owners,
        named_by_user=ownership.named_by_user,
        user_folder=user_folder_service.folder_for,
        music_video=download_service.schedule_music_video,
    )
