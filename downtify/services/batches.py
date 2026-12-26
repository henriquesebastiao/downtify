"""Playlist batch jobs: downloading a whole playlist, its M3U and cover, and the completeness reports of downloaded playlists."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import (
    Any,
    Optional,
)

from fastapi import (
    HTTPException,
    Request,
)
from loguru import logger

from downtify.downloads.downloader import (
    save_playlist_cover,
)
from downtify.integrations.navidrome import (
    _effective_navidrome_settings,
)
from downtify.library.catalog import (
    listing_for_request,
    resolve_library_file,
)
from downtify.library.paths import (
    locate_library_file,
    slskd_dir_from_downloader,
)
from downtify.library.paths_cache import (
    peek_cached_path_pairs,
)
from downtify.library.reconcile import (
    playlist_refresh_enabled,
    refresh_playlists_after_moves,
)
from downtify.library.songs import LibrarySongs
from downtify.library.track_index import (
    is_spotify_id,
    normalize_spotify_track_id,
    resolve_existing_download,
)
from downtify.monitor.core import (
    KIND_PLAYLIST,
    SOURCE_SPOTIFY,
    MonitoredPlaylist,
    download_playlist_cover,
    fetch_playlist,
    parse_playlist_url,
)
from downtify.playlists import m3u
from downtify.playlists.batches import (
    LibrarySnapshot,
    active_queue_count_for_playlist,
    split_tracks_by_library,
)
from downtify.playlists.hidden import (
    HiddenSongs,
)
from downtify.services import downloads as download_service
from downtify.services import playlist_sync
from downtify.services import state as app_state
from downtify.services import user_folders as user_folder_service
from downtify.services.state import state
from downtify.tagging.album_artist import as_playlist_album
from downtify.web import deps


def hidden_songs_for(name: str) -> HiddenSongs:
    """The songs the owner hid from playlist *name* (see
    :mod:`downtify.playlists.hidden`) - empty when none, or on error."""

    store = state.playlist_hidden
    if store is None or not name:
        return HiddenSongs()
    try:
        return store.songs(name)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the hidden songs of {!r}', name
        )
        return HiddenSongs()


def hidden_from_playlist(
    playlist_name: str, song: dict[str, Any], filename: str
) -> bool:
    """Whether the owner hid *song* (downloaded as *filename*) from
    playlist *playlist_name* - then it is never linked to it again."""

    hidden = hidden_songs_for(playlist_name)
    return hidden.hides_song(song) or hidden.hides_file(filename)


def _m3u_entries_for(
    songs: list[dict[str, Any]],
    resolved: dict[int, Optional[str]],
    hidden: HiddenSongs = HiddenSongs(),
) -> list[dict[str, Any]]:
    """Build M3U entries for the songs downloaded so far.

    Iterates ``songs`` in playlist order (not completion order, which
    varies with concurrency) and keeps only those with a filename in
    ``resolved``, so a partially-finished batch still produces a
    correctly-ordered file. Songs *hidden* from the playlist stay out
    of it even when downloaded again from its link.
    """
    entries: list[dict[str, Any]] = []
    for index, song in enumerate(songs):
        filename = resolved.get(index)
        if not filename:
            continue
        if hidden.hides_song(song) or hidden.hides_file(filename):
            continue
        entries.append({
            'filename': filename,
            'title': song.get('name') or '',
            'artist': ', '.join(song.get('artists') or []),
            'duration': song.get('duration') or 0,
        })
    return entries


def _music_folders() -> tuple[Path, ...]:
    """The Existing music folders, whose songs (``ext/…``) belong to the
    playlists they are linked into like downloaded ones."""

    return app_state.library_context().extra_dirs


async def _write_batch_m3u(
    songs: list[dict[str, Any]],
    resolved: dict[int, Optional[str]],
    playlist_name: str,
    playlist_subdir: str,
) -> Optional[Path]:
    entries = _m3u_entries_for(
        songs, resolved, hidden_songs_for(playlist_name)
    )
    if not entries:
        return None
    # When organize-by-artist/album is on, songs land in those folders
    # instead of the playlist subfolder, so the M3U must go to the legacy
    # Playlists/ directory (playlist_subdir=None) where relative paths
    # still resolve.
    organize = app_state.organize_enabled()
    try:
        m3u_path, _kept = await asyncio.to_thread(
            m3u.write_m3u,
            state.downloader.download_dir,
            playlist_name,
            entries,
            playlist_subdir=None if organize else playlist_subdir,
            slskd_dir=slskd_dir_from_downloader(state.downloader),
            extra_dirs=_music_folders(),
        )
    except Exception:
        logger.exception('Failed to write M3U for {!r}', playlist_name)
        return None
    return m3u_path


def download_playlist_cover_for_batch(
    source: str,
    playlist_id: str,
    m3u_path: Path,
    settings: dict[str, Any],
) -> Optional[Path]:
    """Save a downloaded playlist's cover art beside its M3U, when enabled
    (any service :func:`parse_playlist_url` knows, Deezer included). A
    cover that can't be saved is logged: the download itself succeeded."""

    try:
        return download_playlist_cover(source, playlist_id, m3u_path, settings)
    except Exception:
        logger.exception('Failed to save cover art for {}', m3u_path)
        return None


def _save_explicit_playlist_cover(
    cover_url: str, m3u_path: Path, settings: dict[str, Any]
) -> None:
    """Save *cover_url* beside *m3u_path*, when enabled.

    Counterpart to :func:`download_playlist_cover` for a batch that isn't
    backed by a real Spotify/YouTube Music playlist id (e.g. an artist's
    top songs) - the caller already knows the cover to use, so there's no
    playlist to re-fetch it from. Gated by the same
    ``download_cover_art_playlists`` setting.
    """

    if not settings.get('download_cover_art_playlists'):
        return
    try:
        save_playlist_cover(cover_url, m3u_path)
    except Exception:
        logger.exception('Failed to save cover art for {}', m3u_path)


async def _fetch_playlist_cover(
    target: Optional[tuple[str, str]],
    playlist_name: Optional[str],
    playlist_subdir: Optional[str],
    cover_url: Optional[str] = None,
) -> None:
    """Save the playlist's own cover art beside where its M3U will go.

    Resolving the M3U path without writing it (see ``m3u.m3u_path_for``)
    means the cover can land before the first track does. No-ops when
    the setting is off, or when the download didn't come from a
    playlist link (unless the caller passed an explicit ``cover_url``).
    """

    if (
        (target is None and not cover_url)
        or not playlist_name
        or state.downloader is None
    ):
        return
    # With organize-by-artist/album on, tracks are spread across those
    # folders and the M3U goes to the legacy Playlists/ directory — the
    # cover follows it, so both stay together.
    subdir = None if app_state.organize_enabled() else playlist_subdir
    m3u_path = m3u.m3u_path_for(
        Path(state.downloader.download_dir),
        playlist_name,
        playlist_subdir=subdir,
    )
    if target is not None:
        await asyncio.to_thread(
            download_playlist_cover_for_batch,
            *target,
            m3u_path,
            state.settings,
        )
    else:
        await asyncio.to_thread(
            _save_explicit_playlist_cover,
            cover_url,
            m3u_path,
            state.settings,
        )


async def process_batch(
    songs: list[dict[str, Any]],
    job_ids: list[str],
    playlist_url: str,
    generate_m3u: bool,
    playlist_name: Optional[str] = None,
    *,
    batch_id: Optional[int] = None,
    cover_url: Optional[str] = None,
    user_id: int = 0,
    as_album: bool = False,
) -> None:
    # Keep the original jobs so removing and re-adding an id cannot
    # make a deferred worker start the replacement with stale options.
    jobs = [state.download_jobs.get(sid) for sid in job_ids]
    # Resolve the playlist name up-front so all tracks land in a single,
    # per-playlist sub-folder. Loose batches (e.g. albums or unrelated
    # tracks) keep the legacy flat layout under download_dir. A caller
    # without a Spotify/YouTube Music/Deezer playlist_url (e.g. a CSV
    # library import) can instead pass playlist_name directly.
    playlist_subdir: Optional[str] = None
    spotify_playlist_id: Optional[str] = None
    spotify_track_count = 0
    target = parse_playlist_url(playlist_url) if playlist_url else None
    if target is not None:
        try:
            playlist_name, tracks = await asyncio.to_thread(
                fetch_playlist, *target
            )
            playlist_subdir = m3u.sanitize_playlist_name(playlist_name)
            if target[0] == SOURCE_SPOTIFY:
                spotify_playlist_id = target[1]
                spotify_track_count = len(tracks)
                # Fresh Spotify track list for the playlist batch reports.
                if state.playlist_spotify_cache is not None:
                    await asyncio.to_thread(
                        state.playlist_spotify_cache.store,
                        spotify_playlist_id,
                        playlist_name,
                        tracks,
                    )
        except Exception:
            logger.exception(
                'Failed to resolve playlist name for {}', playlist_url
            )
    elif playlist_name:
        playlist_subdir = m3u.sanitize_playlist_name(playlist_name)

    if batch_id is not None and playlist_name and state.playlist_batch_store:
        await asyncio.to_thread(
            state.playlist_batch_store.update_batch_name,
            batch_id,
            playlist_name,
        )
    if as_album and playlist_name:
        # In place: the queue's jobs hold these very dicts.
        as_playlist_album(songs, playlist_name, cover_url or '')

    # A per-song delay only makes sense when there's a "next" song to
    # wait for; skip it entirely for a lone track so a single download
    # never waits around for nothing.
    delay_seconds = (
        state.settings.get('download_delay_seconds', 0)
        if len(songs) > 1
        else 0
    )

    wants_m3u = bool(generate_m3u and playlist_subdir and playlist_name)
    if wants_m3u:
        # Before the first track, so the folder already looks like the
        # playlist while it fills up (and a media server scanning
        # mid-download finds the artwork).
        await _fetch_playlist_cover(
            target, playlist_name, playlist_subdir, cover_url
        )
    # Filename per song index, filled in as downloads land. The M3U is
    # rewritten from this after every completed download, so the playlist
    # grows as it downloads instead of appearing all at once at the end,
    # and one slow or hung track can't hold up what's already on disk.
    resolved: dict[int, Optional[str]] = {}
    m3u_lock = asyncio.Lock()

    def _order(index: int, song: dict[str, Any]) -> int:
        return int(song.get('downtify_track_order') or index)

    # One write for the whole batch, so a restart picks it back up.
    await download_service.remember_pending([
        download_service.pending_download(
            song,
            song_id,
            user_id=user_id,
            subdir=playlist_subdir,
            delay_seconds=delay_seconds,
            playlist_name=playlist_name,
            spotify_playlist_id=spotify_playlist_id,
            track_order=_order(index, song),
        )
        for index, (song, song_id) in enumerate(zip(songs, job_ids))
        if jobs[index] is not None
        and state.download_jobs.get(song_id) is jobs[index]
    ])

    async def _bounded(index: int) -> None:
        song, song_id = songs[index], job_ids[index]
        if state.download_jobs.get(song_id) is not jobs[index]:
            return
        try:
            filename = await download_service.run_download(
                song,
                song_id,
                subdir=playlist_subdir,
                delay_seconds=delay_seconds,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=_order(index, song),
                refresh_playlists=False,
                user_id=user_id,
                pending_saved=True,
            )
        except Exception:
            filename = None
        resolved[index] = filename
        if not (filename and wants_m3u):
            return
        # Serialized so concurrent downloads can't interleave writes to
        # the same file.
        async with m3u_lock:
            await _write_batch_m3u(
                songs, resolved, playlist_name, playlist_subdir
            )

    await download_service.run_queue_workers(len(job_ids), _bounded)

    if wants_m3u:
        await _write_batch_m3u(songs, resolved, playlist_name, playlist_subdir)

    await _finish_playlist_batch(
        songs,
        resolved,
        batch_id=batch_id,
        playlist_name=playlist_name,
        spotify_playlist_id=spotify_playlist_id,
        spotify_track_count=spotify_track_count,
        generate_m3u=generate_m3u,
    )


async def _finish_playlist_batch(
    songs: list[dict[str, Any]],
    resolved: dict[int, Optional[str]],
    *,
    batch_id: Optional[int],
    playlist_name: Optional[str],
    spotify_playlist_id: Optional[str],
    spotify_track_count: int,
    generate_m3u: bool,
) -> None:
    """Close a playlist batch: record its outcome, relink the playlist's
    on-disk tracks in the catalog and refresh its M3U/Navidrome playlist.

    A batch can cover only part of a Spotify playlist (e.g. downloading
    just the missing tracks), so the catalog is rebuilt from every track
    of the playlist already in the library before the refresh — otherwise
    the refreshed playlist would only contain this batch's tracks.
    """

    succeeded = sum(1 for filename in resolved.values() if filename)
    failed = len(songs) - succeeded
    if playlist_name:
        logger.info(
            'playlist batch: name={!r} downloaded={}/{} failed={}',
            playlist_name,
            succeeded,
            len(songs),
            failed,
        )
    if batch_id is not None and state.playlist_batch_store is not None:
        await asyncio.to_thread(
            state.playlist_batch_store.finish_batch,
            batch_id,
            succeeded,
            failed,
            status='complete' if failed == 0 else 'incomplete',
        )
    if not playlist_name or state.playlist_catalog is None:
        return
    if spotify_track_count and len(songs) < spotify_track_count:
        logger.info(
            'playlist batch: partial run {}/{} tracks for {!r}; rebuilding '
            'the catalog from the library before the playlist refresh',
            len(songs),
            spotify_track_count,
            playlist_name,
        )

    def _catalog_batch() -> None:
        catalog = state.playlist_catalog
        downloader = state.downloader
        if catalog is None or downloader is None:
            return
        download_dir = Path(downloader.download_dir)
        slskd_dir = slskd_dir_from_downloader(downloader)
        extras = _music_folders()
        if spotify_playlist_id:
            catalog.ensure_playlist(
                playlist_name, spotify_id=spotify_playlist_id
            )
        for index, song in enumerate(songs):
            filename = resolved.get(index)
            full = (
                locate_library_file(filename, download_dir, slskd_dir, extras)
                if filename
                else None
            )
            if full is None or hidden_from_playlist(
                playlist_name, song, filename
            ):
                continue
            catalog.upsert_track(
                playlist_name,
                song,
                filename,
                full,
                track_order=int(song.get('downtify_track_order') or index),
            )
        if spotify_playlist_id:
            linked = rebuild_playlist_catalog_from_library(
                playlist_name, spotify_playlist_id
            )
            logger.info(
                'playlist batch: catalog has {} on-disk track(s) for {!r}',
                linked,
                playlist_name,
            )

    await asyncio.to_thread(_catalog_batch)

    do_m3u, do_navidrome = playlist_refresh_enabled(state.settings)
    if not generate_m3u:
        do_m3u = False
    if do_m3u or do_navidrome:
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
                _effective_navidrome_settings(state.settings).get(
                    'scan_after_download', True
                )
            ),
            playlist_spotify_cache=state.playlist_spotify_cache,
            cover_cache=state.cover_cache,
            metadata_cache=state.metadata_cache,
        )


def rebuild_playlist_catalog_from_library(
    playlist_name: str,
    spotify_playlist_id: str,
    *,
    same_songs: bool = True,
) -> int:
    """Link every on-disk Spotify playlist track into the catalog (upsert).

    A track is found by its Spotify id (track index), the file name a
    download of it would have, or the playlist's own catalog rows. With
    *same_songs*, a track none of those find is also looked up as the
    same song anywhere in the library - the same ISRC, else the same
    lead artist, title and length (:mod:`downtify.library.songs`) - so a
    song the library already had (an older download under another name,
    a file in an existing music folder) joins the playlist instead of
    staying "missing" (issue #550). Returns the number of tracks linked.
    """

    if (
        state.playlist_catalog is None
        or state.downloader is None
        or state.track_index is None
    ):
        return 0
    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        return 0
    try:
        resolved_name, tracks = playlist_sync._fetch_playlist_tracks(sid)
    except Exception:
        logger.opt(exception=True).warning(
            'playlist batch: catalog rebuild failed for {!r}',
            playlist_name,
        )
        return 0
    pl_name = str(resolved_name or playlist_name or '').strip()
    if not pl_name:
        return 0

    subdir = _playlist_subdir_for_name(pl_name)
    catalog_filenames = _catalog_filenames_for_playlist(pl_name, sid)
    dl_dir = Path(state.downloader.download_dir)
    slskd = slskd_dir_from_downloader(state.downloader)
    extras = _music_folders()
    state.playlist_catalog.ensure_playlist(pl_name, spotify_id=sid)

    linked = 0
    # The library by song, read once and only when a track needs it.
    songs: list[Any] = []
    for index, track in enumerate(tracks):
        filename: Optional[str] = None
        full: Optional[Path] = None
        hit = resolve_existing_download(
            state.downloader,
            track,
            subdir=subdir,
            track_index=state.track_index,
            extra_dirs=extras,
        )
        if hit:
            filename = hit[0]
            full = locate_library_file(filename, dl_dir, slskd, extras)
        else:
            tid = normalize_spotify_track_id(track)
            if tid and catalog_filenames:
                filename = str(catalog_filenames.get(tid) or '').strip()
                if filename:
                    full = locate_library_file(filename, dl_dir, slskd, extras)
        if full is None and same_songs:
            if not songs:
                songs.append(library_songs())
            filename, full = _same_song_file(track, songs[0])
        if (
            filename
            and full is not None
            and not hidden_from_playlist(pl_name, track, filename)
        ):
            state.playlist_catalog.upsert_track(
                pl_name, track, filename, full, track_order=index
            )
            linked += 1
    return linked


def _same_song_file(
    track: dict[str, Any], songs: Any
) -> tuple[Optional[str], Optional[Path]]:
    """``(stored path, file)`` of the library file holding *track* as the
    same song (see :func:`_rebuild_playlist_catalog_from_library`), also
    indexed under the track's Spotify id; ``(None, None)`` otherwise."""

    if songs is None:
        return None, None
    found = songs.find(track)
    if not found:
        return None, None
    full = resolve_library_file(found, app_state.library_context())
    if full is None:
        return None, None
    if state.track_index is not None and not state.track_index.lookup_song(
        track
    ):
        state.track_index.register_song(track, found, full_path=full)
    return found, full


def _playlist_subdir_for_name(playlist_name: str) -> str:
    return m3u.sanitize_playlist_name(playlist_name)


def _catalog_filenames_for_playlist(
    playlist_name: str,
    spotify_playlist_id: str,
) -> dict[str, str]:
    """Map Spotify track id to on-disk filename from the playlist catalog."""

    if state.playlist_catalog is None:
        return {}
    sid = str(spotify_playlist_id or '').strip()
    names: list[str] = []
    if str(playlist_name or '').strip():
        names.append(str(playlist_name).strip())
    for row in state.playlist_catalog.list_playlists_with_spotify_id():
        if sid and row['spotify_id'] != sid:
            continue
        name = str(row['name'] or '').strip()
        if name and name not in names:
            names.append(name)
    by_tid: dict[str, str] = {}
    for name in names:
        for row in state.playlist_catalog.list_tracks(name):
            tid = str(row.get('track_spotify_id') or '').strip()
            filename = str(row.get('filename') or '').strip()
            if tid and filename:
                by_tid[tid] = filename
    return by_tid


def _song_row_hint(song: dict[str, Any]) -> dict[str, Any]:
    return {
        'song_id': song.get('song_id'),
        'name': song.get('name') or '',
        'artists': list(song.get('artists') or []),
        'album_name': song.get('album_name') or '',
        'cover_url': song.get('cover_url') or '',
        'url': song.get('url') or '',
        'duration': song.get('duration') or 0,
    }


def batch_scope(request: Optional[Request]) -> Optional[int]:
    """Whose batches *request* sees: ``None`` (everyone's) for an admin."""

    return (
        None
        if deps.request_is_admin(request)
        else deps.request_user_id(request)
    )


def _is_spotify_playlist_watch(watch: MonitoredPlaylist) -> bool:
    """Whether *watch* follows a Spotify playlist.

    A watch's ``spotify_id`` column holds whatever it follows: a YouTube
    Music playlist id, an artist's channel id or a podcast's id. Only a
    Spotify playlist's id may be looked up on Spotify (the playlist cache
    does that in the background); anything else only fills the log with
    "Spotify entity not found" errors.
    """

    return (
        watch.kind == KIND_PLAYLIST
        and watch.source == SOURCE_SPOTIFY
        and bool(str(watch.spotify_id or '').strip())
    )


def known_spotify_playlist_sources(
    user_id: Optional[int] = None,
) -> dict[str, dict[str, Any]]:
    """Merge Spotify playlist ids from batch store, catalog, and monitor.

    With *user_id*: only their batches and playlists (monitor watches
    are the admin's). Without it: everything.
    """

    sources: dict[str, dict[str, Any]] = {}
    if state.playlist_batch_store is not None:
        for batch in state.playlist_batch_store.list_latest_batches(user_id):
            sid = str(batch['spotify_playlist_id'] or '').strip()
            if not sid:
                continue
            sources[sid] = {
                'playlist_name': batch['playlist_name'],
                'playlist_url': batch['playlist_url'],
                'expected_hint': int(batch.get('expected_count') or 0),
                'batch': batch,
            }
    if state.playlist_catalog is not None:
        owners: dict[str, int] = {}
        if user_id is not None and state.playlist_catalog is not None:
            try:
                owners = {
                    str(name or '').strip().casefold(): int(uid or 0)
                    for name, uid in state.playlist_catalog.playlist_owner_map().items()
                }
            except Exception:
                logger.opt(exception=True).debug(
                    'Could not read playlist owners'
                )
        for row in state.playlist_catalog.list_playlists_with_spotify_id():
            sid = str(row['spotify_id'] or '').strip()
            # An older version stored YouTube Music watches' ids here too.
            if not is_spotify_id(sid):
                continue
            if (
                user_id is not None
                and owners.get(str(row['name'] or '').strip().casefold(), 0)
                != user_id
            ):
                continue
            if sid not in sources:
                sources[sid] = {
                    'playlist_name': row['name'],
                    'playlist_url': f'https://open.spotify.com/playlist/{sid}',
                    'expected_hint': int(row.get('track_count') or 0),
                    'batch': None,
                }
            else:
                entry = sources[sid]
                if not entry.get('playlist_name'):
                    entry['playlist_name'] = row['name']
                if int(row.get('track_count') or 0) > int(
                    entry.get('expected_hint') or 0
                ):
                    entry['expected_hint'] = int(row['track_count'])
        monitor_by_name: dict[str, Any] = {}
        if state.monitor_db is not None and user_id is None:
            for pl in state.monitor_db.list_playlists():
                name = str(pl.name or '').strip()
                if name:
                    monitor_by_name[name] = pl
        batch_by_name: dict[str, dict[str, Any]] = {}
        if state.playlist_batch_store is not None:
            for batch in state.playlist_batch_store.list_latest_batches(
                user_id
            ):
                name = str(batch.get('playlist_name') or '').strip()
                if name:
                    batch_by_name[name] = batch
        for name in state.playlist_catalog.list_playlist_names():
            if (
                user_id is not None
                and owners.get(name.strip().casefold(), 0) != user_id
            ):
                continue
            sid = state.playlist_catalog.spotify_id_for_playlist(name) or ''
            if not sid:
                mon = monitor_by_name.get(name)
                if mon and _is_spotify_playlist_watch(mon):
                    sid = str(mon.spotify_id).strip()
                else:
                    batch = batch_by_name.get(name)
                    if batch:
                        sid = str(batch['spotify_playlist_id']).strip()
            if not is_spotify_id(sid) or sid in sources:
                continue
            track_count = len(state.playlist_catalog.list_tracks(name))
            sources[sid] = {
                'playlist_name': name,
                'playlist_url': f'https://open.spotify.com/playlist/{sid}',
                'expected_hint': track_count,
                'batch': batch_by_name.get(name),
            }
    if state.monitor_db is not None and user_id is None:
        for pl in state.monitor_db.list_playlists():
            if not _is_spotify_playlist_watch(pl):
                continue
            sid = str(pl.spotify_id or '').strip()
            if not sid:
                continue
            if sid not in sources:
                sources[sid] = {
                    'playlist_name': pl.name,
                    'playlist_url': pl.url,
                    'expected_hint': int(pl.last_track_count or 0),
                    'batch': None,
                }
            else:
                entry = sources[sid]
                if pl.name and (
                    not entry.get('playlist_name')
                    or entry['playlist_name'] == sid
                ):
                    entry['playlist_name'] = pl.name
                if pl.url:
                    entry['playlist_url'] = pl.url
    return sources


def known_spotify_playlist_ids() -> list[str]:
    """Spotify playlist ids tracked by batches, catalog, and monitor."""

    return list(known_spotify_playlist_sources().keys())


def _resolve_playlist_batch_status(
    *,
    missing_count: int,
    active_count: int,
    expected_count: int,
    batch: Optional[dict[str, Any]] = None,
) -> str:
    """Derive batch status from live counts (not stale DB status alone)."""

    if active_count > 0:
        return 'in_progress'
    if missing_count == 0 and expected_count > 0:
        if batch is not None and state.playlist_batch_store is not None:
            if batch.get('status') != 'complete':
                state.playlist_batch_store.mark_complete(batch['id'])
        return 'complete'
    if missing_count > 0:
        return 'incomplete'
    if batch is not None and batch.get('status') == 'complete':
        return 'complete'
    if batch is not None:
        return str(batch.get('status') or 'incomplete')
    return 'complete'


def _playlist_batch_summary(
    spotify_id: str,
    playlist_name: str,
    playlist_url: str,
    *,
    batch: Optional[dict[str, Any]] = None,
    expected_hint: int = 0,
    snapshot: Optional[LibrarySnapshot] = None,
) -> dict[str, Any]:
    """Counts from cached Spotify track list + library scan.

    *snapshot* (see :func:`_library_snapshot`) matches the tracks in
    memory instead of on disk.
    """

    active_count = active_queue_count_for_playlist(
        spotify_id, state.download_jobs
    )

    if state.playlist_catalog is not None:
        for row in state.playlist_catalog.list_playlists_with_spotify_id():
            if row['spotify_id'] != spotify_id:
                continue
            if not playlist_name or playlist_name == spotify_id:
                playlist_name = str(row['name'])
            break

    cached_name: Optional[str] = None
    cached_tracks: Optional[list[dict[str, Any]]] = None
    if state.playlist_spotify_cache is not None:
        hit = state.playlist_spotify_cache.get(spotify_id)
        if hit is not None:
            cached_name, cached_tracks = hit

    if cached_tracks is not None:
        if cached_name:
            playlist_name = cached_name
        cached_tracks = _without_hidden_songs(playlist_name, cached_tracks)
        expected_count = len(cached_tracks)
        downloaded_count = 0
        missing_count = expected_count
        if (
            cached_tracks
            and state.downloader is not None
            and state.track_index is not None
        ):
            subdir = _playlist_subdir_for_name(playlist_name)
            catalog_filenames = _catalog_filenames_for_playlist(
                playlist_name,
                spotify_id,
            )
            downloaded_count, missing_tracks = split_tracks_by_library(
                cached_tracks,
                downloader=state.downloader,
                track_index=state.track_index,
                subdir=subdir,
                catalog_filenames=catalog_filenames,
                snapshot=snapshot,
                extra_dirs=_music_folders(),
            )
            missing_count = len(missing_tracks)
        status = _resolve_playlist_batch_status(
            missing_count=missing_count,
            active_count=active_count,
            expected_count=expected_count,
            batch=batch,
        )
        if status == 'complete':
            missing_count = 0
        return {
            'batch_id': batch['id'] if batch else None,
            'spotify_playlist_id': spotify_id,
            'playlist_name': playlist_name,
            'playlist_url': playlist_url,
            'expected_count': expected_count,
            'downloaded_count': downloaded_count,
            'missing_count': missing_count,
            'missing_tracks': [],
            'active_in_queue': active_count,
            'status': status,
            'source': 'cache',
            'started_at': batch.get('started_at') if batch else None,
            'finished_at': batch.get('finished_at') if batch else None,
        }

    downloaded_count = 0
    if state.playlist_catalog is not None:
        for row in state.playlist_catalog.list_playlists_with_spotify_id():
            if row['spotify_id'] != spotify_id:
                continue
            downloaded_count = int(row.get('track_count') or 0)
            break
        if not downloaded_count and playlist_name:
            downloaded_count = len(
                state.playlist_catalog.list_tracks(playlist_name)
            )

    expected_count = max(int(expected_hint or 0), 0)
    if batch is not None:
        expected_count = max(
            expected_count, int(batch.get('expected_count') or 0)
        )

    status = 'in_progress' if active_count > 0 else 'pending'
    return {
        'batch_id': batch['id'] if batch else None,
        'spotify_playlist_id': spotify_id,
        'playlist_name': playlist_name,
        'playlist_url': playlist_url,
        'expected_count': expected_count,
        'downloaded_count': downloaded_count,
        'missing_count': 0,
        'missing_tracks': [],
        'active_in_queue': active_count,
        'status': status,
        'source': 'pending',
        'started_at': batch.get('started_at') if batch else None,
        'finished_at': batch.get('finished_at') if batch else None,
    }


def _without_hidden_songs(
    playlist_name: str, tracks: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """*tracks* (a playlist's source rows) minus the songs its owner hid
    from it: they neither count as expected nor as missing."""

    hidden = hidden_songs_for(playlist_name)
    if not hidden:
        return tracks
    return [track for track in tracks if not hidden.hides_song(track)]


def _playlist_completeness_report(
    spotify_id: str,
    playlist_name: str,
    playlist_url: str,
    *,
    batch: Optional[dict[str, Any]] = None,
    expected_hint: int = 0,
    include_missing_tracks: bool = True,
    refresh: bool = False,
    user_id: Optional[int] = None,
) -> dict[str, Any]:
    tracks: list[dict[str, Any]] = []
    try:
        fetched_name, tracks = playlist_sync._fetch_playlist_tracks(
            spotify_id, refresh=refresh
        )
        if fetched_name:
            playlist_name = fetched_name
    except Exception:
        logger.opt(exception=True).debug(
            'playlist batch: Spotify fetch failed for {}',
            spotify_id,
        )
    tracks = _without_hidden_songs(playlist_name, tracks)

    subdir = _playlist_subdir_for_name(playlist_name)
    catalog_filenames = _catalog_filenames_for_playlist(
        playlist_name,
        spotify_id,
    )
    owned: Optional[set[str]] = None
    if user_id is not None and state.track_owners is not None:
        owned = state.track_owners.owned_keys(user_id)
    downloaded_count, missing_tracks = split_tracks_by_library(
        tracks,
        downloader=state.downloader,
        track_index=state.track_index,
        subdir=subdir,
        catalog_filenames=catalog_filenames,
        owned_keys=owned,
        folder=user_folder_service.folder_for(user_id or 0),
        extra_dirs=_music_folders(),
    )
    expected_count = len(tracks) or int(expected_hint or 0)
    if batch is not None and not expected_count:
        expected_count = int(batch.get('expected_count') or 0)
    missing_count = len(missing_tracks)
    if not tracks and expected_count > downloaded_count:
        missing_count = expected_count - downloaded_count

    active_count = active_queue_count_for_playlist(
        spotify_id, state.download_jobs, user_id
    )

    status = _resolve_playlist_batch_status(
        missing_count=missing_count,
        active_count=active_count,
        expected_count=expected_count,
        batch=batch,
    )

    track_hints = (
        [_song_row_hint(t) for t in missing_tracks]
        if include_missing_tracks
        else []
    )

    return {
        'batch_id': batch['id'] if batch else None,
        'spotify_playlist_id': spotify_id,
        'playlist_name': playlist_name,
        'playlist_url': playlist_url,
        'expected_count': expected_count,
        'downloaded_count': downloaded_count,
        'missing_count': missing_count,
        'missing_tracks': track_hints,
        'active_in_queue': active_count,
        'status': status,
        'source': 'spotify',
        'started_at': batch.get('started_at') if batch else None,
        'finished_at': batch.get('finished_at') if batch else None,
    }


def report_for_spotify_playlist(
    spotify_playlist_id: str,
    *,
    mode: str = 'estimate',
    include_missing_tracks: bool = True,
    refresh: bool = False,
    user_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        return None
    meta = known_spotify_playlist_sources(user_id).get(sid)
    if meta is None:
        return None
    batch = meta.get('batch')
    name = str(meta.get('playlist_name') or sid)
    url = str(
        meta.get('playlist_url') or f'https://open.spotify.com/playlist/{sid}'
    )
    hint = int(meta.get('expected_hint') or 0)
    if mode == 'spotify':
        return _playlist_completeness_report(
            sid,
            name,
            url,
            batch=batch if isinstance(batch, dict) else None,
            expected_hint=hint,
            include_missing_tracks=include_missing_tracks,
            refresh=refresh,
            user_id=user_id,
        )
    report = _playlist_batch_summary(
        sid,
        name,
        url,
        batch=batch if isinstance(batch, dict) else None,
        expected_hint=hint,
    )
    return report


def _library_snapshot() -> Optional[LibrarySnapshot]:
    """The track index and the listing's paths, read once, so a batch
    summary checks thousands of tracks without touching the disk.
    ``None`` until the listing snapshot exists (the summary then checks
    on disk, as before)."""

    if state.track_index is None:
        return None
    pairs = peek_cached_path_pairs(app_state.library_context())
    if pairs is None:
        return None
    try:
        track_files = state.track_index.filenames_by_spotify_id()
    except Exception:
        logger.opt(exception=True).debug('Could not read the track index')
        return None
    return LibrarySnapshot.build(track_files, [s for s, _r in pairs])


def build_playlist_batch_reports(
    *,
    include_tracks: bool = False,
    user_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    if state.downloader is None or state.track_index is None:
        return []

    builder = (
        _playlist_completeness_report
        if include_tracks
        else _playlist_batch_summary
    )
    kwargs: dict[str, Any] = (
        {'user_id': user_id}
        if builder is _playlist_completeness_report
        else {'snapshot': _library_snapshot()}
    )
    reports: list[dict[str, Any]] = []
    for sid, meta in known_spotify_playlist_sources(user_id).items():
        batch = meta.get('batch')
        reports.append(
            builder(
                sid,
                str(meta.get('playlist_name') or sid),
                str(
                    meta.get('playlist_url')
                    or f'https://open.spotify.com/playlist/{sid}'
                ),
                batch=batch if isinstance(batch, dict) else None,
                expected_hint=int(meta.get('expected_hint') or 0),
                **kwargs,
            )
        )
    reports.sort(
        key=lambda row: (
            row.get('status') != 'complete',
            row.get('playlist_name') or '',
        )
    )
    return reports


def collect_playlist_batch_sync_rows() -> list[dict[str, Any]]:
    """Playlist rows for startup batch registration."""

    rows: list[dict[str, Any]] = []
    for sid, meta in known_spotify_playlist_sources().items():
        rows.append({
            'spotify_id': sid,
            'name': str(meta.get('playlist_name') or sid),
            'url': str(
                meta.get('playlist_url')
                or f'https://open.spotify.com/playlist/{sid}'
            ),
            'track_count': int(meta.get('expected_hint') or 0),
        })
    return rows


def build_incomplete_playlist_reports(
    *,
    include_tracks: bool = False,
    user_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Playlists that still need work (missing tracks or active queue jobs)."""

    return [
        row
        for row in build_playlist_batch_reports(
            include_tracks=include_tracks, user_id=user_id
        )
        if row['status'] != 'complete'
    ]


def missing_tracks_for_playlist(
    spotify_playlist_id: str,
    *,
    user_id: Optional[int] = None,
) -> tuple[str, str, list[dict[str, Any]]]:
    if state.downloader is None or state.track_index is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        raise HTTPException(
            status_code=400, detail='spotify_playlist_id required'
        )

    try:
        playlist_name, tracks = playlist_sync._fetch_playlist_tracks(sid)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail='Failed to fetch playlist from Spotify'
        ) from exc
    # A song hidden from the playlist is never "missing" from it.
    tracks = _without_hidden_songs(playlist_name, tracks)

    subdir = _playlist_subdir_for_name(playlist_name)
    catalog_filenames = _catalog_filenames_for_playlist(
        playlist_name,
        sid,
    )
    owned: Optional[set[str]] = None
    if user_id is not None and state.track_owners is not None:
        owned = state.track_owners.owned_keys(user_id)
    _downloaded, missing = split_tracks_by_library(
        tracks,
        downloader=state.downloader,
        track_index=state.track_index,
        subdir=subdir,
        catalog_filenames=catalog_filenames,
        owned_keys=owned,
        folder=user_folder_service.folder_for(user_id or 0),
        extra_dirs=_music_folders(),
    )
    playlist_url = f'https://open.spotify.com/playlist/{sid}'
    return playlist_name, playlist_url, missing


async def submit_playlist_batch(
    songs: list[dict[str, Any]],
    playlist_url: str,
    *,
    generate_m3u: bool,
    batch_id: Optional[int] = None,
    playlist_name: Optional[str] = None,
    cover_url: Optional[str] = None,
    user_id: int = 0,
    as_album: bool = False,
    queued_by: str = '',
) -> dict[str, Any]:
    """Queue *songs* as one batch. *queued_by* is what the queue says
    put them there (``download_service.QUEUED_BY_KINDS``); by default a
    playlist download, or an album one with *as_album*."""

    valid_songs: list[dict[str, Any]] = []
    job_ids: list[str] = []
    kind = queued_by or ('album' if as_album else 'playlist')
    named = kind in {'playlist', 'album'}
    for song in songs:
        if not isinstance(song, dict):
            continue
        name = ''
        if named:
            name = playlist_name or ''
            if kind == 'album' and not name:
                name = str(song.get('album_name') or '')
        download_service.mark_queued_by(
            song, kind, name, playlist_url if named else ''
        )
        song_id = download_service.register_job(
            song, status='queued', user_id=user_id
        )
        valid_songs.append(song)
        job_ids.append(song_id)

    if not valid_songs:
        raise HTTPException(status_code=400, detail='No valid songs in batch')

    # One frame for the whole batch. Per-row ``queued`` events made a
    # large playlist or CSV rebuild the queue once per track.
    await state.connections.broadcast({'type': 'queue_reload'})

    task = app_state.spawn_task(
        process_batch(
            valid_songs,
            job_ids,
            playlist_url,
            generate_m3u,
            playlist_name,
            batch_id=batch_id,
            cover_url=cover_url,
            user_id=user_id,
            as_album=as_album,
        ),
        name='playlist-batch',
    )

    def _log_batch_failure(t: asyncio.Task) -> None:
        if t.cancelled():
            return
        exc = t.exception()
        if exc is not None:
            logger.opt(exception=exc).error('Batch processing crashed')

    task.add_done_callback(_log_batch_failure)
    return {'job_ids': job_ids, 'count': len(job_ids)}


def library_songs() -> Any:
    """The library by song (artist, title, length), to count what it has
    of an artist's releases; ``None`` when it can't be read."""

    try:
        return LibrarySongs(listing_for_request(app_state.library_context()))
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the library to compare with an artist catalogue'
        )
        return None
