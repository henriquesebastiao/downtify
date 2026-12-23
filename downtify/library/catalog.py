"""Unified library listing and safe path resolution for player + UI."""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional

from downtify.core import metrics
from downtify.library.cache_keys import file_content_key_from_name_and_size
from downtify.library.catalog_worker import fold_library_entries
from downtify.library.metadata import library_entry_for_file
from downtify.library.metadata_cache import LibraryMetadataCache
from downtify.library.paths import (
    ResolvedLibraryRoots,
    extra_dir_id,
    library_stored_path,
    locate_library_file,
)
from downtify.library.paths_cache import (
    get_cached_path_pairs,
    get_cached_track_entries,
    listing_lock,
    peek_cached_path_pairs,
    peek_cached_track_entries,
    set_listing_refresh_fn,
    store_cached_track_entries,
)
from downtify.library.track_index import TrackIndex
from downtify.playlists.catalog import PlaylistCatalog

if TYPE_CHECKING:
    from downtify.library.visibility import HiddenRules

AUDIO_EXTENSIONS = frozenset({
    '.mp3',
    '.m4a',
    '.flac',
    '.ogg',
    '.wav',
    '.aac',
    '.opus',
})


@dataclass(frozen=True)
class LibraryContext:
    download_dir: Path
    slskd_dir: Optional[Path] = None
    extra_dirs: tuple[Path, ...] = ()
    track_index: Optional[TrackIndex] = None
    metadata_cache: Optional[LibraryMetadataCache] = None
    playlist_catalog: Optional[PlaylistCatalog] = None
    primary_extra_id: str = ''
    hidden_files: frozenset[str] = frozenset()
    hidden_resolved: frozenset[str] = frozenset()


def library_context_from_state(
    download_dir: Path,
    settings: dict[str, Any],
    track_index: Optional[TrackIndex] = None,
    metadata_cache: Optional[LibraryMetadataCache] = None,
    playlist_catalog: Optional[PlaylistCatalog] = None,
    hidden_files: frozenset[str] = frozenset(),
    hidden_resolved: frozenset[str] = frozenset(),
) -> LibraryContext:
    slskd_raw = settings.get('slskd')
    slskd_dir: Optional[Path] = None
    if isinstance(slskd_raw, dict):
        source = str(slskd_raw.get('source_dir') or '').strip()
        if source:
            slskd_dir = Path(source)
    from downtify.library.external import extra_dirs_from_settings  # noqa: PLC0415  # import cycle

    extra_dirs = extra_dirs_from_settings(
        settings, Path(download_dir), slskd_dir
    )
    external = settings.get('external_library')
    primary = (
        str(external.get('primary_folder') or '')
        if isinstance(external, dict)
        else ''
    )
    primary_id = next(
        (extra_dir_id(root) for root in extra_dirs if str(root) == primary), ''
    )
    return LibraryContext(
        hidden_files=hidden_files,
        hidden_resolved=hidden_resolved,
        primary_extra_id=primary_id,
        download_dir=Path(download_dir),
        slskd_dir=slskd_dir,
        extra_dirs=extra_dirs,
        track_index=track_index,
        metadata_cache=metadata_cache,
        playlist_catalog=playlist_catalog,
    )


#: Marker in the name of the working copy a library upgrade writes
#: before swapping it in (see ``downtify.upgrade.runner``). It lives in
#: the library folder for the few seconds a rewrite takes, and must
#: never show up as a track of its own.
UPGRADE_STAGING_MARKER = '.downtify-upgrade'

#: Cap on ``GET /tracks?limit=`` and ``POST /api/library/lookup``.
TRACK_QUERY_LIMIT_MAX = 200
LOOKUP_SONG_MAX = 200

# Same rules as ``frontend/src/lib/library.js`` ``songKey``.
_SAME_SONG_TAG = re.compile(
    r'[([](?:(?:feat|ft|with)\b|[^)\]]*remaster)[^)\]]*[)\]]',
    re.IGNORECASE,
)
_FEAT_TAIL = re.compile(r'\s(feat|ft)\.?\s.*$')
_REMASTER_TAIL = re.compile(r'\s-\s[^-]*remaster[^-]*$')
_ARTIST_SPLIT = re.compile(r',|;| & ')

#: Top-level folder podcast episodes live under (see
#: ``downtify.player.podcasts``). Excluded from the library scan below, so
#: episodes never show up as tracks, albums or artists, and never reach
#: an Upgrade library run — they have no Spotify track id and no lyrics
#: to look for, and neither module needs to know podcasts exist.
PODCASTS_DIRNAME = 'Podcasts'


#: Sidecar artwork Downtify writes (playlist covers) or that already
#: sits beside downloaded tracks.
IMAGE_EXTENSIONS = frozenset({'.jpg', '.jpeg', '.png', '.webp'})


def _is_audio(path: Path) -> bool:
    if UPGRADE_STAGING_MARKER in path.name:
        return False
    return path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS


def _is_image(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS


def _resolve_within_library(
    stored: str,
    ctx: LibraryContext,
    accept: Callable[[Path], bool],
) -> Optional[Path]:
    """A library-relative path, confined to the library's own folders."""

    text = str(stored or '').strip().replace('\\', '/')
    if text in getattr(ctx, 'hidden_files', frozenset()):
        return None
    if not text or text.startswith('/'):
        return None
    if '\0' in text:
        return None
    # Files in the library trash must not be served as normal media.
    if '.downtify-trash' in text.split('/'):
        return None

    candidate = locate_library_file(
        text, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    )
    if candidate is None or not accept(candidate):
        return None
    if '.downtify-trash' in candidate.parts or str(
        candidate.resolve()
    ) in getattr(ctx, 'hidden_resolved', frozenset()):
        return None

    allowed_roots = [ctx.download_dir.resolve()]
    if ctx.slskd_dir is not None:
        slskd_resolved = ctx.slskd_dir.resolve()
        if slskd_resolved not in allowed_roots:
            allowed_roots.append(slskd_resolved)
    for extra in ctx.extra_dirs:
        try:
            extra_resolved = extra.resolve()
        except OSError:
            extra_resolved = extra
        if extra_resolved not in allowed_roots:
            allowed_roots.append(extra_resolved)

    for root in allowed_roots:
        try:
            candidate.relative_to(root)
            return candidate
        except ValueError:
            continue
    return None


#: A song's music video (downtify/downloads/music_video.py): never listed as a song.
VIDEO_EXTENSIONS = frozenset({'.mp4', '.mkv', '.webm'})


def resolve_library_video(stored: str, ctx: LibraryContext) -> Optional[Path]:
    """A library-relative path to a saved music video, confined to the
    library like :func:`resolve_library_file`."""

    return _resolve_within_library(
        stored,
        ctx,
        lambda path: (
            path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
        ),
    )


def resolve_library_file(stored: str, ctx: LibraryContext) -> Optional[Path]:
    """Resolve a library-relative path if it points to an allowed audio file."""

    return _resolve_within_library(stored, ctx, _is_audio)


def resolve_library_image(stored: str, ctx: LibraryContext) -> Optional[Path]:
    """Resolve a library-relative path to a cover image sitting in the library.

    Same path-traversal confinement as :func:`resolve_library_file`, for
    the sidecar artwork saved next to a playlist's M3U (see
    ``downtify.downloads.downloader.save_playlist_cover``).
    """

    return _resolve_within_library(stored, ctx, _is_image)


def _under_podcasts(file_path: Path, download_dir: Path) -> bool:
    try:
        file_path.relative_to(download_dir / PODCASTS_DIRNAME)
    except ValueError:
        return False
    return True


def _register_path(
    file_path: Path,
    ctx: LibraryContext,
    by_resolved: dict[str, str],
    roots: ResolvedLibraryRoots,
) -> None:
    if UPGRADE_STAGING_MARKER in file_path.name:
        return
    if '.downtify-trash' in file_path.parts:
        return
    if file_path.suffix.lower() not in AUDIO_EXTENSIONS:
        return
    try:
        resolved = file_path.resolve()
    except OSError:
        return
    if _under_podcasts(resolved, ctx.download_dir):
        return
    resolved_key = str(resolved)
    if resolved_key in getattr(
        ctx, 'hidden_resolved', frozenset()
    ) or roots.stored_for(resolved) in getattr(
        ctx, 'hidden_files', frozenset()
    ):
        return
    if resolved_key in by_resolved:
        return
    by_resolved[resolved_key] = roots.stored_for(resolved)


def _walk_audio_files(root: Path, *, prune_podcasts: bool = False):
    """Yield audio files under *root* without visiting every other file."""

    try:
        if not root.is_dir():
            return
    except OSError:
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [name for name in dirnames if name != '.downtify-trash']
        current = Path(dirpath)
        if prune_podcasts and current == root:
            dirnames[:] = [
                name for name in dirnames if name != PODCASTS_DIRNAME
            ]
        for name in filenames:
            if UPGRADE_STAGING_MARKER in name:
                continue
            suffix = Path(name).suffix.lower()
            if suffix not in AUDIO_EXTENSIONS:
                continue
            yield current / name


def _scan_library_path_pairs(ctx: LibraryContext) -> list[tuple[str, str]]:
    """Scan disk for playable ``(stored, resolved)`` pairs (uncached)."""

    by_resolved: dict[str, str] = {}
    roots = ResolvedLibraryRoots.from_dirs(
        ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    )

    for path in _walk_audio_files(ctx.download_dir, prune_podcasts=True):
        _register_path(path, ctx, by_resolved, roots)

    if ctx.slskd_dir is not None and roots.slskd != roots.download:
        for path in _walk_audio_files(ctx.slskd_dir):
            _register_path(path, ctx, by_resolved, roots)

    for extra_resolved, _folder_id in roots.extras:
        if extra_resolved == roots.download:
            continue
        if roots.slskd is not None and extra_resolved == roots.slskd:
            continue
        for path in _walk_audio_files(extra_resolved):
            _register_path(path, ctx, by_resolved, roots)

    if ctx.track_index is not None:
        for stored in ctx.track_index.list_filenames():
            full = resolve_library_file(stored, ctx)
            if full is not None:
                by_resolved[str(full.resolve())] = library_stored_path(
                    full, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
                )

    return sorted(
        ((stored, resolved) for resolved, stored in by_resolved.items()),
        key=lambda item: item[0],
    )


def list_library_path_pairs(ctx: LibraryContext) -> list[tuple[str, str]]:
    """Playable library entries as ``(stored key, resolved path)``."""

    return get_cached_path_pairs(ctx, _scan_library_path_pairs)


def list_library_paths(ctx: LibraryContext) -> list[str]:
    """All playable library entries (downloads, slskd, extra folders)."""

    return [stored for stored, _resolved in list_library_path_pairs(ctx)]


def _attach_playlists_to_entries(
    entries: list[dict[str, Any]],
    pairs: list[tuple[str, Path]],
    catalog: PlaylistCatalog,
) -> None:
    content_keys: list[str] = []
    filenames: list[str] = []
    ck_by_file: dict[str, str] = {}
    size_by_file = {
        str(entry.get('file') or '').replace('\\', '/'): int(
            entry.get('size') or 0
        )
        for entry in entries
    }
    for stored, full in pairs:
        name = str(stored or '').strip().replace('\\', '/')
        if name:
            filenames.append(name)
        ck = file_content_key_from_name_and_size(
            full.name, size_by_file.get(name, 0)
        )
        if ck:
            content_keys.append(ck)
            if name:
                ck_by_file[name] = ck
    by_ck = catalog.playlists_by_content_keys(content_keys)
    by_fn = catalog.playlists_by_filenames(filenames)
    for entry in entries:
        fn = str(entry.get('file') or '').replace('\\', '/')
        names: set[str] = set()
        ck = ck_by_file.get(fn)
        if ck:
            names.update(by_ck.get(ck, []))
        names.update(by_fn.get(fn, []))
        if names:
            entry['playlists'] = sorted(names)


def _attach_m3u_playlists_to_entries(
    entries: list[dict[str, Any]], ctx: LibraryContext
) -> None:
    from downtify.playlists.listing import list_library_playlists  # noqa: PLC0415  # import cycle

    by_file: dict[str, set[str]] = {}
    for playlist in list_library_playlists(
        ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    ):
        name = str(playlist.get('name') or '')
        if not name:
            continue
        for stored in playlist.get('files') or []:
            by_file.setdefault(str(stored), set()).add(name)
    if not by_file:
        return
    for entry in entries:
        extra = by_file.get(str(entry.get('file') or ''))
        if not extra:
            continue
        names = set(entry.get('playlists') or [])
        names.update(extra)
        entry['playlists'] = sorted(names)


def listing_for_request(
    ctx: LibraryContext,
    *,
    allowed_keys: Optional[Collection[str]] = None,
) -> list[dict[str, Any]]:
    """Last snapshot for UI routes; never walks the library on a hit.

    ``allowed_keys`` keeps only a non-admin's own rows (the snapshot
    itself is never narrowed).
    """

    set_listing_refresh_fn(lambda: list_library_entries(ctx))
    peeked = peek_cached_track_entries(ctx)
    if peeked is not None:
        return _filter_entries(peeked, allowed_keys)
    return list_library_entries(ctx, allowed_keys=allowed_keys)


def merge_library_listing_file(ctx: LibraryContext, stored: str) -> None:
    """Add one downloaded file to the RAM snapshot without a tree walk.

    UI artist/album lists read that snapshot; a full rescan still runs
    later, after the download queue is idle.
    """

    with listing_lock():
        _merge_library_listing_file(ctx, stored)


def _merge_library_listing_file(ctx: LibraryContext, stored: str) -> None:
    """Read/modify/publish under the writer lock, never the UI read lock."""

    name = str(stored or '').strip().replace('\\', '/')
    if not name:
        return
    peeked = peek_cached_track_entries(ctx)
    if peeked is None:
        return
    already = any(
        str(row.get('file') or '').replace('\\', '/') == name for row in peeked
    )
    if already:
        return
    full = resolve_library_file(name, ctx)
    if full is None:
        return
    cache = ctx.metadata_cache
    if cache is not None:
        rows = cache.get_entries_batch([(name, full)])
    else:
        rows = [library_entry_for_file(name, full)]
    if not rows:
        return
    merged = fold_library_entries([*peeked, *rows])
    paths = peek_cached_path_pairs(ctx) or []
    if not any(str(item[0]) == name for item in paths):
        paths = [*paths, (name, str(full))]
    store_cached_track_entries(ctx, merged, paths=paths, provisional=True)


def refresh_library_listing_files(
    ctx: LibraryContext, stored_paths: Sequence[str]
) -> None:
    """Re-read files whose tags were rewritten in place (the same path:
    an album marked as a compilation, replaced audio) into the RAM
    snapshot without a tree walk.

    Not left to the background rescan: a download finishing first would
    store the snapshot with these files' old rows under the tree's new
    fingerprint (:func:`merge_library_listing_file`), and the old rows
    would then never be read again.
    """

    names = {
        str(item or '').strip().replace('\\', '/') for item in stored_paths
    }
    names.discard('')
    if not names:
        return
    peeked = peek_cached_track_entries(ctx)
    if peeked is None:
        return
    fresh: dict[str, dict[str, Any]] = {}
    for name in names:
        full = resolve_library_file(name, ctx)
        if full is None:
            continue
        cache = ctx.metadata_cache
        rows = (
            cache.get_entries_batch([(name, full)])
            if cache is not None
            else [library_entry_for_file(name, full)]
        )
        if rows:
            fresh[name] = rows[0]
    if not fresh:
        return
    # A fresh row wins over the old one, which keeps what only the listing
    # adds on top of the tags (the playlists a file is in).
    rows = [
        {**row, **fresh[key]}
        if (key := str(row.get('file') or '').replace('\\', '/')) in fresh
        else row
        for row in peeked
    ]
    store_cached_track_entries(ctx, rows, paths=peek_cached_path_pairs(ctx))


def drop_library_listing_files(
    ctx: LibraryContext, stored_paths: Sequence[str]
) -> None:
    """Remove deleted files from the RAM snapshot without a tree walk.

    Album/artist grids read that snapshot; a full rescan still runs
    later, after the download queue is idle.
    """

    with listing_lock():
        _drop_library_listing_files(ctx, stored_paths)


def _drop_library_listing_files(
    ctx: LibraryContext, stored_paths: Sequence[str]
) -> None:
    names = {
        str(item or '').strip().replace('\\', '/') for item in stored_paths
    }
    names.discard('')
    if not names:
        return
    peeked = peek_cached_track_entries(ctx)
    if peeked is None:
        return
    kept = [
        row
        for row in peeked
        if str(row.get('file') or '').replace('\\', '/') not in names
    ]
    if len(kept) == len(peeked):
        return
    paths = [
        item
        for item in (peek_cached_path_pairs(ctx) or [])
        if str(item[0]).replace('\\', '/') not in names
    ]
    store_cached_track_entries(ctx, kept, paths=paths, provisional=True)


def entry_content_key(entry: dict[str, Any]) -> str:
    """The ownership key of a listing row (no disk access needed)."""

    try:
        size = int(entry.get('size') or 0)
    except (TypeError, ValueError):
        return ''
    return (
        file_content_key_from_name_and_size(str(entry.get('file') or ''), size)
        or ''
    )


def list_library_entries(
    ctx: LibraryContext,
    *,
    fold_extra: bool = True,
    allowed_keys: Optional[Collection[str]] = None,
) -> list[dict[str, Any]]:
    """Playable library rows with title/artist from embedded tags.

    ``fold_extra`` (default) drops extra-folder duplicates and remaps
    artist names. Sync passes ``False`` so it can log those skips itself.
    ``allowed_keys`` keeps only rows whose content key is in it (a
    non-admin's library); the shared snapshot itself is never narrowed.
    """

    if fold_extra:
        cached = get_cached_track_entries(ctx)
        if cached is not None:
            return _filter_entries(
                cached,
                allowed_keys,
                hidden_files=getattr(ctx, 'hidden_files', frozenset()),
            )

    with listing_lock():
        if fold_extra:
            cached = get_cached_track_entries(ctx)
            if cached is not None:
                return _filter_entries(
                    cached,
                    allowed_keys,
                    hidden_files=getattr(ctx, 'hidden_files', frozenset()),
                )

        path_rows = list_library_path_pairs(ctx)
        pairs: list[tuple[str, Path]] = [
            (stored, Path(resolved)) for stored, resolved in path_rows
        ]
        cache = ctx.metadata_cache
        if cache is not None:
            entries = cache.get_entries_batch(pairs)
        else:
            entries = [
                library_entry_for_file(stored, full) for stored, full in pairs
            ]
        if ctx.playlist_catalog is not None and entries:
            _attach_playlists_to_entries(entries, pairs, ctx.playlist_catalog)
        if entries:
            _attach_m3u_playlists_to_entries(entries, ctx)
        if not fold_extra:
            return entries
        entries = (
            fold_library_entries(entries, ctx.primary_extra_id)
            if ctx.primary_extra_id
            else fold_library_entries(entries)
        )
        store_cached_track_entries(ctx, entries, paths=path_rows)
        metrics.note_library_scan()
        return _filter_entries(
            entries,
            allowed_keys,
            hidden_files=getattr(ctx, 'hidden_files', frozenset()),
        )


def _filter_entries(
    entries: list[dict[str, Any]],
    allowed_keys: Optional[Collection[str]],
    hidden_files: frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
    if hidden_files:
        entries = [
            e for e in entries if str(e.get('file') or '') not in hidden_files
        ]
    if allowed_keys is None:
        return entries
    allowed = set(allowed_keys)
    return [e for e in entries if entry_content_key(e) in allowed]


def list_entries_for_stored_paths(
    ctx: LibraryContext,
    stored_paths: list[str],
) -> list[dict[str, Any]]:
    """``GET /tracks`` rows for an explicit list of library keys.

    Used when a playlist page only needs its own songs, not the whole
    library. Order follows *stored_paths*.
    """

    pairs: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for stored in stored_paths:
        name = str(stored or '').strip().replace('\\', '/')
        if not name or name in seen:
            continue
        seen.add(name)
        full = resolve_library_file(name, ctx)
        if full is not None:
            pairs.append((name, full))
    cache = ctx.metadata_cache
    if cache is not None:
        by_file = {
            str(row.get('file') or ''): row
            for row in cache.get_entries_batch(pairs)
        }
        return [by_file[name] for name, _full in pairs if name in by_file]
    return [library_entry_for_file(stored, full) for stored, full in pairs]


def list_entries_for_playlist(
    ctx: LibraryContext,
    stored_paths: list[str],
) -> list[dict[str, Any]]:
    """``GET /tracks?playlist=`` rows, in playlist order.

    Read from the listing snapshot, like ``GET /tracks``: asking the disk
    about each file twice took over a second for a playlist of 4000 songs
    on a NAS. Only files the snapshot doesn't have go to the disk (a
    folded extra-folder copy, or a file too new for it).
    """

    snapshot = peek_cached_track_entries(ctx)
    if not snapshot:
        return list_entries_for_stored_paths(ctx, stored_paths)
    by_file = {str(row.get('file') or ''): row for row in snapshot}
    names = dict.fromkeys(
        name
        for name in (
            str(stored or '').strip().replace('\\', '/')
            for stored in stored_paths
        )
        if name
    )
    missing = [name for name in names if name not in by_file]
    for row in list_entries_for_stored_paths(ctx, missing):
        by_file[str(row.get('file') or '')] = row
    return [by_file[name] for name in names if name in by_file]


def fold_text(text: str) -> str:
    """Case- and accent-fold, matching the Library page's filter."""

    nfkd = unicodedata.normalize('NFD', str(text or ''))
    stripped = ''.join(
        char for char in nfkd if unicodedata.category(char) != 'Mn'
    )
    return stripped.casefold()


def song_key(artist: str, title: str) -> str:
    """Loose already-downloaded key; keep in sync with ``songKey`` in JS."""

    def clean(text: str) -> str:
        folded = fold_text(text)
        folded = _SAME_SONG_TAG.sub(' ', folded)
        folded = _FEAT_TAIL.sub(' ', folded)
        folded = _REMASTER_TAIL.sub(' ', folded)
        folded = ''.join(ch if ch.isalnum() else ' ' for ch in folded)
        return ' '.join(folded.split())

    first = _ARTIST_SPLIT.split(str(artist or ''), maxsplit=1)[0].strip()
    return f'{clean(first)}|{clean(title)}'


_VARIOUS_ARTISTS = frozenset({'various artists', 'various'})


def _first_artist(entry: dict[str, Any]) -> str:
    artists = entry.get('artists')
    if isinstance(artists, list):
        for name in artists:
            if str(name).strip():
                return str(name).strip()
    return str(entry.get('artist') or '').split(';')[0].strip()


def album_artist_of(entry: dict[str, Any]) -> str:
    """The artist a track belongs to (album artist, else first artist).

    ``Various Artists`` is treated as missing so a compilation's track - or
    a duo tagged that way (``Zé Neto & Cristiano`` in the artist tag) -
    belongs to its own first artist. Matches ``groupingArtistName`` in
    ``frontend/src/lib/library.js``.
    """

    album_artist = str(entry.get('album_artist') or '').strip()
    if album_artist and album_artist.casefold() not in _VARIOUS_ARTISTS:
        return album_artist
    return _first_artist(entry)


def album_owner_of(entry: dict[str, Any]) -> str:
    """The artist an album is listed under: its album-artist tag as it is
    - so a ``Various Artists`` compilation stays one album - else the
    track's first artist. ``Various Artists`` only counts on a track with
    the compilation flag (``TCMP`` / ``COMPILATION`` / ``cpil``), which
    Downtify writes on a real compilation: older versions tagged any song
    with several artists ``Various Artists`` without it, and such a track
    stays with its first artist's album (:func:`album_artist_of`).
    Matches ``albumOwnerName`` in the web app."""

    album_artist = str(entry.get('album_artist') or '').strip()
    if album_artist.casefold() in _VARIOUS_ARTISTS and not entry.get(
        'compilation'
    ):
        return album_artist_of(entry)
    return album_artist or _first_artist(entry)


def credited_artists_of(entry: dict[str, Any]) -> list[str]:
    """Every artist credited on this track: the one it belongs to
    (:func:`album_artist_of`), then every other credited artist. Never
    ``Various Artists``. A guest's credit only counts on a page they
    already have (see :func:`artists_with_pages`)."""

    names: list[str] = []
    seen: set[str] = set()
    artists = entry.get('artists')
    for name in [
        album_artist_of(entry),
        *(artists if isinstance(artists, list) else []),
    ]:
        text = str(name or '').strip()
        key = text.casefold()
        if not text or key in _VARIOUS_ARTISTS or key in seen:
            continue
        seen.add(key)
        names.append(text)
    return names


def artists_with_pages(entries: Iterable[dict[str, Any]]) -> set[str]:
    """The casefolded names with a Library page: every artist some track
    belongs to (:func:`album_artist_of`). A guest credit alone makes none:
    tags can name a duo's members one by one (``Henrique; Juliano``, as
    YouTube Music credits some duos), and a page per member would be an
    artist that doesn't exist. Matches ``groupArtists`` in the web app."""

    names: set[str] = set()
    for entry in entries:
        key = album_artist_of(entry).casefold()
        if key and key not in _VARIOUS_ARTISTS:
            names.add(key)
    return names


def _group_albums(
    entries: list[dict[str, Any]],
) -> dict[tuple[str, str], dict[str, Any]]:
    albums: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in entries:
        album = str(entry.get('album') or '').strip()
        if not album:
            continue
        artist = album_owner_of(entry)
        key = (artist.casefold(), album.casefold())
        bucket = albums.get(key)
        if bucket is None:
            bucket = {
                'title': album,
                'artist': artist,
                'year': str(entry.get('year') or ''),
                'added': int(entry.get('added') or 0),
                'tracks': [],
            }
            albums[key] = bucket
        bucket['tracks'].append(entry)
        bucket['added'] = max(bucket['added'], int(entry.get('added') or 0))
        if not bucket['year'] and entry.get('year'):
            bucket['year'] = str(entry.get('year') or '')
    return albums


def filter_library_entries(
    entries: list[dict[str, Any]],
    *,
    artist: str = '',
    album: str = '',
    q: str = '',
    limit: int = 0,
) -> list[dict[str, Any]]:
    """Subset of listing rows for ``GET /tracks`` query filters."""

    want_artist = str(artist or '').strip().casefold()
    want_album = str(album or '').strip().casefold()
    words = [word for word in fold_text(q).split() if word]
    cap = min(max(int(limit or 0), 0), TRACK_QUERY_LIMIT_MAX)
    out: list[dict[str, Any]] = []
    for entry in entries:
        # An artist's page wants every track they're credited on; an
        # album's page (artist = its album artist, "Various Artists"
        # included) every track of that album.
        if (
            want_artist
            and album_owner_of(entry).casefold() != want_artist
            and want_artist
            not in {name.casefold() for name in credited_artists_of(entry)}
        ):
            continue
        if want_album:
            tagged = str(entry.get('album') or '').strip().casefold()
            if tagged != want_album:
                continue
        if words:
            haystack = fold_text(
                ' '.join((
                    str(entry.get('title') or ''),
                    str(entry.get('artist') or ''),
                    str(entry.get('album') or ''),
                    str(entry.get('file') or ''),
                ))
            )
            if not all(word in haystack for word in words):
                continue
        out.append(entry)
        if cap and len(out) >= cap:
            break
    return out


def lookup_library_songs(
    ctx: LibraryContext,
    songs: Sequence[Any],
    *,
    allowed_keys: Optional[Collection[str]] = None,
) -> list[dict[str, Any]]:
    """``GET /tracks`` rows that match search/link songs already downloaded.

    ``allowed_keys`` keeps only a non-admin's own matches, so the search
    page doesn't offer someone else's file as "already downloaded".
    """

    wanted: list[str] = []
    seen_keys: set[str] = set()
    for raw in songs[:LOOKUP_SONG_MAX]:
        if not isinstance(raw, dict):
            continue
        artist = str(raw.get('artist') or '').strip()
        artists = raw.get('artists')
        if not artist and isinstance(artists, list) and artists:
            artist = str(artists[0] or '').strip()
        title = str(raw.get('title') or raw.get('name') or '').strip()
        key = song_key(artist, title)
        if key == '|' or key in seen_keys:
            continue
        seen_keys.add(key)
        wanted.append(key)
    if not wanted:
        return []
    pending = set(wanted)
    found: list[dict[str, Any]] = []
    found_keys: set[str] = set()
    for entry in listing_for_request(ctx, allowed_keys=allowed_keys):
        key = song_key(
            str(entry.get('artist') or ''),
            str(entry.get('title') or ''),
        )
        if key not in pending or key in found_keys:
            continue
        found_keys.add(key)
        found.append(entry)
        if len(found_keys) == len(pending):
            break
    return found


def library_album_index(
    ctx: LibraryContext,
    *,
    allowed_keys: Optional[Collection[str]] = None,
    hidden: Optional[HiddenRules] = None,
) -> list[dict[str, Any]]:
    """Albums for the Library grid: counts and a cover file, not every track.

    ``hidden`` (an admin's view, see :mod:`downtify.library.visibility`)
    marks albums hidden from other users with ``hidden_by`` (``album`` or
    ``artist``); they stay in the list.
    """

    grouped = _group_albums(
        listing_for_request(ctx, allowed_keys=allowed_keys)
    )
    rows: list[dict[str, Any]] = []
    for bucket in grouped.values():
        tracks = bucket['tracks']
        cover_file = ''
        duration = 0.0
        size = 0
        for track in tracks:
            duration += float(track.get('duration') or 0)
            size += int(track.get('size') or 0)
            if not cover_file and track.get('has_cover'):
                cover_file = str(track.get('file') or '')
        row = {
            'title': bucket['title'],
            'artist': bucket['artist'],
            'year': bucket['year'],
            'added': int(bucket['added'] or 0),
            'duration': duration,
            'size': size,
            'track_count': len(tracks),
            'cover_file': cover_file,
        }
        if hidden:
            reason = hidden.album_reason(bucket['artist'], bucket['title'])
            if reason:
                row['hidden_by'] = reason
        rows.append(row)
    rows.sort(
        key=lambda row: (-int(row['added']), str(row['title']).casefold())
    )
    return rows


def library_artist_index(
    ctx: LibraryContext,
    liked_paths: Optional[set[str]] = None,
    *,
    allowed_keys: Optional[Collection[str]] = None,
    hidden: Optional[HiddenRules] = None,
) -> list[dict[str, Any]]:
    """Artists for the Library grid and Discover, without every track row.

    ``hidden`` (an admin's view) marks artists hidden from other users
    with ``hidden_by: 'artist'``; they stay in the list.
    """

    liked = liked_paths or set()
    artists: dict[str, dict[str, Any]] = {}
    entries = listing_for_request(ctx, allowed_keys=allowed_keys)
    with_pages = artists_with_pages(entries)
    for entry in entries:
        stored = str(entry.get('file') or '').replace('\\', '/')
        album = str(entry.get('album') or '').strip()
        owner = album_owner_of(entry).casefold()
        # Every credited artist with a page gets the track (a guest too);
        # an album only counts for its own album artist.
        for name in credited_artists_of(entry):
            key = name.casefold()
            if key not in with_pages:
                continue
            bucket = artists.get(key)
            if bucket is None:
                bucket = {
                    'name': name,
                    'added': 0,
                    'duration': 0.0,
                    'track_count': 0,
                    'liked_count': 0,
                    'album_count': 0,
                    'cover_file': '',
                    '_albums': set(),
                }
                artists[key] = bucket
            bucket['track_count'] += 1
            bucket['duration'] += float(entry.get('duration') or 0)
            bucket['added'] = max(
                int(bucket['added'] or 0), int(entry.get('added') or 0)
            )
            if stored in liked:
                bucket['liked_count'] += 1
            if not bucket['cover_file'] and entry.get('has_cover'):
                bucket['cover_file'] = stored
            if album and key == owner:
                bucket['_albums'].add(album.casefold())
    rows: list[dict[str, Any]] = []
    for bucket in artists.values():
        album_keys = bucket.pop('_albums')
        bucket['album_count'] = len(album_keys)
        if hidden and hidden.artist_hidden(bucket['name']):
            bucket['hidden_by'] = 'artist'
        rows.append(bucket)
    rows.sort(key=lambda row: str(row['name']).casefold())
    return rows


def library_home_summary(
    ctx: LibraryContext,
    *,
    recent_albums: int = 12,
    allowed_keys: Optional[Collection[str]] = None,
    music_videos: Optional[
        Callable[[Optional[set[str]]], dict[str, int]]
    ] = None,
) -> dict[str, Any]:
    """Counts and a short recent-album shelf for the Home page.

    *music_videos* counts the saved music videos of the songs it is
    given (``None``: every song) as ``{files, songs, bytes}``."""

    entries = listing_for_request(ctx, allowed_keys=allowed_keys)
    albums = _group_albums(entries)
    artists = artists_with_pages(entries)
    total_size = 0
    for entry in entries:
        total_size += int(entry.get('size') or 0)
    recent = sorted(albums.values(), key=lambda row: -int(row['added']))[
        :recent_albums
    ]
    videos: dict[str, int] = {}
    if music_videos is not None:
        # Only the videos of the songs this request may see.
        videos = music_videos(
            None
            if allowed_keys is None
            else {str(entry.get('file') or '') for entry in entries}
        )
    return {
        'track_count': len(entries),
        'album_count': len(albums),
        'artist_count': len(artists),
        'size': total_size,
        'music_video_count': int(videos.get('files', 0)),
        'music_video_songs': int(videos.get('songs', 0)),
        'music_video_bytes': int(videos.get('bytes', 0)),
        'recent_albums': recent,
    }
