"""How every YouTube request through yt-dlp is set up: which player
clients it asks, the challenge solver, and the Deno it runs.

Downloads, the player's streams and the updater's test all take their
options from here, so the test checks what downloads really do (it used
to test yt-dlp's own defaults while downloads used Downtify's list, and
passed while every download failed).

Two choices the self-repair (:mod:`downtify.sources.ytdlp.update`) can
save in ``<data>/ytdlp.json`` change what is asked:

- ``player_clients: 'ytdlp'`` - leave the player clients to yt-dlp. A new
  yt-dlp brings new defaults when YouTube changes; Downtify's own list
  (below) overrides them, so a fix there never reached downloads. It is
  saved when Downtify's list fails the test and yt-dlp's own passes.
- ``deno: {version, path}`` - a newer Deno than the image's, installed
  because yt-dlp asked for one.

``DOWNTIFY_YT_PLAYER_CLIENTS`` still wins over both.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from downtify.sources.ytdlp import boot as ytdlp_boot

#: Order matters: yt-dlp asks every client below and downloads the best
#: format any of them offers. See downtify/downloads/downloader.py for why
#: each one is here.
DEFAULT_PLAYER_CLIENTS = (
    'tv_samsung',
    'visionos',
    'ios',
    'android',
    'web_embedded',
    'mweb',
    'web',
    'tv',
)

#: ``player_clients`` values in the saved state.
OWN_CLIENTS = 'downtify'
YTDLP_CLIENTS = 'ytdlp'

_base: dict[str, Optional[Path]] = {'path': None}
_cache: dict[str, Any] = {'key': None, 'state': {}}


def configure(base: Optional[Path]) -> None:
    """Read the saved choices from *base* (the data folder)."""

    _base['path'] = Path(base) if base is not None else None
    _cache['key'] = None


def _state() -> dict[str, Any]:
    base = _base['path'] or ytdlp_boot.data_dir()
    path = base / ytdlp_boot.STATE_FILE
    try:
        stat = path.stat()
        key = (str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        key = (str(path), None, None)
    if key != _cache['key']:
        _cache['key'] = key
        _cache['state'] = ytdlp_boot.read_state(base)
    return _cache['state']


def configured_player_clients() -> list[str]:
    """``DOWNTIFY_YT_PLAYER_CLIENTS``, else Downtify's own list."""

    raw = os.getenv('DOWNTIFY_YT_PLAYER_CLIENTS', '').strip()
    if raw:
        clients = [c.strip() for c in raw.split(',') if c.strip()]
        if clients:
            return clients
    return list(DEFAULT_PLAYER_CLIENTS)


def clients_choice() -> str:
    """:data:`YTDLP_CLIENTS` when the self-repair moved to yt-dlp's own
    player clients (and no environment variable overrides it)."""

    if os.getenv('DOWNTIFY_YT_PLAYER_CLIENTS', '').strip():
        return OWN_CLIENTS
    if _state().get('player_clients') == YTDLP_CLIENTS:
        return YTDLP_CLIENTS
    return OWN_CLIENTS


def player_clients(choice: Optional[str] = None) -> Optional[list[str]]:
    """The player clients to ask; ``None`` leaves them to yt-dlp."""

    choice = choice or clients_choice()
    if choice == YTDLP_CLIENTS:
        return None
    return configured_player_clients()


def saved_deno() -> Optional[str]:
    """The Deno the self-repair installed, when it is still there."""

    deno = _state().get('deno')
    if not isinstance(deno, dict):
        return None
    path = deno.get('path')
    if isinstance(path, str) and path and os.path.isfile(path):
        return path
    return None


def youtube_options(
    *,
    choice: Optional[str] = None,
    deno: Optional[str] = None,
) -> dict[str, Any]:
    """The yt-dlp options every YouTube request gets.

    *choice* and *deno* override the saved ones (the updater's test tries
    them before saving them).
    """

    options: dict[str, Any] = {
        # `web`/`web_embedded` need the challenge solver; yt-dlp only
        # fetches it from GitHub when it has no copy of its own
        # (henriquesebastiao/downtify#247).
        'remote_components': ['ejs:github'],
    }
    clients = player_clients(choice)
    if clients:
        options['extractor_args'] = {'youtube': {'player_client': clients}}
    deno = deno or saved_deno()
    if deno:
        options['js_runtimes'] = {'deno': {'path': deno}}
    return options
