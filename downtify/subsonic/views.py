"""Songs, albums and artists as Subsonic objects (``Child``,
``AlbumID3``, ``ArtistID3``), with what one account knows about them:
its stars (a song's is its like), ratings and play counts.

The OpenSubsonic fields filled in are the ones Downtify has data for;
the others are left out, which tells an app they aren't supported.
"""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Optional

from downtify.library.catalog import song_key
from downtify.library.sync import row_artists
from downtify.subsonic.index import (
    ONLINE_PREFIX,
    Album,
    Artist,
    LibraryIndex,
    artist_id_for,
    genres_of,
    sort_name,
    year_of,
)

_AUDIO_TYPES = {
    '.mp3': 'audio/mpeg',
    '.m4a': 'audio/mp4',
    '.mp4': 'audio/mp4',
    '.aac': 'audio/aac',
    '.flac': 'audio/flac',
    '.opus': 'audio/ogg',
    '.ogg': 'audio/ogg',
    '.oga': 'audio/ogg',
    '.wav': 'audio/wav',
    '.aiff': 'audio/aiff',
    '.aif': 'audio/aiff',
    '.wma': 'audio/x-ms-wma',
    '.webm': 'audio/webm',
}


def content_type(suffix: str) -> str:
    """The media type of an audio file with *suffix* (``.mp3``)."""

    suffix = suffix.lower()
    return (
        _AUDIO_TYPES.get(suffix)
        or mimetypes.guess_type('x' + suffix)[0]
        or 'application/octet-stream'
    )


def iso_from_epoch(seconds: Any) -> str:
    try:
        value = int(seconds or 0)
    except (TypeError, ValueError):
        value = 0
    moment = datetime.fromtimestamp(max(0, value), timezone.utc)
    return moment.isoformat(timespec='seconds').replace('+00:00', 'Z')


def iso(text: Any) -> str:
    """A stored ISO time (``+00:00``) the way Subsonic apps expect it."""

    value = str(text or '')
    return value.replace('+00:00', 'Z') if value else ''


def _ref(name: str) -> dict[str, str]:
    return {'id': artist_id_for(name), 'name': name}


@dataclass
class Viewer:
    """One account's view: its likes, plays, stars and ratings."""

    index: LibraryIndex
    #: Liked library files -> when.
    liked: dict[str, str] = field(default_factory=dict)
    #: ``song_key`` -> (plays, last played).
    plays: dict[str, tuple[int, str]] = field(default_factory=dict)
    #: ``(kind, id)`` -> ``{starred, rating}``.
    notes: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    # Plays

    def song_plays(self, row: dict[str, Any]) -> tuple[int, str]:
        """How often a song was played and when last. Players report a
        song under its album artist or its own first artist, so both
        are looked up."""

        title = str(row.get('title') or '')
        if not title:
            return 0, ''
        keys = {
            song_key(str(row.get('album_artist') or ''), title),
            song_key(str(row.get('artist') or ''), title),
        }
        count, last = 0, ''
        for key in keys:
            plays, when = self.plays.get(key, (0, ''))
            count += plays
            last = max(last, when)
        return count, last

    def _note(self, kind: str, item_id: str) -> dict[str, Any]:
        return self.notes.get((kind, item_id)) or {}

    def _annotate(
        self, out: dict[str, Any], kind: str, item_id: str
    ) -> dict[str, Any]:
        note = self._note(kind, item_id)
        if note.get('starred'):
            out['starred'] = iso(note['starred'])
        if note.get('rating'):
            out['userRating'] = int(note['rating'])
        return out

    # Songs

    def song(self, row: dict[str, Any]) -> dict[str, Any]:
        """A library song as a ``Child``."""

        song_id = str(row['id'])
        album_id = self.index.album_of.get(song_id, '')
        album = self.index.albums.get(album_id)
        suffix = PurePosixPath(str(row.get('file') or '')).suffix
        artists = row_artists(row) or [str(row.get('artist') or '')]
        album_artist = album.artist if album else ''
        genres = genres_of(row.get('genre'))
        plays, last = self.song_plays(row)
        out: dict[str, Any] = {
            'id': song_id,
            'parent': album_id,
            'isDir': False,
            'title': str(row.get('title') or '')
            or PurePosixPath(str(row.get('file') or '')).stem,
            'album': album.name if album else str(row.get('album') or ''),
            'artist': str(row.get('artist') or '') or album_artist,
            'track': int(row.get('track_number') or 0),
            'year': year_of(row),
            'genre': genres[0] if genres else '',
            'coverArt': song_id if row.get('has_cover') else album_id,
            'size': int(row.get('size') or 0),
            'contentType': content_type(suffix),
            'suffix': suffix.lstrip('.').lower(),
            'duration': int(round(float(row.get('duration') or 0))),
            # The sync row has bits per second, Subsonic kbps.
            'bitRate': int(round(int(row.get('bitrate') or 0) / 1000)),
            'path': str(row.get('file') or ''),
            'isVideo': False,
            'playCount': plays,
            'created': iso_from_epoch(row.get('added')),
            'albumId': album_id,
            'artistId': album.artist_id if album else '',
            'type': 'music',
            'mediaType': 'song',
            'samplingRate': int(row.get('sample_rate') or 0),
            'channelCount': int(row.get('channels') or 0),
            'genres': [{'name': g} for g in genres],
            'artists': [_ref(a) for a in artists if a],
            'displayArtist': str(row.get('artist') or ''),
            'albumArtists': [_ref(album_artist)] if album_artist else [],
            'displayAlbumArtist': album_artist,
            'explicitStatus': 'explicit' if row.get('explicit') else '',
            'sortName': sort_name(str(row.get('title') or '')),
            'musicBrainzId': '',
        }
        if last:
            out['played'] = iso(last)
        liked = self.liked.get(str(row.get('file') or ''))
        if liked:
            out['starred'] = iso(liked)
        rating = self._note('song', song_id).get('rating')
        if rating:
            out['userRating'] = int(rating)
        return out

    def songs(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [self.song(row) for row in rows]

    # Albums

    def _album_plays(self, album: Album) -> tuple[int, str]:
        count, last = 0, ''
        for row in album.songs:
            plays, when = self.song_plays(row)
            count += plays
            last = max(last, when)
        return count, last

    def album(
        self, album: Album, *, with_songs: bool = False
    ) -> dict[str, Any]:
        """An album as an ``AlbumID3`` (with its ``song`` list when
        *with_songs*)."""

        plays, last = self._album_plays(album)
        genres = album.genres
        out: dict[str, Any] = {
            'id': album.id,
            'name': album.name,
            'artist': album.artist,
            'artistId': album.artist_id,
            'songCount': len(album.songs),
            'duration': album.duration,
            'created': iso_from_epoch(album.created),
            'year': album.year,
            'genre': genres[0] if genres else '',
            'playCount': plays,
            'genres': [{'name': g} for g in genres],
            'artists': [{'id': album.artist_id, 'name': album.artist}],
            'displayArtist': album.artist,
            'isCompilation': album.compilation,
            'explicitStatus': 'explicit' if album.explicit else '',
            'sortName': sort_name(album.name),
            'mediaType': 'album',
            'musicBrainzId': '',
        }
        if album.cover_song is not None:
            out['coverArt'] = album.id
        if last:
            out['played'] = iso(last)
        self._annotate(out, 'album', album.id)
        if with_songs:
            out['song'] = self.songs(album.songs)
        return out

    def album_dir(self, album: Album) -> dict[str, Any]:
        """An album as a folder ``Child`` (``getMusicDirectory``,
        ``getAlbumList``)."""

        plays, _last = self._album_plays(album)
        genres = album.genres
        out: dict[str, Any] = {
            'id': album.id,
            'parent': album.artist_id,
            'isDir': True,
            'title': album.name,
            'album': album.name,
            'artist': album.artist,
            'year': album.year,
            'genre': genres[0] if genres else '',
            'created': iso_from_epoch(album.created),
            'playCount': plays,
            'duration': album.duration,
            'albumId': album.id,
            'artistId': album.artist_id,
            'mediaType': 'album',
        }
        if album.cover_song is not None:
            out['coverArt'] = album.id
        return self._annotate(out, 'album', album.id)

    # Artists

    def artist(
        self, artist: Artist, *, with_albums: bool = False
    ) -> dict[str, Any]:
        """An artist as an ``ArtistID3`` (with its ``album`` list when
        *with_albums*)."""

        out: dict[str, Any] = {
            'id': artist.id,
            'name': artist.name,
            'albumCount': len(artist.albums),
            'sortName': sort_name(artist.name),
            'mediaType': 'artist',
            'musicBrainzId': '',
            'roles': ['albumartist'] if artist.albums else ['artist'],
        }
        if any(a.cover_song is not None for a in artist.albums):
            out['coverArt'] = artist.id
        self._annotate(out, 'artist', artist.id)
        if with_albums:
            out['album'] = [self.album(a) for a in artist.albums]
        return out

    def artist_entry(self, artist: Artist) -> dict[str, Any]:
        """An artist in a folder index (``getIndexes``)."""

        out: dict[str, Any] = {
            'id': artist.id,
            'name': artist.name,
            'albumCount': len(artist.albums),
        }
        if any(a.cover_song is not None for a in artist.albums):
            out['coverArt'] = artist.id
        return self._annotate(out, 'artist', artist.id)


def online_song(
    song: dict[str, Any], library_artist_ids: Optional[set[str]] = None
) -> Optional[dict[str, Any]]:
    """A YouTube Music search result (:func:`downtify.sources.providers.
    search_songs`) as a ``Child`` that plays straight away from this
    server (``yt-`` + its video id)."""

    video_id = str(song.get('song_id') or '')
    title = str(song.get('name') or '')
    if not video_id or not title:
        return None
    song_id = ONLINE_PREFIX + video_id
    artists = [str(a) for a in (song.get('artists') or []) if str(a).strip()]
    year = str(song.get('year') or '')
    out: dict[str, Any] = {
        'id': song_id,
        'isDir': False,
        'title': title,
        'album': str(song.get('album_name') or ''),
        'artist': ', '.join(artists),
        'year': int(year) if year.isdigit() else 0,
        'coverArt': song_id,
        'contentType': 'audio/mp4',
        'suffix': 'm4a',
        'duration': int(float(song.get('duration') or 0)),
        'isVideo': False,
        'type': 'music',
        'mediaType': 'song',
        'artists': [_ref(a) for a in artists],
        'displayArtist': ', '.join(artists),
        'explicitStatus': 'explicit' if song.get('explicit') else '',
        'comment': 'YouTube Music',
    }
    if artists and library_artist_ids is not None:
        first = artist_id_for(artists[0])
        if first in library_artist_ids:
            out['artistId'] = first
    return out
