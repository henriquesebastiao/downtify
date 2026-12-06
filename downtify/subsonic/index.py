"""The library the way the Subsonic API sees it: songs, albums, artists
and genres, with the ids apps address them by.

Built from the rows of the library sync feed (:mod:`downtify.library.sync`),
which already carry the keys the web app groups by, so an album or an
artist here is the same one the Library page shows:

* a **song** is a track id (``t...``), the same one the Downtify apps use;
* an **album** is ``al-`` + the row's ``album_id`` (album artist + album
  title). Songs without an album go into one ``[Unknown album]`` per
  album artist;
* an **artist** is ``ar-`` + a hash of the name, case ignored - for an
  album artist, the row's ``artist_id``. Only album artists are listed
  (a guest on one song gets no artist page, like in the Library), but
  every credited artist can be opened by id;
* a **song found online** (YouTube Music, not in the library) is
  ``yt-`` + its video id; a **playlist** is ``pl-`` + a hash of its name.

Nothing here talks to a database or the network.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Optional

from downtify.library.catalog import fold_text
from downtify.library.sync import row_artists

SONG_PREFIX = 't'
ALBUM_PREFIX = 'al-'
ARTIST_PREFIX = 'ar-'
ONLINE_PREFIX = 'yt-'
PLAYLIST_PREFIX = 'pl-'

UNKNOWN_ALBUM = '[Unknown album]'
UNKNOWN_ARTIST = '[Unknown artist]'
#: Articles left out when artists are sorted and indexed by letter.
IGNORED_ARTICLES = ('The', 'El', 'La', 'Las', 'Le', 'Les', 'Los', 'Die')

_GENRE_SPLIT = re.compile(r'\s*;\s*')


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def artist_id_for(name: str) -> str:
    """The Subsonic id of the artist called *name* (case ignored) - the
    same hash as a sync row's ``artist_id``."""

    clean = str(name or '').strip()
    return ARTIST_PREFIX + (short_hash(clean.lower()) if clean else 'unknown')


def playlist_id_for(name: str) -> str:
    return PLAYLIST_PREFIX + short_hash(str(name))


def genres_of(text: Any) -> list[str]:
    """The genres in a genre tag (``Pop; Rock`` is two)."""

    return [g for g in _GENRE_SPLIT.split(str(text or '').strip()) if g]


def sort_name(name: str) -> str:
    """*name* to sort by: case and accents folded, a leading article
    (``The``) left out."""

    folded = fold_text(name).strip()
    for article in IGNORED_ARTICLES:
        prefix = article.lower() + ' '
        if folded.startswith(prefix) and len(folded) > len(prefix):
            return folded[len(prefix) :]
    return folded


def index_letter(name: str) -> str:
    """The letter an artist is listed under (``#`` for anything else)."""

    key = sort_name(name)
    first = key[:1].upper()
    return first if first.isalpha() else '#'


def year_of(row: dict[str, Any]) -> int:
    text = str(row.get('year') or row.get('release_date') or '')
    match = re.match(r'^\s*(\d{4})', text)
    return int(match.group(1)) if match else 0


@dataclass
class Album:
    id: str
    name: str
    artist: str
    artist_id: str
    songs: list[dict[str, Any]] = field(default_factory=list)

    @property
    def duration(self) -> int:
        return int(sum(float(s.get('duration') or 0) for s in self.songs))

    @property
    def year(self) -> int:
        years = [y for y in (year_of(s) for s in self.songs) if y]
        return Counter(years).most_common(1)[0][0] if years else 0

    @property
    def genres(self) -> list[str]:
        found: dict[str, None] = {}
        for song in self.songs:
            for genre in genres_of(song.get('genre')):
                found.setdefault(genre, None)
        return list(found)

    @property
    def created(self) -> int:
        """When its first song came in (epoch seconds)."""

        added = [int(s.get('added') or 0) for s in self.songs]
        added = [a for a in added if a]
        return min(added) if added else 0

    @property
    def cover_song(self) -> Optional[dict[str, Any]]:
        for song in self.songs:
            if song.get('has_cover'):
                return song
        return None

    @property
    def compilation(self) -> bool:
        return any(s.get('compilation') for s in self.songs)

    @property
    def explicit(self) -> bool:
        return any(s.get('explicit') for s in self.songs)


@dataclass
class Artist:
    id: str
    name: str
    albums: list[Album] = field(default_factory=list)


def _song_sort_key(row: dict[str, Any]) -> tuple:
    number = int(row.get('track_number') or 0)
    return (number == 0, number, fold_text(str(row.get('title') or '')))


def _album_key(row: dict[str, Any]) -> tuple[str, str, str]:
    """``(album id, name, album artist)`` of a sync row."""

    artist = str(row.get('album_artist') or '').strip()
    album_id = str(row.get('album_id') or '')
    if album_id:
        return ALBUM_PREFIX + album_id, str(row.get('album') or ''), artist
    # No album: one per album artist.
    unknown = short_hash(json.dumps([artist.lower(), '']))
    return ALBUM_PREFIX + 'n' + unknown, UNKNOWN_ALBUM, artist


class LibraryIndex:
    """Songs, albums, artists and genres of one view of the library."""

    def __init__(self, rows: Iterable[dict[str, Any]]) -> None:
        self.songs: dict[str, dict[str, Any]] = {}
        self.albums: dict[str, Album] = {}
        self.artists: dict[str, Artist] = {}
        #: Every credited artist's id -> name (album artists included).
        self.artist_names: dict[str, str] = {}
        #: Each song's album id.
        self.album_of: dict[str, str] = {}
        for row in rows:
            song_id = str(row.get('id') or '')
            if not song_id:
                continue
            self.songs[song_id] = row
            album_id, name, album_artist = _album_key(row)
            album = self.albums.get(album_id)
            if album is None:
                artist_id = (
                    ARTIST_PREFIX + str(row['artist_id'])
                    if row.get('artist_id')
                    else artist_id_for(album_artist)
                )
                album = Album(
                    album_id,
                    name,
                    album_artist or UNKNOWN_ARTIST,
                    artist_id,
                )
                self.albums[album_id] = album
            album.songs.append(row)
            self.album_of[song_id] = album_id
            for artist in row_artists(row):
                self.artist_names.setdefault(artist_id_for(artist), artist)
        for album in self.albums.values():
            album.songs.sort(key=_song_sort_key)
            artist = self.artists.get(album.artist_id)
            if artist is None:
                artist = Artist(album.artist_id, album.artist)
                self.artists[album.artist_id] = artist
                self.artist_names[album.artist_id] = album.artist
            artist.albums.append(album)
        for artist in self.artists.values():
            artist.albums.sort(
                key=lambda a: (a.year or 9999, sort_name(a.name))
            )

    # Lookups

    def artist(self, artist_id: str) -> Optional[Artist]:
        """An artist by id: an album artist with their albums, or someone
        credited on songs with the albums those songs are on."""

        found = self.artists.get(artist_id)
        if found is not None:
            return found
        name = self.artist_names.get(artist_id)
        if name is None:
            return None
        albums: dict[str, Album] = {}
        for album in self.albums.values():
            if any(
                artist_id_for(a) == artist_id
                for song in album.songs
                for a in row_artists(song)
            ):
                albums[album.id] = album
        return Artist(artist_id, name, list(albums.values()))

    def songs_of_artist(self, artist_id: str) -> list[dict[str, Any]]:
        """Every song *artist_id* is credited on or is the album artist of."""

        out = []
        for song_id, row in self.songs.items():
            album = self.albums[self.album_of[song_id]]
            if album.artist_id == artist_id or any(
                artist_id_for(a) == artist_id for a in row_artists(row)
            ):
                out.append(row)
        return out

    def sorted_artists(self) -> list[Artist]:
        return sorted(self.artists.values(), key=lambda a: sort_name(a.name))

    def genres(self) -> list[dict[str, Any]]:
        """``{value, songCount, albumCount}`` of each genre, by name."""

        songs: Counter[str] = Counter()
        albums: dict[str, set[str]] = {}
        names: dict[str, str] = {}
        for song_id, row in self.songs.items():
            for genre in genres_of(row.get('genre')):
                key = genre.casefold()
                names.setdefault(key, genre)
                songs[key] += 1
                albums.setdefault(key, set()).add(self.album_of[song_id])
        return [
            {
                'value': names[key],
                'songCount': songs[key],
                'albumCount': len(albums[key]),
            }
            for key in sorted(names, key=lambda k: fold_text(names[k]))
        ]

    def songs_in_genre(self, genre: str) -> list[dict[str, Any]]:
        wanted = genre.strip().casefold()
        return [
            row
            for row in self.songs.values()
            if wanted in {g.casefold() for g in genres_of(row.get('genre'))}
        ]

    # Searching

    def search(
        self, query: str
    ) -> tuple[list[Artist], list[Album], list[dict[str, Any]]]:
        """Artists, albums and songs whose names hold every word of
        *query* (case and accents ignored). An empty query (or ``""``,
        which some apps send to list everything) matches all."""

        words = fold_text(query.strip().strip('"')).split()
        if not words:
            return (
                self.sorted_artists(),
                sorted(self.albums.values(), key=lambda a: sort_name(a.name)),
                sorted(
                    self.songs.values(),
                    key=lambda r: fold_text(str(r.get('title') or '')),
                ),
            )

        def hit(*texts: Any) -> bool:
            haystack = fold_text(' '.join(str(t or '') for t in texts))
            return all(word in haystack for word in words)

        artists = [a for a in self.sorted_artists() if hit(a.name)]
        albums = sorted(
            (a for a in self.albums.values() if hit(a.name, a.artist)),
            key=lambda a: sort_name(a.name),
        )
        songs = sorted(
            (
                row
                for row in self.songs.values()
                if hit(row.get('title'), row.get('artist'), row.get('album'))
            ),
            key=lambda r: fold_text(str(r.get('title') or '')),
        )
        return artists, albums, songs
