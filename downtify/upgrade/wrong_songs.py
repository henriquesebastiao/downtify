"""Finding YouTube downloads that are probably the wrong audio.

When Downtify falls back to YouTube Music or YouTube, it sometimes saves
the wrong audio for a song: the music video (with an intro or a skit), a
remix, a live cut, or the clean edit with the swear words beeped out. The
cover, title and artist still look right - they come from Spotify or
Deezer - so the mistake only shows when the song plays.

Nothing here replaces anything on its own. Each YouTube download gets
*reasons* (:func:`reasons`); a file with at least one is a suspect, and
the admin listens and decides on the Maintenance page.

The reasons, surest first:

* ``clean``: the song is explicit but the YouTube Music upload is not:
  the clean edit. A file's explicit tag is "explicit if Spotify/Deezer
  *or* YouTube Music says so" (``providers.enrich_from_match``), so a file
  tagged explicit whose YouTube Music upload is clean means the song is
  explicit, even when the song's own flag wasn't kept.
* ``other_recording``: AcoustID heard another recording (Listen deeper).
* ``title_word``: the video's title names another version (Official
  Video, Live, Remix, Sped up...) that the song's own title doesn't.
* ``length``: the file is more than 10 s *and* more than 5 % longer or
  shorter than the song.
* ``maybe_clean``: a plain YouTube upload of an explicit song. Plain
  YouTube has no explicit flag, so it can't tell; listed last.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections.abc import AsyncIterator, Awaitable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger

from downtify.downloads.download_sources import (
    audio_signature,
    same_audio,
    track_keys,
)
from downtify.integrations.notifications import Task
from downtify.tagging.track_tag_match import (
    SAME_VERSION_PHRASES,
    _plain_words,
    _without_phrases,
)
from downtify.upgrade.wrong_songs_store import (
    DECIDED,
    REASONS,
    WrongSongsStore,
)

#: More than this many seconds *and* :data:`LENGTH_SHARE` of the song's
#: length apart: another cut of the song (a video's intro, a radio edit).
LENGTH_SECONDS = 10.0
LENGTH_SHARE = 0.05

#: Words in a video's title that point at another version of the song.
TITLE_WORDS = (
    'official music video',
    'official video',
    'music video',
    'lyric video',
    'lyrics video',
    'visualizer',
    'visualiser',
    'live',
    'remix',
    'mix',
    'sped up',
    'slowed',
    'nightcore',
    'cover',
    'karaoke',
    'instrumental',
    'clean',
    'censored',
    'radio edit',
    'compilation',
    'megamix',
    'full album',
    '1 hour',
)

#: How each reason reads in a notification.
_SUMMARY_WORDS = {
    'clean': 'clean version',
    'other_recording': 'other recording',
    'title_word': 'title',
    'length': 'length',
    'maybe_clean': 'maybe clean',
}


def _own_words(song: dict[str, Any]) -> set[str]:
    artists = song.get('artists') or []
    if isinstance(artists, str):
        artists = [artists]
    return set(
        _plain_words(song.get('name') or song.get('title'))
        + _plain_words(song.get('album_name') or song.get('album'))
        + _plain_words(' '.join(str(a) for a in artists))
        + _plain_words(song.get('artist'))
    )


def title_word(video_title: str, song: dict[str, Any]) -> str:
    """The first of :data:`TITLE_WORDS` in *video_title* that the song's
    own title, album and artists don't have; ``''`` when none.
    :data:`SAME_VERSION_PHRASES` ("Original Mix", "Explicit Version")
    never count."""

    words = _without_phrases(_plain_words(video_title), SAME_VERSION_PHRASES)
    text = f' {" ".join(words)} '
    own = _own_words(song)
    for phrase in TITLE_WORDS:
        if f' {phrase} ' not in text:
            continue
        if all(word in own for word in phrase.split()):
            continue
        return phrase
    return ''


def _int(facts: dict[str, Any], key: str, default: int = -1) -> int:
    value = facts.get(key)
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _seconds(facts: dict[str, Any], key: str) -> float:
    try:
        return float(facts.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0


def length_differs(file_seconds: float, reference_seconds: float) -> bool:
    """Whether the two lengths are another cut of the song apart."""

    if file_seconds <= 0 or reference_seconds <= 0:
        return False
    gap = abs(file_seconds - reference_seconds)
    return gap > LENGTH_SECONDS and gap > LENGTH_SHARE * reference_seconds


def reasons(facts: dict[str, Any], song: dict[str, Any]) -> list[str]:
    """Why the file described by *facts* (the store's columns plus
    ``acoustid``) is probably the wrong audio for *song*, surest first."""

    found: set[str] = set()
    plain = bool(_int(facts, 'plain_youtube', 0))
    video_explicit = _int(facts, 'video_explicit')
    reference_explicit = _int(facts, 'reference_explicit')
    file_explicit = _int(facts, 'file_explicit')
    song_explicit = reference_explicit == 1 or (
        reference_explicit == -1 and file_explicit == 1
    )
    if plain:
        if reference_explicit == 1 or file_explicit == 1:
            found.add('maybe_clean')
    elif video_explicit == 0 and song_explicit:
        found.add('clean')
    if str(facts.get('acoustid') or '') == 'other':
        found.add('other_recording')
    if title_word(str(facts.get('video_title') or ''), song):
        found.add('title_word')
    if length_differs(
        _seconds(facts, 'file_seconds'), _seconds(facts, 'reference_seconds')
    ):
        found.add('length')
    return [reason for reason in REASONS if reason in found]


def summary_text(reason_counts: dict[str, int], suspects: int) -> str:
    """``63 suspects: 41 clean version, 15 length, 7 title``."""

    if not suspects:
        return 'No suspects'
    # Most common first.
    present = sorted(
        (reason for reason in REASONS if reason_counts.get(reason)),
        key=lambda reason: -reason_counts[reason],
    )
    parts = [f'{reason_counts[r]} {_SUMMARY_WORDS[r]}' for r in present]
    noun = 'suspect' if suspects == 1 else 'suspects'
    head = f'{suspects} {noun}'
    return f'{head}: {", ".join(parts)}' if parts else head


# ── Facts ───────────────────────────────────────────────────────────────

#: Where a song's real length and explicit flag come from for files
#: already in the library: Deezer by ISRC (free, no key, lenient).
DEEZER_ISRC_URL = 'https://api.deezer.com/track/isrc:'
#: A YouTube video's title, light and keyless.
OEMBED_URL = 'https://www.youtube.com/oembed'
#: The providers whose downloads are checked.
YOUTUBE_PROVIDERS = ('youtube-music', 'youtube')


class LookupFailed(Exception):
    """A lookup couldn't be made (network, rate limit). Not "not found"."""


def song_from_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """The song a library file is, from its own tags."""

    artist = str(entry.get('artist') or '')
    artists = [part.strip() for part in artist.split(';') if part.strip()]
    if len(artists) <= 1:
        artists = [p.strip() for p in artist.split(',') if p.strip()]
    return {
        'name': str(entry.get('title') or ''),
        'artists': artists,
        'artist': artist,
        'album_name': str(entry.get('album') or ''),
        'isrc': str(entry.get('isrc') or '').strip().upper(),
        'duration': float(entry.get('duration') or 0),
    }


def ytm_video_row(song: dict[str, Any], video_id: str) -> Optional[dict]:
    """The YouTube Music song row of *video_id* (found by searching the
    song, as ``providers.find_match_for_video`` does), ``None`` when it is
    not a YouTube Music song (a plain YouTube video). Raises
    :class:`LookupFailed` when YouTube Music can't be asked."""

    from downtify.sources import providers  # noqa: PLC0415

    query = f'{" ".join(song.get("artists") or [])} {song.get("name") or ""}'
    query = query.strip()
    if not query:
        return None
    try:
        results = providers._ytm().search(query, filter='songs', limit=10)
    except Exception as exc:
        raise LookupFailed(f'YouTube Music lookup failed: {exc}') from exc
    for result in results or []:
        if isinstance(result, dict) and result.get('videoId') == video_id:
            return result
    return None


def youtube_title(video_id: str) -> str:
    """A YouTube video's title (``''`` when YouTube doesn't say: gone or
    private). Raises :class:`LookupFailed` when it can't be asked."""

    import httpx  # noqa: PLC0415

    url = f'https://www.youtube.com/watch?v={video_id}'
    try:
        resp = httpx.get(
            OEMBED_URL, params={'url': url, 'format': 'json'}, timeout=15
        )
    except Exception as exc:
        raise LookupFailed(f'YouTube title lookup failed: {exc}') from exc
    if resp.status_code in {400, 401, 403, 404}:
        return ''
    if resp.status_code != 200:
        raise LookupFailed(f'YouTube title lookup: HTTP {resp.status_code}')
    try:
        return str(resp.json().get('title') or '')
    except ValueError:
        return ''


def deezer_reference(isrc: str) -> tuple[float, int]:
    """``(seconds, explicit)`` of the song with *isrc* on Deezer;
    ``(0, -1)`` when Deezer doesn't know it. Raises :class:`LookupFailed`
    when Deezer can't be reached."""

    from downtify.metadata import deezer  # noqa: PLC0415

    try:
        data = deezer._get_json(f'{DEEZER_ISRC_URL}{isrc}')
    except deezer.DeezerRefused:
        return 0.0, -1
    except ValueError as exc:
        raise LookupFailed(f'Deezer lookup failed: {exc}') from exc
    try:
        seconds = float(data.get('duration') or 0)
    except (TypeError, ValueError):
        seconds = 0.0
    explicit = data.get('explicit_lyrics')
    return seconds, (-1 if explicit is None else int(bool(explicit)))


def _entry_key(entry: dict[str, Any]) -> str:
    """The ownership key of a library row: the listing has a size, not
    a key (a row that carries one keeps it)."""

    if entry.get('content_key'):
        return str(entry['content_key'])
    from downtify.library.catalog import entry_content_key  # noqa: PLC0415

    return entry_content_key(entry)


def library_facts(
    file: str,
    entry: dict[str, Any],
    source_row: Optional[dict[str, Any]],
    provider: str,
    *,
    signature: Optional[dict[str, Any]],
    ytm_lookup: Callable[[dict, str], Optional[dict]] = ytm_video_row,
    deezer_lookup: Callable[[str], tuple[float, int]] = deezer_reference,
    title_lookup: Callable[[str], str] = youtube_title,
) -> dict[str, Any]:
    """What the checks need to know about the library *file* (*entry*:
    its library row; *source_row*: its ``file_download_sources`` row).
    Lookups raise :class:`LookupFailed`, which is passed on."""

    song = song_from_entry(entry)
    video_id = str((source_row or {}).get('source') or '').strip()
    # A SoundCloud URL (or an uploaded file's '') is not a video.
    if '/' in video_id:
        video_id = ''
    facts: dict[str, Any] = {
        'content_key': _entry_key(entry),
        'video_id': video_id,
        'plain_youtube': int(provider == 'youtube'),
        'video_title': '',
        'video_explicit': -1,
        'file_seconds': float(entry.get('duration') or 0),
        'reference_seconds': 0.0,
        'reference_explicit': -1,
        'file_explicit': int(bool(entry.get('explicit'))),
        'signature': signature,
        'title': song['name'],
        'artist': song['artist'],
        'album': song['album_name'],
    }
    if video_id:
        row = ytm_lookup(song, video_id)
        if row is not None:
            facts['plain_youtube'] = 0
            facts['video_title'] = str(row.get('title') or '')
            facts['video_explicit'] = int(bool(row.get('isExplicit')))
        else:
            facts['plain_youtube'] = 1
            facts['video_title'] = title_lookup(video_id)
    if song['isrc']:
        seconds, explicit = deezer_lookup(song['isrc'])
        facts['reference_seconds'] = float(seconds or 0)
        facts['reference_explicit'] = int(explicit)
    return facts


# ── Runs in a thread (Check, Listen deeper) ─────────────────────────────

#: A YouTube lookup at most this often (seconds).
YOUTUBE_PAUSE_SECONDS = 1.5
#: And Deezer.
DEEZER_PAUSE_SECONDS = 0.2
#: Waits after a failed lookup; the last one repeats.
BACKOFF_SECONDS = (60.0, 120.0, 240.0)
#: Failed lookups in a row that end a run (it resumes next time).
MAX_ERRORS_IN_A_ROW = 5


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class _ThreadRun:
    """A run over files in a worker thread, with a status dict, Stop and
    the back-off of :data:`BACKOFF_SECONDS`."""

    #: The start of the task title (``JobSpec.task_title_prefix``).
    title = ''

    def __init__(self, *, sleep: Callable[[float], None] = time.sleep):
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._sleep = sleep
        self._thread: Optional[threading.Thread] = None
        self._status: dict[str, Any] = {'state': 'idle'}

    @property
    def running(self) -> bool:
        return self._status.get('state') == 'running'

    def stop(self) -> None:
        self._stop.set()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._status)

    def start(self, user_id: int = 0, *, wait: bool = False) -> bool:
        with self._lock:
            if self._status.get('state') == 'running':
                return False
            self._stop.clear()
            self._status = {
                'state': 'running',
                'user_id': int(user_id or 0),
                'done': 0,
                'total': 0,
                'started_at': _now_iso(),
                'finished_at': None,
                'error': None,
            }
        thread = threading.Thread(
            target=self._main, name=type(self).__name__, daemon=True
        )
        self._thread = thread
        thread.start()
        if wait:
            thread.join()
        return True

    def _set(self, **values: Any) -> None:
        with self._lock:
            self._status.update(values)

    def _main(self) -> None:
        state, error = 'done', None
        try:
            state = self._run()
        except _RunFailed as exc:
            state, error = 'failed', str(exc)[:300]
        except Exception as exc:
            logger.opt(exception=True).warning('{} failed', self.title)
            state, error = 'failed', str(exc)[:300]
        self._set(state=state, error=error, finished_at=_now_iso())
        self._finished()

    def _run(self) -> str:  # pragma: no cover - each run has its own
        raise NotImplementedError

    def _finished(self) -> None:
        """Called once the status says how the run ended."""

    def _rest(self, seconds: float) -> None:
        if seconds > 0 and not self._stop.is_set():
            self._sleep(seconds)

    def _try(self, errors: list[int], fn: Callable[[], Any]) -> Any:
        """Run *fn*; a :class:`LookupFailed` waits and tries again, and
        after :data:`MAX_ERRORS_IN_A_ROW` in a row the run fails."""

        while True:
            try:
                found = fn()
            except LookupFailed as exc:
                errors[0] += 1
                logger.info('{}: {}', self.title, exc)
                if errors[0] >= MAX_ERRORS_IN_A_ROW:
                    raise _RunFailed(str(exc)) from exc
                index = min(errors[0], len(BACKOFF_SECONDS)) - 1
                self._rest(BACKOFF_SECONDS[index])
                if self._stop.is_set():
                    raise _Stopped from exc
                continue
            errors[0] = 0
            return found


class _RunFailed(Exception):
    pass


class _Stopped(Exception):
    pass


# ── Check ───────────────────────────────────────────────────────────────


def _default_store() -> Optional[WrongSongsStore]:
    from downtify.services import state as app_state  # noqa: PLC0415

    return app_state.state.wrong_songs


def youtube_files() -> list[tuple[str, dict[str, Any], str]]:
    """``(file, entry, provider)`` of every library file that came from
    YouTube Music or YouTube, as "Upgrade YouTube downloads" finds them
    (lossless files included: a YouTube download is never lossless, but
    a converted one can be)."""

    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    entries = yu._default_entries()
    providers = yu._default_providers(entries)
    return [
        (file, entry, providers.get(file, ''))
        for file, entry in entries.items()
        if providers.get(file, '') in YOUTUBE_PROVIDERS
    ]


def _default_source_of(file: str) -> Optional[dict[str, Any]]:
    from downtify.services import state as app_state  # noqa: PLC0415

    sources = app_state.state.download_sources
    return sources.get(file) if sources is not None else None


def _default_signature_of(file: str) -> Optional[dict[str, Any]]:
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    path = yu._default_resolve(file)
    return audio_signature(path) if path is not None else None


def _follow_moves(
    store: WrongSongsStore,
    files: list[tuple[str, dict[str, Any], str]],
    listed: set[str],
) -> None:
    """A file moved to another folder keeps its content key (name and
    size): its row, decision included, moves with it."""

    known = store.known_files()
    new_by_key: dict[str, str] = {}
    for file, entry, _provider in files:
        name = _file_key(file)
        key = _entry_key(entry)
        if name not in known and key:
            new_by_key.setdefault(key, name)
    if not new_by_key:
        return
    for old in sorted(known - listed):
        key = (store.get(old) or {}).get('content_key') or ''
        new = new_by_key.pop(key, None)
        if new is not None:
            store.rename(old, new)


class CheckRunner(_ThreadRun):
    """Checks every YouTube download in the library, one at a time, at
    an easy pace. A file already checked with the same audio is skipped,
    so a stopped or restarted check carries on."""

    title = 'Check YouTube downloads'

    def __init__(
        self,
        *,
        store: Callable[[], Optional[WrongSongsStore]] = _default_store,
        list_files: Callable[
            [], list[tuple[str, dict[str, Any], str]]
        ] = youtube_files,
        source_of: Callable[[str], Optional[dict]] = _default_source_of,
        signature_of: Callable[[str], Optional[dict]] = _default_signature_of,
        ytm_lookup: Callable[[dict, str], Optional[dict]] = ytm_video_row,
        deezer_lookup: Callable[[str], tuple[float, int]] = deezer_reference,
        title_lookup: Callable[[str], str] = youtube_title,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(sleep=sleep)
        self._store = store
        self._list_files = list_files
        self._source_of = source_of
        self._signature_of = signature_of
        self._ytm = ytm_lookup
        self._deezer = deezer_lookup
        self._title = title_lookup

    def _run(self) -> str:
        store = self._store()
        if store is None:
            raise _RunFailed('The library database is not ready')
        files = [
            row for row in self._list_files() if row[2] in YOUTUBE_PROVIDERS
        ]
        self._set(total=len(files))
        if files:
            # What is no longer a YouTube download (replaced, deleted)
            # leaves the lists; decisions stay. An empty listing says
            # nothing (the library may not be read yet).
            listed = {_file_key(file) for file, _e, _p in files}
            _follow_moves(store, files, listed)
            stale = [
                f
                for f in store.known_files()
                if f not in listed
                and (store.get(f) or {}).get('status') not in DECIDED
            ]
            store.drop_files(stale)
        errors = [0]
        try:
            for file, entry, provider in files:
                if self._stop.is_set():
                    return 'stopped'
                self._one(store, file, entry, provider, errors)
                with self._lock:
                    self._status['done'] += 1
        except _Stopped:
            return 'stopped'
        return 'stopped' if self._stop.is_set() else 'done'

    def _one(
        self,
        store: WrongSongsStore,
        file: str,
        entry: dict[str, Any],
        provider: str,
        errors: list[int],
    ) -> None:
        signature = self._signature_of(file)
        if store.checked(file, signature):
            return
        source_row = self._source_of(file)
        looked = {'youtube': False, 'deezer': False}

        def ytm(song: dict, video_id: str) -> Optional[dict]:
            if looked['youtube']:
                self._rest(YOUTUBE_PAUSE_SECONDS)
            looked['youtube'] = True
            return self._ytm(song, video_id)

        def title(video_id: str) -> str:
            self._rest(YOUTUBE_PAUSE_SECONDS)
            return self._title(video_id)

        def deezer(isrc: str) -> tuple[float, int]:
            looked['deezer'] = True
            return self._deezer(isrc)

        facts = self._try(
            errors,
            lambda: library_facts(
                file,
                entry,
                source_row,
                provider,
                signature=signature,
                ytm_lookup=ytm,
                deezer_lookup=deezer,
                title_lookup=title,
            ),
        )
        store.upsert_facts(file, facts)
        row = store.get(file) or {}
        store.set_reasons(
            file,
            reasons(
                {**facts, 'acoustid': row.get('acoustid')},
                song_from_entry(entry),
            ),
        )
        if looked['youtube']:
            self._rest(YOUTUBE_PAUSE_SECONDS)
        elif looked['deezer']:
            self._rest(DEEZER_PAUSE_SECONDS)

    def status(self) -> dict[str, Any]:
        out = super().status()
        store = self._store()
        if store is not None:
            counts = store.counts()
            out['suspects'] = counts['suspect']
            out['checked'] = sum(counts.values())
            out['reason_counts'] = store.reason_counts()
            out['last_checked_at'] = store.last_checked_at()
        return out


def _file_key(file: str) -> str:
    return str(file or '').replace('\\', '/').strip('/')


def check_task(runner: CheckRunner) -> Optional[Task]:
    """The Check as a notification task (``None`` before the first)."""

    status = runner.status()
    state = status.get('state')
    if state not in {'running', 'done', 'stopped', 'failed'}:
        return None
    suspects = int(status.get('suspects') or 0)
    return Task(
        key=f'wrong_songs:check:{status.get("started_at")}',
        kind='wrong_songs',
        title=CheckRunner.title,
        state=state,
        done=int(status.get('done') or 0),
        total=int(status.get('total') or 0),
        summary=[
            ('Checked', f'{int(status.get("checked") or 0):,}'),
            (
                'Suspects',
                summary_text(status.get('reason_counts') or {}, suspects),
            ),
        ],
        error=str(status.get('error') or 'The check failed')
        if state == 'failed'
        else '',
    )


_check_runner: Optional[CheckRunner] = None


def check_runner() -> CheckRunner:
    global _check_runner
    if _check_runner is None:
        _check_runner = CheckRunner()
    return _check_runner


# ── New downloads ───────────────────────────────────────────────────────


def _read_explicit(path: Path) -> bool:
    from downtify.library.metadata import read_explicit  # noqa: PLC0415

    try:
        return bool(read_explicit(path))
    except Exception:
        return False


def _content_key(filename: str) -> str:
    from downtify.services.ownership import stored_content_key  # noqa: PLC0415

    try:
        return stored_content_key(filename) or ''
    except Exception:
        return ''


def note_download(
    song: dict[str, Any],
    filename: str,
    full: Path,
    *,
    store: Optional[WrongSongsStore] = None,
) -> Optional[str]:
    """Check the YouTube download *filename* (at *full*) right away, from
    what the downloader knew (``song['youtube_facts']``, see
    ``downloader._youtube_facts``). Returns its status, or ``None`` when it
    is not a YouTube download. An upload whose title isn't known (a plain
    YouTube video) is left for the next Check to look up."""

    facts_in = song.get('youtube_facts')
    provider = str(song.get('download_provider') or '')
    if not facts_in or provider not in YOUTUBE_PROVIDERS:
        return None
    store = store if store is not None else _default_store()
    if store is None:
        return None
    signature = audio_signature(full)
    facts = {
        **facts_in,
        'content_key': _content_key(filename),
        'file_seconds': float((signature or {}).get('length') or 0),
        'file_explicit': int(_read_explicit(full)),
        'signature': signature,
        'title': str(song.get('name') or ''),
        'artist': ', '.join(str(a) for a in song.get('artists') or [])
        or str(song.get('artist') or ''),
        'album': str(song.get('album_name') or ''),
    }
    store.upsert_facts(filename, facts)
    known_title = bool(facts.get('video_title'))
    return store.set_reasons(
        filename, reasons(facts, song), checked=known_title
    )


# ── Review ──────────────────────────────────────────────────────────────

#: What the admin can say about a song.
DECISIONS = ('correct', 'wrong', 'undo')


def _sources() -> Any:
    from downtify.services import state as app_state  # noqa: PLC0415

    return app_state.state.download_sources


def song_of(row: dict[str, Any]) -> dict[str, Any]:
    """The song a stored row is about (its stored title and artists)."""

    artist = str(row.get('artist') or '')
    artists = [a.strip() for a in artist.replace(';', ',').split(',')]
    return {
        'name': str(row.get('title') or ''),
        'artists': [a for a in artists if a],
        'album_name': str(row.get('album') or ''),
    }


def _rejection_keys(row: dict[str, Any], sources: Any) -> list[str]:
    recorded = sources.get(row['file']) if sources is not None else None
    return sorted({
        *((recorded or {}).get('track_keys') or []),
        *track_keys(song_of(row)),
    })


def decide(
    file: str,
    decision: str,
    *,
    store: Optional[WrongSongsStore] = None,
) -> Optional[dict[str, Any]]:
    """Store the admin's *decision* about *file*. ``wrong`` rejects its
    YouTube video for the song, so no download picks it again; ``undo``
    takes a ``wrong`` back (and its rejection) or a ``correct``, putting
    the song back in "To review". The row, or ``None`` for a file the
    checker doesn't know."""

    if decision not in DECISIONS:
        raise ValueError(f'Not a decision: {decision}')
    store = store if store is not None else _default_store()
    if store is None:
        return None
    row = store.get(file)
    if row is None:
        return None
    sources = _sources()
    video_id = str(row.get('video_id') or '')
    if decision == 'wrong':
        if video_id and sources is not None:
            sources.reject(video_id, _rejection_keys(row, sources))
        return store.decide(file, 'wrong')
    if decision == 'undo' and row['status'] == 'wrong':
        if video_id and sources is not None:
            sources.allow(video_id, _rejection_keys(row, sources))
    if decision == 'correct':
        return store.decide(file, 'correct')
    return store.decide(file, 'suspect')


#: The stored columns a page of the section shows.
_PUBLIC = (
    'file',
    'title',
    'artist',
    'album',
    'video_id',
    'plain_youtube',
    'video_title',
    'file_seconds',
    'reference_seconds',
    'reasons',
    'notes',
    'acoustid',
    'status',
    'why',
)


def public_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: row.get(key) for key in _PUBLIC}


# ── Listen deeper ───────────────────────────────────────────────────────

#: AcoustID's verdicts as stored.
_ACOUSTID_VERDICTS = {
    'different': 'other',
    'confirmed': 'same',
    'unknown': 'unknown',
}


def _default_acoustid_key() -> str:
    from downtify.web.routes import acoustid as acoustid_routes  # noqa: PLC0415

    return acoustid_routes.current_key()


def _default_resolve(file: str) -> Optional[Path]:
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    return yu._default_resolve(file)


def _default_identify(path: Path, song: dict[str, Any], key: str) -> Any:
    from downtify.metadata import acoustid  # noqa: PLC0415

    return acoustid.identify(path, song, key)


def refresh_reasons(store: WrongSongsStore, file: str) -> Optional[str]:
    """Work the reasons out again from what is stored (after AcoustID
    answered); its status."""

    row = store.get(file)
    if row is None:
        return None
    notes = [n for n in row['notes'] if n != 'acoustid_same']
    if row.get('acoustid') == 'same':
        notes.append('acoustid_same')
    return store.set_reasons(file, reasons(row, song_of(row)), notes=notes)


class ListenRunner(_ThreadRun):
    """Asks AcoustID about every suspect not asked yet: another recording
    is a reason of its own; the same song only a note (a beeped clean edit
    fingerprints as the same recording, so it clears nothing)."""

    title = 'Listen deeper'

    def __init__(
        self,
        *,
        store: Callable[[], Optional[WrongSongsStore]] = _default_store,
        key: Callable[[], str] = _default_acoustid_key,
        resolve: Callable[[str], Optional[Path]] = _default_resolve,
        identify: Callable[[Path, dict, str], Any] = _default_identify,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(sleep=sleep)
        self._store = store
        self._key = key
        self._resolve = resolve
        self._identify = identify

    def _run(self) -> str:
        from downtify.metadata import acoustid  # noqa: PLC0415

        store = self._store()
        if store is None:
            raise _RunFailed('The library database is not ready')
        key = self._key()
        if not key:
            raise _RunFailed('No AcoustID application key is set')
        rows = [r for r in store.rows('suspect') if not r.get('acoustid')]
        self._set(total=len(rows))
        errors = [0]

        def ask(path: Path, song: dict[str, Any]) -> Any:
            try:
                return self._identify(path, song, key)
            except (acoustid.InvalidKey, acoustid.NoFingerprinter) as exc:
                raise _RunFailed(str(exc)) from exc
            except acoustid.AcoustIDError as exc:
                raise LookupFailed(f'AcoustID: {exc}') from exc

        try:
            for row in rows:
                if self._stop.is_set():
                    return 'stopped'
                path = self._resolve(row['file'])
                if path is not None:
                    song = {**song_of(row), 'duration': row['file_seconds']}
                    found = self._try(errors, lambda: ask(path, song))
                    verdict = _ACOUSTID_VERDICTS.get(
                        str(getattr(found, 'verdict', '')), 'unknown'
                    )
                    store.set_acoustid(row['file'], verdict)
                    refresh_reasons(store, row['file'])
                with self._lock:
                    self._status['done'] += 1
        except _Stopped:
            return 'stopped'
        return 'stopped' if self._stop.is_set() else 'done'


def listen_task(runner: ListenRunner) -> Optional[Task]:
    status = runner.status()
    state = status.get('state')
    if state not in {'running', 'done', 'stopped', 'failed'}:
        return None
    return Task(
        key=f'wrong_songs:listen:{status.get("started_at")}',
        kind='wrong_songs',
        title=ListenRunner.title,
        state=state,
        done=int(status.get('done') or 0),
        total=int(status.get('total') or 0),
        error=str(status.get('error') or 'Listening failed')
        if state == 'failed'
        else '',
    )


_listen_runner: Optional[ListenRunner] = None


def listen_runner() -> ListenRunner:
    global _listen_runner
    if _listen_runner is None:
        _listen_runner = ListenRunner()
    return _listen_runner


# ── Replace ─────────────────────────────────────────────────────────────

#: Lengths closer than this are the same audio again (seconds).
#: (YouTube Music gives whole seconds, so allow for the rounding.)
SAME_AUDIO_SECONDS = 1.5


def _default_read_entry(path: Path) -> dict[str, Any]:
    from downtify.library.metadata import read_audio_metadata  # noqa: PLC0415

    return read_audio_metadata(path)


def _default_slskd_ready() -> bool:
    """slskd on and the music trash on: the slskd step places its copy as
    "Upgrade YouTube downloads" does, old file to the trash."""

    from downtify.services import state as app_state  # noqa: PLC0415

    downloader = app_state.state.downloader
    slskd = dict(getattr(downloader, 'slskd_settings', None) or {})
    return (
        bool(slskd.get('enabled'))
        and app_state.state.library_trash is not None
    )


def _default_slskd_settings() -> dict[str, Any]:
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    return yu._default_settings()


async def _default_upgrade(row: dict[str, Any], **kwargs: Any) -> Any:
    from downtify.upgrade import youtube_upgrade as yu  # noqa: PLC0415

    return await yu.upgrade_one(row, **kwargs)


def _default_youtube_held() -> bool:
    from downtify.sources.ytdlp.youtube_hold import hold  # noqa: PLC0415

    return bool(hold.held)


def _default_find_match(
    song: dict[str, Any], exclude: set[str]
) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    from downtify.sources import providers  # noqa: PLC0415

    with providers.excluding_sources(exclude):
        return providers.find_match(song)


def _default_rejected_for(song: dict[str, Any]) -> set[str]:
    sources = _sources()
    return sources.rejected_for(song) if sources is not None else set()


def _default_replace(
    file: str,
    full: Path,
    video_id: str,
    song: dict[str, Any],
    entry: dict[str, Any],
) -> None:
    """Replace audio's own swap and follow-ups: same path, format and
    tags; the old upload rejected and the new one recorded; remembered as
    replaced by hand."""

    from downtify.services import state as app_state  # noqa: PLC0415
    from downtify.services.ownership import content_key_for  # noqa: PLC0415
    from downtify.upgrade import audio_replace  # noqa: PLC0415
    from downtify.web.routes import library_tools  # noqa: PLC0415

    try:
        old_key = content_key_for(full) or ''
    except Exception:
        old_key = ''
    audio_replace.replace_audio(
        app_state.state.downloader, full, video_id, song=song
    )
    library_tools.after_replacement(file, full, old_key)
    library_tools._remember_replacement(file, full, entry, video_id)
    library_tools._mark_hand_replaced(file, 'youtube')


def _default_turn() -> Any:
    from downtify.maintenance import slots  # noqa: PLC0415

    return slots.turn()


@dataclass
class ReplaceDeps:
    """What replacing reaches (faked in tests)."""

    store: Callable[[], Optional[WrongSongsStore]] = _default_store
    resolve: Callable[[str], Optional[Path]] = _default_resolve
    read_entry: Callable[[Path], dict[str, Any]] = _default_read_entry
    slskd_ready: Callable[[], bool] = _default_slskd_ready
    slskd_settings: Callable[[], dict[str, Any]] = _default_slskd_settings
    upgrade: Callable[..., Awaitable[Any]] = _default_upgrade
    youtube_held: Callable[[], bool] = _default_youtube_held
    find_match: Callable[
        [dict[str, Any], set[str]],
        tuple[Optional[str], Optional[dict[str, Any]]],
    ] = _default_find_match
    rejected_for: Callable[[dict[str, Any]], set[str]] = _default_rejected_for
    replace: Callable[..., None] = _default_replace
    signature_of: Callable[[Path], Optional[dict[str, Any]]] = audio_signature
    explicit_of: Callable[[Path], bool] = _read_explicit
    turn: Callable[[], Any] = _default_turn


async def _slskd_step(
    row: dict[str, Any],
    entry: dict[str, Any],
    user_id: int,
    deps: ReplaceDeps,
    store: WrongSongsStore,
) -> tuple[Optional[str], str]:
    """``(status, why)``: a status when slskd replaced the file."""

    if not deps.slskd_ready():
        return None, 'slskd_off'
    outcome = await deps.upgrade(
        {'file': row['file'], 'real_kbps': 128},
        entry=entry,
        settings=deps.slskd_settings(),
        user_id=user_id,
    )
    if getattr(outcome, 'status', '') != 'upgraded':
        return None, 'no_slskd_copy'
    new_file = str(getattr(outcome, 'new_file', '') or row['file'])
    # Publishing moved the row along (rekey) - or left it on the old name.
    if store.get(new_file) is None and store.get(row['file']) is not None:
        store.rename(row['file'], new_file)
    if store.get(new_file) is not None:
        store.set_status(new_file, 'replaced')
        store.set_why(new_file, '')
    return 'replaced', ''


def _match_seconds(match: Optional[dict[str, Any]]) -> float:
    if not match:
        return 0.0
    if match.get('duration_seconds'):
        return float(match['duration_seconds'])
    from downtify.sources.providers import _parse_duration  # noqa: PLC0415

    return float(_parse_duration(match.get('duration')) or 0)


def _youtube_song(
    row: dict[str, Any], entry: dict[str, Any]
) -> dict[str, Any]:
    song = song_from_entry(entry)
    # The song's real length when known: the file's is the wrong cut's.
    seconds = float(row.get('reference_seconds') or 0) or float(
        entry.get('duration') or 0
    )
    return {**song, 'duration': int(round(seconds))}


async def _youtube_step(
    row: dict[str, Any],
    full: Path,
    entry: dict[str, Any],
    deps: ReplaceDeps,
    store: WrongSongsStore,
) -> tuple[Optional[str], str]:
    if deps.youtube_held():
        return None, 'youtube_paused'
    song = _youtube_song(row, entry)
    exclude = set(deps.rejected_for(song))
    if row.get('video_id'):
        exclude.add(str(row['video_id']))
    video_id, match = await asyncio.to_thread(deps.find_match, song, exclude)
    if not video_id:
        return None, 'no_youtube_match'
    seconds = _match_seconds(match)
    if (
        not row.get('video_id')
        and seconds
        and abs(seconds - float(row.get('file_seconds') or 0))
        < SAME_AUDIO_SECONDS
    ):
        # No video to reject: refuse what looks like the same audio.
        return None, 'same_audio_again'
    try:
        await asyncio.to_thread(
            deps.replace, row['file'], full, video_id, song, entry
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Wrong songs: replacing {} failed', row['file']
        )
        return None, 'replace_failed'
    signature = await asyncio.to_thread(deps.signature_of, full)
    facts = {
        'video_id': video_id,
        'plain_youtube': int(match is None),
        'video_title': str((match or {}).get('title') or ''),
        'video_explicit': (
            int(bool(match.get('isExplicit'))) if match is not None else -1
        ),
        'file_seconds': float((signature or {}).get('length') or 0),
        'file_explicit': int(bool(deps.explicit_of(full))),
        'signature': signature,
        'acoustid': '',
    }
    store.upsert_facts(row['file'], facts)
    stored = store.get(row['file']) or {}
    found = reasons({**stored, **facts}, song_of(stored))
    if found:
        store.set_reasons(row['file'], found, notes=['replaced_still_suspect'])
        store.set_status(row['file'], 'suspect')
        return 'suspect', ''
    store.set_reasons(row['file'], [], notes=[])
    store.set_status(row['file'], 'replaced')
    return 'replaced', ''


async def replace_one(
    row: dict[str, Any], *, user_id: int, deps: Optional[ReplaceDeps] = None
) -> str:
    """Replace one song marked wrong; the status it ends with:
    ``replaced``, ``suspect`` (replaced, but the new copy looks wrong
    too) or ``wrong`` (nothing found; ``why`` says why)."""

    deps = deps or ReplaceDeps()
    store = deps.store()
    if store is None:
        return 'wrong'
    file = row['file']
    # The row as it is now: undone or marked correct meanwhile, it stays.
    row = store.get(file) or {}
    if row.get('status') != 'wrong':
        return 'skipped'
    full = await asyncio.to_thread(deps.resolve, file)
    if full is None:
        store.set_why(file, 'missing')
        return 'wrong'
    current = await asyncio.to_thread(deps.signature_of, full)
    if row.get('signature') and not (
        current and same_audio(row['signature'], current)
    ):
        # Other audio than the one marked wrong (an upgrade or a merge put
        # it there): never judged, so never replaced. The next check
        # looks at it afresh.
        logger.info(
            'Wrong songs: {} changed since it was marked wrong; left alone',
            file,
        )
        store.drop_files([file])
        return 'skipped'
    entry = await asyncio.to_thread(deps.read_entry, full)
    status, why = await _slskd_step(row, entry, user_id, deps, store)
    if status is not None:
        return status
    reasons_seen = [why]
    status, why = await _youtube_step(row, full, entry, deps, store)
    if status is not None:
        return status
    reasons_seen.append(why)
    # The YouTube step's reason says the most, unless it never ran.
    store.set_why(file, why or reasons_seen[0])
    return 'wrong'


class ReplaceRunner:
    """Replaces the songs marked wrong, one at a time, each taking a
    maintenance download slot."""

    title = 'Replace wrong songs'

    def __init__(self, deps: Optional[ReplaceDeps] = None) -> None:
        self._deps = deps or ReplaceDeps()
        self._status: dict[str, Any] = {'state': 'idle'}
        self._stop = False
        self._task: Optional[asyncio.Task[Any]] = None

    @property
    def running(self) -> bool:
        return self._status.get('state') == 'running'

    def status(self) -> dict[str, Any]:
        return dict(self._status)

    def stop(self) -> None:
        self._stop = True

    def start(
        self, user_id: int = 0, files: Optional[list[str]] = None
    ) -> bool:
        """Start in the background (on the server's event loop)."""

        if self.running:
            return False
        from downtify.services import state as app_state  # noqa: PLC0415

        self._status = {'state': 'running', 'done': 0, 'total': 0}
        self._task = app_state.spawn_task(
            self.run(user_id=user_id, files=files),
            name='wrong-songs-replace',
        )
        return True

    async def run(
        self, *, user_id: int, files: Optional[list[str]] = None
    ) -> None:
        self._stop = False
        store = self._deps.store()
        rows = store.rows('wrong') if store is not None else []
        if files is not None:
            wanted = {_file_key(f) for f in files}
            rows = [row for row in rows if row['file'] in wanted]
        self._status = {
            'state': 'running',
            'done': 0,
            'total': len(rows),
            'replaced': 0,
            'still_suspect': 0,
            'left': 0,
            'started_at': _now_iso(),
            'finished_at': None,
            'error': None,
        }
        state = 'done'
        try:
            for row in rows:
                if self._stop:
                    state = 'stopped'
                    break
                async with _as_async(self._deps.turn()):
                    status = await replace_one(
                        row, user_id=user_id, deps=self._deps
                    )
                key = {
                    'replaced': 'replaced',
                    'suspect': 'still_suspect',
                }.get(status, 'left')
                # Skipped (undone meanwhile, or other audio now): not left.
                if status != 'skipped':
                    self._status[key] += 1
                self._status['done'] += 1
        except Exception as exc:
            logger.opt(exception=True).warning('Replacing wrong songs failed')
            state = 'failed'
            self._status['error'] = str(exc)[:300]
        self._status['state'] = state
        self._status['finished_at'] = _now_iso()


@contextlib.asynccontextmanager
async def _as_async(manager: Any) -> AsyncIterator[None]:
    """*manager* (an async or a plain context manager) as an async one."""

    if hasattr(manager, '__aenter__'):
        async with manager:
            yield
    else:
        with manager:
            yield


def replace_task(runner: ReplaceRunner) -> Optional[Task]:
    status = runner.status()
    state = status.get('state')
    if state not in {'running', 'done', 'stopped', 'failed'}:
        return None
    return Task(
        key=f'wrong_songs:replace:{status.get("started_at")}',
        kind='wrong_songs',
        title=ReplaceRunner.title,
        state=state,
        done=int(status.get('done') or 0),
        total=int(status.get('total') or 0),
        summary=[
            ('Replaced', f'{int(status.get("replaced") or 0):,}'),
            ('Still look wrong', f'{int(status.get("still_suspect") or 0):,}'),
            ('Still to replace', f'{int(status.get("left") or 0):,}'),
        ],
        error=str(status.get('error') or 'Replacing failed')
        if state == 'failed'
        else '',
    )


_replace_runner: Optional[ReplaceRunner] = None


def replace_runner() -> ReplaceRunner:
    global _replace_runner
    if _replace_runner is None:
        _replace_runner = ReplaceRunner()
    return _replace_runner
