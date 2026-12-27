"""Who sees what: the per-request view of the shared library and of playlists.

The library is shared: every account browses every downloaded track, album and artist - minus what an admin hid from users (see :mod:`downtify.library.visibility`). Likes, playlists, batches and queue jobs stay per-user (a ``user`` sees their own; an ``admin`` sees everything). Every listing endpoint goes through :func:`allowed_entry_keys` / :func:`entries_for_request`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import (
    Any,
    Callable,
    Optional,
)

from fastapi import (
    HTTPException,
    Request,
)
from loguru import logger

from downtify.library import library_only, user_folders
from downtify.library.catalog import (
    LibraryContext,
    entry_content_key,
    listing_for_request,
)
from downtify.library.paths_cache import (
    peek_cached_path_pairs,
)
from downtify.library.visibility import HiddenRules
from downtify.playlists import m3u
from downtify.playlists.hidden import (
    hidden_key,
)
from downtify.playlists.listing import list_library_playlists
from downtify.playlists.reserved import (
    LIKED_PLAYLIST_NAME,
    RADAR_PLAYLIST_NAME,
    is_liked_playlist,
    is_reserved_playlist,
)
from downtify.playlists.shares import (
    PRIVATE,
    ShareView,
    share_key,
)
from downtify.services import activity as activity_service
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.services.state import state
from downtify.web import deps


def hidden_rules() -> HiddenRules:
    """What admins hid from users (nothing, until they hide something)."""

    if state.library_visibility is None:
        return HiddenRules()
    try:
        return state.library_visibility.rules()
    except Exception:
        logger.opt(exception=True).warning('Could not read hidden items')
        return HiddenRules()


def admin_hidden_rules(request: Optional[Request]) -> Optional[HiddenRules]:
    """The rules to mark rows with for an admin's view, else ``None``
    (users get the rows themselves cut instead)."""

    if not deps.request_is_admin(request):
        return None
    rules = hidden_rules()
    return rules if rules else None


def allowed_entry_keys(request: Optional[Request]) -> Optional[set[str]]:
    """Content keys *request* may browse (``None``: everything).

    The library is shared: an admin sees all of it, and so does everyone
    else - except what an admin hid from users, which is cut here (one
    pass over the listing, and only while something is hidden).
    """

    if deps.request_is_admin(request):
        return None
    if not deps.request_user_id(request):
        return set()
    rules = hidden_rules()
    own = own_entry_test(request)
    if not rules and own is None:
        return None
    return {
        entry_content_key(entry)
        for entry in listing_for_request(app_state.library_context())
        if not (rules and rules.hides(entry)) and (own is None or own(entry))
    }


def per_user_library() -> bool:
    """Whether each user has a library of their own (Settings)."""

    return state.settings.get('per_user_library') is True


def own_entry_test(
    request: Optional[Request],
) -> Optional[Callable[[dict[str, Any]], bool]]:
    """With per-user libraries on, which library rows are a non-admin's
    own: the files they downloaded (``track_owners``, monitor sweeps of
    their watches included) and those of the playlists they may open -
    theirs, shared with them or followed, so a playlist someone shares
    still has its songs. ``None`` when everything counts (shared library,
    or an admin).

    With a folder of their own for each account (issue #695), a file in
    someone's folder is that account's alone, whoever else has the song:
    their own copy is another file, in their folder.

    It narrows listings like the hide rules do, nothing more: streaming
    a file by its path is not gated.
    """

    if not per_user_library() or deps.request_is_admin(request):
        return None
    user_id = deps.request_user_id(request)
    owned: set[str] = set()
    if user_id and state.track_owners is not None:
        try:
            owned = set(state.track_owners.owned_keys(user_id))
        except Exception:
            logger.opt(exception=True).debug('Could not read track owners')
    files = {
        str(file or '').replace('\\', '/')
        for playlist in playlists_for_request(request)
        for file in playlist.get('files') or []
    }
    folder_owners = {
        folder.casefold(): owner
        for owner, folder in user_folder_service.folders().items()
    }

    def own(entry: dict[str, Any]) -> bool:
        name = str(entry.get('file') or '')
        if name in files:
            return True
        holder = folder_owners.get(user_folders.top_folder(name).casefold())
        if holder is not None:
            return holder == user_id
        return entry_content_key(entry) in owned

    return own


def playlist_owner_maps() -> tuple[dict[str, int], dict[str, int]]:
    """``({casefolded catalog name: user_id}, {manual name: user_id})``."""

    catalog_names: dict[str, int] = {}
    manual: dict[str, int] = {}
    try:
        catalog = state.playlist_catalog
        if catalog is not None:
            catalog_names = {
                str(name or '').strip().casefold(): int(uid or 0)
                for name, uid in catalog.playlist_owner_map().items()
            }
        owned = state.manual_playlist_owners
        if owned is not None:
            manual = dict(owned.owner_map())
    except Exception:
        logger.opt(exception=True).debug('Could not read playlist owners')
    return catalog_names, manual


def sharing_enabled() -> bool:
    """Whether the admin lets users share playlists (Settings)."""

    return bool(state.settings.get('allow_playlist_sharing', True))


def _share_view(user_id: int) -> ShareView:
    """What *user_id* is shown of other people's playlists (nothing while
    sharing is off)."""

    shares = state.playlist_shares
    if shares is None or not user_id or not sharing_enabled():
        return ShareView()
    try:
        return shares.view_for(user_id)
    except Exception:
        logger.opt(exception=True).debug('Could not read playlist shares')
        return ShareView()


def _usernames() -> dict[int, str]:
    """``{user id: username}`` for labelling whose playlist it is."""

    if state.auth is None:
        return {}
    try:
        return {
            int(user['id']): str(user['username'])
            for user in state.auth.users.list()
        }
    except Exception:
        logger.opt(exception=True).debug('Could not list usernames')
        return {}


def _playlist_visible(
    name: str, *, liked: bool, manual: bool, user_id: int
) -> bool:
    """Whether *user_id* may open a playlist (admins bypass this): their
    own, one shared with them, or a public one."""

    if liked or not user_id:
        return False
    catalog_names, manual_owners = playlist_owner_maps()
    key = share_key(name)
    owner = (manual_owners if manual else catalog_names).get(key, 0)
    if owner == user_id:
        return True
    if not owner:
        return False
    view = _share_view(user_id)
    return key in view.public or key in view.to_me


@dataclass
class _PlaylistLens:
    """Who is looking, and what every playlist's owner and sharing are -
    read once per listing."""

    admin: bool
    user_id: int
    owners: tuple[dict[str, int], dict[str, int]]
    visibility: dict[str, str]
    shared_users: dict[str, list[int]]
    editors: dict[str, list[int]]
    view: ShareView
    show_public: bool
    names: dict[int, str]

    def row(self, playlist: dict[str, Any]) -> Optional[dict[str, Any]]:
        """*playlist* as the viewer sees it, or ``None`` when hidden."""

        key = share_key(str(playlist.get('name') or ''))
        owner_id = self.owners[1 if playlist.get('manual') else 0].get(key, 0)
        mine = self.admin or bool(self.user_id and owner_id == self.user_id)
        followed = key in self.view.followed
        invited = key in self.view.to_me
        if not mine and not (
            owner_id
            and (
                invited
                or (key in self.view.public and (followed or self.show_public))
            )
        ):
            return None
        editors = self.editors.get(key, [])
        row = {
            **playlist,
            'owner_id': owner_id,
            'owner': self.names.get(owner_id, ''),
            'visibility': self.visibility.get(key, PRIVATE),
            'mine': mine,
            'followed': followed,
            'shared_with_me': invited,
            'new': invited and not self.view.to_me[key],
            # Songs of a Library playlist: the owner's (or an admin's) to
            # change, and its editors' while it is shared with them.
            'can_edit_tracks': bool(
                playlist.get('manual')
                and (mine or (invited and self.user_id in editors))
            ),
        }
        if mine:
            row['shared_with'] = [
                self.names[uid]
                for uid in self.shared_users.get(key, [])
                if uid in self.names
            ]
            row['editors'] = [
                self.names[uid] for uid in editors if uid in self.names
            ]
        return row


def _playlist_lens(request: Optional[Request]) -> _PlaylistLens:
    admin = deps.request_is_admin(request)
    user_id = deps.request_user_id(request)
    visibility: dict[str, str] = {}
    shared_users: dict[str, list[int]] = {}
    editors: dict[str, list[int]] = {}
    shares = state.playlist_shares
    if shares is not None and sharing_enabled():
        try:
            visibility = shares.visibility_map()
            shared_users = shares.shared_users()
            editors = shares.editors()
        except Exception:
            logger.opt(exception=True).debug('Could not read playlist shares')
    return _PlaylistLens(
        admin=admin,
        user_id=user_id,
        owners=playlist_owner_maps(),
        visibility=visibility,
        shared_users=shared_users,
        editors=editors,
        view=ShareView() if admin else _share_view(user_id),
        show_public=admin
        or bool(
            activity_service.user_preferences(request).get(
                'show_public_playlists', True
            )
        ),
        names=_usernames(),
    )


def _filter_playlists_for(
    playlists: list[dict[str, Any]], request: Optional[Request]
) -> list[dict[str, Any]]:
    """Playlists *request* may open, each labelled with its owner.

    Admins see everything. Anyone else sees playlists they own
    (downloaded or Library-created), those shared with them by name,
    the public ones they follow and - unless they switched
    *Show public playlists* off - the rest of the public ones. The
    shared liked-songs file is swapped for their own hearts (which live
    in the database only), and the admins' Release Radar for their own.
    An admin sees that one while they have it switched on.

    Rows are copies carrying ``owner_id``, ``owner``, ``visibility``,
    ``mine`` (theirs to change: their own, or anything for an admin),
    ``followed``, ``shared_with_me``, ``new`` (shared with them, not
    opened yet) and ``can_edit_tracks`` (they may add and remove songs:
    a Library playlist that is theirs, or shared with them as an
    editor); the owner's also list ``shared_with`` and ``editors``
    (usernames) and, on an imported playlist they hid songs from,
    ``hidden_count``.
    """

    lens = _playlist_lens(request)
    kept: list[dict[str, Any]] = []
    for playlist in playlists:
        if playlist.get('liked'):
            if lens.admin:
                kept.append(playlist)
            continue
        if playlist.get('radar'):
            if lens.admin and _wants_radar(lens.user_id):
                kept.append(playlist)
            continue
        row = lens.row(playlist)
        if row is not None:
            kept.append(row)
    if lens.user_id and not lens.admin and state.likes is not None:
        try:
            liked_files = state.likes.paths(lens.user_id)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not read likes for playlist listing'
            )
            liked_files = []
        if liked_files:
            kept.append({
                'name': LIKED_PLAYLIST_NAME,
                'files': liked_files,
                'count': len(liked_files),
                'added': 0,
                'cover': '',
                'liked': True,
                'manual': False,
                'mine': True,
                'visibility': PRIVATE,
            })
    if not lens.admin and (radar := state.release_radar.get(lens.user_id)):
        kept.append({
            'name': RADAR_PLAYLIST_NAME,
            'files': radar,
            'count': len(radar),
            'added': 0,
            'cover': '',
            'liked': False,
            'radar': True,
            'manual': False,
            'mine': True,
            'visibility': PRIVATE,
        })
    labels = (
        state.playlist_shares.display_names()
        if state.playlist_shares is not None
        else {}
    )
    favorites = (
        state.playlist_shares.favorites(lens.user_id)
        if state.playlist_shares is not None and lens.user_id
        else frozenset()
    )
    kept = [
        {
            **row,
            'display_name': labels.get(
                playlist_display_identity(row), row['name']
            ),
            'favorite': playlist_favorite_identity(row) in favorites,
        }
        for row in kept
    ]
    hidden_counts = _hidden_song_counts()
    for row in kept:
        # The owner's imported playlists say how many songs they hide.
        count = hidden_counts.get(hidden_key(row['name']), 0)
        if count and row.get('mine') and not row.get('manual'):
            row['hidden_count'] = count
    kept.sort(
        key=lambda item: (
            not item.get('favorite'),
            not item.get('liked'),
            not item.get('radar'),
            str(item.get('display_name') or item.get('name') or '').casefold(),
        )
    )
    return kept


def _wants_radar(user_id: int) -> bool:
    """Whether the admin *user_id* switched the Release Radar on: another
    admin's file isn't theirs to see."""

    if state.auth is None or not user_id:
        return True
    return bool(state.auth.users.preferences(user_id).get('release_radar'))


def _hidden_song_counts() -> dict[str, int]:
    """``{playlist key: hidden songs}`` (empty when nothing is hidden)."""

    if state.playlist_hidden is None:
        return {}
    try:
        return state.playlist_hidden.counts()
    except Exception:
        logger.opt(exception=True).debug('Could not count hidden songs')
        return {}


def playlist_display_identity(entry: dict[str, Any]) -> str:
    """Keep a source-backed playlist's label through source-name updates."""
    name = str(entry['name'])
    catalog = state.playlist_catalog
    source = (
        catalog.spotify_id_for_playlist(name) if catalog is not None else None
    )
    return f'source:{source}' if source else f'name:{share_key(name)}'


def playlist_favorite_identity(entry: dict[str, Any]) -> str:
    name = str(entry['name'])
    catalog = state.playlist_catalog
    source = catalog.spotify_id_for_playlist(name) if catalog else None
    if source:
        return '@source:' + hashlib.sha256(source.encode()).hexdigest()
    return share_key(name)


def _filter_entries_for(
    entries: list[dict[str, Any]], request: Optional[Request]
) -> list[dict[str, Any]]:
    """Library rows *request* may browse.

    An admin gets every row; those hidden from users carry ``hidden_by``
    (``track``, ``album`` or ``artist``). Anyone else gets every row an
    admin hasn't hidden, with foreign playlists cut: a track can sit in
    playlists nobody else may open (someone else's download shares the
    file), and those names are scrubbed from its row so it never reveals
    them. Rows are copied, never mutated - the snapshot they come from
    is shared.
    """

    if deps.request_is_admin(request):
        rules = admin_hidden_rules(request)
        if rules is None:
            return entries
        marked = []
        for entry in entries:
            reason = rules.reason(entry)
            marked.append({**entry, 'hidden_by': reason} if reason else entry)
        return marked

    user_id = deps.request_user_id(request)
    if not user_id:
        return []
    rules = hidden_rules()
    catalog_names, manual_owners = playlist_owner_maps()
    owned = {name for name, uid in catalog_names.items() if uid == user_id} | {
        key for key, uid in manual_owners.items() if uid == user_id
    }

    def _scrubbed(row: dict[str, Any], names: Any) -> dict[str, Any]:
        kept = [
            str(raw)
            for raw in names
            if is_liked_playlist(raw)
            or str(raw or '').strip().casefold() in owned
        ]
        return {**row, 'playlists': kept}

    filtered = []
    for entry in entries:
        if rules and rules.hides(entry):
            continue
        names = entry.get('playlists')
        filtered.append(_scrubbed(entry, names) if names else entry)
    return filtered


def visible_entries(
    entries: list[dict[str, Any]], request: Optional[Request]
) -> list[dict[str, Any]]:
    """*entries* as *request* may see them (hidden songs cut for a user,
    marked for an admin) - for a listing built from a subset, such as one
    playlist's tracks."""

    return _filter_entries_for(entries, request)


def entries_for_request(request: Optional[Request]) -> list[dict[str, Any]]:
    """``GET /tracks`` rows *request* may browse."""

    entries = listing_for_request(app_state.library_context())
    own = own_entry_test(request)
    if own is not None:
        entries = [entry for entry in entries if own(entry)]
    return _filter_entries_for(entries, request)


def filter_paths_for_request(
    paths: list[str], request: Optional[Request]
) -> list[str]:
    """Library paths *request* may browse (``GET /list``), order kept."""

    allowed = allowed_entry_keys(request)
    if allowed is None:
        return list(paths)
    by_file = {}
    for entry in listing_for_request(app_state.library_context()):
        by_file[str(entry.get('file') or '').replace('\\', '/')] = (
            entry_content_key(entry)
        )
    return [
        path
        for path in paths
        if by_file.get(str(path or '').replace('\\', '/')) in allowed
    ]


def playlists_for_request(request: Optional[Request]) -> list[dict[str, Any]]:
    """Playlist listing entries *request* may open.

    Served from memory while recently checked (see
    ``library_paths_cache.PLAYLIST_RECHECK_SECONDS``): walking the
    downloads folder for M3U files on every page took ~300 ms on a NAS.
    """

    ctx = app_state.library_context()
    found = list_library_playlists(
        ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs, stale_ok=True
    )
    if state.settings.get('generate_m3u', True) is False:
        found = _with_catalog_playlists(found, ctx)
    return _filter_playlists_for(found, request)


def _with_catalog_playlists(
    found: list[dict[str, Any]], ctx: LibraryContext
) -> list[dict[str, Any]]:
    """The listing with downloaded playlists read from the playlist
    catalog, for *Write M3U playlists* off (issue #412).

    The Library lists playlists from their M3U files. With none written,
    a playlist downloaded since never showed up and one written before
    kept its old songs, though Search and Navidrome had them all. The
    catalog records every downloaded playlist's songs either way, so
    here it is the source: it replaces an old M3U's songs (keeping its
    cover and date) and adds the playlists that have no M3U. Library
    playlists, liked songs and the Release Radar keep their M3U (always
    written).
    """

    catalog = state.playlist_catalog
    if catalog is None:
        return found
    try:
        rows = catalog.all_track_rows()
    except Exception:
        logger.opt(exception=True).debug('Could not read the playlist catalog')
        return found
    saved: dict[str, list[tuple[int, str]]] = {}
    for row in rows:
        saved.setdefault(row['playlist_name'], []).append((
            row['track_order'],
            row['filename'],
        ))
    pairs = peek_cached_path_pairs(ctx)
    known = None if pairs is None else {stored for stored, _ in pairs}
    by_name = {
        str(p.get('name') or '').casefold(): index
        for index, p in enumerate(found)
    }
    out = list(found)
    for name, tracks in saved.items():
        files = [
            file
            for _order, file in sorted(tracks)
            if known is None or file in known
        ]
        if not files:
            continue
        index = by_name.get(name.casefold())
        if index is None:
            index = by_name.get(m3u.sanitize_playlist_name(name).casefold())
        if index is not None:
            listed = out[index]
            if is_reserved_playlist(name) or listed.get('manual'):
                continue
            out[index] = {**listed, 'files': files, 'count': len(files)}
            continue
        out.append({
            'name': name,
            'files': files,
            'count': len(files),
            # No file to date it by (see playlist_entry_for_request).
            'added': 0,
            'cover': '',
            'liked': False,
            'manual': False,
            'explicit_cover': False,
        })
    out.sort(
        key=lambda p: (
            not p.get('liked'),
            not p.get('radar'),
            str(p['name']).casefold(),
        )
    )
    return out


def playlist_entry_for_request(
    name: str, request: Optional[Request]
) -> Optional[dict[str, Any]]:
    """The listing entry for *name* when *request* may open it.

    Falls back to the playlist catalog when the M3U is gone (a delete
    still has tracks to take): admins see every catalog entry, anyone
    else only entries they own.
    """

    wanted = str(name or '').strip()
    if not wanted:
        return None
    for playlist in playlists_for_request(request):
        if str(playlist.get('name') or '') == wanted:
            return playlist
    catalog = state.playlist_catalog
    if catalog is None:
        return None
    try:
        rows = catalog.list_tracks(wanted)
    except Exception:
        return None
    if not rows:
        return None
    if not deps.request_is_admin(request):
        user_id = deps.request_user_id(request)
        try:
            owner = catalog.playlist_owner_map().get(wanted)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not read owner for playlist {!r}', wanted
            )
            owner = None
        if not user_id or int(owner or 0) != user_id:
            return None
    return {
        'name': wanted,
        'files': [str(row.get('filename') or '') for row in rows],
        'count': len(rows),
        'added': 0,
        'cover': '',
        'liked': False,
        'manual': False,
    }


def require_playlist_visible(
    name: str, request: Optional[Request], *, manage: bool = False
) -> dict[str, Any]:
    """The playlist's entry; 404 unless *request* may open it (as if
    unknown). With *manage*, 403 unless it is also theirs to change - a
    playlist shared with them is view-only."""

    entry = playlist_entry_for_request(name, request)
    if entry is None:
        raise HTTPException(status_code=404, detail='Playlist not found')
    if manage and not entry.get('mine', True):
        raise HTTPException(
            status_code=403,
            detail='Only the owner can change this playlist',
        )
    return entry


def local_catalog_for_request(
    request: Optional[Request],
    query: str = '',
    limit: int = 25,
    *,
    collections: bool = False,
) -> dict[str, Any]:
    rows = library_only.catalog(entries_for_request(request), query, limit)
    if collections:
        rows['playlists'] = library_only.playlist_rows(
            playlists_for_request(request), limit
        )
        blocked = (
            state.discover.blocked_keys(deps.request_user_id(request))
            if state.discover
            else set()
        )
        blocked = {library_only.text(name) for name in blocked}
        rows['artists'] = [
            row
            for row in rows['artists']
            if library_only.text(row['name']) not in blocked
        ]
        rows['albums'] = [
            row
            for row in rows['albums']
            if library_only.text(row['artist']) not in blocked
        ]
    return rows


def local_discovery_for_request(request: Request) -> dict[str, Any]:
    rows = local_catalog_for_request(request, collections=True)
    return {
        **rows,
        'seeds': [],
        'more_albums': [],
        'artist_urls': {},
        'partial': False,
    }
