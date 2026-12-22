"""Navidrome's play history in Stats (``downtify/integrations/navidrome_plays.py``).

Offline: Navidrome is an ``httpx.MockTransport``. The store's part also
runs on PostgreSQL with ``TEST_DATABASE_URL``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from starlette.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.integrations import navidrome_plays as nd
from downtify.integrations.navidrome_plays import NavidromePlays, song_play
from downtify.player.play_history import PlayHistory, play_row
from downtify.player.year_recap import recap
from downtify.services import state as app_state
from downtify.web import app as web_app

ANA = 2
BO = 3
DAY = 24 * 3600
#: 2026-06-15 12:00 UTC.
NOW = 1781524800
SETTINGS = {
    'navidrome': {
        'enabled': True,
        'url': 'http://nd:4533/',
        'username': 'ana',
        'password': 'test-only',
    }
}


def _song(media_id: str, title: str, **kw: Any) -> dict[str, Any]:
    return {
        'id': media_id,
        'title': title,
        'artist': 'Mica Ferreira',
        'albumArtist': 'Mica Ferreira',
        'album': 'Harbour',
        'genre': 'Folk',
        'duration': 200.4,
        **kw,
    }


class _Navidrome:
    """Navidrome's login, plays and songs, as 0.64 answers them."""

    def __init__(self) -> None:
        self.plays: list[tuple[int, str]] = []
        self.library = {
            's1': _song('s1', 'Low Tide'),
            's2': _song('s2', 'High Tide'),
        }
        self.requests: list[httpx.Request] = []
        self.status: dict[str, int] = {}
        self.during = lambda: None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path in self.status:
            return httpx.Response(self.status[path], json={'error': 'no'})
        if path == '/auth/login':
            return httpx.Response(200, json={'token': 'one'})
        assert request.headers['x-nd-authorization'].startswith('Bearer ')
        query = request.url.params
        if path == '/api/scrobble':
            rows = sorted(
                play
                for play in self.plays
                if int(query['from']) <= play[0] <= int(query['to'])
            )[int(query['_start']) : int(query['_end'])]
            return httpx.Response(
                200,
                headers={'x-nd-authorization': 'Bearer two'},
                json=[
                    {'id': n, 'mediaFileId': media, 'submissionTime': when}
                    for n, (when, media) in enumerate(rows)
                ],
            )
        self.during()
        ids = query.get_list('id')
        return httpx.Response(
            200, json=[self.library[i] for i in ids if i in self.library]
        )

    def asked(self, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path == path]


@pytest.fixture
def server():
    return _Navidrome()


@pytest.fixture
def history(tmp_path):
    return PlayHistory(tmp_path / 'library.db')


@pytest.fixture
def clock():
    return SimpleNamespace(now=NOW)


@pytest.fixture
def plays(tmp_path, history, server, clock):
    return _plays(tmp_path, history, server, clock)


def _plays(tmp_path, history, server, clock, settings=None, **kw):
    return NavidromePlays(
        tmp_path / 'navidrome_plays.json',
        history,
        lambda: SETTINGS if settings is None else settings,
        http=lambda: httpx.Client(transport=httpx.MockTransport(server)),
        clock=lambda: clock.now,
        **kw,
    )


def _count(history: PlayHistory, user: int = ANA) -> int:
    return history.summary(user)['plays']


# ── Reading ────────────────────────────────────────────────────────────


def test_off_until_someone_turns_it_on(plays, server, history):
    server.plays = [(NOW - DAY, 's1')]

    assert plays.sync() == 0
    assert server.requests == []
    assert plays.status(ANA)['enabled'] is False
    assert plays.status(ANA)['configured'] is True


def test_the_whole_history_comes_in_once_with_its_own_times(
    plays, server, history
):
    server.plays = [(NOW - 200 * DAY, 's1'), (NOW - 60, 's2')]
    plays.set_enabled(ANA, True)

    assert plays.sync() == 2
    assert plays.sync() == 0

    first = history.first_play(ANA)
    assert first['title'] == 'Low Tide'
    assert (
        first['played_at']
        == datetime.fromtimestamp(NOW - 200 * DAY, timezone.utc).isoformat()
    )
    summary = history.summary(ANA)
    assert (summary['plays'], summary['seconds']) == (2, 400)
    assert summary['top_artists'][0]['name'] == 'Mica Ferreira'
    assert summary['genres'][0]['name'] == 'Folk'
    assert _count(history, BO) == 0
    status = plays.status(ANA)
    assert (status['added'], status['error']) == (2, '')
    assert status['last_checked']


def test_a_play_sent_late_is_still_found(plays, server, history, clock):
    plays.set_enabled(ANA, True)
    plays.sync()
    clock.now = NOW + 3 * DAY
    # Made before the last sync, sent after it (the phone was offline).
    server.plays = [(NOW - 20 * DAY, 's1')]

    assert plays.sync() == 1


def test_songs_are_only_asked_for_when_they_are_new(plays, server):
    server.plays = [(NOW - n, 's1') for n in range(1, 4)]
    plays.set_enabled(ANA, True)
    plays.sync()
    plays.sync()

    assert len(server.asked('/api/song')) == 1


def test_more_plays_than_one_page(plays, server, history, monkeypatch):
    monkeypatch.setattr(nd, 'PAGE', 2)
    monkeypatch.setattr(nd, 'SONG_BATCH', 1)
    server.plays = [(NOW - n * 600, f's{n % 2 + 1}') for n in range(1, 6)]
    plays.set_enabled(ANA, True)

    assert plays.sync() == 5
    assert len(server.asked('/api/scrobble')) == 3
    assert len(server.asked('/api/song')) == 2


def test_a_play_whose_song_is_gone_is_left_out(plays, server):
    server.plays = [(NOW - 60, 'gone'), (NOW - 30, 's1')]
    plays.set_enabled(ANA, True)

    assert plays.sync() == 1


def test_a_song_is_filed_under_the_artist_the_library_uses():
    compilation = _song(
        'x',
        'Duet',
        artist='Tomas Vale • Solenne',
        albumArtist='Various Artists',
        participants={'artist': [{'name': 'Tomas Vale'}, {'name': 'Solenne'}]},
    )

    assert song_play(compilation)['artist'] == 'Tomas Vale'
    assert song_play({'id': 'x', 'title': 'T', 'artist': None})['title'] == 'T'


# ── Never twice ────────────────────────────────────────────────────────


def _at(offset: int) -> datetime:
    return datetime.fromtimestamp(NOW + offset, timezone.utc)


def _row(title: str = 'Low Tide') -> dict[str, Any]:
    return play_row(artist='Mica Ferreira', title=title, seconds=200)


def test_a_play_downtify_counted_too_is_not_added_again(backend_db):
    store = PlayHistory(backend_db)
    store.record(ANA, _row(), _at(0), 'app-1')

    added = store.import_plays(
        ANA,
        [
            (_row(), _at(90), 'nd:a'),  # the same play
            (_row('High Tide'), _at(90), 'nd:b'),  # another song
            (_row(), _at(600), 'nd:c'),  # played again later
        ],
        'nd:',
    )

    assert added == 2
    assert _count(store) == 3


def test_a_short_song_on_a_loop_counts_every_time(backend_db):
    store = PlayHistory(backend_db)
    loop = [(_row(), _at(n * 60), f'nd:{n}') for n in range(4)]

    assert store.import_plays(ANA, loop, 'nd:') == 4
    assert store.import_plays(ANA, loop, 'nd:') == 0
    # Navidrome gave the song another id: still the same plays.
    again = [(row, when, f'{key}x') for row, when, key in loop]
    assert store.import_plays(ANA, again, 'nd:') == 0


def test_imported_plays_are_not_sent_on(history):
    sent = []
    history.listeners.append(lambda *play: sent.append(play))

    assert history.import_plays(ANA, [(_row(), _at(0), 'nd:a')], 'nd:') == 1
    assert sent == []


# ── Clearing, accounts and logins ──────────────────────────────────────


def test_cleared_plays_do_not_come_back(plays, server, history, clock):
    server.plays = [(NOW - 60, 's1')]
    plays.set_enabled(ANA, True)
    plays.sync()

    assert plays.note_cleared(ANA) == 1
    clock.now = NOW + 600
    server.plays.append((NOW + 300, 's2'))
    assert plays.sync() == 1
    assert history.first_play(ANA)['title'] == 'High Tide'

    # Nor after turning it off and on.
    plays.set_enabled(ANA, False)
    plays.set_enabled(ANA, True)
    plays.sync()
    assert _count(history) == 1


def test_clearing_while_a_sync_reads_keeps_them_out(plays, server, history):
    server.plays = [(NOW - 60, 's1')]
    server.during = lambda: plays.note_cleared(ANA)
    plays.set_enabled(ANA, True)

    assert plays.sync() == 0
    assert _count(history) == 0


def test_turning_it_off_while_a_sync_reads_adds_nothing(
    plays, server, history
):
    server.plays = [(NOW - 60, 's1')]
    server.during = lambda: plays.set_enabled(ANA, False)
    plays.set_enabled(ANA, True)

    assert plays.sync() == 0
    assert plays.status(ANA)['enabled'] is False


def test_one_account_has_the_login(plays):
    plays.set_enabled(ANA, True)

    with pytest.raises(nd.AlreadyUsed):
        plays.set_enabled(BO, True)
    plays.set_enabled(BO, False)  # not Bo's to turn off
    assert plays.status(ANA)['enabled'] is True
    assert plays.status(BO)['other_account'] is True

    plays.remove_user(ANA)
    plays.set_enabled(BO, True)
    assert plays.status(BO)['enabled'] is True


def test_nothing_is_read_for_someone_no_longer_an_admin(
    tmp_path, history, server, clock
):
    plays = _plays(
        tmp_path, history, server, clock, allowed=lambda _user: False
    )
    plays.set_enabled(ANA, True)

    assert plays.sync() == 0
    assert server.requests == []


def test_it_stays_on_after_a_restart_and_never_keeps_the_password(
    tmp_path, plays, history, server, clock
):
    plays.set_enabled(ANA, True)
    plays.sync()

    again = _plays(tmp_path, history, server, clock)
    assert again.status(ANA)['enabled'] is True
    assert again.status(ANA)['last_checked']
    saved = (tmp_path / 'navidrome_plays.json').read_text()
    assert 'test-only' not in saved


@pytest.mark.parametrize('text', ['', 'nope', '[]', '{"user_id": "x"}'])
def test_a_broken_file_starts_over(tmp_path, history, server, clock, text):
    (tmp_path / 'navidrome_plays.json').write_text(text)

    status = _plays(tmp_path, history, server, clock).status(ANA)
    assert status['enabled'] is False


# ── What can go wrong ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('path', 'code', 'error'),
    [
        ('/auth/login', 401, 'login'),
        ('/auth/login', 503, 'unreachable'),
        ('/auth/login', 404, 'bad_answer'),
        ('/api/scrobble', 404, 'too_old'),
        ('/api/scrobble', 500, 'unreachable'),
        ('/api/song', 500, 'unreachable'),
    ],
)
def test_a_failure_is_named_and_the_next_sync_catches_up(
    plays, server, path, code, error
):
    server.plays = [(NOW - 60, 's1')]
    plays.set_enabled(ANA, True)
    server.status = {path: code}
    assert plays.sync() == 0
    assert plays.status(ANA)['error'] == error

    server.status = {}
    assert plays.sync() == 1
    assert not plays.status(ANA)['error']


def test_navidrome_away_or_answering_a_web_page(
    tmp_path, history, server, clock
):
    def away(request):
        raise httpx.ConnectError('refused', request=request)

    plays = _plays(tmp_path, history, away, clock)
    plays.set_enabled(ANA, True)
    plays.sync()
    assert plays.status(ANA)['error'] == 'unreachable'

    page = _plays(
        tmp_path,
        history,
        lambda _request: httpx.Response(200, text='<html>'),
        clock,
    )
    page.sync()
    assert page.status(ANA)['error'] == 'bad_answer'


def test_navidrome_turned_off_in_settings(tmp_path, history, server, clock):
    plays = _plays(tmp_path, history, server, clock, settings={})
    plays.set_enabled(ANA, True)
    plays.sync()

    assert plays.status(ANA)['configured'] is False
    assert plays.status(ANA)['error'] == 'not_set_up'


# ── What the story needs from the year ─────────────────────────────────


def test_the_year_says_when_and_what_was_on_repeat(backend_db):
    store = PlayHistory(backend_db)

    def play(text: str, title: str = 'Low Tide') -> None:
        when = datetime.fromisoformat(text).replace(tzinfo=timezone.utc)
        store.record(ANA, _row(title), when)

    # 23:00-01:00 UTC is one evening in UTC-5 (Saturday 2026-03-14).
    for text in ('2026-03-14 23:10', '2026-03-15 00:10', '2026-03-15 01:10'):
        play(text)
    play('2026-03-16 15:00', 'High Tide')
    now = datetime(2028, 1, 1, tzinfo=timezone.utc)

    report = recap(store, ANA, 2026, -300, now)

    assert report['on_repeat'] == {
        'title': 'Low Tide',
        'artist': 'Mica Ferreira',
        'plays': 3,
        'date': '2026-03-14',
    }
    assert report['active_days'] == 2
    assert {h: n for h, n in enumerate(report['hours']) if n} == {
        10: 1,
        18: 1,
        19: 1,
        20: 1,
    }
    # Sunday first.
    assert report['weekdays'] == [0, 1, 0, 0, 0, 0, 3]
    # In UTC the three fall on two days: none is on repeat.
    assert recap(store, ANA, 2026, 0, now)['on_repeat'] is None


def test_an_empty_year_has_an_empty_clock(history):
    report = recap(history, ANA, 2026, 0)

    assert report['hours'] == [0] * 24
    assert report['weekdays'] == [0] * 7
    assert (report['active_days'], report['on_repeat']) == (0, None)


# ── Through sign-in ────────────────────────────────────────────────────


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    for name, folder in (
        ('DOWNLOAD_DIR', 'music'),
        ('DATABASE_DIR', 'data'),
        ('WEB_GUI_LOCATION', 'web'),
    ):
        (tmp_path / folder).mkdir()
        monkeypatch.setattr(core_paths, name, tmp_path / folder)
    (tmp_path / 'web' / 'index.html').write_text('<html></html>')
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
        'navidrome_plays',
    ):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name, None)
        )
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
    yield SimpleNamespace(admin=admin, ana=ana)
    app_state.state.navidrome_plays.stop()


def test_an_admin_turns_it_on_reads_and_clears(accounts, server, monkeypatch):
    url = '/api/stats/navidrome'
    plays = app_state.state.navidrome_plays
    plays.stop()
    monkeypatch.setattr(
        plays,
        '_http',
        lambda: httpx.Client(transport=httpx.MockTransport(server)),
    )
    assert accounts.ana.get(url).status_code == 403
    assert accounts.ana.patch(url, json={'enabled': True}).status_code == 403
    assert accounts.admin.get(url).json()['configured'] is False
    refused = accounts.admin.patch(url, json={'enabled': True})
    assert refused.status_code == 400

    monkeypatch.setattr(plays, '_settings', lambda: SETTINGS)
    server.plays = [(int(plays._clock()) - 60, 's1')]
    assert accounts.admin.post(f'{url}/sync').status_code == 409
    assert accounts.admin.patch(url, json={'enabled': 1}).status_code == 400
    on = accounts.admin.patch(url, json={'enabled': True}).json()
    assert (on['enabled'], on['navidrome_user']) == (True, 'ana')

    assert accounts.admin.post(f'{url}/sync').json()['new'] == 1
    stats = accounts.admin.get('/api/stats', params={'days': 0}).json()
    assert stats['listening']['plays'] == 1

    cleared = accounts.admin.delete('/api/stats/listens').json()
    assert cleared == {'cleared': 1}
    assert accounts.admin.post(f'{url}/sync').json()['new'] == 0
