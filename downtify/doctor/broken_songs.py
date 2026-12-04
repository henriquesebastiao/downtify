"""Doctor: songs in the library that don't play, and what unfinished
downloads left behind.

A download stopped part-way (an error, a stop, a restart) could leave an
empty or cut-off file under the song's name, or yt-dlp's own pieces
(``.part``, ``.ytdl``, the upstream ``.webm``) beside the real songs.
Newer versions download in a folder of their own
(:mod:`downtify.sources.ytdlp.folder`), but what an older one left is still
there. :func:`scan` finds both:

* **broken songs** - an audio file that is empty, or that can't be read
  as audio (no length); with the thorough check also one that reads but
  decodes damaged (far shorter than it says, or with many decoding
  errors, as YouTube's Premium Opus stream sometimes arrives). The
  Doctor downloads them again
  (``doctor_routes``), working out which song each one is with
  :func:`song_for`.
* **leftovers** - pieces of unfinished downloads; they are never a song
  and can be removed.

Pure apart from reading the files it is given.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from loguru import logger
from mutagen import File as MutagenFile

#: Audio the library lists (what a broken song can be).
AUDIO_EXTENSIONS = frozenset({
    'mp3',
    'flac',
    'ogg',
    'opus',
    'm4a',
    'aac',
    'wav',
    'aiff',
    'wma',
    'alac',
    'ape',
    'wv',
})
#: What yt-dlp leaves while it works: its partial file and fragment
#: pieces, its resume state, the ffmpeg step's working copy, the upstream
#: ``.webm``, and Downtify's own copy on its way in from another disk.
_LEFTOVER = re.compile(
    r'(\.part|\.part-frag\d+(\.part)?|\.ytdl|\.temp\.[a-z0-9]+|\.webm'
    r'|\.downtify-moving)$',
    re.IGNORECASE,
)
#: Changed this recently, a file may still be being written.
RECENT_SECONDS = 15 * 60

REASON_EMPTY = 'empty'
REASON_UNREADABLE = 'unreadable'
#: Readable, but decoding it falls clearly short of its stated length or
#: prints many errors (the thorough check only, see :func:`scan`).
REASON_DAMAGED = 'damaged'


@dataclass
class Finding:
    file: str  # relative to the library root, ``/``-separated
    size: int
    reason: str = ''  # REASON_* for a broken song, '' for a leftover
    #: What decoding found, for a damaged song (``'2:38 of 59:29
    #: decoded, 0 decoding errors'``).
    detail: str = ''


def damage(path: Path, decode: Callable[[Path], str]) -> str:
    """What *decode* found when *path* is damaged, ``''`` when it decodes
    fine or can't be checked (logged: one file ffmpeg can't open must not
    end a thorough scan of thousands)."""

    try:
        return decode(path)
    except Exception as exc:
        logger.warning('doctor: could not decode {}: {}', path, exc)
        return ''


def is_leftover(name: str) -> bool:
    return bool(_LEFTOVER.search(name))


def broken_reason(path: Path) -> str:
    """``''`` when *path* plays, else why not (``REASON_*``)."""

    try:
        if path.stat().st_size <= 0:
            return REASON_EMPTY
        audio = MutagenFile(path)
        if audio is None or float(audio.info.length or 0) <= 0:
            return REASON_UNREADABLE
    except Exception:
        return REASON_UNREADABLE
    return ''


def _files(root: Path) -> Iterator[tuple[Path, os.stat_result]]:
    for folder, dirs, names in os.walk(root):
        # Hidden folders are Downtify's or the system's (.trash, ...).
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        for name in sorted(names):
            path = Path(folder, name)
            try:
                info = path.stat()
            except OSError:
                continue
            yield path, info


def scan(
    root: Path,
    *,
    now: float,
    progress: Optional[Callable[[int, int], None]] = None,
    should_stop: Callable[[], bool] = lambda: False,
    decode: Optional[Callable[[Path], str]] = None,
) -> tuple[list[Finding], list[Finding]]:
    """``(broken songs, leftovers)`` under *root*. Files changed in the
    last :data:`RECENT_SECONDS` are left out: a download may be writing
    them.

    With *decode* (the thorough check, see
    :func:`downtify.downloads.downloader.audio_damage`) every song that
    reads is also decoded once, and one that decodes damaged is listed
    too (:data:`REASON_DAMAGED`). That takes about as long as playing
    the library at high speed, so progress is reported for every file."""

    audio: list[tuple[Path, int]] = []
    leftovers: list[Finding] = []
    for path, info in _files(root):
        if now - info.st_mtime < RECENT_SECONDS:
            continue
        name = path.name
        rel = path.relative_to(root).as_posix()
        if is_leftover(name):
            leftovers.append(Finding(rel, info.st_size))
            continue
        ext = name.rpartition('.')[2].lower()
        if not name.startswith('.') and ext in AUDIO_EXTENSIONS:
            audio.append((path, info.st_size))
    broken: list[Finding] = []
    every = 1 if decode is not None else 200
    for index, (path, size) in enumerate(audio):
        if should_stop():
            break
        if progress is not None and index % every == 0:
            progress(index, len(audio))
        reason, detail = broken_reason(path), ''
        if not reason and decode is not None:
            detail = damage(path, decode)
            reason = REASON_DAMAGED if detail else ''
        if reason:
            broken.append(
                Finding(
                    path.relative_to(root).as_posix(), size, reason, detail
                )
            )
    if progress is not None:
        progress(len(audio), len(audio))
    return broken, leftovers


# ---------------------------------------------------------------------------
# Which song a broken file is
# ---------------------------------------------------------------------------


_TRACK_PREFIX = re.compile(r'^\d{1,3}[\s.\-_]+')


def song_from_tags(path: Path) -> Optional[dict[str, Any]]:
    """``{name, artists, album_name}`` from whatever tags *path* still
    has, or ``None``."""

    try:
        tags = MutagenFile(path, easy=True)
    except Exception:
        return None
    if tags is None or not getattr(tags, 'tags', None):
        return None
    title = (tags.get('title') or [''])[0].strip()
    artists = [a.strip() for a in tags.get('artist') or [] if a.strip()]
    if not title or not artists:
        return None
    song: dict[str, Any] = {'name': title, 'artists': artists}
    album = (tags.get('album') or [''])[0].strip()
    if album:
        song['album_name'] = album
    return song


def song_from_name(path: Path) -> Optional[dict[str, Any]]:
    """``{name, artists}`` from a file named ``Artist - Title`` (the
    default file name), or ``None``."""

    stem = _TRACK_PREFIX.sub('', path.stem).strip()
    artist, sep, title = stem.partition(' - ')
    if not sep or not artist.strip() or not title.strip():
        return None
    artists = [a.strip() for a in artist.split(',') if a.strip()]
    return {'name': title.strip(), 'artists': artists}


def song_for(
    path: Path,
    spotify_id: Optional[str],
    track_from_id: Callable[[str], dict[str, Any]],
    find_track: Optional[
        Callable[[str, str], Optional[dict[str, Any]]]
    ] = None,
) -> tuple[Optional[dict[str, Any]], str]:
    """``(song, how)`` for broken *path*: the Spotify track Downtify
    recorded for it (``'spotify'``), else its tags (``'tags'``), else its
    file name (``'name'``); ``(None, '')`` when none tells.

    A song known only by its tags or name is looked up with
    *find_track(title, artist)* (an exact match, see
    :func:`downtify.metadata.deezer.find_track`), so it downloads with its album
    and number (``'tags+deezer'``, ``'name+deezer'``)."""

    if spotify_id:
        try:
            song = track_from_id(spotify_id)
        except Exception:
            song = {}
        if song.get('name'):
            return song, 'spotify'
    for how, find in (('tags', song_from_tags), ('name', song_from_name)):
        song = find(path)
        if not song:
            continue
        if find_track is not None:
            try:
                found = find_track(song['name'], song['artists'][0])
            except Exception:
                found = None
            if found and found.get('name'):
                return found, f'{how}+deezer'
        return song, how
    return None, ''
