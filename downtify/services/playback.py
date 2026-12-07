"""A user's own players, for "Continue here" (``GET
/api/playback/sessions``) and remote control (``POST
/api/playback/command``).

The web player reports library songs by ``file``, the apps by
``track_id``: each song of the sessions gets both when the library sync
feed knows them, so any player can load what another one plays.
"""

from __future__ import annotations

from typing import Any, Optional

from downtify.services.state import state


def _songs(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    songs = [session['track'] for session in sessions]
    for session in sessions:
        if session.get('queue'):
            songs.extend(session['queue']['items'])
    return songs


def with_both_ids(
    sessions: list[dict[str, Any]], sync: Optional[Any] = None
) -> list[dict[str, Any]]:
    """Fill in the ``file`` of songs reported by ``track_id`` and the
    ``track_id`` of songs reported by ``file``, where *sync* (the
    library sync feed) knows them. Changes *sessions* in place."""

    sync = sync if sync is not None else state.library_sync
    if sync is None:
        return sessions
    songs = _songs(sessions)
    files = [
        s['file'] for s in songs if s.get('file') and not s.get('track_id')
    ]
    ids = [
        s['track_id'] for s in songs if s.get('track_id') and not s.get('file')
    ]
    by_path = sync.ids_for_paths(files) if files else {}
    by_id = sync.rows_for(ids) if ids else {}
    for song in songs:
        if song.get('file') and not song.get('track_id'):
            track_id = by_path.get(song['file'])
            if track_id:
                song['track_id'] = track_id
        elif song.get('track_id') and not song.get('file'):
            row = by_id.get(song['track_id']) or {}
            if row.get('file'):
                song['file'] = str(row['file'])
    return sessions


def queue_with_both_ids(
    queue: dict[str, Any], sync: Optional[Any] = None
) -> dict[str, Any]:
    """*queue* (``{items, index}``, as :func:`clean_queue` returns it)
    with both ids on its songs, like :func:`with_both_ids`. Changes it
    in place."""

    with_both_ids([{'track': {}, 'queue': queue}], sync)
    return queue
