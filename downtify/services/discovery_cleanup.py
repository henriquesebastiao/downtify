"""Clean up songs that left a watched playlist.

For every playlist watch (a ListenBrainz discovery one or any other)
whose owner chose to (see
:mod:`downtify.monitor.discovery_rotation` for the three choices), the
songs that have been out of its playlist for the chosen number of weeks
are looked at once: kept for good, or moved to the music trash (where
they can be restored for 30 days), or left for the next run when
Navidrome can't say whether they were played.

The facts for each song:

* whether the watch downloaded it itself (``watch_events``);
* whether anyone liked it in Downtify;
* whether another playlist, watch or account holds the file;
* its plays in Downtify (the owner's play history) and, with Navidrome
  set up, its plays, star and rating there - for the Navidrome account
  in Settings, which is where Symfonium and other Navidrome apps send
  their plays.

A song only counts as gone while its playlist can be read: a paused
watch, one whose last read failed or got only part of the playlist, or
one not checked for :data:`STALE_DAYS` is left alone (:func:`_up_to_date`).
:func:`preview` says what would happen to the songs that left, without
touching anything.

Nothing is removed without the music trash: with it off, songs stay
and the settings card says why. Runs hourly (:func:`run_loop`) and
after a choice changes; at most :data:`MAX_PER_WATCH` songs a watch a
run.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Optional

from loguru import logger

from downtify.integrations import navidrome
from downtify.library.catalog import list_entries_for_stored_paths
from downtify.library.delete import files_used_outside_playlist
from downtify.monitor import discovery_rotation as rotation
from downtify.monitor import watch_reads
from downtify.monitor.core import (
    KIND_PLAYLIST,
    MonitoredPlaylist,
    is_discovery_watch,
    read_whole,
)
from downtify.player.play_history import play_row
from downtify.services import state as app_state
from downtify.services.ownership import stored_content_key

#: Songs looked at per watch per run.
MAX_PER_WATCH = 50
#: A watch last checked longer ago says nothing about its playlist now.
STALE_DAYS = 14
#: How often the cleanup runs, and how long after start the first time.
RUN_SECONDS = 3600
FIRST_RUN_SECONDS = 600

#: ``trash(files, user_id)``: move *files* to the music trash for
#: *user_id*; the files it moved. Set by the web layer
#: (:func:`downtify.web.routes.listenbrainz.trash_files`).
Trasher = Callable[[list[str], int], Awaitable[list[str]]]

_last_run: dict[str, Any] = {'at': '', 'trashed': 0, 'kept': 0, 'error': ''}


def last_run() -> dict[str, Any]:
    return dict(_last_run)


def trash_ready() -> bool:
    return app_state.state.library_trash is not None


def is_admin(user_id: int) -> bool:
    """Only admins remove songs while the music trash is on, and its
    worker checks so: a discovery watch cleans up only for an admin."""

    auth = app_state.state.auth
    user = auth.users.get(user_id) if auth is not None and user_id else None
    return user is not None and user.get('role') == 'admin'


def _up_to_date(watch: MonitoredPlaylist) -> bool:
    """Whether what the watch knows of its playlist is still true."""

    if is_discovery_watch(watch):
        # Follows a new playlist each week: its old songs stay gone.
        return True
    if not watch.enabled or not watch.last_checked:
        return False
    if watch_reads.reads.failures(watch.id) or not read_whole(watch):
        return False
    try:
        checked = datetime.fromisoformat(watch.last_checked)
    except ValueError:
        return False
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - checked < timedelta(days=STALE_DAYS)


def _organized() -> bool:
    downloader = app_state.state.downloader
    return bool(
        downloader is not None
        and (downloader.organize_by_artist or downloader.organize_by_album)
    )


def _held_elsewhere(watch: MonitoredPlaylist) -> set[str]:
    state = app_state.state
    try:
        return files_used_outside_playlist(
            watch.name,
            app_state.library_context(),
            state,
            organized=_organized(),
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Discovery cleanup: could not read the other playlists'
        )
        raise


def _other_owner(file: str, owner: int) -> bool:
    owners_store = app_state.state.track_owners
    if owners_store is None:
        return False
    key = stored_content_key(file)
    if not key:
        return False
    return any(user != owner for user in owners_store.owners(key))


def _navidrome_facts(
    client: Optional[navidrome.NavidromeClient], entry: dict[str, Any]
) -> Optional[dict[str, Any]]:
    if client is None:
        return None
    ctx = app_state.library_context()
    song = {
        'filename': entry.get('file') or '',
        'name': entry.get('title') or '',
        'artists': [entry.get('artist') or ''],
        'album_name': entry.get('album') or '',
        'duration': entry.get('duration') or 0,
    }
    try:
        song_id, _cached = navidrome.resolve_navidrome_song_id(
            client,
            song,
            app_state.state.navidrome_index,
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
        )
        if not song_id:
            return rotation.UNKNOWN
        return navidrome.song_listening(client, song_id)
    except Exception:
        logger.opt(exception=True).debug(
            'Discovery cleanup: Navidrome could not say about {}',
            entry.get('file'),
        )
        return rotation.UNKNOWN


class _Context:
    """What one watch's songs are checked against, read once a run."""

    def __init__(self, watch: MonitoredPlaylist) -> None:
        self.watch = watch
        self.elsewhere = _held_elsewhere(watch)
        likes = app_state.state.likes
        self.liked = set(likes.paths()) if likes is not None else set()
        history = app_state.state.play_history
        self.plays = (
            history.song_plays(watch.user_id)
            if history is not None and watch.user_id
            else {}
        )

    def facts(
        self,
        row: dict[str, Any],
        entry: dict[str, Any],
        client: Optional[navidrome.NavidromeClient],
    ) -> rotation.SongFacts:
        file = row['filename']
        track_key = play_row(
            artist=entry.get('artist'), title=entry.get('title')
        )['track_key']
        facts = rotation.SongFacts(
            downloaded_here=app_state.state.monitor_db.discovery.downloaded_here(
                self.watch.id, row['track_id']
            ),
            liked=file in self.liked,
            held_elsewhere=file in self.elsewhere
            or _other_owner(file, self.watch.user_id),
            downtify_plays=self.plays.get(track_key, (0, ''))[0]
            if track_key
            else 0,
        )
        if facts.downloaded_here and not (facts.liked or facts.held_elsewhere):
            # Only asked when it can still matter.
            facts.navidrome = _navidrome_facts(client, entry)
        return facts


def plan_watch(
    watch: MonitoredPlaylist,
    *,
    navidrome_client: Optional[navidrome.NavidromeClient] = None,
) -> dict[str, list[tuple[str, str, str]]]:
    """What to do with the watch's due songs: ``{trash, keep, wait}``,
    each a list of ``(track_id, file, reason)``."""

    options = app_state.state.monitor_db.discovery.options(watch.id)
    if options['mode'] == rotation.MODE_KEEP or not _up_to_date(watch):
        return {rotation.TRASH: [], rotation.KEEP: [], rotation.WAIT: []}
    return _plan(watch, options['mode'], options['weeks'], navidrome_client)


def _plan(
    watch: MonitoredPlaylist,
    mode: str,
    weeks: int,
    navidrome_client: Optional[navidrome.NavidromeClient],
) -> dict[str, list[tuple[str, str, str]]]:

    db = app_state.state.monitor_db
    plan: dict[str, list[tuple[str, str, str]]] = {
        rotation.TRASH: [],
        rotation.KEEP: [],
        rotation.WAIT: [],
    }
    due = db.discovery.due(watch.id, weeks)[:MAX_PER_WATCH]
    if not due:
        return plan
    entries = {
        row['file']: row
        for row in list_entries_for_stored_paths(
            app_state.library_context(), [row['filename'] for row in due]
        )
    }
    context = _Context(watch)
    for row in due:
        entry = entries.get(row['filename'])
        if entry is None:
            # Gone already (deleted by hand, or moved): nothing to do.
            plan[rotation.KEEP].append((
                row['track_id'],
                row['filename'],
                'gone',
            ))
            continue
        verdict, reason = rotation.decide(
            mode, context.facts(row, entry, navidrome_client)
        )
        plan[verdict].append((row['track_id'], row['filename'], reason))
    return plan


def preview(
    watch: MonitoredPlaylist,
    mode: str,
    *,
    navidrome_client: Optional[navidrome.NavidromeClient] = None,
) -> dict[str, Any]:
    """What *mode* would do to the first :data:`MAX_PER_WATCH` songs that
    left the playlist, however short ago; nothing is touched or saved.
    ``{songs: [{track_id, file, title, artist, left_at, verdict,
    reason}], more}``."""

    db = app_state.state.monitor_db
    left = db.discovery.due(watch.id, 0)
    plan = _plan(watch, mode, 0, navidrome_client)
    verdicts = {
        track: (verdict, reason)
        for verdict, rows in plan.items()
        for track, _file, reason in rows
    }
    entries = {
        row['file']: row
        for row in list_entries_for_stored_paths(
            app_state.library_context(),
            [row['filename'] for row in left[:MAX_PER_WATCH]],
        )
    }
    songs = []
    for row in left[:MAX_PER_WATCH]:
        entry = entries.get(row['filename'])
        if entry is None or row['track_id'] not in verdicts:
            continue  # gone from the library already
        verdict, reason = verdicts[row['track_id']]
        songs.append({
            'track_id': row['track_id'],
            'file': row['filename'],
            'title': entry.get('title') or row['filename'],
            'artist': entry.get('artist') or '',
            'left_at': row['left_at'],
            'verdict': verdict,
            'reason': reason,
        })
    return {'songs': songs, 'more': max(0, len(left) - MAX_PER_WATCH)}


async def run_watch(
    watch: MonitoredPlaylist, trash: Trasher
) -> dict[str, int]:
    """Look at one watch's due songs; ``{trashed, kept, waiting}``."""

    db = app_state.state.monitor_db
    client = navidrome.listening_client(app_state.state.settings or {})
    plan = await asyncio.to_thread(plan_watch, watch, navidrome_client=client)
    for reason in {r for _t, _f, r in plan[rotation.KEEP]}:
        await asyncio.to_thread(
            db.discovery.mark,
            watch.id,
            [t for t, _f, r in plan[rotation.KEEP] if r == reason],
            rotation.STATE_KEPT,
            reason,
        )
    trashed: list[str] = []
    wanted = plan[rotation.TRASH]
    if wanted and trash_ready() and is_admin(watch.user_id):
        moved = set(await trash([f for _t, f, _r in wanted], watch.user_id))
        trashed = [t for t, f, _r in wanted if f in moved]
        await asyncio.to_thread(
            db.discovery.mark,
            watch.id,
            trashed,
            rotation.STATE_TRASHED,
            'not_kept',
        )
    if trashed:
        logger.info(
            'Discovery cleanup: {} song(s) of "{}" went to the music trash',
            len(trashed),
            watch.name,
        )
    return {
        'trashed': len(trashed),
        'kept': len(plan[rotation.KEEP]),
        'waiting': len(plan[rotation.WAIT]) + len(wanted) - len(trashed),
    }


async def run_once(trash: Trasher) -> dict[str, int]:
    """One pass over every playlist watch."""

    db = app_state.state.monitor_db
    totals = {'trashed': 0, 'kept': 0, 'waiting': 0}
    if db is None:
        return totals
    _last_run['error'] = ''
    watches = await asyncio.to_thread(db.list_playlists)
    for watch in watches:
        if watch.kind != KIND_PLAYLIST:
            continue
        try:
            done = await run_watch(watch, trash)
        except Exception as exc:
            logger.opt(exception=True).warning(
                'Discovery cleanup failed for "{}"', watch.name
            )
            _last_run['error'] = str(exc)[:200]
            continue
        for key, value in done.items():
            totals[key] += value
    _last_run.update(
        at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
        trashed=totals['trashed'],
        kept=totals['kept'],
    )
    return totals


async def run_loop(trash: Trasher) -> None:
    """Run :func:`run_once` every :data:`RUN_SECONDS`."""

    await asyncio.sleep(FIRST_RUN_SECONDS)
    while True:
        try:
            await run_once(trash)
        except Exception:
            logger.opt(exception=True).warning('Discovery cleanup failed')
        await asyncio.sleep(RUN_SECONDS)
