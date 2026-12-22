"""Scan an existing library for tracks worth improving, then improve them.

A library built up over releases carries whatever each Downtify version
could do at the time: covers at the smallest size a source offered, no
lyrics, tags missing an album or a year. Re-downloading everything to fix
that wastes the files that are already fine, so this module looks at what
is on disk and repairs only what is actually behind.

Three categories are handled, all of them writes to tags:

``artwork``
    Replace a cover smaller than the target with the largest one Spotify,
    iTunes or YouTube Music has for the track.
``lyrics``
    Fill in lyrics for tracks that have none, through the ordered
    provider list (see :mod:`downtify.tagging.lyrics`). With the
    ``lyrics_synced_only`` setting, a track counts as having lyrics only
    when they are time-synced, and only synced lyrics are written.
``metadata``
    Re-read the track from Spotify and write back album, album artist,
    release date and track number.

Opt-in categories, each a run of its own: ``isrc`` and ``acoustid``
(the recording's ISRC, from Deezer or by the file's sound) and
``replaygain`` (a ReplayGain track gain for players that level songs
from tags, measured with FFmpeg). Music videos for songs that have none
come in two such runs: ``music_video_lookup`` looks each one up and
lists it (nothing is downloaded), ``music_video`` saves the ones picked
from that list.

Audio replacement is a separate, explicitly selected Deemix mode. It
prepares verified recordings, publishes playlist/catalog references,
then optionally removes only unchanged originals with durable receipts.
The default artwork/lyrics/metadata workflow is unchanged.

Every write goes to a copy beside the original, which is verified and
only then moved into place, so an interrupted or failed upgrade leaves
the existing file untouched.
"""

from __future__ import annotations

import errno
import os
import re
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Optional

from loguru import logger
from mutagen import File as MutagenFile

from downtify.downloads import disk_guard, music_video, music_video_files
from downtify.downloads.downloader import embed_lyrics, embed_metadata
from downtify.downloads.queue import queue_pause
from downtify.library import album_covers
from downtify.library.cache_keys import file_content_key
from downtify.library.catalog import (
    UPGRADE_STAGING_MARKER,
    LibraryContext,
    list_library_entries,
    resolve_library_video,
)
from downtify.library.paths import library_stored_path, locate_library_file
from downtify.metadata import acoustid as acoustid_mod
from downtify.metadata import isrc as isrc_mod
from downtify.metadata import spotify
from downtify.sources import providers
from downtify.sources.ytdlp import health as ytdlp_health
from downtify.tagging import cover_sources
from downtify.tagging import loudness as loudness_mod
from downtify.tagging import lyrics as lyrics_mod
from downtify.tagging import replaygain as replaygain_mod
from downtify.tagging.lyrics import read_track_lyrics
from downtify.upgrade.store import (
    JOB_DONE,
    JOB_FAILED,
    JOB_SKIPPED,
    STATE_CANCELLED,
    STATE_DONE,
    STATE_PAUSED,
    STATE_READY,
    STATE_RUNNING,
    STATE_SCANNING,
    LibraryUpgradeDB,
    check_is_fresh,
    lyrics_outcome,
)

#: The name an upgrade writes its working copy under. The extension is
#: kept because the tag writers dispatch on it, and
#: ``UPGRADE_STAGING_MARKER`` keeps the library listing from picking the
#: copy up as a track while it exists.
STAGING_TEMPLATE = '{stem}' + UPGRADE_STAGING_MARKER + '{suffix}'

CATEGORY_ARTWORK = 'artwork'
CATEGORY_LYRICS = 'lyrics'
CATEGORY_METADATA = 'metadata'
#: Add the recording's ISRC to files without one (:mod:`downtify.metadata.isrc`).
#: Opt-in, like ``audio``: a normal scan never looks for it; a scan
#: asked for ``isrc`` looks for nothing else.
CATEGORY_ISRC = 'isrc'
#: Sent with ``isrc``: look the ISRCs up and list them, write nothing.
#: A category, so a paused or restarted run stays look-up only.
ISRC_LOOKUP_ONLY = 'isrc_lookup'
_ISRC_MODE = frozenset({CATEGORY_ISRC, ISRC_LOOKUP_ONLY})
#: Identify files without an ISRC by their sound (:mod:`downtify.metadata.acoustid`)
#: and add the ISRC of the ones confirmed beyond doubt. Opt-in like
#: ``isrc``, and only once AcoustID is turned on in the settings.
CATEGORY_ACOUSTID = 'acoustid'
#: Sent with ``acoustid``: list what each file sounds like, write nothing.
ACOUSTID_LOOKUP_ONLY = 'acoustid_lookup'
#: The look-up-only markers: no job's category, they ride along a run.
_LOOKUP_ONLY = (ISRC_LOOKUP_ONLY, ACOUSTID_LOOKUP_ONLY)
#: Add a ReplayGain track gain to files without one
#: (:mod:`downtify.tagging.replaygain`). Opt-in and a run of its own like
#: ``isrc``: every file it queues is measured with FFmpeg, which reads
#: the whole file.
CATEGORY_REPLAYGAIN = 'replaygain'
#: Music videos for songs that have none, in two runs of their own
#: (:mod:`downtify.downloads.music_video`). The first looks each song's
#: video up on YouTube Music and remembers what it found
#: (``MusicVideos.remember_find``): nothing is downloaded...
CATEGORY_VIDEO_LOOKUP = 'music_video_lookup'
#: ...the second saves the found videos, all of them or the songs picked
#: by hand (the scan's ``files``), without searching again.
CATEGORY_VIDEO = 'music_video'
_VIDEO_CATEGORIES = (CATEGORY_VIDEO_LOOKUP, CATEGORY_VIDEO)
#: Both steps share one memory: "this song was looked at for a video".
CHECK_VIDEO = 'music_video'
#: Check the videos songs have saved by their YouTube titles: a
#: playthrough or an "official audio" saved before these were told
#: apart is listed for an admin to remove, replace or keep
#: (``MusicVideos.flagged``); a live video is named one. A run of its
#: own, remembered apart: nothing is downloaded or searched.
CATEGORY_VIDEO_CHECK = 'music_video_check'
CHECK_VIDEO_TITLE = 'music_video_title'
#: Looked up for its official video beside the live one it has
#: (``music_video_add_official``): a lookup made while it had none says
#: nothing about that.
CHECK_VIDEO_OFFICIAL = 'music_video_official'
#: Write the files media servers read next to every saved video - its
#: .nfo, poster and MP4 tags (services/downloads.write_media_files) - for
#: the videos saved before *Files for media servers* was turned on, or
#: all of them again. A run of its own: YouTube is only asked what a
#: video is when nothing has said so yet.
CATEGORY_VIDEO_FILES = 'music_video_files'
#: More live videos for a song that has its video, by an artist music
#: videos are limited to (``music_video_more_live``): one search for the
#: song filmed on stage, and the new live videos it finds are saved
#: beside its videos at once. A run of its own, remembered apart.
CATEGORY_VIDEO_LIVE = 'music_video_live'
CHECK_VIDEO_LIVE = CATEGORY_VIDEO_LIVE
#: Songs one scan for more live videos takes: the next run takes the next
#: ones, so a night asks YouTube a few hundred questions, not thousands.
LIVE_BATCH = 100
#: The two runs about the videos songs have saved already.
_SAVED_VIDEO_RUNS = (CATEGORY_VIDEO_CHECK, CATEGORY_VIDEO_FILES)
#: Video lookups or downloads failing in a row that pause the run: an
#: outage or a broken yt-dlp, not that many odd songs, and every further
#: try is one more request YouTube may hold against the account.
VIDEO_MAX_STRIKES = 3

#: Seconds a music video lookup waits after each search. A library has
#: thousands of songs, and YouTube Music is asked from the address (and
#: with the cookies) every download depends on: a steady one a second is
#: a small price for not being taken for a bot.
VIDEO_LOOKUP_GAP = 1.0

#: Every category a scan reports on, in the order the UI shows them.
CATEGORIES = (CATEGORY_ARTWORK, CATEGORY_LYRICS, CATEGORY_METADATA)
#: The lyrics check made with Time-synced lyrics only on, kept apart:
#: a track found to have lyrics before may have only plain ones.
CHECK_LYRICS_SYNCED = 'lyrics_synced'


def check_key(category: str, synced_only: bool = False) -> str:
    """Name a category's check is remembered under."""

    if synced_only and category == CATEGORY_LYRICS:
        return CHECK_LYRICS_SYNCED
    if category in _VIDEO_CATEGORIES:
        return CHECK_VIDEO
    if category == CATEGORY_VIDEO_CHECK:
        return CHECK_VIDEO_TITLE
    return category


SUPPORTED_CATEGORIES = (
    *CATEGORIES,
    CATEGORY_ISRC,
    ISRC_LOOKUP_ONLY,
    CATEGORY_ACOUSTID,
    ACOUSTID_LOOKUP_ONLY,
    CATEGORY_REPLAYGAIN,
    CATEGORY_VIDEO_LOOKUP,
    CATEGORY_VIDEO,
    CATEGORY_VIDEO_CHECK,
    CATEGORY_VIDEO_FILES,
    CATEGORY_VIDEO_LIVE,
    'audio',
)

#: How far a rewritten file's duration may drift from the original
#: before it is rejected. Tag writes don't touch audio, so this only
#: catches a truncated or corrupted copy.
_DURATION_TOLERANCE_SECONDS = 2.0

DEFAULT_ARTWORK_MIN_PX = 1200
DEFAULT_RECHECK_DAYS = 30

#: Upper bound on how often progress is pushed to connected clients: a
#: run is tens of thousands of tracks long and every message costs a
#: count query plus a broadcast.
_PUBLISH_INTERVAL_SECONDS = 1.0

_READ_ONLY_DETAIL = 'Read-only filesystem; original file left unchanged'


@dataclass(frozen=True)
class UpgradeOptions:
    """What an upgrade run should do, and how picky it should be."""

    categories: tuple[str, ...] = CATEGORIES
    artwork_min_px: int = DEFAULT_ARTWORK_MIN_PX
    artwork_source: str = cover_sources.PREFERENCE_HIGHEST
    recheck_days: int = DEFAULT_RECHECK_DAYS
    replace_audio_deemix: bool = False
    delete_replaced_audio: bool = False
    files: tuple[str, ...] = ()
    deemix_recordings: dict[str, str] = field(default_factory=dict)
    #: Start upgrading the chosen categories as soon as the scan ends.
    start_after_scan: bool = False

    def as_dict(self) -> dict[str, Any]:
        result = {
            'categories': list(self.categories),
            'artwork_min_px': self.artwork_min_px,
            'artwork_source': self.artwork_source,
            'recheck_days': self.recheck_days,
        }
        if self.replace_audio_deemix:
            result['replace_audio_deemix'] = True
            result['delete_replaced_audio'] = self.delete_replaced_audio
            if self.deemix_recordings:
                result['deemix_recordings'] = dict(self.deemix_recordings)
        if self.files:
            result['files'] = list(self.files)
        if self.start_after_scan:
            result['start_after_scan'] = True
        return result


def normalize_categories(raw: Any) -> tuple[str, ...]:
    """Keep the known categories from *raw*, in the canonical order."""

    if not isinstance(raw, (list, tuple)):
        return CATEGORIES
    wanted = {str(item) for item in raw}
    if CATEGORY_ACOUSTID in wanted or ACOUSTID_LOOKUP_ONLY in wanted:
        # Like ISRCs, a run of its own.
        return (
            (CATEGORY_ACOUSTID, ACOUSTID_LOOKUP_ONLY)
            if (ACOUSTID_LOOKUP_ONLY in wanted)
            else (CATEGORY_ACOUSTID,)
        )
    if CATEGORY_ISRC in wanted or ISRC_LOOKUP_ONLY in wanted:
        # ISRCs are a run of their own: nothing else is looked at.
        return (
            (CATEGORY_ISRC, ISRC_LOOKUP_ONLY)
            if (ISRC_LOOKUP_ONLY in wanted)
            else (CATEGORY_ISRC,)
        )
    if CATEGORY_REPLAYGAIN in wanted:
        # Measuring is slow: a run of its own too.
        return (CATEGORY_REPLAYGAIN,)
    if CATEGORY_VIDEO_CHECK in wanted:
        # Changes nothing: before the steps that list or download.
        return (CATEGORY_VIDEO_CHECK,)
    if CATEGORY_VIDEO_FILES in wanted:
        # Only writes next to what is saved: before looking up more.
        return (CATEGORY_VIDEO_FILES,)
    if CATEGORY_VIDEO_LIVE in wanted:
        return (CATEGORY_VIDEO_LIVE,)
    if CATEGORY_VIDEO_LOOKUP in wanted:
        # Before the step that downloads: asked for both, only look.
        return (CATEGORY_VIDEO_LOOKUP,)
    if CATEGORY_VIDEO in wanted:
        return (CATEGORY_VIDEO,)
    picked = tuple(name for name in SUPPORTED_CATEGORIES if name in wanted)
    return picked or CATEGORIES


def options_from(payload: dict[str, Any]) -> UpgradeOptions:
    """Build options from a request body, clamped to sane values."""

    def _int(key: str, default: int, low: int, high: int) -> int:
        try:
            value = int(payload.get(key, default))
        except (TypeError, ValueError):
            value = default
        return min(high, max(low, value))

    raw_recordings = payload.get('deemix_recordings')
    recordings = {}
    if isinstance(raw_recordings, dict):
        for stored, ident in list(raw_recordings.items())[:1000]:
            if (
                isinstance(stored, str)
                and not stored.startswith(('/', 'ext/', 'slskd/'))
                and '..' not in stored.replace('\\', '/').split('/')
                and re.fullmatch(r'[1-9][0-9]{0,19}', str(ident))
            ):
                recordings[stored] = str(ident)
    source = str(payload.get('artwork_source') or '')
    if source not in cover_sources.ARTWORK_SOURCES:
        source = cover_sources.PREFERENCE_HIGHEST
    return UpgradeOptions(
        categories=normalize_categories(payload.get('categories')),
        artwork_min_px=_int(
            'artwork_min_px', DEFAULT_ARTWORK_MIN_PX, 100, 3000
        ),
        artwork_source=source,
        recheck_days=_int('recheck_days', DEFAULT_RECHECK_DAYS, 0, 3650),
        replace_audio_deemix=payload.get('replace_audio_deemix') is True,
        delete_replaced_audio=payload.get('delete_replaced_audio') is True,
        deemix_recordings=recordings,
        files=tuple(str(f) for f in payload.get('files', [])[:1000])
        if isinstance(payload.get('files'), list)
        else (),
        start_after_scan=payload.get('start_after_scan') is True,
    )


# ── Detection ─────────────────────────────────────────────────────────
def _metadata_gaps(entry: dict[str, Any]) -> list[str]:
    """Tag fields a downloaded track should have but doesn't."""

    gaps: list[str] = []
    if not str(entry.get('album') or '').strip():
        gaps.append('album')
    if not str(entry.get('album_artist') or '').strip():
        gaps.append('album_artist')
    if not str(entry.get('year') or '').strip():
        gaps.append('year')
    if not int(entry.get('track_number') or 0):
        gaps.append('track_number')
    return gaps


def _summarize(
    jobs: list[dict[str, Any]],
    recently_checked: int = 0,
    plain_lyrics_only: int = 0,
) -> dict[str, Any]:
    """How many tracks (and bytes) each category accounts for."""

    counts = {name: 0 for name in CATEGORIES}
    sizes = {name: 0 for name in CATEGORIES}
    for extra in (
        'audio',
        CATEGORY_ISRC,
        CATEGORY_ACOUSTID,
        CATEGORY_REPLAYGAIN,
        CATEGORY_VIDEO_LOOKUP,
        CATEGORY_VIDEO,
        CATEGORY_VIDEO_CHECK,
        CATEGORY_VIDEO_FILES,
        CATEGORY_VIDEO_LIVE,
    ):
        if any(extra in job.get('categories', []) for job in jobs):
            counts[extra] = 0
            sizes[extra] = 0
    for job in jobs:
        for name in job.get('categories') or []:
            if name in counts:
                counts[name] += 1
                sizes[name] += int(job.get('size') or 0)
    return {
        'categories': counts,
        'category_bytes': sizes,
        'tracks': len(jobs),
        # Tracks the scan didn't even read, because every category had
        # been looked at recently enough.
        'recently_checked': int(recently_checked),
        # Of the tracks missing lyrics, those that only have plain
        # (unsynced) ones, with Time-synced lyrics only on.
        'plain_lyrics_only': int(plain_lyrics_only),
    }


def track_findings(
    entry: dict[str, Any],
    full_path: Path,
    *,
    artwork_min_px: int,
    synced_only: bool = False,
) -> list[str]:
    """Which categories this track is behind on."""

    found: list[str] = []
    if int(entry.get('cover_px') or 0) < artwork_min_px:
        found.append(CATEGORY_ARTWORK)
    if not has_lyrics(full_path, synced_only=synced_only):
        found.append(CATEGORY_LYRICS)
    if _metadata_gaps(entry):
        found.append(CATEGORY_METADATA)
    return found


def has_lyrics(full_path: Path, *, synced_only: bool = False) -> bool:
    """Whether a track has lyrics: any, or with *synced_only* time-synced
    ones (a ``.lrc`` sidecar or synced lyrics in its tags)."""

    if synced_only:
        return lyrics_mod.has_synced_lyrics(full_path)
    existing = read_track_lyrics(full_path)
    return bool(existing.get('synced') or existing.get('plain'))


# ── The song a track describes ────────────────────────────────────────
def _song_from_tags(entry: dict[str, Any]) -> dict[str, Any]:
    artist = str(entry.get('artist') or '')
    artists = [part.strip() for part in artist.split(';') if part.strip()]
    return {
        'name': str(entry.get('title') or ''),
        'artists': artists or ([artist] if artist else []),
        'artist': artist,
        'album_name': str(entry.get('album') or ''),
        'album_artist': str(entry.get('album_artist') or ''),
        'year': str(entry.get('year') or ''),
        'track_number': int(entry.get('track_number') or 0),
        'duration': float(entry.get('duration') or 0.0),
        # A file already marked explicit stays so when its tags are
        # written back (the mark is only ever added, never cleared).
        'explicit': bool(entry.get('explicit')),
    }


def _merge_remote(
    local: dict[str, Any], remote: dict[str, Any]
) -> dict[str, Any]:
    """Remote metadata wins, but never blanks something the file has."""

    merged = dict(local)
    for key, value in remote.items():
        if value in (None, '', [], 0):
            continue
        merged[key] = value
    if not merged.get('name'):
        merged['name'] = local.get('name', '')
    return merged


def song_for_track(
    entry: dict[str, Any],
    *,
    spotify_id: str = '',
    refresh_metadata: bool = False,
) -> dict[str, Any]:
    """The track as Downtify would describe it when tagging it today.

    Without ``refresh_metadata`` this is only what the file's own tags
    say, which is what an artwork- or lyrics-only upgrade writes back:
    nothing else about the file then changes.
    """

    song = _song_from_tags(entry)
    if spotify_id:
        song['song_id'] = spotify_id
    if not (refresh_metadata and spotify_id):
        return song
    try:
        # The album lookup costs two more requests; only a file with no
        # album tag of its own needs it (single-track downloads before the
        # fix that made them fetch it).
        remote = spotify.track_from_id(
            spotify_id, with_album=not song.get('album_name')
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Library upgrade: Spotify lookup failed for {}', spotify_id
        )
        return song
    return _merge_remote(song, remote or {})


# ── Safe file replacement ─────────────────────────────────────────────
def _audio_length(path: Path) -> float:
    try:
        audio = MutagenFile(str(path))
    except Exception:
        return 0.0
    info = getattr(audio, 'info', None)
    return float(getattr(info, 'length', 0.0) or 0.0)


def _verify_replacement(staged: Path, expected_seconds: float) -> bool:
    """A rewritten file must still be readable audio of the same length."""

    try:
        if staged.stat().st_size <= 0:
            return False
    except OSError:
        return False
    length = _audio_length(staged)
    if length <= 0:
        return False
    if expected_seconds <= 0:
        return True
    return abs(length - expected_seconds) <= _DURATION_TOLERANCE_SECONDS


@dataclass
class _Staged:
    original: Path
    staged: Path
    mtime_ns: int
    atime_ns: int
    duration: float


def staging_path(path: Path) -> Path:
    return path.with_name(
        STAGING_TEMPLATE.format(stem=path.stem, suffix=path.suffix)
    )


def _stage(path: Path) -> _Staged:
    staged = staging_path(path)
    shutil.copy2(str(path), str(staged))
    st = path.stat()
    return _Staged(
        original=path,
        staged=staged,
        mtime_ns=int(st.st_mtime_ns),
        atime_ns=int(st.st_atime_ns),
        duration=_audio_length(path),
    )


def _commit(stage: _Staged) -> bool:
    """Swap the working copy in, or throw it away if it doesn't verify."""

    if not _verify_replacement(stage.staged, stage.duration):
        logger.warning(
            'Library upgrade: staged copy of {} failed verification',
            stage.original.name,
        )
        stage.staged.unlink(missing_ok=True)
        return False
    os.replace(str(stage.staged), str(stage.original))
    # Keep the original timestamp: the Library sorts "recently added" by
    # it, and an upgrade is not a new download.
    try:
        os.utime(str(stage.original), ns=(stage.atime_ns, stage.mtime_ns))
    except OSError:
        pass
    return True


def _discard(stage: _Staged) -> None:
    stage.staged.unlink(missing_ok=True)


# ── Applying one track ────────────────────────────────────────────────
@dataclass
class UpgradeOutcome:
    status: str = JOB_SKIPPED
    detail: str = ''
    changed: list[str] = field(default_factory=list)
    artwork_px: int = 0
    artwork_source: str = ''
    checked: bool = True
    #: A failure that says something is wrong beyond this one track (the
    #: search is down, yt-dlp can't download): :data:`VIDEO_MAX_STRIKES`
    #: of them in a row pause the run.
    strike: bool = False
    #: YouTube Music was asked for this track: the run waits
    #: :data:`VIDEO_LOOKUP_GAP` before the next one.
    asked: bool = False
    #: The checks to remember in place of the categories' own
    #: (:func:`check_key`).
    checks: tuple[str, ...] = ()


class PauseUpgrade(Exception):
    """Raised while a track is worked on: stop the run here, keep this
    track queued, and show the message as the reason. For what no later
    track would get past either (YouTube's bot check, a full disk)."""


def _read_only_filesystem(path: Path) -> bool:
    """Inspect mount flags, including when the process runs as root.

    Windows has no statvfs; staging still reports any write failure.
    Do not use permission bits to turn unexpected access errors into skips.
    """

    statvfs = getattr(os, 'statvfs', None)
    if statvfs is None:
        return False
    read_only = getattr(os, 'ST_RDONLY', 1)
    return any(
        statvfs(target).f_flag & read_only for target in (path, path.parent)
    )


@dataclass
class UpgradeDeps:
    """Everything an upgrade needs from the running app."""

    context: Callable[[], LibraryContext]
    settings: Callable[[], dict[str, Any]]
    version: str = '0.0.0'
    spotify_id_for: Optional[Callable[[str], str]] = None
    lyrics_cache: Any = None
    publish: Optional[Callable[[dict[str, Any]], None]] = None
    rekey_owners: Optional[Callable[[str, str, str], None]] = None
    audio_replacement: Any = None
    # Files whose audio an admin replaced by hand: their audio is kept.
    hand_replaced: Any = None
    # Each file's upload (downtify/downloads/download_sources.py): a file swapped on
    # disk since Downtify wrote it is kept like one replaced by hand.
    download_sources: Any = None
    # The AcoustID application key (downtify/metadata/acoustid.py), read when a
    # run needs it; never kept in the settings.
    acoustid_key: Optional[Callable[[], str]] = None
    # The player's loudness measurement of a file, while it is still
    # valid (LoudnessAnalyzer.info): the ReplayGain run reuses it rather
    # than measuring the same bytes again.
    loudness_info: Optional[
        Callable[[str, Path], Optional[dict[str, Any]]]
    ] = None
    # Which video belongs to which song, and the videos looked up but
    # not saved yet (downtify/downloads/music_video.py:MusicVideos).
    music_videos: Any = None
    # The downloader a music video is fetched with (its yt-dlp options
    # and cookies); a callable, as it is built after the runner.
    downloader: Optional[Callable[[], Any]] = None
    # Writes a song's music video files for media servers (.nfo, poster,
    # MP4 tags; services/downloads.write_media_files) when its video is
    # saved or its tags change; does nothing while that is turned off.
    # ``ask=True`` (a video just saved, the Maintenance run) may ask
    # YouTube what the video is; what came of the MP4 tags, '' when
    # nothing was written.
    media_files: Optional[Callable[..., str]] = None


def _media_files(
    deps: 'UpgradeDeps', stored_path: str, *, ask: bool = False
) -> None:
    """Let *stored_path*'s music video files for media servers follow
    the song (best effort). *ask*: YouTube may be asked what the video
    is - only for a video just saved, never on a tag edit."""

    if deps.media_files is None:
        return
    try:
        deps.media_files(stored_path, ask=ask)
    except Exception:
        logger.opt(exception=True).debug(
            'Library upgrade: media server files failed for {}', stored_path
        )


def resolve_track(stored_path: str, ctx: LibraryContext) -> Optional[Path]:
    return locate_library_file(
        stored_path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
    )


@dataclass
class _Artwork:
    """The cover an upgrade decided on, and where it came from."""

    data: Optional[bytes] = None
    px: int = 0
    source: str = ''


def _library_entry(
    stored_path: str, ctx: LibraryContext
) -> Optional[tuple[Path, dict[str, Any]]]:
    full = resolve_track(stored_path, ctx)
    if full is None or ctx.metadata_cache is None:
        return None
    entries = ctx.metadata_cache.get_entries_batch([(stored_path, full)])
    return (full, entries[0]) if entries else None


def _pick_artwork(
    song: dict[str, Any],
    full: Path,
    entry: dict[str, Any],
    *,
    options: UpgradeOptions,
) -> _Artwork:
    """A bigger cover than the file has, or the file's own size."""

    have = int(entry.get('cover_px') or 0)
    if CATEGORY_ARTWORK not in options.categories:
        return _Artwork(px=have)
    if have >= options.artwork_min_px:
        return _Artwork(px=have)
    better = cover_sources.best_cover(
        song,
        current=cover_sources.current_cover(full),
        preference=options.artwork_source,
        # Asked for at least the size being upgraded to.
        px=max(options.artwork_min_px, providers.cover_resolution()),
    )
    if better is None:
        return _Artwork(px=have)
    return _Artwork(data=better.data, px=better.width, source=better.source)


def _pick_lyrics(
    song: dict[str, Any],
    full: Path,
    *,
    deps: UpgradeDeps,
    options: UpgradeOptions,
) -> Optional[lyrics_mod.Lyrics]:
    """Lyrics for a track that has none, or ``None`` to leave it be."""

    if CATEGORY_LYRICS not in options.categories:
        return None
    settings = deps.settings()
    synced_only = bool(settings.get('lyrics_synced_only'))
    if has_lyrics(full, synced_only=synced_only):
        return None
    providers = list(settings.get('lyrics_providers') or [])
    if not providers:
        return None
    found = lyrics_mod.fetch(
        song, providers, deps.lyrics_cache, synced_only=synced_only
    )
    if found is None or not found.usable(synced_only):
        return None
    return found


def _publish_staged_lrc(source: Path, destination: Path) -> None:
    """Publish on the destination filesystem, keeping source until verified.

    Audio and centralized lyrics may be different Docker bind mounts;
    os.replace(source, destination) would then raise EXDEV.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent,
            prefix='.downtify-upgrade-lrc-',
            suffix='.tmp',
            delete=False,
        ) as output:
            temporary = Path(output.name)
            with source.open('rb') as incoming:
                shutil.copyfileobj(incoming, output)
            shutil.copymode(source, temporary)
            output.flush()
            os.fsync(output.fileno())
        if temporary.read_bytes() != source.read_bytes():
            raise OSError('Staged lyrics copy failed verification')
        os.replace(str(temporary), str(destination))
        source.unlink()
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _write_upgrade(
    full: Path,
    song: dict[str, Any],
    *,
    artwork: _Artwork,
    new_lyrics: Optional[lyrics_mod.Lyrics],
    write_tags: bool,
    embed_synced: bool = False,
) -> Optional[str]:
    """Rewrite *full* through a verified working copy; error text or ``None``."""

    try:
        stage = _stage(full)
    except OSError as exc:
        if exc.errno == errno.EROFS:
            return _READ_ONLY_DETAIL
        return f'Could not stage a copy: {exc}'

    try:
        if write_tags:
            # The existing cover is written back when nothing better was
            # found, so a metadata-only pass never strips artwork.
            keep = cover_sources.current_cover(full)
            embed_metadata(
                stage.staged,
                song,
                download_cover=True,
                cover_bytes=artwork.data
                or (keep.data if keep is not None else None),
            )
        if new_lyrics is not None:
            embed_lyrics(
                stage.staged,
                new_lyrics,
                sidecar=stage.staged.with_suffix('.lrc'),
                embed_synced=embed_synced,
            )
    except Exception as exc:
        _discard(stage)
        logger.opt(exception=True).warning(
            'Library upgrade failed for {}', full.name
        )
        return str(exc)[:200]

    staged_lrc = stage.staged.with_suffix('.lrc')
    if not _commit(stage):
        staged_lrc.unlink(missing_ok=True)
        return 'The rewritten file did not verify; kept the original'
    if artwork.data:
        # The album folder's cover.jpg follows the bigger cover.
        album_covers.follow_song_cover(full.parent, artwork.data)
    if new_lyrics is not None and staged_lrc.exists():
        dest_lrc = lyrics_mod.lrc_path_for(full)
        dest_lrc.parent.mkdir(parents=True, exist_ok=True)
        _publish_staged_lrc(staged_lrc, dest_lrc)
        beside = full.with_suffix('.lrc')
        if dest_lrc != beside:
            beside.unlink(missing_ok=True)
    return None


def _write_staged(
    full: Path, write: Callable[[Path], bool], failure: str
) -> Optional[str]:
    """Run *write* (one tag writer, true when it wrote) on a verified
    working copy of *full*: only that tag changes. Error text (*failure*
    when the writer didn't write) or ``None``."""

    try:
        stage = _stage(full)
    except OSError as exc:
        if exc.errno == errno.EROFS:
            return _READ_ONLY_DETAIL
        return f'Could not stage a copy: {exc}'
    if not write(stage.staged):
        _discard(stage)
        return failure
    if not _commit(stage):
        return 'The rewritten file did not verify; kept the original'
    return None


def _write_isrc(full: Path, code: str) -> Optional[str]:
    """Add *code* as *full*'s ISRC through a verified working copy (only
    that tag changes); error text or ``None``."""

    return _write_staged(
        full,
        lambda staged: isrc_mod.write(staged, code),
        'Could not write the ISRC tag',
    )


def _add_isrc(
    stored_path: str,
    full: Path,
    song: dict[str, Any],
    *,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    lookup_only: bool,
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """The ISRC run for one track: confident or nothing.

    The same rules as for a new download (:func:`downtify.metadata.isrc.for_song`:
    same first artist and title, length within 3 s, every match agreeing).
    An unmatched file is left exactly as it is. *lookup_only* writes
    nothing and doesn't mark the track as checked, so the real run looks
    it up again.
    """

    if isrc_mod.read(full):
        return UpgradeOutcome(JOB_SKIPPED, 'Already has an ISRC')
    stage_now('isrc')
    code = isrc_mod.lookup(song) or ''
    if lookup_only:
        if code:
            return UpgradeOutcome(
                JOB_DONE, f'Would add ISRC {code}', checked=False
            )
        return UpgradeOutcome(
            JOB_SKIPPED,
            'No ISRC found for sure; would be left as it is',
            checked=False,
        )
    if not code:
        return UpgradeOutcome(
            JOB_SKIPPED, 'No ISRC found for sure; left as it is'
        )
    return _apply_isrc(
        stored_path,
        full,
        code,
        deps=deps,
        ctx=ctx,
        stage_now=stage_now,
        category=CATEGORY_ISRC,
        detail=f'ISRC {code}',
    )


def _apply_isrc(
    stored_path: str,
    full: Path,
    code: str,
    *,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    stage_now: Callable[[str], None],
    category: str,
    detail: str,
) -> UpgradeOutcome:
    """Write *code* as *full*'s ISRC and let the library follow it."""

    return _apply_tag(
        stored_path,
        full,
        lambda: _write_isrc(full, code),
        deps=deps,
        ctx=ctx,
        stage_now=stage_now,
        category=category,
        detail=detail,
    )


def _apply_tag(
    stored_path: str,
    full: Path,
    write: Callable[[], Optional[str]],
    *,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    stage_now: Callable[[str], None],
    category: str,
    detail: str,
) -> UpgradeOutcome:
    """Rewrite *full* with *write* (error text or ``None``, see
    :func:`_write_staged`) and let the library follow the file."""

    stage_now('writing')
    try:
        old_key = file_content_key(full) or ''
    except Exception:
        old_key = ''
    error = write()
    if error == _READ_ONLY_DETAIL:
        return UpgradeOutcome(JOB_SKIPPED, error, checked=False)
    if error:
        return UpgradeOutcome(JOB_FAILED, error)
    # A tag changes the file's size, so its content key moves: owners,
    # likes and the rest follow it, as after any other upgrade.
    if old_key and deps.rekey_owners is not None:
        try:
            new_key = file_content_key(full) or ''
            if new_key:
                deps.rekey_owners(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Library upgrade: could not rekey owners for {}',
                stored_path,
            )
    if ctx.metadata_cache is not None:
        try:
            ctx.metadata_cache.refresh(stored_path, full)
        except Exception:
            logger.debug('Library upgrade: metadata cache refresh failed')
    return UpgradeOutcome(JOB_DONE, detail, changed=[category])


def _measured_gain(
    stored_path: str, full: Path, deps: 'UpgradeDeps'
) -> Optional[replaygain_mod.TrackGain]:
    """*full*'s loudness: the player's measurement when it is of these
    very bytes (same size, modification time, inode and algorithm),
    otherwise a fresh one. ``None`` for a silent file; ``ValueError``
    when it can't be measured."""

    profile = None
    if deps.loudness_info is not None:
        try:
            profile = deps.loudness_info(stored_path, full)
        except Exception:
            logger.debug('Library upgrade: no stored loudness for {}', full)
    if profile is None:
        before = loudness_mod.file_signature(full)
        profile = loudness_mod.measure_loudness(full)
        if loudness_mod.file_signature(full) != before:
            raise ValueError('The file changed while it was measured')
    return replaygain_mod.from_profile(profile)


def _add_replaygain(
    stored_path: str,
    full: Path,
    *,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """The ReplayGain run for one track: measure it and add its track
    gain (:mod:`downtify.tagging.replaygain`). A file that already has one, or
    is silent, is left exactly as it is."""

    if not replaygain_mod.supported(full):
        return UpgradeOutcome(
            JOB_SKIPPED, 'ReplayGain tags are not written to this format'
        )
    if replaygain_mod.has_track_gain(full):
        return UpgradeOutcome(JOB_SKIPPED, 'Already has ReplayGain tags')
    stage_now('measuring')
    try:
        gain = _measured_gain(stored_path, full, deps)
    except (OSError, ValueError) as exc:
        return UpgradeOutcome(
            JOB_FAILED, f'Could not measure the loudness: {exc}'[:200]
        )
    if gain is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Silent; no ReplayGain tags written'
        )
    return _apply_tag(
        stored_path,
        full,
        lambda: _write_staged(
            full,
            lambda staged: replaygain_mod.write(staged, gain),
            'Could not write the ReplayGain tags',
        ),
        deps=deps,
        ctx=ctx,
        stage_now=stage_now,
        category=CATEGORY_REPLAYGAIN,
        detail=(
            f'{gain.integrated_lufs:.1f} LUFS; ReplayGain '
            f'{replaygain_mod.format_gain(gain.gain_db)}'
        ),
    )


def _video_length(seconds: int) -> str:
    return f'{seconds // 60}:{seconds % 60:02d}' if seconds > 0 else ''


def _found_note(find: dict[str, Any]) -> str:
    """``Found, not downloaded: "Title" by Artist (3:25, official)``:
    what a lookup says of a song, worded so that nobody takes the run
    for one that saved something. A live or a lyric video is named as
    one."""

    text = 'Found, not downloaded: "{}"'.format(find['video_title'])
    if find['video_artist']:
        text += ' by {}'.format(find['video_artist'])
    notes = [
        note
        for note in (
            _video_length(int(find['seconds'])),
            'official' if find['official'] else '',
            _KIND_NOTES.get(str(find.get('kind') or ''), ''),
        )
        if note
    ]
    return f'{text} ({", ".join(notes)})' if notes else text


#: How a found video that isn't a music video is named in its note.
_KIND_NOTES = {
    music_video.KIND_LIVE: 'live video',
    music_video.KIND_LYRIC: 'lyric video',
}


def _look_up_video(
    stored_path: str,
    song: dict[str, Any],
    *,
    deps: 'UpgradeDeps',
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """Step one for a song without a music video: look it up, by the
    rules a new download's video is picked with, and remember the answer
    for an admin to pick from. Nothing is downloaded.

    A song YouTube Music has no video for is remembered as checked; a
    search that failed is not, so the next lookup asks again."""

    store = deps.music_videos
    if store is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Music videos are not available', checked=False
        )
    saved = store.saved(stored_path)
    if saved is not None and not music_video.official_beside(saved, song):
        return UpgradeOutcome(
            JOB_SKIPPED, 'Already has a music video', checked=False
        )
    stage_now('video_lookup')
    try:
        # Beside a live video: only the official one is looked for.
        row = music_video.find_video(
            song,
            strict=True,
            lyric_videos=music_video.lyric_videos_on(deps.settings()),
            kinds=(music_video.KIND_VIDEO,) if saved is not None else None,
        )
    except Exception as exc:
        logger.opt(exception=True).debug(
            'Library upgrade: music video search failed for {}', stored_path
        )
        return UpgradeOutcome(
            JOB_FAILED,
            f'The music video search failed: {exc}'[:200],
            checked=False,
            strike=True,
            asked=True,
        )
    find = music_video.found_video(row, song) if row else None
    if find is None and saved is not None:
        return UpgradeOutcome(
            JOB_SKIPPED,
            'No official music video found',
            asked=True,
            checks=(CHECK_VIDEO_OFFICIAL,),
        )
    if find is None:
        return UpgradeOutcome(JOB_SKIPPED, 'No music video found', asked=True)
    store.remember_find(stored_path, find)
    return UpgradeOutcome(
        JOB_DONE, _found_note(find), checked=False, asked=True
    )


#: What a check of a saved video says of it, by its kind; the two
#: listed for a look say so.
_CHECK_NOTES = {
    music_video.KIND_VIDEO: 'A music video: "{}"',
    music_video.KIND_LIVE: 'A live video: "{}"',
    music_video.KIND_LYRIC: 'A lyric video: "{}"',
    music_video.KIND_AUDIO: (
        'Only the audio with a picture: "{}"; listed to look at'
    ),
    music_video.KIND_OTHER: (
        'About the song, not its music video: "{}"; listed to look at'
    ),
}


def _check_saved_video(
    stored_path: str,
    song: dict[str, Any],
    *,
    deps: 'UpgradeDeps',
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """Read the YouTube title of the video this song has saved and note
    what it says the video is (:func:`music_video.title_kind`): a
    playthrough or the song's audio with a picture is listed for an
    admin to look at. Nothing is downloaded, searched or removed.

    A title YouTube doesn't give is not remembered as checked: the next
    check asks again."""

    store = deps.music_videos
    if store is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Music videos are not available', checked=False
        )
    video_id = store.video_id(stored_path)
    if video_id is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Has no music video any more', checked=False
        )
    if not video_id:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Saved without its YouTube id: nothing to check'
        )
    stage_now('video_check')
    title = music_video.youtube_title(video_id)
    if not title:
        return UpgradeOutcome(
            JOB_SKIPPED,
            "YouTube doesn't give this video's title (removed, private, "
            'or not to be embedded)',
            checked=False,
            asked=True,
        )
    kind = music_video.title_kind(
        title,
        song.get('name'),
        names=[song.get('artist'), *(song.get('artists') or ())],
    )
    store.review(stored_path, kind, title)
    return UpgradeOutcome(
        JOB_DONE, _CHECK_NOTES[kind].format(title), asked=True
    )


def _write_video_files(
    stored_path: str,
    *,
    deps: 'UpgradeDeps',
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """Write the files media servers read next to the video this song
    has saved (``deps.media_files``), with *Files for media servers* on.
    YouTube is only asked what the video is when nothing has said so
    yet: then the run waits before the next one, as after a lookup."""

    store = deps.music_videos
    if store is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Music videos are not available', checked=False
        )
    if not (deps.settings() or {}).get('music_video_media_files'):
        return UpgradeOutcome(
            JOB_SKIPPED,
            'Turn on Files for media servers first (Settings > Downloads '
            '& files)',
            checked=False,
        )
    before = store.saved(stored_path)
    if before is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Has no music video any more', checked=False
        )
    stage_now('video_files')
    asked = not before['kind'] and bool(before['video_id'])
    written = (
        deps.media_files(stored_path, ask=True) if deps.media_files else ''
    )
    if not written:
        return UpgradeOutcome(
            JOB_FAILED,
            'Could not write the media server files',
            checked=False,
            asked=asked,
        )
    if written == music_video_files.TAG_FAILED:
        # Tried again next time: a full disk may have room by then.
        return UpgradeOutcome(
            JOB_FAILED,
            'The .nfo and poster are written, but not the MP4 tags (see '
            'the log)',
            checked=False,
            asked=asked,
        )
    after = store.saved(stored_path) or before
    name = PurePosixPath(after['video']).name
    notes = [
        'Not an MP4: written without tags'
        if written == music_video_files.NOT_TAGGED
        else 'Media server files written'
    ]
    if after['video'] != before['video']:
        notes.append(f'renamed to "{name}" for Plex')
    return UpgradeOutcome(JOB_DONE, '; '.join(notes), asked=asked)


def _room_for_a_video(folder: Path, deps: 'UpgradeDeps') -> None:
    """Stop the run when *folder* has less free space than the limit
    downloads pause at (``min_free_space_gb``, Settings > Downloads &
    files; 0 = no limit). The guard of the download queue only looks at
    the download folder every half a minute; a video goes wherever its
    song is."""

    limit = disk_guard.min_free_gb(deps.settings())
    if limit <= 0:
        return
    low = disk_guard.lowest([folder])
    if low is not None and low.free < limit * disk_guard.GB:
        raise PauseUpgrade(
            f'Only {disk_guard.human(low.free)} free in {low.path}, below '
            f'the {limit} GB limit (Settings > Downloads & files)'
        )


def _ytdlp_reason(error: BaseException) -> str:
    """yt-dlp's message without its ``ERROR: [youtube] <id>:`` lead."""

    text = re.sub(r'^ERROR:\s*', '', str(error).strip())
    text = re.sub(r'^\[[^\]]+\]\s*[\w-]{11}:\s*', '', text)
    return text[:160] or type(error).__name__


def _not_a_music_video(
    find: dict[str, Any],
    song: dict[str, Any],
    deps: 'UpgradeDeps',
    read: Callable[[str], str],
) -> str:
    """Why the found video *find* is not saved after all, ``''`` when it
    is: by its own YouTube title it is about the song rather than of it
    (a playthrough, a making-of), the song's audio with a picture, or a
    lyric video while those are not wanted (``music_video_lyric_videos``),
    or its frames show one picture."""

    kind = music_video.video_kind(
        find['video_id'],
        song.get('name') or find.get('song_title'),
        find.get('video_title'),
        names=[
            song.get('artist'),
            *(song.get('artists') or ()),
            find.get('song_artist'),
            find.get('video_artist'),
        ],
        read=read,
    )
    if kind == music_video.KIND_OTHER:
        return (
            'A video about the song on YouTube (a playthrough or the '
            'like), not a music video'
        )
    if kind == music_video.KIND_AUDIO:
        return 'Only the audio with a picture on YouTube, not a music video'
    if kind == music_video.KIND_LYRIC and not music_video.lyric_videos_on(
        deps.settings()
    ):
        return 'A lyric video on YouTube, not a music video'
    if music_video.is_still_image(find['video_id']):
        return 'Only a still image on YouTube, not a video'
    return ''


def _save_video(
    stored_path: str,
    full: Path,
    song: dict[str, Any],
    *,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """Step two: save the video step one found for this song, next to
    it, named and formatted like a new download's video.

    YouTube's bot check and a disk at its limit stop the run with the
    song still queued (:class:`PauseUpgrade`). A video YouTube doesn't
    give any more leaves the list; any other failure keeps it there for
    another try."""

    store = deps.music_videos
    downloader = deps.downloader() if deps.downloader is not None else None
    if store is None or downloader is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Music videos are not available', checked=False
        )
    had = store.saved(stored_path)
    beside = music_video.official_beside(had, song)
    if had is not None and not beside:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Already has a music video', checked=False
        )
    find = store.find(stored_path)
    if find is None:
        return UpgradeOutcome(
            JOB_SKIPPED,
            'No music video was looked up for this song',
            checked=False,
        )
    if beside and find['kind'] != music_video.KIND_VIDEO:
        store.forget_finds([stored_path])
        return UpgradeOutcome(
            JOB_SKIPPED,
            'Not an official video, and the song has a live one; taken off '
            'the list',
        )

    def resolve_video(video: str) -> Optional[Path]:
        return resolve_library_video(video, ctx)

    settings = deps.settings()
    # Another song has this video saved: its file is linked, checked
    # when it was downloaded (unless each song is to download its own).
    copy = (
        music_video.saved_copy(
            store, find['video_id'], resolve_video, other_than=stored_path
        )
        if music_video.links_shared(settings)
        else None
    )
    # The rules in force first (offline): the list may be older.
    read = music_video.title_reader()
    not_a_video = music_video.find_mismatch(find, song)
    if not_a_video == music_video.ANOTHER_VERSION:
        # YouTube Music may list the video under a version its uploader
        # doesn't name (an album's edition): the uploader's title decides.
        not_a_video = music_video.find_mismatch(
            find, song, read(find['video_id'])
        )
    not_a_video = not_a_video or (
        '' if copy else _not_a_music_video(find, song, deps, read)
    )
    if not_a_video:
        # Listed before these were told apart, or changed since. Not
        # remembered as checked: the next lookup takes the next hit.
        store.forget_finds([stored_path])
        return UpgradeOutcome(
            JOB_SKIPPED,
            f'{not_a_video}; taken off the list',
            checked=False,
        )
    if copy is None:
        _room_for_a_video(full.parent, deps)
        stage_now('video_download')
    try:
        video = (
            music_video.save_beside if beside else music_video.save_found
        )(
            video_id=find['video_id'],
            song=song,
            stored=stored_path,
            full=full,
            downloader=downloader,
            store=store,
            settings=settings,
            stored_of=lambda path: library_stored_path(
                path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
            ),
            resolve_video=resolve_video,
        )
    except Exception as exc:
        reason = _ytdlp_reason(exc)
        kind = ytdlp_health.classify(str(exc))
        if kind == 'bot':
            raise PauseUpgrade(
                f'YouTube stopped the downloads: {reason}. Check the '
                'YouTube cookies, then resume.'
            ) from exc
        logger.opt(exception=True).debug(
            'Library upgrade: music video download failed for {}',
            stored_path,
        )
        if kind == 'song':
            # Removed, private, not for this country: asking again
            # tomorrow gets the same answer.
            store.forget_finds([stored_path])
            return UpgradeOutcome(
                JOB_SKIPPED,
                f'Not available on YouTube ({reason}); taken off the list',
            )
        return UpgradeOutcome(JOB_FAILED, reason, checked=False, strike=True)
    if video is None:
        return UpgradeOutcome(
            JOB_FAILED,
            'YouTube gave no video file',
            checked=False,
            strike=True,
        )
    if beside:
        # The lookup read what it is: no need to ask YouTube again.
        store.review(stored_path, find['kind'], find['video_title'])
    _media_files(deps, stored_path, ask=True)
    # Renamed for Plex, maybe: the row says where it is now.
    video = store.get(stored_path) or video
    what = (
        'Music video saved next to the live one'
        if beside
        else ('Music video saved')
    )
    if copy is not None:
        return UpgradeOutcome(
            JOB_DONE,
            f'{what} (the file {copy[0]} has, not downloaded again)',
            changed=[CATEGORY_VIDEO],
            checked=False,
        )
    saved = resolve_track(video, ctx)
    try:
        size = saved.stat().st_size if saved is not None else 0
    except OSError:
        size = 0
    return UpgradeOutcome(
        JOB_DONE,
        f'{what} ({disk_guard.human(size)})',
        changed=[CATEGORY_VIDEO],
        checked=False,
    )


def _more_live_videos(
    stored_path: str,
    full: Path,
    song: dict[str, Any],
    *,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """Look the song up filmed on stage (one search) and save each live
    video found that it doesn't have yet beside its videos, up to
    :data:`music_video.MAX_LIVE_VIDEOS` live ones. The video it plays,
    picked by hand or not, stays first.

    YouTube's bot check and a disk at its limit stop the run with the
    song still queued (:class:`PauseUpgrade`); a search that failed is
    not remembered, so the next run asks again."""

    store = deps.music_videos
    downloader = deps.downloader() if deps.downloader is not None else None
    if store is None or downloader is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Music videos are not available', checked=False
        )
    playing = store.saved(stored_path)
    if playing is None:
        return UpgradeOutcome(
            JOB_SKIPPED, 'Has no music video yet', checked=False
        )
    extras = store.extras(stored_path)
    have = {
        row['video_id'] for row in (playing, *extras) if row.get('video_id')
    }
    room = music_video.MAX_LIVE_VIDEOS - _live_count(playing, extras)
    if room <= 0:
        return UpgradeOutcome(JOB_SKIPPED, 'Has enough live videos')
    stage_now('video_lookup')
    try:
        found = music_video.find_live_videos(song, have=have, want=room)
    except Exception as exc:
        logger.opt(exception=True).debug(
            'Library upgrade: live video search failed for {}', stored_path
        )
        return UpgradeOutcome(
            JOB_FAILED,
            f'The live video search failed: {exc}'[:200],
            checked=False,
            strike=True,
            asked=True,
        )
    if not found:
        return UpgradeOutcome(
            JOB_SKIPPED, 'No other live video found', asked=True
        )
    saved: list[str] = []
    for row in found:
        try:
            label = _add_live_video(
                row,
                stored_path,
                full,
                song,
                downloader=downloader,
                deps=deps,
                ctx=ctx,
                stage_now=stage_now,
            )
        except PauseUpgrade:
            raise
        except Exception as exc:
            reason = _ytdlp_reason(exc)
            kind = ytdlp_health.classify(str(exc))
            if kind == 'bot':
                raise PauseUpgrade(
                    f'YouTube stopped the downloads: {reason}. Check the '
                    'YouTube cookies, then resume.'
                ) from exc
            logger.opt(exception=True).debug(
                'Library upgrade: live video {} failed for {}',
                row.get('videoId'),
                stored_path,
            )
            if kind == 'song' or saved:
                # Gone from YouTube, or the next one may come another
                # time: what was saved stays.
                continue
            return UpgradeOutcome(
                JOB_FAILED, reason, checked=False, strike=True, asked=True
            )
        if label:
            saved.append(label)
    if not saved:
        return UpgradeOutcome(
            JOB_SKIPPED, 'No other live video could be saved', asked=True
        )
    _media_files(deps, stored_path, ask=True)
    count = len(saved)
    return UpgradeOutcome(
        JOB_DONE,
        f'{count} live video{"" if count == 1 else "s"} saved: '
        + ', '.join(saved),
        changed=[CATEGORY_VIDEO_LIVE],
        asked=True,
    )


def _add_live_video(
    row: dict[str, Any],
    stored_path: str,
    full: Path,
    song: dict[str, Any],
    *,
    downloader: Any,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    stage_now: Callable[[str], None],
) -> str:
    """Save the live video *row* (a :func:`music_video.find_live_videos`
    row) beside the song's videos: linked when another song has it, else
    downloaded once the disk has room. What it was filmed at (its
    YouTube title's concert, else its id), ``''`` when YouTube gave no
    file."""

    store = deps.music_videos
    assert store is not None

    def resolve_video(video: str) -> Optional[Path]:
        return resolve_library_video(video, ctx)

    settings = deps.settings()
    video_id = str(row['videoId'])
    title = str(row.get('youtube_title') or row.get('title') or '')
    linked = music_video.links_shared(settings) and (
        music_video.saved_copy(
            store, video_id, resolve_video, other_than=stored_path
        )
        is not None
    )
    if not linked:
        _room_for_a_video(full.parent, deps)
        stage_now('video_download')
    video = music_video.fetch_chosen(
        video_id=video_id,
        song=song,
        stored=stored_path,
        full=full,
        downloader=downloader,
        store=store,
        settings=settings,
        stored_of=lambda path: library_stored_path(
            path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        ),
        resolve_video=resolve_video,
        target=music_video.ADD_VIDEO,
        kind=music_video.KIND_LIVE,
        video_title=title,
        kept=False,
    )
    if not video:
        return ''
    return music_video_files.describe(title) or video_id


def _live_count(
    playing: Optional[dict[str, str]], extras: Iterable[dict[str, str]]
) -> int:
    """How many of a song's videos (the one it plays, *playing*, and the
    others, *extras*) are live ones."""

    return sum(
        1
        for row in (playing, *extras)
        if row is not None and row.get('kind') == music_video.KIND_LIVE
    )


def _acoustid_ready(deps: 'UpgradeDeps') -> tuple[str, str]:
    """``(key, '')`` when AcoustID may be asked, else ``('', why not)``."""

    if not bool((deps.settings() or {}).get('acoustid_enabled')):
        return '', 'AcoustID is turned off in Settings'
    key = deps.acoustid_key() if deps.acoustid_key is not None else ''
    if not key:
        return '', 'No AcoustID API key in Settings'
    if not acoustid_mod.fingerprinter():
        return '', 'fpcalc (Chromaprint) is not installed'
    return key, ''


def _by_sound(
    stored_path: str,
    full: Path,
    song: dict[str, Any],
    *,
    deps: 'UpgradeDeps',
    ctx: LibraryContext,
    lookup_only: bool,
    stage_now: Callable[[str], None],
) -> UpgradeOutcome:
    """The AcoustID run for one track: identify it by its sound and add
    its ISRC only when AcoustID confirms the tags' own song beyond doubt
    (:func:`downtify.metadata.acoustid.identify`). Nothing else is ever written -
    no MusicBrainz IDs - and every other file is left exactly as it is.
    *lookup_only* writes nothing and marks nothing as checked."""

    if isrc_mod.read(full):
        return UpgradeOutcome(JOB_SKIPPED, 'Already has an ISRC')
    key, why_not = _acoustid_ready(deps)
    if why_not:
        return UpgradeOutcome(JOB_SKIPPED, why_not, checked=False)
    stage_now('fingerprint')
    try:
        found = acoustid_mod.identify(full, song, key)
    except acoustid_mod.InvalidKey:
        return UpgradeOutcome(
            JOB_FAILED, 'AcoustID refused the API key', checked=False
        )
    except acoustid_mod.AcoustIDError as exc:
        return UpgradeOutcome(JOB_FAILED, str(exc), checked=False)
    would = 'would be ' if lookup_only else ''
    named = ' - '.join(part for part in (found.artist, found.title) if part)
    percent = f'{round(found.score * 100)}%'
    if found.verdict == 'unknown':
        outcome = UpgradeOutcome(
            JOB_SKIPPED, f'No sure match by sound; {would}left as it is'
        )
    elif found.verdict == 'different':
        outcome = UpgradeOutcome(
            JOB_SKIPPED,
            f'Sounds like {named} ({percent}), not what the tags say; '
            f'{would}left as it is',
        )
    elif not found.isrc:
        outcome = UpgradeOutcome(
            JOB_SKIPPED,
            f'Confirmed by sound ({percent}), but no single ISRC; '
            f'{would}left as it is',
        )
    elif lookup_only:
        outcome = UpgradeOutcome(
            JOB_DONE,
            f'Confirmed by sound ({percent}); would add ISRC {found.isrc}',
        )
    else:
        return _apply_isrc(
            stored_path,
            full,
            found.isrc,
            deps=deps,
            ctx=ctx,
            stage_now=stage_now,
            category=CATEGORY_ACOUSTID,
            detail=f'Confirmed by sound ({percent}); ISRC {found.isrc}',
        )
    if lookup_only:
        outcome.checked = False
    return outcome


def _outcome_detail(changed: list[str], artwork: _Artwork) -> str:
    parts: list[str] = []
    for name in changed:
        if name == CATEGORY_ARTWORK and artwork.px:
            parts.append(f'artwork {artwork.px}px ({artwork.source})')
        else:
            parts.append(name)
    return ', '.join(parts)


def upgrade_track(
    stored_path: str,
    *,
    deps: UpgradeDeps,
    options: UpgradeOptions,
    on_stage: Optional[Callable[[str], None]] = None,
) -> UpgradeOutcome:
    """Apply the requested categories to one library track."""

    def stage_now(name: str) -> None:
        if on_stage:
            on_stage(name)

    ctx = deps.context()
    found = _library_entry(stored_path, ctx)
    if found is None:
        return UpgradeOutcome(JOB_SKIPPED, 'File is no longer in the library')
    full, entry = found
    if _read_only_filesystem(full):
        return UpgradeOutcome(JOB_SKIPPED, _READ_ONLY_DETAIL, checked=False)
    if CATEGORY_REPLAYGAIN in options.categories:
        # Only the sound matters: no song to match.
        return _add_replaygain(
            stored_path, full, deps=deps, ctx=ctx, stage_now=stage_now
        )
    if CATEGORY_VIDEO_CHECK in options.categories:
        return _check_saved_video(
            stored_path,
            _song_from_tags(entry),
            deps=deps,
            stage_now=stage_now,
        )
    if CATEGORY_VIDEO_FILES in options.categories:
        return _write_video_files(stored_path, deps=deps, stage_now=stage_now)
    if CATEGORY_VIDEO_LIVE in options.categories:
        return _more_live_videos(
            stored_path,
            full,
            _song_from_tags(entry),
            deps=deps,
            ctx=ctx,
            stage_now=stage_now,
        )
    if CATEGORY_VIDEO in options.categories:
        return _save_video(
            stored_path,
            full,
            _song_from_tags(entry),
            deps=deps,
            ctx=ctx,
            stage_now=stage_now,
        )
    if CATEGORY_VIDEO_LOOKUP in options.categories:
        # By the file's own tags, like a new download's video.
        return _look_up_video(
            stored_path,
            _song_from_tags(entry),
            deps=deps,
            stage_now=stage_now,
        )

    spotify_id = (
        deps.spotify_id_for(stored_path) or ''
        if deps.spotify_id_for is not None
        else ''
    )
    stage_now('matching')
    song = song_for_track(
        entry,
        spotify_id=spotify_id,
        refresh_metadata=CATEGORY_METADATA in options.categories,
    )
    if CATEGORY_ACOUSTID in options.categories:
        return _by_sound(
            stored_path,
            full,
            song,
            deps=deps,
            ctx=ctx,
            lookup_only=ACOUSTID_LOOKUP_ONLY in options.categories,
            stage_now=stage_now,
        )
    if CATEGORY_ISRC in options.categories:
        return _add_isrc(
            stored_path,
            full,
            song,
            deps=deps,
            ctx=ctx,
            lookup_only=ISRC_LOOKUP_ONLY in options.categories,
            stage_now=stage_now,
        )

    stage_now('artwork')
    artwork = _pick_artwork(song, full, entry, options=options)
    stage_now('lyrics')
    new_lyrics = _pick_lyrics(song, full, deps=deps, options=options)

    changed: list[str] = []
    if artwork.data is not None:
        changed.append(CATEGORY_ARTWORK)
    if (
        CATEGORY_METADATA in options.categories
        and spotify_id
        and _metadata_gaps(entry)
    ):
        changed.append(CATEGORY_METADATA)
    if not changed and new_lyrics is None:
        return UpgradeOutcome(
            JOB_SKIPPED,
            'Already up to date',
            artwork_px=artwork.px,
            artwork_source=artwork.source,
        )

    stage_now('writing')
    try:
        old_key = file_content_key(full) or ''
    except Exception:
        old_key = ''
    error = _write_upgrade(
        full,
        song,
        artwork=artwork,
        new_lyrics=new_lyrics,
        write_tags=bool(changed),
        embed_synced=bool(deps.settings().get('lyrics_synced_only')),
    )
    if error == _READ_ONLY_DETAIL:
        return UpgradeOutcome(JOB_SKIPPED, error, checked=False)
    if error:
        return UpgradeOutcome(JOB_FAILED, error)
    if old_key and deps.rekey_owners is not None:
        try:
            new_key = file_content_key(full) or ''
            if new_key:
                deps.rekey_owners(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Library upgrade: could not rekey owners for {}',
                stored_path,
            )

    if changed:
        # A new cover or tags: the music video's .nfo and tags follow.
        _media_files(deps, stored_path)
    if new_lyrics is not None:
        changed.append(CATEGORY_LYRICS)
    if ctx.metadata_cache is not None:
        try:
            ctx.metadata_cache.refresh(stored_path, full)
        except Exception:
            logger.debug('Library upgrade: metadata cache refresh failed')

    return UpgradeOutcome(
        JOB_DONE,
        _outcome_detail(changed, artwork),
        changed=changed,
        artwork_px=artwork.px,
        artwork_source=artwork.source,
    )


def _only_files(
    entries: list[dict[str, Any]], files: tuple[str, ...]
) -> list[dict[str, Any]]:
    """*entries* narrowed to *files* (a scan's ``files``); all of them
    when none are named."""

    if not files:
        return entries
    wanted = set(files)
    return [entry for entry in entries if entry['file'] in wanted]


# ── Scan + queue runner ───────────────────────────────────────────────
class LibraryUpgradeRunner:
    """Owns the scan and the worker thread that drains the queue."""

    def __init__(self, db: LibraryUpgradeDB, deps: UpgradeDeps) -> None:
        self.db = db
        self.deps = deps
        self._lock = threading.Lock()
        self._worker: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._cancelled = False
        self._scanned = 0
        self._scan_total = 0
        self._last_publish = 0.0
        self._finalization_error = ''
        #: ``(run id, why)`` when that run's scan crashed (it is then
        #: cancelled): the notifications say "failed", not "stopped".
        self._scan_error: Optional[tuple[int, str]] = None
        #: Why the run paused itself (:meth:`_pause_with`), until it is
        #: started again.
        self._pause_reason = ''
        #: Music video failures in a row (``UpgradeOutcome.strike``).
        self._strikes = 0
        #: Seconds between two music video searches.
        self.video_lookup_gap = VIDEO_LOOKUP_GAP

    # -- helpers --
    def _publish(
        self,
        extra: Optional[dict[str, Any]] = None,
        *,
        throttle: bool = False,
    ) -> None:
        """Broadcast progress, at most once a second while grinding."""

        if self.deps.publish is None:
            return
        now = time.monotonic()
        if throttle and now - self._last_publish < _PUBLISH_INTERVAL_SECONDS:
            return
        self._last_publish = now
        try:
            self.deps.publish(self.status(extra))
        except Exception:
            logger.debug('Library upgrade: progress broadcast failed')

    def status(self, extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        run = self.db.latest_run()
        if run is None:
            return self._with_found_videos({
                'state': 'idle',
                'run': None,
                'counts': {},
                'scan': {},
            })
        counts = self.db.counts(int(run['id']))
        payload: dict[str, Any] = {
            'state': run['state'],
            'run': run,
            'counts': counts,
            # How the lyrics part went: added, none found, failed.
            'lyrics': lyrics_outcome(self.db, int(run['id'])),
            # Carried by every progress message, not only the initial
            # GET, so a client that only ever sees WebSocket updates
            # still knows what the scan found.
            'summary': self._summary_for(run),
            'scan': {
                'scanned': self._scanned,
                'total': self._scan_total,
            },
        }
        if extra:
            payload.update(extra)
        if self._finalization_error:
            payload['finalization_error'] = self._finalization_error
        if self._pause_reason and run['state'] == STATE_PAUSED:
            payload['pause_reason'] = self._pause_reason
        if self._scan_error and self._scan_error[0] == int(run['id']):
            payload['scan_error'] = self._scan_error[1]
        if self.deps.audio_replacement is not None:
            payload['replacements'] = (
                self.deps.audio_replacement.store.summary(int(run['id']))
            )
        return self._with_found_videos(payload)

    def _with_found_videos(self, payload: dict[str, Any]) -> dict[str, Any]:
        """*payload* with ``music_videos_found``: the videos looked up
        and waiting to be picked, and ``music_videos_flagged``: the saved
        ones a check listed to look at. Those lists are kept apart from
        the runs, so they are there whatever the latest run was. And with
        ``music_video_artists``: how many artists a lookup is limited to
        (``music_video_artists`` in the settings; 0 = every artist), and
        ``music_video_media_files``: whether the files for media servers
        are written, which the run that writes them waits for, and
        ``music_video_more_live``: whether more live videos are looked
        for."""

        if self.deps.music_videos is not None:
            payload['music_videos_found'] = (
                self.deps.music_videos.count_finds()
            )
            payload['music_videos_flagged'] = (
                self.deps.music_videos.count_flagged()
            )
            settings = self.deps.settings() or {}
            payload['music_video_artists'] = len(
                music_video.clean_artists(settings.get('music_video_artists'))
            )
            payload['music_video_media_files'] = bool(
                settings.get('music_video_media_files')
            )
            payload['music_video_more_live'] = bool(
                settings.get('music_video_more_live')
            )
        return payload

    def busy(self) -> bool:
        worker = self._worker
        return worker is not None and worker.is_alive()

    # -- scanning --
    def start_scan(self, options: UpgradeOptions) -> dict[str, Any]:
        with self._lock:
            if self.busy():
                raise RuntimeError('A library upgrade is already running')
            if (
                options.replace_audio_deemix
                and self.deps.audio_replacement is None
            ):
                raise RuntimeError('Deemix replacement is unavailable')
            run_id = self.db.create_run(list(CATEGORIES), options.as_dict())
            self._cancelled = False
            self._stop.clear()
            self._scanned = 0
            self._scan_total = 0
            self._worker = threading.Thread(
                target=self._scan,
                args=(run_id, options),
                name='downtify-upgrade-scan',
                daemon=True,
            )
            self._worker.start()
        return self.status()

    def _scan(self, run_id: int, options: UpgradeOptions) -> None:
        try:
            ctx = self.deps.context()
            entries = (
                list_library_entries(ctx, fold_extra=False)
                if options.replace_audio_deemix
                else list_library_entries(ctx)
            )
            if options.replace_audio_deemix:
                entries = [
                    e
                    for e in entries
                    if not str(e['file']).startswith(('ext/', 'slskd/'))
                ]
            # Before the songs picked by hand narrow the list: a lookup
            # tidies the found videos against the whole library.
            videos = self._video_state(entries, options)
            entries = _only_files(entries, options.files)
            self._scan_total = len(entries)
            synced_only = bool(self.deps.settings().get('lyrics_synced_only'))
            checks = self.db.checks_for([str(e['file']) for e in entries])
            jobs: list[dict[str, Any]] = []
            checked: list[tuple[str, list[str]]] = []
            total_bytes = 0
            # Tracks not even read (all checked recently), and tracks
            # missing lyrics that only have plain ones.
            tally = {'skipped': 0, 'plain_only': 0}
            for index, entry in enumerate(entries, start=1):
                if self._stop.is_set():
                    self.db.set_state(run_id, STATE_CANCELLED)
                    self._publish()
                    return
                stored = str(entry['file'])
                total_bytes += int(entry.get('size') or 0)
                self._scanned = index
                self._publish(throttle=True)
                if options.replace_audio_deemix:
                    jobs.append({
                        'file': stored,
                        'categories': ['audio'],
                        'size': int(entry.get('size') or 0),
                        'title': str(entry.get('title') or ''),
                        'artist': str(entry.get('artist') or ''),
                    })
                    continue
                if CATEGORY_ISRC in options.categories:
                    jobs.extend(self._isrc_jobs(entry, checks, options, tally))
                    continue
                if CATEGORY_ACOUSTID in options.categories:
                    jobs.extend(
                        self._isrc_jobs(
                            entry,
                            checks,
                            options,
                            tally,
                            category=CATEGORY_ACOUSTID,
                        )
                    )
                    continue
                if CATEGORY_REPLAYGAIN in options.categories:
                    jobs.extend(
                        self._replaygain_jobs(
                            entry, ctx, checks, options, tally, checked
                        )
                    )
                    continue
                if videos is not None:
                    jobs.extend(
                        self._video_jobs(entry, checks, options, tally, videos)
                    )
                    continue
                due = self._categories_due(
                    checks.get(stored) or {},
                    options.recheck_days,
                    synced_only=synced_only,
                )
                if not due:
                    # Every category was looked at recently: don't even
                    # read the file.
                    tally['skipped'] += 1
                    continue
                full = resolve_track(stored, ctx)
                if full is None:
                    continue
                behind = set(
                    track_findings(
                        entry,
                        full,
                        artwork_min_px=options.artwork_min_px,
                        synced_only=synced_only,
                    )
                )
                found = [name for name in CATEGORIES if name in due & behind]
                # Looking and finding nothing counts as a check, so the
                # next scan doesn't read this file again for those.
                clean = sorted(due - behind)
                if clean:
                    checked.append((
                        stored,
                        [check_key(n, synced_only) for n in clean],
                    ))
                if (
                    synced_only
                    and CATEGORY_LYRICS in found
                    and read_track_lyrics(full, raw=True).get('plain')
                ):
                    tally['plain_only'] += 1
                if found:
                    jobs.append({
                        'file': stored,
                        'categories': found,
                        'size': int(entry.get('size') or 0),
                        'title': str(entry.get('title') or ''),
                        'artist': str(entry.get('artist') or ''),
                    })
            self.db.record_checks(checked, app_version=self.deps.version)
            self.db.add_jobs(run_id, jobs)
            self.db.set_totals(run_id, len(entries), total_bytes)
            self.db.set_summary(
                run_id, _summarize(jobs, tally['skipped'], tally['plain_only'])
            )
            self.db.set_state(run_id, STATE_READY)
            if options.start_after_scan and jobs and not queue_pause.paused:
                # "Scan, then upgrade": the chosen categories, at once.
                self.db.set_categories(run_id, list(options.categories))
                self._begin(run_id, options)
                return
        except Exception as exc:
            logger.opt(exception=True).error('Library upgrade scan failed')
            self._scan_error = (run_id, str(exc)[:200] or type(exc).__name__)
            self.db.set_state(run_id, STATE_CANCELLED)
        self._publish()

    def _isrc_jobs(
        self,
        entry: dict[str, Any],
        checks: dict[str, Any],
        options: UpgradeOptions,
        tally: dict[str, int],
        category: str = CATEGORY_ISRC,
    ) -> list[dict[str, Any]]:
        """An ISRC (or AcoustID) scan's job for *entry* (none or one).
        Only the tag the listing already read: no file is opened, nothing
        else looked for."""

        if isrc_mod.normalize(entry.get('isrc')):
            return []
        stored = str(entry['file'])
        if check_is_fresh(
            (checks.get(stored) or {}).get(category),
            app_version=self.deps.version,
            max_age_days=options.recheck_days,
        ):
            # Looked up recently and nothing sure was found.
            tally['skipped'] += 1
            return []
        return [
            {
                'file': stored,
                'categories': [category],
                'size': int(entry.get('size') or 0),
                'title': str(entry.get('title') or ''),
                'artist': str(entry.get('artist') or ''),
            }
        ]

    def _replaygain_jobs(
        self,
        entry: dict[str, Any],
        ctx: LibraryContext,
        checks: dict[str, Any],
        options: UpgradeOptions,
        tally: dict[str, int],
        checked: list[tuple[str, list[str]]],
    ) -> list[dict[str, Any]]:
        """A ReplayGain scan's job for *entry* (none or one): a file in a
        format the tags go into, without a track gain. Only its tags are
        read; the measuring waits for the run."""

        stored = str(entry['file'])
        if check_is_fresh(
            (checks.get(stored) or {}).get(CATEGORY_REPLAYGAIN),
            app_version=self.deps.version,
            max_age_days=options.recheck_days,
        ):
            # Found tagged, or silent, recently: not even read.
            tally['skipped'] += 1
            return []
        full = resolve_track(stored, ctx)
        if full is None or not replaygain_mod.supported(full):
            return []
        if replaygain_mod.has_track_gain(full):
            # Looking and finding it tagged is a check like any other.
            checked.append((stored, [CATEGORY_REPLAYGAIN]))
            return []
        return [
            {
                'file': stored,
                'categories': [CATEGORY_REPLAYGAIN],
                'size': int(entry.get('size') or 0),
                'title': str(entry.get('title') or ''),
                'artist': str(entry.get('artist') or ''),
            }
        ]

    def _video_state(
        self, entries: list[dict[str, Any]], options: UpgradeOptions
    ) -> Optional[tuple[dict[str, dict[str, str]], set[str], list[str]]]:
        """For a music video scan: the songs that have a video (and the
        video each has), the
        songs one was found for (none for a check of the saved ones),
        and the artists a lookup is limited to (``music_video_artists``;
        none = every artist). ``None`` for any other scan. Read once, not per track, from the whole library
        (*entries*). The found videos of songs that left it, or that no
        artist on the list has, are dropped first: neither step takes
        them, and a later lookup asks again once their artist is listed."""

        if not set(options.categories) & {
            *_VIDEO_CATEGORIES,
            *_SAVED_VIDEO_RUNS,
            CATEGORY_VIDEO_LIVE,
        }:
            return None
        store = self.deps.music_videos
        if store is None:
            raise RuntimeError('Music videos are not available')
        settings = self.deps.settings() or {}
        only = music_video.clean_artists(settings.get('music_video_artists'))
        if CATEGORY_VIDEO_LIVE in options.categories:
            return self._live_state(store, settings, only)
        if set(options.categories) & set(_SAVED_VIDEO_RUNS):
            saved = {row['file']: row for row in store.all()}
            return saved, set(), only
        store.prune_finds({
            str(entry['file'])
            for entry in entries
            if music_video.artist_wanted(only, entry)
        })
        have = {row['file']: row for row in store.all()}
        found = {row['file'] for row in store.finds()}
        return have, found, only

    @staticmethod
    def _live_state(
        store: music_video.MusicVideos,
        settings: dict[str, Any],
        only: list[str],
    ) -> tuple[dict[str, dict[str, str]], set[str], list[str]]:
        """For a look for more live videos: the songs that have a video,
        the ones of them with enough live videos already, and the artists
        it is limited to. No song at all while the switch is off or no
        artist is listed (``music_video_more_live`` only ever looks for
        the artists named)."""

        if not settings.get('music_video_more_live') or not only:
            return {}, set(), only
        have = {row['file']: row for row in store.all()}
        extras: dict[str, list[dict[str, str]]] = {}
        for row in store.all_extras():
            extras.setdefault(row['file'], []).append(row)
        full = {
            file
            for file, row in have.items()
            if _live_count(row, extras.get(file, ()))
            >= music_video.MAX_LIVE_VIDEOS
        }
        return have, full, only

    def _live_jobs(
        self,
        entry: dict[str, Any],
        checks: dict[str, Any],
        options: UpgradeOptions,
        tally: dict[str, int],
        videos: tuple[dict[str, dict[str, str]], set[str], list[str]],
    ) -> list[dict[str, Any]]:
        """A look for more live videos' job for *entry*: a song that has
        its video, has room for another live one, is by a listed artist,
        is no live recording itself and wasn't looked at recently - up to
        :data:`LIVE_BATCH` songs a scan."""

        stored = str(entry['file'])
        have, full, only = videos
        if stored not in have or stored in full:
            return []
        if not music_video.artist_wanted(only, entry):
            return []
        if music_video.is_live_song(entry.get('title'), [entry.get('artist')]):
            return []
        if check_is_fresh(
            (checks.get(stored) or {}).get(CHECK_VIDEO_LIVE),
            app_version=self.deps.version,
            max_age_days=options.recheck_days,
        ):
            tally['skipped'] += 1
            return []
        if tally.get('live', 0) >= LIVE_BATCH:
            return []
        tally['live'] = tally.get('live', 0) + 1
        return [
            {
                'file': stored,
                'categories': [CATEGORY_VIDEO_LIVE],
                'size': int(entry.get('size') or 0),
                'title': str(entry.get('title') or ''),
                'artist': str(entry.get('artist') or ''),
            }
        ]

    def _official_beside(
        self,
        entry: dict[str, Any],
        saved: dict[str, str],
        options: UpgradeOptions,
    ) -> bool:
        """Whether the song *entry*, with the video *saved*, still has
        its official video to come: its video is a live one and it is no
        live recording itself (:func:`music_video.official_beside`); a
        lookup also needs ``music_video_add_official`` on, a download of
        one found while it was on does not."""

        if not music_video.official_beside(saved, entry):
            return False
        if CATEGORY_VIDEO_LOOKUP not in options.categories:
            return True
        return bool(
            (self.deps.settings() or {}).get('music_video_add_official')
        )

    def _video_files_missing(self, run: str, video: str) -> bool:
        """For the files run: the saved *video* has no .nfo beside it."""

        if run != CATEGORY_VIDEO_FILES:
            return False
        path = resolve_library_video(video, self.deps.context())
        if path is None:
            return False
        return not music_video_files.sidecars(path)[0].exists()

    def _video_jobs(
        self,
        entry: dict[str, Any],
        checks: dict[str, Any],
        options: UpgradeOptions,
        tally: dict[str, int],
        videos: tuple[dict[str, dict[str, str]], set[str], list[str]],
    ) -> list[dict[str, Any]]:
        """A music video scan's job for *entry* (none or one). The lookup
        takes a song with no video, none found yet, by one of the artists
        it is limited to, and not asked about recently; the download
        takes a song a video was found for; the check takes a song with
        a saved video not checked recently; the files run, too, a video
        that has no .nfo (saved since, while they were turned off). A
        song whose only video is a live one is looked up again for its
        official video with ``music_video_add_official`` on, and that
        video, once found, is downloaded (:meth:`_official_beside`). No
        file is opened and nobody is asked: that waits for the run."""

        if CATEGORY_VIDEO_LIVE in options.categories:
            return self._live_jobs(entry, checks, options, tally, videos)
        stored = str(entry['file'])
        have, found, only = videos
        saved_run = next(
            (c for c in _SAVED_VIDEO_RUNS if c in options.categories), ''
        )
        if saved_run:
            if stored not in have:
                return []
            if check_is_fresh(
                (checks.get(stored) or {}).get(check_key(saved_run)),
                app_version=self.deps.version,
                max_age_days=options.recheck_days,
            ) and not self._video_files_missing(
                saved_run, have[stored]['video']
            ):
                tally['skipped'] += 1
                return []
            category = saved_run
        elif stored in have and not self._official_beside(
            entry, have[stored], options
        ):
            return []
        elif CATEGORY_VIDEO_LOOKUP in options.categories:
            if stored in found:
                # On the list already, waiting to be picked.
                return []
            if not music_video.artist_wanted(only, entry):
                return []
            if check_is_fresh(
                (checks.get(stored) or {}).get(
                    CHECK_VIDEO_OFFICIAL if stored in have else CHECK_VIDEO
                ),
                app_version=self.deps.version,
                max_age_days=options.recheck_days,
            ):
                # Asked recently: no video, or one YouTube won't give.
                tally['skipped'] += 1
                return []
            category = CATEGORY_VIDEO_LOOKUP
        elif stored in found:
            category = CATEGORY_VIDEO
        else:
            return []
        return [
            {
                'file': stored,
                'categories': [category],
                'size': int(entry.get('size') or 0),
                'title': str(entry.get('title') or ''),
                'artist': str(entry.get('artist') or ''),
            }
        ]

    def _categories_due(
        self,
        track_checks: dict[str, Any],
        recheck_days: int,
        *,
        synced_only: bool = False,
    ) -> set[str]:
        """Categories this track hasn't had looked at recently.

        Kept per category: repairing a track's artwork says nothing
        about whether anyone ever went looking for its lyrics, so a
        later run for another category must still consider it. With
        *synced_only*, only a lyrics check made that way counts.
        """

        return {
            name
            for name in CATEGORIES
            if not check_is_fresh(
                track_checks.get(check_key(name, synced_only)),
                app_version=self.deps.version,
                max_age_days=recheck_days,
            )
        }

    @staticmethod
    def _summary_for(run: dict[str, Any]) -> dict[str, Any]:
        stored = run.get('summary') or {}
        return {
            'categories': stored.get('categories') or {},
            'category_bytes': stored.get('category_bytes') or {},
            'tracks': int(stored.get('tracks') or 0),
            'recently_checked': int(stored.get('recently_checked') or 0),
            'plain_lyrics_only': int(stored.get('plain_lyrics_only') or 0),
            'library_tracks': int(run['total_tracks'] or 0),
            'library_bytes': int(run['total_bytes'] or 0),
        }

    def scan_summary(self) -> dict[str, Any]:
        """Per-category counts for the finished scan of the latest run."""

        run = self.db.latest_run()
        if run is None:
            return {'categories': {}, 'category_bytes': {}, 'tracks': 0}
        return self._summary_for(run)

    # -- running --
    def start(self, categories: tuple[str, ...]) -> dict[str, Any]:
        if queue_pause.paused:
            raise RuntimeError('Resume the global queue before upgrading')
        with self._lock:
            if self.busy():
                raise RuntimeError('A library upgrade is already running')
            run = self.db.latest_run()
            if run is None or run['state'] not in {
                STATE_READY,
                STATE_PAUSED,
            }:
                raise RuntimeError('Scan the library before upgrading it')
            run_id = int(run['id'])
            scanned = options_from(run['options'])
            if (
                ISRC_LOOKUP_ONLY in scanned.categories
                and CATEGORY_ISRC in categories
            ):
                # A "look up only" scan never turns into a writing run.
                categories = (CATEGORY_ISRC, ISRC_LOOKUP_ONLY)
            if (
                ACOUSTID_LOOKUP_ONLY in scanned.categories
                and CATEGORY_ACOUSTID in categories
            ):
                categories = (CATEGORY_ACOUSTID, ACOUSTID_LOOKUP_ONLY)
            # Remembered so a resume after a restart runs the same
            # categories the user picked, not everything the scan found.
            self.db.set_categories(run_id, list(categories))
            options = replace(scanned, categories=categories)
            self._begin(run_id, options)
        return self.status()

    def _begin(self, run_id: int, options: UpgradeOptions) -> None:
        self._cancelled = False
        self._finalization_error = ''
        self._pause_reason = ''
        self._strikes = 0
        self._stop.clear()
        self.db.requeue_running(run_id)
        self.db.set_state(run_id, STATE_RUNNING)
        self._worker = threading.Thread(
            target=self._run,
            args=(run_id, options),
            name='downtify-upgrade',
            daemon=True,
        )
        self._worker.start()

    def _run(self, run_id: int, options: UpgradeOptions) -> None:
        wanted = set(options.categories)
        while not self._stop.is_set():
            job = self.db.take_next(run_id)
            if job is None:
                if options.replace_audio_deemix and 'audio' in wanted:
                    try:
                        completed = self.deps.audio_replacement.finalize(
                            run_id, self._stop.is_set
                        )
                        for receipt in completed or []:
                            detail = (
                                'Deemix imported; old copy removed'
                                if receipt['source_deleted']
                                else 'Deemix imported; original kept'
                            )
                            self.db.finish_job(
                                run_id,
                                receipt['old_file'],
                                JOB_DONE,
                                detail=detail,
                                changed=['audio'],
                            )
                    except Exception as exc:
                        self._finalization_error = str(exc)[:200]
                        self.db.set_state(
                            run_id,
                            STATE_CANCELLED
                            if self._cancelled
                            else STATE_PAUSED,
                        )
                        break
                self.db.set_state(run_id, STATE_DONE)
                break
            stored = str(job['file'])
            todo = [name for name in job['categories'] if name in wanted]
            if not todo:
                self.db.finish_job(
                    run_id, stored, JOB_SKIPPED, detail='Not selected'
                )
                continue
            self._process(run_id, stored, options, todo)
            self._publish(throttle=True)
        else:
            state = STATE_CANCELLED if self._cancelled else STATE_PAUSED
            self.db.requeue_running(run_id)
            self.db.set_state(run_id, state)
        self._publish()

    def _kept_by_hand(self, stored: str) -> bool:
        """Whether *stored*'s audio was replaced by hand: through
        Replace audio, or swapped on disk since Downtify wrote it (which
        is then remembered as such)."""

        hand = self.deps.hand_replaced
        if hand is not None and hand.protected(stored):
            return True
        sources = self.deps.download_sources
        if sources is None:
            return False
        try:
            full = resolve_track(stored, self.deps.context())
            if full is None or not sources.replaced_on_disk(stored, full):
                return False
            if hand is not None:
                hand.mark(stored, 'disk')
            sources.reject_file_source(stored)
        except Exception:
            logger.opt(exception=True).debug(
                'Hand-replaced check failed for {}', stored
            )
            return False
        return True

    def _process(
        self,
        run_id: int,
        stored: str,
        options: UpgradeOptions,
        todo: list[str],
    ) -> None:
        def on_stage(stage: str) -> None:
            self.db.set_stage(run_id, stored, stage)

        if 'audio' in todo and self._kept_by_hand(stored):
            # Audio an admin picked by hand isn't swapped for a match.
            todo = [name for name in todo if name != 'audio']
            if not todo:
                self.db.finish_job(
                    run_id,
                    stored,
                    JOB_SKIPPED,
                    detail='Audio replaced by hand; kept',
                )
                return

        try:
            if 'audio' in todo:
                if (
                    not options.replace_audio_deemix
                    or self.deps.audio_replacement is None
                ):
                    raise ValueError(
                        'Audio replacement was not enabled for this scan'
                    )
                outcome = self.deps.audio_replacement.prepare(
                    stored, options, run_id, on_stage
                )
            else:
                outcome = upgrade_track(
                    stored,
                    deps=self.deps,
                    options=UpgradeOptions(
                        # The look-up-only marker rides along: it is no
                        # job's category, so *todo* never has it.
                        categories=tuple(todo)
                        + tuple(
                            name
                            for name in options.categories
                            if name in _LOOKUP_ONLY
                        ),
                        artwork_min_px=options.artwork_min_px,
                        artwork_source=options.artwork_source,
                        recheck_days=options.recheck_days,
                    ),
                    on_stage=on_stage,
                )
        except PauseUpgrade as pause:
            # The track stays "running": the run's exit puts it back in
            # the queue, for when the run is resumed.
            self._pause_with(str(pause))
            return
        except Exception as exc:
            logger.opt(exception=True).warning(
                'Library upgrade: {} failed', stored
            )
            outcome = UpgradeOutcome(JOB_FAILED, str(exc)[:200])

        self.db.finish_job(
            run_id,
            stored,
            outcome.status,
            detail=outcome.detail,
            changed=outcome.changed,
        )
        self._strikes = self._strikes + 1 if outcome.strike else 0
        if self._strikes >= VIDEO_MAX_STRIKES:
            self._pause_with(
                f'Paused after {self._strikes} failures in a row: '
                f'{outcome.detail}'
            )
        if outcome.status != JOB_FAILED and outcome.checked:
            # Only the categories this run actually looked at: the rest
            # stay due, so a later run for them still considers the
            # track.
            synced_only = bool(self.deps.settings().get('lyrics_synced_only'))
            self.db.record_check(
                stored,
                list(outcome.checks)
                or [check_key(name, synced_only) for name in todo],
                app_version=self.deps.version,
                artwork_px=outcome.artwork_px,
                artwork_source=outcome.artwork_source,
            )
        if outcome.asked and self.video_lookup_gap > 0:
            # Cut short by a pause or a stop.
            self._stop.wait(self.video_lookup_gap)

    def _pause_with(self, reason: str) -> None:
        """Pause the run from the inside, and say why."""

        logger.warning('Library upgrade paused: {}', reason)
        self._pause_reason = reason[:300]
        self._cancelled = False
        self._stop.set()

    def pause(self) -> dict[str, Any]:
        self._cancelled = False
        self._stop.set()
        return self.status()

    def cancel(self) -> dict[str, Any]:
        run = self.db.latest_run()
        self._cancelled = True
        self._stop.set()
        if run is not None and not self.busy():
            self.db.set_state(int(run['id']), STATE_CANCELLED)
        return self.status()

    def resume(self) -> dict[str, Any]:
        run = self.db.latest_run()
        if run is None or run['state'] != STATE_PAUSED:
            raise RuntimeError('Nothing to resume')
        return self.start(normalize_categories(run['categories']))

    def resume_after_restart(self) -> None:
        """Pick a run back up when the process died mid-upgrade."""

        run = self.db.latest_run()
        if run is None:
            return
        run_id = int(run['id'])
        if run['state'] == STATE_SCANNING:
            # A half-finished scan can't be trusted; drop it.
            self.db.delete_run_jobs(run_id)
            self.db.set_state(run_id, STATE_CANCELLED)
            return
        if run['state'] != STATE_RUNNING:
            return
        requeued = self.db.requeue_running(run_id)
        if queue_pause.paused:
            self.db.set_state(run_id, STATE_PAUSED)
            return
        options = replace(
            options_from(run['options']),
            categories=normalize_categories(run['categories']),
        )
        logger.info(
            'Library upgrade: resuming run {} ({} track(s) re-queued)',
            run_id,
            requeued,
        )
        with self._lock:
            self._begin(run_id, options)
