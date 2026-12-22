"""How many songs the library has of each artist, for the Monitor page's
artist suggestions (:mod:`downtify.monitor.artist_suggestions`).

:func:`tally_artists` counts them from the library listing Downtify
already keeps - no file is read. Every song counts in full for everyone
credited on it, its own artist and its guests alike. On top of that:

* spellings of one name are one artist (:func:`match_key`): ``Beyoncé``
  and ``Beyonce``, ``Simon & Garfunkel`` and ``Simon and Garfunkel``;
* a joint album (``Drake & 21 Savage``, or a soundtrack filed under all
  its singers) counts for each of its artists when they are artists
  without it too, while a real act with such a name (``Earth, Wind &
  Fire``) stays one artist;
* a name that is only ever credited beside one act, or mostly beside the
  act it is part of, is one of its members rather than an artist to
  follow.

:func:`filed_under` finds the watches whose songs the library files under
another name than the watch's (``Ye`` / ``Kanye West``).

Counting a big library takes a second or so, so :class:`ArtistTallyStore`
keeps the last count, in memory and in a small file, and makes a new one
in the background after the library changed. A page never waits for it
once there is one.
"""

from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional

from loguru import logger

from downtify.discovery.discover import artist_key
from downtify.library.catalog import (
    album_artist_of,
    album_owner_of,
    credited_artists_of,
)
from downtify.monitor.watch_stats import norm_path

FILE_NAME = 'artist_tally.json'
#: Bump when what is counted, or how, changes: an older file is ignored.
FILE_VERSION = 1
#: Seconds between a library change and the new count, so a long download
#: queue is counted once in a while and not after every song.
RECOUNT_DELAY = 300.0
#: Seconds after the start before the first count, out of the start's way.
FIRST_DELAY = 60.0

#: Accents on a letter. Only this block: the vowel signs of Hindi or the
#: voicing marks of Japanese are combining characters too, but they are
#: part of the name.
_ACCENTS = re.compile('[\u0300-\u036f]')
#: Letters that don't come apart into a plain one and an accent.
_PLAIN_LETTERS = str.maketrans({
    'ø': 'o',
    'ł': 'l',
    'đ': 'd',
    'ı': 'i',
    'æ': 'ae',
    'œ': 'oe',
})
#: Words that join two names, left out so they match ``&``.
_AND_WORDS = frozenset({'and', 'e', 'y', 'und', 'et'})
#: What sits between the names of a joint credit.
_JOINT = re.compile(
    r'\s*[,;&+]\s*|\s+(?:/|x|and|e|y|und|et|vs\.?|feat\.?|ft\.?|featuring)\s+',
    re.IGNORECASE,
)
#: A guest is an artist of their own once this many acts have them.
_MIN_ACTS = 2
#: How many of a watch's songs it takes to tell whom they are filed under,
#: and the share of them that must agree.
_MIN_FILED = 3
_FILED_SHARE = 0.8


@lru_cache(maxsize=65536)
def match_key(name: Any) -> str:
    """The key two spellings of one artist's name share.

    Case, accents, punctuation, spaces, a leading ``The`` and the word or
    sign for "and" don't count, and ``$`` / ``!`` inside a name read as
    the letter they stand for (``A$AP``, ``P!nk``). A name with nothing
    left (``!!!``) keeps its :func:`artist_key`. ``''`` for no name."""

    text = unicodedata.normalize('NFKD', str(name or '')).casefold()
    text = _ACCENTS.sub('', text).translate(_PLAIN_LETTERS)
    text = re.sub(r'(?<=\w)\$|\$(?=\w)', 's', text)
    text = re.sub(r'(?<=\w)!(?=\w)', 'i', text)
    # Letters, digits and the marks that belong to them; the rest parts
    # words.
    words = ''.join(
        char if unicodedata.category(char)[0] in 'LNM' else ' '
        for char in text
    ).split()
    if len(words) > 1 and words[0] == 'the':
        words = words[1:]
    kept = [
        word
        for index, word in enumerate(words)
        if not (0 < index < len(words) - 1 and word in _AND_WORDS)
    ]
    return unicodedata.normalize('NFC', ''.join(kept)) or artist_key(name)


def _joint_acts(
    names: Mapping[str, Counter[str]],
    own: Mapping[str, int],
    beside: Mapping[str, Counter[str]],
) -> tuple[dict[str, dict[str, str]], dict[str, set[str]]]:
    """``({joint credit: {artist: name}}, {act: its members})``, for every
    name made of several.

    ``Drake & 21 Savage`` or ``Pritam, Arijit Singh, Newcomer`` is a joint
    credit when two of the names in it are artists without it - with songs
    of their own, or a guest of several acts - and one of them has at
    least as many songs without it as it has. Otherwise it is an act of
    its own, and the names in it are its members."""

    joint: dict[str, dict[str, str]] = {}
    members: dict[str, set[str]] = {}
    for act, count in own.items():
        parts: dict[str, str] = {}
        for part in _JOINT.split(names[act].most_common(1)[0][0]):
            key = match_key(part.strip())
            if key:
                parts.setdefault(key, part.strip())
        if len(parts) < 2:
            continue
        without = []
        for part in parts:
            others = Counter(beside.get(part, ()))
            others.pop(act, None)
            if own.get(part) or len(others) >= _MIN_ACTS:
                without.append(own.get(part, 0) + sum(others.values()))
        if len(without) >= 2 and max(without) >= count:
            joint[act] = parts
        else:
            members[act] = set(parts)
    return joint, members


def _only_a_member(
    key: str, beside: Mapping[str, int], members: Mapping[str, set[str]]
) -> bool:
    """Whether *key*, a guest on every song they are on, is a member of
    somebody's band rather than an artist: credited beside one act only,
    or mostly beside acts named after them."""

    others = [
        count
        for act, count in beside.items()
        if key not in members.get(act, ())
    ]
    return len(others) < _MIN_ACTS or sum(others) * 2 < sum(beside.values())


def tally_artists(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every artist of the library listing *entries*: ``{name,
    track_count, guest_count, album_count}``, most songs first.

    ``track_count`` is every song they are on, ``guest_count`` those of
    them filed under someone else, ``album_count`` their own albums."""

    names: dict[str, Counter[str]] = defaultdict(Counter)
    own: Counter[str] = Counter()
    beside: dict[str, Counter[str]] = defaultdict(Counter)
    songs: list[tuple[str, tuple[str, ...], str]] = []
    for entry in entries:
        lead = match_key(album_artist_of(entry))
        if not lead:
            continue
        guests: list[str] = []
        named: set[str] = set()
        for name in credited_artists_of(entry):
            key = match_key(name)
            if not key or key in named:
                continue
            named.add(key)
            names[key][name] += 1
            if key != lead:
                guests.append(key)
                beside[key][lead] += 1
        if lead not in named:
            continue
        own[lead] += 1
        album = str(entry.get('album') or '').strip().casefold()
        if album and match_key(album_owner_of(entry)) != lead:
            album = ''
        songs.append((lead, tuple(guests), album))

    joint, members = _joint_acts(names, own, beside)
    for parts in joint.values():
        for key, name in parts.items():
            # Perhaps only ever named in the joint credit.
            names[key][name] += 1
    tracks: Counter[str] = Counter()
    as_guest: Counter[str] = Counter()
    albums: dict[str, set[str]] = defaultdict(set)
    for lead, guests, album in songs:
        leads = joint.get(lead) or {lead: ''}
        for key in leads:
            tracks[key] += 1
            if album:
                albums[key].add(album)
        for key in guests:
            if key not in leads:
                tracks[key] += 1
                as_guest[key] += 1

    rows = []
    for key, count in tracks.items():
        if as_guest[key] == count and _only_a_member(
            key, beside[key], members
        ):
            continue
        rows.append({
            'name': names[key].most_common(1)[0][0],
            'track_count': count,
            'guest_count': as_guest[key],
            'album_count': len(albums.get(key, ())),
        })
    rows.sort(
        key=lambda row: (
            -row['track_count'],
            -row['album_count'],
            row['name'].casefold(),
        )
    )
    return rows


def filed_under(
    entries: Iterable[dict[str, Any]],
    names: Mapping[int, str],
    files: Mapping[int, Iterable[str]],
) -> dict[int, str]:
    """``{watch id: match_key}`` of the artist the library files a watched
    artist's songs under, for the watches where that isn't the watch's own
    name (YouTube Music's ``Ye`` is ``Kanye West`` in the tags).

    *names* are the artist watches, *files* what each downloaded. A watch
    whose own name is on its songs is left out - a singer credited as the
    guest of a composer is not that composer - and so is one with too few
    songs, or songs of several artists."""

    watches_of: dict[str, list[int]] = defaultdict(list)
    for watch_id, paths in files.items():
        if watch_id in names:
            for path in paths:
                watches_of[norm_path(path)].append(watch_id)
    if not watches_of:
        return {}
    leads: dict[int, Counter[str]] = defaultdict(Counter)
    credited: Counter[int] = Counter()
    for entry in entries:
        for watch_id in watches_of.get(norm_path(entry.get('file')), ()):
            leads[watch_id][match_key(album_artist_of(entry))] += 1
            own = match_key(names[watch_id])
            if any(
                match_key(name) == own for name in credited_artists_of(entry)
            ):
                credited[watch_id] += 1
    found: dict[int, str] = {}
    for watch_id, counts in leads.items():
        total = sum(counts.values())
        [(lead, count)] = counts.most_common(1)
        if (
            lead
            and total >= _MIN_FILED
            and count >= total * _FILED_SHARE
            and credited[watch_id] * 2 < total
        ):
            found[watch_id] = lead
    return found


def _start_timer(delay: float, run: Callable[[], None]) -> threading.Timer:
    timer = threading.Timer(delay, run)
    timer.name = 'downtify-artist-tally'
    timer.daemon = True
    timer.start()
    return timer


class ArtistTallyStore:
    """The last count of the whole library, and when to make a new one.

    What is counted comes from *work_out* (``{artists, filed_under}``, see
    :func:`downtify.services.artists.count_library_artists`). Until
    :meth:`configure` is called, and after :meth:`stop`, there is nothing
    to count."""

    def __init__(
        self, *, start_timer: Callable[..., Any] = _start_timer
    ) -> None:
        self._start_timer = start_timer
        self._path: Optional[Path] = None
        self._work_out: Optional[Callable[[], dict[str, Any]]] = None
        self._kept: Optional[dict[str, Any]] = None
        self._timer: Any = None
        self._lock = threading.Lock()
        # Held while counting: one count at a time.
        self._counting = threading.Lock()

    def configure(
        self, path: Path, work_out: Callable[[], dict[str, Any]]
    ) -> None:
        """Serve the count saved in *path*, and make a new one shortly:
        the library may have changed while Downtify was off."""

        self.stop()
        with self._lock:
            self._path = path
            self._work_out = work_out
            self._kept = _read(path)
        self._schedule(FIRST_DELAY)

    def stop(self) -> None:
        with self._lock:
            timer, self._timer = self._timer, None
            self._work_out = None
            self._kept = None
        if timer is not None:
            timer.cancel()

    def library_changed(self) -> None:
        """Make a new count in a while. Quick, and safe from any thread
        (see ``paths_cache.add_invalidation_listener``)."""

        self._schedule(RECOUNT_DELAY)

    def get(self) -> dict[str, Any]:
        """The last count: ``{artists, filed_under}``. Only the very first
        one is waited for."""

        kept = self._kept
        if kept is not None:
            return kept
        with self._counting:
            if self._kept is None:
                self._count()
            return self._kept or {'artists': [], 'filed_under': {}}

    def _schedule(self, delay: float) -> None:
        with self._lock:
            if self._work_out is None or self._timer is not None:
                return
            self._timer = self._start_timer(delay, self._run)

    def _run(self) -> None:
        # Cleared first: a file that arrives while counting may be missed
        # by this count, and gets the next one.
        with self._lock:
            self._timer = None
        with self._counting:
            try:
                self._count()
            except Exception:
                logger.opt(exception=True).warning(
                    'Could not count the artists of the library'
                )

    def _count(self) -> None:
        with self._lock:
            work_out, path = self._work_out, self._path
        if work_out is None:
            return
        began = time.monotonic()
        counted = work_out()
        kept = {
            'artists': counted.get('artists') or [],
            'filed_under': counted.get('filed_under') or {},
        }
        with self._lock:
            if self._work_out is not work_out:
                return
            self._kept = kept
        logger.debug(
            'Counted {} artists of the library in {:.1f} s',
            len(kept['artists']),
            time.monotonic() - began,
        )
        if path is not None:
            _write(path, kept)


def _read(path: Path) -> Optional[dict[str, Any]]:
    try:
        saved = json.loads(path.read_text('utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(saved, dict) or saved.get('version') != FILE_VERSION:
        return None
    artists, filed = saved.get('artists'), saved.get('filed_under')
    if not isinstance(artists, list) or not isinstance(filed, dict):
        return None
    return {'artists': artists, 'filed_under': filed}


def _write(path: Path, kept: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(
            json.dumps(
                {'version': FILE_VERSION, **kept},
                ensure_ascii=False,
                separators=(',', ':'),
            ),
            'utf-8',
        )
        tmp.replace(path)
    except OSError:
        logger.opt(exception=True).debug('Could not save the artist count')


#: The server's one count (downtify/web/app.py configures it).
tally = ArtistTallyStore()
