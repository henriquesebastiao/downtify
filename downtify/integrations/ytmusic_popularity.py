"""How often songs are played on YouTube Music, for the star ratings.

:class:`PlayCounts` looks up an album's tracks (one album page has the
plays of all of them), a single song, and an artist's most-played song.
:func:`stars_from_plays` turns a song's plays into stars.

The lookups go through the client they are given: the ratings use
:func:`downtify.sources.providers.guest_ytm`, which never signs in.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Any, Optional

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
#: This many unreadable answers in a row to the same kind of request
#: mean YouTube Music changed its pages, not that one item is odd.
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


_CREDIT_RES = (
    re.compile(
        r'\s*[(\[]\s*(?:from|feat\.?|ft\.?|featuring|with)\s[^)\]]*[)\]]', re.I
    ),
    re.compile(r'\s+-\s+from\s.*$', re.I),
    re.compile(r'\s+(?:feat\.?|ft\.?|featuring)\s.*$', re.I),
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


def _keep_highest(plays: dict[str, int], more: dict[str, int]) -> None:
    for key, count in more.items():
        plays[key] = max(count, plays.get(key, 0))


# ── The lookups ───────────────────────────────────────────────────────


class PlayCounts:
    """Play counts read with *client*, paced and retried.

    An item YouTube Music can't answer reads as not found.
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
        self._artist_tops: dict[str, Optional[int]] = {}

    def album(
        self, artist: str, name: str, songs: list[tuple[str, str]]
    ) -> dict[str, int]:
        """The plays of an album's tracks, by :func:`title_key`.

        *songs* are the ``(title, artist)`` of the tracks in the
        library. They decide when the album is filed under another
        artist, as film soundtracks are (the composer here, a singer
        there): at least half must be on it, by their own artist, so a
        cover with the same name doesn't count. When several releases
        have the name, a song's highest plays count. Singles are left
        to :meth:`song`: an artist can have several of one song, and
        a film album's name can be on a re-upload of one of its songs.
        """

        rows = [
            row
            for row in self._search(f'{artist} {name}', 'albums')
            if row.get('browseId')
            and row.get('type') != 'Single'
            and title_key(str(row.get('title') or '')) == title_key(name)
        ]
        own = [
            row
            for row in rows
            if not is_various(artist) and same_artist(artist, _names(row))
        ]
        plays: dict[str, int] = {}
        for row in own[:_OWN_ALBUMS]:
            _keep_highest(plays, self._album_tracks(row)[0])
        wanted: dict[str, set[str]] = {}
        for title, song_artist in songs:
            wanted.setdefault(title_key(title), set()).add(song_artist)
        if all(key in plays for key in wanted):
            return plays
        others = [row for row in rows if row not in own]
        for row in others[:_OTHER_ARTIST_ALBUMS]:
            tracks, names = self._album_tracks(row)
            right = {
                key
                for key, artists in wanted.items()
                if any(
                    same_artist(one, names.get(key, []))
                    for one in (artist, *artists)
                    if one and not is_various(one)
                )
            }
            if right and len(right) * 2 >= len(wanted):
                _keep_highest(
                    plays,
                    {
                        key: count
                        for key, count in tracks.items()
                        if key in right or key not in wanted
                    },
                )
        return plays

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

        found = 0
        for row in self._search(f'{artist} {title}', 'songs'):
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
        """The plays of the artist's most-played song, looked up once."""

        key = _key(artist)
        if key not in self._artist_tops:
            top = self._find_artist_top(artist)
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
        plays = self._call(
            'top songs',
            providers.playlist_play_counts,
            browse_id,
            self._client,
        )
        return max((plays or {}).values(), default=0) or None

    def _album_tracks(
        self, album: dict[str, Any]
    ) -> tuple[dict[str, int], dict[str, list[str]]]:
        """An album's plays by title key, and the artists of each track
        (the album's where a track names none)."""

        page = self._call('album', self._client.get_album, album['browseId'])
        plays: dict[str, int] = {}
        names: dict[str, list[str]] = {}
        for track in (page or {}).get('tracks') or []:
            key = title_key(str(track.get('title') or ''))
            names.setdefault(key, []).extend(_names(track) or _names(album))
            count = _plays(track)
            if count:
                _keep_highest(plays, {key: count})
        return plays, names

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
        """The answer to one request, or ``None`` when YouTube Music has
        none for this item."""

        if self._cancelled():
            raise LookupStopped
        if self._requests and self._requests % BATCH_SIZE == 0:
            self._wait(BATCH_PAUSE)
        self._requests += 1
        for attempt, pause in enumerate((*RETRY_PAUSES, None)):
            try:
                answer = ask(*args, **kwargs)
            except (YTMusicError, OSError) as exc:
                if isinstance(exc, YTMusicError) and not (
                    isinstance(exc, YTMusicServerError)
                    and _RETRY_RE.search(str(exc))
                ):
                    logger.info('ratings: no {} for {} ({})', kind, args, exc)
                    self._wait(PAUSE)
                    return None
                if attempt and self._answers():
                    logger.warning(
                        'ratings: YouTube Music answers, but not the {} '
                        'for {}; skipped ({})',
                        kind,
                        args,
                        exc,
                    )
                    return None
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
                return None
            else:
                self._unreadable.pop(kind, None)
                self._wait(PAUSE)
                return answer
        return None

    def _note_unreadable(self, kind: str, exc: Exception) -> None:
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
            self._client.search(PROBE_QUERY, filter='songs', limit=1)
        except Exception:
            return False
        return True
