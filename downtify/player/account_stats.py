"""The Stats page's numbers (``GET /api/stats``, issue #768).

Pure functions over what the stores already know: the account's play
history, summed up by :meth:`downtify.player.play_history.PlayHistory.summary`,
and what the account downloaded - its rows in
:class:`downtify.library.track_owners.TrackOwners` (which file, since when),
matched to the library listing for each song's size and artist.
``downtify/web/routes/stats.py`` does the I/O.

Periods are the last 7, 30, 90 or 365 days, today included, or all time
(``0``); **Your year in music** (:mod:`downtify.player.year_recap`) reads
a calendar year, the current one up to today (:func:`year_period`). Days
are the viewer's own: the page sends its UTC offset, so a
song played at 23:30 counts on that day, not the next one (the offset
of today is used for the whole period, so plays within an hour of
midnight may land on the next or previous day across a daylight-saving
change). The chart is drawn per day for 7 and 30 days, per week for
90, per month for a year, and for all time whichever fits how long the
history is.

Downloads come from ``track_owners``: an account owns a file from the
moment it asked for it (a download from the web app or an app, or a
check of one of its own watches) - even when the file was already in
the library, since it is in that account's library from then on.
Deleting a song drops its ownership, so what was deleted since isn't
counted, and the size is the file's size now. Files from before
accounts existed were all given to the first admin on the day accounts
came in, so that day holds all of them.
"""

from __future__ import annotations

import bisect
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional

from downtify.library.catalog import (
    album_artist_of,
    entry_content_key,
    fold_text,
)
from downtify.monitor.watch_stats import norm_path, parse_time

#: The periods the page offers, in days; ``0`` is all time.
PERIODS = (7, 30, 90, 365, 0)
DEFAULT_PERIOD = 30
#: The furthest a UTC offset can be, in minutes (UTC-12 to UTC+14).
MAX_OFFSET_MINUTES = 14 * 60
#: Artists listed under downloads.
DOWNLOAD_ARTISTS = 10
#: The first year **Your year in music** can be asked for.
FIRST_YEAR = 2000

DAY = 'day'
WEEK = 'week'
MONTH = 'month'


def clean_period(value: Any) -> int:
    """A requested period, or :class:`ValueError` for one not offered."""

    message = 'days must be one of 7, 30, 90, 365 or 0'
    if isinstance(value, bool):
        raise ValueError(message)
    try:
        days = int(value)
    except (TypeError, ValueError):
        raise ValueError(message) from None
    if days not in PERIODS:
        raise ValueError(message)
    return days


def clean_offset(value: Any) -> int:
    """A UTC offset in minutes east of UTC (``60`` for UTC+1), or
    :class:`ValueError`."""

    try:
        minutes = int(value)
    except (TypeError, ValueError):
        raise ValueError('tz must be a UTC offset in minutes') from None
    if abs(minutes) > MAX_OFFSET_MINUTES:
        raise ValueError('tz must be a UTC offset in minutes')
    return minutes


def clean_year(value: Any, now: Optional[datetime] = None) -> int:
    """A requested year: from :data:`FIRST_YEAR` to next year (a viewer
    east of UTC may already be in it), or :class:`ValueError`."""

    latest = (now or datetime.now(timezone.utc)).year + 1
    message = f'year must be from {FIRST_YEAR} to {latest}'
    if isinstance(value, bool):
        raise ValueError(message)
    try:
        year = int(value)
    except (TypeError, ValueError):
        raise ValueError(message) from None
    if not FIRST_YEAR <= year <= latest:
        raise ValueError(message)
    return year


@dataclass(frozen=True)
class Period:
    """What a period covers, in the viewer's days."""

    #: 7, 30, 90, 365, or 0 for all time; a calendar year's own length.
    days: int
    #: The viewer's UTC offset.
    offset: timedelta
    #: The viewer's today.
    today: date
    #: The first day counted; ``None`` for all time.
    first: Optional[date]
    #: The last day counted; ``None``: up to now (every period of the
    #: Stats page, which ends today).
    last: Optional[date] = None

    def _start(self, day: date) -> str:
        """When the viewer's *day* starts, as stored timestamps read."""

        start = datetime.combine(day, time(0), timezone.utc)
        return (start - self.offset).isoformat(timespec='seconds')

    @property
    def since(self) -> Optional[str]:
        """The first day's start as stored timestamps read (UTC text), or
        ``None`` for all time."""

        return None if self.first is None else self._start(self.first)

    @property
    def until(self) -> Optional[str]:
        """The end of the last day - the next day's start, not counted -
        as stored timestamps read, or ``None`` for a period up to now."""

        if self.last is None:
            return None
        return self._start(self.last + timedelta(days=1))

    def local_day(self, moment: datetime) -> date:
        """The viewer's day *moment* falls on."""

        return (moment.astimezone(timezone.utc) + self.offset).date()


def period_for(
    days: int, offset_minutes: int = 0, now: Optional[datetime] = None
) -> Period:
    """The last *days* days up to *now*, today included (``0``: all
    time), in the viewer's days (UTC + *offset_minutes*)."""

    offset = timedelta(minutes=offset_minutes)
    now = now or datetime.now(timezone.utc)
    today = (now.astimezone(timezone.utc) + offset).date()
    first = today - timedelta(days=days - 1) if days else None
    return Period(days=days, offset=offset, today=today, first=first)


def year_period(
    year: int, offset_minutes: int = 0, now: Optional[datetime] = None
) -> Period:
    """The calendar *year* in the viewer's days (UTC + *offset_minutes*):
    1 January to 31 December, or to today while it runs."""

    today = period_for(0, offset_minutes, now).today
    first = date(year, 1, 1)
    last = date(year, 12, 31)
    if first <= today < last:
        last = today
    return Period(
        days=(last - first).days + 1,
        offset=timedelta(minutes=offset_minutes),
        today=today,
        first=first,
        last=last,
    )


def bucket_unit(days: int, first: date, today: date) -> str:
    """Day, week or month: what the chart shows one bar per."""

    if days in {7, 30}:
        return DAY
    if days == 90:
        return WEEK
    if days == 365:
        return MONTH
    span = (today - first).days + 1
    if span <= 31:
        return DAY
    if span <= 26 * 7:
        return WEEK
    return MONTH


def bucket_starts(first: date, today: date, unit: str) -> list[date]:
    """The first day of each bar from *first* to *today*, oldest first.

    Days are days; weeks are seven days ending today (the oldest cut at
    *first*); months are calendar months, the first one starting at
    *first*.
    """

    first = min(first, today)
    if unit == DAY:
        return [
            first + timedelta(days=n) for n in range((today - first).days + 1)
        ]
    if unit == WEEK:
        starts: list[date] = []
        start = today - timedelta(days=6)
        while start > first:
            starts.append(start)
            start -= timedelta(days=7)
        starts.append(first)
        return starts[::-1]
    starts = [first]
    year, month = first.year, first.month
    while True:
        month += 1
        if month > 12:
            year, month = year + 1, 1
        start = date(year, month, 1)
        if start > today:
            return starts
        starts.append(start)


def _bucket_end(starts: list[date], index: int, today: date) -> date:
    if index + 1 < len(starts):
        return starts[index + 1] - timedelta(days=1)
    return today


def bucket_moment(bucket: str) -> Optional[datetime]:
    """A time bucket of the play history (a stored timestamp's first 13
    or 16 characters: ``'2026-12-02T10'``, ``'2026-12-02T10:05'``) as
    the UTC moment it starts, or ``None``."""

    for pattern in ('%Y-%m-%dT%H', '%Y-%m-%dT%H:%M'):
        try:
            return datetime.strptime(bucket, pattern).replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class OwnedSong:
    """A library file the account owns, and since when (its day)."""

    entry: dict[str, Any]
    day: date


def owned_songs(
    owned: Iterable[dict[str, Any]],
    entries: Iterable[dict[str, Any]],
    period: Period,
) -> list[OwnedSong]:
    """The library rows (*entries*) of the files in *owned* (the
    account's ``track_owners`` rows: ``content_key``, ``added_at``,
    ``stored_path``) it came to own during *period*. A row matches its
    file by content key, else by path; one whose file is gone (or
    can't be told) is left out, and so is a file owned twice."""

    by_key: dict[str, dict[str, Any]] = {}
    by_path: dict[str, dict[str, Any]] = {}
    for entry in entries:
        key = entry_content_key(entry)
        if key:
            by_key.setdefault(key, entry)
        by_path.setdefault(norm_path(entry.get('file')), entry)
    found: list[OwnedSong] = []
    seen: set[str] = set()
    for row in owned:
        moment = parse_time(row.get('added_at'))
        if moment is None:
            continue
        day = period.local_day(moment)
        if period.first is not None and day < period.first:
            continue
        entry = by_key.get(str(row.get('content_key') or '')) or by_path.get(
            norm_path(row.get('stored_path'))
        )
        if entry is None:
            continue
        name = norm_path(entry.get('file'))
        if name in seen:
            continue
        seen.add(name)
        found.append(OwnedSong(entry=entry, day=day))
    return found


def _size(entry: dict[str, Any]) -> int:
    try:
        return max(0, int(entry.get('size') or 0))
    except (TypeError, ValueError):
        return 0


def download_summary(songs: list[OwnedSong]) -> dict[str, Any]:
    """``{songs, bytes, top_artists}`` for *songs*: how many, their size
    now, and the :data:`DOWNLOAD_ARTISTS` artists with the most of them
    (as the Library groups songs under an artist)."""

    artists: dict[str, dict[str, Any]] = {}
    for song in songs:
        name = album_artist_of(song.entry) or ''
        if not name:
            continue
        key = fold_text(name)
        entry = artists.setdefault(key, {'name': name, 'songs': 0, 'bytes': 0})
        entry['songs'] += 1
        entry['bytes'] += _size(song.entry)
    ranked = sorted(
        artists.values(),
        key=lambda e: (-e['songs'], -e['bytes'], fold_text(e['name'])),
    )
    return {
        'songs': len(songs),
        'bytes': sum(_size(song.entry) for song in songs),
        'top_artists': ranked[:DOWNLOAD_ARTISTS],
    }


def stats_report(
    period: Period,
    listening: dict[str, Any],
    songs: list[OwnedSong],
    *,
    first_played: Optional[str] = None,
    years: Optional[list[int]] = None,
) -> dict[str, Any]:
    """Everything the Stats page shows for *period*.

    *listening* is :meth:`~downtify.player.play_history.PlayHistory.summary` for
    the period, *songs* :func:`owned_songs`, *first_played* when the
    account's history starts (any period), *years* the years it has
    plays in (the page's **Your year in music** cards). The chart's bars
    (``series``) hold plays, seconds, songs downloaded and their size.
    """

    hours = [
        (moment, row)
        for row in listening.get('hours') or []
        if (moment := bucket_moment(str(row.get('hour') or ''))) is not None
    ]
    first = period.first
    if first is None:
        days = [period.local_day(moment) for moment, _row in hours]
        days += [song.day for song in songs]
        first = min(days, default=period.today)
    unit = bucket_unit(period.days, first, period.today)
    starts = bucket_starts(first, period.today, unit)
    series: list[dict[str, Any]] = [
        {'plays': 0, 'seconds': 0, 'songs': 0, 'bytes': 0} for _ in starts
    ]

    def add(day: date, **values: int) -> None:
        # A play from just before the first day (an hour that straddles
        # a half-hour offset's midnight) goes in the first bar, so the
        # bars always add up to the totals.
        index = max(0, bisect.bisect_right(starts, day) - 1)
        for name, value in values.items():
            series[index][name] += value

    for moment, row in hours:
        add(
            period.local_day(moment),
            plays=int(row.get('plays') or 0),
            seconds=int(row.get('seconds') or 0),
        )
    for song in songs:
        add(song.day, songs=1, bytes=_size(song.entry))
    for index, bucket in enumerate(series):
        bucket['start'] = starts[index].isoformat()
        bucket['end'] = _bucket_end(starts, index, period.today).isoformat()

    summary = {
        key: value for key, value in listening.items() if key != 'hours'
    }
    return {
        'days': period.days,
        'from': first.isoformat(),
        'to': period.today.isoformat(),
        'unit': unit,
        'tracked_since': first_played,
        'years': list(years or []),
        'listening': summary,
        'downloads': download_summary(songs),
        'series': series,
    }
