"""Swap saved artist photos and banners for sharper copies, in the background.

Photos saved before :mod:`downtify.discovery.artist_art_sources` existed
came from Spotify (640 px at most) or YouTube Music at the cover size, and
a missing Spotify banner used to fall back to a square YouTube Music
photo. Shown full width in a player app, they look blurry. This pass goes
through the saved pictures once a day, slowly, and replaces each one that
is small, blank (one colour) or the wrong shape with a clearly sharper picture from the
services the artist is linked to.

What it leaves alone:

* a picture the user uploaded or picked in the artist's edit window;
* the kinds whose "Automatically get artist photos/banners" setting is
  off;
* a picture already sharp enough (:data:`SHARP_ENOUGH`);
* a picture it looked at in the last :data:`RECHECK_AFTER` days, unless
  the file changed since (the look is noted in the artist's profile as
  ``art_checked``);
* everything, in library-only mode (it would go to the internet).

A replaced picture keeps its file name, so Navidrome and every other app
reading ``.metadata`` pick it up on their own.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

from loguru import logger

from downtify.discovery import artist_art_sources, artist_profile
from downtify.tagging.image_size import image_dimensions

#: Pictures at least this sharp are not looked at again (photo: shorter
#: side; banner: width - see artist_art_sources.score).
SHARP_ENOUGH = {
    artist_profile.KIND_PHOTO: 1500,
    artist_profile.KIND_BANNER: 2400,
}
#: How long a look counts before the artist is looked at again.
RECHECK_AFTER = timedelta(days=30)
#: Rest between two artists, so the services aren't hit in a burst.
PAUSE_SECONDS = 2.0
#: First pass this long after start-up, then one a day.
FIRST_RUN_DELAY = 10 * 60
RUN_EVERY = 24 * 60 * 60

KEPT = 'kept'
REPLACED = 'replaced'
SKIPPED = 'skipped'


def _saved_pictures(download_dir: Path, kind: str) -> Iterator[Path]:
    folder = artist_profile.image_path_for(download_dir, 'x', kind).parent
    suffix = artist_profile._SUFFIXES[kind]
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return
    for path in entries:
        name = path.name
        if not name.endswith(suffix) or not path.is_file():
            continue
        # A photo's '.jpg' would also match a banner's '.banner.jpg'.
        if kind == artist_profile.KIND_PHOTO and name.endswith(
            artist_profile._SUFFIXES[artist_profile.KIND_BANNER]
        ):
            continue
        yield path


def _artist_name(download_dir: Path, path: Path, kind: str) -> str:
    """The artist a saved picture belongs to, from the profile next to it
    (``''`` without one: the file name alone is the sanitized name)."""

    stem = path.name[: -len(artist_profile._SUFFIXES[kind])]
    profile_path = artist_profile._profile_path_for(download_dir, stem)
    if not profile_path.is_file():
        return ''
    profile = artist_profile.load_profile(download_dir, stem)
    name = str(profile.get('name') or '').strip()
    # The profile must be this file's: same sanitized name.
    if not name or (
        artist_profile.image_path_for(download_dir, name, kind) != path
    ):
        return ''
    return name


def _checked_recently(profile: dict[str, Any], kind: str, mtime: int) -> bool:
    entry = (profile.get('art_checked') or {}).get(kind) or {}
    if not isinstance(entry, dict) or entry.get('mtime') != mtime:
        return False
    try:
        at = datetime.fromisoformat(str(entry.get('at') or ''))
    except ValueError:
        return False
    return datetime.now(timezone.utc) - at < RECHECK_AFTER


def _note_checked(download_dir: Path, name: str, kind: str) -> None:
    path = artist_profile.image_path_for(download_dir, name, kind)
    try:
        mtime = int(path.stat().st_mtime)
    except OSError:
        return
    profile = artist_profile.load_profile(download_dir, name)
    checked = dict(profile.get('art_checked') or {})
    checked[kind] = {
        'at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'mtime': mtime,
    }
    profile['art_checked'] = checked
    artist_profile._save_profile(download_dir, name, profile)


def sharpen_one(download_dir: Path, name: str, kind: str) -> str:
    """Look for a sharper *kind* for *name* and save it when found.

    Returns :data:`REPLACED`, :data:`KEPT` (looked, nothing clearly
    sharper) or :data:`SKIPPED` (not looked: uploaded or picked by hand,
    already sharp, looked at recently, or no picture saved).
    """

    path = artist_profile.image_path_for(download_dir, name, kind)
    with artist_profile._seed_lock_for(download_dir, name):
        try:
            mtime = int(path.stat().st_mtime)
            data = path.read_bytes()
        except OSError:
            return SKIPPED
        current = image_dimensions(data)
        profile = artist_profile.load_profile(download_dir, name)
        field = (
            'current_cover'
            if kind == artist_profile.KIND_PHOTO
            else 'current_cover_banner'
        )
        if profile.get(field) == 'upload':
            return SKIPPED
        if (profile.get('art_picked') or {}).get(kind):
            return SKIPPED
        if _checked_recently(profile, kind, mtime):
            return SKIPPED
        # A blank picture (one colour) counts as no picture at all.
        right_shape = (
            current is not None
            and artist_art_sources.fits(kind, current)
            and not artist_art_sources.looks_blank(data, current)
        )
        beat = (
            artist_art_sources.score(kind, current)
            if current is not None and right_shape
            else 0
        )
        if right_shape and beat >= SHARP_ENOUGH[kind]:
            _note_checked(download_dir, name, kind)
            return SKIPPED
        ids = dict(profile.get('platforms_id') or {})

    # The services are asked without holding the lock (seconds of work).
    picture = artist_art_sources.best_picture(kind, ids, beat=beat)

    with artist_profile._seed_lock_for(download_dir, name):
        try:
            if int(path.stat().st_mtime) != mtime:
                return SKIPPED  # changed meanwhile (the picker, an upload)
        except OSError:
            return SKIPPED  # deleted meanwhile
        if picture is None:
            _note_checked(download_dir, name, kind)
            return KEPT
        try:
            artist_profile.save_image(
                download_dir,
                name,
                kind,
                picture.data,
                source=picture.source,
                origin=artist_profile._origin_path(picture.url),
            )
        except ValueError:
            return KEPT
        _note_checked(download_dir, name, kind)
    logger.info(
        'Sharper artist {} for {!r} from {} ({}x{}, was {})',
        kind,
        name,
        picture.source,
        picture.width,
        picture.height,
        f'{current[0]}x{current[1]}' if current else 'unreadable',
    )
    return REPLACED


def sharpen_all(
    download_dir: Path,
    kinds: tuple[str, ...],
    should_stop: Callable[[], bool] = lambda: False,
    pause: float = PAUSE_SECONDS,
    on_progress: Optional[Callable[[int, int, dict[str, int]], None]] = None,
    still_wanted: Callable[[str], bool] = lambda kind: True,
) -> dict[str, int]:
    """One pass over every saved picture of *kinds*; returns counts of
    :data:`REPLACED`/:data:`KEPT`/:data:`SKIPPED`.

    *on_progress* is told ``(done, total, counts)`` once the pictures are
    listed and after each one. A kind *still_wanted* no longer wants (its
    "Automatically get" setting was switched off meanwhile) is left
    alone from then on: its pictures count as done, not looked at.
    """

    counts = {REPLACED: 0, KEPT: 0, SKIPPED: 0}
    todo = [
        (kind, path)
        for kind in kinds
        for path in list(_saved_pictures(download_dir, kind))
    ]
    total = len(todo)
    done = 0

    def tell() -> None:
        if on_progress is not None:
            on_progress(done, total, dict(counts))

    tell()
    for kind, path in todo:
        if should_stop():
            return counts
        done += 1
        if not still_wanted(kind):
            tell()
            continue
        name = _artist_name(download_dir, path, kind)
        if not name:
            counts[SKIPPED] += 1
            tell()
            continue
        try:
            outcome = sharpen_one(download_dir, name, kind)
        except Exception:
            logger.opt(exception=True).debug(
                'Sharper artist {} for {!r} failed', kind, name
            )
            outcome = KEPT
        counts[outcome] += 1
        tell()
        if outcome != SKIPPED and pause:
            time.sleep(pause)
    return counts


#: The latest pass, for the Maintenance page: ``{id, active, done,
#: total, replaced, kept, skipped, stopped, error}``.
_run: Optional[dict[str, Any]] = None
#: Set by :func:`stop`: the running pass ends after the picture it is on.
_stop = False


def run_report() -> Optional[dict[str, Any]]:
    """The latest pass (a copy); ``None`` before the first."""

    return dict(_run) if _run is not None else None


def running() -> bool:
    return bool(_run is not None and _run.get('active'))


def stop() -> bool:
    """Ask the running pass to end after the picture it is on. Whether
    one was running."""

    global _stop
    if not running():
        return False
    _stop = True
    return True


def start_pass(
    download_dir: Path,
    kinds: tuple[str, ...],
    spawn: Callable[..., Any],
    still_wanted: Callable[[str], bool] = lambda kind: True,
    step_aside: Callable[[], bool] = lambda: False,
) -> dict[str, Any]:
    """Start one pass in the background (*spawn* makes the task on the
    event loop); it is :func:`running` from now until it ends.

    *still_wanted* is asked before each picture whether its kind may
    still be saved (see :func:`sharpen_all`). *step_aside* is asked too:
    when it says so, the pass ends there so a job waiting behind it gets
    its turn (artists looked at are noted, so the next pass goes on from
    about where this one stopped)."""

    global _run, _stop
    _stop = False
    run: dict[str, Any] = {
        'id': uuid.uuid4().hex[:12],
        'active': True,
        'done': 0,
        'total': 0,
        REPLACED: 0,
        KEPT: 0,
        SKIPPED: 0,
        'stopped': '',
        'error': '',
    }
    _run = run
    spawn(
        _pass(run, Path(download_dir), kinds, still_wanted, step_aside),
        name='artist-art-sharpen-pass',
    )
    return {'started': True}


async def _pass(
    run: dict[str, Any],
    download_dir: Path,
    kinds: tuple[str, ...],
    still_wanted: Callable[[str], bool] = lambda kind: True,
    step_aside: Callable[[], bool] = lambda: False,
) -> None:
    def should_stop() -> bool:
        if _stop:
            run['stopped'] = 'asked'
        elif not any(still_wanted(kind) for kind in kinds):
            run['stopped'] = 'settings_off'
        elif step_aside():
            run['stopped'] = 'step_aside'
        return bool(run['stopped'])

    def on_progress(done: int, total: int, counts: dict[str, int]) -> None:
        run.update(counts)
        run['done'] = done
        run['total'] = total

    try:
        counts = await asyncio.to_thread(
            sharpen_all,
            download_dir,
            kinds,
            should_stop=should_stop,
            on_progress=on_progress,
            still_wanted=still_wanted,
        )
        run.update(counts)
        if counts[REPLACED] or counts[KEPT]:
            logger.info(
                'Artist pictures: {} made sharper, {} already the '
                'sharpest found{}',
                counts[REPLACED],
                counts[KEPT],
                f' (stopped: {run["stopped"]})' if run['stopped'] else '',
            )
    except Exception as exc:
        logger.opt(exception=True).warning(
            'Artist pictures: the sharpness check failed'
        )
        run['error'] = str(exc)[:200] or type(exc).__name__
    finally:
        run['active'] = False


async def sharpen_loop(
    get_download_dir: Callable[[], Optional[Path]],
    settings: dict[str, Any],
    kinds_for: Callable[[dict[str, Any]], tuple[str, ...]],
) -> None:
    """Ask for a pass :data:`FIRST_RUN_DELAY` after start-up and then
    every :data:`RUN_EVERY`, for the kinds the settings allow. The pass
    takes its turn with the other library jobs: it joins the end of the
    maintenance line, which starts it."""

    # The line's gate imports much of the app: imported when first due.
    from downtify.maintenance import gate  # noqa: PLC0415

    await asyncio.sleep(FIRST_RUN_DELAY)
    while True:
        kinds = kinds_for(settings)
        download_dir = get_download_dir()
        if kinds and download_dir and not settings.get('library_only'):
            try:
                gate.queue_scheduled_or_start(
                    'artist_art_sharpen', {'daily': True}
                )
            except Exception:
                logger.opt(exception=True).warning(
                    'Artist pictures: the sharpness check did not start'
                )
        await asyncio.sleep(RUN_EVERY)
