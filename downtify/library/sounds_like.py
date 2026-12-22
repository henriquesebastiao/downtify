"""Turn the songs AudioMuse-AI named into the library's own files.

AudioMuse-AI (:mod:`downtify.integrations.audiomuse`) knows songs by the ids
and tags of the media server it listened through, Downtify by its files. The
two meet on artist and title, as :func:`downtify.library.catalog.song_key`
compares them; of several files with the same song, the one on the named
album is taken.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Iterable

from downtify.library.catalog import album_artist_of, song_key

#: How Navidrome joins several artists in one name.
_JOINED = ' • '
#: What it adds to a title whose file has a subtitle tag.
_SUBTITLE = re.compile(r'\s*\([^()]*\)\s*$')


def _key(artist: Any, title: Any) -> str:
    key = song_key(str(artist or '').replace(_JOINED, ', '), str(title or ''))
    return '' if key.startswith('|') or key.endswith('|') else key


def _same(left: Any, right: Any) -> bool:
    return str(left or '').strip().casefold() == (
        str(right or '').strip().casefold()
    )


def seed_artists(entry: dict[str, Any]) -> list[str]:
    """The artist names to look *entry* up by: as its tag has them, then
    the first one alone."""

    names = [str(entry.get('artist') or '').strip()]
    listed = entry.get('artists')
    if isinstance(listed, list) and listed:
        names.append(str(listed[0] or '').strip())
    names.append(names[0].split(';')[0].split(',')[0].strip())
    return [name for name in dict.fromkeys(names) if name]


def matching_files(
    entries: Iterable[dict[str, Any]],
    seed: dict[str, Any],
    songs: list[dict[str, str]],
    count: int,
) -> tuple[list[dict[str, Any]], int]:
    """``(rows, missing)``: the library rows for the first *count* of
    *songs* it has, in their order and each song once, and how many of
    those looked at it hasn't. *seed*'s own song is left out."""

    # Titles first: in a large library few songs need their artist read.
    titles = {
        song_key('', title)
        for song in songs
        for title in (song['title'], _SUBTITLE.sub('', song['title']))
    }
    by_song: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        if song_key('', str(entry.get('title') or '')) not in titles:
            continue
        names = {
            _key(entry.get('artist'), entry.get('title')),
            _key(album_artist_of(entry), entry.get('title')),
        }
        for key in names - {''}:
            by_song[key].append(entry)
    taken = {_key(seed.get('artist'), seed.get('title'))}
    rows: list[dict[str, Any]] = []
    missing = 0
    for song in songs:
        if len(rows) >= count:
            break
        key = _key(song['artist'], song['title'])
        if key not in by_song and key not in taken:
            key = _key(song['artist'], _SUBTITLE.sub('', song['title']))
        if key in taken:
            continue
        found = by_song.get(key)
        if not found:
            missing += 1
            continue
        best = max(
            found,
            key=lambda entry: (
                _same(entry.get('title'), song['title']),
                _same(entry.get('album'), song['album']),
            ),
        )
        taken.add(key)
        rows.append(best)
    return rows, missing
