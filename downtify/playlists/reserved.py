"""The playlists Downtify writes itself, and their reserved names.

They are plain M3U files next to those of downloaded playlists, so no
other playlist may take their name: it would write the same file. And
deleting one never deletes its songs (see the guards on ``DELETE
/api/library/playlist``) - the songs are the library's, the playlist only
lists them.
"""

from __future__ import annotations

from typing import Any

#: The songs the user hearted (:mod:`downtify.playlists.likes`).
LIKED_PLAYLIST_NAME = 'Downtify Liked Songs'
#: The newest songs of the watched artists
#: (:mod:`downtify.services.release_radar`).
RADAR_PLAYLIST_NAME = 'Downtify Release Radar'


def _is(name: Any, reserved: str) -> bool:
    return str(name or '').strip().casefold() == reserved.casefold()


def is_liked_playlist(name: Any) -> bool:
    """True for the reserved name, however the caller cased or spaced it."""

    return _is(name, LIKED_PLAYLIST_NAME)


def is_radar_playlist(name: Any) -> bool:
    return _is(name, RADAR_PLAYLIST_NAME)


def is_reserved_playlist(name: Any) -> bool:
    return is_liked_playlist(name) or is_radar_playlist(name)
