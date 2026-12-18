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

import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Callable, Collection, Iterable, Optional

import httpx
import yt_dlp
from loguru import logger

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database
from downtify.downloads import music_video_files
from downtify.sources import providers

#: Default name: the song's file name plus Plex's ``-video`` suffix.
DEFAULT_NAME = '{filename}-video'
#: What a name template may use.
NAME_VARIABLES = ('filename', 'title', 'artist', 'album', 'track_number')
#: Containers a video is saved in.
FORMATS = ('mp4', 'mkv')
DEFAULT_FORMAT = 'mp4'
#: Extensions a saved video can have, most wanted first.
VIDEO_EXTENSIONS = ('.mp4', '.mkv', '.webm')
#: How tall a video may be saved (``music_video_quality``): a height in
#: px, or the tallest picture YouTube has.
QUALITIES = ('720', '1080', '1440', '2160', 'best')
DEFAULT_QUALITY = '1080'
QUALITY_BEST = 'best'
#: How a video another song has saved reaches the next song that has it
#: too (``music_video_shared``): the same file under its name (a hard
#: link), or a download of its own.
SHARED_LINK = 'link'
SHARED_DOWNLOAD = 'download'
SHARED_CHOICES = (SHARED_LINK, SHARED_DOWNLOAD)
DEFAULT_SHARED = SHARED_LINK
#: YouTube has H.264, which every browser and media server plays, up to
#: this height; a taller picture is VP9 or AV1.
_H264_HEIGHT = 1080
#: YouTube Music's type for an artist's official music video.
OFFICIAL_TYPE = 'MUSIC_VIDEO_TYPE_OMV'

#: Words that make a video something other than the song's own video -
#: unless the song's title says it too. "Live" is not one: the song
#: filmed on stage is its video, after a music video (:data:`KIND_LIVE`).
_OTHER_VERSION_RE = re.compile(
    r'\b(lyrics?|letra|cover|karaoke|reaction|remix|instrumental|'
    r'slowed|sped[ -]?up|nightcore|8d|audio|visuali[sz]er|tutorial|'
    r'teaser|trailer|shorts?|acoustic|performance|session)\b',
    re.IGNORECASE,
)
#: Words of a video about the song rather than of it: someone playing
#: along ("Drum Playthrough", "Guitar Cam"), a look behind the scenes, a
#: talk, a lesson, a part of it. Matched against a title, and against a
#: word :func:`_words` took out of one (spaces and dashes dropped).
_ABOUT_SONG_RE = re.compile(
    r'\b(?:play[ -]?throughs?|(?:drum|guitar|bass|vocal)s?[ -]?cams?|'
    r'making[ -]?of|behind[ -]?the[ -]?scenes|rehearsals?|interviews?|'
    r'studio[ -]?(?:diary|diaries|reports?|updates?|vlogs?)|lessons?|'
    r'isolated|snippets?|story[ -]?videos?)\b',
    re.IGNORECASE,
)
#: Kinds of version a title can name, each a recording of its own: a
#: song in one gets no video of another or of none, in either direction
#: (:func:`other_version`). Whole words of the casefolded title, also
#: written as one word with "version" ("Akustikversion").
_VERSION_MARKS = {
    'remix': (
        r'remix(?:e[ds])?|re-?mix|rmx|reboot|rework(?:ed)?|reimagined|'
        r'bootleg|mash-?up'
    ),
    'live': r'live|ao vivo|en vivo|en directo',
    'instrumental': r'instrumental|intrumental|karaoke',
    'piano': r'piano|klavier',
    'acoustic': r'acoustic|akustik|akustisch|ac[uú]stic[oa]|unplugged',
    'orchestral': (
        r'orchestral|orchestra|orchester|symphonic|symphonisch|sinfonisch'
    ),
    'a cappella': r'a ?cap+ell?a',
    'demo': r'demo',
    'slowed': r'slowed|reverb(?:ed)?|sped[ -]?up|nightcore|8d',
}
_VERSION_MARK_RE = re.compile(
    '|'.join(
        rf'(?P<{name.replace(" ", "_")}>\b(?:{words})(?:-?(?:version|fassung))?\b)'
        for name, words in _VERSION_MARKS.items()
    )
)
#: "Mix" is a remix unless the word in front says it is the plain song
#: ("Radio Mix", "Original Mix").
_MIX_RE = re.compile(r"(?:\b([\w']+)\s+)?(?<![\w-])mix\b")
_PLAIN_MIX = frozenset({
    'radio',
    'single',
    'album',
    'original',
    'video',
    'main',
    'clean',
    'explicit',
    'stereo',
    'mono',
    'edit',
})
#: A version a title names on its own: "(History Edition)", "(Nackt III
#: Version)", "- Black Metal Version".
_NAMED_VERSION_RE = re.compile(
    r'[\(\[]([^\(\)\[\]]*\b(?:version|edition|fassung|versi[oó]n|vers[aã]o))'
    r'\s*[\)\]]'
    r'|\s-\s([^\(\)\[\]]*\b(?:version|edition|fassung))\s*$'
)
#: Words that make a named version another pressing, cut or release of
#: the same recording: "(Single Version)", "(Deluxe Edition)".
_SAME_RECORDING_RE = re.compile(
    r'\b(single|album|radio|video|clip|original|remaster(?:ed)?|'
    r're-?recorded|explicit|clean|dirty|censored|uncensored|bonus|deluxe|'
    r'standard|extended|short|long|full|hd|4k|edit(?:ed)?|mono|stereo|'
    r"special|limited|anniversary|expanded|collector'?s|tour|digital|"
    r'vinyl|cd|lp|ep|official|main)\b'
)
#: A title that says it is the artist's own upload.
_OFFICIAL_WORD_RE = re.compile(
    r'official|oficial|officiel|offiziell', re.IGNORECASE
)
#: Bracketed decorations of a video title: "(Official Music Video)",
#: "[4K Remaster]", "(Clip officiel)".
_DECORATION_RE = re.compile(
    r'\s*[\(\[][^\)\]]*\b(official|oficial|officiel|video|vídeo|clip|mv|'
    r'hd|4k|hq|remaster(?:ed)?)\b[^\)\]]*[\)\]]',
    re.IGNORECASE,
)
#: What a video shows, as far as its title says (:func:`title_kind`):
#: the song filmed, filmed on stage, its words on screen, a picture to
#: its audio ("Official Audio", a visualizer), or something about the
#: song rather than the song (a playthrough, a making-of).
KIND_VIDEO = 'video'
KIND_LIVE = 'live'
KIND_LYRIC = 'lyric'
KIND_AUDIO = 'audio'
KIND_OTHER = 'other'
#: What a song's video can be: the rest never is one.
_SONG_KINDS = (KIND_VIDEO, KIND_LIVE, KIND_LYRIC)
_LYRIC_WORDS = frozenset({'lyric', 'lyrics', 'letra'})
_AUDIO_WORDS = frozenset({'audio', 'visualizer', 'visualiser'})
#: Where a video's own title is read: YouTube's oEmbed answer, which
#: needs no key and is not the player API the bot check guards. YouTube
#: Music lists an artist's lyric video or "official audio" upload under
#: the song's plain name, typed as the official music video; what it is
#: only stands in the title the video has on YouTube.
_TITLE_URL = 'https://www.youtube.com/oembed'
_WATCH_URL = 'https://www.youtube.com/watch?v={}'
#: The three frames YouTube keeps of every video, taken at a quarter,
#: half and three quarters of its length (120x90 JPEGs on its image
#: host, not the API the bot check guards).
_FRAME_URL = 'https://i.ytimg.com/vi/{}/{}.jpg'
#: With fewer of them than this nothing is said about the video.
_FRAMES_NEEDED = 3
_VIDEO_ID_RE = re.compile(r'[A-Za-z0-9_-]{11}')
_SSIM_RE = re.compile(r'\bAll:([0-9.]+)')
#: How alike (SSIM, 1 = the same picture) those frames are at least when
#: the "video" is one picture held for the whole song. Measured: a logo
#: or a cover 0.98 and up, one with dust or a shimmer drifting over it
#: 0.95 to 0.98, words changing on a backdrop that stays 0.90 to 0.98
#: (one of the two pairs under 0.94 each time), a cover in front of an
#: animation 0.3 to 0.8, a filmed video 0.2 to 0.65.
STILL_SSIM = 0.94
#: Search hits looked at for a song before it counts as having no video:
#: the real video usually sits right behind the artist's own upload of
#: the song over its cover, which ranks first for being exactly as long.
STILL_TRIES = 3
#: Live videos a song gets at most on their own (``music_video_more_live``):
#: a band with dozens of festival uploads doesn't fill the disk. Every
#: live video it has counts, those picked by hand too; none is removed.
MAX_LIVE_VIDEOS = 3
#: Search hits a look for more live videos reads at most: each one is a
#: question to YouTube for its title, and one for its frames.
LIVE_TRIES = 4
#: The artist list of ``music_video_artists``: how many names, how long.
_ARTISTS_MAX = 1000
_ARTIST_NAME_MAX = 200
#: Characters a file name can't hold on common filesystems.
_UNSAFE_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_VARIABLE_RE = re.compile(r'\{([a-z_]+)\}')
#: Tolerated length difference (s) before the artist's own video counts
#: as another cut: a single edit up to this much shorter, a story around
#: the song up to twice its length and this much more.
_LENGTH_SLACK = 45
#: The same for an upload that isn't the artist's own: talk about the
#: song, a live recording or another cut is seldom this close.
_UPLOAD_LENGTH_SLACK = 30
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


def clean_quality(value: Any) -> str:
    """*value* as a quality a video is saved in (``1080``, ``1080p`` or
    1080 all mean 1080p), else the default."""

    text = str(value if value is not None else '').strip().lower()
    text = text.removesuffix('p')
    return text if text in QUALITIES else DEFAULT_QUALITY


def clean_shared(value: Any) -> str:
    """*value* as how a video another song has saved is given to the next
    song (``music_video_shared``): ``link`` or ``download``, else the
    default."""

    text = value.strip().lower() if isinstance(value, str) else ''
    return text if text in SHARED_CHOICES else DEFAULT_SHARED


def links_shared(settings: dict[str, Any]) -> bool:
    """Whether a video another song has saved is linked rather than
    downloaded again (``music_video_shared``)."""

    return clean_shared(settings.get('music_video_shared')) == SHARED_LINK


def clean_kind(value: Any) -> str:
    """*value* as a kind a song's video can have: a live or a lyric
    video, else a music video."""

    return value if value in _SONG_KINDS else KIND_VIDEO


def lyric_videos_on(settings: dict[str, Any]) -> bool:
    """Whether a lyric video may stand in for a song without a music
    video (``music_video_lyric_videos``)."""

    return settings.get('music_video_lyric_videos') is True


def clean_artists(value: Any) -> list[str]:
    """*value* as the artists music videos are limited to
    (``music_video_artists``): names from a list, or from a text with
    one to a line or ``;`` between them - a comma is part of a name.
    Each name once, whatever its case."""

    if isinstance(value, str):
        value = re.split(r'[;\n]', value)
    if not isinstance(value, (list, tuple)):
        return []
    names: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            continue
        name = item.strip()[:_ARTIST_NAME_MAX]
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            names.append(name)
    return names[:_ARTISTS_MAX]


def _names_of(song: dict[str, Any]) -> set[str]:
    """Every name *song* (a download's song row or a library entry)
    gives its artists by: each of ``artists``, the album artist, and the
    artist tag whole and split where Downtify joins several."""

    names = [str(a) for a in song.get('artists') or [] if a]
    names.append(str(song.get('album_artist') or ''))
    artist = str(song.get('artist') or '')
    names.append(artist)
    for separator in (';', ' / ', ', '):
        names.extend(artist.split(separator))
    return {name.strip().casefold() for name in names if name.strip()}


def artist_wanted(only: Any, song: dict[str, Any]) -> bool:
    """Whether *song* gets a music video with the artist list *only*
    (``music_video_artists``): always when the list is empty, else when
    one of the song's artists is on it."""

    listed = {name.casefold() for name in clean_artists(only)}
    return not listed or bool(listed & _names_of(song))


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


def _words(text: str) -> set[str]:
    """The other-version and about-the-song words in *text*, casefolded,
    spaces and dashes dropped: "Play-Through" is "playthrough"."""

    return {
        re.sub(r'[\s-]+', '', word.casefold())
        for pattern in (_OTHER_VERSION_RE, _ABOUT_SONG_RE)
        for word in pattern.findall(text)
    }


def _extra_words(video_title: str, song_title: str) -> set[str]:
    """The other-version and about-the-song words *video_title* has and
    the song's own title doesn't."""

    return _words(video_title) - _words(song_title)


def _about_song(words: set[str]) -> bool:
    """Whether one of *words* (:func:`_words`) makes a video about the
    song rather than of it."""

    return any(_ABOUT_SONG_RE.fullmatch(word) for word in words)


#: A title's name part ends where a bracket or " - " starts: "Night Drive
#: (Live)" is named "Night Drive", "Live Forever" is named so.
_NAME_END_RE = re.compile(r'\s*(?:[\(\[]|\s[-–]\s)')
#: A title's mention of the stage: a bracket with "live" in it ("(Live
#: at Wembley)"), else everything from its last "live" on ("LIVE
#: (Offenbach)", "live in Stuttgart - World Tour").
_LIVE_BRACKET_RE = re.compile(
    r'\s*[\(\[][^\(\)\[\]]*\blive\b[^\(\)\[\]]*[\)\]]', re.IGNORECASE
)
_LIVE_TAIL_RE = re.compile(
    r'\s+(?:[-–]\s*)?\blive\b(?!.*\blive\b).*$', re.IGNORECASE
)


def _live_count(title: Any, names: Iterable[Any] = ()) -> int:
    return _version_marks(_without_names(title, names))['live']


def is_live_song(title: Any, names: Iterable[Any] = ()) -> bool:
    """Whether the song titled *title* is a live recording: "Night Drive
    (Live)", but not "Live Forever"."""

    name = _NAME_END_RE.split(str(title or ''), maxsplit=1)[0]
    return _live_count(title, names) > _live_count(name, names)


def _live_take(
    video_title: Any, song_title: Any, names: Iterable[Any] = ()
) -> bool:
    """Whether *video_title* says the video was filmed on stage, more
    often than the song's own name does: "(Live at Wembley)" for "Night
    Drive" or for "Night Drive (Live)", not "Live Forever" for itself."""

    name = _NAME_END_RE.split(str(song_title or ''), maxsplit=1)[0]
    return _live_count(video_title, names) > _live_count(name, names)


def _without_live(video_title: str, song_title: str) -> str:
    """*video_title* without its mention of the stage, to be compared
    with the song titled *song_title*, which wasn't recorded on one: the
    word "live" its own name has stays."""

    text = _LIVE_BRACKET_RE.sub('', video_title).strip()
    if _live_take(text, song_title):
        text = _LIVE_TAIL_RE.sub('', text).strip()
    return text or video_title


def _without_names(title: Any, names: Iterable[Any]) -> str:
    """*title* casefolded, without the artist *names* in it: "Little Mix"
    or "Electric Light Orchestra" name no version."""

    text = str(title or '').casefold()
    for name in sorted(
        {str(name or '').casefold().strip() for name in names},
        key=len,
        reverse=True,
    ):
        if name:
            text = text.replace(name, ' ')
    return text


def _version_marks(text: str) -> Counter[str]:
    """How often the casefolded *text* names each kind of version
    (:data:`_VERSION_MARKS`): a count, so that "Live Forever (Live)" is
    not "Live Forever"."""

    marks: Counter[str] = Counter(
        found.lastgroup or '' for found in _VERSION_MARK_RE.finditer(text)
    )
    for found in _MIX_RE.finditer(text):
        if (found.group(1) or '') not in _PLAIN_MIX:
            marks['remix'] += 1
    return marks


def _named_versions(text: str) -> frozenset[str]:
    """The versions the casefolded *text* names on its own, other than a
    kind of :data:`_VERSION_MARKS` or another pressing of the same
    recording."""

    names = set()
    for found in _NAMED_VERSION_RE.finditer(text):
        name = re.sub(r'\s+', ' ', found.group(1) or found.group(2)).strip()
        if _VERSION_MARK_RE.search(name) or _SAME_RECORDING_RE.search(name):
            continue
        names.add(name)
    return frozenset(names)


def other_version(
    video_title: Any, song_title: Any, *, names: Iterable[Any] = ()
) -> bool:
    """Whether the video titled *video_title* is another version than the
    song titled *song_title*: a remix, live, instrumental, piano,
    acoustic, orchestral, a cappella, demo or slowed take on one side and
    not on the other (or not as often), or a version named on one side
    only ("(History Edition)"). Another pressing or cut of the same
    recording ("Single Version", "Radio Edit", "Remastered") is none.
    The artist *names* in either title are left out first."""

    names = list(names)
    video = _without_names(video_title, names)
    song = _without_names(song_title, names)
    return _version_marks(video) != _version_marks(song) or (
        _named_versions(video) != _named_versions(song)
    )


def another_take(
    video_title: Any, song_title: Any, *, names: Iterable[Any] = ()
) -> bool:
    """Whether the video titled *video_title* can't be the song's video
    for being another version (:func:`other_version`). The song filmed
    on stage is not one: a studio recording may have a live video, after
    a music video. A live recording still has only a live one."""

    names = list(names)
    if is_live_song(song_title, names) or not _live_take(
        video_title, song_title, names
    ):
        return other_version(video_title, song_title, names=names)
    video = _without_names(video_title, names)
    song = _without_names(song_title, names)
    video_marks = _version_marks(video)
    song_marks = _version_marks(song)
    del video_marks['live'], song_marks['live']
    return video_marks != song_marks or (
        _named_versions(video) != _named_versions(song)
    )


def listed_as_another_take(
    listed_title: Any,
    song_title: Any,
    youtube_title: Any = '',
    *,
    names: Iterable[Any] = (),
) -> bool:
    """Whether the video YouTube Music lists as *listed_title* is another
    version than the song (:func:`another_take`), with the title its
    uploader gave it on YouTube (*youtube_title*) as the last word: a
    version only the listing names - an album's edition copied onto the
    video, "(Gold Edition)" - makes none. Without that title (``''``)
    the listing decides."""

    names = list(names)
    if not another_take(listed_title, song_title, names=names):
        return False
    youtube = str(youtube_title or '').strip()
    return not youtube or another_take(youtube, song_title, names=names)


def length_fits(
    song_seconds: Any, video_seconds: Any, *, official: bool
) -> bool:
    """Whether a video *video_seconds* long can be the song's own, which
    is *song_seconds* long: the artist's own (*official*) up to 45 s
    shorter and up to twice as long and 45 s more, anyone else's within
    30 s either way. A length that isn't known says nothing."""

    try:
        song = float(song_seconds or 0)
        video = float(video_seconds or 0)
    except (TypeError, ValueError):
        return True
    if song <= 0 or video <= 0:
        return True
    if not official:
        return abs(video - song) <= _UPLOAD_LENGTH_SLACK
    return song - _LENGTH_SLACK <= video <= song * 2 + _LENGTH_SLACK


def _clock(seconds: float) -> str:
    total = int(round(seconds))
    return f'{total // 60}:{total % 60:02d}'


#: :func:`find_mismatch`'s answer for another version of the song.
ANOTHER_VERSION = 'The video is another version of the song'


def find_mismatch(
    find: dict[str, Any], song: dict[str, Any], youtube_title: str = ''
) -> str:
    """Why the video *find* (a :meth:`MusicVideos.find` row) is not the
    song's after all by the rules in force, ``''`` when it is: its title
    says it is about the song or only its audio (:func:`title_kind`), it
    is another version (:func:`listed_as_another_take`, with the video's
    own *youtube_title* when it was read), or too far from the song's
    length (:func:`length_fits`). Offline: a list made under older rules
    is checked again before anything is downloaded. *song* is the song
    as its file's tags say (``name``, ``duration``)."""

    return _mismatch(find, song, youtube_title)[1]


def _mismatch(
    find: dict[str, Any], song: dict[str, Any], youtube_title: str = ''
) -> tuple[str, str]:
    """:func:`find_mismatch`, with why as a word too: ``about``,
    ``audio``, ``version`` or ``length`` (``''`` with no note)."""

    title = str(
        song.get('name') or song.get('title') or find.get('song_title') or ''
    )
    video_title = str(find.get('video_title') or '')
    names = [
        find.get('song_artist'),
        find.get('video_artist'),
        song.get('artist'),
        *(song.get('artists') or ()),
    ]
    kind = title_kind(video_title, title, names=names)
    if kind == KIND_OTHER:
        return 'about', 'The video is about the song, not its music video'
    if kind == KIND_AUDIO:
        return 'audio', 'The video is only the song with a picture'
    if listed_as_another_take(video_title, title, youtube_title, names=names):
        return 'version', ANOTHER_VERSION
    seconds = int(find.get('seconds') or 0)
    try:
        duration = float(song.get('duration') or 0)
    except (TypeError, ValueError):
        duration = 0.0
    official = bool(find.get('official')) or bool(
        _OFFICIAL_WORD_RE.search(video_title)
    )
    if not length_fits(duration, seconds, official=official):
        return (
            'length',
            f'The video is {_clock(seconds)} long, the song {_clock(duration)}',
        )
    return '', ''


def judge_choice(card: dict[str, Any], song: dict[str, Any]) -> dict[str, str]:
    """What the video *card* (a search card) is, offered for *song* (a
    library row: ``title``, ``artist``, ``duration``): its ``kind``
    (:func:`title_kind`, ``''`` when it has no title) and a ``note`` on
    why it may not be the song's video (:func:`find_mismatch`), with its
    ``reason`` as a word (``about``, ``audio``, ``version``, ``length``),
    both ``''`` when nothing says so. A note warns; the choice is still
    the user's."""

    video_title = str(card.get('title') or '')
    if not video_title:
        return {'kind': '', 'note': '', 'reason': ''}
    title = str(song.get('title') or song.get('name') or '')
    names = [song.get('artist'), *(card.get('song_artists') or ())]
    find = {
        'video_title': video_title,
        'seconds': card.get('duration_seconds') or 0,
        'official': bool(card.get('official')),
        'song_artist': song.get('artist'),
        'video_artist': ', '.join(card.get('artists') or ()),
    }
    reason, note = _mismatch(find, {**song, 'name': title})
    return {
        'kind': title_kind(video_title, title, names=names),
        'note': note,
        'reason': reason,
    }


def title_kind(
    video_title: Any, song_title: Any, *, names: Iterable[Any] = ()
) -> str:
    """What *video_title* says the video shows: something about the song
    rather than the song (:data:`KIND_OTHER`: a playthrough, a making-of,
    an interview), the song's words (:data:`KIND_LYRIC`), a picture to
    its audio (:data:`KIND_AUDIO`: "Official Audio", a visualizer), the
    song filmed on stage (:data:`KIND_LIVE`), or nothing either way
    (:data:`KIND_VIDEO`). A word the song's own title has says nothing
    about the video, nor do the artist *names*; another take (a remix, a
    cover) is not read here."""

    video_title = str(video_title or '')
    song_title = str(song_title or '')
    extra = _extra_words(video_title, song_title)
    if _about_song(extra):
        return KIND_OTHER
    if extra & _LYRIC_WORDS:
        return KIND_LYRIC
    if extra & _AUDIO_WORDS:
        return KIND_AUDIO
    if _live_take(video_title, song_title, names):
        return KIND_LIVE
    return KIND_VIDEO


def rank_videos(
    rows: list[dict[str, Any]],
    *,
    title: str,
    artists: list[str],
    duration: Optional[float],
    titles_match: Callable[[Any, Any], bool],
    artists_overlap: Callable[[list[str], dict[str, Any]], bool],
    lyric_videos: bool = False,
    youtube_title: Optional[Callable[[str], str]] = None,
) -> list[dict[str, Any]]:
    """The search rows that can be the song's music video, the likeliest
    first: a music video before the song filmed on stage, which a studio
    recording may have too; then an official one before a fan's, then
    the one nearest the song's length. With *lyric_videos* a row titled
    as a lyric video can be it too, after every row that isn't one.

    *titles_match* / *artists_overlap* are the same comparisons the audio
    match uses (:mod:`downtify.sources.providers`), passed in to keep this pure.
    So is *youtube_title*, which reads a video's title on YouTube: a row
    listed as another version is kept when its uploader's title names
    none (:func:`listed_as_another_take`). Without it the listing decides.
    """

    live_song = is_live_song(title, artists)
    ranked: list[tuple[tuple[int, int, int, float], dict[str, Any]]] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get('videoId'):
            continue
        raw_title = str(row.get('title') or '')
        names = [*artists, *_row_artists(row)]
        extra = _extra_words(raw_title, title)
        lyric = bool(extra) and extra <= _LYRIC_WORDS
        if extra and not (lyric and lyric_videos):
            continue
        listed_other = another_take(raw_title, title, names=names)
        if listed_other and youtube_title is None:
            continue
        # A studio recording's live video: named after the song, then
        # where it was filmed.
        live = not live_song and _live_take(raw_title, title, names)
        shown = clean_video_title(raw_title)
        if not titles_match(
            title, _without_live(shown, title) if live else shown
        ):
            continue
        if not artists_overlap(artists, row):
            continue
        length = _seconds(row)
        gap = abs(length - duration) if length and duration else 0.0
        official = row.get('videoType') == OFFICIAL_TYPE or bool(
            _OFFICIAL_WORD_RE.search(raw_title)
        )
        if not length_fits(duration, length, official=official):
            continue
        # Asked last, of the rows that fit otherwise.
        if listed_other and listed_as_another_take(
            raw_title,
            title,
            youtube_title(str(row['videoId'])) if youtube_title else '',
            names=names,
        ):
            continue
        ranked.append((
            (1 if lyric else 0, 1 if live else 0, 0 if official else 1, gap),
            row,
        ))
    # Stable: of two equally good rows the search's own order decides.
    ranked.sort(key=lambda item: item[0])
    return [row for _rank, row in ranked]


def pick_video(
    rows: list[dict[str, Any]],
    *,
    title: str,
    artists: list[str],
    duration: Optional[float],
    titles_match: Callable[[Any, Any], bool],
    artists_overlap: Callable[[list[str], dict[str, Any]], bool],
) -> Optional[dict[str, Any]]:
    """The search row that is the song's music video going by the search
    alone (:func:`rank_videos`), or ``None``."""

    ranked = rank_videos(
        rows,
        title=title,
        artists=artists,
        duration=duration,
        titles_match=titles_match,
        artists_overlap=artists_overlap,
    )
    return ranked[0] if ranked else None


def watch_url(video_id: Any) -> str:
    """Where the video *video_id* plays on YouTube, ``''`` when it is
    not shaped like a video id."""

    video_id = str(video_id or '').strip()
    if not _VIDEO_ID_RE.fullmatch(video_id):
        return ''
    return _WATCH_URL.format(video_id)


def _oembed(video_id: str) -> dict[str, Any]:
    """What YouTube's oEmbed says about the video *video_id* (network):
    ``title``, ``author_name`` (the channel), ``thumbnail_url``; ``{}``
    when it says nothing: no such video, embedding switched off, YouTube
    unreachable."""

    url = watch_url(video_id)
    if not url:
        return {}
    try:
        response = httpx.get(
            _TITLE_URL, params={'format': 'json', 'url': url}, timeout=10
        )
        if response.status_code != httpx.codes.OK:
            return {}
        answer = response.json()
    except (httpx.HTTPError, ValueError):
        logger.debug('No YouTube title for {}', video_id)
        return {}
    return answer if isinstance(answer, dict) else {}


def youtube_title(video_id: str) -> str:
    """The title the video *video_id* has on YouTube itself (network),
    ``''`` when it can't be read: no such video, embedding switched off,
    YouTube unreachable."""

    return str(_oembed(video_id).get('title') or '').strip()


#: Of two titles that say different things, the first kind here wins.
_KIND_WEIGHT = (KIND_OTHER, KIND_LYRIC, KIND_AUDIO, KIND_LIVE)


def strongest_kind(kinds: Iterable[str]) -> str:
    """The kind of :data:`_KIND_WEIGHT` the first of *kinds* says, else
    :data:`KIND_VIDEO`."""

    found = set(kinds)
    return next((kind for kind in _KIND_WEIGHT if kind in found), KIND_VIDEO)


def video_kind(
    video_id: str,
    song_title: Any,
    listed_title: Any = '',
    *,
    names: Iterable[Any] = (),
    read: Optional[Callable[[str], str]] = None,
) -> str:
    """What the video *video_id* shows (:func:`title_kind`), by the title
    YouTube Music lists it under (*listed_title*) and the one it has on
    YouTube (network; through *read* when given, which may know it
    already). ``KIND_VIDEO`` whenever neither title says: a video is
    only left out or named live on evidence."""

    names = list(names)
    own = (read or youtube_title)(video_id)
    return strongest_kind((
        title_kind(listed_title, song_title, names=names),
        title_kind(own, song_title, names=names),
    ))


def title_reader() -> Callable[[str], str]:
    """:func:`youtube_title` that asks about each video once."""

    titles: dict[str, str] = {}

    def read(video_id: str) -> str:
        if video_id not in titles:
            titles[video_id] = youtube_title(video_id)
        return titles[video_id]

    return read


def preview_frames(video_id: str) -> list[bytes]:
    """The three frames YouTube keeps of *video_id* (network), fewer
    when one can't be had."""

    if not _VIDEO_ID_RE.fullmatch(video_id or ''):
        return []
    frames: list[bytes] = []
    for number in (1, 2, 3):
        try:
            response = httpx.get(
                _FRAME_URL.format(video_id, number), timeout=10
            )
        except httpx.HTTPError:
            logger.debug('No preview frame {} of {}', number, video_id)
            break
        if response.status_code != httpx.codes.OK or not response.content:
            break
        frames.append(response.content)
    return frames


def _likeness(first: bytes, second: bytes) -> Optional[float]:
    """How alike two frames are (SSIM: 1 = the same picture), or
    ``None`` when ffmpeg can't say."""

    if first == second:
        return 1.0
    try:
        with tempfile.TemporaryDirectory(prefix='downtify-frames-') as tmp:
            paths = [Path(tmp) / 'a.jpg', Path(tmp) / 'b.jpg']
            paths[0].write_bytes(first)
            paths[1].write_bytes(second)
            log = subprocess.run(
                [
                    'ffmpeg',
                    '-hide_banner',
                    '-nostats',
                    '-i',
                    str(paths[0]),
                    '-i',
                    str(paths[1]),
                    '-lavfi',
                    'ssim',
                    '-f',
                    'null',
                    '-',
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            ).stderr
    except (OSError, subprocess.SubprocessError):
        logger.opt(exception=True).debug('Could not compare two frames')
        return None
    found = _SSIM_RE.search(str(log or ''))
    return float(found.group(1)) if found else None


def is_still_image(video_id: str) -> bool:
    """Whether *video_id* shows one picture from start to end - a logo,
    the cover - where a video should be (network). Such an upload is the
    song again, not its music video.

    ``False`` whenever it can't be told (no frames, no ffmpeg): a video
    is only left out on evidence."""

    frames = preview_frames(video_id)
    if len(frames) < _FRAMES_NEEDED:
        return False
    for first, second in zip(frames, frames[1:]):
        likeness = _likeness(first, second)
        if likeness is None or likeness < STILL_SSIM:
            return False
    return True


def search_query(song: dict[str, Any]) -> str:
    title = str(song.get('name') or song.get('title') or '').strip()
    artist = _artist_of(song).strip()
    return f'{artist} {title} official music video'.strip()


def find_video(
    song: dict[str, Any],
    *,
    strict: bool = False,
    lyric_videos: bool = False,
    kinds: Optional[tuple[str, ...]] = None,
) -> Optional[dict[str, Any]]:
    """Look *song*'s music video up on YouTube Music (network): the
    likeliest search hit that is a video - not a still image
    (:func:`is_still_image`), and by its own YouTube title not an
    "official audio" upload, a playthrough or the like, or a lyric video
    (:func:`video_kind`). The song filmed on stage is taken when the
    hits looked at hold no music video (for a live recording, first);
    with *lyric_videos* a lyric video after that. The row has ``kind``:
    which of them it is. With *strict* a search that failed raises,
    rather than counting as "no video". *kinds* takes only those, in
    that order (the official video beside a live one: ``(video,)``)."""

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
    rows = providers.search_music_videos(search_query(song), strict=strict)
    read = title_reader()
    ranked = rank_videos(
        rows,
        title=title,
        artists=artists,
        duration=duration,
        titles_match=providers.titles_match,
        artists_overlap=providers.artists_overlap,
        lyric_videos=lyric_videos,
        youtube_title=read,
    )
    # Which kind the song wants most, which will do while it has none.
    wanted = kinds or (
        (KIND_LIVE, KIND_VIDEO)
        if is_live_song(title, artists)
        else (KIND_VIDEO, KIND_LIVE)
    ) + ((KIND_LYRIC,) if lyric_videos else ())
    looked_at: set[str] = set()
    best: dict[str, dict[str, Any]] = {}
    for row in ranked:
        video_id = str(row['videoId'])
        if video_id in looked_at:
            continue
        if len(looked_at) >= STILL_TRIES:
            break
        looked_at.add(video_id)
        kind = video_kind(
            video_id,
            title,
            row.get('title'),
            names=[*artists, *_row_artists(row)],
            read=read,
        )
        if kind not in wanted or kind in best:
            logger.info(
                'Music video: {} for "{}" is {}, not taken',
                video_id,
                title,
                _KIND_NOTES.get(kind, kind),
            )
            continue
        if is_still_image(video_id):
            logger.info(
                'Music video: {} for "{}" is a still image, not a video',
                video_id,
                title,
            )
            continue
        best[kind] = {**row, 'kind': kind}
        if kind == wanted[0]:
            break
    return next((best[kind] for kind in wanted if kind in best), None)


def live_query(song: dict[str, Any]) -> str:
    title = str(song.get('name') or song.get('title') or '').strip()
    artist = _artist_of(song).strip()
    return f'{artist} {title} live'.strip()


def find_live_videos(
    song: dict[str, Any], *, have: Collection[str], want: int
) -> list[dict[str, Any]]:
    """Look *song* up on YouTube Music filmed on stage (network, one
    search): up to *want* live videos it doesn't have (no id in *have*),
    by the rules a new download's video is picked with
    (:func:`rank_videos`: the artist's or their label's upload, the
    song's length, no other version), that their own YouTube title calls
    live (:func:`video_kind`) and that aren't one picture
    (:func:`is_still_image`). Each row has ``kind`` and
    ``youtube_title``. A live recording is not looked up: all its videos
    are live ones. At most :data:`LIVE_TRIES` hits are read. A search
    that failed raises."""

    title = str(song.get('name') or song.get('title') or '').strip()
    artists = [str(a) for a in song.get('artists') or [] if a] or (
        [_artist_of(song)] if _artist_of(song) else []
    )
    if not title or want <= 0 or is_live_song(title, artists):
        return []
    try:
        duration = float(song.get('duration') or 0) or None
    except (TypeError, ValueError):
        duration = None
    rows = providers.search_music_videos(live_query(song), strict=True)
    read = title_reader()
    ranked = rank_videos(
        rows,
        title=title,
        artists=artists,
        duration=duration,
        titles_match=providers.titles_match,
        artists_overlap=providers.artists_overlap,
        youtube_title=read,
    )
    looked_at: set[str] = set()
    taken: list[dict[str, Any]] = []
    for row in ranked:
        video_id = str(row['videoId'])
        if video_id in have or video_id in looked_at:
            continue
        if len(looked_at) >= LIVE_TRIES:
            break
        looked_at.add(video_id)
        kind = video_kind(
            video_id,
            title,
            row.get('title'),
            names=[*artists, *_row_artists(row)],
            read=read,
        )
        if kind != KIND_LIVE:
            logger.info(
                'Live videos: {} for "{}" is not one ({})',
                video_id,
                title,
                kind,
            )
            continue
        if is_still_image(video_id):
            logger.info(
                'Live videos: {} for "{}" is a still image', video_id, title
            )
            continue
        taken.append({
            **row,
            'kind': KIND_LIVE,
            'youtube_title': read(video_id),
        })
        if len(taken) >= want:
            break
    return taken


#: How the log names a video that isn't taken.
_KIND_NOTES = {
    KIND_VIDEO: 'a music video after another',
    KIND_LIVE: 'a live video after another',
    KIND_LYRIC: 'a lyric video',
    KIND_AUDIO: 'only its audio',
    KIND_OTHER: 'about the song (a playthrough or the like)',
}


def found_video(row: Any, song: dict[str, Any]) -> Optional[dict[str, Any]]:
    """The search row :func:`find_video` picked for *song*, as the row
    :meth:`MusicVideos.remember_find` keeps: what an admin needs to see
    to decide whether to save it. ``None`` when it names no video."""

    card = video_result(row)
    if card is None:
        return None
    return {
        'video_id': card['video_id'],
        'video_title': card['title'],
        'video_artist': ', '.join(card['artists']),
        'seconds': card['duration_seconds'] or 0,
        'official': card['official'],
        'kind': clean_kind(row.get('kind')),
        'song_title': str(song.get('name') or song.get('title') or ''),
        'song_artist': _artist_of(song),
    }


# ── Search results ──────────────────────────────────────────────────


def valid_video_id(value: Any) -> str:
    """*value* when it is shaped like a YouTube video id, else ``''``."""

    text = str(value or '').strip()
    return text if _VIDEO_ID_RE.fullmatch(text) else ''


_LIVE_LINK_RE = re.compile(r'/live/([A-Za-z0-9_-]{11})(?:[?#&/]|$)')


def video_id_from_link(text: Any) -> str:
    """The id of the one video a pasted YouTube or YouTube Music link
    (``watch?v=``, ``youtu.be/``, ``/shorts/``, ``/live/``) or a bare id
    names, ``''`` for anything else: a playlist, an album, a channel,
    another site, words to search for."""

    text = str(text or '').strip()
    if valid_video_id(text):
        return text
    found = providers.parse_youtube_url(text)
    if found is not None and found[0] == 'track':
        return valid_video_id(found[1])
    live = _LIVE_LINK_RE.search(text)
    if live and any(host in text for host in ('youtube.com', 'youtu.be')):
        return live.group(1)
    return ''


def link_card(video_id: str) -> dict[str, Any]:
    """The video *video_id*, named by a pasted link, as a search card
    (:func:`video_result`'s shape) from what YouTube's oEmbed says about
    it (network). Its length isn't known; a video oEmbed says nothing
    about (private, not embeddable) still gets a card, without title."""

    about = _oembed(video_id)
    title = str(about.get('title') or '').strip()
    channel = str(about.get('author_name') or '').strip()
    artists = [channel] if channel else []
    return {
        'video_id': video_id,
        'title': title,
        'song_title': title,
        'artists': artists,
        'song_artists': artists,
        'duration': '',
        'duration_seconds': None,
        'thumbnail_url': str(about.get('thumbnail_url') or '')
        or f'https://i.ytimg.com/vi/{video_id}/hqdefault.jpg',
        'official': False,
        'views': '',
        'url': watch_url(video_id),
    }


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
        'url': watch_url(video_id),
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


def ydl_video_options(
    base: dict[str, Any], container: str, quality: str = DEFAULT_QUALITY
) -> dict[str, Any]:
    """*base* (the audio download's yt-dlp options: cookies, clients,
    retries) set up for a video no taller than *quality*.

    Up to 1080p it is H.264 and AAC first, so browsers and media servers
    play it. Above that YouTube has no H.264: the tallest picture is
    taken whatever its codec - at the same height still H.264 before the
    others, and the plain picture before its HDR twin, which looks
    washed out on a screen that isn't HDR."""

    opts = dict(base)
    quality = clean_quality(quality)
    tallest = None if quality == QUALITY_BEST else int(quality)
    height = '' if tallest is None else f'[height<={tallest}]'
    if tallest is not None and tallest <= _H264_HEIGHT:
        opts['format'] = (
            f'bv*{height}[vcodec^=avc1]+ba[ext=m4a]/'
            f'b{height}[ext=mp4]/bv*{height}+ba/b{height}/b'
        )
    else:
        # The last resort is any video at all, named once.
        steps = [f'bv*{height}+ba[ext=m4a]', f'bv*{height}+ba']
        steps += [f'b{height}'] if height else []
        opts['format'] = '/'.join([*steps, 'b'])
        opts['format_sort'] = ['res', 'fps', 'hdr:SDR', 'vcodec:h264']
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


#: Columns ``music_videos`` gained after its first version. What its
#: YouTube title says the video is (:func:`title_kind`, ``''`` when it
#: wasn't checked), that title, and whether an admin keeps it as it is.
_SAVED_COLUMNS = (
    ('crop', "TEXT NOT NULL DEFAULT ''"),
    ('kind', "TEXT NOT NULL DEFAULT ''"),
    ('video_title', "TEXT NOT NULL DEFAULT ''"),
    ('kept', 'INTEGER NOT NULL DEFAULT 0'),
)
#: A song's other videos, beside the one it plays (``music_videos``):
#: the live one the official video took the place of, or one added by
#: hand - several of one kind too (two concerts). Migration 0019 makes
#: the same on PostgreSQL.
_EXTRAS_TABLE = """
    CREATE TABLE IF NOT EXISTS music_video_extras (
        file TEXT NOT NULL,
        kind TEXT NOT NULL,
        video TEXT NOT NULL,
        video_id TEXT NOT NULL DEFAULT '',
        added_at TEXT NOT NULL,
        crop TEXT NOT NULL DEFAULT '',
        video_title TEXT NOT NULL DEFAULT '',
        kept INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (file, video)
    )
"""
_EXTRA_FIELDS = (
    'file',
    'kind',
    'video',
    'video_id',
    'added_at',
    'crop',
    'video_title',
    'kept',
)
_EXTRA_COLUMNS = ', '.join(_EXTRA_FIELDS)
#: Which of a song's other videos takes over when its own goes.
_EXTRA_ORDER = (KIND_VIDEO, KIND_LIVE, KIND_LYRIC)
#: Saved videos a check found are not the song's: listed for a look.
FLAGGED_KINDS = (KIND_OTHER, KIND_AUDIO)
_FLAGGED_SQL = (
    f'kind IN ({", ".join(repr(kind) for kind in FLAGGED_KINDS)}) AND kept = 0'
)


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
                for column, definition in _SAVED_COLUMNS:
                    if column not in columns:
                        conn.execute(
                            f'ALTER TABLE music_videos ADD COLUMN {column} '
                            f'{definition}'
                        )
                # Videos a library upgrade looked up for songs without
                # one, waiting to be picked (see :meth:`remember_find`).
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS music_video_finds (
                        file TEXT PRIMARY KEY,
                        video_id TEXT NOT NULL,
                        video_title TEXT NOT NULL DEFAULT '',
                        video_artist TEXT NOT NULL DEFAULT '',
                        seconds INTEGER NOT NULL DEFAULT 0,
                        official INTEGER NOT NULL DEFAULT 0,
                        song_title TEXT NOT NULL DEFAULT '',
                        song_artist TEXT NOT NULL DEFAULT '',
                        found_at TEXT NOT NULL,
                        kind TEXT NOT NULL DEFAULT 'video'
                    )
                """)
                found_columns = {
                    row[1]
                    for row in conn.execute(
                        'PRAGMA table_info(music_video_finds)'
                    ).fetchall()
                }
                if 'kind' not in found_columns:
                    conn.execute(
                        'ALTER TABLE music_video_finds ADD COLUMN kind TEXT '
                        "NOT NULL DEFAULT 'video'"
                    )
                # A song's other videos, beside the one it plays (see
                # :meth:`demote`).
                _upgrade_extras(conn)
                conn.execute(_EXTRAS_TABLE)
                conn.execute(
                    'CREATE INDEX IF NOT EXISTS music_video_extras_video_id '
                    'ON music_video_extras (video_id)'
                )

    @staticmethod
    def _key(file: Any) -> str:
        return str(file or '').strip().replace('\\', '/')

    # ── Found, not saved yet ────────────────────────────────────────
    @staticmethod
    def _find_row(row: Any) -> dict[str, Any]:
        return {
            'file': str(row['file']),
            'video_id': str(row['video_id']),
            'video_title': str(row['video_title'] or ''),
            'video_artist': str(row['video_artist'] or ''),
            'seconds': int(row['seconds'] or 0),
            'official': bool(row['official']),
            'kind': clean_kind(row['kind']),
            'song_title': str(row['song_title'] or ''),
            'song_artist': str(row['song_artist'] or ''),
            'found_at': str(row['found_at'] or ''),
        }

    def remember_find(self, file: str, find: dict[str, Any]) -> None:
        """Remember the video looked up for the song *file* (see
        :func:`found_video`), in place of an earlier answer. Nothing is
        downloaded: the list is what an admin picks from."""

        with self._lock, self.db.connect() as conn:
            conn.execute(
                """INSERT INTO music_video_finds
                   (file, video_id, video_title, video_artist, seconds,
                    official, song_title, song_artist, found_at, kind)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(file) DO UPDATE SET
                   video_id = excluded.video_id,
                   video_title = excluded.video_title,
                   video_artist = excluded.video_artist,
                   seconds = excluded.seconds,
                   official = excluded.official,
                   song_title = excluded.song_title,
                   song_artist = excluded.song_artist,
                   found_at = excluded.found_at,
                   kind = excluded.kind""",
                (
                    self._key(file),
                    str(find.get('video_id') or ''),
                    str(find.get('video_title') or ''),
                    str(find.get('video_artist') or ''),
                    int(find.get('seconds') or 0),
                    1 if find.get('official') else 0,
                    str(find.get('song_title') or ''),
                    str(find.get('song_artist') or ''),
                    _now(),
                    clean_kind(find.get('kind')),
                ),
            )

    def find(self, file: str) -> Optional[dict[str, Any]]:
        """The video found for the song *file* and not saved yet."""

        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT * FROM music_video_finds WHERE file = ?',
                (self._key(file),),
            ).fetchone()
        return self._find_row(row) if row else None

    def finds(self) -> list[dict[str, Any]]:
        """Every found video waiting to be picked, by song path."""

        with self.db.connect() as conn:
            rows = conn.execute(
                'SELECT * FROM music_video_finds ORDER BY file'
            ).fetchall()
        return [self._find_row(row) for row in rows]

    def count_finds(self) -> int:
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM music_video_finds'
            ).fetchone()
        return int(row['n'])

    def forget_finds(self, files: Optional[Iterable[str]] = None) -> int:
        """Drop the found videos of *files* (all of them when ``None``);
        how many were dropped."""

        with self._lock, self.db.connect() as conn:
            if files is None:
                return conn.execute('DELETE FROM music_video_finds').rowcount
            dropped = 0
            for file in files:
                dropped += conn.execute(
                    'DELETE FROM music_video_finds WHERE file = ?',
                    (self._key(file),),
                ).rowcount
            return dropped

    def prune_finds(self, keep: Collection[str]) -> int:
        """Drop the found videos of songs that are not in *keep* (the
        library's song paths) any more; how many were dropped."""

        gone = [row['file'] for row in self.finds() if row['file'] not in keep]
        return self.forget_finds(gone) if gone else 0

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
        """Note *video* as the song *file*'s video; what a check said of
        the one before goes with it."""

        with self._lock, self.db.connect() as conn:
            conn.execute(
                """INSERT INTO music_videos (file, video, video_id, added_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(file) DO UPDATE SET video = excluded.video,
                   video_id = excluded.video_id,
                   added_at = excluded.added_at,
                   kind = '', video_title = '', kept = 0""",
                (self._key(file), self._key(video), video_id, _now()),
            )
            # The song has its video: nothing is left to pick for it.
            conn.execute(
                'DELETE FROM music_video_finds WHERE file = ?',
                (self._key(file),),
            )

    def saved(self, file: str) -> Optional[dict[str, str]]:
        """The song *file*'s video as :meth:`all` lists it, ``None``
        when it has none."""

        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT file, video, video_id, added_at, crop, kind, '
                'video_title FROM music_videos WHERE file = ?',
                (self._key(file),),
            ).fetchone()
        if row is None:
            return None
        return {
            key: str(row[key] or '')
            for key in (
                'file',
                'video',
                'video_id',
                'added_at',
                'crop',
                'kind',
                'video_title',
            )
        }

    def move(self, file: str, video: str) -> None:
        """The song *file*'s video was renamed to *video*: the same video,
        so what was found out about it stays."""

        with self._lock, self.db.connect() as conn:
            conn.execute(
                'UPDATE music_videos SET video = ? WHERE file = ?',
                (self._key(video), self._key(file)),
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
        with self._lock, self.db.connect() as conn:
            if video is not None:
                conn.execute(
                    'DELETE FROM music_videos WHERE file = ?',
                    (self._key(file),),
                )
            conn.execute(
                'DELETE FROM music_video_finds WHERE file = ?',
                (self._key(file),),
            )
        return video

    def all(self) -> list[dict[str, str]]:
        """Every saved video: ``{file, video, video_id, added_at, crop,
        kind}``, the most recently added first. ``kind`` is what a check
        found it is (:func:`title_kind`), ``''`` before one."""

        with self.db.connect() as conn:
            rows = conn.execute(
                'SELECT file, video, video_id, added_at, crop, kind '
                'FROM music_videos ORDER BY added_at DESC'
            ).fetchall()
        return [
            {
                'file': str(row['file']),
                'video': str(row['video']),
                'video_id': str(row['video_id'] or ''),
                'added_at': str(row['added_at'] or ''),
                'crop': str(row['crop'] or ''),
                'kind': str(row['kind'] or ''),
            }
            for row in rows
        ]

    # ── What a check of the saved ones found ────────────────────────
    def review(self, file: str, kind: str, video_title: str) -> None:
        """Note what the song *file*'s video is, by its YouTube title
        *video_title* (:func:`title_kind`)."""

        with self._lock, self.db.connect() as conn:
            conn.execute(
                'UPDATE music_videos SET kind = ?, video_title = ? '
                'WHERE file = ?',
                (str(kind or ''), str(video_title or ''), self._key(file)),
            )

    def chosen(self, file: str, kind: str, video_title: str) -> None:
        """Note that the song *file*'s video was chosen by hand, and what
        its YouTube title *video_title* says it is: kept as it is, so a
        check never lists it (see :meth:`flagged`)."""

        with self._lock, self.db.connect() as conn:
            conn.execute(
                'UPDATE music_videos SET kind = ?, video_title = ?, '
                'kept = 1 WHERE file = ?',
                (str(kind or ''), str(video_title or ''), self._key(file)),
            )

    def flagged(self) -> list[dict[str, str]]:
        """The saved videos a check found are not their song's
        (:data:`FLAGGED_KINDS`) and nobody kept: ``{file, video,
        video_id, video_title, kind}``, by song path."""

        with self.db.connect() as conn:
            rows = conn.execute(
                'SELECT file, video, video_id, video_title, kind '
                f'FROM music_videos WHERE {_FLAGGED_SQL} '
                'ORDER BY file'
            ).fetchall()
        return [
            {
                'file': str(row['file']),
                'video': str(row['video']),
                'video_id': str(row['video_id'] or ''),
                'video_title': str(row['video_title'] or ''),
                'kind': str(row['kind'] or ''),
            }
            for row in rows
        ]

    def count_flagged(self) -> int:
        with self.db.connect() as conn:
            row = conn.execute(
                f'SELECT COUNT(*) AS n FROM music_videos WHERE {_FLAGGED_SQL}'
            ).fetchone()
        return int(row['n'])

    def keep(self, files: Iterable[str]) -> int:
        """Keep the flagged videos of *files* as they are: off the list
        until another video takes their place. How many were kept."""

        kept = 0
        with self._lock, self.db.connect() as conn:
            for file in files:
                kept += conn.execute(
                    'UPDATE music_videos SET kept = 1 '
                    f'WHERE file = ? AND {_FLAGGED_SQL}',
                    (self._key(file),),
                ).rowcount
        return kept

    def count(self) -> int:
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM music_videos'
            ).fetchone()
        return int(row['n'])

    def saved_as(self, video_id: str) -> list[dict[str, str]]:
        """The songs that have the YouTube video *video_id* saved, as the
        video they play or beside it: ``{file, video, crop}``, the most
        recently added first."""

        if not video_id:
            return []
        with self.db.connect() as conn:
            rows = conn.execute(
                'SELECT file, video, crop, added_at FROM music_videos '
                'WHERE video_id = ? UNION ALL '
                'SELECT file, video, crop, added_at FROM music_video_extras '
                'WHERE video_id = ? ORDER BY added_at DESC',
                (video_id, video_id),
            ).fetchall()
        return [
            {
                'file': str(row['file']),
                'video': str(row['video']),
                'crop': str(row['crop'] or ''),
            }
            for row in rows
        ]

    # ── A song's other videos ───────────────────────────────────────
    @staticmethod
    def _extra_row(row: Any) -> dict[str, str]:
        return {key: str(row[key] or '') for key in _EXTRA_FIELDS}

    def _put_extra(self, conn: Any, values: dict[str, Any]) -> None:
        conn.execute(
            f"""INSERT INTO music_video_extras ({_EXTRA_COLUMNS})
                VALUES ({', '.join('?' for _ in _EXTRA_FIELDS)})
                ON CONFLICT(file, video) DO UPDATE SET
                kind = excluded.kind, video_id = excluded.video_id,
                added_at = excluded.added_at, crop = excluded.crop,
                video_title = excluded.video_title, kept = excluded.kept""",
            tuple(values[key] for key in _EXTRA_FIELDS),
        )

    def demote(self, file: str, video: str) -> bool:
        """Move the song *file*'s video aside, as *video* (its new path),
        under the kind a check found it is - the official video takes
        its place. ``False``, and nothing changes, when the song has no
        video or nothing has said yet what it is."""

        key = self._key(file)
        with self._lock, self.db.connect() as conn:
            row = conn.execute(
                'SELECT video_id, added_at, crop, kind, video_title, kept '
                'FROM music_videos WHERE file = ?',
                (key,),
            ).fetchone()
            kind = str(row['kind'] or '') if row else ''
            if kind not in _SONG_KINDS:
                return False
            self._put_extra(
                conn,
                {
                    'file': key,
                    'kind': kind,
                    'video': self._key(video),
                    'video_id': str(row['video_id'] or ''),
                    'added_at': str(row['added_at'] or '') or _now(),
                    'crop': str(row['crop'] or ''),
                    'video_title': str(row['video_title'] or ''),
                    'kept': int(row['kept'] or 0),
                },
            )
            conn.execute('DELETE FROM music_videos WHERE file = ?', (key,))
        return True

    def add_extra(
        self,
        file: str,
        video: str,
        *,
        video_id: str = '',
        kind: str = KIND_VIDEO,
        video_title: str = '',
        crop: str = '',
        kept: bool = True,
    ) -> None:
        """Keep *video* as another video of the song *file*, beside the
        one it plays: added by hand, so kept as it is (*kept*)."""

        with self._lock, self.db.connect() as conn:
            self._put_extra(
                conn,
                {
                    'file': self._key(file),
                    'kind': clean_kind(kind),
                    'video': self._key(video),
                    'video_id': video_id or '',
                    'added_at': _now(),
                    'crop': crop or '',
                    'video_title': video_title or '',
                    'kept': int(bool(kept)),
                },
            )

    def extras(self, file: str) -> list[dict[str, str]]:
        """The song *file*'s other videos (``{file, kind, video,
        video_id, added_at, crop, video_title, kept}``): by kind
        (:data:`_EXTRA_ORDER`), the oldest of a kind first - the first
        takes over when the song's own video goes."""

        with self.db.connect() as conn:
            rows = conn.execute(
                f'SELECT {_EXTRA_COLUMNS} FROM music_video_extras '
                'WHERE file = ? ORDER BY added_at, video',
                (self._key(file),),
            ).fetchall()
        found = [self._extra_row(row) for row in rows]
        order = {kind: i for i, kind in enumerate(_EXTRA_ORDER)}
        return sorted(found, key=lambda row: order.get(row['kind'], 99))

    def all_extras(self) -> list[dict[str, str]]:
        """Every song's other videos, the most recently added first."""

        with self.db.connect() as conn:
            rows = conn.execute(
                f'SELECT {_EXTRA_COLUMNS} FROM music_video_extras '
                'ORDER BY added_at DESC'
            ).fetchall()
        return [self._extra_row(row) for row in rows]

    def count_extras(self) -> int:
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT COUNT(*) AS n FROM music_video_extras'
            ).fetchone()
        return int(row['n'])

    def move_extra(self, file: str, video: str, new: str) -> None:
        """The song *file*'s other video *video* was renamed *new*."""

        with self._lock, self.db.connect() as conn:
            conn.execute(
                'UPDATE music_video_extras SET video = ? '
                'WHERE file = ? AND video = ?',
                (self._key(new), self._key(file), self._key(video)),
            )

    def forget_extra(self, file: str, video: str) -> bool:
        """Drop the song *file*'s other video *video*; whether it had it."""

        with self._lock, self.db.connect() as conn:
            gone = conn.execute(
                'DELETE FROM music_video_extras WHERE file = ? AND video = ?',
                (self._key(file), self._key(video)),
            ).rowcount
        return bool(gone)

    def promote(self, file: str) -> Optional[str]:
        """The song *file* lost the video it plays: its first other video
        (:meth:`extras`) takes over, what it is and whether it is kept
        with it. Its path; ``None`` when there is none (or the song still
        has a video)."""

        if self.get(file) is not None:
            return None
        extras = self.extras(file)
        if not extras:
            return None
        extra = extras[0]
        key = self._key(file)
        with self._lock, self.db.connect() as conn:
            conn.execute(
                """INSERT INTO music_videos
                       (file, video, video_id, added_at, crop, kind,
                        video_title, kept)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    key,
                    extra['video'],
                    extra['video_id'],
                    extra['added_at'] or _now(),
                    extra['crop'],
                    extra['kind'],
                    extra['video_title'],
                    int(extra['kept'] or 0),
                ),
            )
            conn.execute(
                'DELETE FROM music_video_extras WHERE file = ? AND video = ?',
                (key, extra['video']),
            )
        return extra['video']

    def forget_extras(self, file: str) -> list[str]:
        """Drop the song *file*'s other videos; the paths they named."""

        videos = [row['video'] for row in self.extras(file)]
        with self._lock, self.db.connect() as conn:
            conn.execute(
                'DELETE FROM music_video_extras WHERE file = ?',
                (self._key(file),),
            )
        return videos


def _upgrade_extras(conn: Any) -> None:
    """Rebuild an extras table made for one video of each kind (key
    file, kind) for several, keeping its rows (SQLite only)."""

    info = conn.execute('PRAGMA table_info(music_video_extras)').fetchall()
    if not info:
        return
    key = [row[1] for row in sorted(info, key=lambda row: row[5]) if row[5]]
    columns = {row[1] for row in info}
    if key == ['file', 'video'] and set(_EXTRA_FIELDS) <= columns:
        return
    conn.execute(
        'ALTER TABLE music_video_extras RENAME TO music_video_extras_old'
    )
    conn.execute(_EXTRAS_TABLE)
    kept = ', '.join(field for field in _EXTRA_FIELDS if field in columns)
    conn.execute(
        f'INSERT OR IGNORE INTO music_video_extras ({kept}) '
        f'SELECT {kept} FROM music_video_extras_old'
    )
    conn.execute('DROP TABLE music_video_extras_old')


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
    quality: str = DEFAULT_QUALITY,
) -> Optional[Path]:
    """Download the YouTube video *video_id* as *folder*/*name* (with
    the songs' own yt-dlp options); the file saved, if any."""

    base, _cookies = downloader._ydl_options(
        str(folder / f'{name}.%(ext)s'), lambda _status: None
    )
    opts = ydl_video_options(base, container, quality)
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
    crop: str = '',
) -> str:
    """Note *saved* as *stored*'s video, with its picture area: *crop*
    when it is known already (another song's copy), else measured."""

    video = stored_of(saved)
    store.set(stored, video, video_id)
    store.set_crop(stored, crop or format_crop(detect_crop(saved)))
    logger.info('Music video saved: {} ({})', video, video_id)
    return video


def saved_copy(
    store: MusicVideos,
    video_id: str,
    resolve_video: Optional[Callable[[str], Optional[Path]]],
    *,
    other_than: str = '',
) -> Optional[tuple[str, Path, str]]:
    """The video *video_id* as another song has it saved: ``(that song,
    its video file, the picture area measured)``, ``None`` when no song
    other than *other_than* has it, or its file is gone. A video found
    for several songs (an album's and a single's) is downloaded once."""

    if resolve_video is None:
        return None
    for row in store.saved_as(video_id):
        if row['file'] == MusicVideos._key(other_than):
            continue
        path = resolve_video(row['video'])
        if path is not None:
            return row['file'], path, row['crop']
    return None


def disk_usage(
    store: MusicVideos,
    resolve_video: Callable[[str], Optional[Path]],
    *,
    files: Optional[Collection[str]] = None,
) -> dict[str, int]:
    """The saved music videos on disk: ``files`` (each file once, however
    many songs share it), ``songs`` (the songs whose video is there) and
    ``bytes`` (what they take, each file once). *files* keeps only those
    songs: the ones a user may see. A video whose file is gone counts for
    nothing."""

    wanted = None if files is None else {MusicVideos._key(f) for f in files}
    seen: set[tuple[int, int]] = set()
    songs: set[str] = set()
    size = 0
    # A song's other videos (the live one beside its official video)
    # take room too.
    for row in [*store.all(), *store.all_extras()]:
        if wanted is not None and row['file'] not in wanted:
            continue
        path = resolve_video(row['video'])
        try:
            stat = path.stat() if path is not None else None
        except OSError:
            stat = None
        if stat is None:
            continue
        songs.add(row['file'])
        same_file = (stat.st_dev, stat.st_ino)
        if same_file not in seen:
            seen.add(same_file)
            size += stat.st_size
    return {'files': len(seen), 'songs': len(songs), 'bytes': size}


def _link_copy(source: Path, target: Path) -> Path:
    """*source* under the name *target* too: a hard link, which takes no
    room of its own, or a copy where the two can't share a file (another
    disk, a share that has no links). Deleting either name later leaves
    the other; nothing writes into a saved video, so the two never
    differ."""

    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError as exc:
        logger.debug('Music video {} copied, not linked: {}', target, exc)
        shutil.copy2(source, target)
    return target


def fetch_for_track(
    *,
    song: dict[str, Any],
    stored: str,
    full: Path,
    downloader: Any,
    store: MusicVideos,
    settings: dict[str, Any],
    stored_of: Callable[[Path], str],
    resolve_video: Optional[Callable[[str], Optional[Path]]] = None,
) -> Optional[str]:
    """Save the music video of the song at *full* (library path
    *stored*) next to it; the video's library path, or ``None`` when
    there is none to be had. Blocking: run it on :func:`executor`.
    *resolve_video* finds the file of a video saved for another song (by
    its library path), which is linked rather than downloaded again."""

    return _save_for_track(
        lambda: str(
            (
                find_video(song, lyric_videos=lyric_videos_on(settings)) or {}
            ).get('videoId')
            or ''
        ),
        song=song,
        stored=stored,
        full=full,
        downloader=downloader,
        store=store,
        settings=settings,
        stored_of=stored_of,
        resolve_video=resolve_video,
    )


def save_found(
    *,
    video_id: str,
    song: dict[str, Any],
    stored: str,
    full: Path,
    downloader: Any,
    store: MusicVideos,
    settings: dict[str, Any],
    stored_of: Callable[[Path], str],
    resolve_video: Optional[Callable[[str], Optional[Path]]] = None,
) -> Optional[str]:
    """Save the video *video_id*, looked up earlier
    (:meth:`MusicVideos.remember_find`), as the music video of the song
    at *full* - without searching again, and only for a song that has no
    video: the one a song has is replaced by :func:`fetch_chosen`. The
    video's library path, ``None`` when the song has one already or
    YouTube gave no file. Blocking. Another song's copy is linked, as in
    :func:`fetch_for_track`."""

    video_id = valid_video_id(video_id)
    if not video_id:
        raise ValueError('Not a YouTube video id')
    return _save_for_track(
        lambda: video_id,
        song=song,
        stored=stored,
        full=full,
        downloader=downloader,
        store=store,
        settings=settings,
        stored_of=stored_of,
        resolve_video=resolve_video,
    )


def _save_for_track(
    video_id_for: Callable[[], str],
    *,
    song: dict[str, Any],
    stored: str,
    full: Path,
    downloader: Any,
    store: MusicVideos,
    settings: dict[str, Any],
    stored_of: Callable[[Path], str],
    resolve_video: Optional[Callable[[str], Optional[Path]]] = None,
) -> Optional[str]:
    """Give the song at *full* the video *video_id_for* names, unless it
    has one: a row of its own, or a file under the video's name beside
    it, which is adopted. *video_id_for* is only asked when a download
    is needed (it may search). A video another song has already is
    linked (:func:`saved_copy`), not downloaded again - unless
    ``music_video_shared`` gives each song a download of its own."""

    if store.get(stored):
        return None
    name = render_name(settings.get('music_video_name') or '', full, song)
    container = clean_format(settings.get('music_video_format'))
    already = saved_video(full.parent, name) or _saved_for_plex(
        full.parent, name, settings
    )
    if already is not None:
        store.set(stored, stored_of(already))
        return stored_of(already)
    video_id = video_id_for()
    if not video_id:
        logger.info('No music video found for {}', stored)
        return None
    copy = (
        saved_copy(store, video_id, resolve_video, other_than=stored)
        if links_shared(settings)
        else None
    )
    if copy is not None:
        _other, source, crop = copy
        linked = _link_copy(source, full.parent / f'{name}{source.suffix}')
        return _record(store, stored, linked, video_id, stored_of, crop)
    saved = _download(
        video_id,
        full.parent,
        name,
        downloader=downloader,
        container=container,
        quality=clean_quality(settings.get('music_video_quality')),
    )
    if saved is None:
        logger.warning('Music video {} left no file for {}', video_id, stored)
        return None
    return _record(store, stored, saved, video_id, stored_of)


def _saved_for_plex(
    folder: Path, name: str, settings: dict[str, Any]
) -> Optional[Path]:
    """The video saved as *name* in *folder* under the name Files for
    media servers gives a live or lyric one (only the default name is
    renamed; :func:`music_video_files.plex_name`)."""

    if clean_template(settings.get('music_video_name')) != DEFAULT_NAME:
        return None
    for kind in ('live', 'lyric'):
        found = saved_video(folder, music_video_files.plex_name(name, kind))
        if found is not None:
            return found
    return None


def official_beside(
    saved: Optional[dict[str, Any]], song: dict[str, Any]
) -> bool:
    """*saved* (the song's row, :meth:`MusicVideos.saved`) is a live
    video a check read, and *song* is no live recording itself: its
    official video may be saved beside the live one
    (``music_video_add_official``)."""

    if not saved or saved.get('kind') != KIND_LIVE:
        return False
    title = str(song.get('name') or song.get('title') or '')
    artists = [str(a) for a in song.get('artists') or [] if a] or [
        _artist_of(song)
    ]
    return not is_live_song(title, artists)


def _fresh_copy(
    video_id: str,
    folder: Path,
    name: str,
    *,
    downloader: Any,
    store: MusicVideos,
    settings: dict[str, Any],
    stored: str,
    resolve_video: Callable[[str], Optional[Path]],
) -> Optional[tuple[Path, str]]:
    """The video *video_id* as a working copy beside the song (``name`` +
    :data:`_WORKING_SUFFIX`), with its picture area when it is known: a
    link to another song's copy (``music_video_shared``), else a
    download. ``None`` when YouTube gave no file."""

    working = f'{name}{_WORKING_SUFFIX}'
    leftover = saved_video(folder, working)
    while leftover is not None:
        leftover.unlink(missing_ok=True)
        leftover = saved_video(folder, working)
    copy = (
        saved_copy(store, video_id, resolve_video, other_than=stored)
        if links_shared(settings)
        else None
    )
    if copy is not None:
        _other, source, crop = copy
        return _link_copy(source, folder / f'{working}{source.suffix}'), crop
    fresh = _download(
        video_id,
        folder,
        working,
        downloader=downloader,
        container=clean_format(settings.get('music_video_format')),
        quality=clean_quality(settings.get('music_video_quality')),
    )
    if fresh is None:
        logger.warning('Music video {} left no file for {}', video_id, stored)
        return None
    return fresh, ''


def free_name(
    folder: Path, name: str, kind: str, video_title: str, video_id: str
) -> str:
    """A name (without extension) in *folder* for another video of the
    song whose own is called *name*: :func:`music_video_files.kind_name`
    for the first of its *kind*, then the concert its *video_title* names
    or its *video_id* before the suffix (:func:`music_video_files.
    other_name`). Never one a saved video has."""

    label = music_video_files.describe(video_title)
    candidates = [music_video_files.kind_name(name, kind)]
    if label:
        candidates.append(music_video_files.other_name(name, kind, label))
    candidates.append(
        music_video_files.other_name(name, kind, video_id or 'video')
    )
    for candidate in candidates:
        if saved_video(folder, candidate) is None:
            return candidate
    number = 2
    while True:
        candidate = music_video_files.other_name(
            name, kind, f'{video_id or "video"} {number}'
        )
        if saved_video(folder, candidate) is None:
            return candidate
        number += 1


def save_beside(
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
    """Save the official video *video_id*, looked up for a song whose
    only video is a live one (:func:`official_beside`), as the video it
    plays; the live one stays beside it, renamed for its kind
    (:func:`free_name`: ``…-live``, or its concert before that when the
    song has a live video there already). The new video's library path;
    ``None`` when YouTube gave no file - the live video is then as it
    was. Blocking."""

    video_id = valid_video_id(video_id)
    if not video_id:
        raise ValueError('Not a YouTube video id')
    saved = store.saved(stored)
    if saved is None:
        return save_found(
            video_id=video_id,
            song=song,
            stored=stored,
            full=full,
            downloader=downloader,
            store=store,
            settings=settings,
            stored_of=stored_of,
            resolve_video=resolve_video,
        )
    name = render_name(settings.get('music_video_name') or '', full, song)
    copy = _fresh_copy(
        video_id,
        full.parent,
        name,
        downloader=downloader,
        store=store,
        settings=settings,
        stored=stored,
        resolve_video=resolve_video,
    )
    if copy is None:
        return None
    fresh, crop = copy
    _move_aside(store, stored, saved, stored_of, resolve_video)
    final = fresh.with_name(f'{name}{fresh.suffix}')
    fresh.replace(final)
    logger.info('Music video: the official one saved beside {}', stored)
    return _record(store, stored, final, video_id, stored_of, crop)


def _move_aside(
    store: MusicVideos,
    stored: str,
    saved: dict[str, str],
    stored_of: Callable[[Path], str],
    resolve_video: Callable[[str], Optional[Path]],
) -> None:
    """Move the video the song *stored* plays (*saved*, a live or lyric
    one) aside for its official video: renamed for its kind
    (:func:`free_name`) and kept as one of its other videos."""

    old = resolve_video(saved['video'])
    if old is None:
        return
    stem = old.stem
    if music_video_files.kind_name(stem, saved['kind']) != stem:
        stem = free_name(
            old.parent,
            stem,
            saved['kind'],
            saved['video_title'],
            saved['video_id'],
        )
    kept = old.with_name(stem + old.suffix)
    if kept != old:
        music_video_files.remove_files(old)
        # A new name for the same file: another song's link stays.
        old.replace(kept)
    store.demote(stored, stored_of(kept))


#: ``target`` of :func:`fetch_chosen`: keep the video as another one of
#: the song's, beside those it has.
ADD_VIDEO = 'add'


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
    target: str = '',
    kind: str = '',
    video_title: str = '',
    kept: bool = True,
) -> Optional[str]:
    """Save the video *video_id*, picked by hand, for the song at *full*
    (library path *stored*): in place of the video it plays (*target*
    ``''``), as another of its videos (:data:`ADD_VIDEO`), or in place of
    the other video whose library path *target* is. *kind* and
    *video_title* (from YouTube) name another video and say what it is;
    an official video added to a song that plays a live or lyric one
    plays first, that one moves aside. The video's library path,
    ``None`` when YouTube gave no file.
    Blocking: run it on :func:`executor`.

    It downloads into a working copy first, so a failed download leaves
    the previous video as it was; *resolve_video* finds that one (by its
    library path) to delete it once the new one is in. A video another
    song has saved is linked instead (:func:`saved_copy`), as long as
    ``music_video_shared`` says so. :class:`LookupError` for a *target*
    that is none of the song's videos. *kept* false: another video the
    rules found rather than someone's pick, which a check may list."""

    video_id = valid_video_id(video_id)
    if not video_id:
        raise ValueError('Not a YouTube video id')
    previous = store.get(stored)
    if target and previous is None:
        target = ''
    others = {row['video']: row for row in store.extras(stored)}
    if target not in {'', ADD_VIDEO, *others}:
        raise LookupError('Not one of the song’s videos')
    has = [
        video
        for video, row in [
            (previous, {'video_id': store.video_id(stored)}),
            *others.items(),
        ]
        if video and row['video_id'] == video_id
    ]
    if has and resolve_video(has[0]) is not None:
        return has[0]
    name = render_name(settings.get('music_video_name') or '', full, song)
    copy = _fresh_copy(
        video_id,
        full.parent,
        name,
        downloader=downloader,
        store=store,
        settings=settings,
        stored=stored,
        resolve_video=resolve_video,
    )
    if copy is None:
        return None
    fresh, crop = copy
    playing = store.saved(stored)
    if (
        target == ADD_VIDEO
        and kind == KIND_VIDEO
        and playing is not None
        and playing['kind'] in (KIND_LIVE, KIND_LYRIC)
    ):
        # The official video plays first: the live one moves aside.
        _move_aside(store, stored, playing, stored_of, resolve_video)
        final = fresh.with_name(f'{name}{fresh.suffix}')
        fresh.replace(final)
        video = _record(store, stored, final, video_id, stored_of, crop)
        store.chosen(stored, KIND_VIDEO, video_title)
        return video
    if target:
        return _keep_other(
            store,
            stored,
            fresh,
            replaces=others.get(target),
            name=name,
            video_id=video_id,
            kind=kind,
            video_title=video_title,
            stored_of=stored_of,
            resolve_video=resolve_video,
            crop=crop,
            kept=kept,
        )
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
        music_video_files.remove_files(path)
    final = fresh.with_name(f'{name}{fresh.suffix}')
    # A new name for the same file: another song's link to it stays.
    fresh.replace(final)
    return _record(store, stored, final, video_id, stored_of, crop)


def _keep_other(
    store: MusicVideos,
    stored: str,
    fresh: Path,
    *,
    replaces: Optional[dict[str, str]],
    name: str,
    video_id: str,
    kind: str,
    video_title: str,
    stored_of: Callable[[Path], str],
    resolve_video: Callable[[str], Optional[Path]],
    crop: str,
    kept: bool = True,
) -> str:
    """Keep *fresh* (a working copy) as another video of the song
    *stored*, in place of the other video *replaces* when one is named;
    *kept* as it is when picked by hand."""

    if replaces is not None:
        old = resolve_video(replaces['video'])
        if old is not None:
            old.unlink(missing_ok=True)
            music_video_files.remove_files(old)
        store.forget_extra(stored, replaces['video'])
    kind = clean_kind(kind)
    final = fresh.with_name(
        free_name(fresh.parent, name, kind, video_title, video_id)
        + fresh.suffix
    )
    fresh.replace(final)
    video = stored_of(final)
    store.add_extra(
        stored,
        video,
        video_id=video_id,
        kind=kind,
        video_title=video_title,
        crop=crop or format_crop(detect_crop(final)),
        kept=kept,
    )
    logger.info('Music video {} kept beside {}: {}', video_id, stored, video)
    return video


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
