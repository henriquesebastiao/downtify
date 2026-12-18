"""Who put each library file on the server, and keeping that (and the stores keyed by file) right when files are renamed or deleted."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import (
    Any,
    Optional,
)

from fastapi import (
    Request,
)
from loguru import logger

from downtify.auth.traffic import DIRECTION_IN
from downtify.library.catalog import (
    drop_library_listing_files,
    entry_content_key,
    list_library_paths,
    listing_for_request,
    resolve_library_file,
)
from downtify.library.paths import (
    locate_library_file,
    slskd_dir_from_downloader,
)
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
)
from downtify.playlists.likes import (
    content_key_for,
)
from downtify.services import access, library_events, playlist_sync
from downtify.services import likes as like_service
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.services.state import state
from downtify.web import deps


def named_by_user(name: str) -> bool:
    """Whether someone gave playlist *name* a name of their own (the
    Library's Rename): a rename on its source then leaves it alone."""

    if state.playlist_shares is None:
        return False
    identity = access.playlist_display_identity({'name': name})
    return bool(state.playlist_shares.display_names().get(identity))


def stored_content_key(stored_path: str) -> str:
    """The ownership key of a library path (``''`` when not on disk)."""

    try:
        full = resolve_library_file(stored_path, app_state.library_context())
    except Exception:
        return ''
    if full is None:
        return ''
    try:
        return content_key_for(full) or ''
    except Exception:
        return ''


#: What a delete answers for a file that isn't the caller's to delete.
NOT_YOURS_ERROR = 'Only an admin or whoever downloaded it can delete this song'


def ownership_action(
    stored_path: str, request: Optional[Request]
) -> tuple[str, str]:
    """How a delete treats one file: ``(action, content_key)``.

    ``delete`` takes it off disk (an admin, or the last owner -
    today's behavior when nobody else has it). ``release`` drops
    one's own ownership row while the file stays for the rest.
    ``missing`` isn't on disk; ``foreign`` isn't theirs.
    """

    key = stored_content_key(stored_path)
    if not key:
        return 'missing', ''
    if deps.request_is_admin(request):
        return 'delete', key
    user_id = deps.request_user_id(request)
    # A file in an account's own folder is theirs alone (issue #695):
    # someone else's copy of the song is another file.
    folder_owner = user_folder_service.owner_of(stored_path)
    if folder_owner is not None:
        mine = bool(user_id) and folder_owner == user_id
        return ('delete' if mine else 'foreign'), key
    if state.track_owners is None:
        return 'delete', key
    try:
        owners = state.track_owners.owners(key)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not read owners for {}', stored_path
        )
        owners = []
    if user_id and user_id in owners:
        return ('delete' if len(owners) == 1 else 'release'), key
    return 'foreign', key


def release_file_ownership(
    stored_path: str, content_key: str, user_id: int
) -> dict[str, Any]:
    """Drop one owner's row after their delete; the file stays put."""

    if state.track_owners is not None and content_key and user_id:
        try:
            state.track_owners.remove(content_key, user_id)
        except Exception:
            logger.opt(exception=True).warning(
                'Could not release {} for user {}', stored_path, user_id
            )
    if state.library_sync is not None:
        try:
            name = str(stored_path or '').strip().replace('\\', '/')
            state.library_sync.touch(name)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not poke the sync feed for {}', stored_path
            )
    library_events.announce_library_changed()
    return {'released': True}


def record_download_traffic(filename: str, user_id: int) -> None:
    """Count a finished download's bytes as the downloader's upstream."""

    if not user_id or state.traffic is None or state.downloader is None:
        return
    try:
        full = locate_library_file(
            filename,
            Path(state.downloader.download_dir),
            slskd_dir_from_downloader(state.downloader),
        )
        if full is None:
            return
        state.traffic.add(user_id, DIRECTION_IN, full.stat().st_size)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record download traffic for {}', filename
        )


def record_stream_fetch_traffic(video_path: Path, user_id: int) -> None:
    """Count a stream-cache fetch's bytes as upstream (it served no one
    yet - the serve itself is counted on the way out)."""

    if not user_id or state.traffic is None:
        return
    try:
        state.traffic.add(user_id, DIRECTION_IN, video_path.stat().st_size)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record stream traffic for {}', video_path
        )


def rekey_file_owners(
    old_key: str, new_key: str, stored_path: str = ''
) -> None:
    """Point ownership rows (and a hidden song's rule) at a rewritten
    file (best effort)."""

    if state.track_owners is not None:
        try:
            state.track_owners.rekey(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey owners for {}', stored_path
            )
    # A hidden song stays hidden after its file is rewritten.
    if state.library_visibility is not None:
        try:
            state.library_visibility.rekey_track(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey hidden item for {}', stored_path
            )
    # So does a song hidden from a playlist.
    if state.playlist_hidden is not None:
        try:
            state.playlist_hidden.rekey(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey hidden playlist song {}', stored_path
            )
    # And what fetched it.
    if state.file_providers is not None:
        try:
            state.file_providers.rekey(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey the provider of {}', stored_path
            )
    # And what "Upgrade YouTube downloads" made of it.
    if state.youtube_upgrade is not None:
        try:
            state.youtube_upgrade.rekey(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey the YouTube upgrade of {}', stored_path
            )
    # And what the Wrong songs checker knows of it; a moved file's
    # recorded video id moves with it.
    if state.wrong_songs is not None:
        try:
            moved = state.wrong_songs.rekey(old_key, new_key, stored_path)
            if state.download_sources is not None:
                for old_file, new_file in moved:
                    state.download_sources.rename(old_file, new_file)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey the wrong-songs row of {}', stored_path
            )


def drop_file_owners(content_key: str) -> None:
    """Forget every owner and any hidden-song rule (the file was just
    deleted from disk)."""

    if not content_key:
        return
    if state.track_owners is not None:
        try:
            state.track_owners.drop_file(content_key)
        except Exception:
            logger.opt(exception=True).warning(
                'Could not drop owners for a deleted file'
            )
    if state.library_visibility is not None:
        try:
            state.library_visibility.drop_track(content_key)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not drop a hidden item for a deleted file'
            )
    if state.file_providers is not None:
        try:
            state.file_providers.drop(content_key)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not drop the provider of a deleted file'
            )
    if state.wrong_songs is not None:
        try:
            state.wrong_songs.drop(content_key)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not drop the wrong-songs row of a deleted file'
            )


def _other_copies(content_key: str, stored_path: str) -> list[str]:
    """Library files other than *stored_path* with *content_key* - the
    same song linked into other accounts' folders."""

    gone = str(stored_path or '').strip().replace('\\', '/')
    try:
        listing = listing_for_request(app_state.library_context())
    except Exception:
        logger.opt(exception=True).debug('Could not read the library')
        return []
    return [
        str(entry.get('file') or '')
        for entry in listing
        if str(entry.get('file') or '') != gone
        and entry_content_key(entry) == content_key
    ]


def forget_deleted_file(stored_path: str, content_key: str) -> None:
    """After *stored_path* was deleted from disk: forget its owners
    (:func:`drop_file_owners`) - unless copies of it are still in
    accounts' own folders (issue #695). Then only the owners no copy is
    left for are dropped, and what else is keyed by the file stays."""

    if not content_key:
        return
    others = (
        _other_copies(content_key, stored_path)
        if user_folder_service.folders()
        else []
    )
    holders = {user_folder_service.owner_of(other) for other in others}
    if not others or (
        holders == {None} and user_folder_service.owner_of(stored_path) is None
    ):
        # No copy in an account's folder is involved: as before.
        drop_file_owners(content_key)
        return
    if state.track_owners is None:
        return
    keep = {holder for holder in holders if holder is not None}
    shared = None in holders
    try:
        for owner in state.track_owners.owners(content_key):
            if owner in keep:
                continue
            if shared and owner != user_folder_service.owner_of(stored_path):
                # A copy outside every folder is still there for them.
                continue
            state.track_owners.remove(content_key, owner)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not drop owners for a deleted file'
        )


#: Who pre-feature files belong to on the first start with ownership.
MIGRATION_USERNAME = 'brillik'


def resolve_migration_user_id() -> int:
    """Who files without owners belong to: ``brillik`` when that account
    exists, else the oldest admin, else ``0`` (nobody - try again next
    start)."""

    users = state.auth.users if state.auth is not None else None
    if users is None:
        return 0
    try:
        found = users.by_username(MIGRATION_USERNAME)
        if found is not None:
            return int(found['id'])
        first = users.first_admin()
        return int(first['id']) if first is not None else 0
    except Exception:
        logger.opt(exception=True).debug(
            'Could not resolve the migration user'
        )
        return 0


def migrate_first_run_ownership() -> dict[str, int]:
    """Attribute every ownerless thing, once.

    Runs on start while the ownership table is still empty (a fresh
    install has no files yet, so this is a no-op there): every library
    file becomes the migration user's, and pre-feature likes,
    playlists, batches, podcast shows and progress, monitor watches and
    discover history take the same owner. Later arrivals record their
    real downloader instead. Returns what was attributed.
    """

    done = {
        'files': 0,
        'likes': 0,
        'playlists': 0,
        'batches': 0,
        'podcasts': 0,
        'watches': 0,
        'listens': 0,
    }
    owners = state.track_owners
    if owners is None or not owners.is_empty():
        return done
    user_id = resolve_migration_user_id()
    if not user_id:
        logger.warning(
            'Ownership backfill: no users yet, will retry on next start'
        )
        return done
    try:
        paths = list_library_paths(app_state.library_context())
    except Exception:
        logger.opt(exception=True).warning(
            'Ownership backfill: could not list the library'
        )
        return done
    claimed = 0
    for stored in paths:
        try:
            key = stored_content_key(stored)
        except Exception:
            continue
        name = str(stored or '').strip().replace('\\', '/')
        if key and owners.add(key, user_id, name):
            claimed += 1
    done['files'] = claimed

    def _migrate(label: str, store: Any, method: str) -> None:
        if store is None:
            return
        try:
            done[label] = getattr(store, method)(user_id)
        except Exception:
            logger.opt(exception=True).warning(
                'Ownership backfill: could not migrate {}', label
            )

    _migrate('likes', state.likes, 'reassign_legacy')
    _migrate('playlists', state.playlist_catalog, 'reassign_legacy')
    _migrate('batches', state.playlist_batch_store, 'reassign_legacy')
    _migrate('podcasts', state.podcasts, 'reassign_legacy')
    _migrate('watches', state.monitor_db, 'reassign_legacy')
    _migrate('listens', state.discover, 'reassign_legacy')
    if any(done.values()):
        logger.info(
            'Ownership backfill: {} file(s), {} like(s), {} playlist(s), '
            '{} batch(es), {} podcast row(s), {} watch(es), {} listen row(s)'
            ' now belong to user {}',
            done['files'],
            done['likes'],
            done['playlists'],
            done['batches'],
            done['podcasts'],
            done['watches'],
            done['listens'],
            user_id,
        )
        if state.library_sync is not None:
            try:
                state.library_sync.touch_all()
            except Exception:
                logger.opt(exception=True).debug(
                    'Ownership backfill: could not poke the sync feed'
                )
    return done


def forget_library_file(stored_path: str) -> list[str]:
    """Drop a deleted file from the library stores.

    Removes it from the track index, playlist catalog, Navidrome song-id
    index and the metadata/cover caches, all keyed by its library path
    (the file itself is already gone). Returns the playlists it belonged
    to.
    """

    name = str(stored_path or '').strip().replace('\\', '/')
    if not name:
        return []
    affected: list[str] = []
    if state.playlist_catalog is not None:
        affected = state.playlist_catalog.remove_tracks_for_filename(name)
    if state.track_index is not None:
        state.track_index.remove_by_filename(name)
    if state.navidrome_index is not None:
        state.navidrome_index.forget_filename(name)
    if state.metadata_cache is not None:
        state.metadata_cache.forget(name)
    if state.cover_cache is not None:
        state.cover_cache.forget_by_stored_path(name)
    if state.likes is not None:
        state.likes.unlike(name)
    return affected


async def after_library_delete(
    results: dict[str, dict[str, Any]],
    response: dict[str, Any],
    user_id: int = 0,
) -> dict[str, Any]:
    """Update the library stores after ``DELETE /delete`` or
    ``/delete/batch`` and report affected playlists on ``response``.

    Wiped files leave every store (and everybody's likes); released
    ones only drop *user_id*'s like — the file and everyone else's
    hearts stay.
    """

    deleted = [f for f, r in results.items() if r.get('deleted')]
    released = [f for f, r in results.items() if r.get('released')]
    affected: set[str] = set()
    if deleted or (released and user_id):

        def _forget() -> None:
            liked_before = state.likes.count() if state.likes else 0
            for name in deleted:
                affected.update(forget_library_file(name))
            if state.likes is not None and user_id:
                for name in released:
                    state.likes.unlike(name, user_id)
            if deleted:
                # The rows are gone from disk: the RAM snapshot must
                # stop claiming them, or the search "already
                # downloaded" badge keeps a deleted track downloaded.
                drop_library_listing_files(
                    app_state.library_context(), deleted
                )
                invalidate_library_paths_cache()
            if state.likes is not None and state.likes.count() != liked_before:
                # A deleted song can't stay liked, or on the playlist.
                like_service._sync_liked_playlist()
                like_service.announce_likes()

        await asyncio.to_thread(_forget)
    response['playlists_affected'] = sorted(affected)
    # The deleted tracks' playlists get their M3U/Navidrome playlist
    # rewritten in the background (can take minutes).
    response['playlists_refresh_scheduled'] = bool(affected)
    if affected:
        await playlist_sync.schedule_playlist_refresh_after_delete(affected)
    return response
