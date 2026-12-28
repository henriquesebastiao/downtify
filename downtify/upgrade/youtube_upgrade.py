"""Finding the library files that came from YouTube.

YouTube audio is about 128-160 kbps whatever the file says (an MP3 "320"
made from it is still that quality). Two ways to find such files:

* by recorded source: the file was downloaded from ``youtube-music`` or
  ``youtube`` (:func:`find_by_source`);
* by looking at the audio: lossy files with no recorded source at all are
  analysed (:func:`untracked_lossy`, :func:`analyse_untracked`).

A file with any other recorded source (slskd, SoundCloud, deemix, a
folder...) is never found and never analysed, nor is lossless audio. A
file this feature already upgraded is recorded as ``slskd``, so it is not
found again.

Then each found file is upgraded on its own (:func:`upgrade_one`), with
the low-bitrate report's own search, download, checks, placing and
publishing (merge into the new copy, old file to the music trash):

1. search slskd for the file's tags; nothing better → ``failed`` with
   why (``no_results``, ``no_match``, ``low_confidence``,
   ``quality_filtered``, ``not_better``);
2. a candidate that only just passes the match score is not taken
   (``weak_match``): a wrong version is worse than the YouTube copy;
3. the download's own audio is analysed: a transcode (a "320" made from
   low-quality audio) is thrown away (``copy_is_transcode``); a copy the
   analysis can't judge either way has passed every other check and is
   taken;
4. the copy is placed and published → ``upgraded``.

Every ``failed`` file simply stays as its YouTube copy, and is not tried
again unless a person asks (Try again). Nobody reviews anything.

"Better" is judged against what the file is really worth (``real_kbps``,
128 for YouTube), not its label. slskd being off or unreachable is
``stopped``: the caller stops and the file stays ``waiting``.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import re
import time
import uuid
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import (
    Any,
    AsyncContextManager,
    Awaitable,
    Callable,
    NamedTuple,
    Optional,
)

from loguru import logger

from downtify.downloads.downloader import DOWNLOAD_EXECUTOR
from downtify.downloads.file_providers import guess_provider
from downtify.library.catalog import entry_content_key
from downtify.sources import slskd
from downtify.upgrade import copy_rules, low_bitrate, true_quality
from downtify.upgrade.copy_rules import AUTO_SCORE_MARGIN
from downtify.upgrade.low_bitrate import (
    LOSSLESS_CODECS,
    LOSSLESS_EXTENSIONS,
    UpgradeError,
)
from downtify.upgrade.youtube_store import RecheckFilter, YoutubeUpgradeStore

#: Providers whose files are YouTube audio.
YOUTUBE_SOURCES = ('youtube-music', 'youtube')
#: What such a file really is worth (kbps).
YOUTUBE_REAL_KBPS = 128
#: slskd's error codes that stop the run (the file stays waiting).
_STOP_CODES = {
    'slskd_unreachable': 'unreachable',
    'slskd_off': 'not_configured',
    'slskd_busy': 'busy',
}
#: slskd's error codes renamed for the store.
_FAIL_CODES = {
    'enqueue_failed': 'transfer_failed',
    'transfer_failed': 'transfer_failed',
}

#: The ``stopped`` reason when Stop was pressed (not slskd's doing).
STOP_ASKED = 'asked'

Publish = Callable[[str, Path, Path, int], Awaitable[dict[str, Any]]]
Resolve = Callable[[str], Optional[Path]]
Stop = Callable[[], bool]


class _StopAsked(Exception):
    """Raised from slskd's wait loop when Stop is pressed."""


def _cancel_check(stop: Optional[Stop]) -> Optional[Callable[[], None]]:
    """For slskd's *cancel_check*: raises :class:`_StopAsked` once
    *stop* says yes, ending a search or a transfer wait promptly."""

    if stop is None:
        return None

    def check() -> None:
        if stop():
            raise _StopAsked

    return check


def _source_of(file: str, providers: dict[str, str]) -> str:
    """The recorded provider, else what the path gives away, else ``''``."""

    normal = str(file or '').strip().replace('\\', '/')
    return (
        providers.get(file)
        or providers.get(normal)
        or guess_provider(normal)
        or ''
    )


def _is_lossless(entry: dict[str, Any]) -> bool:
    codec = str(entry.get('codec') or '').lower()
    extension = Path(str(entry.get('file') or '')).suffix.lower().lstrip('.')
    return codec in LOSSLESS_CODECS or extension in LOSSLESS_EXTENSIONS


def find_by_source(
    entries: dict[str, dict[str, Any]], providers: dict[str, str]
) -> list[dict[str, Any]]:
    """The lossy library files recorded as coming from YouTube:
    ``{file, content_key, source, real_kbps}``. *providers* is
    ``{file: provider}``."""

    rows = []
    for file, entry in entries.items():
        source = _source_of(file, providers)
        if source not in YOUTUBE_SOURCES or _is_lossless(entry):
            continue
        rows.append({
            'file': file,
            'content_key': entry_content_key(entry),
            'source': source,
            'real_kbps': YOUTUBE_REAL_KBPS,
        })
    return rows


def untracked_lossy(
    entries: dict[str, dict[str, Any]],
    providers: dict[str, str],
    analysed: set[str],
) -> list[dict[str, Any]]:
    """The lossy files nobody knows the source of and that were not
    analysed yet (*analysed* is a set of content keys):
    ``{file, content_key}``."""

    rows = []
    for file, entry in entries.items():
        if _source_of(file, providers) or _is_lossless(entry):
            continue
        key = entry_content_key(entry)
        if key and key in analysed:
            continue
        rows.append({'file': file, 'content_key': key})
    return rows


def analyse_untracked(
    rows: list[dict[str, Any]],
    store: YoutubeUpgradeStore,
    *,
    resolve: Callable[[str], Optional[Path]],
    stop: Callable[[], bool],
    analyse: Callable[..., true_quality.Verdict] = true_quality.analyse,
) -> int:
    """Look at each file's audio (about 5 s each). A low one is stored as
    ``waiting`` from source ``analysed``; a full or unsure one as ``fine``
    (so it is not analysed again). Files that can't be found on disk are
    skipped. Stops when *stop* says so; returns how many were analysed."""

    done = 0
    for row in rows:
        if stop():
            break
        path = resolve(row['file'])
        if path is None:
            continue
        verdict = analyse(path)
        found: dict[str, Any] = {
            'file': row['file'],
            'content_key': row.get('content_key') or '',
            'source': 'analysed',
            'real_kbps': verdict.est_kbps or None,
        }
        if verdict.kind == 'low':
            found.update(status='waiting', detail=verdict.detail)
        else:
            found.update(
                status='fine',
                reason=verdict.kind,
                detail=verdict.detail,
            )
        store.upsert_found([found])
        done += 1
    return done


# ── Upgrading one file ──────────────────────────────────────────────────


class Outcome(NamedTuple):
    """What became of one file. ``status`` is a store status (``upgraded``,
    ``failed``, ``missing``) or ``stopped`` (slskd can't be used: never
    stored, the file stays ``waiting``)."""

    status: str
    reason: str = ''
    detail: str = ''
    new_file: str = ''


def _from_error(exc: UpgradeError) -> Outcome:
    code = exc.code
    if code in _STOP_CODES:
        return Outcome('stopped', _STOP_CODES[code], exc.detail)
    if code == 'missing':
        return Outcome('missing', 'missing', exc.detail)
    return Outcome('failed', _FAIL_CODES.get(code, code), exc.detail)


def _default_resolve(file: str) -> Optional[Path]:
    from downtify.library.catalog import resolve_library_file  # noqa: PLC0415
    from downtify.services import state as app_state  # noqa: PLC0415

    return resolve_library_file(file, app_state.library_context())


def _default_settings() -> dict[str, Any]:
    from downtify.services import state as app_state  # noqa: PLC0415

    downloader = app_state.state.downloader
    return dict(getattr(downloader, 'slskd_settings', None) or {})


def _default_publish() -> Publish:
    # Imported here: the routes import the upgrade modules.
    from downtify.web.routes.low_bitrate import (  # noqa: PLC0415
        publish_replacement,
    )

    return publish_replacement


def _slskd_stopped(settings: dict[str, Any], client: Any) -> Optional[Outcome]:
    """``stopped`` when slskd is off, unreachable or logged out of the
    Soulseek network (every search would fail); ``None`` when usable."""

    if not settings.get('enabled') or not client.configured():
        return Outcome('stopped', 'not_configured')
    if not client.can_connect():
        return Outcome('stopped', 'unreachable')
    server_state = getattr(client, 'server_state', None)
    server = server_state() if server_state is not None else None
    if server is not None and server.get('isLoggedIn') is False:
        return Outcome('stopped', 'offline', str(server.get('state') or ''))
    return None


#: Words that name another version of a song (ruling 12). A Soulseek
#: copy whose file name or folder adds one the song's own title, album
#: and artist don't have is never taken: "(Josh Harris Mix)" is not the
#: song. Whole words only ("Mixtape" is not "mix").
OTHER_VERSION_WORDS = frozenset({
    'mix',
    'edit',
    'version',
    'dub',
    'rework',
    'bootleg',
    'mashup',
    'vip',
    'flip',
    'live',
    'demo',
    'session',
    'acoustic',
    'unplugged',
    'cover',
    'remix',
    'instrumental',
    'karaoke',
})
#: ...except these, which name the song itself, or an album edition
#: whose folder holds the usual recordings ("Hot Fuss (Deluxe Version)").
SAME_VERSION_PHRASES = (
    'original mix',
    'album version',
    'original version',
    'deluxe version',
    'expanded version',
    'special version',
    'explicit version',
    'track version',
    'remastered',
    'remaster',
)
_WORDS = re.compile(r'[^\W_]+')


def _words(text: str) -> list[str]:
    return _WORDS.findall(str(text or '').casefold())


def _without_same_version(words: list[str]) -> list[str]:
    text = f' {" ".join(words)} '
    for phrase in SAME_VERSION_PHRASES:
        text = text.replace(f' {phrase} ', ' ')
    return text.split()


def other_version(row: dict[str, Any], song: dict[str, Any]) -> str:
    """The version word (``mix``, ``live``...) the candidate's file name
    or its folder adds to *song*, ``''`` when none: such a copy is
    another version and is never taken."""

    parts = str(row.get('filename') or '').replace('\\', '/').split('/')
    name = parts[-1].rsplit('.', 1)[0] if '.' in parts[-1] else parts[-1]
    folder = parts[-2] if len(parts) > 1 else ''
    own = set(
        _words(song.get('name'))
        + _words(song.get('album_name'))
        + _words(' '.join(song.get('artists') or []))
    )
    for word in _without_same_version(_words(f'{folder} {name}')):
        if word in OTHER_VERSION_WORDS and word not in own:
            return word
    return ''


def _candidate_name(row: dict[str, Any]) -> str:
    """The candidate's file name, without slskd's folders."""

    name = str(row.get('filename') or '').replace('\\', '/')
    return name.rsplit('/', 1)[-1]


def _score(row: dict[str, Any]) -> int:
    try:
        return int(row.get('match_score') or 0)
    except (TypeError, ValueError):
        return 0


#: A candidate that failed this way says nothing about the song: the
#: next candidate is tried (the download was already thrown away). The
#: peer aborted or never sent it, or its copy was the wrong song, length
#: or quality. Anything else (the music trash, playlists, writing the
#: file, slskd going away) would fail the same way again: the song ends.
NEXT_CANDIDATE_REASONS = frozenset({
    'transfer_failed',
    'enqueue_failed',
    'tag_mismatch',
    'length_mismatch',
    'unreadable',
    'not_better',
    'copy_is_transcode',
})


def _attempts(settings: dict[str, Any]) -> int:
    """How many candidates one song may try: slskd's Download attempts."""

    try:
        return max(1, int(settings.get('download_attempts') or 5))
    except (TypeError, ValueError):
        return 5


def _sure_candidates(
    picked: list[dict[str, Any]], min_score: int, limit: int
) -> list[dict[str, Any]]:
    """The candidates sure enough to take, in the report's order: each
    scores at least *min_score* + :data:`AUTO_SCORE_MARGIN`, each another
    user's file (or another file), at most *limit*."""

    sure = min_score + AUTO_SCORE_MARGIN
    rows, seen = [], set()
    for row in picked:
        key = (str(row.get('username') or ''), str(row.get('filename') or ''))
        if _score(row) < sure or key in seen:
            continue
        seen.add(key)
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows


async def _discard(downloaded: Path, settings: dict[str, Any]) -> None:
    """Throw slskd's downloaded copy away (only from inside slskd's
    folder)."""

    await asyncio.to_thread(low_bitrate.discard_transfer, downloaded, settings)


async def _judge_and_place(
    file: str,
    old: Path,
    downloaded: Path,
    *,
    real_kbps: int,
    settings: dict[str, Any],
    user_id: int,
    publish: Optional[Publish],
    analyse: Callable[..., true_quality.Verdict],
) -> Outcome:
    """Analyse the downloaded copy, then place and publish it: a
    transcode (``low``) never is; an ``unsure`` analysis is (the copy
    already passed the tag, length and bitrate checks). Any unexpected
    error ends ``failed`` with slskd's copy thrown away (nobody else
    knows where it is)."""

    try:
        return await _judge_and_place_or_raise(
            file,
            old,
            downloaded,
            real_kbps=real_kbps,
            settings=settings,
            user_id=user_id,
            publish=publish,
            analyse=analyse,
        )
    except Exception as exc:
        logger.opt(exception=True).warning(
            'YouTube upgrade: replacing {} failed', file
        )
        # slskd's raw copy only, never the placed new file.
        await _discard(downloaded, settings)
        return Outcome('failed', 'failed', str(exc))


async def _judge_and_place_or_raise(
    file: str,
    old: Path,
    downloaded: Path,
    *,
    real_kbps: int,
    settings: dict[str, Any],
    user_id: int,
    publish: Optional[Publish],
    analyse: Callable[..., true_quality.Verdict],
) -> Outcome:
    verdict = await asyncio.to_thread(analyse, downloaded)
    if verdict.kind == 'low':
        await _discard(downloaded, settings)
        return Outcome('failed', 'copy_is_transcode', verdict.detail)
    if verdict.kind != 'full':
        logger.info(
            'YouTube upgrade: sound of the copy for {} unclear ({}), '
            'taken: it passed every other check',
            file,
            verdict.detail,
        )
    try:
        new, _figures = await asyncio.to_thread(
            low_bitrate.place_upgrade, old, downloaded, old_kbps=real_kbps
        )
    except UpgradeError as exc:
        # A refused copy must not join the library from slskd's folder.
        await _discard(downloaded, settings)
        return _from_error(exc)
    try:
        result = await (publish or _default_publish())(
            file, new, downloaded, user_id
        )
    except UpgradeError as exc:
        # The new copy is already taken back out; the old file stays.
        await _discard(downloaded, settings)
        return _from_error(exc)
    return Outcome('upgraded', new_file=str(result.get('new_file') or ''))


async def _in_download_thread(fn: Callable[..., Any], *args, **kwargs) -> Any:
    """*fn* in one of the download threads: a slskd search or transfer
    holds its thread for minutes, and several at once would use up the
    few that :func:`asyncio.to_thread` shares with the whole app."""

    return await asyncio.get_running_loop().run_in_executor(
        DOWNLOAD_EXECUTOR, functools.partial(fn, *args, **kwargs)
    )


async def upgrade_one(
    row: dict[str, Any],
    *,
    entry: dict[str, Any],
    settings: dict[str, Any],
    user_id: int,
    publish: Optional[Publish] = None,
    analyse: Callable[..., true_quality.Verdict] = true_quality.analyse,
    client: Any = None,
    resolve: Optional[Resolve] = None,
    stop: Optional[Stop] = None,
) -> Outcome:
    """Try to replace one YouTube file (*row*: ``{file, real_kbps, ...}``;
    *entry*: its library row, whose tags are searched for) with a real
    slskd copy. Writes nothing to the store: the caller records the
    outcome (except ``stopped``). *publish* defaults to the low-bitrate
    report's :func:`publish_replacement`; *resolve* maps the library file
    to its path. *stop* says yes once Stop was pressed: the search or the
    transfer being waited on ends (cancelled in slskd) and the outcome is
    ``stopped`` (:data:`STOP_ASKED`), the file left waiting."""

    file = str(row['file'])
    real_kbps = int(row.get('real_kbps') or YOUTUBE_REAL_KBPS)
    old = await asyncio.to_thread(resolve or _default_resolve, file)
    if old is None:
        return Outcome('missing', 'missing')
    client = client or slskd.SlskdClient(settings)
    stopped = await asyncio.to_thread(_slskd_stopped, settings, client)
    if stopped is not None:
        return stopped
    song = low_bitrate.song_for_entry(entry)
    why: dict[str, Any] = {}
    try:
        picked = await _in_download_thread(
            low_bitrate.search_candidates,
            song,
            settings,
            real_kbps,
            include_lossless=False,
            client=client,
            why=why,
            reject=lambda row: other_version(row, song),
            cancel_check=_cancel_check(stop),
        )
    except UpgradeError as exc:
        return _from_error(exc)
    except _StopAsked:
        return Outcome('stopped', STOP_ASKED)
    if not picked:
        return Outcome(
            'failed', why.get('reason') or 'no_results', why.get('detail', '')
        )
    min_score = slskd._match_min_score(settings)
    candidates = _sure_candidates(picked, min_score, _attempts(settings))
    if not candidates:
        # Left as the YouTube copy: a wrong version would be worse.
        return Outcome(
            'failed',
            'weak_match',
            f'best match {_score(picked[0])} '
            f'({_candidate_name(picked[0])}), '
            f'needs {min_score + AUTO_SCORE_MARGIN}',
        )
    outcome = Outcome('failed', 'no_match')
    for number, candidate in enumerate(candidates, 1):
        if stop is not None and stop():
            return Outcome('stopped', STOP_ASKED)
        if number > 1:
            logger.info(
                'YouTube upgrade: {} ({}), trying the next copy for {}',
                outcome.reason,
                outcome.detail,
                file,
            )
        outcome = await _try_candidate(
            file,
            old,
            song,
            candidate,
            real_kbps=real_kbps,
            settings=settings,
            user_id=user_id,
            publish=publish,
            analyse=analyse,
            client=client,
            stop=stop,
        )
        if outcome.reason not in NEXT_CANDIDATE_REASONS:
            break
    # The last failure is the one stored.
    return outcome


async def _try_candidate(
    file: str,
    old: Path,
    song: dict[str, Any],
    candidate: dict[str, Any],
    *,
    real_kbps: int,
    settings: dict[str, Any],
    user_id: int,
    publish: Optional[Publish],
    analyse: Callable[..., true_quality.Verdict],
    client: Any,
    stop: Optional[Stop] = None,
) -> Outcome:
    """Download one candidate, then judge, place and publish it."""

    try:
        downloaded = await _in_download_thread(
            low_bitrate.fetch_candidate,
            song,
            settings,
            candidate,
            client=client,
            skip=_not_the_transfer(old),
            cancel_check=_cancel_check(stop),
        )
    except UpgradeError as exc:
        return _from_error(exc)
    except _StopAsked:
        # fetch_candidate cancelled the transfer in slskd.
        return Outcome('stopped', STOP_ASKED)
    logger.info('YouTube upgrade: {} downloaded for {}', downloaded.name, file)
    return await _judge_and_place(
        file,
        old,
        downloaded,
        real_kbps=real_kbps,
        settings=settings,
        user_id=user_id,
        publish=publish,
        analyse=analyse,
    )


def _record(
    store: YoutubeUpgradeStore,
    file: str,
    outcome: Outcome,
    settings: Optional[dict[str, Any]] = None,
) -> None:
    """Store *file*'s outcome. A "no acceptable slskd copy" one keeps the
    rules it was judged by (*settings*, the dict the job used). If the
    row moved to the new copy meanwhile (a merge or rename followed the
    file), the outcome goes there, so the new copy is never left
    ``waiting``."""

    judged = ''
    if (
        settings is not None
        and outcome.status == 'failed'
        and outcome.reason in copy_rules.NO_COPY_REASONS
    ):
        judged = copy_rules.dump(copy_rules.snapshot(settings))
    fields = (
        outcome.status,
        outcome.reason,
        outcome.detail,
        outcome.new_file,
        judged,
    )
    if store.finish(file, *fields):
        return
    if outcome.new_file and store.get(outcome.new_file) is not None:
        store.finish(outcome.new_file, *fields)


#: A file older than the fetch's start by more than this can't be the
#: transfer (seconds; file systems round times).
FETCH_MTIME_SLACK = 2.0


def _not_the_transfer(old: Path) -> Callable[[Path], bool]:
    """For :func:`low_bitrate.fetch_candidate`'s *skip*: slskd's search
    roots can include the library, where the old YouTube file (same title,
    about the same size) would otherwise be taken for slskd's copy. Skips
    *old* itself and any file older than the moment the fetch started."""

    started = time.time() - FETCH_MTIME_SLACK
    try:
        old_resolved = old.resolve()
    except OSError:
        old_resolved = old

    def skip(path: Path) -> bool:
        try:
            if path.resolve() == old_resolved:
                return True
            return path.stat().st_mtime < started
        except OSError:
            return True

    return skip


# ── The run ─────────────────────────────────────────────────────────────

#: Seconds between two files (slskd and the peers get a breather).
PAUSE_SECONDS = 30
#: While Downtify's own downloads run or wait, the next file waits too;
#: they are looked at again every this many seconds.
DOWNLOADS_POLL_SECONDS = 15
#: Untracked files analysed between two upgrades (about 5 s each).
ANALYSE_BATCH = 20
#: The nightly run starts at this local hour...
NIGHTLY_HOUR = 3
#: ...and upgrades at most this many files.
NIGHTLY_BATCH = 200
#: While a run goes, the files left are counted at most this often (for
#: the notifications' progress).
WAITING_READ_SECONDS = 30.0


def _default_store() -> Optional[YoutubeUpgradeStore]:
    from downtify.services import state as app_state  # noqa: PLC0415

    return app_state.state.youtube_upgrade


def _default_entries() -> dict[str, dict[str, Any]]:
    from downtify.web.routes import low_bitrate as routes  # noqa: PLC0415

    return routes._entries()


def _default_providers(entries: dict[str, dict[str, Any]]) -> dict[str, str]:
    """``{file: provider}`` as the low-bitrate report knows it (the
    recorded provider, else what the path gives away)."""

    from downtify.web.routes import low_bitrate as routes  # noqa: PLC0415

    rows = [{'file': file} for file in entries]
    routes._sources(rows, entries)
    return {row['file']: row['source'] for row in rows if row.get('source')}


def _default_announce() -> None:
    from downtify.services import library_events  # noqa: PLC0415

    library_events.announce_library_changed()


def _default_downloads_busy() -> bool:
    """Whether Downtify's download queue has songs downloading or
    waiting their turn (``queued``), a Low-bitrate report replacement is
    still going (it holds slskd until it is placed), or the Library
    upgrade runs (it rewrites tags in files: no swapping files under it)."""

    from downtify.services import state as app_state  # noqa: PLC0415
    from downtify.web.routes import low_bitrate as routes  # noqa: PLC0415

    runner = getattr(app_state.state, 'upgrade_runner', None)
    if runner is not None and runner.busy():
        return True
    if any(
        job.get('status') in {'queued', 'downloading'}
        for job in list(app_state.state.download_jobs.values())
    ):
        return True
    return any(
        item.get('state') in routes._ACTIVE
        for item in list(routes._replacements.values())
    )


def _default_library_busy() -> bool:
    """Whether the Library upgrade runs (it rewrites tags in files: no
    swapping files under it)."""

    from downtify.services import state as app_state  # noqa: PLC0415

    runner = getattr(app_state.state, 'upgrade_runner', None)
    return runner is not None and bool(runner.busy())


def _default_dedicated() -> int:
    """Slots maintenance downloads have to themselves: the ones kept for
    them ("Slots for maintenance"), every slot while Focus is on, 0 when
    they share "Parallel downloads". Every song goes through slskd, so
    never more than it takes at once."""

    from downtify.services import state as app_state  # noqa: PLC0415

    return slskd._maintenance_limit(app_state.state.settings)


def _default_turn() -> AsyncContextManager[None]:
    from downtify.maintenance import slots  # noqa: PLC0415

    return slots.turn()


def _default_downloads_paused() -> bool:
    """Whether the download queue is paused (by hand, by the slskd
    outage guard, or restored paused after a restart)."""

    from downtify.downloads.queue import queue_pause  # noqa: PLC0415

    return queue_pause.paused


def _default_spawn(coro: Any, name: str) -> asyncio.Task[Any]:
    from downtify.services import state as app_state  # noqa: PLC0415

    return app_state.spawn_task(coro, name=name)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class _Tally:
    """Files tried in one run, however many at once."""

    limit: Optional[int]
    tried: int = 0

    @property
    def full(self) -> bool:
        return self.limit is not None and self.tried >= self.limit


class Runner:
    """Upgrades the found files one after the other, in the background.

    Each run first finds the files (recorded YouTube sources at once;
    lossy files of unknown source are analysed :data:`ANALYSE_BATCH` at a
    time between two upgrades, so the queue grows while it runs), then
    takes :meth:`YoutubeUpgradeStore.next_waiting` until nothing is left,
    :meth:`stop` is called, slskd can't be used (``stopped``: the file
    stays waiting, :attr:`last_stop` says why) or *limit* files were
    tried.

    It goes easy on slskd: one file at a time, *pause* seconds between
    two, and never while Downtify's own downloads run or wait their turn
    (*downloads_busy*) or the download queue is paused, even with
    nothing in it (*downloads_paused*: pausing means quiet). Both are
    looked at every *poll* seconds; :attr:`waiting_for_downloads` (and
    :attr:`downloads_paused`) say so meanwhile. :meth:`stop` ends either
    wait at once.

    With slots kept for maintenance (*dedicated* above 0, "Slots for
    maintenance", or every slot while Focus is on) it works on that many
    files at once, each holding one of those slots (*turn*), and no
    longer waits for Downtify's own downloads: they have slots of their
    own, or wait for Focus to end. It still waits while the queue is
    paused or the Library upgrade runs (*library_busy*). *dedicated* may
    change during a run: it is looked at after each file and every *poll*
    seconds, and a file being worked on is always finished.

    The store's ``running`` flag is kept up to date, so a restart in the
    middle of a run picks it back up (:func:`resume_after_restart`).

    A Recheck (*recheck*, a :class:`RecheckFilter`) is a run that tries
    only the songs with no acceptable slskd copy its filter picks
    (:meth:`YoutubeUpgradeStore.next_recheck`): no waiting song, no
    search of the library for new ones, no analysis. It leaves the
    store's run state alone: after a restart the maintenance line starts
    it again from its saved options, and each song tried has a fresh
    date, so only the songs left are tried."""

    def __init__(
        self,
        *,
        store: Callable[[], Optional[YoutubeUpgradeStore]] = _default_store,
        entries: Callable[[], dict[str, dict[str, Any]]] = _default_entries,
        providers: Callable[
            [dict[str, dict[str, Any]]], dict[str, str]
        ] = _default_providers,
        settings: Callable[[], dict[str, Any]] = _default_settings,
        resolve: Optional[Resolve] = None,
        upgrade: Callable[..., Awaitable[Outcome]] = upgrade_one,
        analyse: Callable[..., true_quality.Verdict] = true_quality.analyse,
        can_analyse: Callable[[], bool] = true_quality.can_analyse,
        announce: Callable[[], None] = _default_announce,
        spawn: Callable[[Any, str], asyncio.Task[Any]] = _default_spawn,
        downloads_busy: Callable[[], bool] = _default_downloads_busy,
        downloads_paused: Callable[[], bool] = _default_downloads_paused,
        library_busy: Callable[[], bool] = _default_library_busy,
        dedicated: Callable[[], int] = _default_dedicated,
        turn: Callable[[], AsyncContextManager[None]] = _default_turn,
        pause: float = PAUSE_SECONDS,
        poll: float = DOWNLOADS_POLL_SECONDS,
    ) -> None:
        self._store = store
        self._entries = entries
        self._providers = providers
        self._settings = settings
        self._resolve = resolve or _default_resolve
        self._upgrade = upgrade
        self._analyse = analyse
        self._can_analyse = can_analyse
        self._announce = announce
        self._spawn = spawn
        self._downloads_busy = downloads_busy
        self._downloads_paused_now = downloads_paused
        self._library_busy = library_busy
        self._dedicated = dedicated
        self._turn = turn
        self._pause = pause
        self._poll = poll
        self.task: Optional[asyncio.Task[Any]] = None
        self.current: Optional[str] = None
        #: Files being upgraded now (several with dedicated slots).
        self.working: list[str] = []
        self.last_stop: Optional[dict[str, Any]] = None
        self.analysing = {'done': 0, 'total': 0}
        self.analysis_off = False
        self.waiting_for_downloads = False
        self.downloads_paused = False
        self._stopping = False
        self._wake: Optional[asyncio.Event] = None
        #: The latest run since the app started, for the notifications
        #: (:meth:`run_report`).
        self._run_info: Optional[dict[str, Any]] = None
        #: ``(monotonic, count)``: the files waiting, read now and then.
        self._waiting_count: Optional[tuple[float, int]] = None
        #: The filter of the latest run when it was a Recheck.
        self._recheck: Optional[RecheckFilter] = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(
        self,
        user_id: int,
        *,
        limit: Optional[int] = None,
        nightly: bool = False,
        recheck: Optional[RecheckFilter] = None,
    ) -> bool:
        """Start a run for *user_id* (whose music trash takes the old
        files); ``False`` when one is already going. *recheck*: a Recheck
        of the songs it picks (see the class). Needs the event loop."""

        store = self._store()
        if store is None or self.running:
            return False
        if recheck is None:
            store.set_state(running=1, user_id=user_id, started_at=_now_iso())
        self._recheck = recheck
        self._stopping = False
        self.last_stop = None
        self._run_info = {
            'id': uuid.uuid4().hex[:12],
            'nightly': nightly,
            'recheck': recheck is not None,
            'limit': limit,
            'state': 'running',
            'upgraded': 0,
            'failed': 0,
            'missing': 0,
            'stop': None,
            'error': '',
        }
        self._waiting_count = None
        self.task = self._spawn(
            self._run(store, user_id, limit), 'youtube-upgrade'
        )
        return True

    def stop(self) -> None:
        """Stop: a search or a slskd transfer being waited on ends (the
        file stays waiting); a copy already downloaded is still placed."""

        self._stopping = True
        if self._wake is not None:
            self._wake.set()
        if self._rechecking:
            return  # a Recheck never set it
        store = self._store()
        if store is not None:
            store.set_state(running=0)

    @property
    def _rechecking(self) -> bool:
        return self.running and self._recheck is not None

    async def _run(
        self, store: YoutubeUpgradeStore, user_id: int, limit: Optional[int]
    ) -> None:
        self._wake = asyncio.Event()
        error = ''
        try:
            await self._run_files(store, user_id, limit)
        except asyncio.CancelledError:
            # Shut down: ``running`` stays set, so a restart resumes.
            raise
        except Exception as exc:
            logger.exception('YouTube upgrade: the run failed')
            error = str(exc)[:200] or type(exc).__name__
        self._end_run(error)
        if self._recheck is None:
            store.set_state(running=0)
        self.current = None
        self.working = []
        self.waiting_for_downloads = False
        self.downloads_paused = False

    def _end_run(self, error: str) -> None:
        info = self._run_info
        if info is None:
            return
        if error:
            info.update(state='failed', error=error)
        elif self.last_stop is not None:
            # slskd went away: the files left wait for the next run.
            info.update(state='failed', stop=dict(self.last_stop))
        elif self._stopping:
            info['state'] = 'stopped'
        else:
            info['state'] = 'done'

    def run_report(self) -> Optional[dict[str, Any]]:
        """The latest run: ``None`` before the first, else its counts and
        ``state`` (``running``, ``done``, ``stopped`` or ``failed``); while
        it runs, ``waiting`` is how many files are left to try (read at
        most every :data:`WAITING_READ_SECONDS`; for a Recheck, the songs
        its filter still picks). ``recheck``: whether it is a Recheck."""

        info = self._run_info
        if info is None:
            return None
        report = dict(info)
        if report['state'] == 'running':
            report['waiting'] = self._waiting_now()
        return report

    def _waiting_now(self) -> int:
        now = time.monotonic()
        cached = self._waiting_count
        if cached is not None and now - cached[0] < WAITING_READ_SECONDS:
            return cached[1]
        count = cached[1] if cached else 0
        try:
            store = self._store()
            if store is not None and self._recheck is not None:
                count = store.count_recheck(self._recheck)
            elif store is not None:
                count = int(store.counts().get('waiting') or 0)
        except Exception:
            logger.opt(exception=True).debug(
                'YouTube upgrade: waiting files not counted'
            )
        self._waiting_count = (now, count)
        return count

    async def _rest(self, seconds: float) -> None:
        """Sleep *seconds*, or less when :meth:`stop` is called."""

        if seconds <= 0 or self._wake is None:
            return
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._wake.wait(), seconds)

    async def _stop_asked(self) -> None:
        """Return once :meth:`stop` is called."""

        if self._wake is not None:
            await self._wake.wait()

    def _must_wait(self, dedicated: bool) -> tuple[bool, bool]:
        """``(paused, busy)`` now: whether the download queue is paused,
        and whether that or anything else :meth:`_downloads_done` waits
        for holds the run."""

        try:
            paused = bool(self._downloads_paused_now())
            return paused, paused or bool(
                self._library_busy() if dedicated else self._downloads_busy()
            )
        except Exception:
            logger.opt(exception=True).debug(
                'YouTube upgrade: download queue not readable'
            )
            return False, False

    async def _downloads_done(self, dedicated: bool = False) -> None:
        """Wait while Downtify's own downloads run or wait, or the
        download queue is paused (or until :meth:`stop`). *dedicated*:
        the run has slots of its own, so it waits only while the queue
        is paused or the Library upgrade runs. Returns early once that
        is no longer so (see :meth:`_width`): the caller looks again."""

        while not self._stopping and dedicated == (self._width() > 0):
            paused, busy = self._must_wait(dedicated)
            if not busy:
                break
            if not self.waiting_for_downloads or (
                paused != self.downloads_paused
            ):
                logger.info(
                    'YouTube upgrade: waiting, the download queue is {}',
                    'paused' if paused else 'busy',
                )
            self.waiting_for_downloads = True
            self.downloads_paused = paused
            await self._rest(self._poll)
        self.waiting_for_downloads = False
        self.downloads_paused = False

    def _find(
        self, store: YoutubeUpgradeStore
    ) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
        entries = self._entries()
        providers = self._providers(entries)
        added = store.upsert_found(find_by_source(entries, providers))
        if added:
            logger.info('YouTube upgrade: {} YouTube file(s) found', added)
        untracked = untracked_lossy(entries, providers, store.analysed_keys())
        return entries, untracked

    async def _analyse_some(
        self, store: YoutubeUpgradeStore, todo: list[dict[str, Any]]
    ) -> None:
        batch = todo[:ANALYSE_BATCH]
        del todo[:ANALYSE_BATCH]
        try:
            await asyncio.to_thread(
                analyse_untracked,
                batch,
                store,
                resolve=self._resolve,
                stop=lambda: self._stopping,
                analyse=self._analyse,
            )
        except Exception:
            logger.opt(exception=True).warning(
                'YouTube upgrade: analysing files failed'
            )
        self.analysing['done'] += len(batch)

    def _next(
        self, store: YoutubeUpgradeStore, exclude: Iterable[str] = ()
    ) -> Optional[dict[str, Any]]:
        """The next file to try, for either way of working: the next one
        the Recheck's filter picks, else the next waiting one."""

        if self._recheck is not None:
            return store.next_recheck(self._recheck, exclude)
        return store.next_waiting(exclude)

    async def _run_files(
        self, store: YoutubeUpgradeStore, user_id: int, limit: Optional[int]
    ) -> None:
        if self._recheck is not None:
            # Only the songs its filter picks: no new ones looked for.
            entries = await asyncio.to_thread(self._entries)
            untracked: list[dict[str, Any]] = []
            self.analysis_off = False
        else:
            entries, untracked = await asyncio.to_thread(self._find, store)
            self.analysis_off = bool(
                untracked
            ) and not await asyncio.to_thread(self._can_analyse)
        todo = [] if self.analysis_off else list(untracked)
        self.analysing = {'done': 0, 'total': len(todo)}
        tally = _Tally(limit)
        # Slots may come and go while it runs: each way of working hands
        # over to the other.
        while await (
            self._run_side_by_side(store, entries, user_id, todo, tally)
            if self._width()
            else self._run_one_by_one(store, entries, user_id, todo, tally)
        ):
            pass

    async def _run_one_by_one(
        self,
        store: YoutubeUpgradeStore,
        entries: dict[str, dict[str, Any]],
        user_id: int,
        todo: list[dict[str, Any]],
        tally: _Tally,
    ) -> bool:
        """One file at a time, on no slot at all, between Downtify's own
        downloads. ``True`` once there are slots to work in, ``False``
        when the run is over."""

        while not self._stopping:
            if self._width():
                return True
            if todo:
                await self._analyse_some(store, todo)
                if self._stopping:
                    break
            if tally.full:
                break
            row = self._next(store)
            if row is None:
                if todo:
                    continue
                break
            await self._downloads_done()
            if self._stopping:
                break
            if self._width():
                continue
            # Read again: the waiting may have been long.
            row = self._next(store)
            if row is None:
                continue
            tally.tried += 1
            outcome = await self._one(store, row, entries, user_id)
            if self._ends_run(outcome):
                break
            await self._rest(self._pause)
        return False

    def _ends_run(self, outcome: Outcome) -> bool:
        """Whether *outcome* ends the run: Stop was pressed, or slskd
        can't be used (:attr:`last_stop` keeps the first reason)."""

        if outcome.status != 'stopped':
            return False
        if outcome.reason != STOP_ASKED and self.last_stop is None:
            self.last_stop = {
                'reason': outcome.reason,
                'detail': outcome.detail,
                'at': _now_iso(),
            }
            logger.info('YouTube upgrade: stopped, slskd {}', outcome.reason)
        return True

    def _width(self) -> int:
        """Files at once now: the slots maintenance has to itself, or 0
        for the usual one at a time on the shared slots."""

        try:
            return max(0, int(self._dedicated() or 0))
        except Exception:
            logger.opt(exception=True).debug(
                'YouTube upgrade: maintenance slots not readable'
            )
            return 0

    async def _run_side_by_side(
        self,
        store: YoutubeUpgradeStore,
        entries: dict[str, dict[str, Any]],
        user_id: int,
        todo: list[dict[str, Any]],
        tally: _Tally,
    ) -> bool:
        """As many files at once as :meth:`_width` says, each in one of
        the maintenance slots. The untracked files are analysed
        meanwhile, so the line grows as it runs; a worker with nothing to
        take waits for the analysis. ``True`` once no slots are left to
        work in (every file begun is finished), ``False`` when the run is
        over."""

        taken: set[str] = set()
        picking = asyncio.Lock()
        workers: dict[int, asyncio.Task[None]] = {}
        # The workers waiting for a slot (or out a pause), with no file
        # yet, and the tasks of those told to stop waiting.
        waiting: set[int] = set()
        let_go: set[asyncio.Task[None]] = set()
        # Nothing left to take (or the limit reached): no new workers.
        dry = False
        finished = False
        # Every worker is gone: the analysis ends with them.
        leaving = False

        async def analyse_all() -> None:
            while todo and not (self._stopping or finished or leaving):
                await self._analyse_some(store, todo)

        analysis = asyncio.ensure_future(analyse_all())

        async def pick() -> Optional[dict[str, Any]]:
            # One worker picks at a time, so two never take one file.
            async with picking:
                if tally.full:
                    return None
                row = await asyncio.to_thread(self._next, store, taken)
                if row is not None:
                    taken.add(str(row['file']))
                    tally.tried += 1
                return row

        def leaves(number: int) -> bool:
            return self._stopping or finished or number >= self._width()

        @contextlib.asynccontextmanager
        async def slot(number: int) -> AsyncIterator[None]:
            waiting.add(number)
            try:
                async with self._turn():
                    waiting.discard(number)
                    yield
            finally:
                waiting.discard(number)

        async def worker(number: int) -> None:
            nonlocal dry, finished
            while not leaves(number):
                waiting.add(number)
                try:
                    await self._downloads_done(dedicated=True)
                finally:
                    waiting.discard(number)
                if leaves(number):
                    return
                # Looked at once it has its slot: the wait may have been
                # long, and a file taken is always tried.
                async with slot(number):
                    if leaves(number):
                        return
                    if self._must_wait(dedicated=True)[1]:
                        continue  # wait it out without the slot
                    analysed = analysis.done()
                    row = await pick()
                    if row is not None:
                        if self._stopping or finished:
                            return  # ended while it picked: still waiting
                        try:
                            outcome = await self._one(
                                store, row, entries, user_id
                            )
                        finally:
                            taken.discard(str(row['file']))
                if row is None:
                    if tally.full or analysed:
                        dry = True
                        return
                    await self._rest(self._poll)
                    continue
                if self._ends_run(outcome):
                    finished = True
                    return
                add_workers()
                await self._rest(self._pause)

        def add_workers() -> None:
            if self._stopping or finished or dry:
                return
            for number in range(self._width()):
                if number not in workers:
                    workers[number] = asyncio.ensure_future(worker(number))

        def drop_waiting() -> None:
            """The workers no longer wanted give up their wait: for a
            slot it may be behind every normal download."""

            for number in waiting:
                task = workers[number]
                if leaves(number) and task not in let_go:
                    let_go.add(task)
                    task.cancel()

        # Stop is seen at once, not at the next look.
        stopped = asyncio.ensure_future(self._stop_asked())
        try:
            while True:
                add_workers()
                drop_waiting()
                if not workers:
                    break
                ends = set(workers.values())
                if not stopped.done():
                    ends.add(stopped)
                await asyncio.wait(
                    ends,
                    timeout=self._poll,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for number, task in list(workers.items()):
                    if task.done():
                        del workers[number]
                        if task.cancelled() and task in let_go:
                            continue
                        # One worker failing ends them all.
                        task.result()
            if not (self._stopping or finished or dry):
                # Back to one at a time, after the files being analysed.
                leaving = True
                await analysis
                return True
            return False
        finally:
            finished = True
            for task in (stopped, *workers.values()):
                task.cancel()
            await asyncio.gather(
                stopped, *workers.values(), return_exceptions=True
            )
            if not self._stopping:
                # Out of files to try (the limit): the analysis left is
                # for the next run.
                analysis.cancel()
            await asyncio.gather(analysis, return_exceptions=True)

    async def _one(
        self,
        store: YoutubeUpgradeStore,
        row: dict[str, Any],
        entries: dict[str, dict[str, Any]],
        user_id: int,
    ) -> Outcome:
        file = str(row['file'])
        entry = entries.get(file)
        settings: Optional[dict[str, Any]] = None
        if entry is None:
            outcome = Outcome('missing', 'missing', 'not in the library')
        else:
            self.working.append(file)
            self.current = file
            try:
                # Read once: the search and the stored snapshot use the
                # same rules.
                settings = self._settings()
                outcome = await self._upgrade(
                    row,
                    entry=entry,
                    settings=settings,
                    user_id=user_id,
                    resolve=self._resolve,
                    stop=lambda: self._stopping,
                )
            except Exception as exc:
                logger.opt(exception=True).warning(
                    'YouTube upgrade: {} failed', file
                )
                outcome = Outcome('failed', 'failed', str(exc))
            finally:
                if file in self.working:
                    self.working.remove(file)
                self.current = self.working[-1] if self.working else None
        if outcome.status != 'stopped':
            _record(store, file, outcome, settings)
            info = self._run_info
            if info is not None and outcome.status in {
                'upgraded',
                'failed',
                'missing',
            }:
                info[outcome.status] += 1
        if outcome.status == 'upgraded':
            logger.info('YouTube upgrade: {} upgraded', file)
            try:
                self._announce()
            except Exception:
                logger.opt(exception=True).debug(
                    'YouTube upgrade: library change not announced'
                )
        return outcome

    def copy_rules_now(self) -> str:
        """Today's rules for accepting a copy, as the store remembers
        them (:mod:`downtify.upgrade.copy_rules`)."""

        return copy_rules.dump(copy_rules.snapshot(self._settings()))

    def status(self) -> dict[str, Any]:
        return {
            'running': self.running,
            'current': self.current,
            'working': list(self.working),
            'analysing': dict(self.analysing),
            'analysis_off': self.analysis_off,
            'waiting_for_downloads': self.waiting_for_downloads,
            'downloads_paused': self.downloads_paused,
            'last_stop': self.last_stop,
            # A Recheck is going (not an ordinary run).
            'recheck': self._rechecking,
        }


_runner: Optional[Runner] = None


def runner() -> Runner:
    """The app's one runner."""

    global _runner
    if _runner is None:
        _runner = Runner()
    return _runner


def _music_policy_allows() -> bool:
    from downtify.services import state as app_state  # noqa: PLC0415

    return not (app_state.state.settings or {}).get('library_only')


def resume_after_restart() -> bool:
    """Start the run again if the app stopped in the middle of one
    (``running`` still set), for the admin who started it."""

    store = runner()._store()
    if store is None:
        return False
    state = store.get_state()
    if not state.get('running') or not state.get('user_id'):
        return False
    if not _music_policy_allows():
        return False
    logger.info('YouTube upgrade: resuming the run cut off by a restart')
    return runner().start(int(state['user_id']))


def seconds_until_hour(now: datetime, hour: int = NIGHTLY_HOUR) -> float:
    """Seconds from *now* (a local datetime) to the next *hour*:00."""

    due = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if due <= now:
        due += timedelta(days=1)
    return (due - now).total_seconds()


def start_nightly() -> bool:
    """The nightly run, when it is on: up to :data:`NIGHTLY_BATCH` files
    for the admin who turned it on. Not when slskd or the music trash is
    off, or a run is already going. It takes its turn with the other
    library jobs: it joins the end of the maintenance line, which starts
    it when the jobs before it are done."""

    from downtify.maintenance import gate  # noqa: PLC0415
    from downtify.services import state as app_state  # noqa: PLC0415
    from downtify.web.routes import low_bitrate as routes  # noqa: PLC0415

    # Registers the kind the line starts it as.
    from downtify.web.routes import (  # noqa: F401, PLC0415
        youtube_upgrade as _youtube_routes,
    )

    run = runner()
    store = run._store()
    if store is None or run.running:
        return False
    state = store.get_state()
    if not state.get('nightly') or not state.get('user_id'):
        return False
    if not _music_policy_allows():
        return False
    if not routes._slskd_ready() or app_state.state.library_trash is None:
        logger.info('YouTube upgrade: nightly run skipped, slskd or trash off')
        return False
    started = gate.queue_scheduled_or_start(
        'youtube_upgrade',
        {
            'user_id': int(state['user_id']),
            'limit': NIGHTLY_BATCH,
            'nightly': True,
        },
    )
    # None: it waits its turn on the line.
    return True if started is None else bool(started)


async def youtube_upgrade_nightly_loop(
    *,
    now: Optional[Callable[[], datetime]] = None,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    hour: int = NIGHTLY_HOUR,
) -> None:
    """Wake at *hour* local time every day and start the nightly run
    (:func:`start_nightly`), once a day. *now* and *sleep* are the clock
    (tests)."""

    clock = now or datetime.now
    last_day = None
    while True:
        await sleep(max(1.0, seconds_until_hour(clock(), hour)))
        today = clock().date()
        if today == last_day:
            # Woke a moment early last time: today's run was started.
            continue
        last_day = today
        try:
            start_nightly()
        except Exception:
            logger.exception('YouTube upgrade: the nightly run did not start')
