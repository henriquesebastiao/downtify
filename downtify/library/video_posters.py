"""Posters of the saved music videos, for the Library's Videos tab.

Each video gets one picture taken from the video itself (so it works
offline, and shows what was saved rather than YouTube's thumbnail):
ffmpeg looks at a stretch of frames a third of the way in and keeps the
most typical one (its ``thumbnail`` filter, which skips black and blurry
frames), with black bars burnt into the picture cropped away when they
were measured (:func:`downtify.downloads.music_video.detect_crop`). Its
length and size are kept beside it, so the Videos tab can show how long
each video is without opening it.

Posters are kept under ``<data>/video_posters``, named after the video's
path, size and modification time: a replaced video gets a new one.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger

#: Poster width (px); the height follows the picture.
POSTER_WIDTH = 960
#: Where in the video the poster is looked for (share of its length).
POSTER_AT = 0.33
#: Frames ffmpeg's ``thumbnail`` filter picks the poster from.
_FRAMES = 60


def poster_key(video: Path) -> Optional[str]:
    """The name *video*'s poster is kept under: its path, size and
    modification time (``None`` when the file is gone)."""

    try:
        stat = video.stat()
    except OSError:
        return None
    text = f'{video.resolve()}|{stat.st_size}|{stat.st_mtime_ns}'
    return hashlib.sha1(text.encode()).hexdigest()[:24]


class VideoPosters:
    """Poster pictures (and length) of saved videos, made on first ask."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        probe: Callable[[Path], tuple[float, int, int]],
        max_concurrent: int = 2,
    ) -> None:
        self._dir = Path(cache_dir)
        self._probe = probe
        self._slots = threading.BoundedSemaphore(max(1, max_concurrent))
        self._locks: dict[str, threading.Lock] = {}
        self._locks_lock = threading.Lock()
        self._warming: Optional[threading.Thread] = None

    def _lock(self, key: str) -> threading.Lock:
        with self._locks_lock:
            return self._locks.setdefault(key, threading.Lock())

    def info(self, video: Path) -> Optional[dict[str, Any]]:
        """``{duration, width, height}`` of *video* once its poster was
        made, else ``None`` (never runs ffmpeg)."""

        key = poster_key(video)
        if key is None:
            return None
        try:
            data = json.loads((self._dir / f'{key}.json').read_text())
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def poster(
        self, video: Path, crop: Optional[dict[str, int]] = None
    ) -> Optional[Path]:
        """*video*'s poster (a JPEG), made now if needed; ``None`` when
        ffmpeg couldn't take one. *crop* is the picture's box inside the
        frame (``GET /api/music-video``'s ``crop``). Blocking."""

        key = poster_key(video)
        if key is None:
            return None
        target = self._dir / f'{key}.jpg'
        if target.is_file():
            return target
        with self._lock(key), self._slots:
            if target.is_file():
                return target
            self._dir.mkdir(parents=True, exist_ok=True)
            duration, width, height = self._probe(video)
            if _take_frame(video, target, duration, crop):
                (self._dir / f'{key}.json').write_text(
                    json.dumps({
                        'duration': round(duration, 2) if duration else None,
                        'width': width or None,
                        'height': height or None,
                    })
                )
                return target
        return None

    def warm(
        self, videos: list[tuple[Path, Optional[dict[str, int]]]]
    ) -> bool:
        """Make the posters *videos* (``(path, crop)``) still lack, on
        one background thread, so the Videos tab knows every length on
        its next visit and finds posters ready. Whether it started (one
        warm-up at a time)."""

        missing = [
            (video, crop) for video, crop in videos if not self.info(video)
        ]
        if not missing:
            return False
        with self._locks_lock:
            if self._warming is not None and self._warming.is_alive():
                return False
            self._warming = threading.Thread(
                target=self._warm,
                args=(missing,),
                name='video-posters',
                daemon=True,
            )
            self._warming.start()
        return True

    def _warm(
        self, videos: list[tuple[Path, Optional[dict[str, int]]]]
    ) -> None:
        for video, crop in videos:
            try:
                self.poster(video, crop)
            except Exception:
                logger.opt(exception=True).debug('No poster for {}', video)


def poster_filter(crop: Optional[dict[str, int]]) -> str:
    """The ffmpeg filter chain that makes a poster: the most typical of
    :data:`_FRAMES` frames, the black bars cropped off, scaled down."""

    steps = [f'thumbnail={_FRAMES}']
    if crop and all(crop.get(k, 0) > 0 for k in ('width', 'height')):
        steps.append(
            'crop={width}:{height}:{x}:{y}'.format(
                width=int(crop['width']),
                height=int(crop['height']),
                x=int(crop.get('x') or 0),
                y=int(crop.get('y') or 0),
            )
        )
    steps.append(f"scale='min({POSTER_WIDTH},iw)':-2")
    return ','.join(steps)


def _take_frame(
    video: Path,
    target: Path,
    duration: float,
    crop: Optional[dict[str, int]],
) -> bool:
    working = target.with_suffix('.part.jpg')
    start = f'{max(0.0, duration * POSTER_AT):.2f}' if duration else '0'
    try:
        subprocess.run(
            [
                'ffmpeg',
                '-hide_banner',
                '-loglevel',
                'error',
                '-nostdin',
                '-ss',
                start,
                '-i',
                str(video),
                '-vf',
                poster_filter(crop),
                '-frames:v',
                '1',
                '-q:v',
                '4',
                '-y',
                str(working),
            ],
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        logger.opt(exception=True).debug('No poster for {}', video)
        working.unlink(missing_ok=True)
        return False
    if not working.is_file() or working.stat().st_size == 0:
        working.unlink(missing_ok=True)
        logger.debug('ffmpeg took no poster from {}', video)
        return False
    working.replace(target)
    return True
