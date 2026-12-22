"""The Monitor page's Calendar tab (GET /api/monitor/calendar): what the
watched artists released and have announced, by date.

All offline: the library is faked, the catalogues are written straight
into a real monitor database.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from downtify.auth import core as auth_core
from downtify.monitor import artist_catalogue
from downtify.services import state as app_state
from downtify.web.routes import release_calendar
from tests.test_artist_wanted import (  # noqa: F401
    _add_release,
    _artist,
    _library,
    _release,
    _request,
    _songs,
    db,
)

TODAY = date.today()
SOON = (TODAY + timedelta(days=40)).isoformat()
LATELY = (TODAY - timedelta(days=3)).isoformat()


def _dated(album_id: str, name: str, day: str, artist='Drake', **extra):
    row = _release(album_id, name, artist)
    return {**row, 'release_date': day, 'source': 'musicbrainz', **extra}


def _ask(request, **params):
    params = {'start': None, 'end': None, **params}
    return asyncio.run(release_calendar.release_calendar(request, **params))


def _names(answer):
    return [r['name'] for r in answer['releases']]


# ── Which dates belong to which days ────────────────────────────────────


@pytest.mark.parametrize(
    ('day', 'listed'),
    [
        ('2026-12-01', True),
        ('2026-12-31', True),
        ('2026-11-30', False),
        ('2027-01-01', False),
        # Only the month is known: some day of it.
        ('2026-12', True),
        ('2027-01', False),
        # Only the year: listed while it is to come, never once it's over.
        ('2026', False),
        ('', False),
    ],
)
def test_a_months_releases(day, listed):
    row = {'release_date': day, 'state': 'missing'}
    found = artist_catalogue.released_between(
        [row], date(2026, 12, 1), date(2026, 12, 31), date(2026, 12, 22)
    )
    assert bool(found) is listed


def test_a_year_alone_is_listed_while_it_is_to_come():
    row = {'release_date': '2027', 'state': 'upcoming'}
    start = date(2026, 12, 1)
    listed = artist_catalogue.released_between
    assert listed([row], start, None, date(2026, 12, 22)) == [row]
    assert listed([row], start, None, date(2027, 1, 2)) == []


def test_guest_spots_are_left_out():
    row = {'release_date': '2026-12-04', 'state': 'not_own'}
    assert artist_catalogue.released_between([row], date(2026, 12, 1)) == []


# ── The answer ──────────────────────────────────────────────────────────


def test_what_came_out_and_what_is_coming(db, monkeypatch):  # noqa: F811
    _library(monkeypatch, *_songs('One'))
    drake = _artist(db, 'Drake')
    _add_release(db, drake, _dated('mb:1', 'Lately', LATELY), titles=['One'])
    _add_release(db, drake, _dated('mb:2', 'Soon', SOON))
    _add_release(db, drake, _dated('mb:3', 'Long ago', '2001-05-05'))
    _add_release(db, drake, _release('yt', 'No date'))
    _add_release(db, drake, _dated('mb:4', 'Live', SOON, kinds=['Live']))

    answer = _ask(_request(0, auth_core.ADMIN))

    assert _names(answer) == ['Lately', 'Live', 'Soon']
    lately, live, soon = answer['releases']
    assert lately['state'] == 'complete'
    assert (soon['state'], soon['wanted']) == ('upcoming', True)
    # A kind the watch doesn't download: listed, switched off.
    assert (live['state'], live['wanted']) == ('not_watched', False)
    assert soon['watch'] == {'id': drake.id, 'name': 'Drake'}
    assert answer['artists'] == 1
    assert answer['today'] == TODAY.isoformat()


def test_an_older_month_can_be_asked_for(db, monkeypatch):  # noqa: F811
    _library(monkeypatch)
    drake = _artist(db, 'Drake')
    _add_release(db, drake, _dated('mb:1', 'May', '2001-05-05'))
    _add_release(db, drake, _dated('mb:2', 'June', '2001-06-05'))
    admin = _request(0, auth_core.ADMIN)
    month = {'start': date(2001, 5, 1), 'end': date(2001, 5, 31)}
    assert _names(_ask(admin, **month)) == ['May']
    with pytest.raises(HTTPException) as caught:
        _ask(admin, start=date(2001, 5, 1), end=date(2001, 4, 1))
    assert caught.value.status_code == 400


def test_the_library_is_not_read_when_nothing_has_a_date(
    db,  # noqa: F811
    monkeypatch,
):
    def fail():
        raise AssertionError('read')

    monkeypatch.setattr(release_calendar.batch_jobs, 'library_songs', fail)
    drake = _artist(db, 'Drake')
    _add_release(db, drake, _dated('mb:1', 'Long ago', '2001-05-05'))
    assert _ask(_request(0, auth_core.ADMIN))['releases'] == []


def test_a_user_sees_their_own_and_an_admin_each_artist_once(
    db,  # noqa: F811
    monkeypatch,
):
    _library(monkeypatch)
    theirs = _artist(db, 'Drake', user_id=7)
    _add_release(db, theirs, _dated('mb:1', 'Soon', SOON))
    mine = db.add_playlist(
        'UCdrake2', 'Drake', 'https://x/d2', 60, 'artist', user_id=1
    )
    _add_release(db, mine, _dated('mb:1', 'Soon', SOON))
    other = _artist(db, 'Adele', user_id=8)
    _add_release(db, other, _dated('mb:9', '40', SOON, 'Adele'))

    admin = _ask(_request(1, auth_core.ADMIN))
    assert _names(admin) == ['40', 'Soon']
    assert admin['releases'][1]['watch']['id'] == mine.id
    user = _ask(_request(7, auth_core.USER))
    assert [r['watch']['id'] for r in user['releases']] == [theirs.id]
    assert user['artists'] == 1


def test_it_says_when_musicbrainz_is_off(db, monkeypatch):  # noqa: F811
    settings = {**app_state.state.settings, 'artist_watch_musicbrainz': False}
    monkeypatch.setattr(app_state.state, 'settings', settings)
    answer = _ask(_request(0, auth_core.ADMIN))
    assert answer['musicbrainz'] is False
    assert (answer['artists'], answer['releases']) == (0, [])


def test_it_opens_with_last_month():
    first = release_calendar._first_day
    assert first(date(2027, 1, 15)) == date(2026, 12, 1)
    assert first(date(2026, 3, 31)) == date(2026, 2, 1)
