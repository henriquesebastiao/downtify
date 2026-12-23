"""ISRC codes: the recording's own ID, written into every download.

An ISRC (International Standard Recording Code) is the code a label gives
a recording - ``USCM51600061`` is Drake's *Keep The Family Close* - and
every streaming catalogue carries it. Two files with the same ISRC hold
the same recording whatever their titles say (*Tum Hi Ho* and *Tum Hi Ho
(From "Aashiqui 2")*, a ``feat.`` one catalogue adds and another leaves
out), so Downtify matches a song the library already has by it first
(:mod:`downtify.library.songs`), and its name and length only after.

Unlike MusicBrainz IDs, an ISRC is not part of how Navidrome tells songs
and albums apart (its persistent IDs), so writing one into a file it
already knows changes nothing there.

Where a download's ISRC comes from (:func:`for_song`):

* the song itself, when its catalogue gave one (MusicBrainz);
* Deezer's track, for a song from Deezer (its album and playlist rows
  leave the code out; the track itself has it);
* otherwise a Deezer search: only a result with the same first artist and
  title (as :mod:`downtify.library.songs` compares them) and a length
  within :data:`LENGTH_SECONDS`, and only when every such result agrees
  on the code. Anything less certain writes nothing;
* once Deezer has closed its public API
  (:mod:`downtify.metadata.deezer_access`), Spotify's own code for a song
  from Spotify, else an Apple Music search held to the same rules
  (:func:`find_without_deezer`).

Tags: ``TSRC`` in MP3s, ``ISRC`` in FLAC, Ogg and Opus, and the iTunes
``ISRC`` atom in M4A - what MusicBrainz Picard and players read.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Optional

from loguru import logger
from mutagen import File as MutagenFile
from mutagen.id3 import ID3, TSRC, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4FreeForm

from downtify.metadata.deezer_access import DeezerClosed

#: Two catalogues' lengths of one recording differ by a few seconds
#: (Spotify has Drake's *Keep The Family Close* at 328 s, Deezer at 331 s):
#: the library's own same-song tolerance
#: (:data:`downtify.library.songs.SAME_SONG_SECONDS`).
LENGTH_SECONDS = 3.0

_SEARCH_URL = 'https://api.deezer.com/search'
_TRACK_URL = 'https://api.deezer.com/track/'
_MP4_KEY = '----:com.apple.iTunes:ISRC'
_FORM = re.compile(r'^[A-Z]{2}[A-Z0-9]{3}\d{7}$')


def normalize(value: Any) -> str:
    """*value* as a 12-character ISRC (``US-CM5-16-00061`` and
    ``uscm51600061`` both read ``USCM51600061``), ``''`` when it isn't
    one."""

    code = re.sub(r'[\s-]', '', str(value or '')).upper()
    return code if _FORM.match(code) else ''


# ── Tags ────────────────────────────────────────────────────────────────


def read(path: Path) -> str:
    """The ISRC tag of an audio file, ``''`` without one."""

    suffix = path.suffix.lower()
    try:
        if suffix == '.mp3':
            frames = ID3(str(path)).getall('TSRC')
            return normalize(frames[0].text[0]) if frames else ''
        audio = MutagenFile(str(path))
    except (ID3NoHeaderError, Exception):  # noqa: BLE001  # unreadable: none
        return ''
    if audio is None or audio.tags is None:
        return ''
    if isinstance(audio, MP4):
        values = audio.tags.get(_MP4_KEY) or []
        return (
            normalize(bytes(values[0]).decode('utf-8', 'replace'))
            if values
            else ''
        )
    values = audio.tags.get('isrc') or audio.tags.get('ISRC') or []
    return normalize(values[0]) if values else ''


def write(path: Path, code: str) -> bool:
    """Write *code* as *path*'s ISRC tag (replacing one there). Whether
    it was written."""

    code = normalize(code)
    if not code or not path.is_file():
        return False
    suffix = path.suffix.lower()
    try:
        if suffix == '.mp3':
            try:
                tags = ID3(str(path))
            except ID3NoHeaderError:
                tags = ID3()
            version = tags.version[1] if tags.version[1] in {3, 4} else 4
            tags.setall('TSRC', [TSRC(encoding=3, text=[code])])
            tags.save(str(path), v2_version=version)
            return True
        audio = MutagenFile(str(path))
        if audio is None:
            return False
        if audio.tags is None:
            audio.add_tags()
        if isinstance(audio, MP4):
            audio.tags[_MP4_KEY] = [MP4FreeForm(code.encode('utf-8'))]
        else:
            audio.tags['ISRC'] = [code]
        audio.save()
        return True
    except Exception:
        logger.opt(exception=True).warning(
            'Could not write the ISRC of {}', path.name
        )
        return False


# ── Finding a song's ISRC ───────────────────────────────────────────────


def _same_song(song: dict[str, Any], row: dict[str, Any]) -> bool:
    # Imported here: the library reads tags through this module.
    from downtify.library.songs import _key  # noqa: PLC0415

    artist = row.get('artist') if isinstance(row.get('artist'), dict) else {}
    # Apple Music names every artist, and not always the same one first.
    names = row.get('artists') or [artist.get('name')]
    title = row.get('name') or row.get('title')
    wanted = _key(
        song.get('artists') or [song.get('artist')], song.get('name')
    )
    if not wanted or all(_key([name], title) != wanted for name in names):
        return False
    return _same_length(song, row.get('duration'))


def _same_length(song: dict[str, Any], seconds: Any) -> bool:
    length = float(song.get('duration') or 0)
    other = float(seconds or 0)
    return bool(length and other) and abs(length - other) <= LENGTH_SECONDS


def _track_isrc(track_id: Any) -> str:
    from downtify.metadata import deezer  # noqa: PLC0415  # see _same_song

    try:
        return normalize(
            deezer._get_json(f'{_TRACK_URL}{track_id}').get('isrc')
        )  # noqa: SLF001
    except DeezerClosed:
        raise
    except ValueError:
        return ''


def _search_terms(song: dict[str, Any]) -> tuple[str, str]:
    """``(first artist, title)``, or two ``''`` when the song says too
    little to be sure of a match."""

    artists = song.get('artists') or []
    first = str(artists[0] if artists else song.get('artist') or '').strip()
    title = str(song.get('name') or '').strip()
    if not first or not title or not song.get('duration'):
        return '', ''
    return first, title


def _agreed(codes: Iterable[str]) -> str:
    """The one code of *codes* (blank ones aside), ``''`` when they
    differ."""

    found = {code for code in codes if code}
    return found.pop() if len(found) == 1 else ''


def find_on_deezer(song: dict[str, Any]) -> str:
    """The ISRC of *song* on Deezer, when the search finds it beyond doubt
    (see the module notes); ``''`` otherwise, including when Deezer
    doesn't answer. Raises :class:`~downtify.metadata.deezer_access.
    DeezerClosed` while its public API is closed."""

    first, title = _search_terms(song)
    if not first:
        return ''
    from downtify.metadata import deezer  # noqa: PLC0415  # see _same_song

    try:
        rows = (
            deezer._get_json(  # noqa: SLF001
                _SEARCH_URL, q=f'{first} {title}', limit=10
            ).get('data')
            or []
        )
    except DeezerClosed:
        raise
    except ValueError:
        return ''
    matches = [r for r in rows if isinstance(r, dict) and _same_song(song, r)]
    return _agreed(_track_isrc(r.get('id')) for r in matches[:3])


def find_without_deezer(song: dict[str, Any]) -> str:
    """The ISRC of *song* once Deezer is closed; ``''`` when it isn't
    certain, or nothing answers.

    A song from Spotify (its ``song_id`` is the track's id) has the code
    Spotify itself has for it, as long as the file is as long as that
    track. Any other is searched on Apple Music, with :func:`find_on_deezer`'s
    rules."""

    from downtify.metadata import (  # noqa: PLC0415  # see _same_song
        apple_catalogue,
        spotify,
    )

    first, title = _search_terms(song)
    if not first:
        return ''
    try:
        code, seconds = spotify.track_isrc(str(song.get('song_id') or ''))
        if _same_length(song, seconds) and normalize(code):
            return normalize(code)
    except ValueError:  # not from Spotify, or it doesn't answer
        pass
    try:
        rows = apple_catalogue.search_songs(first, title)
    except ValueError:
        return ''
    return _agreed(
        normalize(row['isrc']) for row in rows if _same_song(song, row)
    )


def for_song(song: dict[str, Any]) -> str:
    """The ISRC to write into *song*'s file (see the module notes), or
    ``''``."""

    known = normalize(song.get('isrc'))
    if known:
        return known
    song_id = str(song.get('song_id') or '')
    try:
        if (
            song_id.startswith('deezer-')
            and song_id[len('deezer-') :].isdigit()
        ):
            found = _track_isrc(song_id[len('deezer-') :])
            if found:
                return found
        return find_on_deezer(song)
    except DeezerClosed:
        return find_without_deezer(song)


def lookup(song: dict[str, Any]) -> Optional[str]:
    """:func:`for_song` that never raises (a download's side lookup)."""

    try:
        return for_song(song) or None
    except Exception:
        logger.opt(exception=True).debug(
            'ISRC lookup failed for {}', song.get('name')
        )
        return None
