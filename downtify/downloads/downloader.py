"""Download a track from YouTube and tag it with the chosen metadata."""

from __future__ import annotations

import base64
import contextlib
import errno
import functools
import math
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, NamedTuple, Optional

import httpx
import yt_dlp
from loguru import logger
from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import (
    APIC,
    ID3,
    TALB,
    TCMP,
    TCON,
    TDRC,
    TIT2,
    TPE1,
    TPE2,
    TPOS,
    TRCK,
    TXXX,
)
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis
from yt_dlp.postprocessor.ffmpeg import FFmpegExtractAudioPP
from yt_dlp.utils import PostProcessingError, float_or_none

from downtify.downloads.download_sources import track_keys
from downtify.downloads.log import (
    OUTCOME_COMPLETED,
    OUTCOME_FAILED,
    OUTCOME_SKIPPED,
)
from downtify.downloads.naming import sanitize_file_name
from downtify.downloads.policy import DownloadPolicyBlocked
from downtify.library import name_index as library_name_index
from downtify.library import user_folders
from downtify.library.catalog import UPGRADE_STAGING_MARKER
from downtify.library.name_index import AUDIO_EXTENSIONS
from downtify.library.paths import (
    library_stored_path,
    locate_library_file,
    slskd_dir_from_downloader,
)
from downtify.metadata import deezer as deezer_mod
from downtify.metadata import isrc as isrc_mod
from downtify.metadata import spotify as spotify_mod
from downtify.metadata.itunes import fetch_genre as _fetch_itunes_genre
from downtify.monitor.release_files import matches_release
from downtify.playlists.m3u import sanitize_playlist_name
from downtify.sources.deemix import download_from_deemix, normalize_settings
from downtify.sources.providers import (
    cover_resolution,
    enrich_from_match,
    excluded_source,
    excluding_sources,
    find_match,
    find_match_for_video,
    find_match_soundcloud,
    find_match_youtube_only,
    parse_soundcloud_url,
    soundcloud_track_url,
)
from downtify.sources.quality_ladder import (
    effective_ladder,
)
from downtify.sources.slskd import (
    SlskdPool,
    download_from_slskd,
    normalize_slskd_quality,
)
from downtify.sources.slskd import take_miss as take_slskd_miss
from downtify.sources.ytdlp import health as ytdlp_health
from downtify.sources.ytdlp import runtime as ytdlp_runtime
from downtify.sources.ytdlp.cookie_refresh import note_ytdlp_message
from downtify.sources.ytdlp.cookies import CookiesStore, private_cookiefile
from downtify.sources.ytdlp.folder import YtdlpFolder
from downtify.library import album_covers
from downtify.tagging import cover_sources, cover_variants
from downtify.tagging import lyrics as lyrics_mod
from downtify.tagging import replaygain as replaygain_mod
from downtify.tagging.album_artist import VARIOUS_ARTISTS, filing_artist
from downtify.tagging.content_advisory import (
    ADVISORY_EXPLICIT,
    ADVISORY_TAG,
    MP4_ADVISORY_ATOM,
)
from downtify.tagging.cover_art import extract_embedded_cover
from downtify.tagging.image_size import image_short_side
from downtify.upgrade.audio_formats import (
    avoided,
    extensions_of,
    normalize_formats,
)
from downtify.upgrade.audio_quality import (
    at_least_as_good,
    describe_quality,
    probe_quality,
)

# Extensions that count as "this song is already downloaded". Deliberately
# excludes sidecars written next to the audio (.lrc, cover.jpg, .m3u) so a
# leftover lyrics file can never stand in for a missing track.
_AUDIO_EXTENSIONS = AUDIO_EXTENSIONS


def _has_audio_bytes(path: Path) -> bool:
    """Whether *path* is a file with something in it: an empty file an
    interrupted download left is not the song."""

    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _valid_imported_audio(path: Path) -> bool:
    """Whether *path* is non-empty audio that Mutagen can inspect."""

    try:
        if not path.is_file() or path.stat().st_size <= 0:
            return False
        audio = MutagenFile(path)
        return audio is not None and float(audio.info.length) > 0
    except Exception:
        return False


# ``(percent, message, provider)`` — ``provider`` is the audio source
# handling the download (``'slskd'``, ``'youtube-music'``, ``'youtube'``,
# ``'soundcloud'``, ``'deemix'``), shown next to each queue row.
ProgressCallback = Callable[[float, str, Optional[str]], None]

AUDIO_PROVIDERS = (
    'youtube-music',
    'youtube',
    'soundcloud',
    'slskd',
    'deemix',
)


class NoAudioMatchError(RuntimeError):
    """No enabled audio provider found a source for the song."""


#: Songs longer than this are refused before any download: mixes and
#: hour-long uploads are never what a library track should be. Episodes
#: never reach this check (see ``podcasts.download_episode``). The
#: setting ``max_track_duration_seconds`` (Settings → Downloads) moves
#: this bound, for downloads and streams alike; ``0`` means no limit.
MAX_TRACK_DURATION_SECONDS = 600


class TrackTooLongError(RuntimeError):
    """The song's known duration is past the duration limit."""


def describe_duration(seconds: float) -> str:
    """``90`` → ``"90 seconds"``, ``600`` → ``"10 minutes"``."""

    if seconds >= 90:
        return f'{seconds / 60:.0f} minutes'
    return f'{seconds:.0f} seconds'


def reject_overlong_song(
    song: dict[str, Any], max_seconds: Optional[int] = None
) -> None:
    """Raise :class:`TrackTooLongError` when *song* is too long to take.

    Unknown durations (missing or ``0``) pass: with nothing to judge by
    the download goes ahead. So does everything when *max_seconds* is
    ``0`` (no limit); ``None`` keeps the default bound.
    """

    limit = MAX_TRACK_DURATION_SECONDS if max_seconds is None else max_seconds
    try:
        duration = float(song.get('duration') or 0)
    except (TypeError, ValueError):
        return
    if limit and duration > limit:
        name = song.get('name') or 'This track'
        raise TrackTooLongError(
            f'"{name}" is {describe_duration(duration)} long; '
            f'tracks over {describe_duration(limit)} are not downloaded'
        )


# Upper bound of the "Parallel downloads" setting (see api.py's clamp).
MAX_PARALLEL_DOWNLOADS = 30

# A download holds a thread for its whole run (yt-dlp + ffmpeg, often
# minutes). Running them on asyncio's default executor — only
# min(32, cpu_count + 4) threads, e.g. 6 on a 2-core NAS — silently capped
# "Parallel downloads" below the chosen value and left every
# `asyncio.to_thread()` call (M3U writes, Monitor DB queries, playlist
# fetches) queued behind in-flight downloads. Idle threads are cheap; the
# download semaphore still bounds how many actually run. The extra room
# covers Playlist Monitor sweeps, which download outside that semaphore.
DOWNLOAD_EXECUTOR = ThreadPoolExecutor(
    max_workers=MAX_PARALLEL_DOWNLOADS + 8,
    thread_name_prefix='downtify-download',
)

# Downtify format name → yt-dlp ExtractAudio codec name. yt-dlp calls Ogg
# Vorbis "vorbis" (output extension .ogg); passing "ogg" crashes the
# conversion with KeyError: 'ogg'.
_YTDLP_AUDIO_CODECS = {'ogg': 'vorbis'}

# yt-dlp codec → the source codec it stream-copies instead of encoding.
_COPYABLE_SOURCE_CODECS = {'m4a': 'aac', 'opus': 'opus', 'vorbis': 'vorbis'}

# A same-codec source within this fraction of the chosen bitrate is kept
# as a lossless stream copy rather than re-encoded to the same bitrate.
_BITRATE_COPY_TOLERANCE = 0.1

#: The yt-dlp format choice for each original YouTube audio a download
#: can keep, in order of preference: Opus, then AAC (``.m4a``).
_ORIGINAL_CHOICES = (
    ('opus', 'bestaudio[acodec=opus]'),
    ('m4a', 'bestaudio[ext=m4a]'),
)

#: ffprobe codec -> the format a kept original is filed as (for the
#: formats to avoid).
_ORIGINAL_CODEC_FORMATS = {'opus': 'opus', 'aac': 'm4a', 'vorbis': 'ogg'}


def youtube_original_spec(avoid_formats: Iterable[str]) -> Optional[str]:
    """The yt-dlp format spec that keeps YouTube's original audio (the
    ``keep_youtube_original`` setting): Opus first, then AAC, then
    whatever is best - leaving out the originals in *avoid_formats*.
    ``None`` when both are avoided: the download then converts to the
    chosen format, as with the setting off."""

    avoid = {str(fmt).strip().lower() for fmt in avoid_formats or ()}
    choices = [spec for fmt, spec in _ORIGINAL_CHOICES if fmt not in avoid]
    if not choices:
        return None
    return '/'.join([*choices, 'bestaudio', 'best'])


def _audio_bit_rate(metadata: dict[str, Any]) -> Optional[float]:
    """Audio bitrate (bits/s) from an ``ffprobe -show_streams -show_format``
    JSON object, or ``None`` when it can't be told.

    The audio stream's own ``bit_rate`` wins. WebM/Ogg streams don't carry
    one, so the container's ``bit_rate`` is used instead — but only for an
    audio-only file, where it isn't inflated by a video stream.
    """

    streams = metadata.get('streams') or []
    audio = [s for s in streams if s.get('codec_type') == 'audio']
    if not audio:
        return None
    for value in (
        audio[0].get('bit_rate'),
        (metadata.get('format') or {}).get('bit_rate')
        if len(audio) == len(streams)
        else None,
    ):
        try:
            if value is not None and float(value) > 0:
                return float(value)
        except (TypeError, ValueError):
            continue
    return None


#: What yt-dlp's audio extraction says when ffprobe finds no audio stream
#: in the downloaded file: YouTube served bytes no audio tool can read.
_UNREADABLE_AUDIO = 'unable to obtain file audio codec'
#: How many unreadable formats one download skips before it gives up.
_UNREADABLE_RETRIES = 3

# How often a download is retried after YouTube's transient "The page
# needs to be reloaded" answer, waiting the backoff times the attempt.
_PAGE_RELOAD_RETRIES = 4
_PAGE_RELOAD_BACKOFF_SECONDS = 5.0


def _is_page_reload_error(exc: BaseException) -> bool:
    """Whether *exc* is YouTube's transient "The page needs to be
    reloaded" answer, worth retrying the download for."""

    return 'page needs to be reloaded' in str(exc).lower()


class _UnreadableFormat(Exception):
    """The downloaded format turned out unreadable (see
    :data:`_UNREADABLE_AUDIO`) or damaged (see :func:`_damaged_source`);
    *path* is the file it left, *cause* what yt-dlp (or the check)
    raised, *problem* what the log says about the format."""

    def __init__(
        self,
        format_id: str,
        path: Optional[Path],
        cause: BaseException,
        problem: str = 'is not readable audio',
    ) -> None:
        super().__init__(str(cause))
        self.format_id = format_id
        self.path = path
        self.cause = cause
        self.problem = problem


def _without_format(spec: str, format_id: str) -> str:
    """yt-dlp format *spec* with *format_id* left out of each choice.

    The id is quoted: unquoted, yt-dlp reads ``774`` as a number, and the
    filter then leaves the format in."""

    format_id = format_id.replace("'", '')
    return '/'.join(
        f"{choice}[format_id!='{format_id}']" for choice in spec.split('/')
    )


def _discard_unreadable(path: Optional[Path], target_dir: Path) -> None:
    """Remove an unreadable (or damaged) download from *target_dir*, so
    the library doesn't list a file that can't be played."""

    if path is None or path.parent.resolve() != target_dir.resolve():
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.opt(exception=True).warning(
            'Could not remove unreadable download {}', path
        )


class _ExtractAudioPP(FFmpegExtractAudioPP):
    """yt-dlp's audio extraction, honoring the chosen bitrate.

    yt-dlp stream-copies instead of encoding whenever the downloaded
    stream already has the target codec (an AAC source for M4A, Opus for
    OPUS), silently ignoring ``preferredquality``. YouTube's AAC stream is
    ~128 kbps, so M4A came out at 128 kbps whatever bitrate was chosen.

    The copy is kept only when the source is already at the chosen bitrate
    (within :data:`_BITRATE_COPY_TOLERANCE`) or its bitrate is unknown.
    Otherwise the source codec is reported under a non-matching name, which
    sends yt-dlp's ``run()`` down its regular encode path — same encoder
    choice, bitrate arguments and temp-file handling as any other format.

    With *copy_only* (``keep_youtube_original``) the downloaded stream is
    kept as it is - stream-copied into its codec's own container, Opus as
    ``.opus``, AAC as ``.m4a`` - and *audio_format* at *bitrate_kbps* is
    only what a stream in one of the formats to *avoid* is converted to.
    """

    def __init__(
        self,
        downloader: Any,
        audio_format: str,
        bitrate_kbps: str,
        verify: bool = False,
        report: Optional[Callable[[float, str], None]] = None,
        copy_only: bool = False,
        avoid: Iterable[str] = (),
    ) -> None:
        # Decode the downloaded stream once before converting it
        # (``verify_downloaded_audio``); *report* tells the queue.
        self._verify = verify
        self._report = report
        self._copy_only = bool(copy_only)
        self._avoid = frozenset(avoid)
        self._fallback = (
            _YTDLP_AUDIO_CODECS.get(audio_format, audio_format),
            bitrate_kbps,
        )
        codec, bitrate = ('best', '') if copy_only else self._fallback
        super().__init__(
            downloader, preferredcodec=codec, preferredquality=bitrate
        )
        self._set_target(codec, bitrate)
        # The file this step leaves behind, once it has run.
        self.written: Optional[Path] = None
        # The yt-dlp format it came from ('' when yt-dlp didn't say).
        self.format_id = ''
        # ``(format_id, file)`` when ffprobe found no audio in the
        # download (see :data:`_UNREADABLE_AUDIO`).
        self.unreadable: Optional[tuple[str, Optional[Path]]] = None
        # ``(format_id, file, what decoding found)`` when the download
        # decoded damaged (see :func:`_damaged_source`).
        self.damaged: Optional[tuple[str, Path, str]] = None

    def _set_target(self, codec: str, bitrate_kbps: str) -> None:
        """Convert to *codec* at *bitrate_kbps* (``'best'``, ``''``: keep
        the stream)."""

        self._codec = codec
        self.mapping = codec
        self._preferredquality = float_or_none(bitrate_kbps)
        try:
            self._bitrate_bps = float(bitrate_kbps) * 1000
        except (TypeError, ValueError):
            self._bitrate_bps = None

    def _convert_if_avoided(self, information: dict[str, Any]) -> None:
        """With *copy_only*: convert to the chosen format after all when
        the downloaded stream is in a format to avoid (YouTube had none
        of the preferred originals)."""

        source = information.get('filepath')
        if not (self._copy_only and self._avoid and source):
            return
        codec = self.get_audio_codec(source)
        kept = _ORIGINAL_CODEC_FORMATS.get(str(codec or ''))
        if kept not in self._avoid:
            return
        logger.info(
            'The original YouTube audio is {}, a format to avoid; '
            'converting it to {}',
            kept,
            self._fallback[0],
        )
        self._copy_only = False
        self._set_target(*self._fallback)

    def run(self, information: dict[str, Any]) -> tuple[list, dict]:
        self.format_id = str(information.get('format_id') or '')
        if self._verify:
            # The downloaded stream, before any conversion: transcoding a
            # damaged one hides the damage in a clean-looking file.
            self._check_source(information)
        self._convert_if_avoided(information)
        try:
            files, information = super().run(information)
            # yt-dlp keeps a file already in a common audio format (M4A,
            # Opus...) with "Original" without asking ffprobe: ask here.
            path = information.get('filepath')
            if not files and path and self.get_audio_codec(path) is None:
                raise PostProcessingError(
                    f'WARNING: {_UNREADABLE_AUDIO} with ffprobe'
                )
        except PostProcessingError as exc:
            if _UNREADABLE_AUDIO in str(exc):
                source = information.get('filepath')
                self.unreadable = (
                    str(information.get('format_id') or ''),
                    Path(source) if source else None,
                )
            raise
        if information.get('filepath'):
            self.written = Path(information['filepath'])
        return files, information

    def _check_source(self, information: dict[str, Any]) -> None:
        """Raise :class:`PostProcessingError` (and remember why in
        :attr:`damaged`) when the downloaded stream decodes damaged."""

        source = information.get('filepath')
        path = Path(source) if source else None
        self._tell(96.0, 'Checking audio')
        summary = _damaged_source(
            path, self.format_id, _non_negative(information.get('duration'))
        )
        if summary is None or path is None:
            self._tell(97.0, 'Converting')
            return
        self.damaged = (self.format_id, path, summary)
        raise PostProcessingError(f'damaged audio: {summary}')

    def _tell(self, percent: float, message: str) -> None:
        if self._report is not None:
            self._report(percent, message)

    def get_audio_codec(self, path: str) -> Optional[str]:
        codec = super().get_audio_codec(path)
        if (
            not self._bitrate_bps
            or codec is None
            or codec != _COPYABLE_SOURCE_CODECS.get(self._codec)
        ):
            return codec
        try:
            source_bps = _audio_bit_rate(self.get_metadata_object(path))
        except Exception:
            logger.opt(exception=True).debug('ffprobe bitrate read failed')
            return codec
        if source_bps is None or (
            abs(source_bps - self._bitrate_bps)
            <= self._bitrate_bps * _BITRATE_COPY_TOLERANCE
        ):
            return codec
        logger.info(
            'Re-encoding {} source at {:.0f} kbps to {:.0f} kbps {}',
            codec,
            source_bps / 1000,
            self._bitrate_bps / 1000,
            self._codec,
        )
        return f'{codec}-reencode'


# ── Decoding each download once (``verify_downloaded_audio``) ───────────

#: A download that decodes to less than the length its header states, or
#: than yt-dlp's length of the video, by more than this many seconds or
#: this share of that length (whichever is more), is damaged: YouTube
#: sometimes serves its Premium Opus stream (774) with a header saying
#: 59:29 while only 2:38 decode. Encoder padding and rounding stay far
#: below both. The check runs on the downloaded stream, before it is
#: converted: a transcode of a damaged stream decodes cleanly.
_DECODE_SHORTFALL_SECONDS = 3.0
_DECODE_SHORTFALL_SHARE = 0.1
#: ...and so is one whose decoding prints this many error lines. A clean
#: download prints none and the damaged ones thousands. A broken packet
#: costs a few lines, so a handful of stray errors (at the start or end
#: of a stream, say) don't throw away a download that plays.
_DECODE_ERROR_LIMIT = 50
#: Seconds each ffprobe or ffmpeg run of the check may take; decoding an
#: hour of audio on a slow NAS stays well inside it.
_DECODE_CHECK_TIMEOUT = 300


class _DecodedAudio(NamedTuple):
    """What decoding a download once found (see :func:`_decode_audio`)."""

    #: The length the file's header states, per ffprobe; ``None`` when it
    #: states none.
    header_seconds: Optional[float]
    #: The length that actually decoded; ``None`` when ffmpeg said none.
    decoded_seconds: Optional[float]
    #: Error lines decoding printed.
    errors: int


class _DamagedAudio(RuntimeError):
    """A download decoded to the wrong length or with many errors; the
    message says what the check found (see :func:`_decode_summary`)."""


def _falls_short(decoded_seconds: float, length: Optional[float]) -> bool:
    """Whether *decoded_seconds* is clearly less than *length* (see
    :data:`_DECODE_SHORTFALL_SECONDS`); an unknown length never is."""

    if not length:
        return False
    allowed = max(_DECODE_SHORTFALL_SECONDS, length * _DECODE_SHORTFALL_SHARE)
    return length - decoded_seconds > allowed


def _audio_damaged(
    header_seconds: Optional[float],
    decoded_seconds: Optional[float],
    errors: int,
    expected_seconds: Optional[float] = None,
) -> bool:
    """Whether a download is damaged: decoding printed at least
    :data:`_DECODE_ERROR_LIMIT` error lines, or decoded clearly less than
    its header states or than *expected_seconds* (yt-dlp's length of the
    video). Only a shortfall counts, and a length that isn't known
    (``None`` or ``0``) isn't judged."""

    if errors >= _DECODE_ERROR_LIMIT:
        return True
    if decoded_seconds is None:
        return False
    return _falls_short(decoded_seconds, header_seconds) or _falls_short(
        decoded_seconds, expected_seconds
    )


def _non_negative(value: Any) -> Optional[float]:
    """``'214.5'`` or ``214.5`` → ``214.5``; ``'N/A'``, ``None`` or a
    negative → ``None``."""

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _progress_seconds(progress: str) -> Optional[float]:
    """The output time ffmpeg's ``-progress`` report ends on - how much
    audio decoded - or ``None`` when it reported none."""

    seconds = None
    for line in progress.splitlines():
        key, _, value = line.partition('=')
        # Both are microseconds (``out_time_ms`` is misnamed).
        if key.strip() in {'out_time_us', 'out_time_ms'}:
            micros = _non_negative(value)
            if micros is not None:
                seconds = micros / 1_000_000
    return seconds


def _run_tool(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors='replace',
        timeout=_DECODE_CHECK_TIMEOUT,
        check=False,
    )


def _decode_audio(path: Path) -> _DecodedAudio:
    """Decode *path* once: the length its header states (ffprobe), the
    length that actually decodes (ffmpeg's ``-progress``) and how many
    error lines decoding printed. Raises when ffmpeg or ffprobe is
    missing or times out, or ffmpeg decoded nothing at all."""

    ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        raise RuntimeError('ffmpeg or ffprobe is not installed')
    probe = _run_tool([
        ffprobe,
        '-v',
        'error',
        '-show_entries',
        'format=duration',
        '-of',
        'default=noprint_wrappers=1:nokey=1',
        str(path),
    ])
    decode = _run_tool([
        ffmpeg,
        '-nostdin',
        '-hide_banner',
        '-nostats',
        # Every error line counts: "repeat" keeps ffmpeg from folding
        # identical ones into "Last message repeated n times".
        '-loglevel',
        'repeat+error',
        '-progress',
        'pipe:1',
        '-i',
        str(path),
        '-vn',
        '-sn',
        '-dn',
        '-f',
        'null',
        '-',
    ])
    decoded = _progress_seconds(decode.stdout)
    errors = [line for line in decode.stderr.splitlines() if line.strip()]
    if decoded is None and decode.returncode != 0:
        raise RuntimeError(
            'ffmpeg could not decode it: '
            + (errors[-1] if errors else f'exit {decode.returncode}')
        )
    header = (
        _non_negative(probe.stdout.split('\n', 1)[0])
        if probe.returncode == 0
        else None
    )
    return _DecodedAudio(header, decoded, len(errors))


def _clock(seconds: float) -> str:
    """``158.4`` → ``'2:38'``."""

    minutes, rest = divmod(int(seconds), 60)
    return f'{minutes}:{rest:02d}'


def _decode_summary(
    audio: _DecodedAudio, expected_seconds: Optional[float] = None
) -> str:
    """``'2:38 of 59:29 decoded (expected 4:42), 3 decoding errors'``."""

    parts = []
    if audio.decoded_seconds is not None:
        total = (
            f' of {_clock(audio.header_seconds)}'
            if audio.header_seconds
            else ''
        )
        expected = (
            f' (expected {_clock(expected_seconds)})'
            if expected_seconds
            else ''
        )
        parts.append(
            f'{_clock(audio.decoded_seconds)}{total} decoded{expected}'
        )
    plural = '' if audio.errors == 1 else 's'
    parts.append(f'{audio.errors} decoding error{plural}')
    return ', '.join(parts)


def can_decode_check() -> bool:
    """Whether :func:`audio_damage` can run (ffmpeg and ffprobe are
    installed)."""

    return bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))


def audio_damage(path: Path) -> str:
    """Decode the library file *path* once, with the same rule a new
    download is checked by (:func:`_audio_damaged`, against the length
    its header states): what decoding found (see :func:`_decode_summary`)
    when it is damaged, ``''`` when it decodes fine. Raises when it can't
    tell (ffmpeg missing, failing or timing out)."""

    audio = _decode_audio(path)
    if not _audio_damaged(*audio):
        return ''
    return _decode_summary(audio)


def _damaged_source(
    path: Optional[Path], format_id: str, expected_seconds: Optional[float]
) -> Optional[str]:
    """Decode the downloaded stream *path* once; what decoding found (see
    :func:`_decode_summary`) when it is damaged (see
    :func:`_audio_damaged`, *expected_seconds* being yt-dlp's length of
    the video), so the download skips format *format_id* like an
    unreadable one. ``None`` keeps the file: it decodes fine, or the
    check can't tell - no file, ffmpeg missing or failing, a format
    yt-dlp didn't name - which is logged as a warning."""

    if path is None or not path.is_file():
        logger.warning('Could not check the downloaded audio: no file')
        return None
    try:
        audio = _decode_audio(path)
    except Exception as exc:
        logger.warning('Could not check the audio of {}: {}', path, exc)
        return None
    summary = _decode_summary(audio, expected_seconds)
    if not _audio_damaged(*audio, expected_seconds):
        logger.debug('Audio check of {}: {}', path.name, summary)
        return None
    if not format_id:
        logger.warning(
            '{} looks damaged ({}), but its format is unknown; keeping it',
            path,
            summary,
        )
        return None
    return summary


def _downloaded_audio(
    target_dir: Path, basename: str, fmt: str, written: Optional[Path]
) -> Path:
    """The audio file a download left: the one the extraction step
    reports, else ``<basename>.<fmt>``, else the audio file named
    *basename* - with "original" the extension is the source codec's, and
    yt-dlp sometimes keeps the upstream one for opus/m4a.

    The name is taken literally (``Song [Live]`` is no glob pattern), and
    only audio counts: the ``.lrc`` an earlier attempt left beside it is
    not the download (henriquesebastiao/downtify#698).
    """
    if written is not None and written.is_file():
        return written
    expected = target_dir / f'{basename}.{fmt}'
    if expected.is_file():
        return expected
    for ext in sorted(_AUDIO_EXTENSIONS):
        candidate = target_dir / f'{basename}.{ext}'
        if candidate.is_file():
            return candidate
    return expected


def _same_stem_audio(target_dir: Path, basename: str) -> list[Path]:
    """The non-empty audio files named *basename* in *target_dir*, any
    audio extension, sorted. The name is compared literally: titles like
    ``Song [Live]`` are glob character classes."""

    if not target_dir.is_dir():
        return []
    found: list[Path] = []
    for candidate in sorted(target_dir.iterdir()):
        stem, dot, ext = candidate.name.rpartition('.')
        if (
            dot
            and stem == basename
            and ext.lower() in _AUDIO_EXTENSIONS
            and _has_audio_bytes(candidate)
        ):
            found.append(candidate)
    return found


def _compared_file(existing: list[Path], suffix: str) -> Path:
    """Of *existing* (not empty), the file a new download ending in
    *suffix* is weighed against: the one it would write over, else the
    first."""

    wanted = suffix.lower()
    return next(
        (path for path in existing if path.suffix.lower() == wanted),
        existing[0],
    )


def _remove_staging(target_dir: Path, staging: str) -> None:
    """Remove what a download staged as *staging* left in *target_dir*:
    the audio, or the upstream file of a failed conversion."""

    prefix = f'{staging}.'
    try:
        leftovers = [
            path
            for path in target_dir.iterdir()
            if path.name.startswith(prefix)
        ]
    except OSError:
        return
    for leftover in leftovers:
        try:
            if leftover.is_file():
                leftover.unlink()
        except OSError:
            logger.opt(exception=True).warning(
                'Could not remove the staged download {}', leftover
            )


class _KeptExisting(Exception):
    """A download not as good as the library file it would replace:
    that file (*existing*, its library path) stays as it is, and the
    download ends as if the song had been skipped."""

    def __init__(self, existing: str) -> None:
        super().__init__(existing)
        self.existing = existing


def _sanitize(text: str) -> str:
    return sanitize_file_name(text)


def matching_name(
    wanted: str,
    siblings: Iterable[str],
    holds_next: Optional[Callable[[str], bool]] = None,
) -> str:
    """The name to give folder (or file) *wanted*, given the *siblings*
    already in its parent folder (their names; for a file, the audio
    files' names without extension).

    *wanted* itself unless a sibling's name differs from it only in case
    (:meth:`str.casefold`) - then that sibling's spelling, so a case-
    sensitive disk never gets ``LINKIN PARK/`` next to ``Linkin Park/``,
    nor ``Song (Feat. X).mp3`` next to ``Song (feat. X).mp3``.
    When several siblings qualify, those *holds_next* accepts (they
    already hold the next folder of the path) come first; among them -
    or among all, when none does - *wanted*'s own spelling, else the
    first in sorted order: the same folders always give the same answer.
    """

    folded = wanted.casefold()
    matches = sorted(name for name in siblings if name.casefold() == folded)
    if len(matches) < 2:
        return matches[0] if matches else wanted
    holding = (
        [name for name in matches if holds_next(name)] if holds_next else []
    )
    pool = holding or matches
    return wanted if wanted in pool else pool[0]


def _subfolder_names(folder: Path) -> list[str]:
    """Names of the folders directly in *folder*; none when it can't be
    read (it doesn't exist yet, say)."""

    try:
        with os.scandir(folder) as entries:
            return [entry.name for entry in entries if entry.is_dir()]
    except OSError:
        return []


def _audio_stems(folder: Path) -> list[str]:
    """Names without extension of the audio files directly in *folder*;
    none when it can't be read."""

    try:
        with os.scandir(folder) as entries:
            return [
                stem
                for entry in entries
                for stem, dot, ext in [entry.name.rpartition('.')]
                if dot and ext.lower() in _AUDIO_EXTENSIONS and entry.is_file()
            ]
    except OSError:
        return []


def _holds_folder(parent: Path, name: str, candidate: str) -> bool:
    """Whether the folder *candidate* in *parent* has a folder called
    *name*, in any case."""

    folded = name.casefold()
    return any(
        n.casefold() == folded for n in _subfolder_names(parent / candidate)
    )


# Order matters — yt-dlp asks every client below and downloads the best
# format any of them offers. `tv_samsung` and `visionos` lead: they are
# yt-dlp's own defaults and still serve plain audio-only formats (251 etc.)
# while YouTube forces SABR streaming on the others. `visionos` (like `ios`
# and `android`) needs no JavaScript runtime but doesn't take cookies;
# `tv_samsung` does, so it is the one that still works when YouTube cookies
# are set — yt-dlp then skips every client that doesn't take cookies, and
# without it only `web_embedded` and friends were left, whose best format
# is an HLS video stream YouTube answers with empty fragments ("The
# downloaded file is empty"). `ios` and `android` stay as fallbacks:
# without a PO token they mostly offer format 18 (360p video), but that
# still beats nothing. `web_embedded` and `web` need a JS runtime for
# signature/n-challenge solving; `mweb` needs a PO Token and `tv` is
# affected by a DRM experiment (yt-dlp #12563), but including them costs
# nothing.
_DEFAULT_YT_PLAYER_CLIENTS = ytdlp_runtime.DEFAULT_PLAYER_CLIENTS

# Warning substrings emitted by yt-dlp that are known-harmless: they mean
# some optional format sources are skipped, but other clients in the list
# still serve usable audio. Suppressed to keep logs readable.
_SUPPRESSED_YT_WARNING_FRAGMENTS = (
    'GVS PO Token which was not provided',
    'Some tv client https formats have been skipped as they are DRM',
    'Signature solving failed: Some formats may be missing',
    'n challenge solving failed: Some formats may be missing',
)


class _YtdlpLogger:
    @staticmethod
    def debug(msg: str) -> None:
        pass

    @staticmethod
    def info(msg: str) -> None:
        pass

    @staticmethod
    def warning(msg: str) -> None:
        note_ytdlp_message(msg)
        if not any(frag in msg for frag in _SUPPRESSED_YT_WARNING_FRAGMENTS):
            logger.warning('yt-dlp: {}', msg)

    @staticmethod
    def error(msg: str) -> None:
        note_ytdlp_message(msg)
        logger.error('yt-dlp: {}', msg)


def _yt_player_clients() -> list[str]:
    """``DOWNTIFY_YT_PLAYER_CLIENTS``, else Downtify's own list (the
    self-repair may leave the clients to yt-dlp instead: see
    :func:`downtify.sources.ytdlp.runtime.youtube_options`)."""
    return ytdlp_runtime.configured_player_clients()


def _yt_po_tokens() -> list[str]:
    """Comma-separated PO Tokens, each in the form ``<client>.<context>+<token>``.

    Example: ``mweb.gvs+ABC123,web.gvs+XYZ987``
    """
    raw = os.getenv('DOWNTIFY_YT_PO_TOKEN', '').strip()
    if not raw:
        return []
    return [t.strip() for t in raw.split(',') if t.strip()]


# Substrings YouTube/yt-dlp use when a video is behind the age wall.
_AGE_GATE_ERROR_FRAGMENTS = (
    'confirm your age',
    'age-restricted',
    'inappropriate for some users',
    'age_verification_required',
    'age_check_required',
)


def is_age_restricted_error(message: str) -> bool:
    return any(
        fragment in message.lower() for fragment in _AGE_GATE_ERROR_FRAGMENTS
    )


def _is_missing_format_error(exc: Exception) -> bool:
    """Whether yt-dlp found the media but none of the wanted formats."""

    return 'requested format is not available' in str(exc).lower()


def _translate_download_error(
    exc: Exception, song: dict[str, Any], has_cookies: bool
) -> Exception:
    """Replace yt-dlp's age-gate error with something actionable.

    The raw error is a wall of yt-dlp CLI advice (``--cookies-from-browser``,
    wiki links) that means nothing to someone using the web UI, and it's
    the single most common "downloads are broken" report. A download
    whose every format decoded damaged (:class:`_DamagedAudio`) says so,
    with what the check found in the last one. Every other failure is
    passed through untouched.
    """

    name = song.get('name') or 'This track'
    if isinstance(exc, _DamagedAudio):
        return RuntimeError(
            f'YouTube served "{name}" as damaged audio in every format '
            f'tried (last one: {exc}), so nothing was kept. Try again '
            'later, or force another audio source.'
        )
    if not is_age_restricted_error(str(exc)):
        return exc
    if has_cookies:
        return RuntimeError(
            f'"{name}" is age-restricted on YouTube and the configured '
            'cookies file was not accepted. Export a fresh cookies.txt '
            'while logged into a YouTube account that has completed '
            "Google's age verification, then upload it again in "
            'Settings > YouTube cookies.'
        )
    return RuntimeError(
        f'"{name}" has explicit content and YouTube only serves it to a '
        'signed-in adult account. Upload a YouTube cookies.txt in '
        'Settings > YouTube cookies to download it.'
    )


#: Why slskd had nothing for the download running on this thread (set
#: when it falls through to the next source, reported with the outcome).
_SLSKD_MISS = threading.local()

#: What each audio source did for the download running on this thread:
#: ``value`` is the list of attempts, ``chosen`` the source whose file or
#: upload was taken (see :func:`source_attempts`).
_ATTEMPTS = threading.local()

#: ``result`` values of one source attempt.
ATTEMPT_NOTHING = 'nothing'  # searched, found nothing usable
ATTEMPT_SKIPPED = 'skipped'  # found a file, but one to avoid
ATTEMPT_FAILED = 'failed'  # picked, then fetching or saving it failed
ATTEMPT_REJECTED = 'rejected'  # saved, then refused by a later check


#: The files slskd found for the song this thread downloads.
_SLSKD_POOL = threading.local()

#: Errors of a fetch that pass by themselves, or that no other source
#: gets around.
_PASSING_ERRORS = (
    'http error 429',
    'too many requests',
    'rate-limited',
    'rate limited',
    'no space left',
)


def passing_error(error: BaseException) -> bool:
    """Whether a broken fetch says nothing about the song or yt-dlp:
    YouTube's bot check or rate limit, the network, a full disk. The same
    download works later, so it isn't worth a lesser file now."""

    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return True
    text = str(error).lower()
    return ytdlp_health.classify(text) in {'bot', 'network'} or any(
        f in text for f in _PASSING_ERRORS
    )


def _note_attempt(
    provider: str, result: str, reason: str = '', detail: str = ''
) -> None:
    attempts = getattr(_ATTEMPTS, 'value', None)
    if attempts is None:
        return
    attempts.append({
        'provider': provider,
        'result': result,
        'reason': reason,
        'detail': str(detail or '')[:300],
    })


def source_attempts(exc: BaseException) -> list[dict[str, str]]:
    """What each audio source did before *exc* ended a download, in the
    order tried: ``[{provider, result, reason, detail}]`` (``result`` is
    one of the ``ATTEMPT_*`` values). Empty when the download never got
    as far as the sources (or *exc* came from elsewhere)."""

    attempts = getattr(exc, 'source_attempts', None)
    return [dict(a) for a in attempts] if isinstance(attempts, list) else []


class Downloader:
    """Wraps ``yt-dlp`` plus ``mutagen`` tagging."""

    #: Called as ``on_downloaded(song, filename)`` once a *new* file has been
    #: downloaded and tagged - not for a song that was already in the library.
    #: ``song['download_provider']`` says which audio provider fetched it
    #: (``youtube-music``, ``youtube``, ``soundcloud``, ``slskd``,
    #: ``deemix``).
    #: Set by the app (``downtify/web/app.py``) to hook work on to a finished download
    #: (see ``api.enrich_artist_after_download``); it runs on the download's
    #: own thread, so it must only hand the work off and return. Whatever it
    #: raises is logged and never fails the download.
    #: ``song['download_source']`` is the absolute path of the transfer a
    #: file was copied from (slskd, not left in place), else absent.
    on_downloaded: Optional[Callable[[dict[str, Any], str], None]] = None
    #: Called as ``on_outcome(song, outcome, filename)`` whenever a
    #: download ends - ``completed``, ``skipped`` (the song was already in
    #: the library) or ``failed`` (*filename* empty), see
    #: :mod:`downtify.downloads.log` - on the download's own thread, like
    #: :attr:`on_downloaded`, and just as unable to fail the download.
    on_outcome: Optional[Callable[[dict[str, Any], str, str], None]] = None
    #: Called as ``album_override(song)`` once a song's metadata is complete,
    #: before its path and tags are worked out: the ``album_artist`` /
    #: ``compilation`` an admin set for its album by hand, or ``{}``. Set by
    #: the app (``downtify/web/app.py``, see ``compilation.CompilationMarks``). Whatever
    #: it raises is logged and the song keeps its source's values.
    album_override: Optional[Callable[[dict[str, Any]], dict[str, Any]]] = None
    #: Each new file's source, and the sources rejected per song
    #: (:class:`downtify.downloads.download_sources.DownloadSources`), set by the
    #: app: a rejected upload is never picked again for its song, and a
    #: file swapped on disk is kept like one replaced through Replace
    #: audio.
    download_sources: Any = None
    #: Files whose audio an admin replaced by hand
    #: (:class:`downtify.upgrade.hand_replaced.HandReplacedFiles`), set by the app.
    hand_replaced: Any = None
    #: Held while a download picks its folders and creates them, so two
    #: songs whose artist differs only in case can't both see no folder
    #: and create one each (see :meth:`_case_matched`).
    _folder_case_lock = threading.Lock()

    def __init__(
        self,
        download_dir: Path | str,
        audio_format: str = 'mp3',
        audio_bitrate: str = '320',
        output_template: str = '{artists} - {title}',
        lyrics_providers: Optional[list[str]] = None,
        lyrics_cache: Optional[Any] = None,
        organize_by_artist: bool = False,
        organize_by_album: bool = False,
        download_cover_art: bool = True,
        cover_min_resolution: int = 0,
        cover_largest: bool = False,
        write_isrc: bool = True,
        write_replaygain: bool = False,
        verify_downloaded_audio: bool = True,
        keep_youtube_original: bool = False,
        overwrite_existing_files: bool = True,
        overwrite_keep_better: bool = False,
        match_folder_case: bool = True,
        cookies_store: Optional[CookiesStore] = None,
        audio_providers: Optional[list[str]] = None,
        slskd_settings: Optional[dict[str, Any]] = None,
        max_track_duration_seconds: int = MAX_TRACK_DURATION_SECONDS,
        deemix_settings: Optional[dict[str, Any]] = None,
    ):
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        # Where yt-dlp works (downtify.sources.ytdlp.folder); ``None``: straight
        # into the library, as before.
        self.ytdlp_folder: Optional[YtdlpFolder] = None
        # The smallest cover (short side, px) worth embedding; 0 = take
        # what the track's source offers (see _download_cover_meeting).
        self.cover_min_resolution = max(0, int(cover_min_resolution or 0))
        # Look for a larger cover on every download, not only below the
        # minimum (see _download_cover_meeting).
        self.cover_largest = bool(cover_largest)
        # Write each download's ISRC (downtify.metadata.isrc).
        self.write_isrc = bool(write_isrc)
        # Measure each download and write its ReplayGain track gain
        # (downtify.tagging.replaygain), for players that level songs from tags.
        self.write_replaygain = bool(write_replaygain)
        # Decode each new YouTube/SoundCloud download once, before it is
        # converted, and download the next best format instead of a
        # damaged one (_ExtractAudioPP, _damaged_source).
        self.verify_downloaded_audio = bool(verify_downloaded_audio)
        # Keep YouTube's own audio instead of converting it to the
        # chosen format (see youtube_original_spec).
        self.keep_youtube_original = bool(keep_youtube_original)
        self.deemix_settings = normalize_settings(deemix_settings)
        self.audio_providers = self._normalize_audio_providers(audio_providers)
        self.slskd_settings = self._normalize_slskd_settings(slskd_settings)
        # slskd copies a finished transfer here when it isn't left in place.
        self.slskd_settings['output_dir'] = str(self.download_dir)
        # Resolves DOWNTIFY_COOKIES_FILE and the cookies.txt uploaded
        # through the settings UI, in that order of precedence. ``None``
        # keeps the env-var-only behavior for direct/standalone use.
        self.cookies_store = cookies_store
        self.audio_format = audio_format
        self.audio_bitrate = audio_bitrate
        self.output_template = output_template
        self.lyrics_providers = list(lyrics_providers or [])
        #: Keep only time-synced lyrics (the ``lyrics_synced_only``
        #: setting): plain lyrics count as none found.
        self.lyrics_synced_only = False
        # Optional LyricsLookupCache: skips providers that already came
        # back empty for a song.
        self.lyrics_cache = lyrics_cache
        self.organize_by_artist = organize_by_artist
        self.organize_by_album = organize_by_album
        # Reuse a folder whose name differs only in case instead of
        # creating a second one (see _case_matched).
        self.match_folder_case = bool(match_folder_case)
        self.overwrite_existing_files = overwrite_existing_files
        # With overwrite_existing_files on: a download only replaces a
        # file of the same name with audio at least as good
        # (see _keep_if_worse).
        self.overwrite_keep_better = bool(overwrite_keep_better)
        self.download_cover_art = download_cover_art
        # ``0``: overlong tracks are taken, like unknown durations.
        self.max_track_duration_seconds = max_track_duration_seconds
        self._target_locks: dict[str, threading.Lock] = {}
        self._target_locks_guard = threading.Lock()

    @staticmethod
    def _normalize_audio_providers(
        providers: Optional[list[str]],
    ) -> list[str]:
        """Known providers in the given order, deduplicated.

        Defaults to YouTube Music, which already falls back to standard
        YouTube inside :func:`providers.find_match`.
        """

        out: list[str] = []
        for raw in providers or []:
            name = str(raw or '').strip()
            if name in AUDIO_PROVIDERS and name not in out:
                out.append(name)
        return out or ['youtube-music']

    @staticmethod
    def _normalize_slskd_settings(
        settings: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        raw = settings if isinstance(settings, dict) else {}

        def _int(value: Any, default: int, low: int, high: int) -> int:
            try:
                number = int(value if value is not None else default)
            except (TypeError, ValueError):
                number = default
            return min(high, max(low, number))

        download_dir = str(raw.get('download_dir') or '/downloads').strip()
        return {
            'enabled': bool(raw.get('enabled', False)),
            'base_url': str(raw.get('base_url') or '').strip().rstrip('/'),
            'api_key': str(raw.get('api_key') or '').strip(),
            'download_dir': download_dir,
            'source_dir': str(raw.get('source_dir') or download_dir).strip(),
            'timeout_seconds': _int(raw.get('timeout_seconds'), 20, 1, 3600),
            'search_retries': _int(raw.get('search_retries'), 5, 1, 100),
            'search_poll_seconds': _int(
                raw.get('search_poll_seconds'), 15, 1, 3600
            ),
            'download_attempts': _int(raw.get('download_attempts'), 5, 1, 100),
            'poll_interval_seconds': _int(
                raw.get('poll_interval_seconds'), 5, 1, 3600
            ),
            'poll_max_attempts': _int(
                raw.get('poll_max_attempts'), 60, 1, 10000
            ),
            'download_timeout_seconds': _int(
                raw.get('download_timeout_seconds'), 600, 30, 3600
            ),
            'queued_timeout_seconds': _int(
                raw.get('queued_timeout_seconds'), 180, 15, 3600
            ),
            'duration_tolerance_seconds': _int(
                raw.get('duration_tolerance_seconds'), 10, 1, 120
            ),
            'duration_tolerance_percent': _int(
                raw.get('duration_tolerance_percent'), 15, 1, 100
            ),
            'mix_duration_tolerance_percent': _int(
                raw.get('mix_duration_tolerance_percent'), 50, 1, 200
            ),
            'extensions': raw.get('extensions') or ['mp3', 'flac'],
            'strict_format_priority': bool(
                raw.get('strict_format_priority', False)
            ),
            'extensions_whitelist': bool(
                raw.get('extensions_whitelist', False)
            ),
            'min_bitrate': _int(raw.get('min_bitrate'), 256, 0, 10000),
            **normalize_slskd_quality(raw),
            'ladder': effective_ladder(raw),
            'leave_in_place': bool(raw.get('leave_in_place', True)),
            'keep_file_cover': bool(raw.get('keep_file_cover', False)),
            'avoid_formats': normalize_formats(raw.get('avoid_formats')),
            'max_parallel_downloads': _int(
                raw.get('max_parallel_downloads'), 3, 1, 8
            ),
            'maintenance_download_slots': _int(
                raw.get('maintenance_download_slots'), 0, 0, 8
            ),
        }

    def _resolve_source(
        self,
        song: dict[str, Any],
        progress_cb: Optional[ProgressCallback],
        cancel_check=None,
    ) -> tuple[
        Optional[str], Optional[dict[str, Any]], Optional[str], Optional[Path]
    ]:
        """Try each audio provider in order.

        Returns ``(video_id, ytm_match, provider, local_path)``: a YouTube
        video id (with its YouTube Music result, if any), a SoundCloud
        track URL or, for slskd/deemix, the path of the already-downloaded
        file. All ``None`` when every provider came up empty.
        """

        known_video_id = (
            None if song.get('_match_by_metadata') else song.get('youtube_id')
        )
        if (
            not known_video_id
            and not song.get('_match_by_metadata')
            and song.get('source') == 'youtube'
        ):
            known_video_id = song.get('song_id')
        known_soundcloud_url = soundcloud_track_url(song)
        if excluded_source(known_soundcloud_url):
            known_soundcloud_url = None

        youtube_searched = False
        # One pool per song: slskd's main step fills it, and the backup
        # step after the loop picks from it when every later source found
        # nothing.
        slskd_pool = SlskdPool()
        _SLSKD_POOL.value = None
        slskd_tried = False
        slskd_later = False
        providers = list(self.audio_providers)
        for provider in providers:
            if cancel_check:
                cancel_check()
            if provider == 'deemix':
                if not self.deemix_settings.get('enabled'):
                    continue
                local = download_from_deemix(
                    song,
                    self.deemix_settings,
                    progress_cb=progress_cb,
                    **({'cancel_check': cancel_check} if cancel_check else {}),
                )
                if local is not None and not self._avoided(local, 'deemix'):
                    return None, None, 'deemix', local
                if local is not None:
                    _note_attempt(
                        'deemix',
                        ATTEMPT_SKIPPED,
                        'quality_filtered',
                        f'{Path(str(local)).name} is in a format to avoid',
                    )
                else:
                    _note_attempt('deemix', ATTEMPT_NOTHING)
                _report(progress_cb, 0.0, 'Trying next source', 'deemix')
            elif provider == 'slskd':
                if not self.slskd_settings.get('enabled'):
                    continue
                slskd_tried = True
                _SLSKD_POOL.value = slskd_pool
                later = slskd_later = any(
                    p != 'deemix' or self.deemix_settings.get('enabled')
                    for p in providers[providers.index('slskd') + 1 :]
                )
                local = download_from_slskd(
                    song,
                    self.slskd_settings,
                    progress_cb=progress_cb,
                    pool=slskd_pool,
                    later_sources=later,
                    **({'cancel_check': cancel_check} if cancel_check else {}),
                )
                if local is not None and self._avoided(local, 'slskd'):
                    take_slskd_miss()
                    _SLSKD_MISS.value = {
                        'reason': 'quality_filtered',
                        'detail': f'{local.name} is in a format to avoid',
                    }
                    _note_attempt(
                        'slskd',
                        ATTEMPT_SKIPPED,
                        'quality_filtered',
                        f'{local.name} is in a format to avoid',
                    )
                    _report(progress_cb, 0.0, 'Trying next source', 'slskd')
                    continue
                if local is not None:
                    return None, None, 'slskd', local
                # Why: told with the outcome (see _report_outcome).
                _SLSKD_MISS.value = take_slskd_miss() or {
                    'reason': 'unknown',
                    'detail': '',
                }
                _note_attempt(
                    'slskd',
                    ATTEMPT_NOTHING,
                    str(_SLSKD_MISS.value.get('reason') or 'unknown'),
                    str(_SLSKD_MISS.value.get('detail') or ''),
                )
                logger.info(
                    'Audio provider slskd: no match for {!r}', song.get('name')
                )
                _report(progress_cb, 0.0, 'Trying next source', 'slskd')
            elif provider == 'youtube-music':
                if known_video_id:
                    return known_video_id, None, provider, None
                # find_match falls back to standard YouTube on its own when
                # YouTube Music has nothing (or only a far-off length).
                video_id, match = find_match(song)
                youtube_searched = True
                if video_id:
                    return (
                        video_id,
                        match,
                        'youtube-music' if match is not None else 'youtube',
                        None,
                    )
                _note_attempt('youtube-music', ATTEMPT_NOTHING)
            elif provider == 'youtube' and not youtube_searched:
                if known_video_id:
                    return known_video_id, None, provider, None
                video_id = find_match_youtube_only(song)
                youtube_searched = True
                if video_id:
                    return video_id, None, 'youtube', None
                _note_attempt('youtube', ATTEMPT_NOTHING)
            elif provider == 'soundcloud':
                # Like a known video: the exact track, but only here, at
                # SoundCloud's place in the order.
                track_url = known_soundcloud_url or find_match_soundcloud(song)
                if track_url:
                    return track_url, None, 'soundcloud', None
                _note_attempt('soundcloud', ATTEMPT_NOTHING)
                logger.info(
                    'Audio provider soundcloud: no match for {!r}',
                    song.get('name'),
                )
                _report(progress_cb, 0.0, 'Trying next source', 'soundcloud')
        # Without later sources the main call already ran the backup bands.
        if (
            slskd_tried
            and slskd_later
            and self._slskd_backup_ready(slskd_pool)
        ):
            backup = self._slskd_backup(
                song, slskd_pool, progress_cb, cancel_check
            )
            if backup is not None:
                return None, None, 'slskd', backup
        return None, None, None, None

    def _slskd_backup_ready(self, pool: SlskdPool) -> bool:
        """Whether slskd's backup step has a file to try: one of the
        backup bands in *pool*, not tried yet and not from a slow peer.
        Without one (a migrated ladder has no backup bands) the backup
        step is skipped: no slskd call, no download slot, no attempt."""

        ladder = self.slskd_settings.get('ladder')
        if not isinstance(ladder, dict) or not pool.rows:
            return False
        avoid = extensions_of(self.slskd_settings.get('avoid_formats') or ())
        return bool(pool.candidates(ladder, 'backup', avoid))

    def _slskd_backup(
        self,
        song: dict[str, Any],
        pool: SlskdPool,
        progress_cb: Optional[ProgressCallback],
        cancel_check=None,
    ) -> Optional[Path]:
        """slskd's backup bands, from the files its main step already
        found, once every later source came up empty. Leaves the main
        step's miss reason in place unless this finds something."""

        _report(progress_cb, 0.0, 'Trying slskd backup', 'slskd')
        local = download_from_slskd(
            song,
            self.slskd_settings,
            progress_cb=progress_cb,
            step='backup',
            pool=pool,
            **({'cancel_check': cancel_check} if cancel_check else {}),
        )
        miss = take_slskd_miss()
        if local is None:
            _note_attempt(
                'slskd',
                ATTEMPT_NOTHING,
                str((miss or {}).get('reason') or 'unknown'),
                str((miss or {}).get('detail') or ''),
            )
            return None
        if self._avoided(local, 'slskd'):
            _note_attempt(
                'slskd',
                ATTEMPT_SKIPPED,
                'quality_filtered',
                f'{local.name} is in a format to avoid',
            )
            return None
        return local

    def _avoided(self, local: Any, provider: str) -> bool:
        """Whether *local*, a file *provider* delivered, is in one of the
        formats to avoid: it is then left where it is and the next source
        is tried, so it never reaches the library."""

        formats = (self.slskd_settings or {}).get('avoid_formats') or ()
        if not avoided(local, formats):
            return False
        logger.info(
            'Audio provider {}: {} is in a format to avoid ({}); trying the '
            'next source',
            provider,
            Path(str(local)).name,
            ', '.join(formats),
        )
        return True

    def _resolve_cookies_file(self) -> str:
        """Path to the cookies.txt yt-dlp should use, or ``''``.

        With a store configured this is DOWNTIFY_COOKIES_FILE, else the
        file uploaded through the settings UI. Resolved per download so
        uploading or deleting one takes effect without a restart.
        """
        if self.cookies_store is not None:
            active = self.cookies_store.active_path()
            return str(active) if active else ''
        return os.getenv('DOWNTIFY_COOKIES_FILE', '').strip()

    @staticmethod
    def _artist_subdir(song: dict[str, Any]) -> str:
        # The album artist the source declares, so every track of an album
        # lands in the same folder even when one track's own `artists`
        # differs (a feature, a remix credit, ...) - but a compilation's
        # tracks go to their own first artist, never a "Various Artists"
        # folder. See `album_artist.filing_artist`.
        return _sanitize(filing_artist(song) or 'unknown')

    @staticmethod
    def _album_subdir(song: dict[str, Any]) -> str:
        return _sanitize(song.get('album_name') or 'unknown')

    def _effective_subdir(
        self, song: dict[str, Any], fallback: Optional[str]
    ) -> Optional[str]:
        """Resolve the destination sub-directory for ``song``.

        The ``organize_by_*`` toggles take precedence over the caller's
        ``fallback`` (e.g. a per-playlist folder). When both are enabled
        the layout nests as ``<Artist>/<Album>/``; a single toggle yields
        just that one level. When neither is set the ``fallback`` is used
        unchanged.
        """

        parts: list[str] = []
        if self.organize_by_artist:
            parts.append(self._artist_subdir(song))
        if self.organize_by_album:
            parts.append(self._album_subdir(song))
        if parts:
            return '/'.join(parts)
        return fallback

    def _save_album_cover(
        self,
        target_dir: Path,
        song: dict[str, Any],
        cover_bytes: Optional[bytes] = None,
    ) -> None:
        """Save the album art as ``cover.jpg`` inside the album folder.

        Only runs when organizing by album, so ``target_dir`` is the
        album's own folder. ``song['cover_url']`` already points at the
        largest image Spotify offers (see ``spotify._largest_image``).
        Not downloaded again when ``cover.jpg`` already exists, so the
        art is fetched once per album rather than once per track; a
        later song of the album that came with a bigger cover
        (``cover_bytes``) replaces a smaller saved one, so an album
        started by an old download catches up (see
        :mod:`downtify.library.album_covers`). ``cover_bytes``, when
        already fetched for embedding, is written instead of downloading
        the image again.
        """

        if not self.organize_by_album:
            return
        cover_path = target_dir / 'cover.jpg'
        if cover_path.exists():
            if cover_bytes:
                album_covers.follow_song_cover(target_dir, cover_bytes)
            return
        data = cover_bytes or _download_cover(song.get('cover_url', ''))
        if not data:
            return
        try:
            cover_path.write_bytes(data)
        except OSError:
            logger.opt(exception=True).warning(
                'Could not write album cover {}', cover_path
            )

    @staticmethod
    def _template_values(song: dict[str, Any]) -> dict[str, str]:
        artist_names = [_sanitize(a) for a in (song.get('artists') or [])]
        artists = ', '.join(a for a in artist_names if a) or 'Unknown Artist'
        # Same normalization used for the embedded tag (see
        # _album_track_index_for_tags): only a positive integer counts,
        # anything else (missing, non-numeric, a free-text/YouTube search
        # result with no Spotify track_number) renders as ''. Zero-padded
        # to 2 digits so "{tracknumber} - {title}" sorts correctly in a
        # file browser (2 < 10 lexicographically without padding).
        track_number, _ = _album_track_index_for_tags(song)
        # Same source as the embedded tag (_recording_date_for_tags): a
        # full release date or a bare year, so just the leading 4 digits.
        # Empty when the source has no date at all, same tolerance as
        # tracknumber above.
        date = _recording_date_for_tags(song)
        year = date[:4] if date[:4].isdigit() else ''
        return {
            'title': _sanitize(song.get('name', 'Unknown')),
            'artists': artists,
            # The first credited artist alone, as the Settings preview shows.
            'artist': next((a for a in artist_names if a), 'Unknown Artist'),
            'album': _sanitize(song.get('album_name', '')),
            'tracknumber': f'{track_number:02d}' if track_number else '',
            'year': year,
        }

    def _format_output_parts(self, song: dict[str, Any]) -> list[str]:
        """Render the output template as safe relative path components."""

        template = self.output_template.replace('.{output-ext}', '')
        try:
            rendered = template.format(**self._template_values(song))
        except (KeyError, IndexError):
            values = self._template_values(song)
            rendered = f'{values["artists"]} - {values["title"]}'

        parts = [_sanitize(part) for part in re.split(r'[\\/]+', rendered)]
        parts = [part for part in parts if part] or ['unknown']
        # An artist watch whose file name is taken by a different
        # recording saves the track as "<name> (<album>)" instead (see
        # monitor._download_release_track).
        suffix = str(song.get('_output_suffix') or '').strip()
        if suffix:
            parts[-1] = f'{parts[-1]} ({_sanitize(suffix)})'
        return parts

    def _format_basename(self, song: dict[str, Any]) -> str:
        return '/'.join(self._format_output_parts(song))

    def existing_filename_for(
        self,
        song: dict[str, Any],
        subdir: Optional[str] = None,
    ) -> Optional[str]:
        """Return the on-disk filename for ``song`` if any matching file exists.

        Mirrors :meth:`download`'s post-conversion path resolution: prefers
        ``{basename}.{audio_format}`` and falls back to any
        ``{basename}.*`` since yt-dlp occasionally keeps the upstream
        extension (opus, m4a). Returns ``None`` when no file matches.

        When ``subdir`` is given the lookup is scoped to that
        sub-directory and the returned name is relative to
        ``download_dir`` (``<subdir>/<file>.<ext>``).
        """

        target_dir, prefix, basename = self._expected_location(song, subdir)
        primary = target_dir / f'{basename}.{self.audio_format}'
        if _has_audio_bytes(primary):
            return f'{prefix}{primary.name}'
        found = _same_stem_audio(target_dir, basename)
        return f'{prefix}{found[0].name}' if found else None

    def _expected_location(
        self,
        song: dict[str, Any],
        subdir: Optional[str],
        *,
        match_case: bool = True,
    ) -> tuple[Path, str, str]:
        """``(target_dir, relative_prefix, basename)`` a download of
        ``song`` lands at. Creates nothing.

        The folders named after the song - artist and album (organize by
        artist/album) and those of the output template - reuse an
        existing folder whose name differs only in case (see
        :meth:`_case_matched`), and so does the file name: an audio file
        there whose name differs only in case is the song's file, under
        its own spelling. That reads folder names. A per-playlist folder
        is kept as it is: it is the playlist's own, and its M3U, cover
        and deletion address it by the playlist's name. Without
        ``match_case`` there is no disk access at all.
        """

        output_parts = self._format_output_parts(song)
        leading = self._subdir_parts(self._effective_subdir(song, subdir))
        # The account's own folder (issue #695) comes first, as it is.
        own = user_folders.song_folder(song)
        base = [own] if own else []
        if self.organize_by_artist or self.organize_by_album:
            kept, named = base, leading + output_parts[:-1]
        else:
            kept, named = base + leading, output_parts[:-1]
        if match_case:
            named = self._case_matched(
                self.download_dir.joinpath(*kept), named
            )
        folders = kept + named
        target_dir = self.download_dir.joinpath(*folders)
        basename = output_parts[-1]
        if match_case and getattr(self, 'match_folder_case', True):
            basename = matching_name(basename, _audio_stems(target_dir))
        return (
            target_dir,
            ''.join(f'{folder}/' for folder in folders),
            basename,
        )

    def _case_matched(self, parent: Path, folders: list[str]) -> list[str]:
        """*folders* (a path below *parent*, one name per level) spelled
        like the folders already on disk: each level takes the name of an
        existing folder that differs from it only in case
        (:func:`matching_name`), so a case-sensitive disk doesn't
        get a second folder per spelling of an artist or album. One
        listing per level, until a level is new. Unchanged with
        ``match_folder_case`` off."""

        if not folders or not getattr(self, 'match_folder_case', True):
            return folders
        matched: list[str] = []
        for index, name in enumerate(folders):
            siblings = _subfolder_names(parent)
            holds_next = (
                functools.partial(_holds_folder, parent, folders[index + 1])
                if index + 1 < len(folders)
                else None
            )
            chosen = matching_name(name, siblings, holds_next)
            matched.append(chosen)
            if chosen not in siblings:
                # A new folder: nothing below it exists yet.
                return matched + folders[index + 1 :]
            parent /= chosen
        return matched

    def expected_stem_for(
        self, song: dict[str, Any], subdir: Optional[str] = None
    ) -> str:
        """The library path :meth:`existing_filename_for` looks for,
        without the extension (``<subdir>/<file>``) - no disk access, so
        many songs can be checked against an in-memory listing. Folders
        and the file name are spelled as the song names them: a name that
        differs only in case isn't looked up (see
        :meth:`downtify.playlists.batches.LibrarySnapshot.file_for_stem`)."""

        _target_dir, prefix, basename = self._expected_location(
            song, subdir, match_case=False
        )
        return f'{prefix}{basename}'

    def find_existing_download(
        self,
        song: dict[str, Any],
        subdir: Optional[str] = None,
    ) -> Optional[str]:
        """Return a file anywhere in the library that already holds ``song``.

        Checks the exact destination first, then the whole library for an
        audio file whose name (and any folders the output template adds)
        matches, case-insensitively. That catches the same song saved by
        a single-track download (library root), by another playlist's
        folder, or under a previous organize-by-artist/album layout.
        Matching is by rendered filename, not by track id: the files carry
        no id to compare against.
        """

        exact = self.existing_filename_for(song, subdir)
        if exact is not None:
            if song.get('_monitor_release'):
                if not matches_release(
                    self.download_dir / exact, song, self.slskd_settings
                ):
                    raise FileExistsError(
                        'A different recording occupies the requested release path'
                    )
            return exact
        wanted = [p.casefold() for p in self._format_output_parts(song)]
        release = song if song.get('_monitor_release') else None
        own = user_folders.song_folder(song)
        found = self._scan_library(wanted[-1], wanted[:-1], release, own)
        if found is not None or not own:
            return found
        # Not in the account's own folder: a copy someone else has is
        # linked in rather than downloaded again.
        elsewhere = self._scan_library(wanted[-1], wanted[:-1], release)
        if elsewhere is None:
            return None
        return self.place_in_user_folder(song, elsewhere, subdir)

    def user_folder_path(
        self, song: dict[str, Any], subdir: Optional[str], suffix: str
    ) -> str:
        """The library path a download of *song* gets, with *suffix*
        (``.mp3``) - inside its account's folder when it has one."""

        _target_dir, prefix, basename = self._expected_location(song, subdir)
        return f'{prefix}{basename}{suffix}'

    def place_in_user_folder(
        self,
        song: dict[str, Any],
        stored: str,
        subdir: Optional[str] = None,
    ) -> Optional[str]:
        """*stored* (a library file holding *song*) put where *song*
        downloads to in its account's folder (a hard link, else a copy)
        and that path; *stored* itself without a folder, or when it is in
        it already. ``None`` when it couldn't be put there."""

        own = user_folders.song_folder(song)
        if not own or user_folders.in_folder(stored, own):
            return stored
        source = locate_library_file(
            stored, self.download_dir, slskd_dir_from_downloader(self)
        )
        if source is None:
            return None
        with self._folder_case_lock:
            target = self.user_folder_path(song, subdir, source.suffix)
            placed = user_folders.place_file(source, self.download_dir, target)
        if placed:
            library_name_index.note_saved(self.download_dir, placed)
        return placed

    def _scan_library(
        self,
        stem: str,
        parents: list[str],
        release: Optional[dict[str, Any]] = None,
        within: str = '',
    ) -> Optional[str]:
        """The first audio file in folder order named *stem* (casefolded)
        under folders ending in *parents* - only inside the folder
        *within*, when given. Reads the in-memory listing
        (:mod:`library_name_index`), not the whole folder each time."""

        root_dir = self.download_dir
        for rel_name in library_name_index.candidates(root_dir, stem):
            if within and not user_folders.in_folder(rel_name, within):
                continue
            rel = Path(rel_name)
            path = root_dir / rel
            if not path.is_file():
                library_name_index.note_gone(root_dir, rel_name)
                continue
            if not _has_audio_bytes(path):
                continue
            if parents:
                folders = [p.casefold() for p in rel.parts[:-1]]
                if folders[-len(parents) :] != parents:
                    continue
            if release and not matches_release(
                path, release, self.slskd_settings
            ):
                continue
            return rel.as_posix()
        return None

    def _can_resolve_path_early(self, song: dict[str, Any]) -> bool:
        """Whether ``song`` already has every field its output path needs.

        True for Spotify-sourced songs, which lets the existing-file check
        run before the YouTube Music search instead of after it. Anything
        the template needs that only enrichment could fill in (album,
        track number) makes this False, so an incomplete early path can
        never match an unrelated file.
        """

        if not (song.get('name') and song.get('artists')):
            return False
        template = self.output_template
        if (self.organize_by_album or '{album}' in template) and not song.get(
            'album_name'
        ):
            return False
        if '{tracknumber}' in template:
            track_number, _ = _album_track_index_for_tags(song)
            if not track_number:
                return False
        return True

    def _target_lock(self, song: dict[str, Any]) -> threading.Lock:
        key = '/'.join(p.casefold() for p in self._format_output_parts(song))
        with self._target_locks_guard:
            return self._target_locks.setdefault(key, threading.Lock())

    def _skip_existing(
        self,
        song: dict[str, Any],
        existing: str,
        progress_cb: Optional[ProgressCallback],
    ) -> str:
        logger.info('Skipping download, file already exists: {}', existing)
        return self._reuse_existing(song, existing, progress_cb)

    def _reuse_existing(
        self,
        song: dict[str, Any],
        existing: str,
        progress_cb: Optional[ProgressCallback],
    ) -> str:
        """End the download with *existing*, a file the library already
        has: the queue shows "Already downloaded", the outcome is
        ``skipped``, and playlists and watches link the file."""

        _report(progress_cb, 100.0, 'Already downloaded')
        self._report_outcome(song, OUTCOME_SKIPPED, existing)
        return existing

    def _keeps_better_audio(self) -> bool:
        """Whether **Only replace with equal or better audio** applies:
        it is on, and so is **Download again if the file exists**, which
        it depends on."""

        return bool(getattr(self, 'overwrite_keep_better', False)) and bool(
            getattr(self, 'overwrite_existing_files', True)
        )

    def _guarded_files(self, target_dir: Path, basename: str) -> list[Path]:
        """The audio files named *basename* in *target_dir* - the library
        files a new download of that name would replace or join - when
        :meth:`_keeps_better_audio`; ``[]`` otherwise, so nothing is
        staged or probed."""

        if not self._keeps_better_audio():
            return []
        return _same_stem_audio(target_dir, basename)

    @staticmethod
    def _keep_if_worse(
        new: Path, existing: list[Path], rel_prefix: str
    ) -> None:
        """Raise :class:`_KeptExisting` when the audio at *new* is not
        as good as the library file it would replace or join: of
        *existing*, the one with its extension, else the first
        (:func:`downtify.upgrade.audio_quality.at_least_as_good`). A library file
        that can't be read is always replaced, without probing *new*."""

        old = _compared_file(existing, new.suffix)
        old_quality = probe_quality(old)
        if old_quality is None:
            return
        new_quality = probe_quality(new)
        if at_least_as_good(new_quality, old_quality):
            return
        kept = f'{rel_prefix}{old.name}'
        logger.info(
            'Kept {} ({}); the new download ({}) is not as good',
            kept,
            describe_quality(old_quality),
            describe_quality(new_quality),
        )
        raise _KeptExisting(kept)

    def _hand_replaced_at(
        self, song: dict[str, Any], subdir: Optional[str]
    ) -> Optional[str]:
        """The library file a download of *song* would write over, when
        an admin replaced its audio by hand
        (:mod:`downtify.upgrade.hand_replaced`); ``None`` otherwise.

        Only matters with ``overwrite_existing_files`` on: off, nothing
        existing is ever overwritten."""

        store = getattr(self, 'hand_replaced', None)
        sources = getattr(self, 'download_sources', None)
        if store is None and sources is None:
            return None
        try:
            existing = self.existing_filename_for(song, subdir)
            if existing is None:
                return None
            if store is not None and store.protected(existing):
                return existing
            if self._replaced_on_disk(existing, song):
                return existing
            return None
        except Exception:
            logger.opt(exception=True).debug('Hand-replaced check failed')
            return None

    def _replaced_on_disk(self, existing: str, song: dict[str, Any]) -> bool:
        """Whether *existing* (a file Downtify wrote) was swapped on disk
        since: its audio isn't what was written. Such a file is then
        remembered as replaced by hand, and the upload it came from is
        rejected for the song (issue #582)."""

        sources = getattr(self, 'download_sources', None)
        if sources is None:
            return False
        full = self.download_dir / existing
        if not sources.replaced_on_disk(existing, full):
            return False
        logger.info(
            '{} was replaced outside Downtify (its audio changed); keeping it',
            existing,
        )
        store = getattr(self, 'hand_replaced', None)
        if store is not None:
            store.mark(existing, 'disk')
        sources.reject_file_source(existing, track_keys(song))
        sources.record(existing, full, '', track_keys(song))
        return True

    def _skip_hand_replaced(
        self,
        song: dict[str, Any],
        existing: str,
        progress_cb: Optional[ProgressCallback],
    ) -> str:
        logger.info(
            'Keeping {}: its audio was replaced by hand, not downloading '
            'over it',
            existing,
        )
        _report(progress_cb, 100.0, 'Kept: audio replaced by hand')
        self._report_outcome(song, OUTCOME_SKIPPED, existing)
        return existing

    def _resolve_target_dir(self, subdir: Optional[str]) -> tuple[Path, str]:
        """Return ``(target_dir, relative_prefix)`` for an optional subdir.

        ``subdir`` may contain ``/`` separators to express a nested
        layout (e.g. ``<Artist>/<Album>``); each path component is
        sanitised individually so the separators survive. The
        ``relative_prefix`` is empty when ``subdir`` is not used and
        otherwise terminates with ``'/'`` so callers can build the
        download-dir-relative path with simple concatenation.
        """

        parts = self._subdir_parts(subdir)
        if not parts:
            return self.download_dir, ''
        rel = '/'.join(parts)
        return self.download_dir / Path(*parts), f'{rel}/'

    @staticmethod
    def _subdir_parts(subdir: Optional[str]) -> list[str]:
        """The folders of ``subdir`` (``/``-separated), each sanitised -
        see :meth:`_resolve_target_dir`."""

        if not subdir:
            return []
        return [
            sanitize_playlist_name(p) for p in subdir.split('/') if p.strip()
        ]

    def download(
        self,
        song: dict[str, Any],
        progress_cb: Optional[ProgressCallback] = None,
        subdir: Optional[str] = None,
    ) -> str:
        policy = getattr(self, 'download_policy', None)
        if policy is None:
            return self._download_inner(song, progress_cb, subdir)
        limit_getter = getattr(self, 'download_policy_limit', lambda: 0)
        try:
            limit_minutes = max(0, min(1440, int(limit_getter())))
        except (TypeError, ValueError, OverflowError):
            limit_minutes = 0
        try:
            attempt = policy.begin(song, limit_minutes * 60)
        except ValueError as exc:
            if str(exc) != 'identity_uncertain':
                raise
            return self._download_inner(song, progress_cb, subdir)
        successful = False
        try:
            attempt.check(force=True)
            result = self._download_inner(
                song, progress_cb, subdir, attempt.check
            )
            attempt.check(force=True)
            successful = bool(result) and not song.get('_monitor_release')
            return result
        finally:
            attempt.finish(successful=successful)

    def _download_inner(
        self,
        song: dict[str, Any],
        progress_cb: Optional[ProgressCallback] = None,
        subdir: Optional[str] = None,
        cancel_check=None,
    ) -> str:
        """Download ``song`` and return the resulting file name.

        When ``subdir`` is provided the file is written under
        ``download_dir/<sanitized_subdir>/`` and the returned name is
        relative to ``download_dir`` (``<subdir>/<file>.<ext>``). This
        is how playlist downloads are grouped into per-playlist folders.

        With ``overwrite_existing_files`` off, a song already anywhere in
        the library is not downloaded again; the existing file's name is
        returned instead (see :meth:`find_existing_download`). With it on
        and ``overwrite_keep_better``, a download that would replace a
        file of the same name and isn't as good leaves that file as it is
        and returns its name (see :meth:`_keep_if_worse`).

        However it ends, :attr:`on_outcome` hears of it.
        """

        def progress(*args):
            if cancel_check:
                cancel_check()
            if progress_cb:
                progress_cb(*args)

        _SLSKD_MISS.value = None
        _ATTEMPTS.value = []
        _ATTEMPTS.chosen = None

        try:
            if cancel_check:
                return self._download(song, progress, subdir, cancel_check)
            return self._download(song, progress_cb, subdir)
        except DownloadPolicyBlocked:
            raise
        except Exception as exc:
            chosen = getattr(_ATTEMPTS, 'chosen', None)
            if chosen:
                # The source was picked; fetching or saving its audio
                # is what failed.
                _note_attempt(chosen, ATTEMPT_FAILED, detail=str(exc))
            try:
                exc.source_attempts = list(_ATTEMPTS.value or [])
            except AttributeError:
                pass
            self._report_outcome(song, OUTCOME_FAILED)
            raise
        finally:
            _ATTEMPTS.value = None
            _ATTEMPTS.chosen = None

    def _download(
        self,
        song: dict[str, Any],
        progress_cb: Optional[ProgressCallback],
        subdir: Optional[str],
        cancel_check=None,
    ) -> str:
        # Same-song downloads take turns when they look at what's on disk:
        # with "Download again" off, so only one fetches the song; while
        # files are weighed, so none probes (or removes) another's staged
        # download.
        if (
            getattr(self, 'overwrite_existing_files', True)
            and not self._keeps_better_audio()
        ):
            return self._download_impl(song, progress_cb, subdir, cancel_check)
        with self._target_lock(song):
            return self._download_impl(song, progress_cb, subdir, cancel_check)

    def _download_impl(
        self,
        song: dict[str, Any],
        progress_cb: Optional[ProgressCallback],
        subdir: Optional[str],
        cancel_check=None,
    ) -> str:
        """:meth:`download` itself."""

        # A song sent to the music trash stays out until an admin restores
        # it or allows it again; like an exclusion, not a failed attempt.
        trash = getattr(self, 'trash_store', None)
        if trash is not None and trash.blocked(song):
            raise DownloadPolicyBlocked('library_trash_excluded')
        skip_existing = not self.overwrite_existing_files
        if skip_existing and self._can_resolve_path_early(song):
            existing = self.find_existing_download(song, subdir)
            if existing is not None:
                return self._skip_existing(song, existing, progress_cb)
        elif self._can_resolve_path_early(song):
            kept = self._hand_replaced_at(song, subdir)
            if kept is not None:
                return self._skip_hand_replaced(song, kept, progress_cb)

        # Known-long tracks are refused before any search or fetch.
        reject_overlong_song(song, self.max_track_duration_seconds)

        # Uploads found wrong for this song before are never picked again.
        rejected = self._rejected_sources(song)
        if song.get('youtube_id') in rejected or (
            song.get('source') == 'youtube' and song.get('song_id') in rejected
        ):
            song = {**song, '_match_by_metadata': True}

        known_video_id = (
            None if song.get('_match_by_metadata') else song.get('youtube_id')
        )
        if (
            not known_video_id
            and not song.get('_match_by_metadata')
            and song.get('source') == 'youtube'
        ):
            known_video_id = song.get('song_id')

        if not known_video_id:
            # Playlist rows lack year/track number; the per-track embed has
            # them, and they can feed the output path and the slskd match.
            song = spotify_mod.enrich_track_from_spotify_if_sparse(song)
            # A Deezer album/playlist row names only its lead artist.
            song = deezer_mod.enrich_track_from_deezer_if_sparse(song)
        # A known video is a candidate for an enabled YouTube provider,
        # not permission to bypass earlier sources or disabled providers.
        with excluding_sources(rejected):
            video_id, match, provider, local_source = self._resolve_source(
                song,
                progress_cb,
                **({'cancel_check': cancel_check} if cancel_check else {}),
            )
        if cancel_check:
            cancel_check()
        if provider:
            _ATTEMPTS.chosen = provider
        if (
            video_id
            and video_id == known_video_id
            and (not song.get('album_name') or not song.get('cover_url'))
        ):
            # We already have a target video, but the metadata is incomplete.
            # Look up the YT Music entry for THIS specific videoId so we
            # don't risk switching to a karaoke / cover that happens to
            # rank higher.
            try:
                match = find_match_for_video(song, video_id)
            except Exception:
                logger.opt(exception=True).debug('enrichment match failed')
                match = None

        if not video_id and local_source is None:
            source = (
                'a YouTube match'
                if all(
                    source in {'youtube-music', 'youtube'}
                    for source in self.audio_providers
                )
                else 'an audio match'
            )
            hint = (
                ' - turn SoundCloud on in Settings > Audio sources to '
                'download SoundCloud tracks'
                if soundcloud_track_url(song)
                and 'soundcloud' not in self.audio_providers
                else ''
            )
            raise NoAudioMatchError(
                f'Could not find {source} for {song.get("name")!r}{hint}'
            )

        song = self._with_album_override(enrich_from_match(song, match))

        # Sparse rows learn their duration from the per-track embed
        # above; re-check now that it is known.
        reject_overlong_song(song, self.max_track_duration_seconds)

        if not skip_existing:
            # The path is complete now (album, track number).
            kept = self._hand_replaced_at(song, subdir)
            if kept is not None:
                return self._skip_hand_replaced(song, kept, progress_cb)

        if local_source is not None:
            try:
                stored, copied_from = self._finalize_local_source(
                    song, local_source, provider, progress_cb, subdir
                )
            except _KeptExisting as kept:
                return self._reuse_existing(song, kept.existing, progress_cb)
            return self._downloaded(song, stored, provider, copied_from)

        if not skip_existing:
            try:
                return self._fetch_or_slskd(
                    song, video_id, progress_cb, subdir, provider, cancel_check
                )
            except _KeptExisting as kept:
                return self._reuse_existing(song, kept.existing, progress_cb)

        # Re-check after enrichment while the target lock is still held,
        # so every provider (including local slskd transfers) is serialized.
        existing = self.find_existing_download(song, subdir)
        if existing is not None:
            return self._skip_existing(song, existing, progress_cb)
        return self._fetch_or_slskd(
            song, video_id, progress_cb, subdir, provider, cancel_check
        )

    def _fetch_or_slskd(  # noqa: PLR0913, PLR0917
        self,
        song: dict[str, Any],
        video_id: str,
        progress_cb: Optional[ProgressCallback],
        subdir: Optional[str],
        provider: Optional[str],
        cancel_check=None,
    ) -> str:
        """Fetch *video_id* for *song* into the library. When that breaks,
        slskd's backup bands get their turn, as they do when the source
        has no match at all; the original error stands if they have
        nothing either."""

        try:
            filename = self._fetch_and_tag(
                song, video_id, progress_cb, subdir, provider
            )
        except (_KeptExisting, DownloadPolicyBlocked):
            raise
        except Exception as exc:
            local = self._slskd_after_broken_fetch(
                song, provider, exc, progress_cb, cancel_check
            )
            if local is None:
                raise
        else:
            return self._downloaded(
                song, filename, provider, source_id=video_id
            )
        stored, copied_from = self._finalize_local_source(
            song, local, 'slskd', progress_cb, subdir
        )
        return self._downloaded(song, stored, 'slskd', copied_from)

    def _slskd_after_broken_fetch(
        self,
        song: dict[str, Any],
        provider: Optional[str],
        error: Exception,
        progress_cb: Optional[ProgressCallback],
        cancel_check=None,
    ) -> Optional[Path]:
        """A file of slskd's backup bands for a song whose fetch from
        *provider* broke with *error*, from what slskd's search already
        found (just now, on this thread). ``None`` without one, or when
        the error will pass and the better file is worth waiting for."""

        pool = getattr(_SLSKD_POOL, 'value', None)
        if (
            pool is None
            or passing_error(error)
            or not self._slskd_backup_ready(pool)
        ):
            return None
        _note_attempt(provider or '', ATTEMPT_FAILED, detail=str(error))
        # Already noted, should this fail too.
        _ATTEMPTS.chosen = None
        logger.info(
            '{} broke for {!r} ({}); trying the slskd files kept as backup',
            provider,
            song.get('name'),
            error,
        )
        try:
            local = self._slskd_backup(
                song, pool, progress_cb, cancel_check
            )
        except DownloadPolicyBlocked:
            raise
        except Exception:
            logger.opt(exception=True).warning('The slskd backup failed')
            return None
        if local is not None:
            _ATTEMPTS.chosen = 'slskd'
        return local

    def _with_album_override(self, song: dict[str, Any]) -> dict[str, Any]:
        """*song* with what :attr:`album_override` says for its album."""

        hook = self.album_override
        if hook is None:
            return song
        try:
            override = hook(song)
        except Exception:
            logger.opt(exception=True).warning(
                'The album override failed for {!r}', song.get('name')
            )
            return song
        return {**song, **override} if override else song

    def _downloaded(
        self,
        song: dict[str, Any],
        filename: str,
        provider: Optional[str] = None,
        source: Optional[Path] = None,
        source_id: Optional[str] = None,
    ) -> str:
        """Tell :attr:`on_downloaded` that *filename* is new (which
        *provider* fetched it, the *source* file it was copied from, if
        any, and the upload - *source_id*, a YouTube video id or a
        SoundCloud track URL); returns it. A hook that fails is logged and
        ignored: the file is already there."""

        song = {**song, 'download_provider': provider or ''}
        if source is not None:
            song['download_source'] = str(source)
        if source_id:
            song['download_source_id'] = str(source_id)
        self._record_source(song, filename, source_id)
        library_name_index.note_saved(self.download_dir, filename)
        hook = self.on_downloaded
        if hook is not None:
            try:
                hook(song, filename)
            except Exception:
                logger.opt(exception=True).warning(
                    'The after-download hook failed for {}', filename
                )
        self._report_outcome(song, OUTCOME_COMPLETED, filename)
        return filename

    def _rejected_sources(self, song: dict[str, Any]) -> set[str]:
        """Uploads rejected for *song* (best effort: none on error)."""

        sources = getattr(self, 'download_sources', None)
        if sources is None:
            return set()
        try:
            return sources.rejected_for(song)
        except Exception:
            logger.opt(exception=True).debug('Rejected-source lookup failed')
            return set()

    def _record_source(
        self, song: dict[str, Any], filename: str, source_id: Optional[str]
    ) -> None:
        """Remember the upload *filename* was written from, and what its
        audio is, so a later swap on disk is noticed (best effort)."""

        sources = getattr(self, 'download_sources', None)
        if sources is None or not filename:
            return
        full = self.download_dir / filename
        if not full.is_file():
            # Left in place in slskd's folder: not a file Downtify wrote.
            return
        try:
            sources.record(filename, full, source_id or '', track_keys(song))
        except Exception:
            logger.opt(exception=True).debug(
                'Could not record the source of {}', filename
            )

    def _report_outcome(
        self, song: dict[str, Any], outcome: str, filename: str = ''
    ) -> None:
        """Tell :attr:`on_outcome` how a download ended (best effort)."""

        hook = self.on_outcome
        miss = getattr(_SLSKD_MISS, 'value', None)
        _SLSKD_MISS.value = None
        if hook is None:
            return
        if miss is not None:
            # slskd was asked first and had nothing: say why.
            song = {**song, 'slskd_miss': miss}
        try:
            hook(song, outcome, filename)
        except Exception:
            logger.opt(exception=True).warning(
                'The download outcome hook failed for {}', song.get('name')
            )

    def _target_location(
        self, song: dict[str, Any], subdir: Optional[str]
    ) -> tuple[Path, str, str]:
        """``(target_dir, rel_prefix, basename)`` for a new file of ``song``.

        Applies the organize-by-artist/album folders and any folders the
        output template adds, and creates the directory. The same place
        the existing-file lookups check (:meth:`_expected_location`).
        """

        with self._folder_case_lock:
            target_dir, rel_prefix, basename = self._expected_location(
                song, subdir
            )
            target_dir.mkdir(parents=True, exist_ok=True)
        return target_dir, rel_prefix, basename

    def _tag_file(
        self,
        final_path: Path,
        target_dir: Path,
        song: dict[str, Any],
        found: _LookupResults,
        *,
        save_album_cover: bool = True,
        lyrics_sidecar: Optional[Path] = None,
    ) -> bool:
        """Embed metadata, album cover.jpg and lyrics into ``final_path``.

        *lyrics_sidecar*: where the ``.lrc`` goes, when ``final_path`` is
        not yet where the song will live."""

        succeeded = True
        if found.genre:
            song = {**song, 'genre': found.genre}

        try:
            embed_metadata(
                final_path,
                song,
                download_cover=self.download_cover_art,
                cover_bytes=found.cover_bytes,
            )
        except Exception:
            succeeded = False
            logger.exception('Failed to embed metadata into {}', final_path)

        if self.download_cover_art and save_album_cover:
            try:
                self._save_album_cover(target_dir, song, found.cover_bytes)
            except Exception:
                succeeded = False
                logger.exception(
                    'Failed to write album cover in {}', target_dir
                )

        if found.lyrics is not None:
            try:
                embed_lyrics(
                    final_path,
                    found.lyrics,
                    sidecar=lyrics_sidecar,
                    embed_synced=self.lyrics_synced_only,
                )
            except Exception:
                succeeded = False
                logger.exception('Failed to embed lyrics into {}', final_path)

        # The recording's own ID (see downtify.metadata.isrc); a file without one
        # is no less a download.
        if found.isrc:
            isrc_mod.write(final_path, found.isrc)
        # Last, once every other tag is in: measuring reads the whole
        # file. A song that can't be measured is no less a download
        # either (replaygain.tag_file logs it and never raises).
        if getattr(self, 'write_replaygain', False):
            replaygain_mod.tag_file(final_path)
        return succeeded

    def _remove_slskd_source_after_import(
        self, source_path: Path, final_path: Path
    ) -> None:
        """Remove a completed slskd source only inside its configured root."""

        if source_path.is_symlink():
            logger.warning(
                'slskd: source cleanup skipped for symlink source={!r}',
                source_path,
            )
            return
        try:
            source = source_path.resolve(strict=True)
            destination = final_path.resolve(strict=True)
            source_root = Path(
                str(self.slskd_settings.get('source_dir') or '')
            ).resolve(strict=True)
        except OSError as exc:
            logger.warning(
                'slskd: source cleanup skipped; paths could not be verified '
                'source={!r} destination={!r} err={}',
                source_path,
                final_path,
                exc,
            )
            return
        if source == destination:
            return
        if not source.is_relative_to(source_root) or not source.is_file():
            logger.warning(
                'slskd: source cleanup skipped; file is outside the configured '
                'source folder source={!r} source_dir={!r}',
                source,
                source_root,
            )
            return
        try:
            source.unlink()
        except OSError as exc:
            logger.warning(
                'slskd: imported file is ready but source cleanup failed '
                'source={!r} destination={!r} err={}',
                source,
                destination,
                exc,
            )
            return
        logger.info(
            'slskd: removed source after successful import source={!r} '
            'destination={!r}',
            source,
            destination,
        )

    def _finalize_local_source(
        self,
        song: dict[str, Any],
        source_path: Path,
        provider: Optional[str],
        progress_cb: Optional[ProgressCallback],
        subdir: Optional[str],
    ) -> tuple[str, Optional[Path]]:
        """Tag a file a provider already downloaded (slskd) and return
        ``(its library path, the file it was copied from or None)``.

        With slskd's ``leave_in_place`` the file stays under the slskd
        folder and is returned with the virtual ``slskd/`` prefix (served
        via ``/media/slskd/...``); otherwise it's copied into the same
        destination a YouTube download would use, keeping its original
        format — slskd files are not transcoded — and the source is removed
        only after the imported file has been tagged and verified.
        """

        if provider == 'deemix':
            stored = library_stored_path(
                source_path,
                self.download_dir,
                slskd_dir_from_downloader(self),
                [Path(self.deemix_settings['source_dir'])],
            )
            _report(progress_cb, 100.0, 'Done', provider)
            return stored, None

        copied_from: Optional[Path] = None
        cleanup_source: Optional[Path] = None
        lookups = _MetadataLookups(self, song)
        try:
            if (
                provider == 'slskd'
                and self.slskd_settings.get('leave_in_place', True)
                # A song for an account's own folder is copied into it.
                and not user_folders.song_folder(song)
            ):
                final_path = source_path
                target_dir = source_path.parent
                stored = library_stored_path(
                    final_path,
                    self.download_dir,
                    slskd_dir_from_downloader(self),
                )
                in_place = True
            else:
                target_dir, rel_prefix, basename = self._target_location(
                    song, subdir
                )
                suffix = source_path.suffix or f'.{self.audio_format}'
                final_path = target_dir / f'{basename}{suffix}'
                if source_path.resolve() != final_path.resolve():
                    existing = self._guarded_files(target_dir, basename)
                    if existing:
                        # A transfer not as good as the file it would
                        # replace isn't copied, and stays where it is.
                        self._keep_if_worse(source_path, existing, rel_prefix)
                    shutil.copy2(source_path, final_path)
                    copied_from = source_path.resolve()
                    if provider == 'slskd':
                        cleanup_source = source_path
                stored = f'{rel_prefix}{final_path.name}'
                in_place = False
            found = lookups.collect()
        finally:
            lookups.cancel()
        if provider == 'slskd' and self.slskd_settings.get('keep_file_cover'):
            found = _keep_larger_file_cover(found, source_path)

        # Never drop a cover.jpg into slskd's own folders.
        tagged = self._tag_file(
            final_path,
            target_dir,
            song,
            found,
            save_album_cover=not in_place,
        )
        if cleanup_source is not None:
            if not tagged:
                logger.warning(
                    'slskd: retaining source because tagging failed '
                    'source={!r} destination={!r}',
                    cleanup_source,
                    final_path,
                )
                raise RuntimeError(
                    'Could not tag imported slskd file; source retained'
                )
            if not _valid_imported_audio(final_path):
                logger.warning(
                    'slskd: retaining source because imported file failed '
                    'audio verification source={!r} destination={!r}',
                    cleanup_source,
                    final_path,
                )
                raise RuntimeError(
                    'Imported slskd file failed verification; source retained'
                )
            self._remove_slskd_source_after_import(cleanup_source, final_path)
        _report(progress_cb, 100.0, 'Done', provider)
        return stored, copied_from

    @staticmethod
    def _progress_hook(
        progress_cb: Optional[ProgressCallback], provider: Optional[str]
    ) -> Callable[[dict[str, Any]], None]:
        """A yt-dlp progress hook forwarding to *progress_cb*.

        yt-dlp calls the hook for every downloaded chunk, and each report
        becomes a WebSocket broadcast scheduled on the event loop — only
        forward it when the whole-number percentage actually changes.
        """

        last_reported_pct = -1

        def hook(data: dict[str, Any]) -> None:
            nonlocal last_reported_pct
            if progress_cb is None:
                return
            try:
                status = data.get('status')
                if status == 'downloading':
                    total = (
                        data.get('total_bytes')
                        or data.get('total_bytes_estimate')
                        or 0
                    )
                    downloaded = data.get('downloaded_bytes') or 0
                    if total:
                        pct = min(95.0, downloaded / total * 95.0)
                        if int(pct) != last_reported_pct:
                            last_reported_pct = int(pct)
                            progress_cb(pct, 'Downloading', provider)
                elif status == 'finished':
                    progress_cb(96.0, 'Converting', provider)
            except Exception:
                logger.opt(exception=True).debug('progress hook error')

        return hook

    def _avoided_formats(self) -> frozenset[str]:
        """The formats to avoid (the global setting)."""

        return frozenset(
            (self.slskd_settings or {}).get('avoid_formats') or ()
        )

    def _youtube_original_spec(self) -> Optional[str]:
        """The yt-dlp format spec keeping YouTube's original audio when
        ``keep_youtube_original`` is on and an original isn't avoided
        (:func:`youtube_original_spec`), else ``None``: convert to the
        chosen format. "Original" already keeps the source's audio."""

        if not getattr(self, 'keep_youtube_original', False):
            return None
        if self.audio_format == 'original':
            return None
        return youtube_original_spec(self._avoided_formats())

    def _ydl_options(
        self, out_template: str, hook: Callable[[dict[str, Any]], None]
    ) -> tuple[dict[str, Any], bool]:
        """``(yt-dlp options, whether cookies are used)`` for one audio
        download to *out_template*."""

        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': out_template,
            'quiet': True,
            'noprogress': True,
            'logger': _YtdlpLogger(),
            'noplaylist': True,
            'nocheckcertificate': True,
            'overwrites': True,
            'progress_hooks': [hook],
            # Resilience against flaky DNS/network in containers.
            # googlevideo.com CDN hosts are short-lived shards and a single
            # transient EAI_AGAIN/timeout used to abort the whole download.
            'retries': 10,
            'fragment_retries': 10,
            'extractor_retries': 3,
            'socket_timeout': 30,
            # Player clients, the challenge solver and the Deno it runs:
            # the same for downloads, the player and the yt-dlp test.
            # Downtify's client list (above) avoids the `web` client most
            # gated by YouTube's bot check on datacenter IPs; `web` and
            # `web_embedded` need the challenge solver, which yt-dlp only
            # fetches when asked (henriquesebastiao/downtify#247).
            **ytdlp_runtime.youtube_options(),
            # Light pacing so we don't trigger 429 rate limits when the
            # user fires off multiple downloads back-to-back.
            'sleep_interval_requests': 1,
        }
        # Many container setups have IPv6 advertised but unroutable for
        # googlevideo.com, which surfaces as EAI_AGAIN on the AAAA lookup.
        # Setting DOWNTIFY_FORCE_IPV4=1 binds yt-dlp to IPv4 only.
        if os.getenv('DOWNTIFY_FORCE_IPV4', '').strip() in {
            '1',
            'true',
            'yes',
        }:
            ydl_opts['source_address'] = '0.0.0.0'

        # Cookies authenticate yt-dlp as a real browser session — needed
        # for age-restricted (explicit) tracks and whenever YouTube
        # challenges the download. The file comes either from
        # DOWNTIFY_COOKIES_FILE or from the settings UI upload, resolved
        # by the store in that order; DOWNTIFY_COOKIES_FROM_BROWSER takes
        # "<browser>" or "<browser>:<profile>" (e.g. "firefox" or
        # "chrome:Default").
        cookies_file = self._resolve_cookies_file()
        if cookies_file:
            ydl_opts['cookiefile'] = cookies_file
        cookies_browser = os.getenv(
            'DOWNTIFY_COOKIES_FROM_BROWSER', ''
        ).strip()
        if cookies_browser:
            parts = cookies_browser.split(':', 1)
            ydl_opts['cookiesfrombrowser'] = (
                (parts[0],) if len(parts) == 1 else (parts[0], parts[1])
            )

        return ydl_opts, bool(cookies_file or cookies_browser)

    @staticmethod
    def _private_cookiefile(
        ydl_opts: dict[str, Any],
    ) -> contextlib.AbstractContextManager[None]:
        """Per-download copy of the cookie jar, rotated cookies merged
        back afterwards - see :func:`downtify.sources.ytdlp.cookies.private_cookiefile`."""

        return private_cookiefile(ydl_opts)

    def fetch_audio(
        self,
        video_id: str,
        target_dir: Path,
        basename: str,
        *,
        song: dict[str, Any],
        progress_cb: Optional[ProgressCallback] = None,
        provider: Optional[str] = None,
        audio_format: Optional[str] = None,
    ) -> Path:
        """Download YouTube video *video_id*'s audio - or, when it is a
        SoundCloud track URL, that track's - as
        ``<target_dir>/<basename>.<audio_format>`` (default: the chosen
        format) and return the file - untagged. *song* only words the
        error when it fails."""

        fmt = audio_format or self.audio_format
        extract_format = 'best' if fmt == 'original' else fmt
        extract_bitrate = '' if fmt == 'original' else self.audio_bitrate
        out_template = str(target_dir / f'{basename}.%(ext)s')
        hook = self._progress_hook(progress_cb, provider)
        ydl_opts, has_cookies = self._ydl_options(out_template, hook)
        soundcloud = parse_soundcloud_url(video_id)
        # A caller's own format (Replace audio) and SoundCloud keep their
        # rules; everyday YouTube downloads may keep the original audio.
        original = (
            self._youtube_original_spec()
            if audio_format is None and soundcloud is None
            else None
        )
        copy = (
            {'copy_only': True, 'avoid': self._avoided_formats()}
            if original
            else {}
        )
        if original:
            ydl_opts['format'] = original
        if soundcloud is not None:
            url = soundcloud[1]
            # Without SoundCloud Go+ a Go+ track only streams a 30-second
            # preview: fail rather than file the preview as the song.
            ydl_opts['format'] = (
                'bestaudio[format_id!*=preview]/best[format_id!*=preview]'
            )
        else:
            url = f'https://music.youtube.com/watch?v={video_id}'
        try:
            extraction = self._run_readable(
                url,
                ydl_opts,
                lambda: self._ydl_options(out_template, hook)[0],
                (extract_format, extract_bitrate),
                target_dir,
                report=lambda percent, message: _report(
                    progress_cb, percent, message, provider
                ),
                **copy,
            )
        except _UnreadableFormat as bad:
            _discard_unreadable(bad.path, target_dir)
            raise _translate_download_error(
                bad.cause, song, has_cookies=has_cookies
            ) from bad.cause
        except Exception as exc:
            if soundcloud is None:
                ytdlp_health.report_failure(video_id, str(exc))
            if soundcloud is not None and _is_missing_format_error(exc):
                raise RuntimeError(
                    f'"{song.get("name") or "This track"}" only streams a '
                    '30-second preview on SoundCloud (a SoundCloud Go+ '
                    'track).'
                ) from exc
            raise _translate_download_error(
                exc, song, has_cookies=has_cookies
            ) from exc
        if soundcloud is None:
            ytdlp_health.report_success()

        return _downloaded_audio(target_dir, basename, fmt, extraction.written)

    def _run_readable(
        self,
        url: str,
        ydl_opts: dict[str, Any],
        fresh_opts: Callable[[], dict[str, Any]],
        extraction: tuple[str, str],
        target_dir: Path,
        report: Optional[Callable[[float, str], None]] = None,
        **copy: Any,
    ) -> _ExtractAudioPP:
        """:meth:`_run_ytdlp` with *extraction* (format, bitrate) and
        *copy* (``copy_only``, ``avoid``: see :class:`_ExtractAudioPP`),
        skipping formats YouTube served as bytes no audio tool can read -
        or, with :attr:`verify_downloaded_audio` on, as damaged audio (see
        :func:`_damaged_source`; the check's progress goes to *report*) -
        up to :data:`_UNREADABLE_RETRIES`: each one is removed from
        *target_dir* and left out of the next try, made with *fresh_opts*.
        Raises :class:`_UnreadableFormat` when every try was unreadable or
        damaged."""

        verify = bool(getattr(self, 'verify_downloaded_audio', True))
        base_format = ydl_opts['format']
        skipped: list[str] = []
        reloads = 0
        while True:
            try:
                return self._run_ytdlp(
                    url,
                    ydl_opts,
                    *extraction,
                    verify=verify,
                    report=report,
                    **copy,
                )
            except yt_dlp.utils.DownloadError as exc:
                # YouTube intermittently answers "The page needs to be
                # reloaded"; yt-dlp treats it as final (extractor_retries
                # doesn't cover it), yet the same video downloads fine a
                # few seconds later.
                if (
                    not _is_page_reload_error(exc)
                    or reloads >= _PAGE_RELOAD_RETRIES
                ):
                    raise
                reloads += 1
                logger.warning(
                    'YouTube asked to reload {} (retry {}/{})',
                    url,
                    reloads,
                    _PAGE_RELOAD_RETRIES,
                )
                time.sleep(_PAGE_RELOAD_BACKOFF_SECONDS * reloads)
                ydl_opts = fresh_opts()
                spec = base_format
                for format_id in skipped:
                    spec = _without_format(spec, format_id)
                ydl_opts['format'] = spec
            except _UnreadableFormat as bad:
                if (
                    not bad.format_id
                    or bad.format_id in skipped
                    or len(skipped) >= _UNREADABLE_RETRIES
                ):
                    raise
                _discard_unreadable(bad.path, target_dir)
                skipped.append(bad.format_id)
                logger.warning(
                    'Format {} of {} {}; downloading the next best format',
                    bad.format_id,
                    url,
                    bad.problem,
                )
                ydl_opts = fresh_opts()
                spec = base_format
                for format_id in skipped:
                    spec = _without_format(spec, format_id)
                ydl_opts['format'] = spec

    def _run_ytdlp(
        self,
        url: str,
        ydl_opts: dict[str, Any],
        extract_format: str,
        extract_bitrate: str,
        verify: bool = False,
        report: Optional[Callable[[float, str], None]] = None,
        copy_only: bool = False,
        avoid: Iterable[str] = (),
    ) -> _ExtractAudioPP:
        """One yt-dlp download of *url* with the audio extraction (which,
        with *verify*, first decodes the download once); raises
        :class:`_UnreadableFormat` when ffprobe found no audio in it, or
        it decoded damaged. Either way the download is left in place, not
        converted."""

        with (
            self._private_cookiefile(ydl_opts),
            yt_dlp.YoutubeDL(ydl_opts) as ydl,
        ):
            # Registered directly: `ydl_opts['postprocessors']` only
            # accepts yt-dlp's built-in postprocessors by name.
            extraction = _ExtractAudioPP(
                ydl,
                extract_format,
                extract_bitrate,
                verify,
                report,
                copy_only=copy_only,
                avoid=avoid,
            )
            ydl.add_post_processor(extraction, when='post_process')
            try:
                ydl.download([url])
            except Exception as exc:
                if extraction.unreadable is not None:
                    raise _UnreadableFormat(
                        *extraction.unreadable, exc
                    ) from exc
                if extraction.damaged is not None:
                    format_id, path, summary = extraction.damaged
                    raise _UnreadableFormat(
                        format_id,
                        path,
                        _DamagedAudio(summary),
                        problem=f'is damaged audio ({summary})',
                    ) from exc
                raise
        return extraction

    def _fetch_and_tag(
        self,
        song: dict[str, Any],
        video_id: str,
        progress_cb: Optional[ProgressCallback],
        subdir: Optional[str],
        provider: Optional[str] = None,
    ) -> str:
        target_dir, rel_prefix, basename = self._target_location(song, subdir)
        existing = self._guarded_files(target_dir, basename)

        # Genre, cover art and lyrics are looked up while yt-dlp downloads,
        # instead of one after another once it's done.
        lookups = _MetadataLookups(self, song)
        folder = self.ytdlp_folder
        with (
            folder.job() if folder else contextlib.nullcontext(target_dir)
        ) as work_dir:
            fetch = functools.partial(
                self.fetch_audio,
                video_id,
                work_dir,
                song=song,
                progress_cb=progress_cb,
                provider=provider,
            )
            try:
                if existing:
                    fetched = self._fetch_unless_worse(
                        fetch, work_dir, basename, existing, rel_prefix
                    )
                else:
                    fetched = fetch(basename)
                found = lookups.collect()
            finally:
                # A failed download shouldn't wait on lookups nobody will
                # use.
                lookups.cancel()

            final_path = target_dir / fetched.name
            if folder is None:
                self._tag_file(final_path, target_dir, song, found)
            else:
                # Converted and tagged in yt-dlp's folder; only a finished
                # song that plays goes into the library.
                if not _valid_imported_audio(fetched):
                    name = song.get('name') or 'this song'
                    raise RuntimeError(
                        f'The audio downloaded for "{name}" could not be read'
                    )
                self._tag_file(
                    fetched,
                    target_dir,
                    song,
                    found,
                    lyrics_sidecar=lyrics_mod.lrc_path_for(final_path),
                )
                folder.deliver(fetched, final_path, self.download_dir)
        _report(progress_cb, 100.0, 'Done', provider)
        return f'{rel_prefix}{final_path.name}'

    def _fetch_unless_worse(
        self,
        fetch: Callable[[str], Path],
        work_dir: Path,
        basename: str,
        existing: list[Path],
        rel_prefix: str,
    ) -> Path:
        """Download through *fetch* under a name the library scan skips
        (``<basename>.downtify-upgrade.<ext>``), then move it to
        ``<basename>.<ext>`` in *work_dir* - over the file of that name, if
        any - unless
        it is not as good as the library file it would replace or join
        (:meth:`_keep_if_worse` raises). It is weighed before it is tagged:
        the comparison reads only the audio, and a kept file then leaves
        nothing behind (no tags written, no ``.lrc``). Whatever is left of
        the staged download goes."""

        staging = f'{basename}{UPGRADE_STAGING_MARKER}'
        try:
            staged = fetch(staging)
            self._keep_if_worse(staged, existing, rel_prefix)
            final_path = work_dir / f'{basename}{staged.suffix}'
            os.replace(staged, final_path)
            return final_path
        finally:
            _remove_staging(work_dir, staging)


class _LookupResults:
    """What :class:`_MetadataLookups` found (``None`` = nothing / failed)."""

    def __init__(
        self,
        genre: Optional[str],
        cover_bytes: Optional[bytes],
        lyrics: Any,
        isrc: Optional[str] = None,
    ) -> None:
        self.genre = genre
        self.cover_bytes = cover_bytes
        self.lyrics = lyrics
        self.isrc = isrc


class _MetadataLookups:
    """Genre, cover-art, lyrics and ISRC lookups for one song, run in
    parallel.

    They depend only on the song's metadata, not on the audio file, so
    callers start them while the audio itself is being fetched. The cover
    is fetched once and reused for the embedded art and cover.jpg.
    """

    def __init__(self, downloader: Downloader, song: dict[str, Any]) -> None:
        self._song = song
        self._pool = ThreadPoolExecutor(
            max_workers=4, thread_name_prefix='downtify-metadata'
        )
        self._isrc = (
            self._pool.submit(isrc_mod.lookup, song)
            if getattr(downloader, 'write_isrc', True)
            else None
        )
        self._genre = (
            None
            if song.get('genre')
            else self._pool.submit(_fetch_itunes_genre, song)
        )
        self._cover = (
            self._pool.submit(
                _download_cover_meeting,
                song,
                cover_goal(getattr(downloader, 'cover_min_resolution', 0)),
            )
            if downloader.download_cover_art
            else None
        )
        self._lyrics = (
            self._pool.submit(
                # The keyword only when it's on: the call stays as it was.
                functools.partial(lyrics_mod.fetch, synced_only=True)
                if getattr(downloader, 'lyrics_synced_only', False)
                else lyrics_mod.fetch,
                song,
                downloader.lyrics_providers,
                downloader.lyrics_cache,
            )
            if downloader.lyrics_providers
            else None
        )

    def collect(self) -> _LookupResults:
        return _LookupResults(
            genre=_lookup_result(
                self._genre, 'iTunes genre lookup', self._song
            ),
            cover_bytes=_lookup_result(
                self._cover, 'Cover download', self._song
            ),
            lyrics=_lookup_result(
                self._lyrics, 'Lyrics fetch', self._song, error=True
            ),
            isrc=_lookup_result(self._isrc, 'ISRC lookup', self._song),
        )

    def cancel(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


def _report(
    progress_cb: Optional[ProgressCallback],
    pct: float,
    message: str,
    provider: Optional[str] = None,
) -> None:
    if progress_cb is not None:
        progress_cb(pct, message, provider)


def _lookup_result(
    future: Optional[Future],
    label: str,
    song: dict[str, Any],
    *,
    error: bool = False,
) -> Any:
    """Result of one of ``_fetch_and_tag``'s concurrent metadata lookups.

    A failed lookup never fails the download: it's logged (at ERROR when
    ``error`` is set, DEBUG otherwise) and treated as "nothing found".
    """

    if future is None:
        return None
    try:
        return future.result()
    except Exception:
        log = logger.opt(exception=True)
        (log.error if error else log.debug)(
            '{} failed for {!r}', label, song.get('name')
        )
        return None


def _download_cover(url: str) -> Optional[bytes]:
    """The cover at *url*. A small Spotify cover (300 or 64 px) is asked
    for at Spotify's 640 px size first, and at *url* as given only when
    that fails. A playlist picture is first asked for in a bigger size
    its service has but doesn't list (Spotify's 1280 px, Deezer's
    1200 px; see :mod:`downtify.tagging.cover_variants`)."""

    if not url:
        return None
    # Not every picture has the bigger size, so a miss quietly moves on.
    for bigger in cover_variants.larger_variants(url):
        data = _fetch_cover(bigger, quiet=True)
        if data and image_short_side(data):
            return data
    largest = spotify_mod.largest_cover_url(url)
    if largest != url:
        data = _fetch_cover(largest)
        if data:
            return data
    return _fetch_cover(url)


def _fetch_cover(url: str, *, quiet: bool = False) -> Optional[bytes]:
    try:
        response = httpx.get(url, timeout=15)
        response.raise_for_status()
    except Exception:
        if quiet:
            logger.debug('No cover art at {}', url)
        else:
            logger.opt(exception=True).warning(
                'Failed to fetch cover art {}', url
            )
        return None
    return response.content


def cover_goal(minimum: int) -> int:
    """The cover size a download aims for: the "Cover size" setting
    (1200px by default), or the "Minimum cover size" when larger. A
    track's own cover below it is swapped for the largest the cover
    sources have (:func:`_download_cover_meeting`) - Spotify's largest
    is 640px, so a Spotify track's cover is always looked for."""

    return max(int(minimum or 0), cover_resolution())


def _download_cover_meeting(
    song: dict[str, Any], minimum: int, *, largest: bool = False
) -> Optional[bytes]:
    """The track's cover, or a larger one when it is under *minimum*.

    The cover the song's source offers (``song['cover_url']``) is used
    as long as its short side reaches *minimum* pixels (0 = always).
    Below that, Spotify, iTunes and YouTube Music are asked for the same
    release's art (:func:`downtify.tagging.cover_sources.best_cover`) and the
    largest image wins - the minimum is a floor, not a fixed size. When
    no source reaches it, the largest found is still embedded rather
    than none.

    With *largest* (the "Always use the largest cover" setting) those
    sources are asked on every download, whatever the minimum: a YouTube
    Music cover tops out around 1200 px and a Spotify one at 640 px,
    while iTunes usually has the same release at 1200 px.
    """

    data = _download_cover(song.get('cover_url', ''))
    if minimum <= 0 and not largest:
        return data
    have = image_short_side(data) if data else 0
    if have >= minimum and not largest:
        return data
    current = (
        cover_sources.CoverCandidate(source='download', data=data, width=have)
        if data
        else None
    )
    try:
        better = cover_sources.best_cover(song, current=current)
    except Exception:
        logger.opt(exception=True).info('Larger cover lookup failed')
        better = None
    if better is not None:
        data, have = better.data, better.width
    if have < minimum:
        logger.info(
            'No cover of at least {}px for {} - {}; using {}px',
            minimum,
            ', '.join(song.get('artists') or []),
            song.get('name', ''),
            have,
        )
    return data


def save_playlist_cover(cover_url: str, m3u_path: Path) -> Optional[Path]:
    """Save a playlist's cover art next to its M3U file.

    Writes ``<playlist-name>.jpg`` beside *m3u_path*, reusing whatever
    URL the caller resolved as the largest cover art the source
    (Spotify or YouTube Music) offers for that playlist — both always
    serve JPEG for these URLs, so the extension is fixed rather than
    sniffed from the response. Returns the written path, or ``None``
    when there's no cover URL, the fetch fails, or the file can't be
    written. A file that already holds this very picture is left as it
    is (and its path returned), so a media server sees no change.
    """

    data = _download_cover(cover_url)
    if not data:
        return None
    cover_path = m3u_path.with_suffix('.jpg')
    try:
        if cover_path.is_file() and cover_path.read_bytes() == data:
            return cover_path
    except OSError:
        pass
    try:
        # The cover can land before the first track, so the playlist's
        # folder may not exist yet.
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        cover_path.write_bytes(data)
    except OSError:
        logger.opt(exception=True).warning(
            'Could not write playlist cover {}', cover_path
        )
        return None
    return cover_path


def _album_track_index_for_tags(
    song: dict[str, Any],
) -> tuple[Optional[int], Optional[int]]:
    """Normalize ``track_number`` / ``album_track_total`` for tagging frames."""
    raw_n = song.get('track_number')
    raw_tot = song.get('album_track_total')
    try:
        n = int(raw_n)
    except (TypeError, ValueError):
        return None, None
    if n <= 0:
        return None, None
    tot: Optional[int] = None
    if raw_tot is not None and raw_tot != '':
        try:
            t = int(raw_tot)
        except (TypeError, ValueError):
            pass
        else:
            if t > 0:
                tot = t
    return n, tot


def _recording_date_for_tags(song: dict[str, Any]) -> str:
    """Prefer full ``YYYY-MM-DD`` from Spotify; fall back to year-only."""

    rd = str(song.get('release_date') or '').strip()
    if rd:
        return rd
    return str(song.get('year') or '').strip()


def _album_artist_for_tags(song: dict[str, Any]) -> Optional[str]:
    """The album-artist tag: the album artist the source declares (the
    same on every track of an album, which media servers group albums by),
    else the track's first artist. Never inferred from how many artists a
    track has - a guest on one track doesn't make an album a compilation;
    "Various Artists" only comes from the source (see ``album_artist.py``).
    """

    if song.get('compilation'):
        return VARIOUS_ARTISTS
    album_artist = str(song.get('album_artist') or '').strip()
    if album_artist:
        return album_artist
    artists = song.get('artists') or []
    first = str(artists[0]).strip() if artists else ''
    return first or None


def _release_type_for_tags(song: dict[str, Any]) -> str:
    """YouTube Music's release classification ('album'/'single'/'ep'),
    lower-cased to match the MusicBrainz Picard tagging convention used
    by most taggers/media servers (``MusicBrainz Album Type`` / Vorbis
    ``RELEASETYPE`` / the MP4 freeform equivalent)."""

    return str(song.get('release_type') or '').strip().lower()


def _keep_larger_file_cover(
    found: '_LookupResults', source: Path
) -> '_LookupResults':
    """*found* with the cover the downloaded file came with, when that
    one is larger than the fetched cover (the slskd ``keep_file_cover``
    setting): shared files often carry the release's full-size artwork,
    larger than YouTube Music's or Spotify's. A file without a cover, or
    with a smaller or unreadable one, changes nothing."""

    try:
        data, _mime = extract_embedded_cover(source)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not read the cover of {}', source
        )
        return found
    if not data:
        return found
    own = image_short_side(data)
    fetched = image_short_side(found.cover_bytes) if found.cover_bytes else 0
    if own <= fetched:
        return found
    logger.info(
        "Keeping the file's own {}px cover over the fetched {}px one: {}",
        own,
        fetched,
        source.name,
    )
    found.cover_bytes = data
    return found


def embed_metadata(
    path: Path,
    song: dict[str, Any],
    *,
    download_cover: bool = True,
    cover_bytes: Optional[bytes] = None,
) -> None:
    if not path.exists():
        return

    title = song.get('name', '')
    artists = song.get('artists') or []
    album_artist = _album_artist_for_tags(song)
    # Only ever added, never removed: a file re-tagged by the library
    # upgrade (whose song has no `compilation`) keeps its flag.
    compilation = bool(song.get('compilation'))
    album = song.get('album_name', '') or ''
    recording_date = _recording_date_for_tags(song)
    genre = (song.get('genre') or '').strip()
    release_type = _release_type_for_tags(song)
    # Only ever added: a file is never un-flagged by a song that doesn't say.
    explicit = bool(song.get('explicit'))
    if not download_cover:
        cover_bytes = None
    elif cover_bytes is None:
        cover_bytes = _download_cover(song.get('cover_url', ''))
    track_number, album_track_total = _album_track_index_for_tags(song)
    if track_number is None:
        logger.info(
            'Tag embed: no track_number/disc position for file={} '
            'song_id={} title={!r} raw_track_number={!r} raw_total={!r}',
            path.name,
            song.get('song_id'),
            title,
            song.get('track_number'),
            song.get('album_track_total'),
        )
    if not recording_date:
        logger.info(
            'Tag embed: no recording date (year/release_date) for file={} '
            'song_id={} title={!r} raw_year={!r} raw_release_date={!r}',
            path.name,
            song.get('song_id'),
            title,
            song.get('year'),
            song.get('release_date'),
        )
    logger.debug(
        'Tag embed summary: {} track={}/{} date={!r}',
        path.name,
        track_number,
        album_track_total,
        recording_date,
    )

    suffix = path.suffix.lower().lstrip('.')

    if suffix == 'mp3':
        _tag_mp3(
            path,
            title,
            artists,
            album_artist,
            album,
            recording_date,
            genre,
            cover_bytes,
            track_number,
            album_track_total,
            release_type,
            explicit,
            compilation=compilation,
        )
    elif suffix in {'m4a', 'mp4', 'aac'}:
        _tag_mp4(
            path,
            title,
            artists,
            album_artist,
            album,
            recording_date,
            genre,
            cover_bytes,
            track_number,
            album_track_total,
            release_type,
            explicit,
            compilation=compilation,
        )
    elif suffix == 'flac':
        _tag_flac(
            path,
            title,
            artists,
            album_artist,
            album,
            recording_date,
            genre,
            cover_bytes,
            track_number,
            album_track_total,
            release_type,
            explicit,
            compilation=compilation,
        )
    elif suffix in {'ogg', 'oga'}:
        _tag_ogg_vorbis(
            path,
            title,
            artists,
            album_artist,
            album,
            recording_date,
            genre,
            cover_bytes,
            track_number,
            album_track_total,
            release_type,
            explicit,
            compilation=compilation,
        )
    elif suffix == 'opus':
        _tag_opus(
            path,
            title,
            artists,
            album_artist,
            album,
            recording_date,
            genre,
            cover_bytes,
            track_number,
            album_track_total,
            release_type,
            explicit,
            compilation=compilation,
        )


def _tag_mp3(
    path: Path,
    title: str,
    artists: list[str],
    album_artist: Optional[str],
    album: str,
    year: str,
    genre: str,
    cover_bytes: Optional[bytes],
    track_number: Optional[int],
    album_track_total: Optional[int],
    release_type: str = '',
    explicit: bool = False,
    *,
    compilation: bool = False,
) -> None:
    audio = MP3(str(path), ID3=ID3)
    if audio.tags is None:
        audio.add_tags()
    audio.tags.delall('APIC')
    audio.tags.add(TIT2(encoding=3, text=title))
    if artists:
        audio.tags.add(TPE1(encoding=3, text='; '.join(artists)))
        # One value per artist (MusicBrainz Picard's ARTISTS), so readers
        # never have to split "Earth, Wind & Fire" on its comma.
        audio.tags.add(TXXX(encoding=3, desc='ARTISTS', text=list(artists)))
    if album_artist:
        audio.tags.add(TPE2(encoding=3, text=album_artist))
    if compilation:
        audio.tags.add(TCMP(encoding=3, text='1'))
    if album:
        audio.tags.add(TALB(encoding=3, text=album))
    if track_number is not None:
        trck = (
            f'{track_number}/{album_track_total}'
            if album_track_total is not None
            else str(track_number)
        )
        audio.tags.add(TRCK(encoding=3, text=trck))
        # Downtify never handles multi-disc releases, so this is always "1" -
        # but writing it is not just cosmetic: media servers/taggers that
        # read a missing disc tag as 0 (rather than defaulting to 1) will
        # otherwise fail to match this track against the same recording
        # tagged by another source, since disc position is compared
        # alongside track position.
        audio.tags.add(TPOS(encoding=3, text='1'))
    if year:
        audio.tags.add(TDRC(encoding=3, text=year))
    if genre:
        audio.tags.add(TCON(encoding=3, text=genre))
    if release_type:
        audio.tags.delall('TXXX:MusicBrainz Album Type')
        audio.tags.add(
            TXXX(
                encoding=3,
                desc='MusicBrainz Album Type',
                text=release_type,
            )
        )
    if explicit:
        audio.tags.delall(f'TXXX:{ADVISORY_TAG}')
        audio.tags.add(
            TXXX(encoding=3, desc=ADVISORY_TAG, text=ADVISORY_EXPLICIT)
        )
    if cover_bytes:
        audio.tags.add(
            APIC(
                encoding=3,
                mime='image/jpeg',
                type=3,
                desc='Cover',
                data=cover_bytes,
            )
        )
    # ID3v2.3 has no UTF-8 text encoding (only Latin-1/UTF-16), so saving
    # v2.3 frames created with encoding=3 forces mutagen to transcode them
    # to UTF-16 on write. That conversion corrupts the tail of the frame
    # (observed: the last 1-2 characters replaced with garbage code
    # points), which then desyncs the ID3 reader for every frame that
    # follows TIT2 — silently dropping artist/album/genre/date/track
    # number/cover on read. v2.4 supports UTF-8 natively, so no forced
    # transcode happens.
    audio.save(v2_version=4)


def _tag_mp4(
    path: Path,
    title: str,
    artists: list[str],
    album_artist: Optional[str],
    album: str,
    year: str,
    genre: str,
    cover_bytes: Optional[bytes],
    track_number: Optional[int],
    album_track_total: Optional[int],
    release_type: str = '',
    explicit: bool = False,
    *,
    compilation: bool = False,
) -> None:
    audio = MP4(str(path))
    audio['\xa9nam'] = title
    if artists:
        audio['\xa9ART'] = artists
        audio['----:com.apple.iTunes:ARTISTS'] = [
            MP4FreeForm(a.encode('utf-8')) for a in artists
        ]
    if album_artist:
        audio['aART'] = [album_artist]
    if compilation:
        audio['cpil'] = True
    if album:
        audio['\xa9alb'] = album
    if track_number is not None:
        total = album_track_total if album_track_total is not None else 0
        audio['trkn'] = [(track_number, total)]
        # see the matching comment in _tag_mp3 for why disc=1 is always written
        audio['disk'] = [(1, 0)]
    if year:
        audio['\xa9day'] = year
    if genre:
        audio['\xa9gen'] = genre
    if release_type:
        audio['----:com.apple.iTunes:MusicBrainz Album Type'] = [
            MP4FreeForm(release_type.encode('utf-8'))
        ]
    if explicit:
        audio[MP4_ADVISORY_ATOM] = [int(ADVISORY_EXPLICIT)]
    if cover_bytes:
        audio['covr'] = [
            MP4Cover(cover_bytes, imageformat=MP4Cover.FORMAT_JPEG)
        ]
    audio.save()


def _tag_flac(
    path: Path,
    title: str,
    artists: list[str],
    album_artist: Optional[str],
    album: str,
    year: str,
    genre: str,
    cover_bytes: Optional[bytes],
    track_number: Optional[int],
    album_track_total: Optional[int],
    release_type: str = '',
    explicit: bool = False,
    *,
    compilation: bool = False,
) -> None:
    audio = FLAC(str(path))
    audio['title'] = title
    if artists:
        audio['artist'] = artists
        audio['artists'] = artists
    if album_artist:
        audio['albumartist'] = album_artist
    if compilation:
        audio['compilation'] = '1'
    if album:
        audio['album'] = album
    if track_number is not None:
        audio['tracknumber'] = str(track_number)
        if album_track_total is not None:
            audio['tracktotal'] = str(album_track_total)
        # see the matching comment in _tag_mp3 for why disc=1 is always written
        audio['discnumber'] = '1'
    if year:
        audio['date'] = year
    if genre:
        audio['genre'] = genre
    if release_type:
        audio['releasetype'] = release_type
    if explicit:
        audio[ADVISORY_TAG] = ADVISORY_EXPLICIT
    if cover_bytes:
        picture = Picture()
        picture.data = cover_bytes
        picture.type = 3
        picture.mime = 'image/jpeg'
        audio.clear_pictures()
        audio.add_picture(picture)
    audio.save()


def _tag_ogg_vorbis(
    path: Path,
    title: str,
    artists: list[str],
    album_artist: Optional[str],
    album: str,
    year: str,
    genre: str,
    cover_bytes: Optional[bytes],
    track_number: Optional[int],
    album_track_total: Optional[int],
    release_type: str = '',
    explicit: bool = False,
    *,
    compilation: bool = False,
) -> None:
    audio = OggVorbis(str(path))
    _apply_vorbis_comments(
        audio,
        title,
        artists,
        album_artist,
        album,
        year,
        genre,
        cover_bytes,
        track_number,
        album_track_total,
        release_type,
        explicit,
        compilation=compilation,
    )
    audio.save()


def _tag_opus(
    path: Path,
    title: str,
    artists: list[str],
    album_artist: Optional[str],
    album: str,
    year: str,
    genre: str,
    cover_bytes: Optional[bytes],
    track_number: Optional[int],
    album_track_total: Optional[int],
    release_type: str = '',
    explicit: bool = False,
    *,
    compilation: bool = False,
) -> None:
    audio = OggOpus(str(path))
    _apply_vorbis_comments(
        audio,
        title,
        artists,
        album_artist,
        album,
        year,
        genre,
        cover_bytes,
        track_number,
        album_track_total,
        release_type,
        explicit,
        compilation=compilation,
    )
    audio.save()


def _apply_vorbis_comments(
    audio,
    title,
    artists,
    album_artist,
    album,
    year,
    genre,
    cover_bytes: Optional[bytes],
    track_number: Optional[int],
    album_track_total: Optional[int],
    release_type: str = '',
    explicit: bool = False,
    *,
    compilation: bool = False,
):
    audio['title'] = title
    if artists:
        audio['artist'] = artists
        audio['artists'] = artists
    if album_artist:
        audio['albumartist'] = album_artist
    if compilation:
        audio['compilation'] = '1'
    if album:
        audio['album'] = album
    if track_number is not None:
        audio['TRACKNUMBER'] = str(track_number)
        if album_track_total is not None:
            audio['TRACKTOTAL'] = str(album_track_total)
        # see the matching comment in _tag_mp3 for why disc=1 is always written
        audio['DISCNUMBER'] = '1'
    if year:
        audio['date'] = year
    if release_type:
        audio['RELEASETYPE'] = release_type
    if explicit:
        audio[ADVISORY_TAG] = ADVISORY_EXPLICIT
    if genre:
        audio['genre'] = genre
    if cover_bytes:
        picture = Picture()
        picture.data = cover_bytes
        picture.type = 3
        picture.mime = 'image/jpeg'
        picture_data = picture.write()
        encoded_data = base64.b64encode(picture_data).decode('ascii')
        audio['metadata_block_picture'] = [encoded_data]


def embed_lyrics(
    path: Path,
    lyrics: 'lyrics_mod.Lyrics',
    *,
    sidecar: Optional[Path] = None,
    embed_synced: bool = False,
) -> None:
    """Embed plain lyrics into the audio tag and write a .lrc sidecar
    when synced lyrics are available; with *embed_synced*, the tag gets
    the synced text too."""

    lyrics_mod.write_to_file(
        path, lyrics, sidecar=sidecar, embed_synced=embed_synced
    )
