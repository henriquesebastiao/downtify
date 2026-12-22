"""Your year in music: one calendar year of an account's plays (#769).

The year's queries on the play history (``downtify/player/play_history.py``)
on SQLite and, with ``TEST_DATABASE_URL``, PostgreSQL; the year itself
and what the page shows (``downtify/player/year_recap.py``); the endpoint
(``GET /api/stats/year`` in ``downtify/web/routes/stats.py``), and the
whole thing through sign-in. Offline.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from starlette.testclient import TestClient

from downtify.auth.core import Principal
from downtify.core import paths as core_paths
from downtify.core.db.core import Connection
from downtify.player.account_stats import clean_year, year_period
from downtify.player.play_history import PlayHistory, play_row, stamp
from downtify.player.year_recap import (
    YEAR_TOP,
    attach_covers,
    busiest_day,
    longest_streak,
    recap,
)
from downtify.services import state as app_state
from downtify.web import app as web_app
from downtify.web.routes import stats as stats_routes

ANA = 2
BO = 3
#: Long after 2026, so every year in these tests is over.
LATER = datetime(2028, 3, 1, 12, 0, tzinfo=timezone.utc)


def _at(text: str) -> datetime:
    """A UTC moment from ``'2026-12-31 23:30'``."""

    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def _play(artist: str = 'Air', title: str = 'Playground Love', **kw: Any):
    kw.setdefault('seconds', 200)
    return play_row(artist=artist, title=title, **kw)


def _played(store: PlayHistory, when: str, *args: Any, **kw: Any) -> None:
    user = kw.pop('user', ANA)
    store.record(user, _play(*args, **kw), _at(when))


def _year(
    store: PlayHistory,
    year: int = 2026,
    offset: int = 0,
    now: datetime = LATER,
    user: int = ANA,
) -> dict[str, Any]:
    return recap(store, user, year, offset, now)


# ── What a year covers ─────────────────────────────────────────────────


def test_a_year_is_1_january_to_31_december_in_the_viewers_days():
    utc = year_period(2026, 0, LATER)
    east = year_period(2026, 60, LATER)
    west = year_period(2026, -300, LATER)

    assert (utc.first, utc.last) == (date(2026, 1, 1), date(2026, 12, 31))
    assert (utc.since, utc.until) == (
        '2026-01-01T00:00:00+00:00',
        '2027-01-01T00:00:00+00:00',
    )
    assert (east.since, east.until) == (
        '2025-12-31T23:00:00+00:00',
        '2026-12-31T23:00:00+00:00',
    )
    assert west.since == '2026-01-01T05:00:00+00:00'
    assert utc.days == 365


def test_the_current_year_runs_to_today():
    now = _at('2026-06-15 23:30')

    period = year_period(2026, 60, now)

    # 00:30 on 16 June for the viewer: today is the 16th.
    assert (period.first, period.last) == (date(2026, 1, 1), date(2026, 6, 16))
    assert period.until == '2026-06-16T23:00:00+00:00'
    assert period.days == 167


@pytest.mark.parametrize('value', [2000, '2026', 2029])
def test_the_years_one_may_ask_for(value):
    assert clean_year(value, LATER) == int(value)


@pytest.mark.parametrize('value', [1999, 2030, 'last', None, True, '20.5'])
def test_other_years_are_refused(value):
    with pytest.raises(ValueError, match='year'):
        clean_year(value, LATER)


# ── The year's plays, on SQLite and PostgreSQL ─────────────────────────


def test_new_years_eve_counts_in_the_viewers_own_year(backend_db):
    store = PlayHistory(backend_db)
    _played(store, '2025-12-31 22:30', 'Before')  # 23:30 in UTC+1
    _played(store, '2025-12-31 23:30', 'Turn')  # 00:30 on 1 Jan in UTC+1
    _played(store, '2026-12-31 22:30', 'Eve')  # 23:30 on 31 Dec in UTC+1
    _played(store, '2026-12-31 23:30', 'After')  # 2027 already in UTC+1
    _played(store, '2027-01-01 03:00', 'Late')  # still 2026 in UTC-5

    east = _year(store, offset=60)
    utc = _year(store)
    west = _year(store, offset=-300)

    def names(report: dict[str, Any]) -> set[str]:
        return {row['name'] for row in report['top_artists']}

    assert names(east) == {'Turn', 'Eve'}
    assert east['months'][0]['plays'] == 1
    assert east['months'][11]['plays'] == 1
    assert names(utc) == {'Eve', 'After'}
    assert names(west) == {'Eve', 'After', 'Late'}
    assert _year(store, 2025, offset=60)['totals']['plays'] == 1
    assert _year(store, 2027, offset=60)['totals']['plays'] == 2
    assert store.play_years(ANA, 60) == [2025, 2026, 2027]
    assert store.play_years(ANA, 0) == [2025, 2026, 2027]
    assert store.play_years(ANA, -300) == [2025, 2026]
    assert store.play_years(ANA, 14 * 60) == [2026, 2027]


def test_the_current_year_counts_up_to_now(backend_db):
    store = PlayHistory(backend_db)
    now = _at('2026-06-15 12:00')
    _played(store, '2026-03-01 10:00', 'Air')
    _played(store, '2026-06-15 11:59', 'Air')

    report = _year(store, now=now)

    assert (report['from'], report['to']) == ('2026-01-01', '2026-06-15')
    assert report['totals']['plays'] == 2
    assert report['months'][5]['plays'] == 1
    assert len(report['months']) == 12


def test_a_half_hour_offset_counts_each_play_on_its_own_day(backend_db):
    store = PlayHistory(backend_db)
    # 00:10 on 1 February in UTC+5:30, though it's still January in UTC.
    _played(store, '2026-01-31 18:40', 'Air')
    _played(store, '2026-01-31 18:20', 'Air')  # 23:50 on 31 January

    report = _year(store, offset=330)

    assert [m['plays'] for m in report['months'][:2]] == [1, 1]
    assert report['streak'] == {
        'days': 2,
        'first': '2026-01-31',
        'last': '2026-02-01',
    }


def test_the_years_totals_and_top_lists(backend_db):
    store = PlayHistory(backend_db)
    # One song, album and artist, however each play spelled it.
    for day, artist, title, album in (
        ('01', 'Daft Punk', 'One More Time', 'Discovery'),
        ('02', 'daft punk', 'One More Time (Remastered 2021)', 'Discovery'),
        ('03', 'Daft Punk', 'One More Time (feat. X)', 'Discovery (Deluxe)'),
    ):
        _played(
            store,
            f'2026-02-{day} 10:00',
            artist,
            title,
            album=album,
            seconds=300,
        )
    for n in range(7):
        for _ in range(n + 1):
            _played(store, '2026-04-01 10:00', f'Artist {n}', f'Song {n}')
    _played(store, '2025-12-01 10:00', 'Daft Punk', 'Aerodynamic')

    report = _year(store)

    assert report['totals'] == {
        'plays': 31,
        'seconds': 28 * 200 + 3 * 300,
        'songs': 8,
        'artists': 8,
        'albums': 1,
    }
    assert [(a['name'], a['plays']) for a in report['top_artists']] == [
        ('Artist 6', 7),
        ('Artist 5', 6),
        ('Artist 4', 5),
        ('Artist 3', 4),
        # The same spelling Stats shows: the largest one, byte by byte.
        ('daft punk', 3),
    ]
    assert len(report['top_songs']) == YEAR_TOP
    assert report['top_songs'][-1]['plays'] == 3
    assert report['top_songs'][-1]['title'].startswith('One More Time')
    assert [a['plays'] for a in report['top_albums']] == [3]
    assert report['top_albums'][0]['name'].startswith('Discovery')


def test_months_the_busiest_day_and_the_longest_streak(backend_db):
    store = PlayHistory(backend_db)
    # Four days in a row across the end of January...
    for day in ('01-30', '01-31', '02-01', '02-02'):
        _played(store, f'2026-{day} 20:00')
    # ...and a busier day after a gap, then another lone day.
    for hour in range(10, 15):
        _played(store, f'2026-03-10 {hour}:00', seconds=100)
    _played(store, '2026-03-12 09:00')
    _played(store, '2026-05-01 09:00', seconds=600)

    report = _year(store)

    assert [m['plays'] for m in report['months']] == [
        2,
        2,
        6,
        0,
        1,
        *[0] * 7,
    ]
    assert report['months'][2] == {'month': 3, 'plays': 6, 'seconds': 700}
    assert report['busiest_day'] == {
        'date': '2026-03-10',
        'plays': 5,
        'seconds': 500,
    }
    assert report['streak'] == {
        'days': 4,
        'first': '2026-01-30',
        'last': '2026-02-02',
    }


def test_a_streak_needs_consecutive_days():
    def days(*texts: str) -> dict[date, dict[str, int]]:
        return {
            date.fromisoformat(text): {'plays': 1, 'seconds': 0}
            for text in texts
        }

    assert longest_streak({}) is None
    assert longest_streak(days('2026-05-05')) == {
        'days': 1,
        'first': '2026-05-05',
        'last': '2026-05-05',
    }
    # Two runs of two: the earlier one. A day without plays breaks it.
    assert longest_streak(
        days('2026-05-01', '2026-05-02', '2026-05-04', '2026-05-05')
    ) == {'days': 2, 'first': '2026-05-01', 'last': '2026-05-02'}
    assert longest_streak({
        date(2026, 5, 1): {'plays': 1, 'seconds': 0},
        date(2026, 5, 2): {'plays': 0, 'seconds': 0},
        date(2026, 5, 3): {'plays': 1, 'seconds': 0},
    }) == {'days': 1, 'first': '2026-05-01', 'last': '2026-05-01'}
    assert longest_streak(
        days('2025-12-30', '2025-12-31', '2026-01-01', '2026-03-01')
    ) == {'days': 3, 'first': '2025-12-30', 'last': '2026-01-01'}


def test_the_busiest_day_breaks_ties_by_time_then_date():
    assert busiest_day({}) is None
    tied = {
        date(2026, 4, 2): {'plays': 3, 'seconds': 100},
        date(2026, 4, 1): {'plays': 3, 'seconds': 100},
        date(2026, 4, 3): {'plays': 3, 'seconds': 50},
    }
    assert busiest_day(tied)['date'] == '2026-04-01'
    tied[date(2026, 4, 3)]['seconds'] = 900
    assert busiest_day(tied)['date'] == '2026-04-03'


def test_the_first_song_of_the_year(backend_db):
    store = PlayHistory(backend_db)
    _played(store, '2025-12-31 23:50', 'Old', 'Last of 2025')
    _played(store, '2026-01-02 09:00', 'Air', 'Sexy Boy', album='Moon Safari')
    # Reported later (an app back online), but played first.
    _played(store, '2026-01-01 08:00', 'Moby', 'Porcelain', album='Play')

    report = _year(store)

    assert report['first_song'] == {
        'title': 'Porcelain',
        'artist': 'Moby',
        'album': 'Play',
        'played_at': stamp(_at('2026-01-01 08:00')),
        'date': '2026-01-01',
    }
    # In UTC+1 the play at 23:50 UTC is the first of 2026.
    assert _year(store, offset=60)['first_song']['title'] == 'Last of 2025'
    assert _year(store, offset=60)['first_song']['date'] == '2026-01-01'


def test_new_artists_are_first_played_ever_that_year(backend_db):
    store = PlayHistory(backend_db)
    _played(store, '2025-06-01 10:00', 'Air')
    _played(store, '2026-02-01 10:00', 'air')  # known since 2025
    for day in (3, 4, 5):
        _played(store, f'2026-03-0{day} 10:00', 'Portishead', 'Roads')
    _played(store, '2026-11-30 10:00', 'Moby', 'Porcelain')
    _played(store, '2027-01-10 10:00', 'Burial', 'Archangel')
    _played(store, '2027-01-11 10:00', 'Portishead', 'Glory Box')
    # Another account's first plays change nothing here.
    _played(store, '2024-01-01 10:00', 'Moby', 'Porcelain', user=BO)

    report = _year(store)

    assert report['new_artists']['count'] == 2
    assert [(a['name'], a['plays']) for a in report['new_artists']['top']] == [
        ('Portishead', 3),
        ('Moby', 1),
    ]
    assert _year(store, 2025)['new_artists']['count'] == 1
    later = _year(store, 2027)['new_artists']
    assert [a['name'] for a in later['top']] == ['Burial']
    assert later['count'] == 1


def test_since_says_when_the_history_starts_inside_the_year(backend_db):
    store = PlayHistory(backend_db)
    _played(store, '2026-03-14 10:00')
    _played(store, '2027-02-01 10:00')

    assert _year(store)['since'] == '2026-03-14'
    assert _year(store, 2027)['since'] is None
    assert _year(store, 2025)['since'] is None
    # A history that starts on 1 January covers the whole year.
    other = PlayHistory(backend_db)
    other.record(BO, _play(), _at('2026-01-01 00:10'))
    assert _year(other, user=BO)['since'] is None


def test_an_empty_year(backend_db):
    store = PlayHistory(backend_db)
    _played(store, '2024-05-01 10:00')
    _played(store, '2026-05-01 10:00')

    report = _year(store, 2025)

    assert report['years'] == [2024, 2026]
    assert report['totals'] == {
        'plays': 0,
        'seconds': 0,
        'songs': 0,
        'artists': 0,
        'albums': 0,
    }
    assert report['top_artists'] == report['top_songs'] == []
    assert report['top_albums'] == report['genres'] == []
    assert report['months'] == [
        {'month': month, 'plays': 0, 'seconds': 0} for month in range(1, 13)
    ]
    assert report['busiest_day'] is None
    assert report['first_song'] is None
    assert report['streak'] is None
    assert report['new_artists'] == {'count': 0, 'top': []}
    assert report['since'] is None
    nobody = _year(PlayHistory(backend_db), user=99)
    assert nobody['years'] == []
    assert nobody['totals']['plays'] == 0


def test_another_accounts_plays_never_show(backend_db):
    store = PlayHistory(backend_db)
    _played(store, '2026-04-01 10:00', 'Air')
    _played(store, '2026-04-01 10:00', 'Secret', user=BO)
    _played(store, '2025-04-01 10:00', 'Older secret', user=BO)

    report = _year(store)

    assert [a['name'] for a in report['top_artists']] == ['Air']
    assert report['years'] == [2026]
    assert report['new_artists']['count'] == 1
    assert report['totals']['plays'] == 1
    assert _year(store, user=BO)['top_artists'][0]['name'] == 'Secret'


def test_genres_come_from_the_years_plays(backend_db):
    store = PlayHistory(backend_db)
    _played(store, '2026-04-01 10:00', genre='Trip Hop')
    _played(store, '2026-04-02 10:00', genre='trip hop')
    _played(store, '2026-04-03 10:00', genre='House')
    _played(store, '2026-04-04 10:00', genre='')
    _played(store, '2025-04-01 10:00', genre='Jazz')

    report = _year(store)

    assert [(g['name'], g['plays']) for g in report['genres']] == [
        ('Trip Hop', 2),
        ('House', 1),
    ]
    assert report['no_genre']['plays'] == 1


def test_a_full_year_is_a_fixed_number_of_queries(backend_db, monkeypatch):
    store = PlayHistory(backend_db)
    start = _at('2026-01-01 08:00')
    with backend_db.connect():
        for n in range(3000):
            store.record(
                ANA,
                _play(f'Artist {n % 40}', f'Song {n % 300}', seconds=180),
                start + timedelta(hours=n * 2.9),
                f'p{n}',
            )
    queries = []
    real = Connection.execute

    def counting(self, sql, params=()):
        queries.append(sql)
        return real(self, sql, params)

    monkeypatch.setattr(Connection, 'execute', counting)

    report = _year(store)

    assert len(queries) == 11
    assert (
        sum(m['plays'] for m in report['months']) == report['totals']['plays']
    )
    assert report['totals']['plays'] == 3000
    assert report['new_artists']['count'] == 40


# ── Covers, from the library ───────────────────────────────────────────


def _entry(
    file: str, artist: str, title: str, album: str = '', cover: bool = True
) -> dict[str, Any]:
    return {
        'file': file,
        'artist': artist,
        'album_artist': artist,
        'title': title,
        'album': album,
        'has_cover': cover,
    }


def test_covers_are_library_files_of_the_same_song_album_or_artist():
    report = {
        'top_artists': [{'name': 'Daft Punk'}, {'name': 'Moby'}],
        'top_songs': [
            {'title': 'One More Time (Remastered)', 'artist': 'daft punk'},
            {'title': 'Porcelain', 'artist': 'Moby'},
        ],
        'top_albums': [
            {'name': 'Discovery (Deluxe Edition)', 'artist': 'Daft Punk'}
        ],
        'first_song': {'title': 'Porcelain', 'artist': 'Moby'},
        'new_artists': {'count': 1, 'top': [{'name': 'Burial'}]},
    }
    entries = [
        _entry('dp/aero.mp3', 'Daft Punk', 'Aerodynamic', 'Discovery'),
        _entry('dp/omt.mp3', 'Daft Punk', 'One More Time', 'Discovery'),
        # No cover in the file: nothing to show.
        _entry('moby/porcelain.mp3', 'Moby', 'Porcelain', 'Play', False),
        _entry('other.mp3', 'Someone Else', 'One More Time', 'Discovery'),
    ]

    attach_covers(report, entries)

    assert [a['cover_file'] for a in report['top_artists']] == [
        'dp/aero.mp3',
        None,
    ]
    assert [s['cover_file'] for s in report['top_songs']] == [
        'dp/omt.mp3',
        None,
    ]
    assert report['top_albums'][0]['cover_file'] == 'dp/aero.mp3'
    assert report['first_song']['cover_file'] is None
    assert report['new_artists']['top'][0]['cover_file'] is None


# ── The endpoint ───────────────────────────────────────────────────────


def _request(user_id: int, admin: bool = False) -> Request:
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

    async def receive() -> dict[str, Any]:
        return {'type': 'http.request', 'body': b'', 'more_body': False}

    return Request(scope, receive)


@pytest.fixture
def history(tmp_path, monkeypatch):
    store = PlayHistory(tmp_path / 'lib.db')
    monkeypatch.setattr(app_state.state, 'play_history', store)
    entries: list[dict[str, Any]] = []
    monkeypatch.setattr(
        stats_routes, 'entries_for_request', lambda _request: entries
    )
    return SimpleNamespace(store=store, entries=entries)


def _get(user_id: int, year: str = '', tz: str = '0') -> dict[str, Any]:
    return asyncio.run(
        stats_routes.get_year(_request(user_id), year=year, tz=tz)
    )


def _status(user_id: int, **kw: str) -> int:
    with pytest.raises(HTTPException) as error:
        _get(user_id, **kw)
    return error.value.status_code


def test_the_year_endpoint_checks_what_it_is_asked(history):
    latest = datetime.now(timezone.utc).year + 1

    assert _status(0, year='2026') == 401
    for year in ('1999', str(latest + 1), 'last', '2026.5'):
        assert _status(ANA, year=year) == 400
    assert _status(ANA, year='2026', tz='9999') == 400
    assert _get(ANA, year=str(latest))['year'] == latest


def test_the_year_endpoint_answers_for_the_caller_only(history):
    now = datetime.now(timezone.utc)
    history.store.record(ANA, _play('Air', album='Moon Safari'), now)
    history.store.record(BO, _play('Secret'), now)
    history.entries.append(
        _entry('air.mp3', 'Air', 'Playground Love', 'Moon Safari')
    )

    report = _get(ANA)

    assert set(report) == {
        'year',
        'from',
        'to',
        'years',
        'since',
        'totals',
        'top_artists',
        'top_songs',
        'top_albums',
        'genres',
        'other_genres',
        'no_genre',
        'months',
        'busiest_day',
        'first_song',
        'new_artists',
        'streak',
        'active_days',
        'hours',
        'weekdays',
        'on_repeat',
    }
    assert report['year'] == now.year
    assert report['to'] == now.date().isoformat()
    assert [a['name'] for a in report['top_artists']] == ['Air']
    assert report['top_artists'][0]['cover_file'] == 'air.mp3'
    assert report['top_songs'][0]['cover_file'] == 'air.mp3'
    assert report['top_albums'][0]['cover_file'] == 'air.mp3'
    assert report['streak']['days'] == 1
    mine = asyncio.run(
        stats_routes.get_year(
            _request(BO, admin=True), year=str(now.year), tz='0'
        )
    )
    assert [a['name'] for a in mine['top_artists']] == ['Secret']
    assert _get(ANA, year=str(now.year - 1))['totals']['plays'] == 0


# ── Through the real app ───────────────────────────────────────────────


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
    login = {'username': 'admin', 'password': 'downtify'}
    assert admin.post('/api/auth/login', json=login).status_code == 200
    created = admin.post(
        '/api/users', json={'username': 'ana', 'password': 'password-2'}
    )
    assert created.status_code == 200
    ana = TestClient(app, base_url='http://testserver')
    login = {'username': 'ana', 'password': 'password-2'}
    assert ana.post('/api/auth/login', json=login).status_code == 200
    return SimpleNamespace(
        admin=admin,
        ana=ana,
        anonymous=TestClient(app, base_url='http://testserver'),
    )


def test_a_year_in_music_through_sign_in(accounts):
    last_year = datetime.now(timezone.utc).year - 1
    for n, day in enumerate(('03-01', '03-02', '03-02', '07-04')):
        sent = accounts.ana.post(
            '/api/stats/listens',
            json={
                'artist': 'Massive Attack',
                'title': 'Teardrop' if n else 'Angel',
                'album': 'Mezzanine',
                'duration': 330,
                'played_at': f'{last_year}-{day}T20:00:00Z',
                'play_id': f'p{n}',
            },
        )
        assert sent.json() == {'recorded': True}

    assert accounts.anonymous.get('/api/stats/year').status_code == 401
    year = accounts.ana.get(
        '/api/stats/year', params={'year': last_year, 'tz': 60}
    ).json()

    assert year['totals']['plays'] == 4
    assert year['totals']['seconds'] == 4 * 330
    assert year['top_songs'][0]['title'] == 'Teardrop'
    assert year['busiest_day'] == {
        'date': f'{last_year}-03-02',
        'plays': 2,
        'seconds': 660,
    }
    assert year['first_song']['title'] == 'Angel'
    assert year['streak']['days'] == 2
    assert year['since'] == f'{last_year}-03-01'
    assert year['years'] == [last_year]
    stats = accounts.ana.get('/api/stats', params={'days': 0}).json()
    assert stats['years'] == [last_year]
    # The admin has a year of their own, and none of Ana's plays.
    mine = accounts.admin.get(
        '/api/stats/year', params={'year': last_year}
    ).json()
    assert mine['totals']['plays'] == 0
    assert mine['years'] == []
    bad = accounts.ana.get('/api/stats/year', params={'year': 1990})
    assert bad.status_code == 400
