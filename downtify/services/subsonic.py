"""The Subsonic API acting for one request: which library it sees, its
account's likes, plays, stars and playlists, and what is playing.

The routes are in :mod:`downtify.web.routes.subsonic`; the pure parts
(ids, grouping, objects, wire format) in :mod:`downtify.subsonic`.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import Request

from downtify.library.catalog import list_library_entries, resolve_library_file
from downtify.library.paths_cache import invalidate_library_paths_cache
from downtify.library.sync import LibrarySync
from downtify.player.play_history import play_row
from downtify.services import access, library_events
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.subsonic import protocol
from downtify.subsonic.index import (
    LibraryIndex,
    playlist_id_for,
)
from downtify.subsonic.views import Viewer
from downtify.web import deps

#: Settings (Settings > Apps > Subsonic).
ENABLED_SETTING = 'subsonic_enabled'
ONLINE_SETTING = 'subsonic_online_search'

#: The library folder scan is looked at again at most this often (a
#: Subsonic app sends many requests in a row; ``startScan`` forces it).
REFRESH_SECONDS = 30.0
#: Built indexes kept (one per account view of the library).
_INDEX_CACHE_SIZE = 8
#: Online search results remembered, so ``getSong``, ``getCoverArt`` and
#: ``star`` know a ``yt-`` id an app found with ``search3``.
_ONLINE_CACHE_SIZE = 1000
#: A song reported as playing counts as playing for its length, or this.
_NOW_PLAYING_FALLBACK = 15 * 60

_lock = threading.Lock()
_last_refresh = 0.0
_indexes: OrderedDict[tuple[int, Any], LibraryIndex] = OrderedDict()
_online: OrderedDict[str, dict[str, Any]] = OrderedDict()
#: ``(user_id, client)`` -> ``{song_id, username, client, since, until}``
_now_playing: dict[tuple[int, str], dict[str, Any]] = {}


def enabled() -> bool:
    return state.settings.get(ENABLED_SETTING, True) is not False


def online_search_enabled() -> bool:
    return state.settings.get(ONLINE_SETTING, True) is not False


def _sync() -> LibrarySync:
    if state.library_sync is None:
        raise protocol.SubsonicError(protocol.GENERIC, 'Starting up')
    return state.library_sync


def refresh(force: bool = False) -> int:
    """Bring the track ids in line with the folder (at most every
    :data:`REFRESH_SECONDS`, or now with *force*); the feed's cursor."""

    global _last_refresh
    sync = _sync()
    now = time.monotonic()
    if not force and now - _last_refresh < REFRESH_SECONDS:
        return sync.cursor()
    if force:
        invalidate_library_paths_cache(notify=False, drop_entries=True)
    before = sync.cursor()
    cursor = sync.refresh(list_library_entries(app_state.library_context()))
    _last_refresh = now
    if cursor != before:
        library_events.announce_library_changed()
    return cursor


def library_index(request: Request) -> LibraryIndex:
    """The library *request*'s account may browse (what an admin hid
    left out), built once per change of the library."""

    cursor = refresh()
    allowed = access.allowed_entry_keys(request)
    scope = (
        None
        if allowed is None
        else (deps.request_user_id(request), hash(frozenset(allowed)))
    )
    key = (cursor, scope)
    with _lock:
        found = _indexes.get(key)
        if found is not None:
            _indexes.move_to_end(key)
            return found
    rows = _sync().changes(0, allowed_keys=allowed)['tracks']
    built = LibraryIndex(rows)
    with _lock:
        _indexes[key] = built
        while len(_indexes) > _INDEX_CACHE_SIZE:
            _indexes.popitem(last=False)
    return built


def viewer(request: Request, index: LibraryIndex) -> Viewer:
    """*index* with the account's likes, plays, stars and ratings."""

    user_id = deps.request_user_id(request)
    liked: dict[str, str] = {}
    if state.likes is not None and user_id:
        liked = {
            row['stored_path']: row['liked_at']
            for row in state.likes.rows(user_id)
        }
    plays = (
        state.play_history.song_plays(user_id)
        if state.play_history is not None and user_id
        else {}
    )
    notes = (
        state.subsonic.annotations(user_id)
        if state.subsonic is not None and user_id
        else {}
    )
    return Viewer(index, liked, plays, notes)


def song_file(row: dict[str, Any]) -> Path:
    full = resolve_library_file(row['file'], app_state.library_context())
    if full is None:
        raise protocol.not_found('File')
    return full


# ── Playlists ───────────────────────────────────────────────────────────


def playlists(request: Request, index: LibraryIndex) -> list[dict[str, Any]]:
    """The playlists *request*'s account may open, each with
    ``{id, entry, song_ids}``: its listing entry and the ids of the
    songs in it it may see, in order."""

    found = access.playlists_for_request(request)
    files = [f for p in found for f in p.get('files') or []]
    ids = _sync().ids_for_paths(files)
    out = []
    for entry in found:
        song_ids = [
            ids[f]
            for f in entry.get('files') or []
            if f in ids and ids[f] in index.songs
        ]
        out.append({
            'id': playlist_id_for(entry['name']),
            'entry': entry,
            'song_ids': song_ids,
        })
    return out


def find_playlist(
    request: Request, index: LibraryIndex, playlist_id: str
) -> dict[str, Any]:
    for found in playlists(request, index):
        if found['id'] == playlist_id:
            return found
    raise protocol.not_found('Playlist')


# ── Online songs (YouTube Music) ────────────────────────────────────────


def remember_online(songs: list[dict[str, Any]]) -> None:
    with _lock:
        for song in songs:
            video_id = str(song.get('song_id') or '')
            if not video_id:
                continue
            _online[video_id] = song
            _online.move_to_end(video_id)
        while len(_online) > _ONLINE_CACHE_SIZE:
            _online.popitem(last=False)


def online_song(video_id: str) -> Optional[dict[str, Any]]:
    with _lock:
        return _online.get(video_id)


# ── Plays ───────────────────────────────────────────────────────────────


def record_play(
    request: Request,
    *,
    title: str,
    artist: str,
    album: str = '',
    genre: str = '',
    duration: float = 0,
    when: Optional[datetime] = None,
    play_id: str = '',
    library: bool = True,
) -> None:
    """A song an app played through: Discover counts a library song
    under *artist* (like the apps' listens), and the account's play
    history (the Stats page) gets every song."""

    user_id = deps.request_user_id(request)
    if not user_id or not artist:
        return
    if library and state.discover is not None:
        state.discover.record_listen(artist, when, play_id, user_id)
    if state.play_history is not None:
        state.play_history.record(
            user_id,
            play_row(
                artist=artist,
                title=title,
                album=album,
                genre=genre,
                seconds=duration,
            ),
            when,
            play_id,
        )


def note_now_playing(
    request: Request, song_id: str, client: str, duration: float
) -> None:
    principal = deps.principal_of(request)
    if principal is None or not principal.user_id:
        return
    now = time.time()
    length = duration if duration > 0 else _NOW_PLAYING_FALLBACK
    with _lock:
        for key, item in list(_now_playing.items()):
            if item['until'] < now:
                del _now_playing[key]
        _now_playing[(principal.user_id, client)] = {
            'song_id': song_id,
            'user_id': principal.user_id,
            'username': principal.username,
            'client': client,
            'since': now,
            'until': now + length + 60,
        }


def now_playing() -> list[dict[str, Any]]:
    """What Subsonic apps reported playing, latest first."""

    now = time.time()
    with _lock:
        live = [i for i in _now_playing.values() if i['until'] >= now]
    return sorted(live, key=lambda item: -item['since'])
