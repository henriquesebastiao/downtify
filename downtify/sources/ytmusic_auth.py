"""YouTube Music lookups signed in with the uploaded cookies.txt.

The downloads have used the YouTube cookies for a long time, but the
YouTube Music lookups (albums, playlists, searches, artists) were always
made as a guest. A guest doesn't see Premium-only songs: an album lists
them without a video, so they quietly fell out of it (3 of 12 songs in
henriquesebastiao/downtify#761).

ytmusicapi signs in "as a browser" when it is given the request headers
of a signed-in tab: the ``cookie`` header, ``x-goog-authuser`` and an
``authorization`` header holding ``SAPISIDHASH``. The real hash is worked
out again for every request from the ``__Secure-3PAPISID`` cookie, so the
header only has to say which kind of sign-in it is. This module builds
those headers from a Netscape cookies.txt.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ytmusicapi.helpers import initialize_headers

from downtify.sources.ytdlp.cookies import load_jar

#: The cookie every signed-in request is signed with. Without it a cookie
#: jar can't sign anybody in, and the lookups stay a guest's.
SAPISID_COOKIE = '__Secure-3PAPISID'

#: Says "browser sign-in" to ytmusicapi; the hash itself is replaced on
#: every request (see the module docstring).
_AUTHORIZATION_PLACEHOLDER = 'SAPISIDHASH 0_0'


def _is_youtube_host(domain: str) -> bool:
    host = domain.lstrip('.').lower()
    return host == 'youtube.com' or host.endswith('.youtube.com')


def auth_headers(path: Path | str) -> Optional[dict[str, str]]:
    """ytmusicapi's browser sign-in headers from the cookies.txt at *path*.

    ``None`` when the file can't sign anybody in (unreadable, no YouTube
    cookies, or no :data:`SAPISID_COOKIE`): the lookups then stay a
    guest's, exactly as before.
    """

    jar = load_jar(path)
    cookies: dict[str, str] = {}
    # The broadest domain first, so a cookie music.youtube.com set for
    # itself wins over the same name set for all of .youtube.com.
    for (domain, _path, name), cookie in sorted(
        jar.items(), key=lambda item: len(item[0][0].lstrip('.'))
    ):
        if not _is_youtube_host(domain):
            continue
        if cookie.value is None or cookie.is_expired():
            continue
        cookies[name] = cookie.value
    if not cookies.get(SAPISID_COOKIE):
        return None
    headers = dict(initialize_headers())
    headers.update({
        'cookie': '; '.join(
            f'{name}={value}' for name, value in cookies.items()
        ),
        'x-goog-authuser': '0',
        'authorization': _AUTHORIZATION_PLACEHOLDER,
    })
    return headers


def signed_in_as(headers: Optional[dict[str, str]]) -> str:
    """Who *headers* sign in as: the :data:`SAPISID_COOKIE` value, or
    ``''`` for a guest. Only compared in memory, never logged."""

    if not headers:
        return ''
    for part in headers.get('cookie', '').split(';'):
        name, _, value = part.strip().partition('=')
        if name == SAPISID_COOKIE:
            return value
    return ''
