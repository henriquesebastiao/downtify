"""Bigger copies of a playlist picture than its service lists.

Spotify and Deezer keep each picture in fixed sizes, and their pages
list only some of them:

* Spotify's editorial playlists ("Disney Hits", "Today's Top Hits",
  "This Is ...") list 64, 300 and 640 px (``ab67706f0000000{1,2,3}``),
  while the same address with ``...04`` is the picture at 1280 px.
* Spotify-made mixes and "This Is" covers (``pickasso`` pictures) come
  at 150, 320, 640 and 1280 px (``f00d``, ``deef``, ``cafe``,
  ``bada``); some pages list only the 320 px one.
* Deezer lists a playlist's picture at 1000 px at most, and serves it
  at 1200 px when asked.

:func:`larger_variants` gives those addresses, largest first. Nothing
guarantees one exists for every picture, so a caller tries them in
order and falls back to the address it was given.
"""

from __future__ import annotations

import re

_SPOTIFY_HOST = re.compile(
    r'^https?://(?:i\.scdn\.co|image-cdn-[a-z0-9]+\.spotifycdn\.com'
    r'|pickasso\.spotifycdn\.com|mosaic\.scdn\.co)/'
)
#: Editorial playlist pictures: 64 / 300 / 640 px listed, 1280 px not.
_EDITORIAL = re.compile(r'ab67706f0000000[1-4]')
EDITORIAL_LARGEST = 'ab67706f00000004'
#: Spotify-made pictures (mixes, "This Is"): 150 / 320 / 640 / 1280 px.
_MADE = re.compile(r'ab67c0de0000(?:f00d|deef|cafe|bada)')
MADE_LARGEST = 'ab67c0de0000bada'
#: Spotify's four-album mosaic of a playlist with no picture of its own.
_MOSAIC_SIZE = re.compile(r'^(https?://mosaic\.scdn\.co/)\d+/')

_DEEZER = re.compile(
    r'^(https?://(?:cdn-images\.dzcdn\.net|e-cdns-images\.dzcdn\.net)'
    r'/images/playlist/[0-9a-f]+/)\d+x\d+(-.*)$'
)
DEEZER_LARGEST = 1200


def larger_variants(url: str) -> list[str]:
    """Addresses of the picture at *url* in sizes bigger than (or the
    same as) the ones its service lists, largest first; never *url*
    itself. Empty for any other address."""

    if not url:
        return []
    out: list[str] = []
    if _SPOTIFY_HOST.match(url):
        if _EDITORIAL.search(url):
            out.append(_EDITORIAL.sub(EDITORIAL_LARGEST, url, count=1))
        elif _MADE.search(url):
            out.append(_MADE.sub(MADE_LARGEST, url, count=1))
        elif _MOSAIC_SIZE.match(url):
            out.append(_MOSAIC_SIZE.sub(r'\g<1>640/', url, count=1))
    else:
        found = _DEEZER.match(url)
        if found:
            out.append(
                f'{found.group(1)}{DEEZER_LARGEST}x{DEEZER_LARGEST}'
                f'{found.group(2)}'
            )
    return [candidate for candidate in out if candidate != url]


def picture_id(url: str) -> str:
    """*url* with its size left out: two addresses of the same picture
    at different sizes give the same id, a new picture a new one."""

    if not url:
        return ''
    if _SPOTIFY_HOST.match(url):
        url = _EDITORIAL.sub('ab67706f0000000*', url, count=1)
        url = _MADE.sub('ab67c0de0000*', url, count=1)
        url = _MOSAIC_SIZE.sub(r'\g<1>*/', url, count=1)
        # i.scdn.co and image-cdn-<region>.spotifycdn.com serve the same
        # pictures under the same path.
        return re.sub(r'^https?://[^/]+/', 'spotify:', url, count=1)
    found = _DEEZER.match(url)
    if found:
        return f'{found.group(1)}*{found.group(2)}'
    # YouTube Music: the size is a "=w1200-h1200..." suffix.
    return re.sub(r'=w\d+-h\d+.*$', '', url)
