"""What goes on the Release Radar: the newest songs of the artists an
account watches.

The radar is a rolling playlist. It holds the releases of the last
:data:`RADAR_DAYS` days, newest first: one song of a single or an EP, two
of an album, the most played ones. Only songs the library already has are
listed - the artist watches download, the radar never does. This module
decides (:func:`recent_releases`, :func:`pick_songs`) from the rows of
:class:`~downtify.monitor.artist_catalogue.ArtistCatalogue`;
:mod:`downtify.services.release_radar` reads them and writes the playlist.

**When a release came out** is its full release date. YouTube Music only
gives a year, so without Deezer or MusicBrainz it is the day the watch
first listed it - as long as the year agrees, and never for what a watch
found at its very first check: that was out already.

**Nothing twice**: a song that came out with another release in the
:data:`RADAR_DAYS` days before is left out and the next one taken, so an
album doesn't repeat its advance single. That looks at the releases' own
days rather than at today, so an album keeps its songs when the single
drops off the radar.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Optional

from downtify.library.songs import song_identity
from downtify.metadata import musicbrainz
from downtify.monitor.artist_catalogue import (
    release_day,
    release_key,
    release_type_of,
    section_of,
)

#: How long a release stays on the radar.
RADAR_DAYS = 28
#: Songs taken of an album; a single or an EP gives one.
SONGS_PER_ALBUM = 2
#: Shorter ones are intros and interludes: only taken when a release has
#: nothing else.
SHORTEST_SONG_SECONDS = 60
#: A release listed in the first days of January may still carry last
#: year's date.
_YEAR_GRACE = timedelta(days=7)
_FULL_DATE = 10

_KIND_NAMES = {mb: name for name, mb in musicbrainz.KINDS.items()}

#: Release names of what is no new music: live recordings, remixes and
#: other edits, collections. YouTube Music and Deezer have no type for
#: them.
_NOT_NEW_MUSIC = re.compile(
    r'[(\[][^)\]]*\b(?:live|ao vivo|en vivo|remix(?:es|ed)?|sped[ -]up'
    r'|slowed|instrumentals?|karaoke)\b[^)\]]*[)\]]'
    r'|\s[-–—]\s+(?:live|remix(?:es|ed)?|sped[ -]up|slowed)\b'
    r'|\blive\s+(?:at|from)\b'
    r'|\b(?:remixes|remixed|greatest hits|best of)\b',
    re.IGNORECASE,
)
_LIVE_ALBUM = re.compile(r'\blive in\b', re.IGNORECASE)


@dataclass
class RadarRelease:
    """One release of a watched artist, whichever catalogues list it."""

    playlist_id: int
    name: str
    release_type: str
    day: date
    #: The ids it is listed under, one per catalogue (or listing).
    album_ids: list[str] = field(default_factory=list)
    #: The one YouTube Music lists it under, for the play counts.
    youtube_id: str = ''
    #: ``{song key: plays}`` as last read (:func:`play_key`).
    plays: dict[str, int] = field(default_factory=dict)
    plays_read_at: str = ''


def play_key(title: Any) -> str:
    """What a song's plays are kept under: its title, without what one
    listing adds and another leaves out."""

    return release_key(str(title or ''))


def _local_day(stamp: Any) -> Optional[date]:
    try:
        return datetime.fromisoformat(str(stamp or '')).astimezone().date()
    except ValueError:
        return None


def released_on(rows: Iterable[dict[str, Any]]) -> Optional[date]:
    """The day the release listed as *rows* came out (see the module
    docstring), ``None`` when it isn't known to be new."""

    rows = list(rows)
    dates = [release_day(row) for row in rows]
    full = [day for day in dates if len(day) == _FULL_DATE]
    if full:
        try:
            return date.fromisoformat(min(full))
        except ValueError:
            return None
    listed = [_local_day(row.get('first_listed_at')) for row in rows]
    if not listed or None in listed:
        # Listed since the watch began, under this id or another one.
        return None
    first = min(day for day in listed if day is not None)
    years = [
        day[:4] or str(row.get('year') or '')[:4]
        for day, row in zip(dates, rows, strict=True)
    ]
    known = [int(year) for year in years if year.isdigit()]
    if not known or min(known) < (first - _YEAR_GRACE).year:
        return None
    return first


def _is_new_music(row: dict[str, Any], release_type: str) -> bool:
    kinds = [
        _KIND_NAMES.get(kind, kind)
        for kind in str(row.get('kinds') or '').split(',')
        if kind
    ]
    name = str(row.get('name') or '')
    return not (
        section_of(release_type, kinds) == 'other'
        or _NOT_NEW_MUSIC.search(name)
        or (release_type == 'album' and _LIVE_ALBUM.search(name))
    )


def recent_releases(
    rows: Iterable[dict[str, Any]], today: date
) -> list[RadarRelease]:
    """The releases :func:`pick_songs` needs for the radar of *today*,
    oldest first: those on it, and those of the :data:`RADAR_DAYS` days
    before (their songs aren't taken again). *rows* are one account's
    (:meth:`ArtistCatalogue.all_rows`)."""

    groups: dict[tuple[int, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        release_type = release_type_of(row)
        key = release_key(row['name']) or row['album_id']
        groups.setdefault((row['playlist_id'], key, release_type), []).append(
            row
        )
    oldest = today - timedelta(days=2 * RADAR_DAYS)
    found = []
    for (playlist_id, _key, release_type), listed in groups.items():
        day = released_on(listed)
        if day is None or not oldest < day <= today:
            continue
        if not all(_is_new_music(row, release_type) for row in listed):
            continue
        youtube = next(
            (row for row in listed if row.get('source') == 'youtube'), None
        )
        found.append(
            RadarRelease(
                playlist_id=playlist_id,
                name=str(listed[0]['name']),
                release_type=release_type,
                day=day,
                album_ids=[str(row['album_id']) for row in listed],
                youtube_id=str(youtube['album_id']) if youtube else '',
                plays=json.loads((youtube or {}).get('plays') or '{}'),
                plays_read_at=str((youtube or {}).get('plays_read_at') or ''),
            )
        )
    # On one day, a single before the album it is on.
    found.sort(
        key=lambda r: (r.day, r.release_type == 'album', r.name.casefold())
    )
    return found


def on_radar(release: RadarRelease, today: date) -> bool:
    return timedelta(0) <= today - release.day < timedelta(days=RADAR_DAYS)


def _choose(
    release: RadarRelease,
    songs: list[dict[str, Any]],
    heard: Callable[[dict[str, Any]], bool],
) -> list[dict[str, Any]]:
    """The songs of *release* that go on the radar, best first."""

    if release.release_type == 'single':
        title = release_key(release.name)
        named = [s for s in songs if release_key(s['name']) == title]
        # The song a single is named after, never its B-side instead.
        songs = named or songs
    fresh = [song for song in songs if not heard(song)]
    whole = [
        song
        for song in fresh
        if not 0 < float(song.get('duration') or 0) < SHORTEST_SONG_SECONDS
    ]
    ranked = sorted(
        whole or fresh,
        key=lambda s: (
            -release.plays.get(play_key(s['name']), 0),
            int(s.get('position') or 0),
        ),
    )
    return ranked[: SONGS_PER_ALBUM if release.release_type == 'album' else 1]


def pick_songs(
    releases: Iterable[RadarRelease],
    songs_of: Callable[[RadarRelease], list[dict[str, Any]]],
    today: date,
) -> list[dict[str, Any]]:
    """The radar of *today*, newest release first. *releases* come from
    :func:`recent_releases`; ``songs_of(release)`` are the songs of one
    that the library has: ``{file, name, artists, duration, position}``."""

    taken: list[tuple[date, set[str]]] = []
    done: dict[str, set[str]] = {}
    chosen_per_release: list[tuple[RadarRelease, list[dict[str, Any]]]] = []

    def marks(song: dict[str, Any]) -> set[str]:
        return {f'file:{song["file"]}', song_identity(song)} - {''}

    for release in releases:
        songs = songs_of(release)
        files = {str(song['file']) for song in songs}
        # A release two watched artists share is one release.
        same = done.setdefault(release_key(release.name), set())
        if not files or files & same:
            continue
        same |= files
        since = release.day - timedelta(days=RADAR_DAYS)
        recent = {m for day, found in taken if day > since for m in found}
        chosen = _choose(
            release,
            songs,
            lambda song, known=recent: bool(marks(song) & known),
        )
        taken += [(release.day, marks(song)) for song in chosen]
        if chosen and on_radar(release, today):
            chosen_per_release.append((release, chosen))
    return [
        song
        for _release, chosen in reversed(chosen_per_release)
        for song in chosen
    ]


# ── Waking the service ──────────────────────────────────────────────────

_wake: Optional[Callable[[], None]] = None


def on_change(callback: Optional[Callable[[], None]]) -> None:
    """Have *callback* called whenever a watch may have changed what is
    on the radar (``None``: nobody listens)."""

    global _wake  # noqa: PLW0603  # one listener, set by the app
    _wake = callback


def changed() -> None:
    """An artist watch was checked, added or removed."""

    if _wake is not None:
        _wake()
