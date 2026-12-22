"""HTTP routes for the Stats page (issue #768).

* ``GET /api/stats`` - ``?days=`` 7, 30, 90, 365 or ``0`` (all time;
  default 30) and ``?tz=`` (the viewer's UTC offset in minutes, ``60``
  for UTC+1; default 0): the signed-in account's listening and download
  stats, see :func:`downtify.player.account_stats.stats_report`.
* ``GET /api/stats/year`` - ``?year=`` (2000 to next year; default the
  viewer's current one) and ``?tz=`` as above: **Your year in music**,
  the account's plays in that calendar year - totals, top 5 artists,
  songs and albums with a library file for their cover, genres, plays
  per month, the busiest day, the first song, the artists first played
  that year, the longest streak, and for the story plays per hour and
  weekday, the days with music and the song most on repeat; see
  :func:`downtify.player.year_recap.year_report`.
* ``POST /api/stats/listens`` - a streamed song that isn't in the
  library played long enough to count (the web player sends it when it
  would send ``POST /api/discover/listens`` for a library song): body
  ``{artist, title, album, duration, genre, played_at, play_id}``,
  ``artist`` and ``title`` required. Only the play history keeps it -
  Discover learns from library songs alone.
* ``DELETE /api/stats/listens`` - clear the account's play history
  (**Clear statistics**). Discover's listen counts, its own **Clear
  listening history**, stay as they are.

* ``GET|PATCH /api/stats/navidrome`` (admins) - plays made in Navidrome
  counted in the caller's stats
  (:mod:`downtify.integrations.navidrome_plays`): ``{configured, enabled,
  other_account, navidrome_user, syncing, last_checked, added, error}``;
  PATCH ``{enabled}``. ``POST /api/stats/navidrome/sync`` reads them now
  (the same, and ``new``: how many were added).

Every route is the caller's own: each account sees only its own stats,
admins included. Signed-in browsers only (see :data:`downtify.auth.core.RULES`)
- the apps' contract doesn't cover them yet. Stores:
:mod:`downtify.player.play_history`, :mod:`downtify.library.track_owners`.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from loguru import logger

from downtify.integrations.navidrome_plays import (
    AlreadyUsed,
    NavidromePlays,
)
from downtify.library.catalog import listing_for_request
from downtify.player.account_stats import (
    DEFAULT_PERIOD,
    clean_offset,
    clean_period,
    clean_year,
    owned_songs,
    period_for,
    stats_report,
)
from downtify.player.play_history import (
    PlayHistory,
    clean_play_id,
    clean_seconds,
    clean_text,
    parse_played_at,
    play_row,
)
from downtify.player.year_recap import attach_covers, recap
from downtify.services import state as app_state
from downtify.services.access import entries_for_request
from downtify.web import deps

router = APIRouter()


def _history(request: Request) -> tuple[int, PlayHistory]:
    """The signed-in account behind *request* and the play history."""

    user_id = deps.request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    if app_state.state.play_history is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return user_id, app_state.state.play_history


def _library_entries() -> list[dict[str, Any]]:
    """Every song the library lists (the cached snapshot), or none when
    it can't be read - the listening half of the page still shows."""

    try:
        return listing_for_request(app_state.library_context())
    except Exception:
        logger.opt(exception=True).warning('Stats: could not read the library')
        return []


def _report(
    user_id: int, history: PlayHistory, days: int, offset: int
) -> dict[str, Any]:
    period = period_for(days, offset, datetime.now(timezone.utc))
    listening = history.summary(user_id, period.since)
    owners = app_state.state.track_owners
    owned = owners.owned_rows(user_id) if owners is not None else []
    songs = owned_songs(owned, _library_entries() if owned else [], period)
    return stats_report(
        period,
        listening,
        songs,
        first_played=history.first_played(user_id),
        years=history.play_years(user_id, offset),
    )


@router.get('/api/stats')
async def get_stats(
    request: Request,
    days: str = Query(str(DEFAULT_PERIOD)),
    tz: str = Query('0'),
) -> dict[str, Any]:
    """The signed-in account's own stats for the period."""

    user_id, history = _history(request)
    try:
        period = clean_period(days)
        offset = clean_offset(tz)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await asyncio.to_thread(_report, user_id, history, period, offset)


def _browsable_entries(request: Request) -> list[dict[str, Any]]:
    """The library rows *request* may browse (songs an admin hid from
    users are left out), for covers - none when they can't be read."""

    try:
        return entries_for_request(request)
    except Exception:
        logger.opt(exception=True).warning(
            'Year in music: could not read the library'
        )
        return []


def _year(
    request: Request,
    user_id: int,
    history: PlayHistory,
    year: int,
    offset: int,
) -> dict[str, Any]:
    report = recap(history, user_id, year, offset, datetime.now(timezone.utc))
    played = report['totals']['plays']
    return attach_covers(report, _browsable_entries(request) if played else [])


@router.get('/api/stats/year')
async def get_year(
    request: Request,
    year: str = Query(''),
    tz: str = Query('0'),
) -> dict[str, Any]:
    """The signed-in account's own **Your year in music** for *year*
    (default: the viewer's current year)."""

    user_id, history = _history(request)
    now = datetime.now(timezone.utc)
    try:
        offset = clean_offset(tz)
        wanted = (
            clean_year(year, now)
            if year.strip()
            else period_for(0, offset, now).today.year
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await asyncio.to_thread(
        _year, request, user_id, history, wanted, offset
    )


def _text(payload: dict[str, Any], name: str, *, required: bool) -> str:
    value = payload.get(name)
    if value is None and not required:
        return ''
    text = clean_text(value)
    if text is None or (required and not text):
        raise HTTPException(
            status_code=400,
            detail=f'{name} must be text'
            + (' and is required' if required else ''),
        )
    return text


@router.post('/api/stats/listens')
async def record_stream_listen(request: Request) -> dict[str, Any]:
    """Add a streamed song to the account's play history - ``{recorded}``,
    ``false`` for a ``play_id`` already reported."""

    user_id, history = _history(request)
    payload = await deps.json_object(request)
    artist = _text(payload, 'artist', required=True)
    title = _text(payload, 'title', required=True)
    album = _text(payload, 'album', required=False)
    genre = _text(payload, 'genre', required=False)
    duration = payload.get('duration', 0)
    seconds = clean_seconds(0 if duration is None else duration)
    if seconds is None:
        raise HTTPException(
            status_code=400,
            detail='duration must be a number of seconds',
        )
    if not isinstance(payload.get('play_id', ''), (str, type(None))):
        raise HTTPException(status_code=400, detail='play_id must be text')
    play = play_row(
        artist=artist, title=title, album=album, genre=genre, seconds=seconds
    )
    if not play['artist_key']:
        raise HTTPException(status_code=400, detail='artist is required')
    recorded = await asyncio.to_thread(
        history.record,
        user_id,
        play,
        parse_played_at(payload.get('played_at')),
        clean_play_id(payload.get('play_id')),
    )
    return {'recorded': recorded}


@router.delete('/api/stats/listens')
async def clear_stats(request: Request) -> dict[str, Any]:
    """Forget the account's play history (only its own, admins too)."""

    user_id, history = _history(request)
    plays = app_state.state.navidrome_plays
    # Navidrome's plays from before now stay out too.
    clear = (
        plays.note_cleared
        if plays is not None and plays.history is history
        else history.clear
    )
    cleared = await asyncio.to_thread(clear, user_id)
    return {'cleared': cleared}


def _navidrome_plays(request: Request) -> tuple[int, NavidromePlays]:
    user_id, _store = _history(request)
    if app_state.state.navidrome_plays is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return user_id, app_state.state.navidrome_plays


@router.get('/api/stats/navidrome')
async def navidrome_plays_status(request: Request) -> dict[str, Any]:
    """Whether Navidrome's plays count in the caller's stats."""

    user_id, plays = _navidrome_plays(request)
    return plays.status(user_id)


@router.patch('/api/stats/navidrome')
async def navidrome_plays_switch(request: Request) -> dict[str, Any]:
    """Turn that on or off. ``409`` while another account has it on."""

    user_id, plays = _navidrome_plays(request)
    enabled = (await deps.json_object(request)).get('enabled')
    if not isinstance(enabled, bool):
        raise HTTPException(
            status_code=400, detail='enabled must be true or false'
        )
    if enabled and not plays.status(user_id)['configured']:
        raise HTTPException(status_code=400, detail='Navidrome is not set up')
    try:
        await asyncio.to_thread(plays.set_enabled, user_id, enabled)
    except AlreadyUsed as exc:
        raise HTTPException(
            status_code=409,
            detail='Another account already has the plays of this '
            'Navidrome login',
        ) from exc
    return plays.status(user_id)


@router.post('/api/stats/navidrome/sync')
async def navidrome_plays_sync(request: Request) -> dict[str, Any]:
    """Read the plays now; answers once done."""

    user_id, plays = _navidrome_plays(request)
    if not plays.status(user_id)['enabled']:
        raise HTTPException(status_code=409, detail='Turned off')
    added = await asyncio.to_thread(plays.sync)
    return {**plays.status(user_id), 'new': added}
