"""Hold YouTube downloads while the YouTube cookies are signed out.

Explicit songs are only served to a signed-in adult account. With
signed-out cookies YouTube Music and YouTube hand out the clean edit -
swear words beeped or muted - so a song downloaded then is the wrong
version. While :data:`hold` is held (setting
``youtube_pause_when_signed_out``, on by default, and a cookies file
whose health is :data:`HELD_STATES`), the downloader skips its YouTube
sources; a song no other source has is *parked*: it keeps its place in
the saved queue but leaves its download slot, and is not a failure.
slskd, Deemix and SoundCloud keep downloading.

The cookie health (``cookie_refresh._set_health``) calls back on every
change; when the hold ends, the parked songs are downloaded again
(``downtify.services.downloads.resume_youtube_parked``).
"""

from __future__ import annotations

import threading
from typing import Any, Optional

#: Cookie health states that hold YouTube downloads. ``error`` (the
#: check itself failed) and ``unknown`` (not checked yet) never do.
HELD_STATES = frozenset({'signed_out', 'no_account'})

HELD = 'held'
RELEASED = 'released'


class YouTubeHeldError(RuntimeError):
    """The song needs YouTube, and YouTube downloads are held."""

    def __init__(self, message: str = '') -> None:
        super().__init__(
            message
            or 'Waiting for YouTube cookies: they are signed out. Upload '
            'a fresh cookies.txt in Settings > Audio sources > YouTube '
            'cookies.'
        )


def is_held(
    enabled: bool,
    has_cookies: bool,
    cookie_state: Optional[str],
    *,
    waiting_first_check: bool = False,
) -> bool:
    """Whether YouTube downloads wait: the switch is on, a cookies file
    is set up and its health says signed out (or no account) - or, with
    *waiting_first_check*, nobody checked it yet (``unknown`` after a
    restart or an upload, until the keep-alive's first look)."""

    if not (enabled and has_cookies):
        return False
    if cookie_state in HELD_STATES:
        return True
    return bool(waiting_first_check and cookie_state == 'unknown')


class YouTubeHold:
    """The process-wide hold and the songs parked behind it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._held = False
        self._parked: dict[str, dict[str, Any]] = {}
        #: The pause was announced (signed out), so its end is too; a
        #: quiet hold while the cookies wait for their first check isn't.
        self.announced = False

    @property
    def held(self) -> bool:
        return self._held

    @property
    def parked_count(self) -> int:
        with self._lock:
            return len(self._parked)

    def update(
        self,
        enabled: bool,
        has_cookies: bool,
        cookie_state: Optional[str],
        *,
        waiting_first_check: bool = False,
    ) -> Optional[str]:
        """Work the hold out again; :data:`HELD` or :data:`RELEASED` when
        it changed, else ``None``."""

        if enabled and has_cookies and cookie_state == 'error':
            # A failed check (a network blip) says nothing about the
            # sign-in: the hold stays as it is.
            return None
        now = is_held(
            enabled,
            has_cookies,
            cookie_state,
            waiting_first_check=waiting_first_check,
        )
        with self._lock:
            if now == self._held:
                return None
            self._held = now
        return HELD if now else RELEASED

    def park(self, song_id: str, rerun: dict[str, Any]) -> None:
        """Remember *song_id* and how to download it again (the keyword
        arguments ``run_download`` needs)."""

        with self._lock:
            self._parked[song_id] = rerun

    def forget(self, song_id: str) -> None:
        with self._lock:
            self._parked.pop(song_id, None)

    def take_parked(self) -> list[tuple[str, dict[str, Any]]]:
        """Every parked song, oldest first; the list is emptied."""

        with self._lock:
            taken = list(self._parked.items())
            self._parked.clear()
        return taken

    def reset(self) -> None:
        """Back to the start (tests)."""

        with self._lock:
            self._held = False
            self._parked.clear()
            self.announced = False


hold = YouTubeHold()
