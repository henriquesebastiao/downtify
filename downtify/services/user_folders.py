"""Each account's own folder in the music folder, for the request at hand
(issue #695). The folders themselves are in
:mod:`downtify.library.user_folders`."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from loguru import logger

from downtify.library import user_folders
from downtify.library.catalog import merge_library_listing_file
from downtify.library.paths import (
    EXTERNAL_LIBRARY_PREFIX,
    SLSKD_LIBRARY_PREFIX,
    locate_library_file,
    slskd_dir_from_downloader,
)
from downtify.services import state as app_state
from downtify.services.state import state


def active() -> bool:
    """Whether new downloads go into each account's own folder."""

    return (
        user_folders.enabled(state.settings) and state.user_folders is not None
    )


def _username(user_id: int) -> str:
    if state.auth is None:
        return ''
    try:
        user = state.auth.users.get(int(user_id))
    except Exception:
        logger.opt(exception=True).debug('Could not read user {}', user_id)
        return ''
    return str((user or {}).get('username') or '')


def folder_for(user_id: int) -> Optional[str]:
    """The folder *user_id* downloads into (``None``: the music folder
    itself - user folders are off, or there's no account)."""

    if not user_id or not active() or state.downloader is None:
        return None
    try:
        known = state.user_folders.folder_of(user_id)
        if known:
            return known
        return state.user_folders.assign(
            user_id,
            _username(user_id),
            Path(state.downloader.download_dir),
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Could not pick the folder of user {}', user_id
        )
        return None


def for_user(song: dict[str, Any], user_id: int) -> dict[str, Any]:
    """*song*, to be downloaded into *user_id*'s folder when there is one.
    A song that names its folder already keeps it."""

    if song.get(user_folders.SONG_KEY):
        return song
    return user_folders.with_folder(song, folder_for(user_id))


def folders() -> dict[int, str]:
    """``{user id: folder}`` (empty when none was ever given out)."""

    if state.user_folders is None:
        return {}
    try:
        return state.user_folders.mapping()
    except Exception:
        logger.opt(exception=True).debug('Could not read user folders')
        return {}


def owner_of(stored_path: Any) -> Optional[int]:
    """The account whose folder holds *stored_path* - also once user
    folders are turned off again: the files are still there."""

    if state.user_folders is None:
        return None
    try:
        return state.user_folders.owner_of(stored_path)
    except Exception:
        logger.opt(exception=True).debug('Could not read user folders')
        return None


def place_for(
    stored: str,
    user_id: int,
    song: Optional[dict[str, Any]] = None,
    subdir: Optional[str] = None,
) -> str:
    """*stored* as *user_id* gets it: a file outside their folder is
    linked into it (see :func:`downtify.library.user_folders.place_file`)
    and that path returned. *stored* itself when user folders are off,
    for no account, or when it couldn't be linked.

    The copy mirrors the file's own path (``alice/A/B.mp3`` becomes
    ``bob/A/B.mp3``), so it matches what was really downloaded; a file
    outside the music folder (slskd's, an external folder's) goes where
    a download of *song* would."""

    folder = folder_for(user_id)
    downloader = state.downloader
    if not folder or downloader is None or not stored:
        return stored
    if user_folders.in_folder(stored, folder):
        return stored
    try:
        outside = stored.startswith((
            SLSKD_LIBRARY_PREFIX,
            EXTERNAL_LIBRARY_PREFIX,
        ))
        if song is not None and outside:
            placed = downloader.place_in_user_folder(
                user_folders.with_folder(song, folder), stored, subdir
            )
        else:
            placed = _place_by_path(stored, folder)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not link {} into the folder of user {}', stored, user_id
        )
        return stored
    if not placed:
        return stored
    if placed != stored:
        try:
            merge_library_listing_file(app_state.library_context(), placed)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not list {} in the library', placed
            )
    return placed


def _place_by_path(stored: str, folder: str) -> Optional[str]:
    """Link *stored* into *folder* at the same path below it."""

    downloader = state.downloader
    download_dir = Path(downloader.download_dir)
    source = locate_library_file(
        stored, download_dir, slskd_dir_from_downloader(downloader)
    )
    if source is None:
        return None
    others = {f for f in folders().values() if f != folder}
    target = user_folders.relocated_path(stored, folder, others)
    return user_folders.place_file(source, download_dir, target)
