"""How often songs are played on YouTube Music, for the star ratings.

:class:`PlayCounts` looks up an album's tracks (one album page has the
plays of all of them), a single song, and an artist's most-played song.
:func:`stars_from_plays` turns a song's plays into stars.

The lookups go through the client they are given: the ratings use
:func:`downtify.sources.providers.guest_ytm`, which never signs in.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from typing import Any, NamedTuple, Optional

from loguru import logger
from ytmusicapi.exceptions import YTMusicError, YTMusicServerError

from downtify.sources import providers

#: Least share of the top song's plays for each number of stars. Plays
#: are far more uneven than Deezer's rank (one hit has billions, the
#: next song a tenth of that), hence the low steps.
STAR_SHARES = ((0.25, 5), (0.05, 4), (0.01, 3), (0.005, 2))

#: Seconds to wait after each request.
PAUSE = 0.5
#: Seconds to wait before each retry of a failed request.
RETRY_PAUSES = (5.0, 15.0, 30.0, 60.0, 120.0)
#: After this many requests, rest for BATCH_PAUSE seconds.
BATCH_SIZE = 100
BATCH_PAUSE = 10.0
#: Longest single sleep, so Stop is noticed during a long wait.
_WAIT_STEP = 5.0

#: How far apart (seconds) two lengths of the same song may be.
LENGTH_TOLERANCE = 10
#: This many unreadable or refused answers in a row to the same kind of
#: request mean YouTube Music changed its pages or refuses Downtify, not
#: that one item is odd. As many empty searches in a row are checked.
UNREADABLE_LIMIT = 20
#: Albums with the right title that are opened: by the artist, and by
#: others (to compare their tracks).
_OWN_ALBUMS = 3
_OTHER_ARTIST_ALBUMS = 2
#: Album artists that name nobody.
_VARIOUS = ('various', 'various artists')

#: A search YouTube Music always answers. When one request keeps
#: failing, it tells "YouTube Music is down" from "not this one".
PROBE_QUERY = 'music'

_RETRY_RE = re.compile(r'HTTP (?:429|5\d\d)\b')


class YTMusicUnavailable(RuntimeError):
    """YouTube Music doesn't answer, or its answers can't be read; the
    run cannot go on."""


class NoAnswer(Exception):
    """This item couldn't be read. Not the same as YouTube Music saying
    it has none: what depends on the answer isn't known."""


class LookupStopped(Exception):
    """The run was stopped while a lookup waited."""


def stars_from_plays(plays: int, top: int) -> int:
    """Stars for *plays* next to the top song's: 1 to 5."""

    for share, stars in STAR_SHARES:
        if plays >= share * top:
            return stars
    return 1


# ── Comparing names ───────────────────────────────────────────────────


def _plain(text: str) -> str:
    """*text* in lower case without accents on Latin letters."""

    decomposed = unicodedata.normalize('NFKD', text or '')
    return unicodedata.normalize(
        'NFC', re.sub('[\u0300-\u036f]', '', decomposed)
    ).casefold()


def _key(text: str) -> str:
    """*text* without spaces and punctuation. Vowel signs (Hindi and
    others) stay. A name of only symbols is kept as it is."""

    plain = _plain(text)
    kept = ''.join(
        c for c in plain if unicodedata.category(c)[0] not in 'PSZC'
    )
    return kept or plain.strip()


# Up to a bracket or " - ": what follows can say "Remix" or "Live".
_TO_NEXT_PART = r'(?:(?!\s*[(\[]|\s+-\s).)*'

_CREDIT_RES = (
    re.compile(
        r'\s*[(\[]\s*(?:from|feat\.?|ft\.?|featuring|with)\s[^)\]]*[)\]]', re.I
    ),
    re.compile(rf'\s+-\s+from\s+(?:["“][^"”]*["”]|{_TO_NEXT_PART})', re.I),
    re.compile(rf'\s+(?:feat\.?|ft\.?|featuring)\s{_TO_NEXT_PART}', re.I),
)


def title_key(title: str) -> str:
    """*title* for comparing: without the film or album it is from and
    its guests. "(Live)", "(Remix)" and the like stay: another version
    must not lend its plays."""

    short = title or ''
    for pattern in _CREDIT_RES:
        short = pattern.sub('', short)
    return _key(short) or _key(title or '')


_BETWEEN_ARTISTS = (
    r'\s*(?:[,;/&+•·|]|\b(?:feat|ft|featuring|with|and|x|vs)\b\.?)\s*'
)


def same_artist(wanted: str, names: list[str]) -> bool:
    """Whether one of *names* is *wanted*, or one of the artists listed
    in it ("Drake" in "Drake, Rihanna", but not in "Drake Bell")."""

    whole = _plain(wanted).strip()
    for name in names:
        plain = _plain(name).strip()
        if not plain:
            continue
        if _key(name) == _key(wanted):
            return True
        if re.search(
            rf'(?:^|{_BETWEEN_ARTISTS}){re.escape(plain)}'
            rf'(?:$|{_BETWEEN_ARTISTS})',
            whole,
        ):
            return True
    return False


def is_various(artist: str) -> bool:
    """Whether *artist* stands for a compilation, not for somebody."""

    return artist.strip().casefold() in _VARIOUS


def _first_artist(credit: str) -> str:
    """The first artist of a joint credit ("Drake, 21 Savage")."""

    return re.split(
        r'\s*(?:[,;/&•·|]|\b(?:feat|ft|featuring)\b\.?)\s*', credit, flags=re.I
    )[0].strip()


def _names(row: dict[str, Any]) -> list[str]:
    return [
        str(artist.get('name') or '')
        for artist in row.get('artists') or []
        if isinstance(artist, dict)
    ]


def _plays(row: dict[str, Any]) -> int:
    """A row's plays, 0 when it has none: an album page says "90M
    plays", a search only "90M"."""

    text = row.get('views')
    if not isinstance(text, str):
        return 0
    return providers.parse_play_count(text) or providers.parse_play_count(
        f'{text} plays'
    )


#: A song on an album: its :func:`title_key` and its artist as the
#: library has them. Two songs of a compilation can share a title.
SongKey = tuple[str, str]


class Track(NamedTuple):
    """A track of an album page."""

    key: str
    artists: list[str]
    plays: int


def _track_plays(
    tracks: list[Track], song: SongKey, album_artist: str, own: bool
) -> Optional[int]:
    """The plays of *song* among *tracks* (0 when the page gives none),
    or ``None`` when it isn't there. On the artist's *own* album the
    title is enough when no track names the song's artist."""

    key, artist = song
    titled = [track for track in tracks if track.key == key]
    for one in (artist, album_artist):
        if one and not is_various(one):
            named = [t.plays for t in titled if same_artist(one, t.artists)]
            if named:
                return max(named)
    if own and titled:
        return max(track.plays for track in titled)
    return None


def _others(tracks: list[Track], wanted: set[SongKey]) -> dict[SongKey, int]:
    """The plays of the *tracks* that have none of the *wanted* titles."""

    titles = {key for key, _artist in wanted}
    plays: dict[SongKey, int] = {}
    for track in tracks:
        if track.plays and track.key not in titles:
            song = (track.key, '')
            plays[song] = max(track.plays, plays.get(song, 0))
    return plays


# ── The lookups ───────────────────────────────────────────────────────


class PlayCounts:
    """Play counts read with *client*, paced and retried.

    A song or album YouTube Music can't answer reads as not found;
    :meth:`artist_top` raises :class:`NoAnswer`, because stars against
    the wrong top song are worse than none.
    :class:`YTMusicUnavailable` ends the run; :class:`LookupStopped`
    says *cancelled* turned true.
    """

    def __init__(
        self,
        client: Any,
        *,
        sleep: Callable[[float], None],
        cancelled: Callable[[], bool],
    ) -> None:
        self._client = client
        self._sleep = sleep
        self._cancelled = cancelled
        self._requests = 0
        # Unreadable answers in a row, by kind of request: when only the
        # album pages changed, the searches between them still work.
        self._unreadable: dict[str, int] = {}
        #: Items that couldn't be read so far.
        self.failures = 0
        # Searches in a row without a single result.
        self._empty = 0
        self._artist_tops: dict[str, Optional[int]] = {}
        self._artists_unread: set[str] = set()

    def album(
        self, artist: str, name: str, songs: list[tuple[str, str]]
    ) -> dict[SongKey, int]:
        """The plays of an album's tracks, by :data:`SongKey`.

        *songs* are the ``(title, artist)`` of the tracks in the
        library. They decide when the album is filed under another
        artist, as film soundtracks are (the composer here, a singer
        there): at least half must be on it, by their own artist, so a
        cover with the same name doesn't count. When several releases
        have the name, a song's highest plays count. Singles are left
        to :meth:`song`: an artist can have several of one song, and
        a film album's name can be on a re-upload of one of its songs.

        Tracks the library doesn't have are included (with an empty
        artist) from the release that has the most of *songs*.
        """

        try:
            rows = self._search(f'{artist} {name}', 'albums')
        except NoAnswer:
            return {}
        rows = [
            row
            for row in rows
            if row.get('browseId')
            and row.get('type') != 'Single'
            and title_key(str(row.get('title') or '')) == title_key(name)
        ]
        own = [
            row
            for row in rows
            if not is_various(artist) and same_artist(artist, _names(row))
        ]
        others = [row for row in rows if row not in own]
        wanted = {(title_key(title), one) for title, one in songs}
        plays: dict[SongKey, int] = {}
        most, rest = 0, {}
        for row in [*own[:_OWN_ALBUMS], *others[:_OTHER_ARTIST_ALBUMS]]:
            if row not in own and wanted <= plays.keys():
                break
            try:
                tracks = self._album_tracks(row)
            except NoAnswer:
                continue
            here = {
                song: count
                for song in wanted
                if (count := _track_plays(tracks, song, artist, row in own))
                is not None
            }
            if row not in own and len(here) * 2 < len(wanted):
                continue
            for song, count in here.items():
                if count:
                    plays[song] = max(count, plays.get(song, 0))
            if len(here) > most:
                most, rest = len(here), _others(tracks, wanted)
        return {**rest, **plays}

    def song(
        self,
        artist: str,
        title: str,
        duration: int,
        album_artist: str = '',
    ) -> Optional[int]:
        """The plays of one song by *artist* (or *album_artist*), the
        most-played when several rows match. A *duration* of 0 is
        unknown and not compared."""

        try:
            rows = self._search(f'{artist} {title}', 'songs')
        except NoAnswer:
            return None
        found = 0
        for row in rows:
            if title_key(str(row.get('title') or '')) != title_key(title):
                continue
            names = _names(row)
            if not same_artist(artist, names) and not (
                album_artist and same_artist(album_artist, names)
            ):
                continue
            length = row.get('duration_seconds')
            if (
                duration
                and length
                and abs(length - duration) > LENGTH_TOLERANCE
            ):
                continue
            found = max(found, _plays(row))
        return found or None

    def artist_top(self, artist: str) -> Optional[int]:
        """The plays of the artist's most-played song, looked up once;
        ``None`` when YouTube Music doesn't know the artist. Raises
        :class:`NoAnswer` when it couldn't be read."""

        key = _key(artist)
        if key in self._artists_unread:
            raise NoAnswer(artist)
        if key not in self._artist_tops:
            try:
                top = self._find_artist_top(artist)
            except NoAnswer:
                self._artists_unread.add(key)
                raise
            first = _first_artist(artist)
            if top is None and first and _key(first) != key:
                # "Drake, 21 Savage" has no page of its own.
                top = self.artist_top(first)
            self._artist_tops[key] = top
        return self._artist_tops[key]

    def _find_artist_top(self, artist: str) -> Optional[int]:
        channel = next(
            (
                row.get('browseId')
                for row in self._search(artist, 'artists')
                if row.get('browseId')
                and _key(str(row.get('artist') or '')) == _key(artist)
            ),
            None,
        )
        if not channel:
            return None
        page = self._call('artist', self._client.get_artist, channel)
        shelf = (page or {}).get('songs')
        browse_id = shelf.get('browseId') if isinstance(shelf, dict) else None
        if not browse_id:
            return None
        return self._call('top songs', self._top_song_plays, browse_id)

    def _top_song_plays(self, browse_id: str) -> int:
        plays = providers.playlist_play_counts(browse_id, self._client)
        if not plays:
            raise ValueError('a top songs page without plays')
        return max(plays.values())

    def _album_tracks(self, album: dict[str, Any]) -> list[Track]:
        page = self._call('album', self._client.get_album, album['browseId'])
        return [
            Track(
                title_key(str(track.get('title') or '')),
                _names(track) or _names(album),
                _plays(track),
            )
            for track in (page or {}).get('tracks') or []
        ]

    def _search(self, query: str, kind: str) -> list[dict[str, Any]]:
        # A lone surrogate (a broken emoji in a tag) can't be sent.
        query = query.encode('utf-8', 'ignore').decode('utf-8').strip()
        if not query:
            return []
        rows = self._call(
            f'{kind} search',
            self._client.search,
            query,
            filter=kind,
            limit=10,
        )
        self._empty = 0 if rows else self._empty + 1
        if self._empty >= UNREADABLE_LIMIT:
            # Odd titles, or a search page that changed?
            if not self._answers():
                raise YTMusicUnavailable('YouTube Music finds nothing at all')
            self._empty = 0
        return [row for row in rows or [] if isinstance(row, dict)]

    # -- asking -------------------------------------------------------

    def _wait(self, seconds: float) -> None:
        """Sleep *seconds* in steps, noticing Stop between them."""

        while seconds > 0:
            step = min(seconds, _WAIT_STEP)
            self._sleep(step)
            seconds -= step
            if self._cancelled():
                raise LookupStopped

    def _call(
        self, kind: str, ask: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        """The answer to one request. Raises :class:`NoAnswer` when
        there is none for this item."""

        if self._cancelled():
            raise LookupStopped
        if self._requests and self._requests % BATCH_SIZE == 0:
            self._wait(BATCH_PAUSE)
        self._requests += 1
        for attempt, pause in enumerate((*RETRY_PAUSES, None)):
            try:
                answer = ask(*args, **kwargs)
            except (YTMusicError, OSError, json.JSONDecodeError) as exc:
                # Not JSON: a busy server's error page.
                if isinstance(exc, YTMusicError) and not (
                    isinstance(exc, YTMusicServerError)
                    and _RETRY_RE.search(str(exc))
                ):
                    self._note_unreadable(kind, exc)
                    self._wait(PAUSE)
                    raise NoAnswer(kind) from exc
                if attempt and self._answers():
                    logger.warning(
                        'ratings: YouTube Music answers, but not the {} '
                        'for {}; skipped ({})',
                        kind,
                        args,
                        exc,
                    )
                    self.failures += 1
                    raise NoAnswer(kind) from exc
                if pause is None:
                    logger.warning(
                        'ratings: YouTube Music is not answering ({})', exc
                    )
                    raise YTMusicUnavailable(
                        'YouTube Music is not answering'
                    ) from exc
                self._wait(pause)
            except (LookupError, TypeError, ValueError, AttributeError) as exc:
                self._note_unreadable(kind, exc)
                self._wait(PAUSE)
                raise NoAnswer(kind) from exc
            else:
                self._unreadable.pop(kind, None)
                self._wait(PAUSE)
                return answer
        raise NoAnswer(kind)

    def _note_unreadable(self, kind: str, exc: Exception) -> None:
        self.failures += 1
        count = self._unreadable.get(kind, 0) + 1
        self._unreadable[kind] = count
        logger.warning(
            "ratings: YouTube Music's {} can't be read ({!r})", kind, exc
        )
        if count >= UNREADABLE_LIMIT:
            raise YTMusicUnavailable(
                "YouTube Music's answers can't be read"
            ) from exc

    def _answers(self) -> bool:
        """Whether YouTube Music answers a search it always can."""

        try:
            return bool(
                self._client.search(PROBE_QUERY, filter='songs', limit=1)
            )
        except Exception:
            return False
