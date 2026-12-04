"""The Stats page: each account's play history and downloads (#768).

The play history (``downtify/player/play_history.py``) on SQLite and, with
``TEST_DATABASE_URL``, PostgreSQL; the periods, bars and download
summary (``downtify/player/account_stats.py``); the endpoints
(``downtify/web/routes/stats.py`` and the listen report Discover already
had), and the whole thing through sign-in. Offline.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from mutagen.id3 import ID3, TALB, TCON, TIT2, TPE1
from starlette.requests import Request
from starlette.testclient import TestClient

from downtify.auth.core import Principal
from downtify.core import paths as core_paths
from downtify.core.db.core import Connection
from downtify.discovery.discover import DiscoverStore
from downtify.library.catalog import entry_content_key
from downtify.player.account_stats import (
    DAY,
    MONTH,
    WEEK,
    OwnedSong,
    bucket_starts,
    bucket_unit,
    clean_offset,
    clean_period,
    download_summary,
    owned_songs,
    period_for,
    stats_report,
)
from downtify.player.play_history import (
    GENRE_LIMIT,
    MAX_PLAY_SECONDS,
    MAX_TEXT_LENGTH,
    PlayHistory,
    clean_seconds,
    play_row,
    stamp,
)
from downtify.services import listens
from downtify.services import state as app_state
from downtify.web import app as web_app
from downtify.web.routes import accounts as account_routes
from downtify.web.routes import discover as discover_routes
from downtify.web.routes import stats as stats_routes

ANA = 2
BO = 3
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def _play(artist: str = 'Air', title: str = 'Playground Love', **kw: Any):
    return play_row(artist=artist, title=title, **kw)


# ── A play's row ───────────────────────────────────────────────────────


def test_a_song_has_the_same_key_from_its_file_and_from_a_stream():
    from_file = _play('Daft Punk', 'One More Time', album='Discovery')
    streamed = _play('daft punk', 'One More Time (Remastered 2021)')

    assert from_file['track_key'] == streamed['track_key']
    assert from_file['artist_key'] == streamed['artist_key']
    # Edition suffixes don't split an album either.
    assert (
        _play('Portishead', 'Roads', album='Dummy')['album_key']
        == _play('Portishead', 'Roads', album='Dummy (Deluxe Edition)')[
            'album_key'
        ]
    )


def test_a_play_row_is_bounded_and_ignores_wrong_types():
    row = play_row(
        artist='  Air \n',
        title='x' * 5000,
        album=['not', 'text'],
        genre='Electronic; Downtempo',
        seconds='300',
    )

    assert row['artist'] == 'Air'
    assert len(row['title']) == MAX_TEXT_LENGTH
    assert not row['album']
    assert not row['album_key']
    assert row['genre'] == 'Electronic'
    assert row['seconds'] == 0
    assert not play_row(artist='Air')['track_key']


@pytest.mark.parametrize(
    ('value', 'seconds'),
    [
        (241.6, 242),
        (0, 0),
        (10**9, MAX_PLAY_SECONDS),
        (-1, None),
        (float('nan'), None),
        (float('inf'), None),
        (True, None),
        ('200', None),
        (None, None),
    ],
)
def test_a_length_is_a_bounded_number_of_seconds(value, seconds):
    assert clean_seconds(value) == seconds


# ── The store, on SQLite and (with TEST_DATABASE_URL) PostgreSQL ───────


def test_plays_add_up_per_account(backend_db):
    store = PlayHistory(backend_db)
    store.record(ANA, _play(seconds=200, genre='Electronic'), NOW)
    store.record(ANA, _play(seconds=200, genre='Electronic'), NOW)
    store.record(ANA, _play('Portishead', 'Roads', seconds=300), NOW)
    store.record(BO, _play('Bo', 'Song', seconds=100), NOW)

    mine = store.summary(ANA)

    assert (mine['plays'], mine['seconds']) == (3, 700)
    assert (mine['tracks'], mine['artists']) == (2, 2)
    assert [a['name'] for a in mine['top_artists']] == ['Air', 'Portishead']
    assert store.summary(BO)['plays'] == 1
    assert store.first_played(ANA) == stamp(NOW)
    assert store.first_played(99) is None


def test_a_play_reported_twice_is_kept_once(backend_db):
    store = PlayHistory(backend_db)

    assert store.record(ANA, _play(), NOW, 'play-1') is True
    assert store.record(ANA, _play(), NOW, 'play-1') is False
    # Another account's play with the same id, and plays without one,
    # are plays of their own.
    assert store.record(BO, _play(), NOW, 'play-1') is True
    assert store.record(ANA, _play(), NOW) is True
    assert store.record(ANA, _play(), NOW) is True

    assert store.summary(ANA)['plays'] == 3
    assert store.summary(BO)['plays'] == 1


def test_nothing_is_kept_without_an_account_or_an_artist(backend_db):
    store = PlayHistory(backend_db)

    assert store.record(0, _play(), NOW) is False
    assert store.record(ANA, _play(artist='  '), NOW) is False
    assert store.summary(ANA)['plays'] == 0


def test_clearing_forgets_only_ones_own_plays(backend_db):
    store = PlayHistory(backend_db)
    store.record(ANA, _play(), NOW, 'a')
    store.record(ANA, _play(), NOW, 'b')
    store.record(BO, _play(), NOW, 'a')

    assert store.clear(ANA) == 2
    assert store.summary(ANA)['plays'] == 0
    assert store.summary(BO)['plays'] == 1
    # A cleared play_id may be reported again.
    assert store.record(ANA, _play(), NOW, 'a') is True
    store.remove_user(BO)
    assert store.summary(BO)['plays'] == 0


def test_a_period_counts_only_its_own_plays(backend_db):
    store = PlayHistory(backend_db)
    store.record(ANA, _play('Old'), NOW - timedelta(days=40))
    store.record(ANA, _play('New'), NOW - timedelta(days=2))

    recent = store.summary(ANA, stamp(NOW - timedelta(days=30)))

    assert recent['plays'] == 1
    assert [a['name'] for a in recent['top_artists']] == ['New']
    assert store.summary(ANA)['plays'] == 2
    assert [row['hour'] for row in store.summary(ANA)['hours']] == [
        stamp(NOW - timedelta(days=40))[:13],
        stamp(NOW - timedelta(days=2))[:13],
    ]


def test_top_lists_rank_by_plays_then_time_then_name(backend_db):
    store = PlayHistory(backend_db)
    # B and C tie on plays, C listened longer; A and D tie on both.
    for artist, seconds in [
        ('B', 100),
        ('B', 100),
        ('C', 300),
        ('C', 300),
        ('D', 50),
        ('A', 50),
        ('E', 10),
        ('E', 10),
        ('E', 10),
    ]:
        store.record(ANA, _play(artist, 'Song', seconds=seconds), NOW)

    ranked = store.summary(ANA)['top_artists']

    assert [(a['name'], a['plays']) for a in ranked] == [
        ('E', 3),
        ('C', 2),
        ('B', 2),
        ('A', 1),
        ('D', 1),
    ]
    assert [a['name'] for a in store.summary(ANA, limit=2)['top_artists']] == [
        'E',
        'C',
    ]


def test_albums_and_songs_merge_their_spellings(backend_db):
    store = PlayHistory(backend_db)
    store.record(ANA, _play('Portishead', 'Roads', album='Dummy'), NOW)
    store.record(
        ANA,
        _play('portishead', 'Roads', album='Dummy (Deluxe Edition)'),
        NOW,
    )
    store.record(ANA, _play('Portishead', 'Glory Box', album=''), NOW)

    summary = store.summary(ANA)

    assert [(a['plays'], a['artist']) for a in summary['top_albums']] == [
        (2, 'portishead')
    ]
    assert [(t['title'], t['plays']) for t in summary['top_tracks']] == [
        ('Roads', 2),
        ('Glory Box', 1),
    ]


def test_genres_merge_case_and_keep_a_bounded_list(backend_db):
    store = PlayHistory(backend_db)
    store.record(ANA, _play(genre='Trip Hop'), NOW)
    store.record(ANA, _play(genre='trip hop'), NOW)
    store.record(ANA, _play(genre='Trip Hop; Electronic'), NOW)
    store.record(ANA, _play(genre=''), NOW)
    for n in range(GENRE_LIMIT + 2):
        store.record(ANA, _play(genre=f'Genre {n:02}', seconds=n), NOW)

    summary = store.summary(ANA)

    assert summary['genres'][0] == {
        'name': 'Trip Hop',
        'plays': 3,
        'seconds': 0,
    }
    assert len(summary['genres']) == GENRE_LIMIT
    assert summary['other_genres']['count'] == 3
    assert summary['other_genres']['plays'] == 3
    assert summary['no_genre'] == {'plays': 1, 'seconds': 0}


def test_all_time_on_thousands_of_plays_is_a_fixed_number_of_queries(
    backend_db, monkeypatch
):
    store = PlayHistory(backend_db)
    with backend_db.connect():
        for n in range(3000):
            store.record(
                ANA,
                _play(f'Artist {n % 30}', f'Song {n % 300}', seconds=180),
                NOW - timedelta(hours=n),
                f'p{n}',
            )
    queries = []
    real = Connection.execute

    def counting(self, sql, params=()):
        queries.append(sql)
        return real(self, sql, params)

    monkeypatch.setattr(Connection, 'execute', counting)

    summary = store.summary(ANA)

    assert len(queries) == 6
    assert summary['plays'] == 3000
    assert summary['seconds'] == 3000 * 180
    assert (summary['tracks'], summary['artists']) == (300, 30)
    assert sum(row['plays'] for row in summary['hours']) == 3000
    assert [a['plays'] for a in summary['top_artists']] == [100] * 10


# ── Periods and bars ───────────────────────────────────────────────────


@pytest.mark.parametrize('value', [7, '30', 90, 365, 0, '0'])
def test_the_offered_periods(value):
    assert clean_period(value) == int(value)


@pytest.mark.parametrize('value', [5, -7, 'week', None, True, 3650])
def test_other_periods_are_refused(value):
    with pytest.raises(ValueError, match='days'):
        clean_period(value)


def test_an_offset_is_bounded():
    assert clean_offset('-300') == -300
    for value in ('abc', 2000, -900):
        with pytest.raises(ValueError, match='tz'):
            clean_offset(value)


def test_a_period_is_counted_in_the_viewers_days():
    late = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)

    utc = period_for(7, 0, late)
    tokyo = period_for(7, 9 * 60, late)

    assert (utc.first, utc.today) == (date(2026, 11, 25), date(2026, 12, 1))
    assert utc.since == '2026-11-25T00:00:00+00:00'
    assert (tokyo.first, tokyo.today) == (
        date(2026, 11, 26),
        date(2026, 12, 2),
    )
    assert tokyo.since == '2026-11-25T15:00:00+00:00'
    assert period_for(0, 0, late).since is None


def test_bars_are_days_weeks_or_months():
    today = date(2026, 12, 2)

    assert bucket_unit(7, today, today) == DAY
    assert bucket_unit(30, today, today) == DAY
    assert bucket_unit(90, today, today) == WEEK
    assert bucket_unit(365, today, today) == MONTH
    assert bucket_unit(0, today - timedelta(days=20), today) == DAY
    assert bucket_unit(0, today - timedelta(days=100), today) == WEEK
    assert bucket_unit(0, date(2024, 1, 5), today) == MONTH


def test_weeks_end_today_and_months_are_calendar_months():
    today = date(2026, 12, 2)

    weeks = bucket_starts(today - timedelta(days=89), today, WEEK)
    months = bucket_starts(date(2025, 12, 3), today, MONTH)

    assert len(weeks) == 13
    assert weeks[0] == today - timedelta(days=89)
    assert weeks[-1] == today - timedelta(days=6)
    assert {(b - a).days for a, b in zip(weeks[1:], weeks[2:])} == {7}
    assert months[0] == date(2025, 12, 3)
    assert months[1:3] == [date(2026, 1, 1), date(2026, 2, 1)]
    assert months[-1] == date(2026, 12, 1)
    assert len(months) == 13
    assert bucket_starts(today, today, DAY) == [today]


def _hours(*rows: tuple[str, int, int]) -> dict[str, Any]:
    return {
        'plays': sum(r[1] for r in rows),
        'seconds': sum(r[2] for r in rows),
        'hours': [
            {'hour': hour, 'plays': plays, 'seconds': seconds}
            for hour, plays, seconds in rows
        ],
    }


def test_the_bars_add_up_to_the_totals_in_the_viewers_days():
    period = period_for(7, 120, NOW)
    listening = _hours(('2026-12-01T22', 2, 400), ('2026-11-28T09', 1, 60))

    report = stats_report(period, listening, [])

    by_day = {bar['start']: bar['plays'] for bar in report['series']}
    # 22:00 UTC is midnight in UTC+2: the next day.
    assert by_day['2026-12-02'] == 2
    assert by_day['2026-11-28'] == 1
    assert sum(bar['plays'] for bar in report['series']) == 3
    assert sum(bar['seconds'] for bar in report['series']) == 460
    assert report['unit'] == DAY
    assert (report['from'], report['to']) == ('2026-11-26', '2026-12-02')
    assert 'hours' not in report['listening']


def test_all_time_starts_at_the_first_play_or_download():
    period = period_for(0, 0, NOW)
    entry = {'file': 'a.mp3', 'size': 10, 'artist': 'Air'}
    song = OwnedSong(entry=entry, day=date(2026, 6, 1))

    report = stats_report(
        period, _hours(('2026-11-30T10', 1, 10)), [song], first_played='x'
    )

    assert report['from'] == '2026-06-01'
    assert report['unit'] == MONTH
    assert report['series'][0]['songs'] == 1
    assert [bar['plays'] for bar in report['series']] == [0] * 5 + [1, 0]
    assert report['series'][-2]['start'] == '2026-11-01'
    assert report['tracked_since'] == 'x'
    empty = stats_report(period, _hours(), [])
    assert empty['from'] == empty['to'] == '2026-12-02'
    assert len(empty['series']) == 1


# ── Downloads, from track_owners ───────────────────────────────────────


def _entry(file: str, size: int, artist: str = 'Air') -> dict[str, Any]:
    return {'file': file, 'size': size, 'artist': artist, 'album_artist': ''}


def _owned(entry: dict[str, Any], when: datetime, **kw: str) -> dict:
    return {
        'content_key': entry_content_key(entry),
        'added_at': when.isoformat(),
        'stored_path': entry['file'],
        **kw,
    }


def test_downloads_are_the_owned_files_still_in_the_library():
    air = _entry('Air/a.mp3', 100)
    air_two = _entry('Air/b.mp3', 50)
    moved = _entry('Elsewhere/c.mp3', 30, 'Portishead')
    old = _entry('Old/d.mp3', 999, 'Old')
    owned = [
        _owned(air, NOW - timedelta(days=1)),
        _owned(air_two, NOW - timedelta(days=2)),
        # Its key went stale: found by its path.
        _owned(moved, NOW - timedelta(days=3), content_key='stale'),
        _owned(old, NOW - timedelta(days=40)),
        # Deleted since: no library row.
        _owned(_entry('Gone.mp3', 7), NOW),
        {'content_key': 'x', 'added_at': 'not a date', 'stored_path': ''},
    ]
    period = period_for(30, 0, NOW)

    songs = owned_songs(owned, [air, air_two, moved, old], period)
    summary = download_summary(songs)

    assert summary['songs'] == 3
    assert summary['bytes'] == 180
    assert summary['top_artists'] == [
        {'name': 'Air', 'songs': 2, 'bytes': 150},
        {'name': 'Portishead', 'songs': 1, 'bytes': 30},
    ]
    assert len(owned_songs(owned, [air, old], period_for(0, 0, NOW))) == 2


# ── The endpoints ──────────────────────────────────────────────────────


def _request(user_id: int, body: Any = None, admin: bool = False) -> Request:
    role = 'admin' if admin else 'user'
    scope: dict[str, Any] = {
        'type': 'http',
        'headers': [],
        'query_string': b'',
        'state': {
            'principal': Principal(
                'device', 'client', '', user_id, f'u{user_id}', role
            )
        },
    }
    raw = json.dumps(body).encode() if body is not None else b''

    async def receive() -> dict[str, Any]:
        return {'type': 'http.request', 'body': raw, 'more_body': False}

    return Request(scope, receive)


def _status(call) -> int:
    with pytest.raises(HTTPException) as error:
        call()
    return error.value.status_code


@pytest.fixture
def stores(tmp_path, monkeypatch):
    db = tmp_path / 'lib.db'
    found = SimpleNamespace(
        history=PlayHistory(db), discover=DiscoverStore(db), library={}
    )
    monkeypatch.setattr(app_state.state, 'play_history', found.history)
    monkeypatch.setattr(app_state.state, 'discover', found.discover)
    monkeypatch.setattr(app_state.state, 'library_sync', None)
    monkeypatch.setattr(app_state.state, 'track_owners', None)
    monkeypatch.setattr(
        listens,
        'list_entries_for_stored_paths',
        lambda _ctx, paths: [
            found.library[p] for p in paths if p in found.library
        ],
    )
    monkeypatch.setattr(app_state, 'library_context', lambda: None)
    return found


def _listen(user_id: int, **body: Any) -> dict[str, Any]:
    return asyncio.run(
        discover_routes.record_listen_endpoint(_request(user_id, body))
    )


def _stream(user_id: int, **body: Any) -> dict[str, Any]:
    return asyncio.run(
        stats_routes.record_stream_listen(_request(user_id, body))
    )


def _stats(user_id: int, days: str = '30', tz: str = '0') -> dict[str, Any]:
    return asyncio.run(
        stats_routes.get_stats(_request(user_id), days=days, tz=tz)
    )


def test_an_old_listen_report_still_counts_for_discover_and_stats(stores):
    row = _listen(ANA, artist='Air')

    assert row['name'] == 'Air'
    assert row['plays'] == 1
    assert set(row) == {'name', 'plays', 'last_played'}
    summary = stores.history.summary(ANA)
    assert summary['plays'] == 1
    assert summary['top_artists'][0]['name'] == 'Air'
    assert summary['top_tracks'] == []


def test_a_library_file_is_described_by_the_library(stores):
    stores.library['Air/Moon Safari/Playground Love.mp3'] = {
        'file': 'Air/Moon Safari/Playground Love.mp3',
        'title': 'Playground Love',
        'album': 'Moon Safari',
        'genre': 'Electronic',
        'duration': 213.5,
    }

    _listen(
        ANA,
        artist='Air',
        title='Wrong title',
        duration=1,
        file='Air/Moon Safari/Playground Love.mp3',
    )

    track = stores.history.summary(ANA)['top_tracks'][0]
    assert (track['title'], track['album']) == (
        'Playground Love',
        'Moon Safari',
    )
    assert stores.history.summary(ANA)['genres'][0]['name'] == 'Electronic'
    assert stores.history.summary(ANA)['seconds'] == 214


def test_an_app_track_id_is_described_by_the_library(stores, monkeypatch):
    rows = {
        't1': {
            'album_artist': 'Portishead',
            'title': 'Roads',
            'album': 'Dummy',
            'genre': 'Trip Hop',
            'duration': 305.0,
        }
    }
    monkeypatch.setattr(
        app_state.state, 'library_sync', SimpleNamespace(row_for=rows.get)
    )

    first = _listen(ANA, track_id='t1', play_id='abc')
    again = _listen(ANA, track_id='t1', play_id='abc')

    assert first['name'] == 'Portishead'
    assert again['plays'] == 1
    summary = stores.history.summary(ANA)
    assert summary['plays'] == 1
    assert summary['top_tracks'][0]['title'] == 'Roads'
    assert summary['genres'][0]['name'] == 'Trip Hop'


def test_a_report_with_bad_song_fields_still_counts(stores):
    row = _listen(ANA, artist='Air', title=['x'], duration='long', file=7)

    assert row['plays'] == 1
    summary = stores.history.summary(ANA)
    assert summary['plays'] == 1
    assert summary['seconds'] == 0
    assert summary['top_tracks'] == []


def test_discover_counts_are_unchanged(stores):
    _listen(ANA, artist='Air', title='Playground Love', duration=213)
    _listen(ANA, artist='Air', play_id='p1')
    _listen(ANA, artist='Air', play_id='p1')
    _stream(ANA, artist='Massive Attack', title='Teardrop', duration=330)

    assert stores.discover.listens(ANA)[0]['plays'] == 2
    assert [row['name'] for row in stores.discover.listens(ANA)] == ['Air']
    assert stores.history.summary(ANA)['plays'] == 3
    with pytest.raises(HTTPException) as error:
        _listen(ANA, artist=' ')
    assert error.value.status_code == 400
    assert stores.history.summary(ANA)['plays'] == 3


def test_a_listen_without_an_account_isnt_kept(stores):
    _listen(0, artist='Air')

    assert stores.discover.listens()[0]['plays'] == 1
    assert stores.history.summary(0)['plays'] == 0


def test_a_streamed_song_goes_to_the_play_history_only(stores):
    played = (NOW - timedelta(days=1)).isoformat()

    assert _stream(
        ANA,
        artist='Massive Attack',
        title='Teardrop',
        album='Mezzanine',
        duration=330.4,
        played_at=played,
        play_id='s1',
    ) == {'recorded': True}
    assert _stream(
        ANA, artist='Massive Attack', title='Teardrop', play_id='s1'
    ) == {'recorded': False}

    summary = stores.history.summary(ANA)
    assert summary['plays'] == 1
    assert summary['seconds'] == 330
    assert summary['top_albums'][0]['name'] == 'Mezzanine'
    assert stores.history.first_played(ANA) == stamp(NOW - timedelta(days=1))
    assert stores.discover.listens(ANA) == []


@pytest.mark.parametrize(
    'body',
    [
        {'title': 'Teardrop'},
        {'artist': 'Massive Attack'},
        {'artist': 'Massive Attack', 'title': '  '},
        {'artist': 7, 'title': 'Teardrop'},
        {'artist': 'MA', 'title': 'Teardrop', 'album': ['x']},
        {'artist': 'MA', 'title': 'Teardrop', 'duration': '330'},
        {'artist': 'MA', 'title': 'Teardrop', 'duration': -1},
        {'artist': 'MA', 'title': 'Teardrop', 'play_id': {'a': 1}},
        {'artist': '???', 'title': 'Teardrop'},
    ],
)
def test_a_streamed_song_report_is_checked(stores, body):
    assert _status(lambda: _stream(ANA, **body)) == 400
    assert stores.history.summary(ANA)['plays'] == 0


def test_stats_need_an_account_and_a_known_period(stores):
    assert _status(lambda: _stats(0)) == 401
    assert _status(lambda: _stream(0, artist='A', title='B')) == 401
    assert (
        _status(lambda: asyncio.run(stats_routes.clear_stats(_request(0))))
        == 401
    )
    assert _status(lambda: _stats(ANA, days='14')) == 400
    assert _status(lambda: _stats(ANA, days='all')) == 400
    assert _status(lambda: _stats(ANA, tz='9999')) == 400


def test_the_stats_of_an_account(stores, monkeypatch):
    stores.history.record(
        ANA,
        _play('Air', 'Playground Love', seconds=200, genre='Electronic'),
        datetime.now(timezone.utc),
    )
    stores.history.record(BO, _play('Bo', 'Song'), datetime.now(timezone.utc))
    entry = _entry('Air/a.mp3', 4096)
    owners = SimpleNamespace(
        owned_rows=lambda uid: (
            [_owned(entry, datetime.now(timezone.utc))] if uid == ANA else []
        )
    )
    monkeypatch.setattr(app_state.state, 'track_owners', owners)
    monkeypatch.setattr(stats_routes, 'listing_for_request', lambda _: [entry])

    report = _stats(ANA, days='7', tz='60')

    assert set(report) == {
        'days',
        'from',
        'to',
        'unit',
        'tracked_since',
        'years',
        'listening',
        'downloads',
        'series',
    }
    assert report['days'] == 7
    assert report['years'] == [
        (datetime.now(timezone.utc) + timedelta(hours=1)).year
    ]
    assert report['listening']['plays'] == 1
    assert report['listening']['top_artists'][0]['name'] == 'Air'
    assert report['downloads']['songs'] == 1
    assert report['downloads']['bytes'] == 4096
    assert len(report['series']) == 7
    assert report['series'][-1]['plays'] == 1
    assert report['series'][-1]['songs'] == 1
    # Private, admins included: Bo's own page has none of Ana's.
    assert _stats(BO)['listening']['top_artists'][0]['name'] == 'Bo'
    assert _stats(BO)['downloads']['songs'] == 0
    assert _stats(ANA, days='0')['days'] == 0


def test_clearing_statistics_keeps_discovers_listens(stores):
    _listen(ANA, artist='Air', title='Playground Love')
    _listen(BO, artist='Air', title='Playground Love')

    cleared = asyncio.run(stats_routes.clear_stats(_request(ANA, admin=True)))

    assert cleared == {'cleared': 1}
    assert stores.history.summary(ANA)['plays'] == 0
    assert stores.history.summary(BO)['plays'] == 1
    assert stores.discover.listens(ANA)[0]['plays'] == 1


def test_deleting_an_account_forgets_its_plays(stores, monkeypatch):
    for name in (
        'track_owners',
        'storage_quotas',
        'likes',
        'manual_playlist_owners',
        'playlist_shares',
        'saved_links',
        'podcasts',
        'discover',
        'traffic',
        'monitor_db',
    ):
        monkeypatch.setattr(app_state.state, name, None)
    stores.history.record(ANA, _play(), NOW)
    stores.history.record(BO, _play(), NOW)

    account_routes._forget_user_library(ANA)

    assert stores.history.summary(ANA)['plays'] == 0
    assert stores.history.summary(BO)['plays'] == 1


# ── Through the real app: sign-in, privacy and downloads ───────────────

#: One 32 kbps MPEG-1 Layer III frame header (104-byte frames).
_FRAME_HEADER = b'\xff\xfb\x10\x64'


def _write_mp3(path: Path, title: str, artist: str, genre: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tags = ID3()
    tags.add(TIT2(encoding=3, text=[title]))
    tags.add(TPE1(encoding=3, text=[artist]))
    tags.add(TALB(encoding=3, text=['Moon Safari']))
    tags.add(TCON(encoding=3, text=[genre]))
    tags.save(path)
    payload = (hashlib.sha256(path.name.encode()).digest() * 4)[:100]
    with path.open('ab') as stream:
        stream.write((_FRAME_HEADER + payload) * 400)


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>')
    downloads = tmp_path / 'downloads'
    downloads.mkdir()
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', downloads)
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path / 'data')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    for name in (
        'auth',
        'activity',
        'identity',
        'downloader',
        'settings',
        'track_index',
        'track_owners',
        'library_sync',
        'playlist_catalog',
        'playlist_shares',
        'library_visibility',
        'discover',
        'play_history',
    ):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name, None)
        )
    (tmp_path / 'data').mkdir()
    app = web_app.build_app()
    web_app._open_library_stores(tmp_path / 'data' / 'downtify_monitor.db')
    admin = TestClient(app, base_url='http://testserver')
    assert _sign_in(admin, 'admin', 'downtify').status_code == 200
    created = admin.post(
        '/api/users', json={'username': 'ana', 'password': 'password-2'}
    )
    assert created.status_code == 200
    ana = TestClient(app, base_url='http://testserver')
    assert _sign_in(ana, 'ana', 'password-2').status_code == 200
    return SimpleNamespace(
        admin=admin,
        ana=ana,
        ana_id=created.json()['id'],
        anonymous=TestClient(app, base_url='http://testserver'),
        downloads=downloads,
    )


def _sign_in(client: TestClient, username: str, password: str) -> Any:
    return client.post(
        '/api/auth/login', json={'username': username, 'password': password}
    )


def test_an_account_sees_its_own_listening_and_downloads(accounts):
    song = accounts.downloads / 'Air - Playground Love.mp3'
    _write_mp3(song, 'Playground Love', 'Air', 'Electronic')
    owners = app_state.state.track_owners
    assert owners is not None
    owners.add(
        entry_content_key({'file': song.name, 'size': song.stat().st_size}),
        accounts.ana_id,
        song.name,
    )

    assert accounts.anonymous.get('/api/stats').status_code == 401
    counted = accounts.ana.post(
        '/api/discover/listens',
        json={'artist': 'Air', 'file': song.name, 'duration': 3},
    )
    assert counted.status_code == 200
    streamed = accounts.ana.post(
        '/api/stats/listens',
        json={'artist': 'Massive Attack', 'title': 'Teardrop'},
    )
    assert streamed.json() == {'recorded': True}

    stats = accounts.ana.get('/api/stats', params={'days': 7}).json()

    listening = stats['listening']
    assert listening['plays'] == 2
    assert {t['title'] for t in listening['top_tracks']} == {
        'Playground Love',
        'Teardrop',
    }
    # The file's own tags and length, not what the report said.
    assert listening['genres'] == [
        {'name': 'Electronic', 'plays': 1, 'seconds': 10}
    ]
    assert stats['downloads']['songs'] == 1
    assert stats['downloads']['top_artists'][0]['name'] == 'Air'
    assert stats['tracked_since']
    # The admin has stats of their own, and none of Ana's.
    mine = accounts.admin.get('/api/stats', params={'days': 0}).json()
    assert mine['listening']['plays'] == 0
    assert mine['downloads']['songs'] == 0
    assert mine['tracked_since'] is None
    assert accounts.ana.get('/api/stats?days=12').status_code == 400
    cleared = accounts.ana.delete('/api/stats/listens')
    assert cleared.json() == {'cleared': 2}
    after = accounts.ana.get('/api/stats').json()
    assert after['listening']['plays'] == 0
    assert after['downloads']['songs'] == 1
