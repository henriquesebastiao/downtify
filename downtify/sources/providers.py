"""Audio search/match helpers: YouTube Music, YouTube and SoundCloud."""

from __future__ import annotations

import json
import os
import re
import time
import zlib
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from difflib import SequenceMatcher
from threading import Lock
from typing import Any, Optional
from urllib.parse import quote, unquote, urlparse

import yt_dlp
from loguru import logger
from ytmusicapi import YTMusic
from ytmusicapi.continuations import (
    get_continuations,
    get_reloadable_continuation_params,
)
from ytmusicapi.exceptions import YTMusicServerError
from ytmusicapi.navigation import (
    CONTENT,
    GRID,
    GRID_ITEMS,
    HEADER_SIDE,
    MULTI_SELECT,
    SECTION,
    SECTION_LIST_CONTINUATION,
    SECTION_LIST_ITEM,
    SINGLE_COLUMN_TAB,
    TITLE_TEXT,
    nav,
)
from ytmusicapi.parsers.library import parse_albums as _parse_ytm_albums

from downtify.core.proxy import requests_proxies_for_youtube_music
from downtify.core.telemetry import json_log_blob, redact_sensitive_mapping
from downtify.downloads.naming import file_name_key
from downtify.playlists import names as playlist_names
from downtify.sources import ytmusic_auth
from downtify.sources.ytdlp.cookies import active_cookies_file
from downtify.tagging.album_artist import album_artist_fields, is_act_of


def _log_ytm_response(label: str, payload: Any) -> None:
    """Full YT Music payloads (truncated); enable DEBUG level to inspect."""

    logger.debug(
        'YouTube Music response {} {} chars: {}',
        label,
        len(json.dumps(payload, default=str)),
        json_log_blob(redact_sensitive_mapping(payload)),
    )


def _log_ytm_summary_search(
    *,
    phase: str,
    query: str,
    filt: str,
    results_len: int,
    first_titles: list[str],
) -> None:
    logger.info(
        'YouTube Music search [{}] filter={!r} q={!r} hits={} first_titles={}',
        phase,
        filt,
        query[:120],
        results_len,
        first_titles,
    )


_client: Optional[YTMusic] = None
_lock = Lock()
# Parsed ``get_album`` payload per browse id — avoids N identical API calls when
# downloading every track off the same LP.
_album_track_cache: dict[
    str,
    tuple[list[dict[str, Any]], Optional[int]],
] = {}
# Album-level metadata (title/year/thumbnails) per browse id, populated
# alongside ``_album_track_cache`` from the same ``get_album`` call.
_album_meta_cache: dict[str, dict[str, Any]] = {}
# ``artist|album`` (case-folded hints) → album ``browseId`` from a songs filter.
_album_browse_search_cache: dict[str, str] = {}
# Artist names per album browse id, captured from an albums-filter search
# result (``search_albums``) — used as a fallback for the album artist tag
# when the later ``get_album`` call for the same browse id doesn't itself
# return an ``artists`` field.
_album_search_artist_cache: dict[str, list[str]] = {}
# Official-audio (ATV) preference result per original (OMV) video id.
# ``album_tracks_from_browse_id`` gets called several times over for the
# same album across a single download (once per caller resolving the
# tracklist for display, once more when the download itself resolves it
# server-side) even though the raw album payload is already cached above —
# without this, every one of those calls reruns a live YouTube Music search
# per music-video track, which is most of what makes an album "slow to
# start" downloading.
#
# Keyed by video id *and* title: an album listing can give several tracks
# the same music video ("Divine Intervention (Choir)" and "... (No Choir)"
# both pointing at one upload), and each title has its own official audio.
# Keyed by the video alone, the second track got the first one's answer
# (issue #662).
_omv_preference_cache: dict[tuple[str, str], tuple[str, int]] = {}
# (video id several tracks of one release share, track title) -> the
# YouTube Music song found for that title, or ``None`` when the search
# found none (see :func:`_split_shared_videos`).
_shared_video_cache: dict[tuple[str, str], Optional[tuple[str, int]]] = {}
# Artist channel id -> the channel's own name.
_artist_channel_name_cache: dict[str, str] = {}
# Artist channel id -> when reading its name last failed (monotonic): it is
# tried again after _CHANNEL_NAME_RETRY_SECONDS, not on every credit.
_artist_channel_name_failed: dict[str, float] = {}
_CHANNEL_NAME_RETRY_SECONDS = 600
# How many artist channels a playlist reads at once (see
# _prefetch_artist_channel_names).
_CHANNEL_NAME_WORKERS = 4


# The lookup client follows the YouTube cookies (issue #761): signed in
# with the uploaded cookies.txt, a guest without one.
#
# The cookie file the client was made from, as ``(path, mtime, size)``,
# or ``None`` for a guest's: a new upload, a removal or a refresh of the
# file makes a new client.
_client_cookies: Optional[tuple[str, int, int]] = None
# Who the client is signed in as (ytmusic_auth.signed_in_as), '' a guest.
_client_signed_in_as = ''
# The cookie file (same shape) YouTube Music refused: the lookups stay a
# guest's until the file changes - a new upload, or the keep-alive
# refreshing it.
_refused_cookies: Optional[tuple[str, int, int]] = None
_client_lock = Lock()


def _cookies_file_state() -> Optional[tuple[str, int, int]]:
    path = active_cookies_file()
    if path is None:
        return None
    try:
        stat = path.stat()
    except OSError:
        return None
    return (str(path), stat.st_mtime_ns, stat.st_size)


def _clear_lookup_caches() -> None:
    """Forget what the lookups learnt as somebody else: a guest's album
    misses the Premium-only songs a signed-in one lists."""

    with _lock:
        for cache in (
            _album_track_cache,
            _album_meta_cache,
            _album_browse_search_cache,
            _album_search_artist_cache,
            _omv_preference_cache,
            _shared_video_cache,
        ):
            cache.clear()


def _refused(exc: YTMusicServerError) -> bool:
    message = str(exc)
    return 'HTTP 401' in message or 'HTTP 403' in message


class _SignedInYTMusic:
    """A signed-in client that, should YouTube Music refuse the cookies,
    asks again as a guest instead of failing every lookup."""

    def __init__(self, client: YTMusic, cookies: tuple[str, int, int]) -> None:
        self._client = client
        self._cookies = cookies

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._client, name)
        if not callable(attr):
            return attr

        def call(*args: Any, **kwargs: Any) -> Any:
            try:
                return attr(*args, **kwargs)
            except YTMusicServerError as exc:
                if not _refused(exc):
                    raise
                _refuse_cookies(self._cookies)
                return getattr(_ytm(), name)(*args, **kwargs)

        return call


def _refuse_cookies(cookies: tuple[str, int, int]) -> None:
    global _refused_cookies, _client_cookies, _client
    with _client_lock:
        if _refused_cookies != cookies:
            logger.warning(
                'YouTube Music refused the YouTube cookies; albums and '
                'searches are read as a guest (without Premium-only songs) '
                'until the cookies change'
            )
        _refused_cookies = cookies
        _client = None
        _client_cookies = None


def _ytm() -> YTMusic:
    """The YouTube Music client, signed in with the YouTube cookies when
    there are any that can sign in."""

    global _client, _client_cookies, _client_signed_in_as
    state = _cookies_file_state()
    client = _client
    if client is not None and state == _client_cookies:
        return client
    with _client_lock:
        if _client is not None and state == _client_cookies:
            return _client
        proxies = requests_proxies_for_youtube_music()
        headers = None
        if state is not None and state != _refused_cookies:
            headers = ytmusic_auth.auth_headers(state[0])
        signed_in_as = ytmusic_auth.signed_in_as(headers)
        new_client: Any = None
        if state is not None and signed_in_as:
            try:
                new_client = _SignedInYTMusic(
                    YTMusic(auth=headers, proxies=proxies), state
                )
            except Exception:
                logger.opt(exception=True).warning(
                    'YouTube Music could not sign in with the YouTube '
                    'cookies; reading as a guest'
                )
                signed_in_as = ''
        if new_client is None:
            new_client = YTMusic(proxies=proxies)
        if signed_in_as != _client_signed_in_as:
            if _client is not None or signed_in_as:
                logger.info(
                    'YouTube Music lookups now {}',
                    'signed in with the YouTube cookies'
                    if signed_in_as
                    else 'read as a guest',
                )
            _clear_lookup_caches()
        _client = new_client
        _client_cookies = state
        _client_signed_in_as = signed_in_as
        return _client


def _artist_channel_name(channel_id: str) -> str:
    """The name of the YouTube Music artist channel *channel_id*, cached;
    '' when it can't be read (tried again a while later)."""

    with _lock:
        if channel_id in _artist_channel_name_cache:
            return _artist_channel_name_cache[channel_id]
        failed = _artist_channel_name_failed.get(channel_id)
        if (
            failed is not None
            and time.monotonic() - failed < _CHANNEL_NAME_RETRY_SECONDS
        ):
            return ''
    try:
        data = _ytm().get_artist(channel_id) or {}
        name = str(data.get('name') or '').strip()
    except Exception:
        logger.opt(exception=True).debug(
            'YouTube Music get_artist failed for {}', channel_id
        )
        with _lock:
            _artist_channel_name_failed[channel_id] = time.monotonic()
        return ''
    with _lock:
        _artist_channel_name_cache[channel_id] = name
        _artist_channel_name_failed.pop(channel_id, None)
    return name


def _prefetch_artist_channel_names(rows: Any) -> None:
    """Read, a few at once, the artist channels :func:`_credited_artist_names`
    will look up for *rows* (playlist rows), so a long playlist doesn't
    wait on one lookup after another."""

    wanted: set[str] = set()
    for row in rows or []:
        entries = [
            entry
            for entry in (row or {}).get('artists') or []
            if isinstance(entry, dict) and str(entry.get('name') or '').strip()
        ]
        if len(entries) < 2:
            continue
        wanted.update(
            str(entry.get('id') or '') for entry in entries if entry.get('id')
        )
    with _lock:
        wanted -= _artist_channel_name_cache.keys()
    if len(wanted) < 2:
        return
    with ThreadPoolExecutor(max_workers=_CHANNEL_NAME_WORKERS) as pool:
        list(pool.map(_artist_channel_name, sorted(wanted)))


def _credited_artist_names(entries: Any) -> list[str]:
    """The artist names of a YouTube Music credit (a list of ``{name,
    id}``), one per artist - with an act it split into its members joined
    back into one name.

    YouTube Music credits some duos as their members: "Henrique &
    Juliano" comes back as "Henrique" (linked to the duo's own channel)
    and "Juliano" (linked to an unrelated namesake), on the album as well
    as on its tracks - and in either order: "Mateus" (a namesake), then
    "Jorge" (linked to "Jorge & Mateus"). The tell is a member's channel
    named after the whole act rather than after the name credited, and
    that act's name made of the names next to it. A real collaboration
    ("Christina Aguilera, Lil' Kim, ...") credits each artist under their
    own channel's name, so it's left alone. Costs one lookup per artist
    channel in a credit of two or more, cached.
    """

    credited = [
        (str(entry.get('name') or '').strip(), str(entry.get('id') or ''))
        for entry in entries or []
        if isinstance(entry, dict) and str(entry.get('name') or '').strip()
    ]
    index = 0
    while len(credited) > 1 and index < len(credited):
        name, channel_id = credited[index]
        act = _artist_channel_name(channel_id) if channel_id else ''
        span = None
        if act and act.casefold() != name.casefold():
            span = _act_span([n for n, _id in credited], index, act)
        if span is None:
            index += 1
            continue
        start, end = span
        credited[start:end] = [(act, '')]
        index = start + 1
    return [name for name, _id in credited]


def _act_span(
    names: list[str], index: int, act: str
) -> Optional[tuple[int, int]]:
    """The ``(start, end)`` of the run of *names* around *index* that make
    up *act* (see :func:`album_artist.is_act_of`), the longest first;
    ``None`` when there is none."""

    for size in range(len(names), 1, -1):
        for start in range(
            max(0, index - size + 1), min(index, len(names) - size) + 1
        ):
            if is_act_of(names[start : start + size], act):
                return start, start + size
    return None


DEFAULT_COVER_RESOLUTION = 1200

# Mutable module-level target, set from Settings (see
# set_cover_resolution) so every function below that resolves a YouTube
# Music thumbnail through _upgrade_thumbnail picks it up without each of
# them needing to accept and thread a resolution parameter through their
# own callers. Verified against the live CDN: YouTube Music resizes the
# release's master image to the size asked for, and sends the master
# itself - 1400 to 2400px for the releases measured - when asked for
# more, never an enlarged copy.
_cover_resolution = DEFAULT_COVER_RESOLUTION
# The "Minimum cover size" setting (0 = off). A first request smaller
# than it would only be thrown away for a larger cover from another
# source (downloader._download_cover_meeting), so the first request asks
# for at least this much - up to _MAX_FIRST_REQUEST, the largest master
# YouTube Music or iTunes has been seen to keep.
_cover_minimum = 0
_MAX_FIRST_REQUEST = 3000


def set_cover_resolution(pixels: int) -> None:
    """Set the target size (in pixels, both dimensions) for YouTube
    Music cover art requested via _upgrade_thumbnail from here on.

    Spotify-sourced cover art is unaffected: Downtify already picks the
    largest size Spotify's embed API offers (see spotify._largest_image)
    and Spotify's image URLs have no equivalent resizable suffix to
    raise further.
    """
    global _cover_resolution
    _cover_resolution = pixels


def set_cover_minimum(pixels: int) -> None:
    """Set the "Minimum cover size" (0 = off) the cover size is raised
    to (see :func:`cover_resolution`)."""

    global _cover_minimum
    _cover_minimum = max(0, int(pixels or 0))


def cover_resolution() -> int:
    """The cover size to ask YouTube Music and Deezer for: the "Cover
    size" setting (see set_cover_resolution), raised to the minimum
    cover size when that is larger (capped at _MAX_FIRST_REQUEST).
    downtify.metadata.deezer reads this too, picking the smallest of Deezer's four
    fixed image sizes that still meets it, since a Deezer image can't be
    resized by editing its URL the way a YouTube Music thumbnail can (see
    deezer._cover_from_images)."""
    return max(_cover_resolution, min(_cover_minimum, _MAX_FIRST_REQUEST))


def _resize_thumbnail(url: str, size: int) -> str:
    """Replace the size suffix on a YT thumbnail with the given one."""

    if not url:
        return url
    return re.sub(r'=w\d+-h\d+.*$', f'=w{size}-h{size}-l90-rj', url)


def resize_thumbnail(url: str, size: int) -> str:
    """*url* (a YouTube Music cover) asked for at *size* pixels."""

    return _resize_thumbnail(url, size)


def _upgrade_thumbnail(url: str) -> str:
    """Replace the size suffix on a YT thumbnail with a larger one."""

    return _resize_thumbnail(url, cover_resolution())


# Playlist (not per-track) cover art always targets this size, independent
# of the user's configured cover_resolution — mirroring how Spotify
# playlist covers already use the largest size its embed API offers,
# unaffected by that same setting (see set_cover_resolution).
_PLAYLIST_COVER_SIZE = 1200


def _parse_duration(value: Any) -> int:
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        return 0
    parts = value.split(':')
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return 0
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    return 0


def _result_to_song(
    result: dict[str, Any], *, rejoin_acts: bool = False
) -> Optional[dict[str, Any]]:
    """*result* (a search or playlist row) as a song dict. *rejoin_acts*
    joins back an act YouTube Music split into its members (see
    :func:`_credited_artist_names`) - for a row about to be downloaded,
    not for a page of search results, as it may cost a lookup."""

    video_id = result.get('videoId')
    if not video_id:
        return None
    if rejoin_acts:
        artists = _credited_artist_names(result.get('artists'))
    else:
        artists = [
            a.get('name', '')
            for a in (result.get('artists') or [])
            if isinstance(a, dict) and a.get('name')
        ]
    artists = _extract_title_featuring_artist(result.get('title', ''), artists)
    thumbs = result.get('thumbnails') or []
    cover = thumbs[-1].get('url', '') if thumbs else ''
    cover = _upgrade_thumbnail(cover)
    album = result.get('album') or {}
    album_name = album.get('name', '') if isinstance(album, dict) else ''
    album_id = str(album.get('id') or '') if isinstance(album, dict) else ''
    duration = result.get('duration_seconds') or _parse_duration(
        result.get('duration')
    )
    year_str = str(result.get('year') or '').strip()
    release_date = (
        year_str if len(year_str) == 4 and year_str.isdigit() else ''
    )
    row = {
        'song_id': video_id,
        'name': result.get('title', ''),
        'artists': artists,
        'album_name': album_name,
        # Where the search page's album and artist names lead: the
        # YouTube Music album and each credited artist's channel.
        'album_url': (
            f'https://music.youtube.com/browse/{album_id.strip()}'
            if album_id.strip()
            else ''
        ),
        'artist_urls': _artist_channel_urls(result.get('artists')),
        'cover_url': cover,
        'duration': duration,
        'url': f'https://music.youtube.com/watch?v={video_id}',
        'explicit': bool(result.get('isExplicit')),
        'year': year_str,
        'release_date': release_date,
        'source': 'youtube',
    }
    row['spotify_url'] = spotify_open_url(row)
    return row


def _artist_channel_urls(artists: Any) -> dict[str, str]:
    """``{name: YouTube Music channel URL}`` for each artist entry of a
    search row that carries a channel id (uncredited ones don't)."""

    urls: dict[str, str] = {}
    for artist in artists or []:
        if not isinstance(artist, dict):
            continue
        name = str(artist.get('name') or '').strip()
        channel_id = str(artist.get('id') or '').strip()
        if name and channel_id:
            urls[name] = f'https://music.youtube.com/channel/{channel_id}'
    return urls


def spotify_open_url(song: dict[str, Any]) -> str:
    """Web URL to open this row on Spotify (track link or search fallback)."""

    raw = str(song.get('url') or '').strip()
    if 'open.spotify.com' in raw:
        return raw
    artists = song.get('artists') or []
    artist = ', '.join(str(a).strip() for a in artists[:3] if str(a).strip())
    title = str(song.get('name') or '').strip()
    term = f'{artist} {title}'.strip() if artist else title
    if not term:
        return ''
    return f'https://open.spotify.com/search/{quote(term)}'


def _parse_text_search_query(query: str) -> tuple[list[str], str]:
    text = query.strip()
    if not text:
        return [], ''
    if ' - ' in text:
        left, right = text.split(' - ', 1)
        artist = left.strip()
        title = right.strip()
        if artist and title:
            return [artist], title
    return [], text


def song_stub_from_text_query(query: str) -> Optional[dict[str, Any]]:
    """Build a minimal song row for slskd matching when browse search has no hits."""
    artists, title = _parse_text_search_query(query)
    text = query.strip()
    if not text:
        return None
    song_id = f'search-{zlib.crc32(text.encode()):08x}'
    row = {
        'song_id': song_id,
        'name': title,
        'artists': artists,
        'album_name': '',
        'cover_url': '',
        'duration': 0,
        'url': f'downtify-search:{song_id}',
        'explicit': False,
        'year': '',
        'release_date': '',
        'source': 'text_search',
    }
    row['spotify_url'] = spotify_open_url(row)
    return row


def search_songs(query: str, limit: int = 20) -> list[dict[str, Any]]:
    if not query.strip():
        return []
    try:
        results = _ytm().search(query, filter='songs', limit=limit)
    except Exception:
        logger.exception('YouTube Music search failed')
        return []
    titles = [
        str(r.get('title') or '')[:60]
        for r in results[:8]
        if isinstance(r, dict)
    ]
    _log_ytm_summary_search(
        phase='browse',
        query=query,
        filt='songs',
        results_len=len(results),
        first_titles=titles,
    )
    _log_ytm_response(f'search songs q={query[:80]!r}', results)
    songs: list[dict[str, Any]] = []
    for result in results:
        song = _result_to_song(result)
        if song:
            songs.append(song)
    return songs


def _watch_track_to_song(
    entry: Any, *, position: int, total: int
) -> Optional[dict[str, Any]]:
    """One ``get_watch_playlist`` entry as a downloadable song row.

    ``match`` decays with the position: YouTube ranks "Up next" by
    relevance but gives no score, so the first row counts as a perfect
    match and the last one as barely related.
    """

    if not isinstance(entry, dict):
        return None
    video_id = str(entry.get('videoId') or '').strip()
    title = str(entry.get('title') or '').strip()
    artists = [
        str(a.get('name') or '').strip()
        for a in (entry.get('artists') or [])
        if isinstance(a, dict) and str(a.get('name') or '').strip()
    ]
    if not video_id or not title or not artists:
        return None
    thumbs = entry.get('thumbnail') or []
    cover = (
        _upgrade_thumbnail(str(thumbs[-1].get('url') or ''))
        if isinstance(thumbs, list) and thumbs
        else ''
    )
    album = entry.get('album') if isinstance(entry.get('album'), dict) else {}
    match = round(max(0.0, 1.0 - position / max(total, 1)), 4)
    return {
        'song_id': video_id,
        'name': title,
        'artists': artists,
        'album_name': str(album.get('name') or ''),
        'cover_url': cover,
        'duration': _parse_duration(entry.get('length')),
        'url': f'https://music.youtube.com/watch?v={video_id}',
        'explicit': False,
        'source': 'youtube',
        'match': match,
    }


def _seed_video_id(
    artist: str, track: str
) -> tuple[str, list[dict[str, Any]]]:
    """The seed track's videoId: the first search hit by its artist.

    Falls back to the very first hit when none names the artist (a
    translation, a feature credit) - a radio mix off a wrong video is
    still closer than no mix at all. With only one of the two (an
    artist or a bare title) the seed is simply the top hit for it.
    """

    artist = str(artist or '').strip()
    track = str(track or '').strip()
    if not artist and not track:
        raise ValueError('artist or track is required')
    query = f'{artist} {track}'.strip()
    hits = search_songs(query, limit=5)
    label = f'{artist} - {track}' if artist and track else (artist or track)
    if not hits:
        raise ValueError(f'No match on YouTube Music for {label}')
    if artist and track:
        want = artist.casefold()
        for hit in hits:
            names = [
                str(a or '').casefold() for a in (hit.get('artists') or [])
            ]
            if want and any(want in name or name in want for name in names):
                video_id = str(hit.get('song_id') or '').strip()
                if video_id:
                    return video_id, hits
    video_id = str(hits[0].get('song_id') or '').strip()
    if not video_id:
        raise ValueError(f'No match on YouTube Music for {label}')
    return video_id, hits


def youtube_similar_tracks(
    artist: str, track: str, *, limit: int = 20
) -> dict[str, Any]:
    """Tracks similar to *track* by *artist*, from YouTube Music itself.

    Resolves the seed to a video, then reads its radio mix ("Up next"
    for that video): what YouTube plays after it. Needs no API key.
    Either *artist* or *track* alone is enough: a bare artist seeds
    from its top hit, a bare title from the top hit for it.
    Returns ``{artist, track, source, tracks}`` where each track is a
    downloadable song row plus ``match``. Raises :class:`ValueError`
    when the seed has no match or YouTube Music can't be reached.
    """

    artist = str(artist or '').strip()
    track = str(track or '').strip()
    if not artist and not track:
        raise ValueError('artist or track is required')
    limit = max(1, min(50, int(limit or 20)))
    seed_id, hits = _seed_video_id(artist, track)
    if not artist or not track:
        seed_hit = next(
            (
                h
                for h in hits
                if str(h.get('song_id') or '').strip() == seed_id
            ),
            hits[0],
        )
        seed_artists = [
            str(a or '').strip()
            for a in (seed_hit.get('artists') or [])
            if str(a or '').strip()
        ]
        seed_title = str(seed_hit.get('name') or '').strip()
        if not artist and seed_artists:
            artist = seed_artists[0]
        if not track and seed_title:
            track = seed_title
    try:
        mix = _ytm().get_watch_playlist(seed_id, limit=limit + 1, radio=True)
    except Exception as exc:
        raise ValueError(f'YouTube Music did not answer: {exc}') from exc
    entries = mix.get('tracks') if isinstance(mix, dict) else None
    if not isinstance(entries, list):
        raise ValueError('YouTube Music answered with an unreadable reply')
    tracks: list[dict[str, Any]] = []
    seen = {seed_id}
    for entry in entries:
        song = _watch_track_to_song(entry, position=len(tracks), total=limit)
        if song is None or song['song_id'] in seen:
            continue
        seen.add(song['song_id'])
        tracks.append(song)
        if len(tracks) >= limit:
            break
    return {
        'artist': artist,
        'track': track,
        'source': 'youtube',
        'tracks': tracks,
    }


def _album_summary(result: dict[str, Any]) -> Optional[dict[str, Any]]:
    browse_id = result.get('browseId')
    if not isinstance(browse_id, str) or not browse_id.strip():
        return None
    artists = [
        a.get('name', '')
        for a in (result.get('artists') or [])
        if isinstance(a, dict) and a.get('name')
    ]
    if artists:
        with _lock:
            _album_search_artist_cache[browse_id.strip()] = artists
    thumbs = result.get('thumbnails') or []
    cover = _upgrade_thumbnail(thumbs[-1].get('url', '')) if thumbs else ''
    return {
        'album_id': browse_id.strip(),
        'name': result.get('title', ''),
        'artists': artists,
        'artist': ', '.join(artists),
        'cover_url': cover,
        'year': str(result.get('year') or '').strip(),
        'explicit': bool(result.get('isExplicit')),
        'url': f'https://music.youtube.com/browse/{browse_id.strip()}',
        'source': 'youtube',
        # YouTube Music's own release-type classification: 'Album',
        # 'Single', or 'EP'. Not every release is actually an "album" —
        # surface it as-is so callers (UI badge, audio tags) don't have
        # to guess.
        'release_type': result.get('type') or '',
    }


def search_albums(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Search YouTube Music for albums matching ``query``.

    Returns lightweight album summaries (not full tracklists) suitable
    for a search-results list; resolve a chosen album's tracks via
    :func:`album_tracks_from_browse_id`.
    """

    if not query.strip():
        return []
    try:
        results = _ytm().search(query, filter='albums', limit=limit)
    except Exception:
        logger.exception('YouTube Music album search failed')
        return []
    titles = [
        str(r.get('title') or '')[:60]
        for r in results[:8]
        if isinstance(r, dict)
    ]
    _log_ytm_summary_search(
        phase='browse_albums',
        query=query,
        filt='albums',
        results_len=len(results),
        first_titles=titles,
    )
    _log_ytm_response(f'search albums q={query[:80]!r}', results)
    albums: list[dict[str, Any]] = []
    for result in results:
        if not isinstance(result, dict):
            continue
        album = _album_summary(result)
        if album:
            albums.append(album)
    return albums


def _artist_summary(result: dict[str, Any]) -> Optional[dict[str, Any]]:
    channel_id = result.get('browseId')
    if not isinstance(channel_id, str) or not channel_id.strip():
        return None
    thumbs = result.get('thumbnails') or []
    cover = _upgrade_thumbnail(thumbs[-1].get('url', '')) if thumbs else ''
    return {
        'artist_id': channel_id.strip(),
        'name': result.get('artist') or '',
        'cover_url': cover,
        'url': f'https://music.youtube.com/channel/{channel_id.strip()}',
        'source': 'youtube',
    }


def search_artists(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Search YouTube Music for artists matching ``query``.

    Returns lightweight artist summaries; resolve a chosen artist's full
    discography (every album and single, each with its full tracklist)
    via :func:`artist_discography_from_channel_id`.
    """

    if not query.strip():
        return []
    try:
        results = _ytm().search(query, filter='artists', limit=limit)
    except Exception:
        logger.exception('YouTube Music artist search failed')
        return []
    titles = [
        str(r.get('artist') or '')[:60]
        for r in results[:8]
        if isinstance(r, dict)
    ]
    _log_ytm_summary_search(
        phase='browse_artists',
        query=query,
        filt='artists',
        results_len=len(results),
        first_titles=titles,
    )
    _log_ytm_response(f'search artists q={query[:80]!r}', results)
    artists: list[dict[str, Any]] = []
    for result in results:
        if not isinstance(result, dict):
            continue
        artist = _artist_summary(result)
        if artist:
            artists.append(artist)
    return artists


def resolve_artist_id(name: str) -> Optional[str]:
    """YouTube Music channel id for an exact name match, or ``None`` if no
    search result's name matches exactly. Case and the characters a file
    name can't hold are ignored (``ACDC`` matches ``AC/DC``, see
    :func:`downtify.downloads.naming.file_name_key`).

    Deliberately strict, same reasoning as
    :func:`downtify.metadata.deezer.resolve_artist_id`/
    :func:`downtify.metadata.apple_music.resolve_artist_id`: an unrelated top
    result would silently attach the wrong artist's id to this one's
    profile. Used by :func:`downtify.discovery.artist_profile.resolve_platform_ids`
    to fill in ``platforms_id.youtubemusic`` - YouTube Music has no bio
    of its own in the profile picker anymore, just this id.
    """

    text = name.strip()
    wanted = file_name_key(text)
    if not wanted:
        return None
    for artist in search_artists(text, limit=25):
        if file_name_key(str(artist.get('name') or '')) == wanted:
            return artist.get('artist_id') or None
    return None


def _artist_discography_browse_id(channel_id: str) -> str:
    """BrowseId for an artist's full "See all" albums/singles grid page.

    Distinct from the artist's own channelId. YouTube Music's "More"
    button on an artist's Albums/Singles shelf links to this same id
    (``MPAD`` + channelId) — visible directly in the button's own
    navigation endpoint, and in the URL if you click it yourself:
    ``https://music.youtube.com/browse/MPAD<channelId>``.
    """
    return f'MPAD{channel_id}'


def _fetch_full_artist_section(
    channel_id: str, params: str
) -> list[dict[str, Any]]:
    """Fetch every entry of an artist's 'albums' or 'singles' shelf.

    ytmusicapi's own ``get_artist_albums(channelId, params)`` sends the
    artist's own channelId as the browseId, which returns the *artist's
    home page* again (a channel can have several other carousels besides
    Albums/Singles, e.g. "Top songs") instead of the dedicated
    discography grid — its navigation code then assumes the first
    section of that response is the grid it wants, finds an unrelated
    shelf instead, and raises a KeyError. Upstream closed this as "not
    planned": https://github.com/sigma67/ytmusicapi/issues/595. This
    requests the correct discography browseId directly instead (see
    ``_artist_discography_browse_id``), reusing ytmusicapi's own
    lower-level request/parse/continuation helpers.
    """
    body = {
        'browseId': _artist_discography_browse_id(channel_id),
        'params': params,
    }
    ytm = _ytm()
    response = ytm._send_request('browse', body)
    results = nav(response, SINGLE_COLUMN_TAB + SECTION_LIST_ITEM)
    contents = nav(results, GRID_ITEMS, True) or []
    albums = _parse_ytm_albums(contents)
    grid = nav(results, GRID, True) or {}
    if 'continuations' in grid:

        def _request_more(additional_params: Any) -> Any:
            return ytm._send_request('browse', body, additional_params)

        albums.extend(
            get_continuations(
                grid,
                'gridContinuation',
                None,
                _request_more,
                _parse_ytm_albums,
            )
        )
    return albums


def _artist_albums_full_list(
    channel_id: str, section: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return every entry of an artist page's 'albums'/'singles' section.

    The section as returned by ``get_artist`` only ever holds a short
    preview (~10 entries); the ``params`` continuation token it carries
    is used to fetch the complete list from the artist's discography
    browse page (see ``_fetch_full_artist_section``).
    """

    results = [
        r for r in (section.get('results') or []) if isinstance(r, dict)
    ]
    params = section.get('params')
    if not params:
        return results
    try:
        full = _fetch_full_artist_section(channel_id, params)
    except Exception:
        logger.opt(exception=True).debug(
            'Fetching full artist discography failed for {}', channel_id
        )
        return results
    return [r for r in (full or []) if isinstance(r, dict)] or results


def artist_info_from_channel_id(channel_id: str) -> dict[str, Any]:
    """Resolve an artist's own profile info: name, thumbnail, bio.

    Distinct from :func:`artist_albums_from_channel_id` (their releases)
    and :func:`artist_top_songs_from_channel_id`/
    :func:`artist_top_albums_from_channel_id` (their popular tracks/
    albums) - this is just the "About" info for the artist page itself.
    Returns ``{}`` if the artist can't be resolved at all.
    """

    try:
        artist_data = _ytm().get_artist(channel_id)
    except Exception:
        logger.exception('YouTube Music get_artist failed for {}', channel_id)
        return {}

    thumbs = artist_data.get('thumbnails') or []
    cover = _upgrade_thumbnail(thumbs[-1].get('url', '')) if thumbs else ''
    return {
        'artist_id': channel_id,
        'name': str(artist_data.get('name') or '').strip(),
        'cover_url': cover,
        'description': str(artist_data.get('description') or '').strip(),
        'url': f'https://music.youtube.com/channel/{channel_id}',
        'source': 'youtube',
    }


def artist_similar_from_channel_id(channel_id: str) -> list[dict[str, Any]]:
    """Resolve an artist's "Fans might also like" shelf as lightweight
    artist summaries. Same shape as :func:`search_artists` results.

    YouTube Music only ever offers a short, fixed list here (~10 - no
    'params' continuation is offered, unlike the albums/singles shelves).
    """

    try:
        artist_data = _ytm().get_artist(channel_id)
    except Exception:
        logger.exception('YouTube Music get_artist failed for {}', channel_id)
        return []

    section = artist_data.get('related')
    if not isinstance(section, dict):
        return []
    artists = []
    for entry in section.get('results') or []:
        if not isinstance(entry, dict):
            continue
        related_id = entry.get('browseId')
        if not isinstance(related_id, str) or not related_id.strip():
            continue
        thumbs = entry.get('thumbnails') or []
        cover = _upgrade_thumbnail(thumbs[-1].get('url', '')) if thumbs else ''
        artists.append({
            'artist_id': related_id.strip(),
            'name': entry.get('title') or '',
            'cover_url': cover,
            'url': f'https://music.youtube.com/channel/{related_id.strip()}',
            'source': 'youtube',
        })
    return artists


def artist_albums_from_channel_id(channel_id: str) -> list[dict[str, Any]]:
    """Resolve every album and single for an artist as lightweight summaries.

    Same shape as :func:`search_albums` results (no tracklists). This is
    deliberate: listing an artist's releases never needs their tracks - a
    caller that wants a specific release's tracks resolves it separately,
    once the user actually opens it, via :func:`album_tracks_from_browse_id`.
    Resolving every tracklist just to list the discography would mean one
    extra YouTube Music round-trip *per release*, turning a single
    ``get_artist`` call into dozens for a prolific artist. Duplicates (a
    release appearing in both the albums and singles sections) are
    de-duplicated.
    """

    try:
        artist_data = _ytm().get_artist(channel_id)
    except Exception:
        logger.exception('YouTube Music get_artist failed for {}', channel_id)
        return []

    artist_name = str(artist_data.get('name') or '').strip()
    entries: list[tuple[dict[str, Any], str]] = []
    for section_key, release_type in (
        ('albums', 'Album'),
        ('singles', 'Single'),
    ):
        section = artist_data.get(section_key)
        if not isinstance(section, dict):
            continue
        for entry in _artist_albums_full_list(channel_id, section):
            entries.append((entry, release_type))

    # dedupe by browseId (a release occasionally shows up in both sections)
    deduped: dict[str, tuple[dict[str, Any], str]] = {}
    for entry, default_release_type in entries:
        browse_id = entry.get('browseId')
        if not isinstance(browse_id, str) or not browse_id.strip():
            continue
        deduped.setdefault(browse_id.strip(), (entry, default_release_type))

    logger.info(
        'YouTube Music get_artist {!r} channelId={} albums={} singles={} '
        'unique={}',
        artist_name,
        channel_id,
        sum(1 for _, rt in entries if rt == 'Album'),
        sum(1 for _, rt in entries if rt == 'Single'),
        len(deduped),
    )

    return [
        _artist_album_entry_to_summary(
            browse_id, entry, artist_name, default_release_type
        )
        for browse_id, (entry, default_release_type) in deduped.items()
    ]


def _artist_album_entry_to_summary(
    browse_id: str,
    entry: dict[str, Any],
    artist_name: str,
    default_release_type: str,
) -> dict[str, Any]:
    """Build one album summary dict from a raw ``get_artist`` shelf entry.

    Same shape as :func:`search_albums` results (no tracklists) — shared
    by :func:`artist_albums_from_channel_id` (full discography) and
    :func:`artist_top_albums_from_channel_id` (the shelf's own preview,
    unexpanded).
    """
    thumbs = entry.get('thumbnails') or []
    cover = _upgrade_thumbnail(thumbs[-1].get('url', '')) if thumbs else ''
    return {
        'album_id': browse_id,
        'name': entry.get('title') or '',
        'artists': [artist_name] if artist_name else [],
        'artist': artist_name,
        'cover_url': cover,
        'year': str(entry.get('year') or '').strip(),
        'explicit': bool(entry.get('isExplicit')),
        'url': f'https://music.youtube.com/browse/{browse_id}',
        'source': 'youtube',
        # the singles section carries YTM's own 'Single'/'EP' split;
        # the albums section doesn't distinguish further, so it always
        # falls back to the section's own default ('Album').
        'release_type': entry.get('type') or default_release_type,
    }


_TOP_ALBUMS_LIMIT = 5


def _popularity_sort_continuation(
    response: dict[str, Any],
) -> Optional[dict[str, Any]]:
    """Find the "Popularity" entry in a discography page's sort-order
    menu and return its reloadable-continuation payload, or ``None`` if
    the page doesn't carry a sort menu at all (e.g. too few releases for
    YouTube Music to bother offering one).
    """
    try:
        sort_options = nav(
            response,
            SINGLE_COLUMN_TAB
            + SECTION
            + HEADER_SIDE
            + [
                'endItems',
                0,
                'musicSortFilterButtonRenderer',
                'menu',
                'musicMultiSelectMenuRenderer',
                'options',
            ],
        )
    except Exception:
        return None
    for option in sort_options:
        title = nav(option, MULTI_SELECT + TITLE_TEXT, True)
        if isinstance(title, str) and title.strip().lower() == 'popularity':
            return nav(
                option,
                [
                    *MULTI_SELECT,
                    'selectedCommand',
                    'commandExecutorCommand',
                    'commands',
                    -1,
                    'browseSectionListReloadEndpoint',
                ],
                True,
            )
    return None


def _fetch_artist_section_by_popularity(
    channel_id: str, params: str, limit: int
) -> list[dict[str, Any]]:
    """Fetch an artist's 'albums'/'singles' shelf sorted by YouTube
    Music's own "Popularity" ordering, truncated to ``limit`` entries.

    This is literally what selecting "Popularity" from the sort dropdown
    on an artist's discography page does — see
    ``_fetch_full_artist_section``'s docstring for why the discography
    browseId, not the artist's channelId itself, is needed to even reach
    that page (and its sort menu) in the first place.
    """
    body = {
        'browseId': _artist_discography_browse_id(channel_id),
        'params': params,
    }
    ytm = _ytm()
    response = ytm._send_request('browse', body)
    continuation = _popularity_sort_continuation(response)
    if not continuation:
        return []
    additional_params = get_reloadable_continuation_params({
        'continuations': [continuation['continuation']]
    })
    response = ytm._send_request('browse', body, additional_params)
    results = nav(response, SECTION_LIST_CONTINUATION + CONTENT)
    contents = nav(results, GRID_ITEMS, True) or []
    return _parse_ytm_albums(contents)[:limit]


def artist_top_albums_from_channel_id(channel_id: str) -> list[dict[str, Any]]:
    """Resolve an artist's most popular albums as lightweight summaries.

    Fetches the discography page sorted by YouTube Music's own
    "Popularity" order and takes the first :data:`_TOP_ALBUMS_LIMIT`.
    Falls back to the "Albums" shelf's own (unsorted) preview when no
    'params' continuation is offered at all, or the popularity fetch
    fails for any reason — an artist with too few releases for YouTube
    Music to paginate doesn't get a sort menu either, so this covers the
    same case that would make the continuation lookup a no-op anyway.
    Singles/EPs are not included, matching the "Albums" shelf itself.
    """

    try:
        artist_data = _ytm().get_artist(channel_id)
    except Exception:
        logger.exception('YouTube Music get_artist failed for {}', channel_id)
        return []

    artist_name = str(artist_data.get('name') or '').strip()
    section = artist_data.get('albums')
    if not isinstance(section, dict):
        return []

    params = section.get('params')
    entries: list[dict[str, Any]] = []
    if params:
        try:
            entries = _fetch_artist_section_by_popularity(
                channel_id, params, _TOP_ALBUMS_LIMIT
            )
        except Exception:
            logger.opt(exception=True).debug(
                'Fetching popularity-sorted albums failed for {}',
                channel_id,
            )
    if not entries:
        entries = [
            r for r in (section.get('results') or []) if isinstance(r, dict)
        ][:_TOP_ALBUMS_LIMIT]

    albums = []
    for entry in entries:
        browse_id = entry.get('browseId')
        if not isinstance(browse_id, str) or not browse_id.strip():
            continue
        albums.append(
            _artist_album_entry_to_summary(
                browse_id.strip(), entry, artist_name, 'Album'
            )
        )
    return albums


def artist_top_songs_from_channel_id(channel_id: str) -> list[dict[str, Any]]:
    """Resolve an artist's 'Top songs' shelf as lightweight song summaries.

    Same shape as :func:`search_songs` results. This is YouTube Music's
    own popularity-ranked preview (~10 entries, no further pagination
    offered) — distinct from the full discography, which is resolved a
    release at a time via :func:`album_tracks_from_browse_id`.
    """

    try:
        artist_data = _ytm().get_artist(channel_id)
    except Exception:
        logger.exception('YouTube Music get_artist failed for {}', channel_id)
        return []

    section = artist_data.get('songs')
    if not isinstance(section, dict):
        return []
    results = [
        r for r in (section.get('results') or []) if isinstance(r, dict)
    ]
    songs: list[dict[str, Any]] = []
    for result in results:
        song = _result_to_song(result)
        if song:
            songs.append(song)
    return songs


_PLAYS_RE = re.compile(r'^\s*(\d[\d.,]*)\s*([KMB])?\s+plays?\s*$', re.I)
_PLAYS_MULTIPLIER = {'': 1, 'K': 10**3, 'M': 10**6, 'B': 10**9}


def _parse_play_count(text: Any) -> int:
    """``'1.2B plays'`` -> ``1200000000``; ``0`` if it isn't a play count.

    YouTube Music only reports a rounded figure (``4.4M plays``), so the
    result is an approximation, not the real total. The text is English
    because the client is created without a language.
    """

    match = _PLAYS_RE.match(text) if isinstance(text, str) else None
    if match is None:
        return 0
    digits, suffix = match.group(1), (match.group(2) or '').upper()
    try:
        value = float(digits.replace(',', ''))
    except ValueError:
        return 0
    return int(round(value * _PLAYS_MULTIPLIER[suffix]))


def _music_list_rows(node: Any) -> list[dict[str, Any]]:
    """Every ``musicResponsiveListItemRenderer`` under *node*."""

    rows: list[dict[str, Any]] = []
    if isinstance(node, dict):
        row = node.get('musicResponsiveListItemRenderer')
        if isinstance(row, dict):
            rows.append(row)
        for value in node.values():
            rows.extend(_music_list_rows(value))
    elif isinstance(node, list):
        for value in node:
            rows.extend(_music_list_rows(value))
    return rows


def _playlist_play_counts(playlist_id: str) -> dict[str, int]:
    """``{videoId: approximate play count}`` for a playlist's first page.

    ``ytmusicapi`` reads the "plays" column only for albums, so
    ``get_playlist`` reports ``views: None`` for a playlist like an
    artist's Top songs even though every row carries it. This reads the
    same ``browse`` response directly instead. Best effort: any failure
    returns ``{}`` and the songs simply have no count.
    """

    browse_id = (
        playlist_id if playlist_id.startswith('VL') else f'VL{playlist_id}'
    )
    try:
        response = _ytm()._send_request('browse', {'browseId': browse_id})
    except Exception:
        logger.opt(exception=True).warning(
            'YouTube Music play counts unavailable for {}', playlist_id
        )
        return {}

    counts: dict[str, int] = {}
    for row in _music_list_rows(response):
        video_id = (row.get('playlistItemData') or {}).get('videoId')
        if not video_id:
            continue
        for column in row.get('flexColumns') or []:
            runs = (
                column.get('musicResponsiveListItemFlexColumnRenderer') or {}
            ).get('text', {}).get('runs') or []
            plays = _parse_play_count(runs[0].get('text') if runs else None)
            if plays:
                counts[video_id] = plays
                break
    return counts


def artist_full_top_songs_from_channel_id(
    channel_id: str,
) -> list[dict[str, Any]]:
    """Full 'Top songs' playlist for an artist, beyond the ~5-10 item
    preview :func:`artist_top_songs_from_channel_id` returns.

    The artist's ``songs`` shelf carries its own ``browseId`` for an
    auto-generated playlist covering the shelf in full — resolved the same
    way any YouTube Music playlist is, via :func:`playlist_tracks_from_id`.
    Each song gets an approximate ``play_count`` (with
    ``play_count_approx``) when the response has one.
    Returns ``[]`` if the artist, its songs shelf, or the shelf's browseId
    can't be resolved at all.
    """

    try:
        artist_data = _ytm().get_artist(channel_id)
    except Exception:
        logger.exception('YouTube Music get_artist failed for {}', channel_id)
        return []

    section = artist_data.get('songs')
    if not isinstance(section, dict):
        return []
    browse_id = section.get('browseId')
    if not browse_id:
        return []

    try:
        songs = playlist_tracks_from_id(browse_id)
    except Exception:
        logger.exception(
            'Failed to resolve full top-songs playlist {} for artist {}',
            browse_id,
            channel_id,
        )
        return []

    plays = _playlist_play_counts(browse_id) if songs else {}
    for song in songs:
        count = plays.get(song.get('song_id') or '')
        if count:
            song['play_count'] = count
            song['play_count_approx'] = True
    return songs


_YOUTUBE_URL_HOSTS = ('youtube.com', 'youtu.be', 'music.youtube.com')
_YOUTUBE_VIDEO_ID_RE = re.compile(
    r'(?:[?&]v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{6,})'
)
_YOUTUBE_ALBUM_BROWSE_RE = re.compile(r'/browse/(MPREb_[A-Za-z0-9_-]+)')
_YOUTUBE_ALBUM_PLAYLIST_RE = re.compile(r'[?&]list=(OLAK5uy_[A-Za-z0-9_-]+)')
_YOUTUBE_ARTIST_CHANNEL_RE = re.compile(r'/channel/(UC[A-Za-z0-9_-]+)')
_YOUTUBE_ARTIST_HANDLE_RE = re.compile(r'\.com/(@[^/?#&]+)')
_YOUTUBE_PLAYLIST_ID_RE = re.compile(r'[?&]list=([A-Za-z0-9_-]+)')
_YOUTUBE_PLAYLIST_BROWSE_RE = re.compile(r'/browse/VL([A-Za-z0-9_-]+)')


def _is_radio_mix(playlist_id: str) -> bool:
    # "RD..." ids are endless auto-generated radio mixes (not a fixed
    # list); "RDCLAK5uy_..." ones are YouTube Music's curated playlists.
    return playlist_id.startswith('RD') and not playlist_id.startswith(
        'RDCLAK5uy_'
    )


def parse_youtube_url(url: str) -> Optional[tuple[str, str]]:
    """Parse a YouTube/YouTube Music URL into ``(kind, id)``.

    ``kind`` is ``'track'`` (a watchable videoId), ``'album'`` (a
    ``MPREb_`` browse id, or an ``OLAK5uy_`` audio-playlist id — pass
    either straight to :func:`album_tracks_from_browse_id`, which
    resolves the playlist form to a browse id itself), ``'playlist'`` (a
    user or curated playlist id — pass to :func:`playlist_tracks_from_id`)
    or ``'artist'`` (a ``UC``-prefixed channel id, or an ``@handle`` —
    pass either to :func:`resolve_artist_channel_id` first). Returns
    ``None`` for URLs that aren't recognized YouTube links at all.

    A ``watch?v=...&list=...`` URL is the song that was playing, not the
    playlist around it, so it stays a ``'track'``.
    """

    if not url or not any(host in url for host in _YOUTUBE_URL_HOSTS):
        return None
    match = _YOUTUBE_ALBUM_BROWSE_RE.search(url)
    if match:
        return 'album', match.group(1)
    match = _YOUTUBE_ALBUM_PLAYLIST_RE.search(url)
    if match:
        return 'album', match.group(1)
    match = _YOUTUBE_ARTIST_CHANNEL_RE.search(url)
    if match:
        return 'artist', match.group(1)
    match = _YOUTUBE_ARTIST_HANDLE_RE.search(url)
    if match:
        return 'artist', unquote(match.group(1))
    match = _YOUTUBE_PLAYLIST_BROWSE_RE.search(url)
    if match:
        return 'playlist', match.group(1)
    video = _YOUTUBE_VIDEO_ID_RE.search(url)
    if video:
        return 'track', video.group(1)
    match = _YOUTUBE_PLAYLIST_ID_RE.search(url)
    if match and not _is_radio_mix(match.group(1)):
        return 'playlist', match.group(1)
    return None


_channel_id_cache: dict[str, str] = {}


def resolve_artist_channel_id(channel_or_handle: str) -> str:
    """Turn the ``'artist'`` id from :func:`parse_youtube_url` into a
    ``UC...`` channel id.

    A channel id is returned as is. An ``@handle`` is resolved through
    YouTube Music's own URL resolver, the same call its web app makes
    when a ``music.youtube.com/@handle`` link is opened. A handle that
    doesn't belong to an artist resolves to the YouTube Music home page
    instead of a channel, and raises ``ValueError``.
    """

    value = (channel_or_handle or '').strip()
    if value.startswith('UC'):
        return value
    if not value.startswith('@'):
        raise ValueError(f'Not a YouTube channel id or handle: {value!r}')
    with _lock:
        cached = _channel_id_cache.get(value.casefold())
    if cached:
        return cached
    # The resolver only maps handles to artist pages on the
    # music.youtube.com host; a www.youtube.com URL comes back unresolved.
    response = _ytm()._send_request(
        'navigation/resolve_url',
        {'url': f'https://music.youtube.com/{quote(value, safe="@")}'},
    )
    _log_ytm_response(f'resolve_url {value}', response)
    endpoint = (response or {}).get('endpoint') or {}
    browse_id = (endpoint.get('browseEndpoint') or {}).get('browseId') or ''
    if not browse_id.startswith('UC'):
        raise ValueError(f'No YouTube Music artist found for {value}')
    with _lock:
        _channel_id_cache[value.casefold()] = browse_id
    return browse_id


# A YouTube Music hit further than this (seconds) from the source track's
# length is a weak match — likely a different recording that happens to
# share title and artist, such as a dubbed/translated version — so
# standard YouTube is searched for a closer one before settling for it.
_STRONG_MATCH_MAX_DURATION_DIFF = 10
# Standard-YouTube hits are mostly music videos and user uploads; beyond
# this gap it's a long intro/outro cut, a loop or a compilation, never the
# song itself.
_YOUTUBE_MAX_DURATION_DIFF = 30
_YOUTUBE_SEARCH_LIMIT = 10


#: Sources (YouTube video ids, SoundCloud track URLs) the match being
#: made must not pick: uploads found wrong for this song before (see
#: ``downtify/downloads/download_sources.py``). Set with :func:`excluding_sources`.
_EXCLUDED_SOURCES: ContextVar[frozenset[str]] = ContextVar(
    'downtify_excluded_sources', default=frozenset()
)


@contextmanager
def excluding_sources(sources: Iterable[str]) -> Iterator[None]:
    """Within the block, no matcher picks any of *sources*."""

    token = _EXCLUDED_SOURCES.set(
        frozenset(str(s) for s in sources if s) | _EXCLUDED_SOURCES.get()
    )
    try:
        yield
    finally:
        _EXCLUDED_SOURCES.reset(token)


def excluded_source(source: Any) -> bool:
    """Whether *source* was rejected for the song being matched."""

    return bool(source) and str(source) in _EXCLUDED_SOURCES.get()


def find_match(
    song: dict[str, Any],
) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    """Return ``(videoId, full_result)`` that best matches ``song``.

    YouTube Music is searched first (see :func:`_find_youtube_music_match`)
    since its catalog uploads carry the cleanest audio. Some songs are
    missing there, or only present as a different recording, so when it
    finds nothing — or only a hit whose length is off by more than
    :data:`_STRONG_MATCH_MAX_DURATION_DIFF` — standard YouTube is searched
    too (:func:`_find_match_via_youtube`). A YouTube hit replaces a weak
    YouTube Music one only when its length is strictly closer.

    The full result is the raw ytmusicapi search hit and is useful for
    enrichment (album name, fallback cover, etc.); it is ``None`` for a
    standard-YouTube match, which carries no catalog metadata. Both
    elements are ``None`` if no acceptable match is found.
    """

    video_id, match = _find_youtube_music_match(song)
    ytm_diff = _duration_diff(song, match)
    if video_id and (
        ytm_diff is None or ytm_diff <= _STRONG_MATCH_MAX_DURATION_DIFF
    ):
        return video_id, match

    yt_video_id, yt_diff = _find_match_via_youtube(song)
    if not yt_video_id:
        return video_id, match
    if video_id and (yt_diff is None or yt_diff >= ytm_diff):
        logger.info(
            'find_match keeping weak YouTube Music videoId={} (off by {}s) '
            'over YouTube videoId={} (off by {}s)',
            video_id,
            ytm_diff,
            yt_video_id,
            yt_diff,
        )
        return video_id, match
    logger.info(
        'find_match using standard YouTube videoId={} for title={!r} '
        '(YouTube Music: {})',
        yt_video_id,
        song.get('name'),
        f'videoId={video_id} off by {ytm_diff}s' if video_id else 'no match',
    )
    return yt_video_id, None


def _duration_diff(
    song: dict[str, Any], result: Optional[dict[str, Any]]
) -> Optional[int]:
    """Seconds between ``song``'s and ``result``'s lengths, if both known."""

    if not result:
        return None
    target = song.get('duration') or 0
    candidate = result.get('duration_seconds') or _parse_duration(
        result.get('duration')
    )
    if not target or not candidate:
        return None
    return abs(int(candidate) - int(target))


def _find_youtube_music_match(
    song: dict[str, Any],
) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    """YouTube Music half of :func:`find_match`: ``(videoId, result)``.

    Searches "<artists> <title>" first, then "<title> <artists>" (see
    below), then the album's tracklist. Either element may be ``None``
    if no acceptable match is found.
    """

    artists = song.get('artists') or []
    artists_q = ' '.join(artists)
    title = song.get('name', '')
    album = song.get('album_name', '')
    query = f'{artists_q} {title}'.strip()
    if not query:
        return None, None
    duration = song.get('duration') or 0

    video_id, result = _search_youtube_music_match(
        query, title, artists, album, duration
    )
    if video_id:
        return video_id, result

    # YouTube Music's ranking depends on word order: for some tracks the
    # artist-first query buries the right song below what the matcher
    # looks at (or omits it), while "<title> <artist>" returns it as the
    # very first result. Same stages and gates, just the other order.
    title_first_query = f'{title} {artists_q}'.strip()
    if title and artists_q and title_first_query != query:
        video_id, result = _search_youtube_music_match(
            title_first_query, title, artists, album, duration
        )
        if video_id:
            logger.info(
                'YouTube Music find_match resolved videoId={} via '
                'title-first query={!r}',
                video_id,
                title_first_query[:160],
            )
            return video_id, result

    # Text search sometimes never returns the correct video at all (see
    # `_find_match_via_album`'s docstring) — try resolving it directly
    # off the album's tracklist before giving up.
    album_video_id, album_match = _find_match_via_album(song)
    if album_video_id:
        return album_video_id, album_match
    logger.info(
        'YouTube Music find_match: no title-matching result for '
        'query={!r} or query={!r} target_title={!r}',
        query[:160],
        title_first_query[:160],
        title,
    )
    return None, None


def _search_youtube_music_match(
    query: str,
    title: str,
    artists: list[str],
    album: str,
    duration: int,
) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    """Best gated YouTube Music ``(videoId, result)`` for one ``query``.

    Runs the unfiltered search (for the "Top result" card), then the
    ``songs`` shelf (``videos`` when that's empty), through
    :func:`_pick_best`. ``(None, None)`` when nothing qualifies.
    """

    # Try an unfiltered (default) search first. Unlike the category-
    # filtered searches below, this is the only request that includes
    # YouTube Music's own "Top result" card — its single best guess for
    # the query — and it is empirically far more reliable than the
    # `songs` shelf for tracks the filtered search omits entirely (e.g.
    # "Held Together" and "Fallen Wires (Remastered 2023)" are both absent
    # from `filter='songs'` results for their own artist+title query,
    # yet resolve instantly as the unfiltered Top result).
    try:
        top_results = _ytm().search(query, limit=5)
    except Exception:
        logger.exception('YouTube Music top-result search failed')
        top_results = []
    _log_ytm_summary_search(
        phase='match_top_result',
        query=query,
        filt='default',
        results_len=len(top_results),
        first_titles=[
            str(r.get('title') or '')[:60]
            for r in top_results[:8]
            if isinstance(r, dict)
        ],
    )
    _log_ytm_response(f'find_match top-result q={query[:80]!r}', top_results)
    usable_top_results = [
        r
        for r in top_results
        if isinstance(r, dict) and r.get('resultType') in {'song', 'video'}
    ]
    top_best = _pick_best(usable_top_results, duration, title, artists, album)
    if top_best is not None:
        logger.info(
            'YouTube Music find_match picked videoId={} title={!r} '
            'year={!r} via=top_result',
            top_best.get('videoId'),
            top_best.get('title'),
            top_best.get('year'),
        )
        _log_ytm_response('find_match chosen row (top result)', top_best)
        return top_best.get('videoId'), top_best

    try:
        results = _ytm().search(query, filter='songs', limit=10)
    except Exception:
        logger.exception('YouTube Music match search failed')
        results = []
    _log_ytm_summary_search(
        phase='match_songs',
        query=query,
        filt='songs',
        results_len=len(results),
        first_titles=[
            str(r.get('title') or '')[:60]
            for r in results[:8]
            if isinstance(r, dict)
        ],
    )
    _log_ytm_response(f'find_match songs q={query[:80]!r}', results)
    if not results:
        try:
            results = _ytm().search(query, filter='videos', limit=10)
        except Exception:
            results = []
        _log_ytm_summary_search(
            phase='match_videos_fallback',
            query=query,
            filt='videos',
            results_len=len(results),
            first_titles=[
                str(r.get('title') or '')[:60]
                for r in results[:8]
                if isinstance(r, dict)
            ],
        )
        _log_ytm_response(f'find_match videos q={query[:80]!r}', results)
    best = _pick_best(results, duration, title, artists, album)
    if best is not None:
        logger.info(
            'YouTube Music find_match picked videoId={} title={!r} year={!r}',
            best.get('videoId'),
            best.get('title'),
            best.get('year'),
        )
        _log_ytm_response('find_match chosen row', best)
        return best.get('videoId'), best
    for result in results:
        # Same hard title/artist requirements as `_pick_best`: never fall
        # back to "the first result" if its title doesn't actually
        # resemble the source track, or if it shares the title but not
        # the artist (title collisions across unrelated artists happen).
        if (
            result.get('videoId')
            and not excluded_source(result.get('videoId'))
            and (not title or _titles_match(title, result.get('title')))
            and _artists_overlap(artists, result)
        ):
            logger.info(
                'YouTube Music find_match fallback first videoId={} title={!r}',
                result.get('videoId'),
                result.get('title'),
            )
            _log_ytm_response('find_match fallback row', result)
            return result['videoId'], result
    return None, None


# Channel-name decorations that aren't part of the artist's name:
# auto-generated "Artist - Topic" channels, "ArtistVEVO", "Artist Official".
_YOUTUBE_CHANNEL_SUFFIX_RE = re.compile(
    r'\s*(?:-\s*topic|vevo|official)\s*$', re.IGNORECASE
)
# Separators between artists in one credit string: an upload's "A & B feat. C
# - Title" head, or a packed YouTube Music entry "A, B, and C".
_ARTIST_CREDIT_SPLIT_RE = re.compile(
    r'\s*(?:,|&|\+|\bx\b|\bvs\.?|\band\b|\bfeat\.?|\bft\.?|\bfeaturing\b)\s*',
    re.IGNORECASE,
)
# A featured-artist credit anywhere in a title — "(feat. X)", "[with X]",
# or a bare trailing "ft. X". Spotify and YouTube uploads format these
# differently, so titles are compared with it stripped from both sides.
_YOUTUBE_TITLE_FEATURING_RE = re.compile(
    r'\s*(?:[\(\[]\s*(?:feat\.?|ft\.?|featuring|with)\s+[^\)\]]*[\)\]]'
    r'|\b(?:feat\.?|ft\.?|featuring)\s+.*$)',
    re.IGNORECASE,
)


def _youtube_core_title(title: Any) -> str:
    """``title`` without featured-artist credits, for cross-site matching."""

    value = str(title or '').replace('’', "'")
    value = _YOUTUBE_TITLE_FEATURING_RE.sub('', value)
    return re.sub(r'\s+', ' ', value).strip()


def _youtube_search(query: str, limit: int) -> list[dict[str, Any]]:
    """Flat standard-YouTube search results (``ytsearch``) via yt-dlp."""

    opts: dict[str, Any] = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'extract_flat': 'in_playlist',
    }
    if os.getenv('DOWNTIFY_FORCE_IPV4', '').strip() in {'1', 'true', 'yes'}:
        opts['source_address'] = '0.0.0.0'
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f'ytsearch{limit}:{query}', download=False)
    entries = (info or {}).get('entries') or []
    return [e for e in entries if isinstance(e, dict)]


def youtube_search(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Standard-YouTube search results as yt-dlp lists them (``id``,
    ``title``, ``channel``, ``duration``...) - for picking a version by
    hand (see :mod:`downtify.upgrade.audio_replace`)."""

    return _youtube_search(query, limit)


_SOUNDCLOUD_HOSTS = frozenset({
    'soundcloud.com',
    'www.soundcloud.com',
    'm.soundcloud.com',
})
#: First path segments of soundcloud.com pages that aren't a user.
_SOUNDCLOUD_PAGES = frozenset({
    'charts',
    'discover',
    'feed',
    'messages',
    'mobile',
    'notifications',
    'pages',
    'people',
    'search',
    'settings',
    'stations',
    'stream',
    'tags',
    'terms-of-use',
    'upload',
    'you',
})
#: Second path segments that are a tab of the user's page, not a track
#: (yt-dlp's SoundCloud extractor refuses the same ones).
_SOUNDCLOUD_USER_TABS = frozenset({
    'albums',
    'comments',
    'followers',
    'following',
    'likes',
    'popular-tracks',
    'reposts',
    'sets',
    'spotlight',
    'tracks',
})
_SOUNDCLOUD_SLUG = re.compile(r'[\w-]+')


def parse_soundcloud_url(url: str) -> Optional[tuple[str, str]]:
    """``('track', canonical URL)`` for a SoundCloud track link, else
    ``None``.

    Takes ``soundcloud.com/<user>/<track>`` (``www.``/``m.``, with or
    without the scheme) and a private track's ``/<user>/<track>/s-<token>``.
    Sets (albums and playlists), a user's own tabs and short
    ``on.soundcloud.com`` links aren't tracks here. The canonical URL
    drops the query string (the ``?si=`` share tags).
    """

    text = str(url or '').strip()
    if text and '://' not in text:
        text = f'https://{text}'
    try:
        parsed = urlparse(text)
        host = (parsed.hostname or '').lower()
    except ValueError:
        return None
    if (
        parsed.scheme not in {'http', 'https'}
        or parsed.username
        or parsed.password
        or host not in _SOUNDCLOUD_HOSTS
    ):
        return None
    parts = [unquote(part) for part in parsed.path.split('/') if part]
    private = len(parts) == 3 and parts[2].startswith('s-')
    if len(parts) != 2 and not private:
        return None
    if (
        parts[0].lower() in _SOUNDCLOUD_PAGES
        or parts[1].lower() in _SOUNDCLOUD_USER_TABS
        or not all(_SOUNDCLOUD_SLUG.fullmatch(part) for part in parts)
    ):
        return None
    return 'track', 'https://soundcloud.com/' + '/'.join(parts)


def soundcloud_track_url(song: dict[str, Any]) -> Optional[str]:
    """The SoundCloud track *song* is known to be, else ``None``: the
    ``soundcloud_url`` a retry pasted, or the link a SoundCloud song was
    resolved from."""

    candidates = [song.get('soundcloud_url')]
    if song.get('source') == 'soundcloud':
        candidates.append(song.get('url'))
    for raw in candidates:
        parsed = parse_soundcloud_url(str(raw or ''))
        if parsed is not None:
            return parsed[1]
    return None


def _soundcloud_ydl_opts(**extra: Any) -> dict[str, Any]:
    """yt-dlp options for a SoundCloud lookup (never a download)."""

    opts: dict[str, Any] = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noplaylist': True,
        **extra,
    }
    if os.getenv('DOWNTIFY_FORCE_IPV4', '').strip() in {'1', 'true', 'yes'}:
        opts['source_address'] = '0.0.0.0'
    return opts


def _soundcloud_artist(info: dict[str, Any]) -> str:
    """The credited artist (the publisher metadata) before the uploader:
    a label's upload names the artist there."""

    for artist in info.get('artists') or []:
        if str(artist or '').strip():
            return str(artist).strip()
    return str(
        info.get('artist') or info.get('uploader') or info.get('creator') or ''
    ).strip()


def _soundcloud_cover(info: dict[str, Any]) -> str:
    """The 500 px artwork when SoundCloud has it (``original`` can be a
    multi-megabyte PNG), else yt-dlp's pick."""

    thumbnails = [
        thumb
        for thumb in info.get('thumbnails') or []
        if isinstance(thumb, dict) and thumb.get('url')
    ]
    for thumb in thumbnails:
        if thumb.get('id') == 't500x500':
            return str(thumb['url'])
    if info.get('thumbnail'):
        return str(info['thumbnail'])
    return str(thumbnails[-1]['url']) if thumbnails else ''


def _soundcloud_release(info: dict[str, Any]) -> tuple[str, str]:
    """``(year, release_date)`` from the release date, else the upload."""

    for key in ('release_timestamp', 'timestamp'):
        try:
            stamp = float(info.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if stamp > 0:
            date = datetime.fromtimestamp(stamp, tz=timezone.utc).date()
            return str(date.year), date.isoformat()
    return '', ''


def soundcloud_track_from_url(url: str) -> dict[str, Any]:
    """Resolve a SoundCloud track link into Downtify's song shape.

    SoundCloud has no albums: a track that names none is its own album,
    like a single.
    """

    parsed = parse_soundcloud_url(url)
    if parsed is None:
        raise ValueError('Not a SoundCloud track URL')
    with yt_dlp.YoutubeDL(_soundcloud_ydl_opts()) as ydl:
        # process=False: the metadata, without picking a format to fetch.
        info = ydl.extract_info(parsed[1], download=False, process=False)
    if not isinstance(info, dict) or not str(info.get('title') or '').strip():
        raise ValueError('SoundCloud track metadata is unavailable')
    title = str(info['title']).strip()
    artist = _soundcloud_artist(info)
    track_url = parse_soundcloud_url(str(info.get('webpage_url') or ''))
    track_url = track_url[1] if track_url else parsed[1]
    year, release_date = _soundcloud_release(info)
    genres = [str(g).strip() for g in info.get('genres') or [] if g]
    try:
        duration = int(float(info.get('duration') or 0))
    except (TypeError, ValueError):
        duration = 0
    return {
        'song_id': f'soundcloud:{info.get("id") or track_url}',
        'name': title,
        'artists': [artist] if artist else [],
        'artist': artist,
        'album_name': str(info.get('album') or '').strip() or title,
        'album_artist': artist,
        'cover_url': _soundcloud_cover(info),
        'duration': duration,
        'year': year,
        'release_date': release_date,
        'genre': genres[0] if genres else '',
        'url': track_url,
        'soundcloud_url': track_url,
        'source': 'soundcloud',
    }


def _soundcloud_normalize(value: str) -> str:
    return ''.join(char for char in value.casefold() if char.isalnum())


#: Words that mark a SoundCloud upload as another take of a song (on top
#: of the YouTube ones): remixes and bootlegs are most of what a search
#: there turns up.
_SOUNDCLOUD_VARIANT_WORDS = (
    'bootleg',
    'live',
    'mashup',
    'preview',
    'remix',
    'snippet',
)


def _soundcloud_is_variant(title: str, result_title: str) -> bool:
    """Whether *result_title* is a variant (remix, live, cover…) that
    *title* doesn't ask for."""

    wanted = title.casefold()
    found = result_title.casefold()
    if any(kw in found and kw not in wanted for kw in _NEGATIVE_KEYWORDS):
        return True
    return any(
        re.search(rf'\b{word}\b', found)
        and not re.search(rf'\b{word}\b', wanted)
        for word in _SOUNDCLOUD_VARIANT_WORDS
    )


#: Minimum title similarity (``SequenceMatcher`` ratio, 0-1) for a
#: SoundCloud search result to stand in for a song.
_SOUNDCLOUD_MIN_TITLE_SCORE = 0.72


def _soundcloud_candidate_score(
    title: str, artist: str, duration: float, entry: dict[str, Any]
) -> Optional[tuple[float, str]]:
    """``(title similarity, track URL)`` of a flat SoundCloud search
    result that can stand in for the song, else ``None``.

    The artist must appear in the uploader or the title, the length must
    be within 30 s (or 20 %), and a result that isn't the original
    (live, remix, cover…) only stands in for a song that says the same.
    """

    result_title = str(entry.get('title') or '')
    result_artist = _soundcloud_artist(entry)
    normalized_title = _soundcloud_normalize(title)
    normalized_result_title = _soundcloud_normalize(result_title)
    normalized_artist = _soundcloud_normalize(artist)
    if (
        not normalized_title
        or not normalized_result_title
        or not normalized_artist
    ):
        return None
    if _soundcloud_is_variant(title, result_title):
        return None
    title_score = SequenceMatcher(
        None, normalized_title, normalized_result_title
    ).ratio()
    artist_match = normalized_artist in _soundcloud_normalize(
        f'{result_artist} {result_title}'
    )
    if artist_match and normalized_title in normalized_result_title:
        # "Artist - Track" uploads: the title holds the artist too.
        title_score = max(title_score, 0.9)
    try:
        result_duration = float(entry.get('duration') or 0)
    except (TypeError, ValueError):
        result_duration = 0
    duration_match = (
        not duration
        or not result_duration
        or abs(duration - result_duration) <= max(30, duration * 0.2)
    )
    track = parse_soundcloud_url(
        str(entry.get('webpage_url') or entry.get('url') or '')
    )
    if (
        title_score < _SOUNDCLOUD_MIN_TITLE_SCORE
        or not artist_match
        or not duration_match
        or track is None
    ):
        return None
    return title_score, track[1]


def find_match_soundcloud(song: dict[str, Any]) -> Optional[str]:
    """The SoundCloud track URL that best stands in for *song*, or
    ``None`` when no search result is close enough."""

    title = str(song.get('name') or '').strip()
    artists = song.get('artists') or []
    artist = str(artists[0] if artists else song.get('artist') or '').strip()
    if not title or not artist:
        return None
    try:
        with yt_dlp.YoutubeDL(
            _soundcloud_ydl_opts(extract_flat='in_playlist')
        ) as ydl:
            info = ydl.extract_info(
                f'scsearch10:{artist} {title}', download=False
            )
    except Exception:
        logger.opt(exception=True).warning(
            'SoundCloud search failed for {!r}', title
        )
        return None
    try:
        duration = float(song.get('duration') or 0)
    except (TypeError, ValueError):
        duration = 0
    candidates: list[tuple[float, str]] = []
    for entry in (info or {}).get('entries') or []:
        if isinstance(entry, dict):
            score = _soundcloud_candidate_score(title, artist, duration, entry)
            if score is not None and not excluded_source(score[1]):
                candidates.append(score)
    if not candidates:
        return None
    # The first of equal scores: SoundCloud ranks the original higher.
    return max(candidates, key=lambda candidate: candidate[0])[1]


def _youtube_entry_to_result(
    entry: dict[str, Any],
) -> Optional[dict[str, Any]]:
    """A yt-dlp search entry in the shape :func:`_pick_best` scores.

    Uploads rarely credit the artist in channel metadata the way YouTube
    Music does, so the artists come from an "Artist - Title" video title
    (split on "&", "feat." etc., keeping the unsplit credit too so names
    like "Florence and the Machine" still match) plus the channel name.
    """

    video_id = entry.get('id')
    if not isinstance(video_id, str) or not video_id:
        return None
    if entry.get('live_status') in {'is_live', 'is_upcoming', 'post_live'}:
        return None
    raw_title = str(entry.get('title') or '')
    title, credited = _split_upload_title(raw_title, [])
    # The artist isn't always the first segment: fan/OST uploads read
    # "Game OST - Title - Artist", so every segment is a possible credit.
    segments = _TITLE_NOISE_RE.sub('', raw_title).split(' - ')
    if len(segments) > 1:
        credited = [*credited, *(s.strip() for s in segments if s.strip())]
    artists: list[str] = []
    for credit in credited:
        artists.extend([
            credit,
            *(p for p in _ARTIST_CREDIT_SPLIT_RE.split(credit) if p),
        ])
    channel = _YOUTUBE_CHANNEL_SUFFIX_RE.sub(
        '', str(entry.get('channel') or entry.get('uploader') or '')
    ).strip()
    if channel:
        artists.append(channel)
    unique: list[str] = []
    for artist in artists:
        if artist.lower() not in {u.lower() for u in unique}:
            unique.append(artist)
    try:
        duration = int(entry.get('duration') or 0)
    except (TypeError, ValueError):
        duration = 0
    return {
        'videoId': video_id,
        'title': _youtube_core_title(title),
        'artists': [{'name': a} for a in unique],
        'duration_seconds': duration,
        'resultType': 'video',
    }


def _find_match_via_youtube(
    song: dict[str, Any],
) -> tuple[Optional[str], Optional[int]]:
    """Best standard-YouTube ``(videoId, duration_diff)`` for ``song``.

    Held to the same gates as YouTube Music hits (title resemblance,
    artist overlap, no karaoke/cover/sped-up variants — checked against
    the raw title, before "(Official Audio)"-style noise is stripped) plus
    a hard :data:`_YOUTUBE_MAX_DURATION_DIFF` length cap. ``(None, None)``
    when nothing qualifies or the search fails.
    """

    artists = song.get('artists') or []
    title = song.get('name', '')
    query = f'{" ".join(artists)} {title}'.strip()
    if not query:
        return None, None
    try:
        entries = _youtube_search(query, _YOUTUBE_SEARCH_LIMIT)
    except Exception:
        logger.exception('YouTube fallback search failed')
        return None, None

    target_title_l = title.lower()
    candidates = []
    for entry in entries:
        raw_title_l = str(entry.get('title') or '').lower()
        if any(
            kw in raw_title_l and kw not in target_title_l
            for kw in _NEGATIVE_KEYWORDS
        ):
            continue
        result = _youtube_entry_to_result(entry)
        if result is None:
            continue
        diff = _duration_diff(song, result)
        if diff is not None and diff > _YOUTUBE_MAX_DURATION_DIFF:
            continue
        candidates.append(result)

    best = _pick_best(
        candidates,
        song.get('duration') or 0,
        _youtube_core_title(title),
        artists,
    )
    if best is None:
        logger.info(
            'YouTube fallback: no acceptable result for query={!r} '
            '({} results)',
            query[:160],
            len(entries),
        )
        return None, None
    return best['videoId'], _duration_diff(song, best)


def find_match_youtube_only(song: dict[str, Any]) -> Optional[str]:
    """Standard-YouTube-only match, for the ``youtube`` audio provider.

    Same gates as :func:`_find_match_via_youtube`; used when the provider
    order puts plain YouTube on its own instead of as YouTube Music's
    fallback (which :func:`find_match` already covers).
    """

    video_id, _diff = _find_match_via_youtube(song)
    return video_id


def find_match_for_video(
    song: dict[str, Any], video_id: str
) -> Optional[dict[str, Any]]:
    """Find the ytmusicapi search result that matches a known videoId.

    Used when the caller already has a target video and wants to enrich
    metadata without risking switching to a different track.
    """

    artists = ' '.join(song.get('artists') or [])
    title = song.get('name', '')
    query = f'{artists} {title}'.strip()
    if not query:
        return None
    try:
        results = _ytm().search(query, filter='songs', limit=10)
    except Exception:
        logger.opt(exception=True).debug('match-by-video search failed')
        return None
    _log_ytm_response(
        f'find_match_for_video vid={video_id} q={query[:80]!r}', results
    )
    for result in results:
        if result.get('videoId') == video_id:
            logger.info(
                'YouTube Music find_match_for_video hit video={} title={!r}',
                video_id,
                result.get('title'),
            )
            _log_ytm_response(f'YT match row video={video_id}', result)
            return result
    logger.info(
        'YouTube Music find_match_for_video: no hit for {} in {} results',
        video_id,
        len(results),
    )
    return None


def _norm_compact_title(value: Any) -> str:
    """Lowercase collapsed title for forgiving comparisons."""

    return re.sub(r'\s+', ' ', str(value or '').casefold()).strip()


# Qualifiers that mark a genuinely different recording — a different
# performance or edit, not just a different pressing of the same audio.
# When one name is a prefix of the other (e.g. "Amber Field" vs "Local
# Valley (Deluxe)"), the extra text is tolerated *unless* it contains one
# of these — a plain "Fernglow" must never match "Fernglow (DJ Koze Remix)".
# Extend this list as new special cases turn up.
_VERSION_QUALIFIER_WORDS = (
    'live',
    'remix',
    'cover',
    'karaoke',
    'acoustic',
    'unplugged',
    'demo',
    'instrumental',
    'tribute',
    'ao vivo',
    'en vivo',
    'acústico',
    'acustico',
    # A song sung in another language is a different recording: a
    # "(Spanish Version)" must never stand in for the original.
    'spanish',
    'español',
    'espanol',
    'english',
    'inglés',
    'ingles',
    'portuguese',
    'português',
    'portugues',
    'french',
    'français',
    'francais',
    'italian',
    'italiano',
    'german',
    'japanese',
    'korean',
    'chinese',
)
_VERSION_QUALIFIER_RE = re.compile(
    r'\b(' + '|'.join(_VERSION_QUALIFIER_WORDS) + r')\b'
)
# Spotify writes a version as a dash suffix ("Tubarões - Ao Vivo",
# "Song - Remastered 2011") where YouTube Music uses parentheses
# ("Tubarões (Ao Vivo)"); only the last " - " segment is rewritten.
_DASH_VERSION_SUFFIX_RE = re.compile(r'^(.*\S)\s+-\s+([^()\[\]]+?)$')


def _names_match(target: Any, candidate: Any) -> bool:
    """True when two free-text names (title or album) refer to the same release.

    An exact normalized match always counts. Otherwise one name may be a
    prefix of the other, tolerating cosmetic edition tags a reissue adds
    without changing the underlying content (``"(Deluxe)"``,
    ``"(Remastered 2023)"``, ``"(Anniversary Edition)"``). The extra
    text is rejected, however, if it names a genuinely different
    recording — see :data:`_VERSION_QUALIFIER_WORDS`. A common prefix
    shorter than 4 characters is never accepted, so short unrelated
    names don't collide (``"U"`` must not match ``"Unplugged"``).
    Both names are compared with a trailing " - Suffix" rewritten as
    " (Suffix)" — see :data:`_DASH_VERSION_SUFFIX_RE`.
    """

    t = _norm_compact_title(target)
    c = _norm_compact_title(candidate)
    if _normalized_names_match(
        _DASH_VERSION_SUFFIX_RE.sub(r'\1 (\2)', t),
        _DASH_VERSION_SUFFIX_RE.sub(r'\1 (\2)', c),
    ):
        return True
    # The rewrite only touches the last " - " segment, so a name that itself
    # contains " - " can be rewritten on one side but not on the other (a
    # "(feat. …)" suffix blocks it); compare the plain forms as well. Only a
    # bracketed tag may follow the shared name there: text that continues
    # its last segment ("- Live" vs "- Live at Wembley") names another take.
    shorter, longer = sorted((t, c), key=len)
    tail = longer[len(shorter) :].lstrip()
    return tail.startswith(('(', '[')) and _normalized_names_match(t, c)


def _normalized_names_match(t: str, c: str) -> bool:
    if not t or not c:
        return False
    if t == c:
        return True
    shorter, longer = sorted((t, c), key=len)
    if len(shorter) < 4 or not longer.startswith(shorter):
        return False
    tail = longer[len(shorter) :]
    return not _VERSION_QUALIFIER_RE.search(tail)


def _albums_match(target: Any, candidate: Any) -> bool:
    """True when two album names refer to the same release. See :func:`_names_match`."""

    return _names_match(target, candidate)


# A guest credit written into a title: "(feat. X)" or "[ft. X]" anywhere in
# it, or a bare "feat. X" running to the next bracket or the end. Outside
# brackets only the dotted abbreviation counts, so "Six Ft Under" keeps
# its words.
_TITLE_FEATURING_CREDIT_RE = re.compile(
    r'[(\[]\s*(?:feat\.?|ft\.?|featuring)\s[^)\]]*[)\]]'
    r'|(?<=\s)(?:feat|ft)\.\s[^()\[\]]*',
    re.IGNORECASE,
)


def _without_featuring_credits(title: Any) -> str:
    return _norm_compact_title(
        _TITLE_FEATURING_CREDIT_RE.sub(' ', str(title or ''))
    )


def _titles_match(target: Any, candidate: Any) -> bool:
    """True when two song titles refer to the same recording. See :func:`_names_match`.

    A title may also match one " - "-separated segment of the other:
    uploads bundle extra text that way — "くちづけDiamond - Kuchizuke
    Diamond" (native script and romanization), "Smash Hit OST - Smash Hit
    Theme Full Version - Douglas Holmquist" (game, title, artist). The
    segment must start with the whole title (so "Smash Hit" never matches
    "Smash Hit Theme"), and the remaining segments must not name a
    different recording ("Yellow - Live" is still not "Yellow").

    Titles that differ as written are compared once more without their
    guest credits. Who is featured is not part of what the recording is
    called, and the catalogs write it differently: before or after a
    version tag ("(feat. X) (Metal Cover)" / "(Metal Cover) (feat. X)"),
    in brackets or not, not always naming the same guests.
    """

    if _written_titles_match(target, candidate):
        return True
    target, candidate = (
        _without_featuring_credits(target),
        _without_featuring_credits(candidate),
    )
    if _written_titles_match(target, candidate):
        return True
    # A remaster tag is worded differently by each catalog ("(2019
    # Remaster)", "(Remastered 2019)", "- 2019 Remastered Version"):
    # compared once more without it on either side. Only an exact match
    # counts there, so no new prefix match ("Homeward") comes with it.
    bare = _norm_compact_title(_without_remaster_tag(target))
    return bool(bare) and bare == _norm_compact_title(
        _without_remaster_tag(candidate)
    )


# The whole of a version tag that only says the audio was remastered,
# with an optional year and "version"/"edition": "2019 Remaster",
# "Remastered 2009", "Digitally Remastered", "2011 Remastered Version".
# A tag naming anything else as well ("Live, 2019 Remaster") is kept.
_REMASTER_WORDING = (
    r'(?:\d{4}\s+)?(?:digital(?:ly)?\s+)?remaster(?:ed)?'
    r'(?:\s+(?:version|edition))?(?:\s+\d{4})?(?:\s+(?:version|edition))?'
)
_REMASTER_TAG_RE = re.compile(
    rf'\s*[(\[]\s*{_REMASTER_WORDING}\s*[)\]]'
    rf'|\s+-\s+{_REMASTER_WORDING}\s*$',
    re.IGNORECASE,
)


def _without_remaster_tag(title: Any) -> str:
    """*title* without a tag saying only that it was remastered (see
    :data:`_REMASTER_WORDING`)."""

    return _REMASTER_TAG_RE.sub('', str(title or '')).strip()


def _written_titles_match(target: Any, candidate: Any) -> bool:
    if _names_match(target, candidate):
        return True
    for whole, segmented in ((target, candidate), (candidate, target)):
        whole_norm = _DASH_VERSION_SUFFIX_RE.sub(
            r'\1 (\2)', _norm_compact_title(whole)
        )
        segments = _norm_compact_title(segmented).split(' - ')
        if not whole_norm or len(segments) < 2:
            continue
        for i, segment in enumerate(segments):
            rest = ' '.join(segments[:i] + segments[i + 1 :])
            if (
                segment.startswith(whole_norm)
                and _names_match(whole_norm, segment)
                and not _VERSION_QUALIFIER_RE.search(rest)
            ):
                return True
    return False


def _album_title_hints(
    match: dict[str, Any], song: Optional[dict[str, Any]]
) -> list[str]:
    hints: list[str] = []
    album = match.get('album')
    if isinstance(album, dict):
        n = str(album.get('name') or '').strip()
        if n:
            hints.append(n)
    if song:
        n = str(song.get('album_name') or '').strip()
        if n and n not in hints:
            hints.append(n)
    # de-dupe while keeping order
    seen: set[str] = set()
    out: list[str] = []
    for h in hints:
        k = h.casefold()
        if k not in seen:
            seen.add(k)
            out.append(h)
    return out


def _primary_artist_for_search(
    match: dict[str, Any], song: Optional[dict[str, Any]]
) -> str:
    if song:
        artists = song.get('artists') or []
        if isinstance(artists, list) and artists:
            a0 = artists[0]
            if isinstance(a0, str) and a0.strip():
                return a0.strip()
    for a in match.get('artists') or []:
        if isinstance(a, dict):
            nm = str(a.get('name') or '').strip()
            if nm:
                return nm
    return ''


def _album_browse_id_from_search(
    match: dict[str, Any],
    song: Optional[dict[str, Any]],
) -> str:
    titles = _album_title_hints(match, song)
    if not titles:
        return ''
    primary = _primary_artist_for_search(match, song)
    cache_key = f'{primary.casefold()}|{_norm_compact_title(titles[0])}'
    with _lock:
        cached = _album_browse_search_cache.get(cache_key)
    if cached:
        return cached
    q_chunks = []
    if primary:
        q_chunks.append(primary)
    q_chunks.extend(titles)
    query = ' '.join(q_chunks).strip()
    try:
        results = _ytm().search(query, filter='albums', limit=20)
    except Exception:
        logger.opt(exception=True).debug(
            'YouTube Music album search failed',
        )
        return ''
    result_titles = [
        str(r.get('title') or '')[:60]
        for r in results[:10]
        if isinstance(r, dict)
    ]
    logger.info(
        'YouTube Music album search title_match q={!r} hits={} sample_titles={}',
        query[:120],
        len(results),
        result_titles,
    )
    _log_ytm_response(f'albums search titles={result_titles!r}', results)
    # Match against the *original* title hints we were looking for — not
    # the search results' own titles (that used to shadow `titles` here,
    # making this check a no-op that always accepted the first result
    # regardless of whether it was actually the right album).
    want = {_norm_compact_title(t) for t in titles if t.strip()}
    for r in results:
        if not isinstance(r, dict):
            continue
        browse = r.get('browseId')
        if not isinstance(browse, str) or not browse.strip():
            continue
        rt = _norm_compact_title(r.get('title'))
        if rt and rt in want:
            bid = browse.strip()
            with _lock:
                _album_browse_search_cache[cache_key] = bid
            return bid
    return ''


def _album_browse_id(
    match: dict[str, Any],
    song: Optional[dict[str, Any]],
) -> str:
    album = match.get('album')
    if isinstance(album, dict):
        for key in ('id', 'browseId'):
            raw = album.get(key)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
    return _album_browse_id_from_search(match, song)


def _row_video_id(row: dict[str, Any]) -> Optional[str]:
    vid = row.get('videoId')
    if isinstance(vid, str) and len(vid.strip()) >= 11:
        return vid.strip()
    return None


def _pick_album_track_row(
    tracks: list[dict[str, Any]],
    video_id: str,
    match: dict[str, Any],
    song: Optional[dict[str, Any]],
) -> tuple[Optional[int], Optional[dict[str, Any]]]:
    """Return ``(list_position 1-based, row)`` for the downloaded video."""

    for position, row in enumerate(tracks, start=1):
        if isinstance(row, dict) and _row_video_id(row) == video_id:
            return position, row
    name_norms: set[str] = {
        _norm_compact_title(match.get('title')),
        _norm_compact_title((song or {}).get('name') if song else ''),
    }
    name_norms.discard('')
    if not name_norms:
        return None, None
    hits = [
        (position, row)
        for position, row in enumerate(tracks, start=1)
        if isinstance(row, dict)
        and _norm_compact_title(row.get('title')) in name_norms
    ]
    if len(hits) == 1:
        return hits[0][0], hits[0][1]
    return None, None


def _normalize_ytm_track_slot(
    *,
    declared: Any,
    position_in_album_list: int,
) -> Optional[int]:
    """Return a 1-based track index for tagging.

    ytmusicapi copies ``trackNumber`` from YouTube's payload (sometimes
    1-based). When it is absent or ``<= 0``, use ordinal position in the
    album's track listing instead.
    """
    if position_in_album_list <= 0:
        return None
    try:
        n = int(declared)
    except (TypeError, ValueError):
        return position_in_album_list
    if n <= 0:
        return position_in_album_list
    return n


def _cached_album_tracks_and_count(
    browse_id: str,
) -> tuple[list[dict[str, Any]], Optional[int]]:
    with _lock:
        hit = _album_track_cache.get(browse_id)
    if hit is not None:
        return hit
    try:
        data = _ytm().get_album(browse_id) or {}
    except Exception:
        logger.opt(exception=True).debug(
            'YouTube Music get_album failed for {}', browse_id
        )
        empty: tuple[list[dict[str, Any]], Optional[int]] = ([], None)
        return empty

    tracks = [t for t in (data.get('tracks') or []) if isinstance(t, dict)]
    logger.info(
        'YouTube Music get_album browseId={!r} title={!r} year={!r} '
        'trackCount={} parsed_tracks_len={}',
        browse_id,
        data.get('title'),
        data.get('year'),
        data.get('trackCount'),
        len(tracks),
    )
    _log_ytm_response(f'get_album {browse_id}', data)
    total_ct: Optional[int] = None
    raw_tc = data.get('trackCount')
    try:
        if raw_tc is not None:
            iv = int(raw_tc)
            if iv > 0:
                total_ct = iv
    except (TypeError, ValueError):
        total_ct = None
    if not total_ct and tracks:
        total_ct = len(tracks)
    artists = _credited_artist_names(data.get('artists'))
    tup = (tracks, total_ct)
    with _lock:
        _album_track_cache[browse_id] = tup
        if not artists:
            # get_album's own response doesn't always carry an `artists`
            # field — fall back to what the earlier albums-filter search
            # for this same browse id already told us (search_albums /
            # _album_summary), rather than losing it.
            artists = list(_album_search_artist_cache.get(browse_id) or [])
        _album_meta_cache[browse_id] = {
            'title': data.get('title') or '',
            'year': str(data.get('year') or '').strip(),
            'thumbnails': data.get('thumbnails') or [],
            # 'Album' / 'Single' / 'EP' — YouTube Music's own release
            # classification.
            'type': data.get('type') or '',
            'artists': artists,
        }
    return tup


def _cached_album_meta(browse_id: str) -> dict[str, Any]:
    """Album-level metadata for ``browse_id``, if already resolved and cached.

    Only ever a cache read — populated as a side effect of
    :func:`_cached_album_tracks_and_count`, never triggers its own
    ``get_album`` call.
    """

    with _lock:
        return dict(_album_meta_cache.get(browse_id) or {})


def _cached_album_title(browse_id: str) -> str:
    return _cached_album_meta(browse_id).get('title', '')


def _cached_album_release_type(browse_id: str) -> str:
    return _cached_album_meta(browse_id).get('type', '')


def _cached_album_year(browse_id: str) -> str:
    return _cached_album_meta(browse_id).get('year', '')


# Separators YouTube Music uses when it collapses a featuring artist into
# a single combined-name entry instead of a separate artist dict.
# "and"/","/"with"/"x" are deliberately excluded even though YouTube
# Music uses them too, because they routinely appear inside real band
# names (e.g. a duo named "Harbor and the Wren") and could get mis-split
# if the album's own metadata is ever internally inconsistent about the
# artist name used as the anchor below. "&" carries the same risk but is
# kept anyway since it's the single most common combined-name pattern in
# practice, and the anchor check already guards against the common case.
_FEATURING_ARTIST_SEPARATORS = (
    ' feat. ',
    ' feat ',
    ' featuring ',
    ' ft. ',
    ' ft ',
    ' & ',
)


def _split_combined_featuring_artist(
    artists: list[str], album_artists: list[str]
) -> list[str]:
    """Split a "Primary feat. Featured" combined name YouTube Music
    sometimes returns as a single artist entry (no separate channel id)
    for featuring tracks — instead of the usual one-dict-per-artist list.

    Only splits when the combined name is prefixed by an artist already
    known to be on the album, so genuine band names aren't mistakenly
    split apart.
    """
    if len(artists) != 1:
        return artists
    name = artists[0]
    name_lower = name.lower()
    for album_artist in album_artists:
        for sep in _FEATURING_ARTIST_SEPARATORS:
            prefix = f'{album_artist}{sep}'
            if name_lower.startswith(prefix.lower()):
                featured = name[len(prefix) :].strip()
                if featured:
                    return [album_artist, featured]
    return artists


# Matches a trailing "(feat. X)" / "(ft. X)" / "(featuring X)" — with
# either parenthesis or square-bracket style — at the end of a title.
_TITLE_FEATURING_RE = re.compile(
    r'[\(\[]\s*(?:feat\.?|ft\.?|featuring)\s+(.+?)\s*[\)\]]\s*$',
    re.IGNORECASE,
)


def _extract_title_featuring_artist(
    title: str, artists: list[str]
) -> list[str]:
    """Add a featured artist named in the title's "(feat. X)" suffix to
    ``artists``, for the case where YouTube Music's own artists list
    doesn't credit them at all — e.g. a track titled "Better Way To Live
    (feat. Grian Chatten)" whose ``artists`` is just ``[{"name":
    "KNEECAP"}]``, with no entry whatsoever for the featured artist.
    """
    match = _TITLE_FEATURING_RE.search(title or '')
    if not match:
        return artists
    featured = match.group(1).strip()
    if not featured:
        return artists
    existing = {a.lower() for a in artists}
    if featured.lower() in existing:
        return artists
    return [*artists, featured]


# YouTube Music's own classification of a track's upload (see
# `get_album`/search results' `videoType` field): "ATV" is a studio
# recording uploaded by the artist with static cover art — the actual
# album/single release. "OMV" is a genuine music video, which often uses
# a different edit of the song (extended or spoken intro, alternate
# mix) than the album version, even though it's nominally "the same
# track". ytmusicapi doesn't expose both alternatives on one track
# entry, so swapping requires a follow-up search.
_MUSIC_VIDEO_TYPE_OFFICIAL_AUDIO = 'MUSIC_VIDEO_TYPE_ATV'
_MUSIC_VIDEO_TYPE_MUSIC_VIDEO = 'MUSIC_VIDEO_TYPE_OMV'


def _prefer_official_audio_track(
    video_id: str,
    duration: int,
    title: str,
    artists: list[str],
    video_type: str,
) -> tuple[str, int]:
    """Swap a music-video (OMV) track for its official-audio (ATV)
    counterpart when one can be found, since the video edit sometimes
    differs from the actual album recording. Returns the original
    ``(video_id, duration)`` unchanged when the track isn't an OMV, or
    when no matching ATV alternative turns up.
    """
    if video_type != _MUSIC_VIDEO_TYPE_MUSIC_VIDEO:
        return video_id, duration
    key = (video_id, _norm_compact_title(title))
    with _lock:
        cached = _omv_preference_cache.get(key)
    if cached is not None:
        return cached
    query = f'{" ".join(artists)} {title}'.strip()
    if not query:
        return video_id, duration
    try:
        results = _ytm().search(query, filter='songs', limit=10)
    except Exception:
        logger.opt(exception=True).debug(
            'Official-audio preference search failed for {!r}', title
        )
        return video_id, duration
    for result in results:
        if not isinstance(result, dict):
            continue
        if result.get('videoType') != _MUSIC_VIDEO_TYPE_OFFICIAL_AUDIO:
            continue
        if not _titles_match(title, result.get('title')):
            continue
        if not _artists_overlap(artists, result):
            continue
        candidate = result.get('videoId')
        if not (isinstance(candidate, str) and candidate.strip()):
            continue
        candidate_duration = result.get('duration_seconds') or _parse_duration(
            result.get('duration')
        )
        logger.info(
            'Preferring official-audio (ATV) videoId={} over music-video '
            '(OMV) videoId={} for title={!r}',
            candidate,
            video_id,
            title,
        )
        chosen = (candidate.strip(), (candidate_duration or duration))
        with _lock:
            _omv_preference_cache[key] = chosen
        return chosen
    with _lock:
        _omv_preference_cache[key] = (video_id, duration)
    return video_id, duration


def _own_track_video(
    shared_id: str, title: str, artists: list[str]
) -> Optional[tuple[str, int]]:
    """``(video_id, duration)`` of the YouTube Music song that is
    *title* by *artists*, preferring an official-audio upload; ``None``
    when the search finds none (or fails, which isn't remembered).

    *shared_id* is the video the release listed for this track and
    others: only a key for the cache, since the answer may well be it.
    """

    key = (shared_id, _norm_compact_title(title))
    with _lock:
        if key in _shared_video_cache:
            return _shared_video_cache[key]
    query = f'{" ".join(artists)} {title}'.strip()
    if not query:
        return None
    try:
        results = _ytm().search(query, filter='songs', limit=10)
    except Exception:
        logger.opt(exception=True).debug(
            'Own-recording search failed for {!r}', title
        )
        return None
    hits = [r for r in results or [] if isinstance(r, dict)]
    # The exact title first (title matching lets "Song" stand for "Song
    # (History Version)"), then official audio; YouTube Music's order
    # otherwise (the sort is stable).
    wanted = _norm_compact_title(title)
    hits.sort(
        key=lambda r: (
            _norm_compact_title(r.get('title')) != wanted,
            r.get('videoType') != _MUSIC_VIDEO_TYPE_OFFICIAL_AUDIO,
        )
    )
    found: Optional[tuple[str, int]] = None
    for result in hits:
        candidate = result.get('videoId')
        if not (isinstance(candidate, str) and candidate.strip()):
            continue
        if not _titles_match(title, result.get('title')):
            continue
        if not _artists_overlap(artists, result):
            continue
        length = result.get('duration_seconds') or _parse_duration(
            result.get('duration')
        )
        found = (candidate.strip(), int(length or 0))
        break
    with _lock:
        _shared_video_cache[key] = found
    return found


def _with_video(
    song: dict[str, Any], video_id: str, duration: int
) -> dict[str, Any]:
    return {
        **song,
        'song_id': video_id,
        'url': f'https://music.youtube.com/watch?v={video_id}',
        'duration': duration or song.get('duration') or 0,
    }


def _split_shared_videos(
    songs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Give every track of a release a recording of its own.

    YouTube Music's album listing sometimes points several tracks at one
    music video - "Ultramarines", "Tyranids" and "Death Korps of Krieg"
    all at the "Ultramarines" video, or a song and its "(No Choir)"
    version at the same upload - and downloading that would save one
    recording under every one of those titles, with lengths that pass
    validation since they were read off that very video (issue #662).

    Each such track is searched for by its own title and artists. A
    track the search finds a different song for gets it; one the search
    confirms the shared video for keeps it. The rest keep it only for
    the first of them: the others are downloaded by matching their name
    instead (``_match_by_metadata``), with no length, since the one
    listed was the shared video's. Tracks with the same title (a song
    listed twice) share a video legitimately; titles are compared
    exactly, since "(History Version)" or "(No Choir)" is another
    recording even where title matching would let it pass.
    """

    groups: dict[str, list[int]] = {}
    for index, song in enumerate(songs):
        groups.setdefault(str(song.get('song_id') or ''), []).append(index)
    out = list(songs)
    for shared_id, members in groups.items():
        if not shared_id or len(members) < 2:
            continue
        titles = {_norm_compact_title(out[i].get('name')) for i in members}
        if len(titles) < 2:
            continue
        owner: Optional[int] = None
        unresolved: list[int] = []
        for index in members:
            song = out[index]
            found = _own_track_video(
                shared_id,
                str(song.get('name') or ''),
                list(song.get('artists') or []),
            )
            if found is None or (found[0] == shared_id and owner is not None):
                unresolved.append(index)
            elif found[0] == shared_id:
                owner = index
            else:
                out[index] = _with_video(song, *found)
        if owner is None and unresolved:
            owner = unresolved.pop(0)
        for index in unresolved:
            # Both flags: the monitor hands this dict to the downloader
            # as is, a page sends it back as POST /api/download/url's
            # hints (see api._song_from_download_request).
            out[index] = {
                **out[index],
                '_match_by_metadata': True,
                'download_by_metadata': True,
                'duration': 0,
            }
        logger.info(
            'YouTube Music lists videoId={} for {} tracks of {!r}: '
            '{!r} keeps it, {} found their own, {} matched by name',
            shared_id,
            len(members),
            str(out[members[0]].get('album_name') or ''),
            str(out[owner].get('name') or '') if owner is not None else '',
            len(members) - len(unresolved) - (owner is not None),
            len(unresolved),
        )
    return out


def _album_track_song(
    track: dict[str, Any],
    video_id: str,
    position: int,
    total: int,
    meta: dict[str, Any],
) -> dict[str, Any]:
    """Build one album-track song dict, given the album's cached metadata."""

    artists = _credited_artist_names(track.get('artists'))
    artists = _split_combined_featuring_artist(
        artists, meta.get('artists') or []
    )
    artists = _extract_title_featuring_artist(track.get('title', ''), artists)
    title = track.get('title', '')
    duration = track.get('duration_seconds') or _parse_duration(
        track.get('duration')
    )
    video_id, duration = _prefer_official_audio_track(
        video_id, duration, title, artists, track.get('videoType', '')
    )
    year = meta.get('year', '')
    thumbs = meta.get('thumbnails') or []
    cover = _upgrade_thumbnail(thumbs[-1].get('url', '')) if thumbs else ''
    track_number = _normalize_ytm_track_slot(
        declared=track.get('trackNumber'), position_in_album_list=position
    )
    return {
        'song_id': video_id,
        'name': title,
        'artists': artists,
        'artist': ', '.join(artists),
        'album_name': meta.get('title', ''),
        'cover_url': cover,
        'duration': duration,
        'url': f'https://music.youtube.com/watch?v={video_id}',
        'explicit': bool(track.get('isExplicit')),
        'year': year,
        'release_date': year,
        'source': 'youtube',
        'track_number': track_number,
        'album_track_total': total,
        'release_type': meta.get('type', ''),
        # The album's own (first) artist, so every track in the album gets
        # the same "album artist" tag even when a track's own `artists`
        # differs (a feature, a remix credit, ...) - "Various Artists",
        # plus `compilation`, for a compilation. See `album_artist.py`.
        **album_artist_fields((meta.get('artists') or [''])[0]),
    }


def album_tracks_from_browse_id(
    browse_id_or_playlist_id: str,
) -> list[dict[str, Any]]:
    """Resolve a YouTube Music album into Spotify-shaped song dicts.

    Accepts either a ``MPREb_`` browse id or an ``OLAK5uy_`` audio
    playlist id (converted to a browse id first via
    ``get_album_browse_id``). Mirrors
    :func:`spotify.album_tracks_from_id`'s output shape so the same
    batch-download/M3U frontend code path works unchanged for a
    directly-pasted YouTube Music album URL. Returns ``[]`` if the
    album can't be resolved at all.
    """

    browse_id = browse_id_or_playlist_id
    if browse_id.startswith('OLAK5uy_'):
        try:
            resolved = _ytm().get_album_browse_id(browse_id)
        except Exception:
            logger.exception(
                'YouTube Music get_album_browse_id failed for {}', browse_id
            )
            resolved = None
        if not resolved:
            return []
        browse_id = resolved

    tracks, total_ct = _cached_album_tracks_and_count(browse_id)
    if not tracks:
        return []
    total = total_ct or len(tracks)
    meta = _cached_album_meta(browse_id)

    songs: list[dict[str, Any]] = []
    for position, track in enumerate(tracks, start=1):
        video_id = _row_video_id(track)
        if not video_id:
            continue
        songs.append(_album_track_song(track, video_id, position, total, meta))
    return _split_shared_videos(songs)


def _find_match_via_album(
    song: dict[str, Any],
) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    """Resolve a track by scanning its album's tracklist directly.

    YouTube Music's text search occasionally omits the correct video
    from an "artist + title" query's own results entirely — e.g.
    searching "Mica Ferreira Held Together" never surfaces "Held Together" itself,
    while surfacing an unrelated track by the same artist (confirmed by
    inspecting the raw search payload). When the source album is known,
    resolving it via the ``albums`` filter and scanning its full
    :func:`_cached_album_tracks_and_count` listing sidesteps that
    search-relevance quirk entirely, since the tracklist is keyed by
    album rather than by a fuzzy text query.
    """

    title = song.get('name', '')
    album_name = str(song.get('album_name') or '').strip()
    if not title or not album_name:
        return None, None

    browse_id = _album_browse_id_from_search({}, song)
    if not browse_id:
        return None, None

    tracks, _total = _cached_album_tracks_and_count(browse_id)
    for track in tracks:
        if not isinstance(track, dict):
            continue
        video_id = _row_video_id(track)
        if not video_id or excluded_source(video_id):
            continue
        if _titles_match(title, track.get('title')):
            logger.info(
                'YouTube Music find_match album-tracklist fallback hit '
                'browseId={!r} videoId={} title={!r}',
                browse_id,
                video_id,
                track.get('title'),
            )
            return video_id, track
    logger.info(
        'YouTube Music find_match album-tracklist fallback: no title '
        'match in browseId={!r} for title={!r}',
        browse_id,
        title,
    )
    return None, None


def youtube_music_track_index_for_match(
    match: Optional[dict[str, Any]],
    song: Optional[dict[str, Any]] = None,
) -> tuple[Optional[int], Optional[int]]:
    """Resolve ``(track_number, album_track_total)`` from YouTube Music.

    Uses ``album.id`` on the search hit when present; otherwise resolves the
    release via an ``albums`` search so ``get_album`` can run anyway.
    """

    if not isinstance(match, dict):
        logger.debug('YTM track_index: match is not a dict')
        return None, None
    video_id = match.get('videoId')
    if not isinstance(video_id, str) or not video_id.strip():
        logger.info(
            'YTM track_index: missing videoId on match title={!r}',
            match.get('title'),
        )
        return None, None
    vid = video_id.strip()
    browse_id = _album_browse_id(match, song)
    if not browse_id:
        logger.info(
            'YTM track_index: cannot resolve album browseId for '
            'video={!r} spotify_title={!r} match_album={!r} '
            'spotify_album_name={!r}',
            vid,
            match.get('title'),
            match.get('album'),
            (song or {}).get('album_name'),
        )
        return None, None
    tracks, total_ct = _cached_album_tracks_and_count(browse_id)
    if not tracks:
        logger.info(
            'YTM track_index: get_album returned zero tracks browseId={!r} '
            'declared_trackCount={}',
            browse_id,
            total_ct,
        )
        return None, total_ct

    fb_total = total_ct if (total_ct and total_ct > 0) else len(tracks)
    position, row = _pick_album_track_row(tracks, vid, match, song)
    if row is None or position is None:
        sample = [_row_video_id(t) or '?' for t in tracks[:6]]
        mtitle = _norm_compact_title(match.get('title'))
        title_matches = sum(
            1
            for t in tracks
            if isinstance(t, dict)
            and _norm_compact_title(t.get('title')) == mtitle
        )
        logger.info(
            'YTM track_index: video {!r} not matched in album {}; '
            'match_title={!r} candidate_videoIds(sample)={} '
            'same_title_row_count={}',
            vid,
            browse_id,
            match.get('title'),
            sample,
            title_matches,
        )
        return None, fb_total
    tn = _normalize_ytm_track_slot(
        declared=row.get('trackNumber'),
        position_in_album_list=position,
    )
    logger.debug(
        'YTM track_index OK video={} browseId={} tn={} total={}',
        vid,
        browse_id,
        tn,
        fb_total,
    )
    return tn, fb_total


def enrich_from_match(
    song: dict[str, Any], match: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """Fill metadata gaps from YT Music hit; resolve track index via get_album."""

    if not match:
        return song
    _log_ytm_response(
        f'enrich_from_match spotify_title={song.get("name")!r}',
        match,
    )
    enriched = dict(song)
    # The mark describes the audio that gets downloaded, which is this hit:
    # explicit if either source says so, never un-marked by the match.
    if match.get('isExplicit'):
        enriched['explicit'] = True
    if not enriched.get('album_name'):
        album = match.get('album') or {}
        if isinstance(album, dict) and album.get('name'):
            enriched['album_name'] = album['name']
    if not enriched.get('cover_url'):
        thumbs = match.get('thumbnails') or []
        if thumbs:
            enriched['cover_url'] = _upgrade_thumbnail(
                thumbs[-1].get('url', '')
            )
    if not enriched.get('year') and match.get('year'):
        enriched['year'] = str(match['year'])
    if not enriched.get('release_date'):
        y = str(enriched.get('year') or '').strip()
        if len(y) == 4 and y.isdigit():
            enriched['release_date'] = y
    if not enriched.get('artists'):
        yt_meta = _result_to_song(match)
        if yt_meta and yt_meta.get('artists'):
            enriched['artists'] = yt_meta['artists']
            enriched['artist'] = ', '.join(yt_meta['artists'])
    yt_n, yt_tot = youtube_music_track_index_for_match(match, enriched)
    if yt_n is not None:
        enriched.setdefault('track_number', yt_n)
    if yt_tot is not None:
        enriched.setdefault('album_track_total', yt_tot)
    _need_year = not str(enriched.get('year') or '').strip()
    if (
        not enriched.get('album_name')
        or not enriched.get('release_type')
        or _need_year
    ):
        # `youtube_music_track_index_for_match` already resolved (and
        # cached) the album's browseId while computing the track index
        # above — reuse it to backfill the album title, release type
        # and year too, since the search-derived `match` sometimes
        # lacks `album.name` and a `year` even when the video is
        # genuinely part of a catalogued release.
        browse_id = _album_browse_id(match, enriched)
        if browse_id:
            if not enriched.get('album_name'):
                album_title = _cached_album_title(browse_id)
                if album_title:
                    enriched['album_name'] = album_title
            if not enriched.get('release_type'):
                release_type = _cached_album_release_type(browse_id)
                if release_type:
                    enriched['release_type'] = release_type
            if _need_year:
                album_year = _cached_album_year(browse_id)
                if len(album_year) == 4 and album_year.isdigit():
                    enriched['year'] = album_year
                    if not str(enriched.get('release_date') or '').strip():
                        enriched['release_date'] = album_year
    # Deliberately no album artist from the match's album: YouTube Music
    # links one audio video to whichever of the releases sharing it it
    # likes (often a compilation that doesn't even list that video), so
    # it can't tell a track's own album artist - or that its album is a
    # compilation. Only an album download (`_album_track_song`) knows that.
    spotify_tid = enriched.get('song_id')
    if yt_n is None:
        logger.info(
            'YTM enrich: no track_number resolved for Spotify id={} title={!r}',
            spotify_tid,
            enriched.get('name'),
        )
    yr_ok = bool(str(enriched.get('year') or '').strip()) or bool(
        str(enriched.get('release_date') or '').strip()
    )
    match_yr = match.get('year')
    if not yr_ok:
        logger.info(
            'YTM enrich: still no year after match for title={!r} '
            'match.year={!r}',
            enriched.get('name'),
            match_yr,
        )
    return enriched


def _artists_overlap(
    target_artists: Optional[list[str]], result: dict[str, Any]
) -> bool:
    """True when the candidate shares at least one artist with the target.

    Vacuously true when the target's artist list is unknown, so callers
    without artist context (e.g. an album-tracklist scan) aren't
    unfairly blocked. Otherwise a hard requirement: a song that merely
    shares its exact title with the target (title collisions across
    unrelated artists are common for short/generic names — "Broken
    Arrows" turns up from at least three different acts) must never be
    picked just for being the "least wrong" duration match.
    """

    target_set = {_norm_artist_name(a) for a in (target_artists or []) if a}
    target_set.discard('')
    if not target_set:
        return True
    candidate_set: set[str] = set()
    for a in result.get('artists') or []:
        if not isinstance(a, dict):
            continue
        name = a.get('name') or ''
        # YouTube Music sometimes packs every credit into one entry
        # ("JIRAYAUAI, DOUTH!, VITOR BUENO, and SAM SAM"); the unsplit
        # name is kept too so "Rionegro & Solimões" still matches whole.
        candidate_set.add(_norm_artist_name(name))
        candidate_set.update(
            _norm_artist_name(p)
            for p in _ARTIST_CREDIT_SPLIT_RE.split(name)
            if p
        )
    return bool(target_set & candidate_set)


def _norm_artist_name(name: str) -> str:
    """Casefolded artist name without a leading "The" — Spotify and
    YouTube Music disagree on it ("Eden Project" vs "The Eden Project")."""

    value = re.sub(r'\s+', ' ', name.casefold()).strip()
    # "Edward Sharpe and the Magnetic Zeros" (Apple Music's French store)
    # is "Edward Sharpe & The Magnetic Zeros" on YouTube Music, and
    # "Florence + the Machine" is "Florence and the Machine" elsewhere.
    value = _ARTIST_JOINER_RE.sub(' & ', value)
    return re.sub(r'^the\s+', '', value)


_ARTIST_JOINER_RE = re.compile(r'\s+(?:&|and|\+)\s+')


_NEGATIVE_KEYWORDS = (
    'karaoke',
    'instrumental',
    'cover ',
    'cover)',
    'tribute',
    'guitar lesson',
    'sped up',
    'slowed',
    'reverb',
    'nightcore',
    '8d audio',
    '1 hour',
    'bass boosted',
)


def _pick_best(
    results: list[dict[str, Any]],
    target_duration: int,
    target_title: str = '',
    target_artists: Optional[list[str]] = None,
    target_album: str = '',
) -> Optional[dict[str, Any]]:
    target_title_l = (target_title or '').lower()
    target_album_norm = _norm_compact_title(target_album)

    best: Optional[dict[str, Any]] = None
    best_score: float = float('inf')
    for result in results:
        if not result.get('videoId') or excluded_source(result.get('videoId')):
            continue

        candidate_title = (result.get('title') or '').lower()
        # Skip results that add a "karaoke"/"instrumental"/etc. modifier
        # which the source song does not have. Catches the most common
        # source of wrong-audio matches.
        if any(
            kw in candidate_title and kw not in target_title_l
            for kw in _NEGATIVE_KEYWORDS
        ):
            continue

        # Hard requirement: the title must actually resemble the source
        # title. Duration/artist/album scoring alone can otherwise pick a
        # completely unrelated song (e.g. a "- Remastered 2023" suffix
        # throws off the search and every hit is a different track by the
        # same artist) — better to reject the track than embed the wrong
        # audio under the right metadata.
        if target_title and not _titles_match(
            target_title, result.get('title')
        ):
            continue

        # Hard requirement: at least one artist must overlap. See
        # `_artists_overlap`'s docstring — a title collision with an
        # unrelated artist must never win on duration alone.
        if not _artists_overlap(target_artists, result):
            continue

        candidate_duration = result.get('duration_seconds') or _parse_duration(
            result.get('duration')
        )
        if target_duration and candidate_duration:
            score = abs(candidate_duration - target_duration)
        else:
            score = 5

        # Album is the decisive signal when the source album is known: it
        # separates the studio version from live / compilation / re-recorded
        # takes of the same song that share title, artist and near-identical
        # length (durations differ by a second or two, so duration alone is
        # not enough). Only applied when the candidate carries album info so
        # album-less `videos` results are not unfairly penalised.
        if target_album_norm:
            candidate_album = ''
            alb = result.get('album')
            if isinstance(alb, dict):
                candidate_album = alb.get('name') or ''
            if candidate_album:
                if _albums_match(target_album, candidate_album):
                    score -= 25
                else:
                    score += 15

        # Reward exact title matches over loosely-related ones.
        if candidate_title and target_title_l:
            if candidate_title.split('(')[0].strip() == (
                target_title_l.split('(')[0].strip()
            ):
                score -= 2

        if score < best_score:
            best_score = score
            best = result
    return best


def _watch_playlist_artists(video_id: str) -> list[str]:
    """The artists of *video_id*, one per entry, from the first track of
    its watch playlist - ``[]`` when that can't be read. A guest that
    track names only in its title ("Baby (feat. Ludacris)", credited to
    Justin Bieber alone) is added too, as the album path does."""

    try:
        data = _ytm().get_watch_playlist(video_id, limit=1)
    except Exception:
        logger.opt(exception=True).debug(
            'YouTube Music get_watch_playlist failed for {}', video_id
        )
        return []
    for track in (data or {}).get('tracks') or []:
        if not isinstance(track, dict) or track.get('videoId') not in {
            None,
            video_id,
        }:
            continue
        artists = _credited_artist_names(track.get('artists'))
        if not artists:
            return []
        return _extract_title_featuring_artist(
            str(track.get('title') or ''), artists
        )
    return []


def _song_from_video_details(video_id: str) -> dict[str, Any]:
    """Basic song info from ``get_song``'s raw video-player payload.

    This is the only reliable, always-available source for an arbitrary
    videoId (title, uploader/author, duration, thumbnail) — but it is
    raw player data with no catalog metadata (album, track number).
    """

    try:
        info = _ytm().get_song(video_id)
    except Exception:
        logger.exception('YouTube Music get_song failed')
        info = {}
    _log_ytm_response(f'get_song {video_id}', info or {})
    details = (info or {}).get('videoDetails') or {}
    thumbnails = (details.get('thumbnail') or {}).get('thumbnails') or []
    cover = thumbnails[-1].get('url', '') if thumbnails else ''
    duration = 0
    try:
        duration = int(details.get('lengthSeconds') or 0)
    except (TypeError, ValueError):
        duration = 0
    author = details.get('author', '')
    # `author` joins every artist into one string ("Christina Aguilera,
    # Lil' Kim, Mya, & P!nk") that can't be split safely - "Earth, Wind &
    # Fire" is one artist. The watch playlist lists them one by one.
    artists = _watch_playlist_artists(video_id) or ([author] if author else [])
    return {
        'song_id': video_id,
        'name': details.get('title', ''),
        'artists': artists,
        'album_name': '',
        'cover_url': cover,
        'duration': duration,
        'url': f'https://music.youtube.com/watch?v={video_id}',
        'explicit': False,
        'year': '',
        'release_date': '',
        'source': 'youtube',
    }


def song_from_video_id(video_id: str) -> dict[str, Any]:
    """Look up song info for a YouTube videoId, including album/track
    metadata when the video is part of an official YouTube Music album.

    ``get_song`` (raw player data) never carries catalog metadata, and
    ``get_watch_playlist`` was found — empirically, against the live
    API — not to reliably include it either. Catalog metadata (album,
    track number) is only reliably available through search, so once
    the basic title/artist/duration are known, the resolved title is
    run through the same matching pipeline used for Spotify-sourced
    downloads (:func:`_find_youtube_music_match`) to look up a catalog hit, and
    :func:`enrich_from_match` fills in album/track metadata from it
    when found — never overriding the video actually requested.
    """

    song = _song_from_video_details(video_id)
    if not song.get('name'):
        return song

    # Catalog metadata only lives on YouTube Music, and the video itself is
    # already pinned — a standard-YouTube fallback search would add nothing.
    try:
        _, match = _find_youtube_music_match(song)
    except Exception:
        logger.opt(exception=True).debug(
            'song_from_video_id: catalog lookup failed for {}', video_id
        )
        match = None
    if not match:
        return song

    enriched = enrich_from_match(song, match)
    # enrich_from_match never touches these, but pin them explicitly so
    # the returned song always describes the video the caller asked
    # for, never whichever video the catalog lookup happened to match.
    # That goes for the explicit mark too: the hit may be the album's
    # version of a song whose video this is a clean edit of.
    enriched['explicit'] = bool(
        match.get('isExplicit') and match.get('videoId') == video_id
    )
    enriched['song_id'] = video_id
    enriched['url'] = f'https://music.youtube.com/watch?v={video_id}'
    enriched['source'] = 'youtube'
    return enriched


# A catalog upload (the artist's own studio audio, or anything filed under
# an album) already has the real artists and title. Anything else — a
# user upload, or a music video reposted by a promo channel — is credited
# to whoever uploaded it, and ytmusicapi sometimes even parses the upload
# date or view count as the "artist". Those carry the real credit in the
# title instead: "Artist - Title".
_UPLOAD_METADATA_ARTIST_RE = re.compile(
    r'^(?:[A-Z][a-z]{2,8}\.? \d{1,2}, \d{4}|[\d.,]+[KMB]? views?)$'
)
_TITLE_NOISE_RE = re.compile(
    r'\s*[\(\[][^\)\]]*\b(?:official|lyrics?|visuali[sz]er|audio|video|'
    r'hd|hq|4k|mv)\b[^\)\]]*[\)\]]',
    re.IGNORECASE,
)
# The part after " - " names a version of the song, not the song: in
# "Yellow - Live at Glastonbury", "Yellow" is the title, not an artist.
_TITLE_VERSION_SUFFIX_RE = re.compile(
    r'^(?:' + '|'.join(_VERSION_QUALIFIER_WORDS) + r'|ao vivo|en vivo|'
    r'remaster\w*|radio edit|extended|edit|version|mix)\b',
    re.IGNORECASE,
)


def _split_upload_title(
    title: str, artists: list[str]
) -> tuple[str, list[str]]:
    """``(title, artists)`` for an upload whose title reads "Artist - Title"."""

    clean = _TITLE_NOISE_RE.sub('', title or '').strip()
    head, sep, tail = clean.partition(' - ')
    if not sep or not head.strip() or not tail.strip():
        return clean, artists
    if _TITLE_VERSION_SUFFIX_RE.match(tail.strip()):
        return clean, artists
    credited = [a.strip() for a in head.split(',') if a.strip()]
    return tail.strip(), credited


# A video's thumbnail lives at ``.../vi/<11-character id>/...`` (or
# ``vi_webp``); other artwork (album covers) never matches.
_THUMBNAIL_VIDEO_ID_RE = re.compile(r'/vi(?:_webp)?/([A-Za-z0-9_-]{11})/')


def _video_id_from_thumbnails(track: dict[str, Any]) -> Optional[str]:
    """The video id a playlist row's thumbnail URLs point at, if any."""

    for thumb in track.get('thumbnails') or []:
        match = _THUMBNAIL_VIDEO_ID_RE.search(str((thumb or {}).get('url')))
        if match:
            return match.group(1)
    return None


def _playlist_track_song(track: dict[str, Any]) -> Optional[dict[str, Any]]:
    """One playlist row as a song dict, pinned to that exact video.

    Playlists made by importers and converters often list their songs as
    uploads YouTube Music has no catalog entry for: the row comes back with
    ``videoId: null`` and ``isAvailable: false``, yet its thumbnail is the
    video's own and the video plays fine on YouTube. Such a row is kept
    under the id its thumbnail gives. A row that *does* carry a ``videoId``
    but is flagged unavailable is a deleted or private video, and is
    dropped.
    """

    video_id = track.get('videoId')
    if video_id:
        if track.get('isAvailable') is False:
            return None
    else:
        video_id = _video_id_from_thumbnails(track)
        if not video_id:
            return None
        track = {**track, 'videoId': video_id}
    song = _result_to_song(track, rejoin_acts=True)
    if song is None:
        return None
    catalog = track.get('videoType') == _MUSIC_VIDEO_TYPE_OFFICIAL_AUDIO or (
        isinstance(track.get('album'), dict) and track['album'].get('name')
    )
    if not catalog:
        artists = [
            a
            for a in song['artists']
            if not _UPLOAD_METADATA_ARTIST_RE.match(a)
        ]
        title, artists = _split_upload_title(track.get('title', ''), artists)
        song['name'] = title
        song['artists'] = _extract_title_featuring_artist(title, artists)
    # Pin the download to the playlist's own video: for a song that isn't
    # on Spotify, the upload in the playlist may be the only copy there is.
    song['youtube_id'] = video_id
    return song


def playlist_info_and_tracks_from_id(
    playlist_id: str,
) -> tuple[str, list[dict[str, Any]]]:
    """``(title, songs)`` for a YouTube Music playlist.

    Mirrors :func:`spotify.playlist_info_and_tracks` so a YouTube Music
    playlist goes through the same batch download, M3U and Playlist
    Monitor code. Every track is fetched (``limit=None`` pages through
    the whole list); unavailable (deleted/private) entries are dropped.
    """

    data = _ytm().get_playlist(playlist_id, limit=None)
    _log_ytm_response(f'get_playlist {playlist_id}', data)
    _prefetch_artist_channel_names(data.get('tracks'))
    songs = [
        song
        for track in (data.get('tracks') or [])
        if (song := _playlist_track_song(track)) is not None
    ]
    return str(data.get('title') or playlist_id), songs


def playlist_tracks_from_id(playlist_id: str) -> list[dict[str, Any]]:
    # The title is noted for a watch's check (see playlist_names).
    title, songs = playlist_info_and_tracks_from_id(playlist_id)
    playlist_names.remember('youtube_music', playlist_id, title)
    return songs


def playlist_cover_url_from_id(playlist_id: str) -> str:
    """Largest cover art YouTube Music's API offers for a playlist.

    Fetches only the playlist header (``limit=0`` skips paginating the
    track list) since the cover art lives there regardless of how many
    tracks are requested.
    """
    data = _ytm().get_playlist(playlist_id, limit=0)
    thumbs = data.get('thumbnails') or []
    cover = thumbs[-1].get('url', '') if thumbs else ''
    return _resize_thumbnail(cover, _PLAYLIST_COVER_SIZE)


# ── Music videos (downtify/downloads/music_video.py) ──────────────────────────────


def search_music_videos(
    query: str, limit: int = 20, *, strict: bool = False
) -> list[dict[str, Any]]:
    """YouTube Music's video results for *query* (empty on failure).
    With *strict* a failed search raises instead, for a caller that
    remembers "no video" and must not take an outage for one."""

    try:
        rows = _ytm().search(query, filter='videos', limit=limit)
    except Exception:
        if strict:
            raise
        logger.opt(exception=True).warning('Music video search failed')
        return []
    return [row for row in rows or [] if isinstance(row, dict)]


def titles_match(target: Any, candidate: Any) -> bool:
    """Whether two titles name the same recording (the audio match's
    rule, :func:`_titles_match`)."""

    return _titles_match(target, candidate)


def artists_overlap(
    target_artists: Optional[list[str]], result: dict[str, Any]
) -> bool:
    """Whether *result* credits one of *target_artists*
    (:func:`_artists_overlap`)."""

    return _artists_overlap(target_artists, result)
