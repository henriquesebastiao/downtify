"""Listens the players report, added to the account's play history.

``POST /api/discover/listens`` counts a listen for Discover; every listen
it counts also goes into the account's play history (the Stats page,
:mod:`downtify.player.play_history`) through :func:`note_play`, with the
song's title, album, genre and length taken from the library when the
report names a library file or track.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from loguru import logger

from downtify.library.catalog import list_entries_for_stored_paths
from downtify.player.play_history import clean_play_id, play_row
from downtify.services import state as app_state


def library_row_for_file(file: Any) -> Optional[dict[str, Any]]:
    """The ``/tracks`` row of the library file a player names, or
    ``None`` (not text, too long, not a library audio file)."""

    if not isinstance(file, str) or not file.strip() or len(file) > 4096:
        return None
    rows = list_entries_for_stored_paths(app_state.library_context(), [file])
    return rows[0] if rows else None


def note_play(
    payload: dict[str, Any],
    artist: str,
    library_row: Optional[dict[str, Any]],
    when: Optional[datetime],
    play_id: str,
    user_id: int,
) -> None:
    """Add a listen Discover just counted to the account's play history
    (see :mod:`downtify.player.play_history`). The song's title, album,
    genre and length come from the library when the report names a
    library file (``file``) or track (``track_id``), else from the report
    itself; a field of the wrong type is ignored. Best effort: never
    fails the listen it runs next to."""

    history = app_state.state.play_history
    if history is None or not user_id:
        return
    try:
        song = library_row or library_row_for_file(payload.get('file'))

        def field(name: str) -> Any:
            return (song or {}).get(name) or payload.get(name)

        history.record(
            user_id,
            play_row(
                artist=artist,
                title=field('title'),
                album=field('album'),
                genre=field('genre'),
                seconds=field('duration'),
            ),
            when,
            clean_play_id(play_id),
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Could not add a listen to the play history of user {}', user_id
        )
