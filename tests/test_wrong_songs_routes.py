"""The Wrong songs routes (downtify/web/routes/wrong_songs.py) and where
the checker plugs into the rest of Downtify."""

from __future__ import annotations

import asyncio

import pytest

from downtify.auth.core import ADMIN, classify
from downtify.integrations import notifications
from downtify.maintenance import jobs
from downtify.services import state as app_state
from downtify.upgrade import wrong_songs as ws
from downtify.upgrade.wrong_songs_store import WrongSongsStore
from downtify.web.routes import maintenance as maintenance_routes
from downtify.web.routes import notifications as notification_routes
from downtify.web.routes import wrong_songs as routes

FACTS = {
    'content_key': 'k',
    'video_id': 'vid00000001',
    'video_explicit': 0,
    'reference_explicit': 1,
    'file_seconds': 200.0,
    'reference_seconds': 200.0,
}


@pytest.fixture
def store(tmp_path, monkeypatch):
    found = WrongSongsStore(tmp_path / 'library.db')
    monkeypatch.setattr(app_state.state, 'wrong_songs', found)
    return found


def test_routes_are_admin_only():
    for method, path in (
        ('GET', '/api/library/wrong-songs'),
        ('POST', '/api/library/wrong-songs/check'),
        ('POST', '/api/library/wrong-songs/stop'),
        ('GET', '/api/library/wrong-songs/songs'),
        ('POST', '/api/library/wrong-songs/decide'),
    ):
        assert classify(method, path) == ADMIN


def test_job_kinds_are_registered():
    spec = jobs.get('wrong_songs_check')
    assert spec is not None
    assert spec.task_kind == 'wrong_songs'
    assert spec.section == 'wrong-songs'
    assert ws.CheckRunner.title.startswith(spec.task_title_prefix)


def test_notification_task_is_known():
    assert 'wrong_songs' in notifications.TASKS
    assert 'wrong_songs' in notification_routes.SOURCES


def test_check_route_asks_the_board(store, monkeypatch):
    asked = {}

    async def fake_run(kind, start=None, *, options=None, on_loop=None):
        asked.update(kind=kind, options=options)
        return {'started': True}

    monkeypatch.setattr(routes.gate, 'run', fake_run)
    out = asyncio.run(routes.wrong_songs_check(user_id=7))
    assert asked == {'kind': 'wrong_songs_check', 'options': {'user_id': 7}}
    assert out['started'] is True


def test_status_has_counts(store):
    store.upsert_facts('a.mp3', FACTS)
    store.set_reasons('a.mp3', ['clean'])
    body = asyncio.run(routes.wrong_songs_status())
    assert body['counts']['suspect'] == 1
    assert body['reason_counts'] == {'clean': 1}
    assert body['ever_checked'] is True
    assert body['check']['state'] in {'idle', 'running', 'done'}


def test_section_count_is_suspects(store):
    maintenance_routes.forget_section_counts()
    assert maintenance_routes.section_counts()['wrong-songs'] == {
        'count': None
    }
    store.upsert_facts('a.mp3', FACTS)
    store.set_reasons('a.mp3', ['clean'])
    maintenance_routes.forget_section_counts()
    assert maintenance_routes.section_counts()['wrong-songs'] == {'count': 1}
    maintenance_routes.forget_section_counts()
