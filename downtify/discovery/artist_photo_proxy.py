"""DISPLAY-ONLY proxy for photos of artists that have no photo saved.

This module exists so the UI can show a face where there is no saved photo
- next to a related artist the user does not own, in the Library's artists
grid, and as the round photo on an artist's own page, for an artist
without a picked photo (Deezer's API sends no CORS headers, so the
browser cannot ask for it directly). It is a pass-through, nothing more:

* The image bytes are returned to the caller and forgotten. Nothing is
  written to disk, ever - not here, not via
  :func:`downtify.discovery.artist_profile.save_image` or
  :func:`downtify.discovery.artist_profile.fetch_and_save_image` (do not import
  them). Only a name -> Deezer CDN URL mapping is kept, in memory, for
  three hours.
* It is NOT a photo/banner source. A photo picked for an artist in the
  library goes through the artist-art picker and is saved as a sidecar
  file, as before. Do not call :func:`fetch_proxied_photo` from the
  download pipeline, ``ensure_profile`` or anything else that persists.
* The browser is told to cache the response for three hours
  (:data:`BROWSER_CACHE_SECONDS`), which is the only cache that holds
  the pixels.
* Only a real answer is ever cached - the photo, or Deezer saying this
  artist has none. Anything that goes wrong (Deezer unreachable, over its
  limit of 50 requests per 5 seconds, a refused or broken download) raises
  :class:`PhotoUnavailable` instead, which is neither remembered here nor
  cached by the browser: the next request simply tries again.
* A caller that already holds the artist's picture URL skips the search
  by name with :func:`fetch_photo_at`: Discover's suggestions and the
  Finder bring a Deezer one, the search page a YouTube Music one (relayed
  from here, Google's image CDN doesn't throttle the browser's burst of
  hotlinked photos), and a pasted artist link Spotify's, Deezer's or
  YouTube Music's. It only ever downloads from those image CDNs (see
  :func:`_is_relay_url`) - this is not a way to fetch arbitrary URLs.
"""

from __future__ import annotations

import re
import threading
import time
from typing import Optional

import httpx
from loguru import logger

from downtify.discovery import catalogue_fallback
from downtify.metadata import deezer

BROWSER_CACHE_SECONDS = 3 * 3600
_URL_TTL = 3 * 3600.0
_MAX_ENTRIES = 1000
_MAX_CONCURRENT = 4
_MAX_BYTES = 2 * 1024 * 1024
_TIMEOUT = 10
_CDN_SUFFIX = 'dzcdn.net'
# YouTube Music's artist photos - exact hosts, not a whole domain.
_YTM_IMAGE_HOSTS = frozenset({
    'lh3.googleusercontent.com',
    'yt3.googleusercontent.com',
    'yt3.ggpht.com',
})
# Spotify's artist photos: i.scdn.co, or image-cdn-<region>.spotifycdn.com.
_SPOTIFY_IMAGE_HOST = re.compile(
    r'^(?:i\.scdn\.co|image-cdn-[a-z0-9]+\.spotifycdn\.com)$'
)

# name (lower-cased) -> (cdn url or None for "no match", monotonic stamp)
_url_cache: dict[str, tuple[Optional[str], float]] = {}
_cache_lock = threading.Lock()
_slots = threading.BoundedSemaphore(_MAX_CONCURRENT)
_inflight: dict[str, threading.Lock] = {}


class PhotoUnavailable(Exception):
    """The photo couldn't be looked up or downloaded right now.

    Not "this artist has no photo" (that is a ``None`` answer): a failure,
    so nothing about it is remembered or cached anywhere.
    """


def _is_cdn_url(url: str) -> bool:
    try:
        parsed = httpx.URL(url)
    except Exception:
        return False
    host = parsed.host or ''
    return parsed.scheme == 'https' and (
        host == _CDN_SUFFIX or host.endswith(f'.{_CDN_SUFFIX}')
    )


def _is_relay_url(url: str) -> bool:
    """Whether :func:`fetch_photo_at` may download *url*: an https image
    on Deezer's CDN, one of YouTube Music's image hosts or Spotify's."""

    if _is_cdn_url(url):
        return True
    try:
        parsed = httpx.URL(url)
    except Exception:
        return False
    host = parsed.host or ''
    return parsed.scheme == 'https' and (
        host in _YTM_IMAGE_HOSTS or bool(_SPOTIFY_IMAGE_HOST.match(host))
    )


def _cached_url(key: str) -> tuple[bool, Optional[str]]:
    with _cache_lock:
        entry = _url_cache.get(key)
        if entry is None:
            return False, None
        url, stamp = entry
        if time.monotonic() - stamp > _URL_TTL:
            del _url_cache[key]
            return False, None
        return True, url


def _remember_url(key: str, url: Optional[str]) -> None:
    with _cache_lock:
        if len(_url_cache) >= _MAX_ENTRIES and key not in _url_cache:
            # Oldest first; dicts keep insertion order.
            del _url_cache[next(iter(_url_cache))]
        _url_cache[key] = (url, time.monotonic())


def _lookup_url(name: str) -> Optional[str]:
    """The Deezer CDN URL for *name*, or ``None`` when Deezer says the
    artist has no photo. Both are cached, and deduped so a burst of
    identical requests makes one search call; a failed lookup is neither
    (:class:`PhotoUnavailable`)."""

    key = name.strip().lower()
    hit, url = _cached_url(key)
    if hit:
        return url
    with _cache_lock:
        gate = _inflight.setdefault(key, threading.Lock())
    try:
        with gate:
            hit, url = _cached_url(key)
            if hit:
                return url
            try:
                with _slots:
                    url = catalogue_fallback.or_fallback(
                        lambda: deezer.exact_artist_picture(name),
                        lambda: catalogue_fallback.artist_picture(name),
                    )
            except ValueError as exc:
                # Deezer unreachable or rate limiting us - not "no photo",
                # so it is not remembered: the next request tries again.
                raise PhotoUnavailable('Deezer did not answer') from exc
            if url is not None and not _is_relay_url(url):
                # Not something to download - an oddity, not an answer.
                raise PhotoUnavailable('Deezer sent an unexpected URL')
            _remember_url(key, url)
            return url
    finally:
        with _cache_lock:
            _inflight.pop(key, None)


def fetch_proxied_photo(name: str) -> Optional[tuple[bytes, str]]:
    """``(image bytes, content type)`` for *name*'s Deezer photo, or
    ``None`` when Deezer has no exact match for the name or only its
    placeholder - the one answer that is a miss.

    Raises :class:`PhotoUnavailable` when anything fails: the lookup, the
    download, or what came back not being a usable image. Display only -
    see the module docstring. The bytes are not kept.
    """

    if not name.strip():
        return None
    url = _lookup_url(name)
    if url is None:
        return None
    return _download(url)


def fetch_photo_at(url: str) -> tuple[bytes, str]:
    """``(image bytes, content type)`` of the photo at *url* - for a caller
    that already has the artist's picture URL (Deezer's, YouTube Music's or
    Spotify's), so no search by name is needed.

    Raises :class:`ValueError` when *url* isn't on one of those image CDNs
    - it is never fetched - and :class:`PhotoUnavailable` when the download
    fails or isn't a usable image, as :func:`fetch_proxied_photo` does.
    Display only - see the module docstring. The bytes are not kept.
    """

    if not _is_relay_url(url):
        raise ValueError('Not a Deezer, YouTube Music or Spotify image URL')
    return _download(url)


def _download(url: str) -> tuple[bytes, str]:
    """The image at an allowed CDN *url* (see :func:`_is_relay_url`):
    ``(bytes, content type)``, or :class:`PhotoUnavailable`."""

    try:
        with _slots:
            resp = httpx.get(url, timeout=_TIMEOUT)
        resp.raise_for_status()
    except Exception as exc:
        logger.opt(exception=True).debug('Artist photo proxy fetch failed')
        raise PhotoUnavailable('Could not download the photo') from exc
    data = resp.content
    if not data or len(data) > _MAX_BYTES:
        raise PhotoUnavailable('The photo is empty or too large')
    content_type = resp.headers.get('content-type', 'image/jpeg')
    if not content_type.startswith('image/'):
        raise PhotoUnavailable('The photo is not an image')
    return data, content_type.split(';')[0].strip()
