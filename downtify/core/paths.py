"""Where the server keeps things, from the environment.

Read them as ``paths.DOWNLOAD_DIR`` (not ``from ... import``) so a
test can point them elsewhere with ``monkeypatch.setattr``.
"""

from __future__ import annotations

import os
from pathlib import Path

from load_dotenv import load_dotenv

# A .env next to the server fills in what the environment leaves
# unset, before anything below reads it.
load_dotenv()

DOWNLOAD_DIR = Path(os.getenv('DOWNLOAD_DIR', '/downloads'))
DATABASE_DIR = Path(os.getenv('DATABASE_DIR', '/data'))
#: yt-dlp downloads, converts and tags here (``in-progress/``) and moves
#: a finished song into the library through ``completed/``; outside the
#: music folder so nothing half-done is ever in the library.
YTDLP_DIR = Path(os.getenv('YTDLP_DIR') or DATABASE_DIR / 'ytdlp')
WEB_GUI_LOCATION = os.getenv('WEB_GUI_LOCATION', '/downtify/frontend/dist')
