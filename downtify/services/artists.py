"""Artist profile helpers shared by the download flow and the artist routes."""

from __future__ import annotations

from pathlib import Path
from typing import (
    Any,
)

from downtify.discovery import artist_profile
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


def ui_language() -> str:
    """The language the web UI is shown in (see ``ui_language`` in
    ``DEFAULT_SETTINGS``), or ``en`` while no page has said."""

    return str(state.settings.get('ui_language') or '') or 'en'
