"""Sounds like this: AudioMuse-AI's answers and the files they stand for.

All offline: the one network call is replaced with answers shaped like
AudioMuse-AI's (3.6.2 and 3.8.3: ``app_ivf.py`` and ``error/responses.py``).
"""

from __future__ import annotations

import asyncio

import httpx
import pytest
from fastapi import HTTPException

from downtify.integrations import audiomuse
from downtify.library import sounds_like
from downtify.library.library_only import remote_route
from downtify.services import access
from downtify.services import state as app_state
from downtify.web.routes import settings as settings_routes
from downtify.web.routes import sounds_like as routes

CFG = {'enabled': True, 'url': 'http://muse:8000', 'token': 'secret-token'}


def _entry(artist: str, title: str, album: str = 'Album', **extra) -> dict:
    return {
        'file': f'{artist}/{album}/{title}.mp3',
        'artist': artist,
        'title': title,
        'album': album,
        **extra,
    }


def _row(title: str, author: str, album: str = 'Album') -> dict:
    return {
        'item_id': f'nav-{title}',
        'title': title,
        'author': author,
        'album': album,
        'distance': 0.1,
    }


@pytest.fixture
def muse(monkeypatch):
    """Answers by path; ``calls`` keeps what was asked."""

    class Muse:
        calls: list = []
        answers: dict = {}

    server = Muse()
    server.calls, server.answers = [], {}

    def send(url, *, params=None, headers=None, timeout=None):
        path = url.removeprefix(CFG['url'])
        server.calls.append((path, params, headers))
        answer = server.answers[path]
        if callable(answer):
            answer = answer(params)
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        kind = {'text': body} if isinstance(body, str) else {'json': body}
        return httpx.Response(status, **kind)

    monkeypatch.setattr(audiomuse, '_send', send)
    return server


NOT_FOUND = (404, {'error_code': 1004, 'error': 'not found in the database.'})


# ── Asking AudioMuse-AI ─────────────────────────────────────────────────


def test_the_closest_songs_come_back_in_order(muse):
    muse.answers['/api/similar_tracks'] = (
        200,
        [_row('Two', 'B'), _row('Three', 'C')],
    )
    songs = audiomuse.similar_songs(CFG, 'One', ['A'], 5)
    assert [s['title'] for s in songs] == ['Two', 'Three']
    path, params, headers = muse.calls[0]
    assert params == {'title': 'One', 'artist': 'A', 'n': 5}
    assert headers['Authorization'] == 'Bearer secret-token'


def test_the_first_artist_alone_is_tried_next(muse):
    muse.answers['/api/similar_tracks'] = lambda params: (
        (200, [_row('Two', 'B')]) if params['artist'] == 'A' else NOT_FOUND
    )
    assert audiomuse.similar_songs(CFG, 'One', ['A, B', 'A'], 5)
    assert [c[1]['artist'] for c in muse.calls] == ['A, B', 'A']


@pytest.mark.parametrize(
    ('answer', 'code'),
    [
        (NOT_FOUND, 'not_analysed'),
        ((401, {'error': 'Unauthorized'}), 'bad_token'),
        (
            (403, {'error_code': 1006, 'error': 'Setup required'}),
            'setup_required',
        ),
        (
            (503, {'error_code': 3002, 'error': 'currently unavailable.'}),
            'not_ready',
        ),
        ((502, '<html>Bad Gateway</html>'), 'unreachable'),
        ((404, {'detail': 'Not Found'}), 'not_audiomuse'),
        ((200, '<html></html>'), 'not_audiomuse'),
        ((500, {'error_code': 3003, 'error': 'x'}), 'failed'),
        ((200, {'not': 'a list'}), 'failed'),
        (httpx.ConnectError('refused'), 'unreachable'),
        (httpx.ReadTimeout('slow'), 'timeout'),
    ],
)
def test_why_there_is_no_answer(muse, answer, code):
    muse.answers['/api/similar_tracks'] = answer
    with pytest.raises(audiomuse.AudioMuseError) as caught:
        audiomuse.similar_songs(CFG, 'One', ['A'], 5)
    assert caught.value.code == code
    assert 'secret-token' not in str(caught.value)


def test_no_token_sends_none(muse):
    muse.answers['/api/similar_tracks'] = (200, [])
    audiomuse.similar_songs({**CFG, 'token': ''}, 'One', ['A'], 5)
    assert 'Authorization' not in muse.calls[0][2]


# ── The settings test ───────────────────────────────────────────────────


def test_a_working_connection_names_the_version(muse):
    muse.answers['/api/search_tracks'] = (200, [])
    muse.answers['/api/version'] = (200, {'app_version': 'v3.6.2'})
    result = audiomuse.check_audiomuse(CFG)
    assert (result['ok'], result['server']) == (True, 'AudioMuse-AI v3.6.2')


def test_a_version_without_that_address_is_fine(muse):
    muse.answers['/api/search_tracks'] = (200, [])
    muse.answers['/api/version'] = (404, '<html></html>')
    result = audiomuse.check_audiomuse(CFG)
    assert (result['ok'], result['server']) == (True, 'AudioMuse-AI')


@pytest.mark.parametrize(
    ('answer', 'expected'),
    [
        ((401, {'error': 'Unauthorized'}), ('auth', 'bad_token')),
        ((403, {'error': 'Setup required'}), ('connection', 'setup_required')),
        ((200, '<html></html>'), ('connection', 'not_audiomuse')),
        ((200, {'a': 1}), ('connection', 'not_audiomuse')),
        ((500, {'error': 'x'}), ('connection', 'http_error')),
        (httpx.ConnectError('x'), ('connection', 'unreachable')),
        (httpx.UnsupportedProtocol('x'), ('connection', 'bad_url')),
    ],
)
def test_what_is_wrong_with_the_settings(muse, answer, expected):
    muse.answers['/api/search_tracks'] = answer
    result = audiomuse.check_audiomuse(CFG)
    assert result['ok'] is False
    assert (result['checks'][-1]['id'], result['checks'][-1]['code']) == (
        expected
    )


def test_an_empty_address_asks_nothing(muse):
    result = audiomuse.check_audiomuse(audiomuse.normalize_settings(None))
    assert result['checks'][0]['code'] == 'missing'
    assert muse.calls == []


def test_the_settings_are_cleaned():
    assert audiomuse.normalize_settings({
        'enabled': True,
        'url': ' http://muse:8000/ ',
        'token': ' t ',
        'other': 1,
    }) == {'enabled': True, 'url': 'http://muse:8000', 'token': 't'}
    assert audiomuse.normalize_settings({'enabled': 'yes'})['enabled'] is False


# ── Which files they are ────────────────────────────────────────────────


def _match(entries, songs, seed=None, count=50):
    named = [
        {'title': t, 'artist': a, 'album': al[0] if al else ''}
        for t, a, *al in songs
    ]
    rows, missing = sounds_like.matching_files(
        entries, seed or _entry('Seed', 'Seed'), named, count
    )
    return [row['file'] for row in rows], missing


def test_songs_are_found_by_artist_and_title():
    entries = [
        _entry('Adele', 'Hello'),
        _entry('A.R. Rahman, Shreya Ghoshal', 'Barso Re'),
        _entry('Drake', 'One Dance (feat. Wizkid & Kyla)'),
    ]
    files, missing = _match(
        entries,
        [
            # Navidrome joins artists with a dot.
            ('Barso Re', 'A.R. Rahman • Shreya Ghoshal'),
            ('Unknown', 'Nobody'),
            ('One Dance', 'Drake'),
            ('HELLO', 'adele'),
        ],
    )
    assert files == [
        'A.R. Rahman, Shreya Ghoshal/Album/Barso Re.mp3',
        'Drake/Album/One Dance (feat. Wizkid & Kyla).mp3',
        'Adele/Album/Hello.mp3',
    ]
    assert missing == 1


def test_the_copy_on_the_named_album_is_taken():
    entries = [
        _entry('Adele', 'Hello', 'Hits'),
        _entry('Adele', 'Hello', '25'),
    ]
    assert _match(entries, [('Hello', 'Adele', '25')])[0] == [
        'Adele/25/Hello.mp3'
    ]


def test_a_subtitle_navidrome_adds_to_the_title():
    # As Navidrome answers for a file with a subtitle tag.
    entries = [_entry('A', 'Weather'), _entry('B', 'Hello')]
    songs = [
        ('Weather (someone@example.com Some Office)', 'A'),
        ('Hello', 'B'),
        ('Hello (Subtitle)', 'B'),
    ]
    assert _match(entries, songs) == (
        ['A/Album/Weather.mp3', 'B/Album/Hello.mp3'],
        0,
    )


def test_a_version_in_brackets_is_found_as_itself():
    entries = [_entry('A', 'Song'), _entry('A', 'Song (Live)')]
    assert _match(entries, [('Song (Live)', 'A')])[0] == [
        'A/Album/Song (Live).mp3'
    ]


def test_a_song_is_listed_once_and_never_the_seed():
    seed = _entry('Adele', 'Hello')
    entries = [seed, _entry('Adele', 'Hello', 'Hits'), _entry('B', 'Two')]
    songs = [('Hello', 'Adele'), ('Two', 'B'), ('Two', 'B', 'Else')]
    assert _match(entries, songs, seed) == (['B/Album/Two.mp3'], 0)


def test_the_mix_stops_at_its_size():
    entries = [_entry('A', f'S{i}') for i in range(9)]
    songs = [(f'S{i}', 'A') for i in range(9)]
    assert len(_match(entries, songs, count=4)[0]) == 4


def test_the_artist_names_tried():
    names = sounds_like.seed_artists
    assert names({'artist': 'A; B', 'artists': ['A', 'B']}) == ['A; B', 'A']
    assert names({'artist': 'A, B'}) == ['A, B', 'A']
    assert names({'artist': 'A'}) == ['A']
    assert names({}) == []


# ── The route ───────────────────────────────────────────────────────────


@pytest.fixture
def library(monkeypatch):
    rows = [_entry('A', 'One'), _entry('B', 'Two'), _entry('C', 'Three')]
    monkeypatch.setattr(access, 'entries_for_request', lambda request: rows)
    monkeypatch.setitem(app_state.state.settings, 'audiomuse', dict(CFG))
    return rows


def _mix(file='A/Album/One.mp3', limit=50):
    return asyncio.run(routes.sounds_like_mix(None, file=file, limit=limit))


def test_a_mix_of_what_the_account_can_see(muse, library):
    muse.answers['/api/similar_tracks'] = (
        200,
        [_row('Three', 'C'), _row('Hidden', 'D'), _row('Two', 'B')],
    )
    mix = _mix()
    assert mix['seed'] is library[0]
    assert [t['title'] for t in mix['tracks']] == ['Three', 'Two']
    # A hidden song counts like one that isn't there: not named.
    assert mix['missing'] == 1
    assert 'Hidden' not in repr(mix)


def test_a_song_that_isnt_there_or_is_hidden(muse, library):
    with pytest.raises(HTTPException) as caught:
        _mix('D/Album/Hidden.mp3')
    assert caught.value.status_code == 404
    assert muse.calls == []


def test_errors_carry_their_code(muse, library):
    muse.answers['/api/similar_tracks'] = NOT_FOUND
    with pytest.raises(HTTPException) as caught:
        _mix()
    assert caught.value.status_code == 404
    assert caught.value.detail['code'] == 'not_analysed'
    muse.answers['/api/similar_tracks'] = httpx.ConnectError('x')
    with pytest.raises(HTTPException) as caught:
        _mix()
    assert caught.value.status_code == 502
    assert caught.value.detail['code'] == 'unreachable'


def test_nothing_is_offered_until_it_is_set_up(muse, library, monkeypatch):
    status = routes.sounds_like_status
    assert asyncio.run(status()) == {'ready': True}
    monkeypatch.setitem(
        app_state.state.settings, 'audiomuse', {**CFG, 'enabled': False}
    )
    assert asyncio.run(status()) == {'ready': False}
    with pytest.raises(HTTPException) as caught:
        _mix()
    assert caught.value.detail['code'] == 'not_set_up'


def test_the_settings_test_takes_the_form(muse, monkeypatch):
    muse.answers['/api/search_tracks'] = (200, [])
    muse.answers['/api/version'] = (200, {'app_version': 'v3.8.3'})

    async def body(request):
        return {'url': CFG['url'], 'token': 'typed'}

    monkeypatch.setattr(settings_routes.deps, 'json_object', body)
    result = asyncio.run(settings_routes.test_audiomuse_endpoint(None))
    assert result['server'] == 'AudioMuse-AI v3.8.3'
    assert muse.calls[0][2]['Authorization'] == 'Bearer typed'


def test_it_stays_available_in_library_only_mode():
    assert not remote_route('/api/library/sounds-like', 'GET')
