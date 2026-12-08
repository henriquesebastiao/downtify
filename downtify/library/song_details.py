"""Everything Downtify knows about one library file, in one place.

Issue #394 (item 3) asked for a per-song "details" view: working out why
one song is missing from a Navidrome playlist meant reading the SQLite
files and re-running ``search_song_id`` by hand. :func:`song_details`
answers from what is saved (fast, no network):

- the file: as stored, where it really is, whether it is there, size,
  format and its tags (title, artists, album, length, ISRC);
- its ids: the Spotify track the track index ties to it and the content
  key the other stores use;
- which audio source fetched it, and how many watches hold it;
- the Navidrome song id Downtify saved for it, and by what (content key,
  file name or Spotify id).

:func:`navidrome_check` asks Navidrome now (network, a few searches):
whether the saved id still exists, and the full match with every song
Navidrome offered and which tests each passed
(``NavidromeClient.explain_song_match``).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger

from downtify.downloads.file_providers import providers_for
from downtify.library.cache_keys import file_content_key
from downtify.library.catalog import LibraryContext, resolve_library_file
from downtify.library.metadata import read_audio_metadata
from downtify.monitor.watch_stats import holders_by_file, norm_path


@dataclass(slots=True)
class SongDetailsStores:
    """The stores :func:`song_details` reads (any may be missing)."""

    track_index: Any = None
    file_providers: Any = None
    monitor_db: Any = None
    navidrome_index: Any = None
    navidrome_enabled: bool = False


def _iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def _tags(full: Path) -> dict[str, Any]:
    try:
        meta = read_audio_metadata(full)
    except Exception:
        logger.opt(exception=True).debug('Could not read tags of {}', full)
        return {}
    keys = (
        'title',
        'artists',
        'album',
        'album_artist',
        'track_number',
        'year',
        'duration',
        'isrc',
        'codec',
        'bitrate',
        'sample_rate',
    )
    return {key: meta.get(key) for key in keys}


def saved_navidrome_id(
    stores: SongDetailsStores,
    file: str,
    full: Optional[Path],
    spotify_id: str,
) -> tuple[str, str]:
    """``(navidrome song id, what found it)`` from the saved index, the
    way playlist sync looks it up: content key, then the file name, then
    the Spotify id; ``('', '')`` when none."""

    index = stores.navidrome_index
    if index is None:
        return '', ''
    lookups: list[tuple[str, Callable[[], Optional[str]]]] = []
    if full is not None:
        lookups.append(('content_key', lambda: index.lookup_file(full)))
    lookups.append(('filename', lambda: index.lookup_filename(file)))
    if spotify_id:
        lookups.append((
            'spotify_id',
            lambda: index.lookup_spotify(spotify_id),
        ))
    for how, lookup in lookups:
        try:
            found = lookup()
        except Exception:
            logger.opt(exception=True).debug('Navidrome index lookup failed')
            continue
        if found:
            return str(found), how
    return '', ''


def song_details(
    file: str, ctx: LibraryContext, stores: SongDetailsStores
) -> Optional[dict[str, Any]]:
    """What is known about library file *file*; ``None`` when it isn't a
    library audio path at all."""

    stored = norm_path(file)
    if not stored:
        return None
    full = resolve_library_file(stored, ctx)
    exists = full is not None and full.is_file()
    info: dict[str, Any] = {
        'stored': stored,
        'path': str(full) if full is not None else '',
        'exists': exists,
        'size': 0,
        'modified': '',
    }
    tags: dict[str, Any] = {}
    content_key = ''
    if exists:
        stat = full.stat()
        info['size'] = stat.st_size
        info['modified'] = _iso(stat.st_mtime)
        tags = _tags(full)
        content_key = file_content_key(full) or ''

    spotify_id = ''
    if stores.track_index is not None:
        try:
            spotify_id = (
                stores.track_index.spotify_id_for_filename(stored) or ''
            )
        except Exception:
            logger.opt(exception=True).debug('Track index lookup failed')

    provider = providers_for(stores.file_providers, {stored: content_key}).get(
        stored, ''
    )

    watches = 0
    if stores.monitor_db is not None:
        holders = holders_by_file(
            stores.monitor_db.list_all_downloaded_tracks()
        )
        watches = len(holders.get(stored, ()))

    navidrome: dict[str, Any] = {'enabled': stores.navidrome_enabled}
    if stores.navidrome_enabled:
        song_id, how = saved_navidrome_id(
            stores, stored, full if exists else None, spotify_id
        )
        navidrome.update(saved_id=song_id, saved_by=how)

    return {
        'file': info,
        'tags': tags,
        'ids': {'spotify': spotify_id, 'content_key': content_key},
        'provider': provider,
        'watches': watches,
        'navidrome': navidrome,
    }


def song_for_matching(details: dict[str, Any]) -> dict[str, Any]:
    """The song playlist sync would look for in Navidrome: the file's
    name and its own tags (see ``enrich_song_from_library_file``)."""

    tags = details.get('tags') or {}
    title = str(tags.get('title') or '')
    artists = [str(a) for a in tags.get('artists') or [] if str(a).strip()]
    song: dict[str, Any] = {
        'filename': details['file']['stored'],
        'name': title,
        'artists': artists,
        'duration': int(tags.get('duration') or 0),
    }
    if title or artists:
        song['library_from_tags'] = True
    if details['ids'].get('spotify'):
        song['song_id'] = details['ids']['spotify']
    return song


def navidrome_check(client: Any, details: dict[str, Any]) -> dict[str, Any]:
    """Ask Navidrome now: whether the saved id is still a song there
    (``saved``) and how matching this file goes (``match``)."""

    saved: Optional[dict[str, Any]] = None
    saved_id = str((details.get('navidrome') or {}).get('saved_id') or '')
    if saved_id:
        try:
            body = client._request('getSong', {'id': saved_id})
            row = body.get('song') if isinstance(body, dict) else None
            saved = {
                'id': saved_id,
                'found': isinstance(row, dict),
                'title': str((row or {}).get('title') or ''),
                'artist': str((row or {}).get('artist') or ''),
                'path': str((row or {}).get('path') or ''),
            }
        except Exception:
            saved = {'id': saved_id, 'found': False}
    match = client.explain_song_match(song_for_matching(details))
    return {'saved': saved, 'match': match}
