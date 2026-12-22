"""Navidrome integration via the Subsonic API (playlist sync)."""

from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode

import httpx
from loguru import logger

from downtify.integrations.navidrome_index import NavidromeIndex
from downtify.library.delete import (
    TagMismatchDeleteContext,
    delete_if_spotify_tag_mismatch,
)
from downtify.library.metadata import read_audio_metadata
from downtify.library.paths import locate_library_file
from downtify.library.track_index import normalize_spotify_track_id
from downtify.playlists.identity import made_by_downtify, playlist_key
from downtify.tagging.track_tag_match import (
    snapshot_spotify_metadata,
    song_duration_seconds,
    spotify_aligns_with_file_tags,
    spotify_file_tag_mismatch_label,
)

# Subsonic createPlaylist via GET appends every songId to the query string; large
# playlists hit HTTP 414. POST form bodies avoid that; we still batch adds.
_PLAYLIST_SONG_ID_BATCH = 80

#: Subsonic error code for a wrong username or password.
SUBSONIC_AUTH_FAILED = 40


class SubsonicError(ValueError):
    """A ``status: failed`` Subsonic reply, with the server's error code.

    A ``ValueError`` like before, so existing callers catch it unchanged;
    the code is what tells "wrong password" (40) from any other refusal.
    """

    def __init__(self, message: str, code: int = 0) -> None:
        super().__init__(message)
        self.code = code


def _song_id_batches(
    song_ids: list[str], batch_size: int = _PLAYLIST_SONG_ID_BATCH
) -> list[list[str]]:
    batches: list[list[str]] = []
    for index in range(0, len(song_ids), batch_size):
        batches.append(song_ids[index : index + batch_size])
    return batches


def _parse_subsonic_http_response(resp: httpx.Response) -> dict[str, Any]:
    resp.raise_for_status()
    data = resp.json()
    body = data.get('subsonic-response') if isinstance(data, dict) else None
    if not isinstance(body, dict):
        raise ValueError('Invalid Subsonic response')
    if body.get('status') == 'failed':
        err = body.get('error') or {}
        message = err.get('message') if isinstance(err, dict) else str(err)
        raise ValueError(str(message or 'Subsonic request failed'))
    return body


def _playlist_id_from_body(
    body: dict[str, Any], fallback: Optional[str] = None
) -> str:
    playlist = body.get('playlist')
    if isinstance(playlist, dict):
        pid = str(playlist.get('id') or '').strip()
        if pid:
            return pid
    if fallback:
        return fallback
    raise ValueError('createPlaylist returned no playlist id')


@dataclass
class PlaylistSyncResult:
    playlist_id: str
    playlist_name: str
    matched: int
    total: int
    scanned: bool
    scan_complete: bool = False


def _search_title(title: str) -> str:
    """Title used for Navidrome search (strip feat. suffixes, keep remix names)."""

    text = str(title or '').strip()
    lowered = text.casefold()
    for marker in (' - feat.', ' (feat.', ' - ft.', ' (ft.', ' - featuring '):
        idx = lowered.find(marker)
        if idx > 0:
            return text[:idx].strip()
    return text


def _normalize_path_text(path: str) -> str:
    return unicodedata.normalize('NFC', str(path or '').replace('\\', '/'))


def _path_match_keys(filename: str) -> list[str]:
    """Path fragments for matching Navidrome ``path`` (any library root prefix)."""

    text = _normalize_path_text(filename).casefold().strip()
    if not text:
        return []
    keys: list[str] = [text]
    parts = [part for part in text.split('/') if part]
    if len(parts) >= 2:
        tail = '/'.join(parts[-2:])
        if tail not in keys:
            keys.append(tail)
    base = text.rsplit('/', 1)[-1]
    if base and base not in keys:
        keys.append(base)
    if text.startswith('slskd/'):
        without_slskd = text[len('slskd/') :]
        if without_slskd not in keys:
            keys.append(without_slskd)
    return keys


def _navidrome_path_basename(path: str) -> str:
    return str(path or '').replace('\\', '/').casefold().rsplit('/', 1)[-1]


def _normalize_filename_key(name: str) -> str:
    text = str(name or '').casefold().replace('&', ' and ')
    text = re.sub(r'[^\w\s.-]', '', text)
    return re.sub(r'\s+', ' ', text).strip()


def _loosen_search_query(text: str) -> str:
    """Strip punctuation so Navidrome full-text search finds filename-like rows."""

    lowered = _normalize_path_text(text).casefold().replace('&', ' and ')
    cleaned = re.sub(r'[^\w\s-]', ' ', lowered)
    return re.sub(r'\s+', ' ', cleaned).strip()


def _queries_from_filename_stem(stem: str) -> list[str]:
    text = str(stem or '').strip()
    if not text:
        return []
    out: list[str] = []
    if ' - ' in text:
        artists_part, title_part = text.rsplit(' - ', 1)
        artists_part = artists_part.strip()
        title_part = title_part.strip()
        if title_part:
            out.append(title_part)
        if artists_part:
            out.append(artists_part)
            lead = artists_part.split(',')[0].strip()
            if lead and title_part:
                out.append(f'{title_part} {lead}')
                out.append(f'{lead} {title_part}')
    loosened = _loosen_search_query(text)
    if loosened and loosened not in out:
        out.append(loosened)
    return out


def _basename_aligned(stored: str, indexed: str) -> bool:
    if stored == indexed:
        return True
    left = _normalize_filename_key(stored)
    right = _normalize_filename_key(indexed)
    if not left or not right:
        return False
    if left == right:
        return True
    if (
        len(left) >= 12
        and len(right) >= 12
        and (left in right or right in left)
    ):
        return True
    return False


def _path_matches(path_keys: list[str], navidrome_path: str) -> bool:
    """True when Downtify's stored path lines up with Navidrome's indexed path."""

    c_path = _normalize_path_text(navidrome_path).casefold()
    if not path_keys or not c_path:
        return False
    c_base = _navidrome_path_basename(c_path)
    for key in path_keys:
        if not key:
            continue
        if c_path == key or c_path.endswith(f'/{key}'):
            return True
        if key in c_path:
            return True
        key_base = key.rsplit('/', 1)[-1]
        if key_base and _basename_aligned(key_base, c_base):
            return True
    return False


def _library_tags(song: dict[str, Any]) -> tuple[str, list[str]]:
    title = str(song.get('name') or '').strip()
    artists = [str(a) for a in (song.get('artists') or []) if str(a).strip()]
    return title, artists


def _normalize_tag(text: str) -> str:
    return unicodedata.normalize('NFC', str(text or '').strip()).casefold()


def _title_matches_with_navidrome_suffix(
    title: str, candidate_title: str
) -> bool:
    """Match titles when Navidrome appends a media source label."""

    expected = _normalize_tag(title)
    candidate = _normalize_tag(candidate_title)
    if expected == candidate:
        return True
    if not expected or not candidate.startswith(f'{expected} ('):
        return False
    suffix = candidate[len(expected) + 2 :].strip()
    if not suffix.endswith(')'):
        return False
    suffix = suffix[:-1].strip()
    return suffix == 'pmedia' or bool(re.fullmatch(r'\[\d+\]\s*pl', suffix))


def _duration_close(
    target_duration: int, candidate_duration: int, *, slack: int = 12
) -> bool:
    if not target_duration or not candidate_duration:
        return True
    return abs(target_duration - candidate_duration) <= slack


def _exact_tag_match(
    song: dict[str, Any],
    candidate: dict[str, Any],
    target_duration: int,
) -> bool:
    """Match Navidrome row to on-disk ID3/Vorbis tags (exact title + artist)."""

    title, artists = _library_tags(song)
    if not title:
        return False
    c_title = str(candidate.get('title') or '').strip()
    c_artist = str(candidate.get('artist') or '').strip()
    if _normalize_tag(title) != _normalize_tag(c_title):
        return False
    if not artists:
        return True
    c_artist_n = _normalize_tag(c_artist)
    joined = _normalize_tag(', '.join(artists))
    if joined == c_artist_n:
        return True
    if any(_normalize_tag(artist) in c_artist_n for artist in artists):
        return True
    return False


_PRIMARY_SEARCH_COUNT = 40
_FALLBACK_SEARCH_COUNT = 80
_MAX_FALLBACK_QUERIES = 4


def _search_query_phases(
    song: dict[str, Any], path_keys: list[str]
) -> tuple[list[str], list[str]]:
    """Primary tag/metadata queries, then a short filename fallback list."""

    title, artists = _library_tags(song)
    search_title = _search_title(title)
    artist = artists[0] if artists else ''
    tagged = bool(song.get('library_from_tags'))
    primary: list[str] = []
    fallback: list[str] = []

    def add_primary(query: str) -> None:
        text = str(query or '').strip()
        if text and text not in primary:
            primary.append(text)

    def add_fallback(query: str) -> None:
        text = str(query or '').strip()
        if text and text not in fallback and text not in primary:
            fallback.append(text)

    if tagged and title:
        if artist:
            add_primary(f'{artist} {title}')
            add_primary(f'{title} {artist}')
        else:
            add_primary(title)
        if len(artists) > 1:
            add_primary(f'{title} {", ".join(artists)}')
    else:
        add_primary(f'{search_title} {artist}'.strip())
        if len(artists) > 1:
            add_primary(f'{search_title} {", ".join(artists[:3])}'.strip())

    if path_keys:
        basename = path_keys[0].rsplit('/', 1)[-1]
        stem = basename.rsplit('.', 1)[0] if basename else ''
        loosened = _loosen_search_query(stem) if stem else ''
        if loosened:
            add_fallback(loosened)
        if stem:
            add_fallback(stem)
        if basename:
            add_fallback(basename)
        add_fallback(path_keys[0])
    return primary, fallback[:_MAX_FALLBACK_QUERIES]


def _pick_song_id_from_candidates(
    songs: list[dict[str, Any]],
    song: dict[str, Any],
    path_keys: list[str],
    target_duration: int,
) -> Optional[str]:
    return _pick_candidate(songs, song, path_keys, target_duration)[0]


def _candidate_row(candidate: dict[str, Any]) -> dict[str, Any]:
    """A Navidrome ``search3`` song as song details show it (``_raw``
    keeps the row for the checks; it is dropped before answering)."""

    try:
        duration = int(candidate.get('duration') or 0)
    except (TypeError, ValueError):
        duration = 0
    return {
        'id': str(candidate.get('id') or ''),
        'title': str(candidate.get('title') or ''),
        'artist': str(candidate.get('artist') or ''),
        'album': str(candidate.get('album') or ''),
        'path': str(candidate.get('path') or ''),
        'duration': duration,
        '_raw': candidate,
    }


#: How :func:`_pick_candidate` matched: by path, by the file's own tags,
#: by title and artist, or by title alone (only when no path is known).
MATCH_PATH = 'path'
MATCH_TAGS = 'tags'
MATCH_TITLE_ARTIST = 'title_artist'
MATCH_TITLE = 'title'


def _candidate_checks(
    candidate: dict[str, Any],
    song: dict[str, Any],
    path_keys: list[str],
    target_duration: int,
) -> dict[str, bool]:
    """Which of :func:`_pick_candidate`'s tests *candidate* passes - for
    explaining a match that failed (see ``explain_song_match``)."""

    title, artists = _library_tags(song)
    search_title = _search_title(title)
    artist = artists[0] if artists else ''
    c_title = str(candidate.get('title') or '')
    return {
        'path': bool(path_keys)
        and _path_matches(path_keys, str(candidate.get('path') or '')),
        'title': _title_matches_with_navidrome_suffix(search_title, c_title)
        or _title_matches_with_navidrome_suffix(title, c_title),
        'artist': bool(artist)
        and artist.casefold() in str(candidate.get('artist') or '').casefold(),
        'length': _duration_close(
            target_duration, int(candidate.get('duration') or 0), slack=10
        ),
    }


def _pick_candidate(
    songs: list[dict[str, Any]],
    song: dict[str, Any],
    path_keys: list[str],
    target_duration: int,
) -> tuple[Optional[str], str]:
    """The Navidrome song id in *songs* that is *song*, and how it
    matched (``MATCH_*``); ``(None, '')`` when none is."""

    title, artists = _library_tags(song)
    search_title = _search_title(title)
    artist = artists[0] if artists else ''
    require_artist = bool(path_keys)
    use_exact_tags = bool(song.get('library_from_tags') and title)

    for candidate in songs:
        if not isinstance(candidate, dict):
            continue
        cid = str(candidate.get('id') or '').strip()
        if not cid:
            continue
        c_path = str(candidate.get('path') or '')
        if path_keys and _path_matches(path_keys, c_path):
            return cid, MATCH_PATH

    if use_exact_tags:
        for candidate in songs:
            if not isinstance(candidate, dict):
                continue
            cid = str(candidate.get('id') or '').strip()
            if cid and _exact_tag_match(song, candidate, target_duration):
                return cid, MATCH_TAGS

    for candidate in songs:
        if not isinstance(candidate, dict):
            continue
        cid = str(candidate.get('id') or '').strip()
        if not cid:
            continue
        c_artist = str(candidate.get('artist') or '')
        c_title = str(candidate.get('title') or '')
        c_duration = int(candidate.get('duration') or 0)

        artist_match = artist and artist.casefold() in c_artist.casefold()
        title_match = _title_matches_with_navidrome_suffix(
            search_title, c_title
        ) or _title_matches_with_navidrome_suffix(title, c_title)
        duration_match = _duration_close(target_duration, c_duration, slack=10)

        if artist_match and title_match and duration_match:
            return cid, MATCH_TITLE_ARTIST
        if not require_artist and title_match and duration_match:
            return cid, MATCH_TITLE
    return None, ''


def _effective_navidrome_settings(settings: dict[str, Any]) -> dict[str, Any]:
    raw = settings.get('navidrome')
    if not isinstance(raw, dict):
        raw = {}
    url = str(raw.get('url') or '').strip().rstrip('/')
    username = str(raw.get('username') or '').strip()
    password = str(raw.get('password') or '')
    admin_username = str(raw.get('admin_username') or '').strip()
    admin_password = str(raw.get('admin_password') or '')
    try:
        scan_wait_seconds = int(raw.get('scan_wait_seconds') or 120)
    except (TypeError, ValueError):
        scan_wait_seconds = 120
    scan_wait_seconds = min(600, max(10, scan_wait_seconds))
    try:
        scan_poll_seconds = int(raw.get('scan_poll_seconds') or 5)
    except (TypeError, ValueError):
        scan_poll_seconds = 5
    scan_poll_seconds = min(120, max(2, scan_poll_seconds))
    try:
        scan_retry_seconds = int(raw.get('scan_retry_seconds') or 15)
    except (TypeError, ValueError):
        scan_retry_seconds = 15
    scan_retry_seconds = min(120, max(0, scan_retry_seconds))
    return {
        'enabled': bool(raw.get('enabled', False)),
        'url': url,
        'username': username,
        'password': password,
        'admin_username': admin_username,
        'admin_password': admin_password,
        'public_playlist': bool(raw.get('public_playlist', False)),
        # Navidrome imports the M3U Downtify writes (with its cover) as a
        # playlist of its own; with this on, Downtify doesn't create a
        # second one through the API (see sync_playlist_to_navidrome).
        'm3u_import': bool(raw.get('m3u_import', False)),
        'scan_after_download': bool(raw.get('scan_after_download', True)),
        'scan_full': bool(raw.get('scan_full', False)),
        # Hold the scans Downtify starts while a Navidrome client is
        # playing (see _trigger_library_scan / IdleScan).
        'scan_when_idle': bool(raw.get('scan_when_idle', False)),
        'scan_wait_seconds': scan_wait_seconds,
        'scan_poll_seconds': scan_poll_seconds,
        'scan_retry_seconds': scan_retry_seconds,
        'client_name': str(raw.get('client_name') or 'Downtify').strip()
        or 'Downtify',
        'api_version': str(raw.get('api_version') or '1.16.1').strip()
        or '1.16.1',
    }


class NavidromeClient:  # noqa: PLR0904
    """Minimal Subsonic client for Navidrome playlist and library operations."""

    def __init__(self, cfg: dict[str, Any]):
        self.base_url = str(cfg.get('url') or '').rstrip('/')
        self.username = str(cfg.get('username') or '')
        self.password = str(cfg.get('password') or '')
        self.admin_username = str(cfg.get('admin_username') or '')
        self.admin_password = str(cfg.get('admin_password') or '')
        self.client_name = str(cfg.get('client_name') or 'Downtify')
        self.api_version = str(cfg.get('api_version') or '1.16.1')
        self.scan_poll_seconds = int(cfg.get('scan_poll_seconds') or 5)
        self.timeout = 30
        self._token = ''
        self._salt = ''

    def configured(self) -> bool:
        return bool(self.base_url and self.username and self.password)

    def _refresh_auth(self) -> None:
        salt = secrets.token_urlsafe(8)[:12]
        token = hashlib.md5(f'{self.password}{salt}'.encode()).hexdigest()
        self._salt = salt
        self._token = token

    def _auth_query(
        self,
        *,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> dict[str, str]:
        user = username if username is not None else self.username
        pwd = password if password is not None else self.password
        salt = secrets.token_urlsafe(8)[:12]
        token = hashlib.md5(f'{pwd}{salt}'.encode()).hexdigest()
        return {
            'u': user,
            't': token,
            's': salt,
            'v': self.api_version,
            'c': self.client_name,
            'f': 'json',
        }

    def _request(
        self,
        endpoint: str,
        extra: Optional[dict[str, Any]] = None,
        *,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> dict[str, Any]:
        params = self._auth_query(username=username, password=password)
        if extra:
            for key, value in extra.items():
                if value is None:
                    continue
                params[key] = str(value)
        url = f'{self.base_url}/rest/{endpoint}?{urlencode(params)}'
        resp = httpx.get(url, timeout=self.timeout, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
        body = (
            data.get('subsonic-response') if isinstance(data, dict) else None
        )
        if not isinstance(body, dict):
            raise ValueError('Invalid Subsonic response')
        if body.get('status') == 'failed':
            err = body.get('error') or {}
            message = err.get('message') if isinstance(err, dict) else str(err)
            code = err.get('code') if isinstance(err, dict) else 0
            raise SubsonicError(
                str(message or 'Subsonic request failed'),
                code if isinstance(code, int) else 0,
            )
        return body

    def ping(self) -> bool:
        try:
            self._request('ping')
            return True
        except Exception as exc:
            logger.info(
                'navidrome: ping failed url={!r} err={}', self.base_url, exc
            )
            return False

    def _scan_credentials(self) -> tuple[str, str]:
        if self.admin_username and self.admin_password:
            return self.admin_username, self.admin_password
        return self.username, self.password

    def start_scan(self, *, full: bool = False) -> None:
        """Trigger Navidrome ``startScan`` (incremental by default, like Explo/deemix hooks)."""

        extra: dict[str, Any] = {}
        if full:
            extra['fullScan'] = 'true'
        user, pwd = self._scan_credentials()
        self._request('startScan', extra or None, username=user, password=pwd)

    def now_playing(self) -> list[dict[str, Any]]:
        """What Navidrome's clients report playing right now
        (``getNowPlaying``), for every user."""

        user, pwd = self._scan_credentials()
        body = self._request('getNowPlaying', username=user, password=pwd)
        block = body.get('nowPlaying') if isinstance(body, dict) else None
        entries = block.get('entry') if isinstance(block, dict) else None
        if isinstance(entries, dict):
            entries = [entries]
        return [e for e in entries or [] if isinstance(e, dict)]

    def wait_scan_complete(self, max_wait_seconds: int) -> bool:
        deadline = time.monotonic() + max(10, max_wait_seconds)
        user, pwd = self._scan_credentials()
        while time.monotonic() < deadline:
            try:
                body = self._request(
                    'getScanStatus', username=user, password=pwd
                )
            except Exception as exc:
                logger.info('navidrome: scan status failed err={}', exc)
                return False
            status = body.get('scanStatus') if isinstance(body, dict) else None
            if isinstance(status, dict) and not status.get('scanning'):
                return True
            time.sleep(self.scan_poll_seconds)
        logger.warning(
            'navidrome: library scan still running after {}s; '
            'playlist match may be incomplete',
            max_wait_seconds,
        )
        return False

    def _search3_songs(
        self, query: str, *, song_count: int = _PRIMARY_SEARCH_COUNT
    ) -> list[dict]:
        body = self._request(
            'search3',
            {'query': query, 'songCount': song_count},
        )
        results = body.get('searchResult3') if isinstance(body, dict) else None
        songs: list[Any] = []
        if isinstance(results, dict):
            songs = results.get('song') or []
        if isinstance(songs, dict):
            songs = [songs]
        if not isinstance(songs, list):
            return []
        return [s for s in songs if isinstance(s, dict)]

    def search_song_id(self, song: dict[str, Any]) -> Optional[str]:
        path_keys = _path_match_keys(str(song.get('filename') or ''))
        primary, fallback = _search_query_phases(song, path_keys)
        if not primary and not fallback:
            return None

        target_duration = song_duration_seconds(song)

        for query in primary:
            batch = self._search3_songs(
                query, song_count=_PRIMARY_SEARCH_COUNT
            )
            picked = _pick_song_id_from_candidates(
                batch, song, path_keys, target_duration
            )
            if picked:
                return picked

        for query in fallback:
            batch = self._search3_songs(
                query, song_count=_FALLBACK_SEARCH_COUNT
            )
            picked = _pick_song_id_from_candidates(
                batch, song, path_keys, target_duration
            )
            if picked:
                return picked
        return None

    def explain_song_match(
        self, song: dict[str, Any], *, shown: int = 12
    ) -> dict[str, Any]:
        """:meth:`search_song_id`, saying how it went: every query with
        how many songs it found, the match and how it matched, and the
        first *shown* songs Navidrome offered with which tests each
        passed (``path``, ``title``, ``artist``, ``length``) - the
        answer to "why isn't this song in my Navidrome playlist?"
        (#394, item 3). Stops at the first match, like the real one."""

        path_keys = _path_match_keys(str(song.get('filename') or ''))
        primary, fallback = _search_query_phases(song, path_keys)
        target_duration = song_duration_seconds(song)
        title, artists = _library_tags(song)
        queries: list[dict[str, Any]] = []
        seen: dict[str, dict[str, Any]] = {}
        matched: Optional[dict[str, Any]] = None
        phases = [('primary', q, _PRIMARY_SEARCH_COUNT) for q in primary] + [
            ('fallback', q, _FALLBACK_SEARCH_COUNT) for q in fallback
        ]
        for phase, query, count in phases:
            batch = self._search3_songs(query, song_count=count)
            queries.append({
                'query': query,
                'phase': phase,
                'found': len(batch),
            })
            for candidate in batch:
                cid = str(candidate.get('id') or '').strip()
                if cid and cid not in seen and len(seen) < shown:
                    seen[cid] = _candidate_row(candidate)
            picked, method = _pick_candidate(
                batch, song, path_keys, target_duration
            )
            if picked:
                hit = next(
                    (c for c in batch if str(c.get('id') or '') == picked), {}
                )
                matched = {**_candidate_row(hit), 'method': method}
                break
        for row in seen.values():
            row['checks'] = _candidate_checks(
                row['_raw'], song, path_keys, target_duration
            )
            row.pop('_raw')
        if matched is not None:
            matched.pop('_raw', None)
        return {
            'looked_for': {
                'title': title,
                'artists': artists,
                'duration': target_duration,
                'from_tags': bool(song.get('library_from_tags')),
                'path_keys': path_keys[:3],
            },
            'queries': queries,
            'matched': matched,
            'candidates': list(seen.values()),
        }

    def find_playlist_ids_by_name(self, name: str) -> list[str]:
        """Return all playlist IDs with an exact *name* match (newest API order)."""

        body = self._request('getPlaylists')
        playlists = body.get('playlists') if isinstance(body, dict) else None
        items = []
        if isinstance(playlists, dict):
            items = playlists.get('playlist') or []
        if isinstance(items, dict):
            items = [items]
        ids: list[str] = []
        for pl in items:
            if not isinstance(pl, dict):
                continue
            if str(pl.get('name') or '') != name:
                continue
            pid = str(pl.get('id') or '').strip()
            if pid:
                ids.append(pid)
        return ids

    def get_playlist_songs(self, playlist_id: str) -> list[dict[str, Any]]:
        """Return the rows currently stored in a Navidrome playlist."""

        body = self._request('getPlaylist', {'id': playlist_id})
        playlist = body.get('playlist') if isinstance(body, dict) else None
        songs = playlist.get('entry') if isinstance(playlist, dict) else None
        if isinstance(songs, dict):
            songs = [songs]
        if not isinstance(songs, list):
            return []
        return [song for song in songs if isinstance(song, dict)]

    def delete_playlist(
        self, playlist_id: str, *, admin: bool = False
    ) -> None:
        """Delete a playlist - with the admin login when *admin*, which
        is what a playlist Navidrome imported (owned by its admin)
        needs."""

        if admin:
            user, pwd = self._scan_credentials()
            self._request(
                'deletePlaylist',
                {'id': playlist_id},
                username=user,
                password=pwd,
            )
            return
        self._request('deletePlaylist', {'id': playlist_id})

    def list_playlists(self, *, admin: bool = False) -> list[dict[str, Any]]:
        """``getPlaylists`` rows the user (or the admin login) can see."""

        user, pwd = (
            self._scan_credentials()
            if admin
            else (self.username, self.password)
        )
        body = self._request('getPlaylists', username=user, password=pwd)
        playlists = body.get('playlists') if isinstance(body, dict) else None
        items = (
            playlists.get('playlist') if isinstance(playlists, dict) else []
        )
        if isinstance(items, dict):
            items = [items]
        return [p for p in items or [] if isinstance(p, dict)]

    def native_playlists(self) -> Optional[list[dict[str, Any]]]:
        """Every playlist through Navidrome's own API, with the M3U each
        was imported from (``path``) and whether it follows that file
        (``sync``) - which the Subsonic API doesn't say. Signs in with
        the admin login when one is set. ``None`` when that fails (not
        Navidrome, or no admin rights)."""

        user, pwd = self._scan_credentials()
        try:
            login = httpx.post(
                f'{self.base_url}/auth/login',
                json={'username': user, 'password': pwd},
                timeout=self.timeout,
                follow_redirects=True,
            )
            login.raise_for_status()
            token = str((login.json() or {}).get('token') or '')
            if not token:
                return None
            headers = {'x-nd-authorization': f'Bearer {token}'}
            found: list[dict[str, Any]] = []
            start = 0
            while True:
                resp = httpx.get(
                    f'{self.base_url}/api/playlist',
                    params={'_start': start, '_end': start + 500},
                    headers=headers,
                    timeout=self.timeout,
                    follow_redirects=True,
                )
                resp.raise_for_status()
                batch = resp.json()
                if not isinstance(batch, list):
                    return None
                found.extend(p for p in batch if isinstance(p, dict))
                if len(batch) < 500 or start > 50_000:
                    break
                start += 500
        except (httpx.HTTPError, ValueError) as exc:
            logger.info('navidrome: native playlist list failed err={}', exc)
            return None
        return [
            {
                'id': str(p.get('id') or ''),
                'name': str(p.get('name') or ''),
                'songCount': int(p.get('songCount') or 0),
                'owner': str(p.get('ownerName') or ''),
                'comment': str(p.get('comment') or ''),
                'path': str(p.get('path') or ''),
                'sync': bool(p.get('sync')),
                'public': bool(p.get('public')),
            }
            for p in found
        ]

    def all_songs(self, *, limit: int = 200_000) -> list[dict[str, Any]]:
        """Every song Navidrome lists (``search3`` with an empty query,
        500 at a time), as ``{id, artist, title, duration, path}``."""

        songs: list[dict[str, Any]] = []
        offset = 0
        while offset < limit:
            body = self._request(
                'search3',
                {
                    'query': '',
                    'songCount': 500,
                    'songOffset': offset,
                    'artistCount': 0,
                    'albumCount': 0,
                },
            )
            result = (
                body.get('searchResult3') if isinstance(body, dict) else None
            )
            batch = result.get('song') if isinstance(result, dict) else None
            if isinstance(batch, dict):
                batch = [batch]
            if not batch:
                break
            for song in batch:
                if isinstance(song, dict):
                    songs.append({
                        'id': str(song.get('id') or ''),
                        'artist': str(song.get('artist') or ''),
                        'title': str(song.get('title') or ''),
                        'duration': song.get('duration') or 0,
                        'path': str(song.get('path') or ''),
                    })
            if len(batch) < 500:
                break
            offset += 500
        return songs

    @staticmethod
    def _as_list(value: Any) -> list[dict[str, Any]]:
        """Subsonic sends a single entry as an object, not a list."""

        if isinstance(value, dict):
            value = [value]
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict)]

    def artists(self) -> list[dict[str, str]]:
        """Every artist (``getArtists``) as ``{id, name}``."""

        body = self._request('getArtists')
        root = body.get('artists') if isinstance(body, dict) else None
        found: list[dict[str, str]] = []
        for index in self._as_list(
            root.get('index') if isinstance(root, dict) else None
        ):
            for artist in self._as_list(index.get('artist')):
                found.append({
                    'id': str(artist.get('id') or ''),
                    'name': str(artist.get('name') or ''),
                })
        return found

    def artist_albums(self, artist_id: str) -> list[dict[str, Any]]:
        """An artist's albums (``getArtist``) as
        ``{id, name, song_count}``."""

        body = self._request('getArtist', {'id': artist_id})
        artist = body.get('artist') if isinstance(body, dict) else None
        return [
            {
                'id': str(album.get('id') or ''),
                'name': str(album.get('name') or ''),
                'song_count': int(album.get('songCount') or 0),
            }
            for album in self._as_list(
                artist.get('album') if isinstance(artist, dict) else None
            )
        ]

    def album(self, album_id: str) -> dict[str, Any]:
        """An album (``getAlbum``) as ``{id, name, artist, songs}``, each
        song ``{id, title, artist, duration, starred, rating}`` (the
        duration in seconds, 0 when unknown)."""

        body = self._request('getAlbum', {'id': album_id})
        album = body.get('album') if isinstance(body, dict) else None
        if not isinstance(album, dict):
            album = {}
        songs: list[dict[str, Any]] = []
        for song in self._as_list(album.get('song')):
            try:
                rating = int(song.get('userRating') or 0)
            except (TypeError, ValueError):
                rating = 0
            try:
                duration = int(song.get('duration') or 0)
            except (TypeError, ValueError):
                duration = 0
            songs.append({
                'id': str(song.get('id') or ''),
                'title': str(song.get('title') or ''),
                'artist': str(song.get('artist') or ''),
                'duration': duration,
                'starred': bool(song.get('starred')),
                'rating': rating,
            })
        return {
            'id': str(album.get('id') or album_id),
            'name': str(album.get('name') or ''),
            'artist': str(album.get('artist') or ''),
            'songs': songs,
        }

    def set_rating(self, song_id: str, rating: int) -> None:
        """Give a song 0-5 stars (``setRating``)."""

        self._request(
            'setRating', {'id': song_id, 'rating': max(0, min(5, rating))}
        )

    def _rest_post(
        self,
        endpoint: str,
        query: dict[str, str],
        form_pairs: list[tuple[str, str]],
    ) -> dict[str, Any]:
        url = f'{self.base_url}/rest/{endpoint}'
        # httpx takes repeated form keys as a list per key, not as
        # (key, value) pairs; insertion order within each key is kept.
        form: dict[str, list[str]] = {}
        for key, value in form_pairs:
            form.setdefault(key, []).append(value)
        resp = httpx.post(
            url,
            params=query,
            data=form,
            timeout=self.timeout,
            follow_redirects=True,
        )
        return _parse_subsonic_http_response(resp)

    def _add_songs_to_playlist(
        self, playlist_id: str, song_ids: list[str]
    ) -> None:
        if not song_ids:
            return
        query = self._auth_query()
        query['playlistId'] = playlist_id
        form = [('songIdToAdd', sid) for sid in song_ids]
        self._rest_post('updatePlaylist', query, form)

    def _create_or_replace_playlist(
        self,
        name: str,
        song_ids: list[str],
        *,
        playlist_id: Optional[str] = None,
    ) -> str:
        """Create a playlist or replace tracks on an existing one (Subsonic semantics)."""

        if not song_ids:
            raise ValueError('No songs matched in Navidrome library')
        batches = _song_id_batches(song_ids)
        query = self._auth_query()
        query['name'] = name
        if playlist_id:
            query['playlistId'] = playlist_id
        form = [('songId', sid) for sid in batches[0]]
        logger.info(
            'navidrome: createPlaylist POST batch 1/{} songs={} (uri-safe)',
            len(batches),
            len(form),
        )
        body = self._rest_post('createPlaylist', query, form)
        pid = _playlist_id_from_body(body, playlist_id)
        for index, batch in enumerate(batches[1:], start=2):
            logger.info(
                'navidrome: updatePlaylist POST batch {}/{} songs={}',
                index,
                len(batches),
                len(batch),
            )
            self._add_songs_to_playlist(pid, batch)
        return pid

    def create_playlist(self, name: str, song_ids: list[str]) -> str:
        return self._create_or_replace_playlist(name, song_ids)

    def replace_playlist(
        self, playlist_id: str, name: str, song_ids: list[str]
    ) -> str:
        """Replace all tracks on an existing playlist (same ID, no delete)."""

        return self._create_or_replace_playlist(
            name, song_ids, playlist_id=playlist_id
        )

    def rename_playlist(self, playlist_id: str, name: str) -> None:
        """Give a playlist a new name; its id and songs stay."""

        self._request(
            'updatePlaylist', {'playlistId': playlist_id, 'name': name}
        )

    def update_playlist_meta(
        self,
        playlist_id: str,
        *,
        comment: str,
        public: bool,
    ) -> None:
        self._request(
            'updatePlaylist',
            {
                'playlistId': playlist_id,
                'comment': comment,
                'public': str(public).lower(),
            },
        )

    def _set_playlist_image(self, playlist_id: str, image: bytes) -> bool:
        """Give a playlist its own picture, in place of the mosaic
        Navidrome makes from its songs' covers (Navidrome's own API,
        ``POST /api/playlist/{id}/image``). Signs in with the login that
        owns Downtify's playlists. ``False`` when that fails, e.g. on a
        Navidrome too old to take playlist pictures."""

        try:
            login = httpx.post(
                f'{self.base_url}/auth/login',
                json={'username': self.username, 'password': self.password},
                timeout=self.timeout,
                follow_redirects=True,
            )
            login.raise_for_status()
            token = str((login.json() or {}).get('token') or '')
            if not token:
                return False
            resp = httpx.post(
                f'{self.base_url}/api/playlist/{playlist_id}/image',
                headers={'x-nd-authorization': f'Bearer {token}'},
                files={'image': ('cover.jpg', image, 'image/jpeg')},
                timeout=self.timeout,
                follow_redirects=True,
            )
            resp.raise_for_status()
        except (httpx.HTTPError, ValueError) as exc:
            logger.info(
                'navidrome: playlist picture not uploaded id={} err={}',
                playlist_id,
                exc,
            )
            return False
        return True


#: The picture last given to each of Downtify's Navidrome playlists
#: (playlist id -> SHA-256 of the image), so a sync uploads it only when
#: it is new or changed. Empty after a restart: the next sync of each
#: playlist uploads its picture once.
_playlist_pictures: dict[str, str] = {}


def _give_playlist_picture(
    client: NavidromeClient, playlist_id: str, cover: Optional[Path]
) -> None:
    """Upload *cover* (the picture saved beside the playlist's M3U) to
    Downtify's Navidrome playlist *playlist_id* when it changed."""

    if cover is None or not playlist_id:
        return
    try:
        image = cover.read_bytes()
    except OSError:
        return
    if not image:
        return
    digest = hashlib.sha256(image).hexdigest()
    if _playlist_pictures.get(playlist_id) == digest:
        return
    if client._set_playlist_image(playlist_id, image):
        _playlist_pictures[playlist_id] = digest
        logger.info('navidrome: playlist picture set id={}', playlist_id)


def played_and_starred(
    client: NavidromeClient, *, max_albums: int = 1000
) -> dict[str, Any]:
    """What *client*'s account listens to: ``{albums, starred}``.

    ``albums`` are its most played (``getAlbumList2`` *frequent*, 500
    at a time, up to *max_albums*) as ``{artist, plays, played}``,
    ``played`` the last time one was (ISO, may be ``''``); ``starred``
    its starred songs (``getStarred2``) as ``{artist}``. Subsonic only
    tells the signed-in account's own plays and stars.
    """

    albums: list[dict[str, Any]] = []
    offset = 0
    while offset < max_albums:
        body = client._request(
            'getAlbumList2',
            {'type': 'frequent', 'size': 500, 'offset': offset},
        )
        root = body.get('albumList2') if isinstance(body, dict) else None
        batch = client._as_list(
            root.get('album') if isinstance(root, dict) else None
        )
        for album in batch:
            try:
                plays = int(album.get('playCount') or 0)
            except (TypeError, ValueError):
                plays = 0
            if plays > 0:
                albums.append({
                    'artist': str(album.get('artist') or ''),
                    'plays': plays,
                    'played': str(album.get('played') or ''),
                })
        if len(batch) < 500:
            break
        offset += 500
    body = client._request('getStarred2')
    root = body.get('starred2') if isinstance(body, dict) else None
    starred = [
        {'artist': str(song.get('artist') or '')}
        for song in client._as_list(
            root.get('song') if isinstance(root, dict) else None
        )
    ]
    return {'albums': albums, 'starred': starred}


def _song_label(song: dict[str, Any]) -> str:
    tags_row = dict(song)
    title, artists = _library_tags(song)
    if title:
        tags_row['name'] = title
    if artists:
        tags_row['artists'] = artists
    tags_row['library_from_tags'] = bool(title)
    return spotify_file_tag_mismatch_label(tags_row)


def _songs_for_playlist_sync(
    playlist_name: str,
    songs: list[dict[str, Any]],
    *,
    delete_mismatches: Optional[TagMismatchDeleteContext] = None,
) -> list[dict[str, Any]]:
    """Drop rows whose on-disk path clearly does not match track metadata."""

    kept: list[dict[str, Any]] = []
    for song in songs:
        if spotify_aligns_with_file_tags(song):
            kept.append(song)
            continue
        fn = str(song.get('filename') or '').strip()
        label = spotify_file_tag_mismatch_label(song)
        if delete_mismatches is not None and delete_if_spotify_tag_mismatch(
            song,
            delete_mismatches,
            playlist_name=playlist_name,
        ):
            continue
        logger.info(
            'navidrome: skip sync for {}; Spotify does not match file tags',
            f'{label} ({fn})' if fn else label,
        )
    return kept


def _scan_wait_budget(cfg: dict[str, Any], track_count: int) -> int:
    """Seconds to wait for Navidrome scan; scales slightly with playlist size."""

    base = int(cfg['scan_wait_seconds'])
    return min(900, max(base, 30 + track_count * 2))


def enrich_song_from_library_file(
    song: dict[str, Any],
    download_dir: Path,
    slskd_dir: Optional[Path],
    *,
    extra_dirs: Optional[Sequence[Path]] = None,
) -> dict[str, Any]:
    """Attach on-disk path metadata (mutagen tags) for Navidrome matching.

    *extra_dirs* are the Existing music folders, for ``ext/…`` paths."""

    row = snapshot_spotify_metadata(song)
    filename = str(row.get('filename') or '').strip()
    if not filename:
        return row
    path = locate_library_file(filename, download_dir, slskd_dir, extra_dirs)
    if path is None:
        return row
    meta = read_audio_metadata(path)
    if meta.get('title'):
        row['name'] = meta['title']
        row['library_from_tags'] = True
    if meta.get('artists'):
        row['artists'] = meta['artists']
        row['library_from_tags'] = True
    return row


def resolve_navidrome_song_id(
    client: NavidromeClient,
    song: dict[str, Any],
    index: Optional[NavidromeIndex] = None,
    *,
    download_dir: Optional[Path] = None,
    slskd_dir: Optional[Path] = None,
) -> tuple[Optional[str], bool]:
    """Return ``(navidrome song id, from_cache)``."""

    filename = str(song.get('filename') or '').strip()
    full_path: Optional[Path] = None
    if filename and download_dir is not None:
        full_path = locate_library_file(filename, download_dir, slskd_dir)

    if index is not None:
        cached = index.lookup_song(song, full_path=full_path)
        if cached:
            return cached, True
    sid = client.search_song_id(song)
    if sid and index is not None and filename:
        index.store(
            filename,
            sid,
            spotify_track_id=normalize_spotify_track_id(song),
            full_path=full_path,
        )
    return sid, False


def cache_navidrome_song_id(
    settings: dict[str, Any],
    song: dict[str, Any],
    filename: str,
    index: Optional[NavidromeIndex],
    *,
    download_dir: Optional[Path] = None,
    slskd_dir: Optional[Path] = None,
) -> None:
    """Resolve and store Navidrome id after a successful download."""

    if index is None or not _effective_navidrome_settings(settings).get(
        'enabled'
    ):
        return
    row = dict(song)
    row['filename'] = filename
    if download_dir is not None:
        row = enrich_song_from_library_file(row, download_dir, slskd_dir)
    client = NavidromeClient(_effective_navidrome_settings(settings))
    if not client.configured() or not client.ping():
        return
    resolve_navidrome_song_id(
        client, row, index, download_dir=download_dir, slskd_dir=slskd_dir
    )


def _match_songs_in_library(
    client: NavidromeClient,
    songs: list[dict[str, Any]],
    index: Optional[NavidromeIndex] = None,
    *,
    download_dir: Optional[Path] = None,
    slskd_dir: Optional[Path] = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    song_ids: list[str] = []
    unmatched: list[dict[str, Any]] = []
    cached = 0
    for song in songs:
        sid, from_cache = resolve_navidrome_song_id(
            client,
            song,
            index,
            download_dir=download_dir,
            slskd_dir=slskd_dir,
        )
        if sid:
            song_ids.append(sid)
            if from_cache:
                cached += 1
        else:
            unmatched.append(song)
    if index is not None and songs:
        logger.info(
            'navidrome: resolved {}/{} track(s) ({} from cache)',
            len(song_ids),
            len(songs),
            cached,
        )
    return song_ids, unmatched


def someone_listening(client: NavidromeClient) -> bool:
    """Whether any Navidrome client is playing. A failed check counts as
    nobody, so scans are never held by an error."""

    try:
        return bool(client.now_playing())
    except Exception as exc:
        logger.info('navidrome: now-playing check failed err={}', exc)
        return False


class IdleScan:
    """One Navidrome scan held until nobody is listening.

    With ``scan_when_idle`` on, a scan Downtify would start while a
    Navidrome client is playing is handed here instead: requests are
    merged into one (full if any asked for full), and a background
    thread checks every :attr:`poll_seconds` and starts it once nothing
    is playing. Nothing else waits for it - the playlist sync that asked
    goes on without a fresh scan.
    """

    poll_seconds = 60

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: Optional[tuple[NavidromeClient, bool]] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def pending(self) -> bool:
        return self._pending is not None

    def request(self, client: NavidromeClient, *, full: bool) -> None:
        with self._lock:
            if self._pending is not None:
                full = full or self._pending[1]
            self._pending = (client, full)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run, name='navidrome-idle-scan', daemon=True
                )
                self._thread.start()

    def run_once(self) -> bool:
        """Start the held scan if nobody is listening; returns whether
        one is still held."""

        with self._lock:
            held = self._pending
        if held is None:
            return False
        client, full = held
        if someone_listening(client):
            return True
        with self._lock:
            if self._pending is held:
                self._pending = None
        try:
            client.start_scan(full=full)
            logger.info('navidrome: nobody listening; held scan started')
        except Exception as exc:
            logger.info('navidrome: held scan failed err={}', exc)
        return self.pending

    def _run(self) -> None:
        while True:
            time.sleep(self.poll_seconds)
            if not self.run_once():
                return


idle_scan = IdleScan()


def _trigger_library_scan(
    client: NavidromeClient,
    cfg: dict[str, Any],
    track_count: int,
) -> bool:
    """Start Navidrome scan and block until idle or timeout. Returns scan
    finished. With ``scan_when_idle`` on and a client playing, the scan
    is held (:class:`IdleScan`) and ``False`` returned at once."""

    if cfg.get('scan_when_idle') and someone_listening(client):
        logger.info(
            'navidrome: someone is listening; library scan held until '
            'playback stops'
        )
        idle_scan.request(client, full=bool(cfg.get('scan_full')))
        return False
    wait_seconds = _scan_wait_budget(cfg, track_count)
    mode = 'full' if cfg.get('scan_full') else 'incremental'
    logger.info(
        'navidrome: starting {} library scan before playlist sync '
        '(up to {}s, {} tracks)',
        mode,
        wait_seconds,
        track_count,
    )
    client.start_scan(full=bool(cfg.get('scan_full')))
    if client.wait_scan_complete(wait_seconds):
        logger.info('navidrome: library scan finished')
        return True
    return False


def _library_dirs_from_settings(
    settings: dict[str, Any],
    download_dir: Optional[Path] = None,
) -> tuple[Path, Optional[Path]]:
    slskd_raw = settings.get('slskd')
    slskd_dir: Optional[Path] = None
    if isinstance(slskd_raw, dict):
        source = str(slskd_raw.get('source_dir') or '').strip()
        if source:
            slskd_dir = Path(source)
    dl = download_dir
    if dl is None and isinstance(slskd_raw, dict):
        raw_dl = str(slskd_raw.get('download_dir') or '').strip()
        if raw_dl:
            dl = Path(raw_dl)
    if dl is None:
        dl = Path('/downloads')
    return Path(dl), slskd_dir


def remove_own_playlist_copies(client: NavidromeClient, name: str) -> int:
    """Delete the playlists Downtify created for *name* through the API.

    Only the Downtify login's own playlists carrying Downtify's comment
    are touched - never one Navidrome imported or a user made. Names are
    compared the way the M3U file is named, so ``Chill: Vibes`` also
    finds the copy for ``Chill Vibes.m3u``.
    """

    want = playlist_key(name)
    removed = 0
    try:
        playlists = client.list_playlists()
    except Exception as exc:
        logger.info('navidrome: could not list playlists err={}', exc)
        return 0
    for playlist in playlists:
        if (
            playlist_key(str(playlist.get('name') or '')) != want
            or not made_by_downtify(playlist)
            or str(playlist.get('owner') or '') != client.username
        ):
            continue
        try:
            client.delete_playlist(str(playlist.get('id') or ''))
            removed += 1
        except Exception as exc:
            logger.info(
                'navidrome: could not remove playlist id={} err={}',
                playlist.get('id'),
                exc,
            )
    return removed


def follow_playlist_rename(
    old_name: str,
    new_name: str,
    settings: dict[str, Any],
    *,
    old_m3u: str = '',
) -> dict[str, int]:
    """Carry a playlist renamed on its source over to Navidrome.

    Downtify's own copy (made through the API) keeps its id and gets
    the new name, so players that pinned it keep it. An import of the
    old M3U (*old_m3u*, relative to the downloads folder) is deleted:
    the M3U now has the new name, which Navidrome imports on its next
    scan, and an import whose file is gone stays in Navidrome forever.
    ``{renamed, removed}`` counts; zeros when Navidrome is off or away.
    """

    done = {'renamed': 0, 'removed': 0}
    cfg = _effective_navidrome_settings(settings)
    if not cfg.get('enabled'):
        return done
    client = NavidromeClient(cfg)
    if not client.configured() or not client.ping():
        return done
    want = playlist_key(old_name)
    try:
        own = client.list_playlists()
    except Exception as exc:
        logger.info('navidrome: could not list playlists err={}', exc)
        own = []
    for playlist in own:
        if (
            playlist_key(str(playlist.get('name') or '')) != want
            or not made_by_downtify(playlist)
            or str(playlist.get('owner') or '') != client.username
        ):
            continue
        try:
            client.rename_playlist(str(playlist.get('id') or ''), new_name)
            done['renamed'] += 1
        except Exception as exc:
            logger.info(
                'navidrome: could not rename playlist id={} err={}',
                playlist.get('id'),
                exc,
            )
    tail = '/' + str(old_m3u or '').strip().replace('\\', '/').lstrip('/')
    if tail == '/':
        return done
    imported = client.native_playlists()
    for playlist in imported or []:
        path = str(playlist.get('path') or '').replace('\\', '/')
        if not path.endswith(tail) or (
            playlist_key(str(playlist.get('name') or '')) != want
        ):
            continue
        try:
            client.delete_playlist(str(playlist.get('id') or ''), admin=True)
            done['removed'] += 1
        except Exception as exc:
            logger.info(
                'navidrome: could not remove import {} err={}', path, exc
            )
    logger.info(
        'navidrome: {!r} is now {!r} ({} renamed, {} old import removed)',
        old_name,
        new_name,
        done['renamed'],
        done['removed'],
    )
    return done


def remove_navidrome_playlist_by_name(
    playlist_name: str,
    settings: dict[str, Any],
) -> int:
    """Delete Navidrome playlist(s) matching *playlist_name*. Returns count removed."""

    cfg = _effective_navidrome_settings(settings)
    if not cfg.get('enabled'):
        return 0
    client = NavidromeClient(cfg)
    if not client.configured() or not client.ping():
        return 0
    removed = 0
    for playlist_id in client.find_playlist_ids_by_name(playlist_name):
        try:
            client.delete_playlist(playlist_id)
            removed += 1
            logger.info(
                'navidrome: removed playlist id={} name={!r}',
                playlist_id,
                playlist_name,
            )
        except Exception as exc:
            logger.info(
                'navidrome: could not remove playlist id={} name={!r} err={}',
                playlist_id,
                playlist_name,
                exc,
            )
    return removed


def sync_playlist_to_navidrome(  # noqa: PLR0914
    playlist_name: str,
    songs: list[dict[str, Any]],
    settings: dict[str, Any],
    *,
    navidrome_index: Optional[NavidromeIndex] = None,
    download_dir: Optional[Path] = None,
    comment: str = 'Synced from Spotify via Downtify',
    trigger_scan: Optional[bool] = None,
    delete_tag_mismatches: Optional[TagMismatchDeleteContext] = None,
    cover: Optional[Path] = None,
) -> Optional[PlaylistSyncResult]:
    """Match *songs* in Navidrome and create/replace a server playlist.

    *trigger_scan*: when ``None``, use ``scan_after_download`` from settings
    (typical after new downloads). Pass ``False`` after deletes or path fixes
    when files were removed, not added.

    *cover*: the picture saved beside the playlist's M3U, given to the
    playlist Downtify makes so Navidrome doesn't show a mosaic of its
    songs' covers instead (one Navidrome imports from the M3U finds the
    picture by itself).
    """
    cfg = _effective_navidrome_settings(settings)
    if not cfg.get('enabled'):
        return None
    client = NavidromeClient(cfg)
    if not client.configured():
        logger.info('navidrome: missing url/username/password')
        return None
    if not client.ping():
        logger.info('navidrome: server unreachable url={!r}', cfg.get('url'))
        return None
    if not songs:
        return None

    incoming = len(songs)
    songs = _songs_for_playlist_sync(
        playlist_name,
        songs,
        delete_mismatches=delete_tag_mismatches,
    )
    if len(songs) < incoming:
        action = (
            'deleted or excluded'
            if delete_tag_mismatches is not None
            else 'excluded'
        )
        logger.info(
            'navidrome: {} {} of {} track(s) from sync for playlist={!r} '
            '(Spotify/file tag mismatch)',
            action,
            incoming - len(songs),
            incoming,
            playlist_name,
        )
    if not songs:
        return None

    scanned = False
    scan_complete = False
    do_scan = (
        bool(cfg.get('scan_after_download'))
        if trigger_scan is None
        else bool(trigger_scan)
    )
    if do_scan:
        try:
            scanned = True
            scan_complete = _trigger_library_scan(client, cfg, len(songs))
        except Exception as exc:
            logger.info('navidrome: library scan failed err={}', exc)

    if cfg.get('m3u_import') and settings.get('generate_m3u', True):
        # Navidrome builds this playlist itself from the M3U (and its
        # cover) on the scan above; a playlist of Downtify's own would
        # only show up next to it as a duplicate.
        removed = remove_own_playlist_copies(client, playlist_name)
        logger.info(
            'navidrome: {!r} is imported from its M3U by Navidrome; no API '
            'playlist created ({} earlier copy removed)',
            playlist_name,
            removed,
        )
        return PlaylistSyncResult(
            '', playlist_name, 0, len(songs), scanned, scan_complete
        )

    dl_dir, slskd_dir = _library_dirs_from_settings(settings, download_dir)
    song_ids, pending = _match_songs_in_library(
        client,
        songs,
        navidrome_index,
        download_dir=dl_dir,
        slskd_dir=slskd_dir,
    )
    retry_seconds = int(cfg.get('scan_retry_seconds') or 0)
    if pending and scanned and retry_seconds > 0:
        logger.info(
            'navidrome: {} track(s) not indexed yet; retrying match in {}s',
            len(pending),
            retry_seconds,
        )
        time.sleep(retry_seconds)
        extra_ids, pending = _match_songs_in_library(
            client,
            pending,
            navidrome_index,
            download_dir=dl_dir,
            slskd_dir=slskd_dir,
        )
        song_ids.extend(extra_ids)

    total = len(songs)
    matched = len(song_ids)
    if pending:
        labels = [_song_label(s) for s in pending]
        logger.info(
            'navidrome: {} track(s) not in library index for playlist={!r}: {}',
            len(pending),
            playlist_name,
            '; '.join(labels[:12]) + ('; ...' if len(labels) > 12 else ''),
        )
    if matched == 0:
        logger.info(
            'navidrome: no tracks matched library for playlist={!r} total={}',
            playlist_name,
            total,
        )
        return PlaylistSyncResult(
            '', playlist_name, 0, total, scanned, scan_complete
        )

    existing_ids = client.find_playlist_ids_by_name(playlist_name)
    try:
        if existing_ids:
            playlist_id = existing_ids[0]
            for duplicate_id in existing_ids[1:]:
                try:
                    client.delete_playlist(duplicate_id)
                    logger.info(
                        'navidrome: removed duplicate playlist id={} name={!r}',
                        duplicate_id,
                        playlist_name,
                    )
                except Exception as exc:
                    logger.info(
                        'navidrome: could not remove duplicate playlist id={} err={}',
                        duplicate_id,
                        exc,
                    )
            playlist_id = client.replace_playlist(
                playlist_id, playlist_name, song_ids
            )
            logger.info(
                'navidrome: updated existing playlist id={} name={!r}',
                playlist_id,
                playlist_name,
            )
        else:
            playlist_id = client.create_playlist(playlist_name, song_ids)
            logger.info(
                'navidrome: created playlist id={} name={!r}',
                playlist_id,
                playlist_name,
            )
        client.update_playlist_meta(
            playlist_id,
            comment=comment,
            public=bool(cfg.get('public_playlist')),
        )
        _give_playlist_picture(client, playlist_id, cover)
    except Exception as exc:
        logger.info(
            'navidrome: playlist create failed name={!r} matched={}/{} err={}',
            playlist_name,
            matched,
            total,
            exc,
        )
        return PlaylistSyncResult(
            '', playlist_name, matched, total, scanned, scan_complete
        )

    logger.info(
        'navidrome: playlist synced name={!r} id={} matched={}/{} scan_complete={}',
        playlist_name,
        playlist_id,
        matched,
        total,
        scan_complete,
    )
    return PlaylistSyncResult(
        playlist_id, playlist_name, matched, total, scanned, scan_complete
    )


def listening_client(settings: dict[str, Any]) -> Optional[NavidromeClient]:
    """A client signed in as the Navidrome account in Settings, or
    ``None`` when Navidrome isn't set up."""

    cfg = _effective_navidrome_settings(settings or {})
    if not cfg.get('enabled'):
        return None
    client = NavidromeClient(cfg)
    return client if client.configured() else None


def song_listening(client: NavidromeClient, song_id: str) -> dict[str, Any]:
    """``{plays, starred, rating}`` of one Navidrome song, for the
    signed-in account (``getSong``: Subsonic only tells one's own).
    Raises on any failure - the caller can't tell "never played" then."""

    body = client._request('getSong', {'id': song_id})
    song = body.get('song') if isinstance(body, dict) else None
    if not isinstance(song, dict):
        raise ValueError('Navidrome sent no song')
    try:
        plays = int(song.get('playCount') or 0)
    except (TypeError, ValueError):
        plays = 0
    try:
        rating = int(song.get('userRating') or 0)
    except (TypeError, ValueError):
        rating = 0
    return {
        'plays': max(0, plays),
        'starred': bool(song.get('starred')),
        'rating': max(0, rating),
    }
