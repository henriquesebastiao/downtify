"""**Your year in music**: one calendar year of an account's plays
(``GET /api/stats/year``, issue #769).

The same play history and counting rules as the Stats page
(:mod:`downtify.player.account_stats`): a year is a :class:`Period` from
1 January to 31 December in the viewer's own days - the current one up
to today - and :meth:`~downtify.player.play_history.PlayHistory.summary`
adds up its plays (totals, top lists, genres, plays per hour); the
functions here only turn those buckets into what the page shows: plays
per month, the busiest day and the longest streak of days with music.
:meth:`~downtify.player.play_history.PlayHistory.first_play` and
:meth:`~downtify.player.play_history.PlayHistory.new_artists` add the
year's first song and the artists first played ever that year.

:func:`recap` reads it all from the store; the rest are pure functions.
Covers come from the library rows the caller may browse
(:func:`attach_covers`).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Optional

from downtify.discovery.discover import album_key, artist_key
from downtify.library.catalog import album_artist_of, song_key
from downtify.player.account_stats import Period, bucket_moment, year_period
from downtify.player.play_history import HOUR, MINUTE, PlayHistory

#: Entries in each of the year's top lists.
YEAR_TOP = 5
#: Plays in one day that make a song "on repeat".
REPEAT_LEAST = 3


def bucket_for(offset_minutes: int) -> int:
    """The time bucket the year's plays are added up by: per UTC hour
    when the viewer's days start on one, else per minute (UTC+5:30), so
    a play just after midnight never counts on the day before."""

    return HOUR if int(offset_minutes) % 60 == 0 else MINUTE


def daily_totals(
    period: Period, buckets: list[dict[str, Any]]
) -> dict[date, dict[str, int]]:
    """Plays and seconds per viewer's day of *period*, from
    :meth:`~downtify.player.play_history.PlayHistory.summary`'s
    ``hours``. A bucket from outside the period (none, with the right
    :func:`bucket_for`) counts on its nearest day, so the days always add
    up to the totals."""

    days: dict[date, dict[str, int]] = {}
    for row in buckets:
        moment = bucket_moment(str(row.get('hour') or ''))
        if moment is None:
            continue
        day = period.local_day(moment)
        if period.first is not None:
            day = max(day, period.first)
        if period.last is not None:
            day = min(day, period.last)
        entry = days.setdefault(day, {'plays': 0, 'seconds': 0})
        entry['plays'] += int(row.get('plays') or 0)
        entry['seconds'] += int(row.get('seconds') or 0)
    return days


def month_totals(
    year: int, days: dict[date, dict[str, int]]
) -> list[dict[str, int]]:
    """``{month, plays, seconds}`` for each month of *year*, January
    first."""

    months = [
        {'month': month, 'plays': 0, 'seconds': 0} for month in range(1, 13)
    ]
    for day, totals in days.items():
        if day.year != year:
            continue
        months[day.month - 1]['plays'] += totals['plays']
        months[day.month - 1]['seconds'] += totals['seconds']
    return months


def busiest_day(
    days: dict[date, dict[str, int]],
) -> Optional[dict[str, Any]]:
    """The day with the most plays (then the longest listened, then the
    earliest): ``{date, plays, seconds}``, or ``None`` without plays."""

    played = [(day, totals) for day, totals in days.items() if totals['plays']]
    if not played:
        return None
    day, totals = min(
        played,
        key=lambda item: (-item[1]['plays'], -item[1]['seconds'], item[0]),
    )
    return {
        'date': day.isoformat(),
        'plays': totals['plays'],
        'seconds': totals['seconds'],
    }


def longest_streak(
    days: dict[date, dict[str, int]],
) -> Optional[dict[str, Any]]:
    """The longest run of consecutive days with at least one play (the
    earliest of equally long ones): ``{days, first, last}``, or ``None``
    without plays."""

    played = sorted(day for day, totals in days.items() if totals['plays'])
    if not played:
        return None
    first = last = start = played[0]
    for previous, day in zip(played, played[1:]):
        if day - previous != timedelta(days=1):
            start = day
        if day - start > last - first:
            first, last = start, day
    return {
        'days': (last - first).days + 1,
        'first': first.isoformat(),
        'last': last.isoformat(),
    }


def listening_clock(
    period: Period, buckets: list[dict[str, Any]]
) -> dict[str, list[int]]:
    """Plays per hour of the viewer's day (``hours``, midnight first) and
    per day of the week (``weekdays``, Sunday first), from
    :meth:`~downtify.player.play_history.PlayHistory.summary`'s
    ``hours``."""

    hours, weekdays = [0] * 24, [0] * 7
    for row in buckets:
        moment = bucket_moment(str(row.get('hour') or ''))
        if moment is None:
            continue
        local = moment + period.offset
        plays = int(row.get('plays') or 0)
        hours[local.hour] += plays
        weekdays[local.isoweekday() % 7] += plays
    return {'hours': hours, 'weekdays': weekdays}


def most_repeated(
    period: Period, rows: list[dict[str, Any]]
) -> Optional[dict[str, Any]]:
    """The song played most often in one of the viewer's days (the
    earliest day of equals), from
    :meth:`~downtify.player.play_history.PlayHistory.repeats`:
    ``{title, artist, plays, date}``, or ``None`` when no song played
    :data:`REPEAT_LEAST` times in a day."""

    days: dict[tuple[str, date], dict[str, Any]] = {}
    for row in rows:
        moment = bucket_moment(row['hour'])
        if moment is None:
            continue
        day = period.local_day(moment)
        entry = days.setdefault(
            (row['key'], day),
            {
                'title': row['title'],
                'artist': row['artist'],
                'plays': 0,
                'date': day.isoformat(),
            },
        )
        entry['plays'] += row['plays']
    if not days:
        return None
    _key, best = min(
        days.items(),
        key=lambda item: (-item[1]['plays'], item[1]['date'], item[0][0]),
    )
    return best if best['plays'] >= REPEAT_LEAST else None


def _local_day(period: Period, stamp: Optional[str]) -> Optional[date]:
    if not stamp:
        return None
    try:
        return period.local_day(datetime.fromisoformat(stamp))
    except ValueError:
        return None


def history_since(
    period: Period, first_played: Optional[str]
) -> Optional[str]:
    """The day the account's history starts (*first_played*, its first
    play ever) when that is inside *period* after its first day - the
    page then says "since" that day rather than implying a whole year -
    else ``None``."""

    day = _local_day(period, first_played)
    if day is None or period.first is None or day <= period.first:
        return None
    if period.last is not None and day > period.last:
        return None
    return day.isoformat()


def year_report(
    period: Period,
    listening: dict[str, Any],
    *,
    years: list[int],
    first_played: Optional[str] = None,
    first_song: Optional[dict[str, Any]] = None,
    new_artists: Optional[dict[str, Any]] = None,
    repeats: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Everything **Your year in music** shows for *period* (a
    :func:`~downtify.player.account_stats.year_period`).

    *listening* is :meth:`~downtify.player.play_history.PlayHistory.summary`
    over the year, *years* the years the account has plays in,
    *first_played* its first play ever, *first_song*
    :meth:`~downtify.player.play_history.PlayHistory.first_play` over the
    year, *new_artists*
    :meth:`~downtify.player.play_history.PlayHistory.new_artists` and
    *repeats* :meth:`~downtify.player.play_history.PlayHistory.repeats`.
    """

    first = period.first or period.today
    last = period.last or period.today
    days = daily_totals(period, listening.get('hours') or [])
    song = None
    if first_song:
        day = _local_day(period, first_song.get('played_at'))
        song = {**first_song, 'date': day.isoformat() if day else None}
    return {
        'year': first.year,
        'from': first.isoformat(),
        'to': last.isoformat(),
        'years': list(years),
        'since': history_since(period, first_played),
        'totals': {
            'plays': int(listening.get('plays') or 0),
            'seconds': int(listening.get('seconds') or 0),
            'songs': int(listening.get('tracks') or 0),
            'artists': int(listening.get('artists') or 0),
            'albums': int(listening.get('albums') or 0),
        },
        'top_artists': list(listening.get('top_artists') or [])[:YEAR_TOP],
        'top_songs': list(listening.get('top_tracks') or [])[:YEAR_TOP],
        'top_albums': list(listening.get('top_albums') or [])[:YEAR_TOP],
        'genres': list(listening.get('genres') or []),
        'other_genres': listening.get('other_genres')
        or {'count': 0, 'plays': 0, 'seconds': 0},
        'no_genre': listening.get('no_genre') or {'plays': 0, 'seconds': 0},
        'months': month_totals(first.year, days),
        'busiest_day': busiest_day(days),
        'first_song': song,
        'new_artists': {
            'count': int((new_artists or {}).get('count') or 0),
            'top': list((new_artists or {}).get('top') or [])[:YEAR_TOP],
        },
        'streak': longest_streak(days),
        'active_days': sum(1 for totals in days.values() if totals['plays']),
        **listening_clock(period, listening.get('hours') or []),
        'on_repeat': most_repeated(period, repeats or []),
    }


def recap(
    history: PlayHistory,
    user_id: int,
    year: int,
    offset_minutes: int = 0,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """*user_id*'s **Your year in music** for *year*, in the viewer's
    days (UTC + *offset_minutes*): a :func:`year_report` read from
    *history* in a fixed handful of queries on the account's own rows,
    however many plays the year holds."""

    period = year_period(year, offset_minutes, now)
    since, until = period.since, period.until
    listening = history.summary(
        user_id,
        since,
        YEAR_TOP,
        until=until,
        bucket=bucket_for(offset_minutes),
    )
    return year_report(
        period,
        listening,
        years=history.play_years(user_id, offset_minutes),
        first_played=history.first_played(user_id),
        first_song=history.first_play(user_id, since, until),
        new_artists=(
            history.new_artists(user_id, since, until, YEAR_TOP)
            if since
            else None
        ),
        repeats=history.repeats(
            user_id,
            since,
            until,
            least=REPEAT_LEAST,
            bucket=bucket_for(offset_minutes),
        ),
    )


def _artist_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    return [*report['top_artists'], *report['new_artists']['top']]


def _song_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    first = report.get('first_song')
    return [*report['top_songs'], *([first] if first else [])]


def attach_covers(
    report: dict[str, Any], entries: list[dict[str, Any]]
) -> dict[str, Any]:
    """Give every artist, album and song of *report* (a
    :func:`year_report`) the library file whose embedded cover shows it,
    as ``cover_file`` (``None`` when the library has none): a song by its
    song key, an album by its album key, an artist by any of their songs
    - matched the way the play was grouped, under the artist the Library
    files the song under (the one the web player reports).

    *entries* are the library rows the viewer may browse. Only the rows
    of the artists in the report are keyed, which keeps it quick on a
    large library.
    """

    artists = _artist_rows(report)
    albums = report['top_albums']
    songs = _song_rows(report)
    wanted = {artist_key(row.get('name') or '') for row in artists} | {
        artist_key(row.get('artist') or '') for row in [*albums, *songs]
    }
    wanted.discard('')
    by_artist: dict[str, str] = {}
    by_album: dict[str, str] = {}
    by_song: dict[str, str] = {}
    for entry in entries if wanted else []:
        file = str(entry.get('file') or '')
        if not file or not entry.get('has_cover'):
            continue
        name = album_artist_of(entry)
        key = artist_key(name)
        if key not in wanted:
            continue
        by_artist.setdefault(key, file)
        album = str(entry.get('album') or '').strip()
        if album:
            by_album.setdefault(album_key(name, album), file)
        title = str(entry.get('title') or '').strip()
        if title:
            by_song.setdefault(song_key(name, title), file)
    for row in artists:
        row['cover_file'] = by_artist.get(artist_key(row.get('name') or ''))
    for row in albums:
        row['cover_file'] = by_album.get(
            album_key(row.get('artist') or '', row.get('name') or '')
        )
    for row in songs:
        row['cover_file'] = by_song.get(
            song_key(row.get('artist') or '', row.get('title') or '')
        )
    return report
