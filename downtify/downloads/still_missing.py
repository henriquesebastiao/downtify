"""The Queue's "Still missing" list: every song that failed to download
and hasn't come in since, kept across restarts and page reloads.

Two saved lists feed it:

* ``watch_failures`` (:mod:`downtify.monitor.watch_history`): the songs a
  playlist or artist watch keeps failing on. A watch's download clears
  its row, whichever source the song finally came from.
* ``failed_downloads`` (:mod:`downtify.downloads.queue`): queue jobs that
  failed (a pasted link, an album, a CSV row...). Retrying one forgets it;
  it is saved again if it fails again.

A song that failed in both, or in several watches, shows once. A song
some watch holds a file for by now is left out: it isn't missing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Optional


@dataclass
class _Entry:
    song_id: str
    name: str = ''
    artists: str = ''
    error: str = ''
    attempts: int = 0
    first_failed_at: str = ''
    last_failed_at: str = ''
    watches: list[dict[str, Any]] = field(default_factory=list)
    song: Optional[dict[str, Any]] = None
    retrying: bool = False

    def saw(self, *, error: str, first: str, last: str, attempts: int) -> None:
        self.attempts += max(1, int(attempts or 1))
        if first and (
            not self.first_failed_at or first < self.first_failed_at
        ):
            self.first_failed_at = first
        if last and last >= self.last_failed_at:
            self.last_failed_at = last
            if error:
                self.error = error
        elif error and not self.error:
            self.error = error


def _artists(song: dict[str, Any]) -> str:
    artists = song.get('artists') or song.get('artist') or []
    if isinstance(artists, str):
        return artists
    return ', '.join(str(a) for a in artists if a)


def still_missing(
    watch_failures: Iterable[dict[str, Any]],
    watches: dict[int, dict[str, Any]],
    queue_failures: Iterable[Any],
    *,
    downloaded: Iterable[str] = (),
    running: Iterable[str] = (),
) -> list[dict[str, Any]]:
    """Merge the saved failures into one list, latest failure first.

    *watch_failures* are ``watch_failures`` rows with their
    ``playlist_id``; only those of a watch in *watches* (``{id: {id,
    name, kind}}``, the ones the asker may see) count. *queue_failures*
    are :class:`~downtify.downloads.queue.FailedDownload` rows the asker
    may see. *downloaded* are song ids some watch holds a file for (left
    out); *running* are song ids queued or downloading again right now
    (marked ``retrying``).
    """

    have = {str(sid) for sid in downloaded}
    busy = {str(sid) for sid in running}
    entries: dict[str, _Entry] = {}

    def entry(song_id: str) -> _Entry:
        found = entries.get(song_id)
        if found is None:
            found = entries[song_id] = _Entry(song_id=song_id)
        return found

    for row in watch_failures:
        song_id = str(row.get('track_id') or '')
        watch = watches.get(int(row.get('playlist_id') or 0))
        if not song_id or watch is None or song_id in have:
            continue
        item = entry(song_id)
        item.name = item.name or str(row.get('name') or '')
        item.artists = item.artists or str(row.get('artists') or '')
        item.saw(
            error=str(row.get('error') or ''),
            first=str(row.get('first_failed_at') or ''),
            last=str(row.get('last_failed_at') or ''),
            attempts=int(row.get('attempts') or 1),
        )
        if all(w['id'] != watch['id'] for w in item.watches):
            item.watches.append(dict(watch))

    for row in queue_failures:
        song_id = str(getattr(row, 'song_id', '') or '')
        if not song_id or song_id in have:
            continue
        song = dict(getattr(row, 'song', None) or {})
        item = entry(song_id)
        item.name = item.name or str(
            song.get('name') or song.get('title') or ''
        )
        item.artists = item.artists or _artists(song)
        failed_at = str(getattr(row, 'failed_at', '') or '')
        item.saw(
            error=str(getattr(row, 'message', '') or ''),
            first=failed_at,
            last=failed_at,
            attempts=1,
        )
        item.song = song

    for song_id, item in entries.items():
        item.retrying = song_id in busy

    ordered = sorted(
        entries.values(), key=lambda e: e.last_failed_at, reverse=True
    )
    return [
        {
            'song_id': e.song_id,
            'name': e.name,
            'artists': e.artists,
            'error': e.error,
            'attempts': e.attempts,
            'first_failed_at': e.first_failed_at,
            'last_failed_at': e.last_failed_at,
            'watches': e.watches,
            # Only a queue job carries the song: the Queue retries it as
            # it retries any failed job. A watch's song is tried again by
            # checking the watch.
            'song': e.song,
            'retrying': e.retrying,
        }
        for e in ordered
    ]
