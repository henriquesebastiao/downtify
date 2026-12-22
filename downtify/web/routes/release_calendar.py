"""The Monitor page's Calendar tab: what the watched artists released and
have announced, by date.

``GET /api/monitor/calendar`` reads the catalogues the artist watches'
checks kept (:mod:`downtify.monitor.artist_catalogue`); nothing is fetched.
Only releases with a date can be on a calendar: MusicBrainz and Deezer give
them, YouTube Music alone doesn't. An announced release of which only the
month or the year is known is listed too, with that much of its date.

Like the Wanted list, an admin sees every enabled artist watch and a user
only their own. An artist two accounts watch is listed once, from the
asker's own watch when there is one.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from downtify.monitor import artist_catalogue
from downtify.monitor.core import MonitoredPlaylist, PlaylistMonitorDB
from downtify.services import batches as batch_jobs
from downtify.services import watches as watch_service
from downtify.services.state import state
from downtify.web import deps
from downtify.web.routes import monitor as monitor_routes
from downtify.web.routes.wanted import scoped_artist_watches

router = APIRouter(
    prefix='/api/monitor/calendar',
    dependencies=[Depends(deps.library_only_guard)],
)


def _first_day(today: date) -> date:
    """The start of last month: what the page opens with, plus everything
    still to come."""

    return (today.replace(day=1) - timedelta(days=1)).replace(day=1)


def calendar_view(
    db: PlaylistMonitorDB,
    watches: list[MonitoredPlaylist],
    start: date,
    end: Optional[date] = None,
    *,
    user_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """The dated releases of *watches* from *start* to *end* (no *end*:
    all that is announced), soonest first: rows of ``catalogue_view`` plus
    ``watch`` (``{id, name}``). *user_id*'s own watches go before another
    account's of the same artist."""

    dated = db.catalogue.watches_dated_since(start)
    due = [watch for watch in watches if watch.id in dated]
    if not due:
        return []
    songs = batch_jobs.library_songs()
    due.sort(key=lambda watch: watch.user_id != user_id)
    found: dict[tuple[str, ...], dict[str, Any]] = {}
    for watch in due:
        view = monitor_routes.artist_releases(db, watch, songs=songs)
        for release in artist_catalogue.released_between(
            view['releases'], start, end
        ):
            key = (
                watch.name.casefold(),
                artist_catalogue.release_key(release['name']),
                release['release_type'],
            )
            found.setdefault(
                key,
                {**release, 'watch': {'id': watch.id, 'name': watch.name}},
            )
    return sorted(
        found.values(),
        key=lambda r: (
            r['release_date'],
            r['watch']['name'].casefold(),
            r['name'].casefold(),
        ),
    )


@router.get('')
async def release_calendar(
    request: Request,
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
) -> dict[str, Any]:
    """``{today, start, end, artists, musicbrainz, releases}``: the
    releases dated from *start* (the start of last month by default) to
    *end* (none: everything announced). ``artists`` is how many artist
    watches were looked at, ``musicbrainz`` whether their checks ask
    MusicBrainz, where most dates come from."""

    db = watch_service.require_monitor_db()
    today = date.today()
    start = start or _first_day(today)
    if end is not None and end < start:
        raise HTTPException(status_code=400, detail='end is before start')
    watches = await asyncio.to_thread(scoped_artist_watches, db, request)
    releases = await asyncio.to_thread(
        calendar_view,
        db,
        watches,
        start,
        end,
        user_id=deps.request_user_id(request),
    )
    return {
        'today': today.isoformat(),
        'start': start.isoformat(),
        'end': end.isoformat() if end else None,
        'artists': len(watches),
        'musicbrainz': bool(state.settings.get('artist_watch_musicbrainz')),
        'releases': releases,
    }
