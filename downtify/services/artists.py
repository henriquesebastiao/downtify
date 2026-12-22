"""Artist profile helpers shared by the download flow and the artist routes."""

from __future__ import annotations

from pathlib import Path
from typing import (
    Any,
)

from downtify.discovery import artist_profile
from downtify.library.catalog import listing_for_request
from downtify.monitor import artist_tally
from downtify.monitor.core import KIND_ARTIST, artist_watch_files
from downtify.services import state as app_state
from downtify.services.state import state


def artist_profile_download_dir() -> Path:
    return (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )


def artist_image_kinds_to_save(settings: dict[str, Any]) -> tuple[str, ...]:
    """Which of an artist's photo/banner Downtify may save on its own,
    per the user's ``download_cover_art_artist``/``..._banner`` settings.
    Only automatic saving is gated by them - the artist-art picker is
    always available and saves whatever the user picks."""

    return tuple(
        kind
        for kind, key in (
            (artist_profile.KIND_PHOTO, 'download_cover_art_artist'),
            (artist_profile.KIND_BANNER, 'download_cover_art_artist_banner'),
        )
        if settings.get(key)
    )


def count_library_artists() -> dict[str, Any]:
    """What :data:`downtify.monitor.artist_tally.tally` keeps, from the
    saved library listing and every account's artist watches: ``{artists:
    tally_artists' rows, filed_under: {watch id: artist key}}`` (the ids
    as text, as they come back from its file)."""

    entries = listing_for_request(app_state.library_context())
    filed: dict[int, str] = {}
    db = state.monitor_db
    if db is not None:
        filed = artist_tally.filed_under(
            entries,
            {
                w.id: w.name
                for w in db.list_playlists()
                if w.kind == KIND_ARTIST
            },
            artist_watch_files(db),
        )
    return {
        'artists': artist_tally.tally_artists(entries),
        'filed_under': {str(watch_id): key for watch_id, key in filed.items()},
    }


def ui_language() -> str:
    """The language the web UI is shown in (see ``ui_language`` in
    ``DEFAULT_SETTINGS``), or ``en`` while no page has said."""

    return str(state.settings.get('ui_language') or '') or 'en'
