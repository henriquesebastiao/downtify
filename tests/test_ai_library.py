"""The AI helper's library tools (:mod:`downtify.doctor.ai_library`):
the rest of Downtify, called through its own API as the helper's admin."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.doctor import ai as doctor_ai
from downtify.doctor import ai_library
from downtify.services import state as app_state
from downtify.web import app as web_app
from downtify.web.routes import doctor as doctor_routes

MCP = '/api/doctor/ai/mcp'


@pytest.fixture
def helper(monkeypatch):
    fresh = doctor_ai.Helper()
    monkeypatch.setattr(doctor_ai, 'helper', fresh)
    monkeypatch.setattr(ai_library, 'helper', fresh)
    monkeypatch.setattr('downtify.web.routes.doctor_ai.helper', fresh)
    monkeypatch.setattr(doctor_routes, '_job', {})
    return fresh


@pytest.fixture
def calls(monkeypatch, helper):
    """Every API call the tools make, answered by *answers* (path ->
    answer, or an exception to raise)."""

    made: list[tuple[str, str, Any, Any]] = []
    answers: dict[str, Any] = {}

    async def fake(method, path, *, params=None, body=None):
        made.append((method, path, params, body))
        answer = answers.get(path)
        if isinstance(answer, Exception):
            raise answer
        return answer if answer is not None else {'ok': True}

    monkeypatch.setattr(ai_library, 'call_api', fake)
    made_answers = (made, answers)
    return made_answers


def _call(tool: str, /, **args: Any) -> dict[str, Any]:
    answer = asyncio.run(
        doctor_ai.handle({
            'jsonrpc': '2.0',
            'id': 1,
            'method': 'tools/call',
            'params': {'name': tool, 'arguments': args},
        })
    )
    return answer['result']


def _data(result: dict[str, Any]) -> dict[str, Any]:
    assert result['isError'] is False, result['content'][0]['text']
    return json.loads(result['content'][0]['text'])


def _text(result: dict[str, Any]) -> str:
    assert result['isError'] is True
    return result['content'][0]['text']


# -- the tool list ------------------------------------------------------


def test_every_library_tool_is_listed_under_its_own_name():
    names = [t['name'] for t in doctor_ai.TOOLS]
    assert len(names) == len(set(names))
    for tool in ai_library.TOOLS:
        # A name another module took first would silently be skipped.
        assert doctor_ai._BY_NAME[tool['name']]['run'] is tool['run']


def test_change_tools_need_a_reason_and_say_how_they_run():
    changes = [
        t
        for t in ai_library.TOOLS
        if t['annotations'].get('destructiveHint') is True
    ]
    assert {t['name'] for t in changes} >= {
        'download',
        'convert_to_mp3',
        'redownload_broken',
        'complete_albums',
        'upgrade_library',
        'restore_from_trash',
    }
    for tool in changes:
        schema = tool['inputSchema']
        assert 'reason' in schema['required']
        assert 'user_agreed' in schema['properties']
        assert 'Settings > Doctor > AI helper' in tool['description']


def test_the_instructions_cover_the_whole_library():
    text = doctor_ai.INSTRUCTIONS
    assert 'get_download_queue' in text
    assert 'user_agreed' in text


# -- reading and checks -------------------------------------------------


def test_trim_cuts_long_lists_and_says_how_long_they_were():
    data = {'files': list(range(120)), 'nested': {'rows': list(range(5))}}
    out = ai_library._trim(data, 100, 10)
    assert out['files'] == list(range(100, 110))
    assert out['files_total'] == 120
    assert out['nested'] == {'rows': [0, 1, 2, 3, 4]}


def test_download_queue_counts_every_status_and_filters(calls):
    made, answers = calls
    answers['/api/queue'] = [
        {'song_id': 'a', 'status': 'error', 'name': 'One', 'message': 'x'},
        {'song_id': 'b', 'status': 'completed', 'name': 'Two'},
        {'song_id': 'c', 'status': 'error', 'name': 'Three'},
    ]
    answers['/api/queue/state'] = {'paused': False}
    data = _data(_call('get_download_queue', status='error'))
    assert data['counts'] == {'error': 2, 'completed': 1}
    assert data['total'] == 2
    assert [j['song_id'] for j in data['jobs']] == ['a', 'c']
    assert data['state'] == {'paused': False}


def test_scan_results_come_from_the_doctor(calls):
    _made, answers = calls
    answers['/api/doctor'] = {
        'job': {
            'kind': 'formats',
            'state': 'running',
            'progress': {'done': 1},
        },
        'last': {'broken': {'at': 'yesterday', 'result': {'count': 2}}},
        'stale': ['broken'],
    }
    running = _data(_call('get_scan_results', scan='formats'))
    assert running['running'] is True
    assert running['progress'] == {'done': 1}
    broken = _data(_call('get_scan_results', scan='broken'))
    assert broken['result'] == {'count': 2}
    assert broken['out_of_date'] is True
    assert 'must be one of' in _text(_call('get_scan_results', scan='x'))


def test_checks_run_at_once_and_say_when_they_wait(calls):
    made, answers = calls
    answers['/api/doctor/broken/scan'] = {'state': 'waiting'}
    data = _data(_call('find_broken_songs', thorough=True))
    assert made[-1] == (
        'POST',
        '/api/doctor/broken/scan',
        None,
        {'thorough': True},
    )
    assert 'Waiting for its turn' in data['note']


def test_stop_task_stops_only_known_tasks(calls):
    made, _answers = calls
    _data(_call('stop_task', task='youtube_upgrade'))
    assert made[-1][1] == '/api/library/youtube-upgrade/stop'
    assert 'must be one of' in _text(_call('stop_task', task='everything'))


def test_a_refusal_is_told_to_the_assistant(calls):
    _made, answers = calls
    answers['/api/doctor/broken/scan'] = HTTPException(
        409, detail={'code': 'doctor_busy'}
    )
    text = _text(_call('find_broken_songs'))
    assert 'already runs or waits its turn' in text


# -- changes ------------------------------------------------------------


def test_a_change_waits_as_a_card_while_applying_is_off(calls, helper):
    made, _answers = calls
    helper.start(1)
    data = _data(
        _call(
            'convert_to_mp3',
            files=['A/B/a.flac', 'A/B/b.flac'],
            reason='Saves 80 MB.',
            user_agreed=True,
        )
    )
    assert data['done'] is False
    assert made == []  # nothing ran
    [card] = helper.waiting()
    assert card['kind'] == 'actions'
    assert card['action'] == 'convert'
    assert card['count'] == 2
    assert card['details'] == ['A/B/a.flac', 'A/B/b.flac']
    assert card['reason'] == 'Saves 80 MB.'


def test_a_change_needs_a_reason(calls, helper):
    helper.start(1)
    assert 'reason' in _text(_call('convert_to_mp3', files=['a.flac']))


def test_a_change_runs_now_when_allowed_and_agreed(calls, helper):
    made, _answers = calls
    helper.start(1)
    helper.can_apply = True
    waiting = _data(
        _call('upgrade_youtube_downloads', reason='Better copies.')
    )
    assert waiting['done'] is False  # allowed, but not agreed
    done = _data(
        _call(
            'upgrade_youtube_downloads',
            reason='Better copies.',
            user_agreed=True,
        )
    )
    assert done['done'] is True
    assert made == [('POST', '/api/library/youtube-upgrade/start', None, None)]


def test_a_refused_change_in_the_chat_is_an_error(calls, helper):
    _made, answers = calls
    helper.start(1)
    helper.can_apply = True
    answers['/api/library/playlists/rename'] = HTTPException(
        404, detail='Playlist not found'
    )
    text = _text(
        _call(
            'rename_playlist',
            name='Gone',
            new_name='New',
            reason='Tidier.',
            user_agreed=True,
        )
    )
    assert 'Playlist not found' in text


def test_download_resolves_the_link_again_when_applied(calls, helper):
    made, answers = calls
    helper.start(1)
    url = 'https://open.spotify.com/playlist/abc'
    answers['/api/song/url'] = [
        {'name': 'One', 'artists': ['A'], 'url': 'u1'},
        {'name': 'Two', 'artists': ['B'], 'url': 'u2'},
    ]
    data = _data(_call('download', url=url, reason='You asked.'))
    assert data['done'] is False
    [card] = helper.waiting()
    assert card['count'] == 2
    assert card['details'] == [url, 'A - One', 'B - Two']
    # The card holds the link, not every song of it.
    assert card['calls'] == [['DOWNLOAD', url, None, None]]
    made.clear()
    asyncio.run(doctor_ai.apply([card['id']], by='page', user_id=1))
    assert [m[1] for m in made] == ['/api/song/url', '/api/download/batch']
    batch = made[-1][3]
    assert batch['skip_if_in_library'] is True
    assert batch['playlist_url'] == url
    assert batch['generate_m3u'] is True
    assert [s['downtify_track_order'] for s in batch['songs']] == [0, 1]
    assert helper.status()['suggestions'][0]['state'] == 'applied'


def test_changes_apply_one_after_the_other(calls, helper):
    made, _answers = calls
    helper.start(1)
    _call('sync_ratings', reason='Ratings are old.')
    _call('check_watch_now', watch_ids=[3, 4], reason='New songs today.')
    ids = [s['id'] for s in helper.waiting()]

    async def run():
        await doctor_ai.apply(ids, by='page', user_id=1)
        # Later steps run in the background.
        for _ in range(50):
            if len(made) == 3:
                break
            await asyncio.sleep(0.01)

    asyncio.run(run())
    assert [m[1] for m in made] == [
        '/api/navidrome/ratings/run',
        '/api/monitor/playlists/3/check',
        '/api/monitor/playlists/4/check',
    ]


def test_a_card_that_fails_keeps_the_reason(calls, helper):
    _made, answers = calls
    helper.start(1)
    _call('restore_from_trash', ids=['t1'], reason='Wanted after all.')
    answers['/api/v1/library/trash/restore'] = HTTPException(
        409, detail='Not in the trash'
    )
    [card] = helper.waiting()
    with pytest.raises(doctor_ai.ToolError):
        asyncio.run(doctor_ai.apply([card['id']], by='page', user_id=1))
    [after] = helper.status()['suggestions']
    assert after['state'] == 'failed'
    assert 'Not in the trash' in after['error']


# -- through the real app -----------------------------------------------


@pytest.fixture
def client(tmp_path, monkeypatch, helper):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html>Downtify</html>')
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', tmp_path / 'downloads')
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', tmp_path / 'data')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    for name in ('auth', 'activity', 'identity', 'downloader', 'settings'):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name)
        )
    monkeypatch.setattr(ai_library, '_app', None)
    return TestClient(web_app.build_app(), base_url='http://testserver')


def _start(client: TestClient) -> str:
    login = client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    assert login.status_code == 200, login.text
    key = client.post('/api/doctor/ai/start').json()['key']
    client.cookies.clear()  # the assistant has no browser session
    return key


def _rpc(client: TestClient, key: str, tool: str, /, **args: Any) -> Any:
    response = client.post(
        MCP,
        json={
            'jsonrpc': '2.0',
            'id': 1,
            'method': 'tools/call',
            'params': {'name': tool, 'arguments': args},
        },
        headers={'Authorization': f'Bearer {key}'},
    )
    assert response.status_code == 200, response.text
    return response.json()['result']


def test_tools_call_the_app_as_the_helpers_admin(client):
    key = _start(client)
    # An admin-only route, without any browser session.
    data = _data(_rpc(client, key, 'get_scan_results', scan='formats'))
    assert data['running'] is False
    assert data['result'] is None
    queue = _data(_rpc(client, key, 'get_download_queue'))
    assert queue['total'] == 0
    assert 'paused' in queue['state']


def test_the_app_refuses_what_it_refuses_on_the_page(client):
    key = _start(client)
    text = _text(_rpc(client, key, 'stop_task', task='youtube_upgrade'))
    assert 'Downtify refused' in text


def test_tools_stop_when_the_admin_is_no_longer_one(client, helper):
    key = _start(client)
    helper.user_id = 999_999  # no such admin
    text = _text(_rpc(client, key, 'get_download_queue'))
    assert 'no longer an admin' in text


def test_every_change_has_a_label_on_the_page():
    """The card's title is ``doctor.ai.action.<action>`` in the app."""

    root = Path(__file__).resolve().parents[1]
    source = (root / 'downtify/doctor/ai_library.py').read_text('utf-8')
    actions = set(re.findall(r"action='(\w+)'", source))
    assert len(actions) >= 15
    english = (root / 'frontend/src/i18n/locales/en.js').read_text('utf-8')
    block = english.split('      action: {', 1)[1].split('      },', 1)[0]
    labels = set(re.findall(r'^\s+(\w+):', block, re.MULTILINE))
    assert actions == labels


def test_a_refused_later_step_says_the_earlier_ones_were_done(calls, helper):
    _made, answers = calls
    helper.start(1)
    helper.can_apply = True
    answers['/api/library/playlists/tracks'] = HTTPException(
        400, detail='Track not in the library: a.mp3'
    )
    text = _text(
        _call(
            'create_playlist',
            name='Mix',
            files=['a.mp3'],
            reason='Asked for.',
            user_agreed=True,
        )
    )
    assert 'Track not in the library' in text
    assert 'step 2 of 2' in text


def test_no_formats_gets_a_hint_the_assistant_can_follow(calls):
    _made, answers = calls
    answers['/api/doctor/formats/scan'] = HTTPException(
        400, detail={'code': 'formats_none'}
    )
    assert '"formats"' in _text(_call('find_formats_to_convert'))
