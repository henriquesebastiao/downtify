"""Music videos: each song's official video, saved next to it (#680).

With **Download music videos** on (``download_music_videos``), every
song Downtify finishes downloading gets its music video looked up on
YouTube Music and saved in the same folder, named after the song's file
by a template (``music_video_name``, default ``{filename}-video`` - the
name Plex links to the track as its music video). The web player then
shows it in Now playing while the song plays.

The lookup only takes a video that is clearly the song's: its title and
artist must match, and live takes, lyric videos, covers, remixes and
"official audio" uploads are left out unless the song itself is one.
Official music videos come first, then the one whose length is closest
to the song's.

Videos are downloaded one at a time on their own thread, after the song
is done, so they never hold up the download queue; a failure is only
logged. :class:`MusicVideos` remembers which video belongs to which
song (by library path), so the player can find it and deleting the song
removes its video too.

Videos can also be picked by hand: the search page lists YouTube Music's
video results (:func:`search_videos`), each matched to the library song
it belongs to, and saving one (:func:`fetch_chosen`) puts that video
next to the song - replacing the one saved before, if any. A video whose
song isn't in the library yet is saved after the song is downloaded
(the song row carries ``music_video_id``, see
``downtify.services.downloads.schedule_music_video``).
"""

from __future__ import annotations

import re
import subprocess
import threading
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Callable, Optional

import yt_dlp
from loguru import logger

from downtify.sources import providers
from downtify.core.db.config import (Dialect)
from downtify.core.db.core import (Database, as_database)

#: Default name: the song's file name plus Plex's ``-video`` suffix.
DEFAULT_NAME = '{filename}-video'
#: What a name template may use.
NAME_VARIABLES = ('filename', 'title', 'artist', 'album', 'track_number')
#: Containers a video is saved in.
FORMATS = ('mp4', 'mkv')
DEFAULT_FORMAT = 'mp4'
#: Extensions a saved video can have, most wanted first.
VIDEO_EXTENSIONS = ('.mp4', '.mkv', '.webm')
#: Tallest video downloaded (px).
MAX_HEIGHT = 1080
#: YouTube Music's type for an artist's official music video.
OFFICIAL_TYPE = 'MUSIC_VIDEO_TYPE_OMV'

#: Words that make a video something other than the song's own video -
#: unless the song's title says it too.
_OTHER_VERSION_RE = re.compile(
    r'\b(live|lyrics?|letra|cover|karaoke|reaction|remix|instrumental|'
    r'slowed|sped[ -]?up|nightcore|8d|audio|visuali[sz]er|tutorial|'
    r'teaser|trailer|shorts?|acoustic|performance|session)\b',
    re.IGNORECASE,
)
#: Bracketed decorations of a video title: "(Official Music Video)",
#: "[4K Remaster]", "(Clip officiel)".
_DECORATION_RE = re.compile(
    r'\s*[\(\[][^\)\]]*\b(official|oficial|officiel|video|vídeo|clip|mv|'
    r'hd|4k|hq|remaster(?:ed)?)\b[^\)\]]*[\)\]]',
    re.IGNORECASE,
)
#: Characters a file name can't hold on common filesystems.
_UNSAFE_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_VARIABLE_RE = re.compile(r'\{([a-z_]+)\}')
#: Tolerated length difference (s) before a video counts as another cut.
_LENGTH_SLACK = 45
#: What a YouTube video id looks like.
_VIDEO_ID_RE = re.compile(r'^[A-Za-z0-9_-]{11}$')
#: Suffix of the working copy a chosen video downloads into, before it
#: takes the place of the song's previous video.
_WORKING_SUFFIX = '.downtify-new'


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Settings ────────────────────────────────────────────────────────────


def clean_template(value: Any) -> str:
    """*value* as a name template: known ``{variables}`` only, no folder
    separators, :data:`DEFAULT_NAME` when it is empty or names nothing."""

    text = str(value or '').strip()
    if not text:
        return DEFAULT_NAME
    for name in _VARIABLE_RE.findall(text):
        if name not in NAME_VARIABLES:
            text = text.replace('{' + name + '}', '')
    text = text.replace('/', '').replace('\\', '').strip()
    if not _VARIABLE_RE.search(text):
        return DEFAULT_NAME
    return text[:200]


def clean_format(value: Any) -> str:
    text = str(value or '').strip().lower().lstrip('.')
    return text if text in FORMATS else DEFAULT_FORMAT


def _artist_of(song: dict[str, Any]) -> str:
    artists = song.get('artists')
    if isinstance(artists, list) and artists:
        return str(artists[0] or '')
    return str(song.get('artist') or '')


def render_name(template: str, track: Path, song: dict[str, Any]) -> str:
    """The video's file name (no extension) for the song at *track*."""

    number = song.get('track_number')
    values = {
        'filename': track.stem,
        'title': str(song.get('name') or song.get('title') or ''),
        'artist': _artist_of(song),
        'album': str(song.get('album_name') or song.get('album') or ''),
        'track_number': f'{int(number):02d}'
        if str(number or '').isdigit()
        else '',
    }
    name = _VARIABLE_RE.sub(
        lambda m: values.get(m.group(1), ''), clean_template(template)
    )
    name = _UNSAFE_RE.sub('_', name).strip(' .')
    if not name or name == track.stem:
        name = f'{track.stem}-video'
    return name


# ── Picking the video ───────────────────────────────────────────────────


def clean_video_title(title: Any) -> str:
    """A video's title without "(Official Video)"-style decorations."""

    return _DECORATION_RE.sub('', str(title or '')).strip()


def _seconds(row: dict[str, Any]) -> Optional[float]:
    value = row.get('duration_seconds')
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    text = str(row.get('duration') or '')
    if not text:
        return None
    try:
        parts = [int(p) for p in text.split(':')]
    except ValueError:
        return None
    total = 0
    for part in parts:
        total = total * 60 + part
    return float(total) or None


def _other_version(video_title: str, song_title: str) -> bool:
    wanted = {w.lower() for w in _OTHER_VERSION_RE.findall(song_title)}
    found = {w.lower() for w in _OTHER_VERSION_RE.findall(video_title)}
    return bool(found - wanted)


def pick_video(
    rows: list[dict[str, Any]],
    *,
    title: str,
    artists: list[str],
    duration: Optional[float],
    titles_match: Callable[[Any, Any], bool],
    artists_overlap: Callable[[list[str], dict[str, Any]], bool],
) -> Optional[dict[str, Any]]:
    """The search row that is the song's music video, or ``None``.

    *titles_match* / *artists_overlap* are the same comparisons the audio
    match uses (:mod:`downtify.sources.providers`), passed in to keep this pure.
    """

    best: Optional[tuple[tuple[int, float], dict[str, Any]]] = None
    for row in rows:
        if not isinstance(row, dict) or not row.get('videoId'):
            continue
        raw_title = str(row.get('title') or '')
        if _other_version(raw_title, title):
            continue
        if not titles_match(title, clean_video_title(raw_title)):
            continue
        if not artists_overlap(artists, row):
            continue
        length = _seconds(row)
        gap = abs(length - duration) if length and duration else 0.0
        if duration and length and length < duration - _LENGTH_SLACK:
            continue
        if duration and length and length > duration * 2 + _LENGTH_SLACK:
            continue
        official = row.get('videoType') == OFFICIAL_TYPE or bool(
            re.search(r'official|oficial|officiel', raw_title, re.I)
        )
        rank = (0 if official else 1, gap)
        if best is None or rank < best[0]:
            best = (rank, row)
    return best[1] if best else None


def search_query(song: dict[str, Any]) -> str:
    title = str(song.get('name') or song.get('title') or '').strip()
    artist = _artist_of(song).strip()
    return f'{artist} {title} official music video'.strip()


def find_video(song: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Look *song*'s music video up on YouTube Music (network)."""

    title = str(song.get('name') or song.get('title') or '').strip()
    if not title:
        return None
    artists = [str(a) for a in song.get('artists') or [] if a] or (
        [_artist_of(song)] if _artist_of(song) else []
    )
    try:
        duration = float(song.get('duration') or 0) or None
    except (TypeError, ValueError):
        duration = None
    rows = providers.search_music_videos(search_query(song))
    return pick_video(
        rows,
        title=title,
        artists=artists,
        duration=duration,
        titles_match=providers.titles_match,
        artists_overlap=providers.artists_overlap,
    )


# ── Search results ──────────────────────────────────────────────────


def valid_video_id(value: Any) -> str:
    """*value* when it is shaped like a YouTube video id, else ``''``."""

    text = str(value or '').strip()
    return text if _VIDEO_ID_RE.fullmatch(text) else ''


def _row_artists(row: dict[str, Any]) -> list[str]:
    return [
        str(a.get('name')).strip()
        for a in row.get('artists') or []
        if isinstance(a, dict) and str(a.get('name') or '').strip()
    ]


def song_title_of(video_title: Any, artists: list[str]) -> str:
    """The song a video's title names: decorations dropped, and an
    "Artist - " prefix too when it is one of *artists* ("Adele - Hello
    (Official Music Video)" is "Hello")."""

    title = clean_video_title(video_title)
    head, sep, rest = title.partition(' - ')
    if sep and rest.strip():
        wanted = {a.casefold() for a in artists}
        if head.strip().casefold() in wanted:
            return rest.strip()
    return title


def song_credit_of(
    video_title: Any, artists: list[str], *, official: bool
) -> tuple[str, list[str]]:
    """``(title, artists)`` of the song a video is of. An upload by
    someone else (a fan's channel) names the song in its title the usual
    way, "Artist - Title | extra": then that artist and title, not the
    uploader's name. An official video is its own artist's."""

    title = song_title_of(video_title, artists)
    if official or title != clean_video_title(video_title):
        return title, artists
    head, sep, rest = title.partition(' - ')
    rest = rest.split(' | ')[0].strip()
    if sep and head.strip() and rest:
        return rest, [head.strip()]
    return title, artists


def _thumbnail(row: dict[str, Any], video_id: str) -> str:
    thumbs = [
        t
        for t in row.get('thumbnails') or []
        if isinstance(t, dict) and t.get('url')
    ]
    if thumbs:
        best = max(thumbs, key=lambda t: int(t.get('width') or 0))
        return str(best['url'])
    return f'https://i.ytimg.com/vi/{video_id}/hqdefault.jpg'


def video_result(row: Any) -> Optional[dict[str, Any]]:
    """A YouTube Music video search row as a search page card, ``None``
    when it names no video."""

    if not isinstance(row, dict):
        return None
    video_id = valid_video_id(row.get('videoId'))
    if not video_id:
        return None
    title = str(row.get('title') or '').strip()
    artists = _row_artists(row)
    seconds = _seconds(row)
    official = row.get('videoType') == OFFICIAL_TYPE
    song_title, song_artists = song_credit_of(
        title, artists, official=official
    )
    return {
        'video_id': video_id,
        'title': title,
        'song_title': song_title,
        # Who uploaded it (YouTube Music's credit) and whose song it is
        # (the same, unless a fan's upload names someone else's song).
        'artists': artists,
        'song_artists': song_artists,
        'duration': str(row.get('duration') or ''),
        'duration_seconds': int(seconds) if seconds else None,
        'thumbnail_url': _thumbnail(row, video_id),
        'official': official,
        'views': str(row.get('views') or ''),
        'url': f'https://www.youtube.com/watch?v={video_id}',
    }


def search_videos(query: str, limit: int = 12) -> list[dict[str, Any]]:
    """YouTube Music's video results for *query*, as search page cards
    (network). Each video once, in YouTube Music's order."""

    if not str(query or '').strip():
        return []
    seen: set[str] = set()
    found: list[dict[str, Any]] = []
    for row in providers.search_music_videos(query, limit=max(limit, 10)):
        card = video_result(row)
        if card is None or card['video_id'] in seen:
            continue
        seen.add(card['video_id'])
        found.append(card)
        if len(found) >= limit:
            break
    return found


def pick_song(
    rows: list[dict[str, Any]],
    *,
    title: str,
    artists: list[str],
    duration: Optional[float],
    titles_match: Callable[[Any, Any], bool],
    artists_overlap: Callable[[list[str], dict[str, Any]], bool],
) -> Optional[dict[str, Any]]:
    """The song search row (``providers.search_songs``) that is the
    video's song: same title and artist, the closest length first."""

    best: Optional[tuple[float, int, dict[str, Any]]] = None
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not row.get('song_id'):
            continue
        if not titles_match(title, row.get('name')):
            continue
        credited = {
            'artists': [{'name': a} for a in row.get('artists') or [] if a]
        }
        if not artists_overlap(artists, credited):
            continue
        length = _seconds(row)
        gap = abs(length - duration) if length and duration else 0.0
        rank = (gap, index, row)
        if best is None or rank[:2] < best[:2]:
            best = rank
    return best[2] if best else None


def find_song(
    title: str, artists: list[str], duration: Optional[float]
) -> Optional[dict[str, Any]]:
    """The song a music video belongs to, on YouTube Music (network)."""

    title = str(title or '').strip()
    if not title:
        return None
    query = f'{artists[0] if artists else ""} {title}'.strip()
    return pick_song(
        providers.search_songs(query, limit=10),
        title=title,
        artists=artists,
        duration=duration,
        titles_match=providers.titles_match,
        artists_overlap=providers.artists_overlap,
    )


# ── Downloading ─────────────────────────────────────────────────────────


def ydl_video_options(base: dict[str, Any], container: str) -> dict[str, Any]:
    """*base* (the audio download's yt-dlp options: cookies, clients,
    retries) set up for a video of at most :data:`MAX_HEIGHT` px, H.264
    and AAC first so browsers and media servers play it."""

    opts = dict(base)
    height = f'[height<={MAX_HEIGHT}]'
    opts['format'] = (
        f'bv*{height}[vcodec^=avc1]+ba[ext=m4a]/'
        f'b{height}[ext=mp4]/bv*{height}+ba/b{height}/b'
    )
    opts['merge_output_format'] = container
    opts.pop('postprocessors', None)
    return opts


def saved_video(folder: Path, name: str) -> Optional[Path]:
    """The video saved as *name* in *folder*, whatever its extension."""

    for ext in VIDEO_EXTENSIONS:
        candidate = folder / f'{name}{ext}'
        if candidate.is_file():
            return candidate
    return None


# ── Black bars burnt into the picture ───────────────────────────────────

#: Where in the video the picture is sampled (fractions of its length).
_CROP_SAMPLES = (0.15, 0.35, 0.5, 0.65, 0.85)
_CROP_RE = re.compile(r'crop=(\d+):(\d+):(\d+):(\d+)')
#: Bars thinner than this share of a side are not worth zooming for.
_MIN_BAR = 0.02


def typical_crop(
    boxes: list[tuple[int, int, int, int]],
) -> Optional[tuple[int, int, int, int]]:
    """The picture box ``(w, h, x, y)`` most of *boxes* agree on: each
    edge's median, so one odd scene (a dark one that seems smaller, a
    bright transition that seems wider) doesn't decide alone."""

    if not boxes:
        return None
    left = median(x for _w, _h, x, _y in boxes)
    top = median(y for _w, _h, _x, y in boxes)
    right = median(x + w for w, _h, x, _y in boxes)
    bottom = median(y + h for _w, h, _x, y in boxes)
    return (
        int(right - left),
        int(bottom - top),
        int(left),
        int(top),
    )


def _most_common(found: list[tuple[str, ...]]) -> tuple[int, int, int, int]:
    """The box ``cropdetect`` settled on most often in one sample."""

    w, h, x, y = Counter(found).most_common(1)[0][0]
    return int(w), int(h), int(x), int(y)


def picture_crop(
    box: Optional[tuple[int, int, int, int]], width: int, height: int
) -> Optional[tuple[int, int, int, int, int, int]]:
    """``(w, h, x, y, W, H)`` when the picture *box* leaves real bars in a
    *width* x *height* video, else ``None`` (it already fills it)."""

    if box is None or width <= 0 or height <= 0:
        return None
    w, h, x, y = box
    if w <= 0 or h <= 0:
        return None
    if w >= width * (1 - _MIN_BAR) and h >= height * (1 - _MIN_BAR):
        return None
    return w, h, x, y, width, height


def format_crop(crop: Optional[tuple[int, ...]]) -> str:
    return ':'.join(str(v) for v in crop) if crop else 'full'


def parse_crop(text: str) -> Optional[dict[str, int]]:
    """What ``GET /api/music-video`` answers for a stored crop."""

    parts = str(text or '').split(':')
    if len(parts) != 6 or not all(p.isdigit() for p in parts):
        return None
    w, h, x, y, width, height = (int(p) for p in parts)
    return {
        'width': w,
        'height': h,
        'x': x,
        'y': y,
        'video_width': width,
        'video_height': height,
    }


def probe(path: Path) -> tuple[float, int, int]:
    """``(seconds, width, height)`` of the video at *path* (zeros when
    ffprobe can't tell)."""

    return _probe(path)


def _probe(path: Path) -> tuple[float, int, int]:
    out = subprocess.run(
        [
            'ffprobe',
            '-v',
            'error',
            '-select_streams',
            'v:0',
            '-show_entries',
            'stream=width,height:format=duration',
            '-of',
            'default=noprint_wrappers=1',
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    ).stdout
    values = dict(
        line.split('=', 1) for line in out.splitlines() if '=' in line
    )
    try:
        return (
            float(values.get('duration') or 0),
            int(values.get('width') or 0),
            int(values.get('height') or 0),
        )
    except ValueError:
        return 0.0, 0, 0


def detect_crop(path: Path) -> Optional[tuple[int, int, int, int, int, int]]:
    """Black bars burnt into the video at *path*: the picture's box and
    the frame size, or ``None`` when there are none (or ffmpeg can't
    tell). Samples a few seconds at several points with ``cropdetect``."""

    try:
        duration, width, height = _probe(path)
        boxes: list[tuple[int, int, int, int]] = []
        for share in _CROP_SAMPLES:
            start = f'{max(0.0, duration * share):.2f}'
            log = subprocess.run(
                [
                    'ffmpeg',
                    '-hide_banner',
                    '-nostdin',
                    '-ss',
                    start,
                    '-i',
                    str(path),
                    '-t',
                    '3',
                    '-vf',
                    'cropdetect=limit=24:round=2:reset=0',
                    '-an',
                    '-f',
                    'null',
                    '-',
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            ).stderr
            found = _CROP_RE.findall(log)
            if found:
                boxes.append(_most_common(found))
    except (OSError, subprocess.SubprocessError):
        logger.opt(exception=True).debug('Could not measure {}', path)
        return None
    return picture_crop(typical_crop(boxes), width, height)


class MusicVideos:
    """``music_videos`` rows: which video belongs to which song."""

    def __init__(self, path_or_db: str | Path | Database) -> None:
        self.db = as_database(path_or_db, 'library')
        self._lock = threading.Lock()
        if self.db.dialect is Dialect.SQLITE:
            with self.db.connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS music_videos (
                        file TEXT PRIMARY KEY,
                        video TEXT NOT NULL,
                        video_id TEXT NOT NULL DEFAULT '',
                        added_at TEXT NOT NULL,
                        crop TEXT NOT NULL DEFAULT ''
                    )
                """)
                columns = {
                    row[1]
                    for row in conn.execute(
                        'PRAGMA table_info(music_videos)'
                    ).fetchall()
                }
                if 'crop' not in columns:
                    conn.execute(
                        'ALTER TABLE music_videos ADD COLUMN crop TEXT '
                        "NOT NULL DEFAULT ''"
                    )

    @staticmethod
    def _key(file: Any) -> str:
        return str(file or '').strip().replace('\\', '/')

    def get(self, file: str) -> Optional[str]:
        """The library path of *file*'s video, if one was saved."""

        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT video FROM music_videos WHERE file = ?',
                (self._key(file),),
            ).fetchone()
        return str(row['video']) if row else None

    def video_id(self, file: str) -> Optional[str]:
        """The YouTube id of *file*'s video (``''`` when not recorded),
        ``None`` when it has none."""

        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT video_id FROM music_videos WHERE file = ?',
                (self._key(file),),
            ).fetchone()
        return str(row['video_id'] or '') if row else None

    def set(self, file: str, video: str, video_id: str = '') -> None:
        with self._lock, self.db.connect() as conn:
            conn.execute(
                """INSERT INTO music_videos (file, video, video_id, added_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(file) DO UPDATE SET video = excluded.video,
                   video_id = excluded.video_id,
                   added_at = excluded.added_at""",
                (self._key(file), self._key(video), video_id, _now()),
            )

    def crop(self, file: str) -> str:
        """*file*'s video picture area as measured (:func:`detect_crop`):
        ``''`` not measured yet, ``'full'``, or ``'w:h:x:y:W:H'``."""

        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT crop FROM music_videos WHERE file = ?',
                (self._key(file),),
            ).fetchone()
        return str(row['crop'] or '') if row else ''

    def set_crop(self, file: str, crop: str) -> None:
        with self._lock, self.db.connect() as conn:
            conn.execute(
                'UPDATE music_videos SET crop = ? WHERE file = ?',
                (crop, self._key(file)),
            )

    def forget(self, file: str) -> Optional[str]:
        """Drop *file*'s row; the video's path it named, if any."""

        video = self.get(file)
        if video is not None:
            with self._lock, self.db.connect() as conn:
                conn.execute(
                    'DELETE FROM music_videos WHERE file = ?',
                    (self._key(file),),
                )
        return video

    def all(self) -> list[dict[str, str]]:
        """Every saved video: ``{file, video, video_id, added_at, crop}``,
        the most recently added first."""

        with self.db.connect() as conn:
            rows = conn.execute(
                'SELECT file, video, video_id, added_at, crop '
                'FROM music_videos ORDER BY added_at DESC'
            ).fetchall()
        return [
            {
                'file': str(row['file']),
                'video': str(row['video']),
                'video_id': str(row['video_id'] or ''),
                'added_at': str(row['added_at'] or ''),
                'crop': str(row['crop'] or ''),
            }
            for row in rows
        ]

    def count(self) -> int:
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM music_videos'
            ).fetchone()
        return int(row['n'])


#: One video download at a time, apart from the song queue.
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix='music-video')


def executor() -> ThreadPoolExecutor:
    return _EXECUTOR


def _download(
    video_id: str,
    folder: Path,
    name: str,
    *,
    downloader: Any,
    container: str,
) -> Optional[Path]:
    """Download the YouTube video *video_id* as *folder*/*name* (with
    the songs' own yt-dlp options); the file saved, if any."""

    base, _cookies = downloader._ydl_options(
        str(folder / f'{name}.%(ext)s'), lambda _status: None
    )
    opts = ydl_video_options(base, container)
    with (
        downloader._private_cookiefile(opts),
        yt_dlp.YoutubeDL(opts) as ydl,
    ):
        ydl.download([f'https://www.youtube.com/watch?v={video_id}'])
    return saved_video(folder, name)


def _record(
    store: MusicVideos,
    stored: str,
    saved: Path,
    video_id: str,
    stored_of: Callable[[Path], str],
) -> str:
    video = stored_of(saved)
    store.set(stored, video, video_id)
    store.set_crop(stored, format_crop(detect_crop(saved)))
    logger.info('Music video saved: {} ({})', video, video_id)
    return video


def fetch_for_track(
    *,
    song: dict[str, Any],
    stored: str,
    full: Path,
    downloader: Any,
    store: MusicVideos,
    settings: dict[str, Any],
    stored_of: Callable[[Path], str],
) -> Optional[str]:
    """Save the music video of the song at *full* (library path
    *stored*) next to it; the video's library path, or ``None`` when
    there is none to be had. Blocking: run it on :func:`executor`."""

    if store.get(stored):
        return None
    name = render_name(settings.get('music_video_name') or '', full, song)
    container = clean_format(settings.get('music_video_format'))
    already = saved_video(full.parent, name)
    if already is not None:
        store.set(stored, stored_of(already))
        return stored_of(already)
    row = find_video(song)
    if row is None:
        logger.info('No music video found for {}', stored)
        return None
    video_id = str(row['videoId'])
    saved = _download(
        video_id,
        full.parent,
        name,
        downloader=downloader,
        container=container,
    )
    if saved is None:
        logger.warning('Music video {} left no file for {}', video_id, stored)
        return None
    return _record(store, stored, saved, video_id, stored_of)


def fetch_chosen(
    *,
    video_id: str,
    song: dict[str, Any],
    stored: str,
    full: Path,
    downloader: Any,
    store: MusicVideos,
    settings: dict[str, Any],
    stored_of: Callable[[Path], str],
    resolve_video: Callable[[str], Optional[Path]],
) -> Optional[str]:
    """Save the video *video_id*, picked by hand, as the music video of
    the song at *full* (library path *stored*), in place of the one it
    had. The video's library path, ``None`` when YouTube gave no file.
    Blocking: run it on :func:`executor`.

    It downloads into a working copy first, so a failed download leaves
    the previous video as it was; *resolve_video* finds that one (by its
    library path) to delete it once the new one is in."""

    video_id = valid_video_id(video_id)
    if not video_id:
        raise ValueError('Not a YouTube video id')
    if store.video_id(stored) == video_id:
        previous = store.get(stored)
        if previous and resolve_video(previous) is not None:
            return previous
    name = render_name(settings.get('music_video_name') or '', full, song)
    container = clean_format(settings.get('music_video_format'))
    working = f'{name}{_WORKING_SUFFIX}'
    leftover = saved_video(full.parent, working)
    while leftover is not None:
        leftover.unlink(missing_ok=True)
        leftover = saved_video(full.parent, working)
    fresh = _download(
        video_id,
        full.parent,
        working,
        downloader=downloader,
        container=container,
    )
    if fresh is None:
        logger.warning('Music video {} left no file for {}', video_id, stored)
        return None
    previous = store.get(stored)
    old_files = {
        path
        for path in (
            resolve_video(previous) if previous else None,
            saved_video(full.parent, name),
        )
        if path is not None
    }
    for path in old_files:
        path.unlink(missing_ok=True)
    final = fresh.with_name(f'{name}{fresh.suffix}')
    fresh.replace(final)
    return _record(store, stored, final, video_id, stored_of)


#: Hand-picked video downloads under way, by (song, video): asking for
#: the same one twice waits for the first.
_CHOSEN: dict[tuple[str, str], Future[Optional[str]]] = {}
_CHOSEN_LOCK = threading.Lock()


def submit_chosen(
    stored: str, video_id: str, job: Callable[[], Optional[str]]
) -> Future[Optional[str]]:
    """Run *job* (a :func:`fetch_chosen` call) on :func:`executor`,
    once for each song and video however often it is asked for."""

    key = (MusicVideos._key(stored), video_id)
    with _CHOSEN_LOCK:
        running = _CHOSEN.get(key)
        if running is not None and not running.done():
            return running
        future = _EXECUTOR.submit(job)
        _CHOSEN[key] = future

    def _done(_future: Future[Optional[str]]) -> None:
        with _CHOSEN_LOCK:
            if _CHOSEN.get(key) is future:
                _CHOSEN.pop(key, None)

    future.add_done_callback(_done)
    return future
