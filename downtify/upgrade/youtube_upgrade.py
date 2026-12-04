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
2. a candidate that only just passes the match score goes to ``review``
   without being downloaded;
3. the download's own audio is analysed: a transcode (a "320" made from
   low-quality audio) is thrown away (``copy_is_transcode``); when the
   analysis can't tell, the copy is kept for ``review``;
4. otherwise the copy is placed and published → ``upgraded``.

"Better" is judged against what the file is really worth (``real_kbps``,
128 for YouTube), not its label. slskd being off or unreachable is
``stopped``: the caller stops and the file stays ``waiting``.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Awaitable, Callable, NamedTuple, Optional

from loguru import logger

from downtify.downloads.file_providers import guess_provider
from downtify.library.catalog import entry_content_key
from downtify.sources import slskd
from downtify.upgrade import low_bitrate, true_quality
from downtify.upgrade.low_bitrate import (
    LOSSLESS_CODECS,
    LOSSLESS_EXTENSIONS,
    UpgradeError,
)
from downtify.upgrade.youtube_store import YoutubeUpgradeStore

#: Providers whose files are YouTube audio.
YOUTUBE_SOURCES = ('youtube-music', 'youtube')
#: What such a file really is worth (kbps).
YOUTUBE_REAL_KBPS = 128
#: A candidate scoring under slskd's match minimum plus this goes to
#: review instead of being downloaded on its own. With slskd's default
#: minimum (5) that is 8: clean, correct matches score about 9-13.
AUTO_SCORE_MARGIN = 3

#: slskd's error codes that stop the run (the file stays waiting).
_STOP_CODES = {
    'slskd_unreachable': 'unreachable',
    'slskd_off': 'not_configured',
}
#: slskd's error codes renamed for the store.
_FAIL_CODES = {
    'enqueue_failed': 'transfer_failed',
    'transfer_failed': 'transfer_failed',
}

Publish = Callable[[str, Path, Path, int], Awaitable[dict[str, Any]]]
Resolve = Callable[[str], Optional[Path]]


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
    ``failed``, ``review``, ``missing``) or ``stopped`` (slskd can't be
    used: never stored, the file stays ``waiting``)."""

    status: str
    reason: str = ''
    detail: str = ''
    new_file: str = ''
    review: Optional[dict[str, Any]] = None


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


def _json_safe(row: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(row, default=str))


def _score(row: dict[str, Any]) -> int:
    try:
        return int(row.get('match_score') or 0)
    except (TypeError, ValueError):
        return 0


def _choose(
    picked: list[dict[str, Any]], min_score: int
) -> tuple[dict[str, Any], bool]:
    """The candidate to take, and whether its match is sure enough to
    download it on its own: the best (in the report's order) that scores
    at least *min_score* + :data:`AUTO_SCORE_MARGIN`, else the best."""

    sure = min_score + AUTO_SCORE_MARGIN
    for row in picked:
        if _score(row) >= sure:
            return row, True
    return picked[0], False


async def _discard(downloaded: Path, settings: dict[str, Any]) -> None:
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
    review: dict[str, Any],
    accepted: bool,
) -> Outcome:
    """Analyse the downloaded copy, then place and publish it. With
    *accepted* (a person said yes) an ``unsure`` analysis is placed too;
    a transcode never is. Any unexpected error ends ``failed`` with
    slskd's copy thrown away (nobody else knows where it is)."""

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
            review=review,
            accepted=accepted,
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
    review: dict[str, Any],
    accepted: bool,
) -> Outcome:
    verdict = await asyncio.to_thread(analyse, downloaded)
    if verdict.kind == 'low':
        await _discard(downloaded, settings)
        return Outcome('failed', 'copy_is_transcode', verdict.detail)
    if verdict.kind != 'full' and not accepted:
        return Outcome(
            'review',
            'unsure',
            verdict.detail,
            review={
                **review,
                'downloaded_path': str(downloaded),
                'verdict': verdict.detail,
            },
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
) -> Outcome:
    """Try to replace one YouTube file (*row*: ``{file, real_kbps, ...}``;
    *entry*: its library row, whose tags are searched for) with a real
    slskd copy. Writes nothing to the store: the caller records the
    outcome (except ``stopped``). *publish* defaults to the low-bitrate
    report's :func:`publish_replacement`; *resolve* maps the library file
    to its path."""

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
        picked = await asyncio.to_thread(
            low_bitrate.search_candidates,
            song,
            settings,
            real_kbps,
            include_lossless=False,
            client=client,
            why=why,
        )
    except UpgradeError as exc:
        return _from_error(exc)
    if not picked:
        return Outcome(
            'failed', why.get('reason') or 'no_results', why.get('detail', '')
        )
    min_score = slskd._match_min_score(settings)
    candidate, sure = _choose(picked, min_score)
    review = {
        'candidate': _json_safe(candidate),
        'song': song,
        'real_kbps': real_kbps,
    }
    if not sure:
        return Outcome(
            'review',
            'weak_match',
            f'match {_score(candidate)}, '
            f'needs {min_score + AUTO_SCORE_MARGIN} to go ahead alone',
            review=review,
        )
    try:
        downloaded = await asyncio.to_thread(
            low_bitrate.fetch_candidate,
            song,
            settings,
            candidate,
            client=client,
        )
    except UpgradeError as exc:
        return _from_error(exc)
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
        review=review,
        accepted=False,
    )


def _in_review(file: str, store: YoutubeUpgradeStore) -> dict[str, Any]:
    row = store.get(file)
    if row is None or row['status'] != 'review' or not row.get('review'):
        raise UpgradeError('not_in_review')
    return row


async def accept_review(
    file: str,
    store: YoutubeUpgradeStore,
    user_id: int,
    *,
    settings: Optional[dict[str, Any]] = None,
    publish: Optional[Publish] = None,
    analyse: Callable[..., true_quality.Verdict] = true_quality.analyse,
    client: Any = None,
    resolve: Optional[Resolve] = None,
) -> Outcome:
    """A person accepted *file*'s review: download the candidate if that
    wasn't done yet (a weak match), then place and publish it, even when
    the analysis can't tell (a transcode is still refused). The outcome is
    stored, except ``stopped`` (the file stays in review). Raises
    :class:`UpgradeError` ``not_in_review``."""

    row = _in_review(file, store)
    review = dict(row['review'])
    settings = settings if settings is not None else _default_settings()
    real_kbps = int(
        row.get('real_kbps') or review.get('real_kbps') or YOUTUBE_REAL_KBPS
    )
    kept = str(review.get('downloaded_path') or '')
    old = await asyncio.to_thread(resolve or _default_resolve, file)
    outcome: Optional[Outcome] = None
    if old is None:
        if kept:
            await _discard(Path(kept), settings)
        outcome = Outcome('missing', 'missing')
    elif kept:
        downloaded = Path(kept)
        if not downloaded.is_file():
            outcome = Outcome('failed', 'transfer_failed', 'kept copy gone')
    else:
        client = client or slskd.SlskdClient(settings)
        stopped = await asyncio.to_thread(_slskd_stopped, settings, client)
        if stopped is not None:
            return stopped
        try:
            downloaded = await asyncio.to_thread(
                low_bitrate.fetch_candidate,
                dict(review.get('song') or {}),
                settings,
                dict(review.get('candidate') or {}),
                client=client,
            )
        except UpgradeError as exc:
            outcome = _from_error(exc)
    if outcome is None:
        outcome = await _judge_and_place(
            file,
            old,
            downloaded,
            real_kbps=real_kbps,
            settings=settings,
            user_id=user_id,
            publish=publish,
            analyse=analyse,
            review=review,
            accepted=True,
        )
    if outcome.status != 'stopped':
        store.finish(
            file,
            outcome.status,
            outcome.reason,
            outcome.detail,
            outcome.new_file,
            outcome.review,
        )
    return outcome


def reject_review(
    file: str,
    store: YoutubeUpgradeStore,
    *,
    settings: Optional[dict[str, Any]] = None,
) -> None:
    """A person turned *file*'s candidate down: a kept download is thrown
    away and the file is ``failed`` / ``rejected`` (a settings change
    doesn't bring it back). Raises :class:`UpgradeError`
    ``not_in_review``."""

    row = _in_review(file, store)
    kept = str((row.get('review') or {}).get('downloaded_path') or '')
    if kept:
        low_bitrate.discard_transfer(
            Path(kept),
            settings if settings is not None else _default_settings(),
        )
    store.finish(file, 'failed', 'rejected')
