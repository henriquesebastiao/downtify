"""Find the sharpest photo and banner an artist has on any service.

Each service keeps artist pictures at a different size, measured live
(2026-12): Spotify's artist photo stops at 640 px, while Apple Music
keeps the original (often 1,000 to 2,400 px), YouTube Music sends its
master copy when asked for more than it has (up to about 5,000 px wide)
and Deezer's largest is 1,000 px (a bigger size can be asked for, but
it comes back enlarged, so it isn't used). Banners: Spotify's header
goes up to 2,660 px wide, YouTube Music's artist header is wide too, and
Apple Music has editorial banners for well-known artists.

:func:`best_picture` asks the services the artist is already linked to
(the ids in the profile's ``platforms_id``, the same ones the bio and the
platform links come from - see :mod:`downtify.discovery.artist_profile`)
and keeps the largest picture of the right shape. No name searches happen
here, so a namesake can't slip in through this module.

Services are tried in a fixed order of preference, and a later one only
wins when its picture is clearly larger (:data:`CLEARLY_LARGER`): a
picture a few pixels bigger isn't worth swapping a familiar picture for.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Iterator, Optional

import httpx
from loguru import logger

from downtify.metadata import apple_music, spotify
from downtify.sources import providers
from downtify.tagging.image_size import image_dimensions

KIND_PHOTO = 'photo'
KIND_BANNER = 'banner'

#: Largest size asked of a service that can resize (YouTube Music).
#: Nothing shows an artist picture bigger than this.
MAX_PX = 3000
#: A later service's picture must be this much larger to win.
CLEARLY_LARGER = 1.25
#: A photo is about square (clients crop it to a square or a circle).
PHOTO_MAX_RATIO = 1.25
#: A banner is wide.
BANNER_MIN_RATIO = 1.5
#: Fewer bytes per pixel than this is a blank picture: one colour
#: compresses to almost nothing (Drake's Spotify header, measured
#: 2026-12: 2660 x 1140 px in 5.5 KB, all black). Real photos measured
#: 0.03 to 0.4 bytes per pixel.
BLANK_BYTES_PER_PIXEL = 0.005
#: Same limit as a saved artist picture (artist_profile.MAX_IMAGE_BYTES).
MAX_IMAGE_BYTES = 15 * 1024 * 1024

_FETCH_TIMEOUT = 20
_DEEZER_ARTIST_URL = 'https://api.deezer.com/artist/{artist_id}'
# Deezer's stand-in picture for artists without one: the md5 of nothing.
_DEEZER_NO_PICTURE = 'd41d8cd98f00b204e9800998ecf8427e'
_GOOGLE_IMAGE = re.compile(r'^https://[a-z0-9]+\.googleusercontent\.com/')


@dataclass
class Picture:
    """A downloaded picture: its bytes and pixel size, and where it was
    found (*source* is ``spotify``, ``applemusic``, ``youtube`` or
    ``deezer``)."""

    source: str
    url: str
    data: bytes
    width: int
    height: int


@dataclass
class _Candidate:
    source: str
    url: str
    # Known before downloading (Apple and Deezer say), else None.
    size: Optional[tuple[int, int]] = None


def score(kind: str, size: tuple[int, int]) -> int:
    """How sharp a picture of *size* is for *kind*: a photo's shorter
    side (it is shown square), a banner's width."""

    width, height = size
    return width if kind == KIND_BANNER else min(width, height)


def fits(kind: str, size: tuple[int, int]) -> bool:
    """Whether a picture of *size* has the right shape for *kind*."""

    width, height = size
    if width <= 0 or height <= 0:
        return False
    if kind == KIND_BANNER:
        return width / height >= BANNER_MIN_RATIO
    return max(width, height) / min(width, height) <= PHOTO_MAX_RATIO


def looks_blank(data: bytes, size: tuple[int, int]) -> bool:
    """Whether a picture of *size* stored in *data* is (almost) one
    colour - see :data:`BLANK_BYTES_PER_PIXEL`."""

    width, height = size
    return len(data) < width * height * BLANK_BYTES_PER_PIXEL


def larger_url(url: str) -> str:
    """*url* asked for at the largest size its service makes, when the
    size is part of the address (YouTube Music); otherwise unchanged."""

    text = (url or '').strip()
    if _GOOGLE_IMAGE.match(text) and re.search(r'=w\d+-h\d+', text):
        return providers.resize_thumbnail(text, MAX_PX)
    return text


def fetch_picture(source: str, url: str) -> Optional[Picture]:
    """Download *url*; ``None`` unless it is a real image of a sane size."""

    try:
        resp = httpx.get(url, timeout=_FETCH_TIMEOUT, follow_redirects=True)
        resp.raise_for_status()
    except Exception:
        logger.opt(exception=True).debug(
            'Artist picture fetch failed for {}', url[:200]
        )
        return None
    data = resp.content
    if not data or len(data) > MAX_IMAGE_BYTES:
        return None
    size = image_dimensions(data)
    if size is None:
        return None
    return Picture(source, url, data, size[0], size[1])


def _apple_numeric_id(value: str) -> str:
    # platforms_id.applemusic is 'slug/123456'; the catalog wants 123456.
    match = re.search(r'(\d+)$', value or '')
    return match.group(1) if match else ''


class _Services:
    """The artist's linked services, each asked at most once."""

    def __init__(self, ids: dict[str, str]):
        self.ids = {k: str(v or '').strip() for k, v in (ids or {}).items()}
        self._apple: Optional[dict[str, Any]] = None
        self._youtube: Optional[str] = None
        self._youtube_shape: Optional[tuple[int, int]] = None

    def apple(self, kind: str) -> Optional[_Candidate]:
        artist_id = _apple_numeric_id(self.ids.get('applemusic', ''))
        if not artist_id:
            return None
        if self._apple is None:
            try:
                self._apple = apple_music.artist_artwork(artist_id)
            except ValueError:
                self._apple = {}
        found = self._apple.get(kind)
        if not found:
            return None
        return _Candidate(
            'applemusic', found['url'], (found['width'], found['height'])
        )

    def spotify(self, kind: str) -> Optional[_Candidate]:
        artist_id = self.ids.get('spotify', '')
        if not artist_id:
            return None
        try:
            url = (
                spotify.artist_banner_url_from_id(artist_id)
                if kind == KIND_BANNER
                else spotify.artist_image_url_from_id(artist_id)
            )
        except Exception:
            logger.opt(exception=True).debug(
                'Spotify artist {} lookup failed for {}', kind, artist_id
            )
            return None
        return _Candidate('spotify', url) if url else None

    def youtube(self, kind: str) -> Optional[_Candidate]:
        channel_id = self.ids.get('youtubemusic', '')
        if not channel_id:
            return None
        if self._youtube is None:
            try:
                info = providers.artist_info_from_channel_id(channel_id)
            except Exception:
                info = {}
            self._youtube = str((info or {}).get('cover_url') or '')
            # A small copy keeps the master's shape: one picture serves
            # both kinds (square ones are photos, wide ones - most
            # artists' YouTube Music header - are banners), and the large
            # one is only downloaded for the kind it fits.
            if _GOOGLE_IMAGE.match(self._youtube):
                small = fetch_picture(
                    'youtube', providers.resize_thumbnail(self._youtube, 200)
                )
                if small is not None:
                    self._youtube_shape = (small.width, small.height)
        if not self._youtube_shape or not fits(kind, self._youtube_shape):
            return None
        return _Candidate('youtube', larger_url(self._youtube))

    def deezer(self, kind: str) -> Optional[_Candidate]:
        artist_id = self.ids.get('deezer', '')
        if kind != KIND_PHOTO or not artist_id:
            return None
        try:
            resp = httpx.get(
                _DEEZER_ARTIST_URL.format(artist_id=artist_id),
                timeout=_FETCH_TIMEOUT,
            )
            resp.raise_for_status()
            row = resp.json()
        except Exception:
            logger.opt(exception=True).debug(
                'Deezer artist lookup failed for {}', artist_id
            )
            return None
        url = str((row or {}).get('picture_xl') or '')
        if not url or _DEEZER_NO_PICTURE in url:
            return None
        return _Candidate('deezer', url, (1000, 1000))


#: Which services are asked, best first. Photo: Apple Music's own artist
#: picture first (the largest square one, usually), then Spotify's.
#: Banner: Spotify's header first (what the artist chose for their page).
_ORDER: dict[str, tuple[str, ...]] = {
    KIND_PHOTO: ('applemusic', 'spotify', 'youtube', 'deezer'),
    KIND_BANNER: ('spotify', 'youtube', 'applemusic'),
}


def _candidates(services: _Services, kind: str) -> Iterator[_Candidate]:
    lookups: dict[str, Callable[[str], Optional[_Candidate]]] = {
        'applemusic': services.apple,
        'spotify': services.spotify,
        'youtube': services.youtube,
        'deezer': services.deezer,
    }
    for source in _ORDER[kind]:
        found = lookups[source](kind)
        if found is not None:
            yield found


def best_picture(
    kind: str, ids: dict[str, str], beat: int = 0
) -> Optional[Picture]:
    """The sharpest picture of the right shape for *kind* among the
    artist's linked services (*ids*, like ``platforms_id``), or ``None``.

    With *beat* (the :func:`score` of the picture already saved), only a
    picture clearly sharper than that comes back. A picture whose size is
    known up front is only downloaded when it could win.
    """

    best: Optional[Picture] = None
    services = _Services(ids)
    for candidate in _candidates(services, kind):
        floor = max(
            beat * CLEARLY_LARGER if beat else 0,
            score(kind, (best.width, best.height)) * CLEARLY_LARGER
            if best
            else 0,
        )
        if candidate.size is not None and (
            not fits(kind, candidate.size)
            or score(kind, candidate.size) < floor
        ):
            continue
        picture = fetch_picture(candidate.source, candidate.url)
        if picture is None:
            continue
        size = (picture.width, picture.height)
        if not fits(kind, size) or score(kind, size) < floor:
            continue
        if looks_blank(picture.data, size):
            continue
        best = picture
    return best
