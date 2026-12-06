"""A folder of their own for each account in the music folder (issue #695).

With **Separate folder for each user** on (the ``user_folders`` setting),
what an account downloads is saved under ``<music folder>/<its folder>/``
instead of straight into the music folder, so another app - a Navidrome
library per person, a phone syncing one folder - sees each person's music
apart. Nothing else changes: the layout below that folder is the usual one
(organize by artist/album, playlist folders, the output template), and the
files already in the library stay where they are.

An account's folder is named after its username the first time it is
needed, and then kept (:class:`UserFolders`): renaming the account doesn't
move its music, so a media server pointed at the folder keeps working. A
name already taken by a folder that isn't empty (an artist's folder from
before, say) gets the account id added (``alice-3``).

A song someone else already has is not downloaded twice: it is linked into
the account's folder (:func:`place_file`) - a hard link, so it takes no
extra space when the disk allows one, else a copy. The two files are then
two songs, one per folder, and deleting one leaves the other.

Downloads nobody asked for (an ownerless watch, the server itself) keep
going to the music folder itself.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import threading
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any, Mapping, Optional

from loguru import logger

from downtify.core.db.config import Dialect
from downtify.core.db.core import Connection, Database, as_database
from downtify.downloads.naming import sanitize_file_name
from downtify.library.paths import (
    EXTERNAL_LIBRARY_PREFIX,
    SLSKD_LIBRARY_PREFIX,
)

#: The setting (Settings → Library) that turns user folders on.
SETTING = 'user_folders'
#: The key a song carries the folder it is downloaded into under
#: (read by :class:`downtify.downloads.downloader.Downloader`).
SONG_KEY = '_user_folder'
#: Files that travel with a song when it is linked into another folder.
_SIDECAR_SUFFIXES = ('.lrc',)
#: An album folder's cover, linked along into a folder that has none.
ALBUM_COVER = 'cover.jpg'


def enabled(settings: Mapping[str, Any]) -> bool:
    """Whether each account downloads into a folder of its own."""

    return settings.get(SETTING) is True


def clean_folder(name: Any) -> str:
    """*name* as one folder name (``''`` when nothing usable is left)."""

    cleaned = sanitize_file_name(str(name or ''))
    return '' if cleaned in {'unknown', '.', '..'} else cleaned


def norm_path(stored_path: Any) -> str:
    return str(stored_path or '').strip().replace('\\', '/').lstrip('/')


def top_folder(stored_path: Any) -> str:
    """The first folder of a library path (``''`` for a file at the top
    of the music folder)."""

    parts = norm_path(stored_path).split('/')
    return parts[0] if len(parts) > 1 else ''


def in_folder(stored_path: Any, folder: str) -> bool:
    """Whether *stored_path* is inside *folder* (case ignored)."""

    return bool(folder) and top_folder(stored_path).casefold() == (
        folder.casefold()
    )


def with_folder(song: dict[str, Any], folder: Optional[str]) -> dict[str, Any]:
    """*song* to be downloaded into *folder* (unchanged without one)."""

    if not folder or song.get(SONG_KEY) == folder:
        return song
    return {**song, SONG_KEY: folder}


def song_folder(song: Mapping[str, Any]) -> str:
    return clean_folder(song.get(SONG_KEY)) if song.get(SONG_KEY) else ''


def _folder_taken(download_dir: Path, name: str) -> bool:
    """Whether a folder spelled *name* (case ignored) already holds
    something in *download_dir* - an empty one can be adopted."""

    try:
        entries = list(download_dir.iterdir())
    except OSError:
        return False
    for entry in entries:
        if entry.name.casefold() != name.casefold():
            continue
        try:
            if not entry.is_dir() or any(entry.iterdir()):
                return True
        except OSError:
            return True
    return False


class UserFolders:
    """``user_folders`` rows: the folder each account downloads into."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        self._lock = threading.Lock()
        self._cache: Optional[dict[int, str]] = None
        self._init_db()

    def _connect(self) -> AbstractContextManager[Connection]:
        return self.db.connect()

    def _init_db(self) -> None:
        # PostgreSQL gets its schema from the migrations.
        if self.db.dialect is not Dialect.SQLITE:
            return
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_folders (
                    user_id INTEGER PRIMARY KEY,
                    folder TEXT NOT NULL UNIQUE
                )
            """)

    def mapping(self) -> dict[int, str]:
        """``{user id: folder}`` of every account that has one."""

        with self._lock:
            if self._cache is None:
                with self._connect() as conn:
                    rows = conn.execute(
                        'SELECT user_id, folder FROM user_folders'
                    ).fetchall()
                self._cache = {
                    int(row['user_id']): str(row['folder']) for row in rows
                }
            return dict(self._cache)

    def folder_of(self, user_id: int) -> Optional[str]:
        """*user_id*'s folder, if one was given out already."""

        return self.mapping().get(int(user_id or 0))

    def owner_of(self, stored_path: Any) -> Optional[int]:
        """The account whose folder holds *stored_path*, if any."""

        top = top_folder(stored_path).casefold()
        if not top:
            return None
        for user_id, folder in self.mapping().items():
            if folder.casefold() == top:
                return user_id
        return None

    def assign(
        self, user_id: int, username: str, download_dir: Path
    ) -> Optional[str]:
        """*user_id*'s folder, giving it one named after *username* the
        first time (``None`` for no account or an unusable name)."""

        user_id = int(user_id or 0)
        if not user_id:
            return None
        known = self.folder_of(user_id)
        if known:
            return known
        base = clean_folder(username)
        if not base:
            return None
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(
                    'SELECT user_id, folder FROM user_folders'
                ).fetchall()
                taken = {str(row['folder']).casefold() for row in rows}
                for row in rows:
                    if int(row['user_id']) == user_id:
                        self._cache = None
                        return str(row['folder'])
                folder = base
                if folder.casefold() in taken or _folder_taken(
                    Path(download_dir), folder
                ):
                    folder = f'{base}-{user_id}'
                conn.execute(
                    'INSERT INTO user_folders (user_id, folder) VALUES (?, ?)',
                    (user_id, folder),
                )
            self._cache = None
        logger.info('User {} downloads into the folder {!r}', user_id, folder)
        return folder


def _link_or_copy(source: Path, target: Path) -> None:
    """A hard link to *source* at *target* (no extra space), else a copy."""

    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def place_file(
    source: Path,
    download_dir: Path,
    target_rel: str,
) -> Optional[str]:
    """Put the song at *source* at *target_rel* (a library path) too and
    return that path; ``None`` when it couldn't be.

    A file already at *target_rel* is kept as it is. A ``.lrc`` next to
    *source* comes along.
    """

    rel = norm_path(target_rel)
    if not rel:
        return None
    target = Path(download_dir) / rel
    try:
        if target.is_file() and target.stat().st_size > 0:
            return rel
        if target.resolve() == Path(source).resolve():
            return rel
        target.parent.mkdir(parents=True, exist_ok=True)
        _link_or_copy(Path(source), target)
    except OSError as exc:
        logger.warning('Could not put {} at {}: {}', source, rel, exc)
        return None
    sidecars = [
        (Path(source).with_suffix(suffix), target.with_suffix(suffix))
        for suffix in _SIDECAR_SUFFIXES
    ]
    if (
        Path(source).parent != Path(download_dir)
        and '/' in rel.split('/', 1)[-1]
    ):
        # An album folder's cover.jpg, for one in the account's folder.
        sidecars.append((
            Path(source).parent / ALBUM_COVER,
            target.parent / ALBUM_COVER,
        ))
    for extra, extra_target in sidecars:
        if extra.is_file() and not extra_target.exists():
            with contextlib.suppress(OSError):
                _link_or_copy(extra, extra_target)
    logger.info('Linked {} into {}', source, rel)
    return rel


def relocated_path(
    stored_path: str, folder: str, other_folders: set[str]
) -> str:
    """Where *stored_path* goes inside *folder*: the same path, without
    the folder of another account (or the ``slskd/`` / ``ext/`` prefix)
    it was in."""

    rel = norm_path(stored_path)
    parts = rel.split('/')
    others = {f.casefold() for f in other_folders}
    if rel.startswith(EXTERNAL_LIBRARY_PREFIX) and len(parts) > 2:
        # ``ext/<folder id>/...``: the id isn't one of the song's folders.
        parts = parts[2:]
    elif len(parts) > 1 and (
        rel.startswith(SLSKD_LIBRARY_PREFIX) or parts[0].casefold() in others
    ):
        parts = parts[1:]
    return '/'.join([folder, *parts])
