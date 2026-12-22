"""Deezer closing its keyless public API (January 2027): Downtify tells
it apart from a hiccup, says so once and stops asking."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from downtify.integrations import navidrome_ratings
from downtify.metadata import deezer, deezer_access
from downtify.metadata.deezer_access import DeezerClosed
from downtify.web.routes import navidrome_ratings as ratings_routes
from downtify.web.routes import system as system_routes

_GET = 'downtify.metadata.deezer.httpx.get'
_EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)
_NOW = datetime(2027, 1, 15, tzinfo=timezone.utc)


def _response(status: int = 200, payload=None):
    resp = MagicMock()
    resp.status_code = status
    resp.json.return_value = {'data': []} if payload is None else payload
    if status >= 400:  # noqa: PLR2004
        resp.raise_for_status.side_effect = Exception(f'HTTP {status}')
    return resp


_OAUTH = {
    'error': {
        'type': 'OAuthException',
        'message': 'An active access token must be used',
        'code': 300,
    }
}


@pytest.fixture
def sent(monkeypatch):
    messages = []
    monkeypatch.setattr(
        'downtify.integrations.notifications.emit',
        lambda event, title, text='': messages.append((event, title)),
    )
    return messages


@pytest.mark.parametrize('status', [401, 403, 410])
def test_two_sign_in_answers_close_deezer(status, sent):
    with patch(_GET, return_value=_response(status)):
        with pytest.raises(ValueError, match='Could not reach Deezer'):
            deezer._get_json('https://api.deezer.com/chart')
        assert not deezer_access.closed()
        with pytest.raises(DeezerClosed, match='closed its public API'):
            deezer._get_json('https://api.deezer.com/chart')
    assert deezer_access.closed()
    assert sent == [('deezer', 'closed its public API')]


def test_oauth_error_in_a_200_reply_counts_too(sent):
    with patch(_GET, return_value=_response(payload=_OAUTH)):
        with pytest.raises(deezer.DeezerRefused):
            deezer._get_json('https://api.deezer.com/search', q='x')
        with pytest.raises(DeezerClosed):
            deezer._get_json('https://api.deezer.com/search', q='x')
    assert deezer_access.closed()


def test_a_real_answer_between_refusals_keeps_it_open(sent):
    answers = [_response(403), _response(), _response(403)]
    with patch(_GET, side_effect=answers):
        for _ in range(3):
            try:
                deezer._get_json('https://api.deezer.com/chart')
            except ValueError:
                pass
    assert not deezer_access.closed()
    assert not sent


@pytest.mark.parametrize(
    'payload',
    [
        {'error': {'type': 'Exception', 'code': 4, 'message': 'Quota'}},
        {'error': {'type': 'DataException', 'code': 800}},
    ],
)
def test_ordinary_refusals_never_close_it(payload):
    with patch(_GET, return_value=_response(payload=payload)):
        for _ in range(5):
            with pytest.raises(deezer.DeezerRefused):
                deezer._get_json('https://api.deezer.com/track/1')
    assert not deezer_access.closed()


def test_unreachable_never_closes_it():
    with patch(_GET, side_effect=Exception('no network')):
        for _ in range(5):
            with pytest.raises(ValueError, match='Could not reach'):
                deezer._get_json('https://api.deezer.com/chart')
    assert not deezer_access.closed()


def test_closed_stops_asking_until_the_hourly_try(monkeypatch, sent):
    now = [1_000_000.0]
    monkeypatch.setattr(deezer_access, '_clock', lambda: now[0])
    with patch(_GET, return_value=_response(403)):
        for _ in range(2):
            with pytest.raises(ValueError, match='Deezer'):
                deezer._get_json('https://api.deezer.com/chart')
    with patch(_GET) as get:
        with pytest.raises(DeezerClosed):
            deezer._get_json('https://api.deezer.com/chart')
        get.assert_not_called()

    now[0] += deezer_access.RETRY_SECONDS
    with patch(_GET, return_value=_response()) as get:
        assert deezer._get_json('https://api.deezer.com/chart') == {'data': []}
        get.assert_called_once()
    assert not deezer_access.closed()
    assert sent == [
        ('deezer', 'closed its public API'),
        ('deezer', 'answers again'),
    ]


def test_still_closed_at_the_hourly_try_waits_another_hour(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(deezer_access, '_clock', lambda: now[0])
    monkeypatch.setattr(deezer_access, '_notify', lambda *_: None)
    with patch(_GET, return_value=_response(403)):
        for _ in range(2):
            with pytest.raises(ValueError, match='Deezer'):
                deezer._get_json('https://api.deezer.com/chart')
        now[0] += deezer_access.RETRY_SECONDS
        with pytest.raises(DeezerClosed):
            deezer._get_json('https://api.deezer.com/chart')
    with patch(_GET) as get:
        with pytest.raises(DeezerClosed):
            deezer._get_json('https://api.deezer.com/chart')
        get.assert_not_called()


def test_status_reports_closed_and_next_try(monkeypatch):
    monkeypatch.setattr(deezer_access, '_clock', lambda: 0.0)
    monkeypatch.setattr(deezer_access, '_notify', lambda *_: None)
    assert deezer_access.status() == {
        'closed': False,
        'since': None,
        'next_try': None,
    }
    deezer_access.note_shut()
    deezer_access.note_shut()
    assert deezer_access.status() == {
        'closed': True,
        'since': '1970-01-01T00:00:00+00:00',
        'next_try': '1970-01-01T01:00:00+00:00',
    }


def test_features_show_the_closed_message(monkeypatch):
    monkeypatch.setattr(deezer_access, '_notify', lambda *_: None)
    deezer_access.note_shut()
    deezer_access.note_shut()
    with pytest.raises(ValueError, match='Deezer has closed its public API'):
        deezer.fetch_chart()
    with pytest.raises(ValueError, match='Deezer has closed its public API'):
        deezer.related_artists('27')


def test_ratings_run_fails_as_closed_without_retrying(monkeypatch):
    monkeypatch.setattr(deezer_access, '_notify', lambda *_: None)
    deezer_access.note_shut()
    deezer_access.note_shut()
    run = navidrome_ratings.RatingRun.__new__(navidrome_ratings.RatingRun)
    run._calls = 0
    waits = []
    run._wait = waits.append
    run._sleep = waits.append
    run._cancelled = lambda: False
    with pytest.raises(navidrome_ratings.DeezerClosedForRatings):
        run._call('https://api.deezer.com/search', q='x')
    assert not waits


def test_status_route(monkeypatch):
    monkeypatch.setattr(deezer_access, '_notify', lambda *_: None)
    assert system_routes.deezer_status()['closed'] is False
    deezer_access.note_shut()
    deezer_access.note_shut()
    assert system_routes.deezer_status()['closed'] is True


def test_scheduled_ratings_wait_while_closed(monkeypatch):
    monkeypatch.setattr(deezer_access, '_notify', lambda *_: None)
    started = []
    monkeypatch.setattr(
        ratings_routes,
        '_saved_options',
        lambda: {'repeat': 'daily', 'source': 'deezer'},
    )
    monkeypatch.setattr(ratings_routes, '_navidrome_ready', lambda: {})
    monkeypatch.setattr(ratings_routes, '_read_state', dict)
    monkeypatch.setattr(ratings_routes, 'next_run_at', lambda *_: _EPOCH)
    monkeypatch.setattr(
        ratings_routes.library_only, 'enabled', lambda _settings: False
    )
    monkeypatch.setattr(
        ratings_routes.maintenance_gate,
        'queue_scheduled_or_start',
        lambda *args: started.append(args),
    )
    deezer_access.note_shut()
    deezer_access.note_shut()
    assert ratings_routes.maybe_start_scheduled(_NOW) is False
    assert not started
    deezer_access.reset()
    assert ratings_routes.maybe_start_scheduled(_NOW) is True
    assert started
