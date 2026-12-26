"""Build and write Jellyfin-compatible ``.m3u`` playlist files.

The Spotify embed flow gives us the playlist name and an ordered list of
tracks; the downloader gives us the final on-disk filename of every
track that succeeds. Combining the two produces an ``EXTM3U`` file that
Jellyfin (and any other media server that consumes M3U) can pick up so
the playlist appears as a single unit instead of a pile of loose tracks.
"""

from __future__ import annotations

import contextlib
import os
import re
import uuid
from pathlib import Path
from typing import Iterable, Optional, Sequence

from loguru import logger

from downtify.library.paths import (
    EXTERNAL_LIBRARY_PREFIX,
    SLSKD_LIBRARY_PREFIX,
    ResolvedLibraryRoots,
    locate_library_file,
)
from downtify.library.paths_cache import forget_cached_playlists

# Only characters that are genuinely illegal in FAT/NTFS/ext filenames are
# dropped. Everything else — including accented and non-Latin letters such
# as "ö" (Sólrún) or "é" (Renata Béranger) — is preserved so folder names
# match the original artist/album/playlist titles.
_PLAYLIST_NAME_INVALID = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
#: Marks an M3U the user built in the Library, so it can be edited
#: without touching downloaded Spotify/YouTube playlists.
MANUAL_M3U_MARKER = '#EXTDOWNTIFY:manual'


def read_m3u_text(m3u_path: Path) -> Optional[str]:
    """Read a playlist without modifying it, or warn and return ``None``.

    Prefer strict UTF-8 (with an optional BOM). Legacy ``.m3u`` files
    fall back to strict Windows-1252, matching the external-playlist
    importer; ``.m3u8`` files must be UTF-8. Windows-1252 also covers
    printable Latin-1 text, but undefined bytes are rejected rather
    than dropped or replaced. NULs indicate unsupported text (such as
    UTF-16) or binary data and must not reach path resolution.
    """

    try:
        data = m3u_path.read_bytes()
        try:
            text = data.decode('utf-8-sig')
        except UnicodeDecodeError:
            if m3u_path.suffix.lower() != '.m3u':
                raise
            text = data.decode('cp1252')
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning(
            'Skipping unreadable playlist {}: {}. Check file permissions '
            'or save a copy as UTF-8.',
            m3u_path,
            exc,
        )
        return None
    if '\x00' in text:
        logger.warning(
            'Skipping unreadable playlist {}: NUL characters in text. '
            'Save a copy as UTF-8.',
            m3u_path,
        )
        return None
    return text


def is_manual_m3u(m3u_path: Path) -> bool:
    """True when *m3u_path* was written as a Library-created playlist."""

    text = read_m3u_text(m3u_path)
    if text is None:
        return False
    head = text[:2048]
    return any(
        line.strip() == MANUAL_M3U_MARKER for line in head.splitlines()[:12]
    )


def iter_m3u_files(download_dir: Path) -> list[Path]:
    """Every ``.m3u`` / ``.m3u8`` under *download_dir*, sorted by path."""

    base = Path(download_dir)
    found: list[Path] = []
    try:
        if not base.is_dir():
            return []
    except OSError:
        return []
    for dirpath, _dirnames, filenames in os.walk(base, followlinks=False):
        current = Path(dirpath)
        for name in filenames:
            if name.lower().endswith(('.m3u', '.m3u8')):
                found.append(current / name)
    found.sort()
    return found


def find_m3u_for_name(
    download_dir: Path, playlist_name: str
) -> Optional[Path]:
    """The M3U whose stem matches *playlist_name* (case-insensitive)."""

    want = str(playlist_name or '').strip().casefold()
    if not want:
        return None
    for path in iter_m3u_files(download_dir):
        if path.stem.casefold() == want:
            return path
    return None


def sanitize_playlist_name(name: str) -> str:
    """Strip filesystem-unsafe characters from a playlist name.

    Removes only characters that are illegal in filenames on common
    filesystems while keeping Unicode letters, digits and punctuation
    intact. Collapses runs of whitespace and trims leading/trailing dots
    and spaces. Returns ``'playlist'`` if nothing is left after
    sanitising so we never produce an empty filename.
    """

    if not name:
        return 'playlist'
    cleaned = _PLAYLIST_NAME_INVALID.sub('', name)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip().strip('.').strip()
    return cleaned or 'playlist'


def build_m3u_content(
    entries: Iterable[dict],
    *,
    download_dir: Path,
    m3u_dir: Optional[Path] = None,
    slskd_dir: Optional[Path] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> tuple[str, int]:
    """Render the body of a ``.m3u`` file.

    Each entry is a dict with at least ``filename`` and optionally
    ``title``, ``artist`` and ``duration``. Entries whose file does not
    exist on disk are skipped (and logged).

    Track paths are written **relative to the M3U file's directory** so
    the same file works whether it's read from inside the Downtify
    container (``/downloads/...``) or from another consumer that mounts
    the same library at a different root (Jellyfin under
    ``/nas/music/...``, etc). ``m3u_dir`` defaults to
    ``download_dir/Playlists`` to match :func:`write_m3u`.

    Returns ``(content, kept_count)`` so the caller can both write the
    file and report how many tracks ended up in it.
    """

    if m3u_dir is None:
        m3u_dir = download_dir / 'Playlists'
    lines: list[str] = ['#EXTM3U']
    kept = 0
    for entry in entries:
        filename = (entry or {}).get('filename')
        if not filename:
            continue
        # Also finds ``slskd/...`` files left in place under the slskd
        # folder, outside download_dir.
        path = locate_library_file(
            filename, download_dir, slskd_dir, extra_dirs
        )
        if path is None:
            logger.warning('Skipping missing track in M3U: {}', filename)
            continue
        title = re.sub(r'[\r\n]+', ' ', str(entry.get('title') or '')).strip()
        artist = re.sub(
            r'[\r\n]+', ' ', str(entry.get('artist') or '')
        ).strip()
        duration = entry.get('duration')
        try:
            duration_int = int(duration) if duration is not None else -1
        except (TypeError, ValueError):
            duration_int = -1
        if title or artist:
            label = ' - '.join(p for p in (artist, title) if p)
            lines.append(f'#EXTINF:{duration_int},{label}')
        lines.append(os.path.relpath(path, start=m3u_dir))
        kept += 1
    # Standard M3U uses LF line endings.
    return '\n'.join(lines) + '\n', kept


def files_not_in_m3u(
    m3u_path: Path,
    filenames: Iterable[str],
    download_dir: Path,
    slskd_dir: Optional[Path] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> list[str]:
    """Those of *filenames* (library paths) that exist but aren't listed
    in *m3u_path*.

    Compares the very lines :func:`build_m3u_content` writes, so a file it
    just wrote never lacks anything. A file in the downloads folder that
    is listed isn't looked for on disk.
    """

    text = read_m3u_text(m3u_path)
    if text is None:
        return []
    listed = set(text.split('\n'))
    m3u_dir = m3u_path.parent
    absent: list[str] = []
    for filename in filenames:
        if os.path.relpath(Path(download_dir) / filename, m3u_dir) in listed:
            continue
        path = locate_library_file(
            filename, download_dir, slskd_dir, extra_dirs
        )
        if path is None or os.path.relpath(path, start=m3u_dir) in listed:
            continue
        absent.append(filename)
    return absent


def read_m3u_tracks(
    m3u_path: Path,
    download_dir: Path,
    slskd_dir: Optional[Path] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
    *,
    keep_missing: bool = False,
) -> list[str]:
    """Return the tracks listed in *m3u_path*, as paths relative to
    *download_dir* (the same shape ``/list`` returns), in file order.

    Inverts the relative-path scheme :func:`build_m3u_content` writes:
    each non-comment line is relative to the M3U's own directory, not to
    *download_dir* (absolute lines are accepted too). Tracks under
    *slskd_dir* — slskd downloads left in place — come back with the
    virtual ``slskd/`` prefix. Lines that don't resolve to an existing
    file under either root are skipped — self-healing when a track was
    deleted or a line is otherwise stale, and a hard guard against a
    malicious or malformed M3U escaping the library via ``../``.
    """

    resolve = _line_resolver(m3u_path, download_dir, slskd_dir, extra_dirs)
    text = read_m3u_text(m3u_path)
    if text is None:
        return []
    lines = text.splitlines()

    tracks: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        found = resolve(line)
        if found is None:
            continue
        stored, resolved = found
        if resolved.is_file() or keep_missing:
            tracks.append(stored)
    return tracks


def _line_resolver(
    m3u_path: Path,
    download_dir: Path,
    slskd_dir: Optional[Path],
    extra_dirs: Optional[Sequence[Path]],
):
    """``line -> (stored path, resolved path)`` for an M3U's track lines,
    ``None`` for a line outside the library (see :func:`read_m3u_tracks`)."""

    download_dir = Path(download_dir).resolve()
    slskd_root = Path(slskd_dir).resolve() if slskd_dir else None
    m3u_dir = m3u_path.resolve().parent
    extras = ResolvedLibraryRoots.from_dirs(
        download_dir, slskd_dir, extra_dirs
    ).extras

    def resolve(line: str) -> Optional[tuple[str, Path]]:
        try:
            resolved = (m3u_dir / line).resolve()
        except OSError:
            return None
        stored = _stored_library_path(
            resolved, download_dir, slskd_root, extras
        )
        return (stored, resolved) if stored else None

    return resolve


def extinf_label(extinf: str) -> str:
    """``Artist - Title`` from an ``#EXTINF:<seconds>,<label>`` line."""

    text = str(extinf or '').strip()
    if not text.startswith('#EXTINF'):
        return ''
    _duration, _sep, label = text.partition(',')
    return label.strip()


def read_m3u_entries(
    m3u_path: Path,
    download_dir: Path,
    slskd_dir: Optional[Path] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> list[tuple[str, str]]:
    """``(stored path, #EXTINF line or '')`` for every track of
    *m3u_path* that is in the library, present or not, in file order."""

    resolve = _line_resolver(m3u_path, download_dir, slskd_dir, extra_dirs)
    text = read_m3u_text(m3u_path)
    if text is None:
        return []
    lines = text.splitlines()
    entries: list[tuple[str, str]] = []
    extinf = ''
    for raw in lines:
        line = raw.strip()
        if line.startswith('#EXTINF'):
            extinf = line
            continue
        if not line or line.startswith('#'):
            continue
        found = resolve(line)
        if found is not None:
            entries.append((found[0], extinf))
        extinf = ''
    return entries


def remove_m3u_tracks(
    m3u_path: Path,
    stored_paths: Iterable[str],
    download_dir: Path,
    slskd_dir: Optional[Path] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> int:
    """Take the tracks at *stored_paths* (library paths, as
    :func:`read_m3u_tracks` returns them) out of *m3u_path*, with their
    ``#EXTINF`` lines. Every other line - markers, comments, the other
    tracks - is kept as written. How many lines went."""

    drop = {
        str(item or '').strip().replace('\\', '/')
        for item in stored_paths
        if str(item or '').strip()
    }
    if not drop:
        return 0
    resolve = _line_resolver(m3u_path, download_dir, slskd_dir, extra_dirs)
    text = read_m3u_text(m3u_path)
    if text is None:
        return 0
    lines = text.splitlines()
    kept: list[str] = []
    pending: list[str] = []
    removed = 0
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith('#'):
            pending.append(raw)
            continue
        found = resolve(line)
        if found is not None and found[0] in drop:
            kept.extend(
                p for p in pending if not p.strip().startswith('#EXTINF')
            )
            removed += 1
        else:
            kept.extend(pending)
            kept.append(raw)
        pending = []
    kept.extend(pending)
    if removed:
        write_playlist_text(m3u_path, '\n'.join(kept) + '\n')
        forget_cached_playlists()
    return removed


def insert_m3u_track(
    m3u_path: Path,
    stored_path: str,
    position: int,
    extinf: str,
    download_dir: Path,
    slskd_dir: Optional[Path] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> bool:
    """Put the library file *stored_path* back into *m3u_path* as its
    *position*-th track (at the end when the list is shorter), with its
    ``#EXTINF`` line. ``False`` when the file isn't in the library."""

    full = locate_library_file(
        stored_path, download_dir, slskd_dir, extra_dirs
    )
    if full is None:
        return False
    text = read_m3u_text(m3u_path)
    if text is None:
        return False
    lines = text.splitlines()
    block = [extinf] if str(extinf or '').startswith('#EXTINF') else []
    block.append(os.path.relpath(full, start=m3u_path.parent))
    at = len(lines)
    seen = 0
    start: Optional[int] = None
    for index, raw in enumerate(lines):
        line = raw.strip()
        if line.startswith('#EXTINF'):
            start = index if start is None else start
            continue
        if not line or line.startswith('#'):
            continue
        if seen == position:
            at = index if start is None else start
            break
        seen += 1
        start = None
    lines[at:at] = block
    write_playlist_text(m3u_path, '\n'.join(lines) + '\n')
    forget_cached_playlists()
    return True


def _stored_library_path(
    resolved: Path,
    download_dir: Path,
    slskd_root: Optional[Path],
    extras: Sequence[tuple[Path, str]],
) -> str:
    if resolved.is_relative_to(download_dir):
        return resolved.relative_to(download_dir).as_posix()
    if slskd_root is not None and resolved.is_relative_to(slskd_root):
        rel = resolved.relative_to(slskd_root).as_posix()
        return f'{SLSKD_LIBRARY_PREFIX}{rel}'
    return _extra_stored_path(resolved, extras)


def _extra_stored_path(
    resolved: Path, extras: Sequence[tuple[Path, str]]
) -> str:
    for extra_root, folder_id in extras:
        try:
            rel = resolved.relative_to(extra_root).as_posix()
        except ValueError:
            continue
        return f'{EXTERNAL_LIBRARY_PREFIX}{folder_id}/{rel}'
    return ''


def m3u_path_for(
    download_dir: Path,
    playlist_name: str,
    *,
    playlist_subdir: Optional[str] = None,
) -> Path:
    """Where :func:`write_m3u` would put this playlist's M3U.

    Resolving the path without writing anything lets the playlist's
    cover art be saved beside it before the first track is downloaded —
    see ``downtify.monitor.core.download_playlist_cover``.
    """

    if playlist_subdir:
        target_dir = Path(download_dir) / playlist_subdir
    else:
        target_dir = Path(download_dir) / 'Playlists'
    return target_dir / f'{sanitize_playlist_name(playlist_name)}.m3u'


def write_playlist_text(target: Path, content: str) -> None:
    """Write *content* to *target* through a temporary file in the same
    folder and a rename, so a reader - a media server scanning the
    folder, the Library, a batch's next rewrite - never sees an empty or
    half-written playlist. An existing file keeps its permissions; a new
    one gets the umask's, like a plain write.

    UTF-8 without a BOM, LF line endings (*content* is built with
    ``'\\n'`` already)."""

    temporary = target.with_name(f'.{target.name}.{uuid.uuid4().hex}.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(content)
        with contextlib.suppress(FileNotFoundError):
            os.chmod(temporary, target.stat().st_mode & 0o777)
        os.replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_m3u(
    download_dir: Path,
    playlist_name: str,
    entries: Iterable[dict],
    *,
    playlist_subdir: Optional[str] = None,
    slskd_dir: Optional[Path] = None,
    extra_dirs: Optional[Sequence[Path]] = None,
    manual: bool = False,
    allow_empty: bool = False,
) -> tuple[Optional[Path], int]:
    """Write an M3U for ``playlist_name``.

    When ``playlist_subdir`` is given the M3U is placed inside that
    per-playlist folder (``download_dir/<playlist_subdir>/<safe>.m3u``)
    so the directory is fully self-contained — handy for browsing on a
    NAS or playing folders directly on Sonos. Otherwise the legacy
    ``download_dir/Playlists/<safe>.m3u`` location is used.

    Returns ``(path, kept)``. ``path`` is ``None`` and ``kept`` is ``0``
    when no track survived the existence check; nothing is written in
    that case.
    """

    target = m3u_path_for(
        download_dir, playlist_name, playlist_subdir=playlist_subdir
    )
    target_dir = target.parent
    target_dir.mkdir(parents=True, exist_ok=True)

    content, kept = build_m3u_content(
        list(entries),
        download_dir=Path(download_dir),
        m3u_dir=target_dir,
        slskd_dir=slskd_dir,
        extra_dirs=extra_dirs,
    )
    if manual:
        lines = content.splitlines()
        if lines[:1] == ['#EXTM3U'] and MANUAL_M3U_MARKER not in lines[:4]:
            lines.insert(1, MANUAL_M3U_MARKER)
            content = '\n'.join(lines) + '\n'
    if kept == 0 and not allow_empty:
        logger.warning(
            'Refusing to write empty M3U for playlist {!r}', playlist_name
        )
        return None, 0

    write_playlist_text(target, content)
    forget_cached_playlists()
    logger.info('Wrote M3U: {} with {} tracks', target, kept)
    return target, kept
