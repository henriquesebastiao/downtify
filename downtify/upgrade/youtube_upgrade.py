"""Finding the library files that came from YouTube.

YouTube audio is about 128-160 kbps whatever the file says (an MP3 "320"
made from it is still that quality). Two ways to find such files:

* by recorded source: the file was downloaded from ``youtube-music`` or
  ``youtube`` (:func:`find_by_source`);
* by looking at the audio: lossy files with no recorded source at all are
  analysed (:func:`untracked_lossy`, :func:`analyse_untracked`).

A file with any other recorded source (slskd, SoundCloud, deemix, a
folder...) is never found and never analysed, nor is lossless audio. A
file this feature already upgraded is recorded as ``slskd``, so it is not
found again.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Optional

from downtify.downloads.file_providers import guess_provider
from downtify.library.catalog import entry_content_key
from downtify.upgrade import true_quality
from downtify.upgrade.low_bitrate import LOSSLESS_CODECS, LOSSLESS_EXTENSIONS
from downtify.upgrade.youtube_store import YoutubeUpgradeStore

#: Providers whose files are YouTube audio.
YOUTUBE_SOURCES = ('youtube-music', 'youtube')
#: What such a file really is worth (kbps).
YOUTUBE_REAL_KBPS = 128


def _source_of(file: str, providers: dict[str, str]) -> str:
    """The recorded provider, else what the path gives away, else ``''``."""

    normal = str(file or '').strip().replace('\\', '/')
    return (
        providers.get(file)
        or providers.get(normal)
        or guess_provider(normal)
        or ''
    )


def _is_lossless(entry: dict[str, Any]) -> bool:
    codec = str(entry.get('codec') or '').lower()
    extension = Path(str(entry.get('file') or '')).suffix.lower().lstrip('.')
    return codec in LOSSLESS_CODECS or extension in LOSSLESS_EXTENSIONS


def find_by_source(
    entries: dict[str, dict[str, Any]], providers: dict[str, str]
) -> list[dict[str, Any]]:
    """The lossy library files recorded as coming from YouTube:
    ``{file, content_key, source, real_kbps}``. *providers* is
    ``{file: provider}``."""

    rows = []
    for file, entry in entries.items():
        source = _source_of(file, providers)
        if source not in YOUTUBE_SOURCES or _is_lossless(entry):
            continue
        rows.append({
            'file': file,
            'content_key': entry_content_key(entry),
            'source': source,
            'real_kbps': YOUTUBE_REAL_KBPS,
        })
    return rows


def untracked_lossy(
    entries: dict[str, dict[str, Any]],
    providers: dict[str, str],
    analysed: set[str],
) -> list[dict[str, Any]]:
    """The lossy files nobody knows the source of and that were not
    analysed yet (*analysed* is a set of content keys):
    ``{file, content_key}``."""

    rows = []
    for file, entry in entries.items():
        if _source_of(file, providers) or _is_lossless(entry):
            continue
        key = entry_content_key(entry)
        if key and key in analysed:
            continue
        rows.append({'file': file, 'content_key': key})
    return rows


def analyse_untracked(
    rows: list[dict[str, Any]],
    store: YoutubeUpgradeStore,
    *,
    resolve: Callable[[str], Optional[Path]],
    stop: Callable[[], bool],
    analyse: Callable[..., true_quality.Verdict] = true_quality.analyse,
) -> int:
    """Look at each file's audio (about 5 s each). A low one is stored as
    ``waiting`` from source ``analysed``; a full or unsure one as ``fine``
    (so it is not analysed again). Files that can't be found on disk are
    skipped. Stops when *stop* says so; returns how many were analysed."""

    done = 0
    for row in rows:
        if stop():
            break
        path = resolve(row['file'])
        if path is None:
            continue
        verdict = analyse(path)
        found: dict[str, Any] = {
            'file': row['file'],
            'content_key': row.get('content_key') or '',
            'source': 'analysed',
            'real_kbps': verdict.est_kbps or None,
        }
        if verdict.kind == 'low':
            found.update(status='waiting', detail=verdict.detail)
        else:
            found.update(
                status='fine',
                reason=verdict.kind,
                detail=verdict.detail,
            )
        store.upsert_found([found])
        done += 1
    return done
