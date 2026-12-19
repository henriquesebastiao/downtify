"""Merging many duplicate groups in one Doctor job (issue #739).

Each group goes through the same checks, relinking and removal as a
single merge (``/duplicates/merge``); the work for the whole library -
listings, the apps' sync list, the playlist refresh and the leftover
check - runs once at the end. A group that can't be merged is reported
and the others go on; a stop ends the run between groups.

Real stores on temporary databases (the fixture of
``tests/test_duplicate_merge.py``); the library-wide steps are spied on.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.doctor import duplicate_merge
from downtify.doctor.duplicate_merge import KeptApart
from downtify.library.cache_keys import file_content_key
from downtify.library.trash import TrashError
from downtify.playlists import m3u
from downtify.services import playlist_sync
from downtify.services import state as app_state
from downtify.web import app as web_app
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import playlists as playlists_routes
from downtify.web.routes import trash as trash_routes
from tests.test_duplicate_merge import _file, lib  # noqa: F401  # fixture

SONG_ID = '1zi7xx7UVEFkmKfv06H8x0'


def _keep(i: int) -> str:
    return f'Artist/Song {i}.mp3'


def _extra(i: int) -> str:
    return f'Old/Song {i}.mp3'


@pytest.fixture
def doctor(monkeypatch, lib, tmp_path):  # noqa: F811  # the fixture above
    calls = SimpleNamespace(
        published=[], refreshed=[], announced=0, leftovers=0
    )

    async def refresh(names):
        calls.refreshed.append(set(names))

    async def announce():
        calls.announced += 1

    real_leftovers = doctor_routes.leftovers_after

    def leftovers(plans, stores):
        calls.leftovers += 1
        return real_leftovers(plans, stores)

    state = app_state.state
    monkeypatch.setattr(doctor_routes, '_ctx', lambda: lib.ctx)
    monkeypatch.setattr(doctor_routes, '_merge_stores', lambda ctx: lib.merge)
    monkeypatch.setattr(
        doctor_routes, '_publish_library', calls.published.append
    )
    monkeypatch.setattr(doctor_routes, 'leftovers_after', leftovers)
    monkeypatch.setattr(
        doctor_routes, '_kept', KeptApart(tmp_path / 'dupes.db')
    )
    monkeypatch.setattr(state, 'library_trash', None)
    monkeypatch.setattr(state, 'track_index', lib.track_index)
    monkeypatch.setattr(state, 'playlist_catalog', lib.catalog)
    monkeypatch.setattr(state, 'cover_cache', None)
    monkeypatch.setattr(state, 'metadata_cache', None)
    monkeypatch.setattr(state, 'navidrome_index', None)
    monkeypatch.setattr(
        playlists_routes, 'announce_playlists_changed', announce
    )
    monkeypatch.setattr(
        playlist_sync, 'schedule_playlist_refresh_after_delete', refresh
    )
    monkeypatch.setattr(doctor_routes, '_state', {})
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(doctor_routes, '_last', {})
    lib.calls = calls
    return lib


def _groups(stores, count: int) -> list[list[str]]:
    """*count* groups of two copies each, listed by a health check."""

    groups = []
    for i in range(count):
        _file(stores, _keep(i), f'kept {i}'.encode())
        _file(stores, _extra(i), f'extra copy {i}'.encode())
        groups.append([_keep(i), _extra(i)])
    _review(groups)
    return groups


def _review(groups: list[list[str]]) -> None:
    doctor_routes._state['duplicates'] = {
        f: index for index, files in enumerate(groups) for f in files
    }
    doctor_routes._last['health'] = {
        'result': {
            'duplicates': {
                'groups': [
                    {
                        'kind': 'exact',
                        'bytes': 1,
                        'files': [{'file': f, 'bytes': 1} for f in files],
                    }
                    for files in groups
                ],
                'totals': {},
                'kept_apart': 0,
            }
        }
    }


def _merges(groups: list[list[str]]) -> list[doctor_routes.DuplicateMerge]:
    return [
        doctor_routes.DuplicateMerge(keep=files[0], remove=files[1:])
        for files in groups
    ]


def _run(merges, job=None) -> dict:
    return asyncio.run(
        doctor_routes._merge_groups(
            {} if job is None else job, merges, user_id=1
        )
    )


def _m3u(stores, name: str, files: list[str], *, manual: bool = False):
    head = f'#EXTM3U\n{m3u.MANUAL_M3U_MARKER}\n' if manual else '#EXTM3U\n'
    _file(stores, f'{name}.m3u', (head + '\n'.join(files) + '\n').encode())


def _text(stores, name: str) -> str:
    return (stores.root / f'{name}.m3u').read_text(encoding='utf-8')


# --- merging -------------------------------------------------------------


def test_many_groups_are_merged_as_single_merges_would(doctor):
    groups = _groups(doctor, 3)
    _m3u(doctor, 'Chill Mix', [_extra(0), _extra(1)])
    _m3u(doctor, 'Mine', [_extra(2)], manual=True)
    extra_key = file_content_key(doctor.root / _extra(0))
    doctor.likes.like(
        _extra(0), content_key=extra_key, title='Song 0', user_id=1
    )
    doctor.track_index.register(
        SONG_ID, _extra(1), full_path=doctor.root / _extra(1)
    )
    watch = doctor.monitor.add_playlist('37i9dQZF1E4chill', 'Chill', 'url')
    doctor.monitor.mark_track_downloaded(watch.id, SONG_ID, _extra(2))

    result = _run(_merges(groups))

    assert result['merged'] == [
        {'kept': _keep(i), 'removed': [_extra(i)]} for i in range(3)
    ]
    assert result['failed_groups'] == []
    assert result['failed'] == []
    assert result['playlists'] == ['Chill Mix', 'Mine']
    assert result['leftovers'] == []
    assert result['cancelled'] is False
    assert result['trash'] is False
    for i in range(3):
        assert (doctor.root / _keep(i)).exists()
        assert not (doctor.root / _extra(i)).exists()
    assert _keep(0) in _text(doctor, 'Chill Mix')
    assert _keep(1) in _text(doctor, 'Chill Mix')
    assert _keep(2) in _text(doctor, 'Mine')
    assert 'Old/' not in _text(doctor, 'Chill Mix') + _text(doctor, 'Mine')
    with doctor.replacements.connect() as db:
        likes = db.execute('SELECT stored_path FROM liked_tracks').fetchall()
    assert [r[0] for r in likes] == [_keep(0)]
    assert doctor.track_index.lookup(SONG_ID) == _keep(1)
    assert doctor.monitor.get_track_filenames(watch.id)[SONG_ID] == _keep(2)
    # The Doctor's list no longer shows the merged groups.
    review = doctor_routes._last['health']['result']['duplicates']
    assert review['groups'] == []
    assert not doctor_routes._state['duplicates'].keys() & {
        _extra(i) for i in range(3)
    }


def test_the_library_wide_work_runs_once_for_many_groups(doctor):
    groups = _groups(doctor, 4)
    _m3u(doctor, 'A', [_extra(0)])
    _m3u(doctor, 'B', [_extra(1), _extra(2)])
    job: dict = {}

    result = _run(_merges(groups), job)

    assert len(result['merged']) == 4
    calls = doctor.calls
    assert len(calls.published) == 1
    assert calls.refreshed == [{'A', 'B'}]
    assert calls.announced == 1
    assert calls.leftovers == 1
    assert job['progress'] == {'done': 4, 'total': 4, 'step': 'dedupe_publish'}


def test_each_group_keeps_the_copy_it_was_sent_with(doctor):
    groups = _groups(doctor, 2)
    # The second group keeps its "extra" copy instead.
    merges = [
        doctor_routes.DuplicateMerge(keep=_keep(0), remove=[_extra(0)]),
        doctor_routes.DuplicateMerge(keep=_extra(1), remove=[_keep(1)]),
    ]
    assert groups

    result = _run(merges)

    assert [m['kept'] for m in result['merged']] == [_keep(0), _extra(1)]
    assert (doctor.root / _extra(1)).exists()
    assert not (doctor.root / _keep(1)).exists()


# --- failures ------------------------------------------------------------


def test_a_group_that_cannot_be_merged_is_reported_and_the_rest_merge(
    doctor, monkeypatch
):
    groups = _groups(doctor, 4)
    _m3u(doctor, 'Mix', [_extra(1), _extra(3)])
    (doctor.root / _extra(1)).unlink()  # gone since the check
    real_relink = doctor_routes.relink_duplicates

    def relink(plan, stores):
        if plan.keep == _keep(2):
            raise RuntimeError('disk full')
        return real_relink(plan, stores)

    real_many = doctor_routes.relink_many

    def relink_many(plans, stores):
        # The batch's one pass fails too; each group is then tried alone.
        if any(plan.keep == _keep(2) for plan in plans):
            raise RuntimeError('disk full')
        return real_many(plans, stores)

    monkeypatch.setattr(doctor_routes, 'relink_duplicates', relink)
    monkeypatch.setattr(doctor_routes, 'relink_many', relink_many)

    result = _run(_merges(groups))

    assert [m['kept'] for m in result['merged']] == [_keep(0), _keep(3)]
    assert result['failed_groups'] == [
        {
            'keep': _keep(1),
            'code': 'dedupe_missing',
            'file': _extra(1),
            'reason': '',
        },
        {
            'keep': _keep(2),
            'code': 'doctor_failed',
            'file': '',
            'reason': 'disk full',
        },
    ]
    assert (doctor.root / _extra(2)).exists()
    assert not (doctor.root / _extra(3)).exists()
    assert len(doctor.calls.published) == 1
    # Still listed: the copies that are left.
    review = doctor_routes._last['health']['result']['duplicates']
    assert [g['files'][0]['file'] for g in review['groups']] == [
        _keep(1),
        _keep(2),
    ]


def test_copies_that_cannot_be_removed_are_reported(doctor, monkeypatch):
    groups = _groups(doctor, 2)
    _file(doctor, 'Older/Song 1.mp3', b'third copy')
    groups[1].append('Older/Song 1.mp3')
    _file(doctor, 'Older/Song 0.mp3', b'another copy')
    groups[0].append('Older/Song 0.mp3')
    _review(groups)
    real_delete = doctor_routes.delete_library_file
    stuck = {_extra(0), _extra(1), 'Older/Song 1.mp3'}

    def delete(name, ctx, **kwargs):
        if name in stuck:
            return {'deleted': False, 'error': 'Permission denied'}
        return real_delete(name, ctx, **kwargs)

    monkeypatch.setattr(doctor_routes, 'delete_library_file', delete)

    result = _run(_merges(groups))

    # Group 0 lost one of its two copies; group 1 none.
    assert result['merged'] == [
        {'kept': _keep(0), 'removed': ['Older/Song 0.mp3']}
    ]
    assert result['failed'] == [
        {'file': _extra(0), 'error': 'Permission denied'}
    ]
    assert result['failed_groups'] == [
        {
            'keep': _keep(1),
            'code': 'dedupe_remove',
            'file': _extra(1),
            'reason': 'Permission denied',
        }
    ]


def test_a_stop_ends_the_run_and_finishes_the_groups_already_checked(
    doctor, monkeypatch
):
    groups = _groups(doctor, 3)
    _m3u(doctor, 'Mix', [_extra(0), _extra(1)])
    job = {'cancel': False}
    real_check = doctor_routes._checked_group

    async def check(merge, user_id):
        checked = await real_check(merge, user_id)
        job['cancel'] = True  # "Stop" pressed while the first is checked
        return checked

    monkeypatch.setattr(doctor_routes, '_checked_group', check)

    result = _run(_merges(groups), job)

    assert result['merged'] == [{'kept': _keep(0), 'removed': [_extra(0)]}]
    assert result['cancelled'] is True
    assert result['left'] == 2
    assert (doctor.root / _extra(1)).exists()
    assert _extra(1) in _text(doctor, 'Mix')
    assert len(doctor.calls.published) == 1
    assert doctor.calls.refreshed == [{'Mix'}]


def test_a_stop_before_the_first_group_changes_nothing(doctor):
    groups = _groups(doctor, 2)

    result = _run(_merges(groups), {'cancel': True})

    assert result['merged'] == []
    assert result['cancelled'] is True
    assert result['left'] == 2
    assert doctor.calls.published == []


# --- the music trash -----------------------------------------------------


class _Trash:
    """The music trash, as far as a merge sees it: a preview that can
    refuse a copy, and a confirmation that takes the copies away."""

    def __init__(self, root):
        self.root = root
        self.batches: dict[str, list[str]] = {}
        self.published: list[int] = []

    def preview(self, user_id, tracks):
        files = [t['stored'] for t in tracks]
        if any(f.startswith('Uncovered/') for f in files):
            raise TrashError('outside_roots')
        batch = f'batch-{len(self.batches)}'
        self.batches[batch] = files
        return {'confirmation': batch}

    def confirm(self, user_id, batch):
        for name in self.batches[batch]:
            (self.root / name).unlink()
        return []


@pytest.fixture
def trash(monkeypatch, doctor):
    fake = _Trash(doctor.root)

    async def publish():
        fake.published.append(1)

    monkeypatch.setattr(app_state.state, 'library_trash', fake)
    monkeypatch.setattr(
        trash_routes,
        '_selection',
        lambda sel: [{'stored': f} for f in sel.files],
    )
    monkeypatch.setattr(trash_routes, 'publish_changes', publish)
    monkeypatch.setattr(trash_routes, 'wake_worker', lambda: None)
    return fake


def test_each_group_goes_to_the_trash_and_it_is_told_once(doctor, trash):
    groups = _groups(doctor, 3)
    _file(doctor, 'Uncovered/Song 1.mp3', b'outside the trash')
    groups[1] = [_keep(1), 'Uncovered/Song 1.mp3']
    _review(groups)
    _m3u(doctor, 'Mix', ['Uncovered/Song 1.mp3', _extra(2)])

    result = _run(_merges(groups))

    assert [m['kept'] for m in result['merged']] == [_keep(0), _keep(2)]
    assert result['trash'] is True
    assert result['failed_groups'] == [
        {
            'keep': _keep(1),
            'code': 'dedupe_trash',
            'file': '',
            'reason': 'outside_roots',
        }
    ]
    # Refused before anything changed: its playlist still names it.
    assert 'Uncovered/Song 1.mp3' in _text(doctor, 'Mix')
    assert (doctor.root / 'Uncovered/Song 1.mp3').exists()
    assert len(trash.batches) == 2
    assert trash.published == [1]


def test_a_single_merge_answers_as_before(doctor, trash):
    groups = _groups(doctor, 1)
    _m3u(doctor, 'Mix', [_extra(0)])
    job: dict = {}

    result = asyncio.run(
        doctor_routes._merge_duplicates(job, _merges(groups)[0], 1)
    )

    assert result == {
        'kept': _keep(0),
        'removed': [_extra(0)],
        'failed': [],
        'playlists': ['Mix'],
        'trash': True,
        'leftovers': [],
    }
    assert job['progress']['step'] == 'dedupe_remove'
    assert trash.published == [1]
    assert len(doctor.calls.published) == 1


def test_a_refused_single_merge_still_fails_its_job(doctor):
    groups = _groups(doctor, 1)
    (doctor.root / _extra(0)).unlink()

    with pytest.raises(doctor_routes.HTTPException) as refused:
        asyncio.run(doctor_routes._merge_duplicates({}, _merges(groups)[0], 1))

    assert refused.value.status_code == 409
    assert refused.value.detail == {
        'code': 'dedupe_missing',
        'file': _extra(0),
    }
    assert doctor.calls.published == []


# --- the endpoint --------------------------------------------------------


@pytest.fixture
def started(monkeypatch) -> list:
    """The runs the endpoint started (the run itself is tested above)."""

    runs: list = []

    async def merge_groups(job, merges, user_id):
        runs.append([(m.keep, m.remove) for m in merges])
        return {}

    monkeypatch.setattr(doctor_routes, '_merge_groups', merge_groups)
    return runs


@pytest.fixture
def client(tmp_path, monkeypatch, started):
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
    monkeypatch.setattr(
        doctor_routes,
        '_state',
        {
            'duplicates': {
                'a/One.mp3': 0,
                'b/One.mp3': 0,
                'c/One.mp3': 0,
                'd/One.mp3': 0,
                'a/Two.mp3': 1,
                'b/Two.mp3': 1,
            }
        },
    )
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(doctor_routes, '_job', {})
    monkeypatch.setattr(doctor_routes, '_last', {})
    return TestClient(web_app.build_app(), base_url='http://testserver')


URL = '/api/doctor/duplicates/merge-many'


def _admin(client):
    response = client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    assert response.status_code == 200, response.text
    return client


def _merge(keep, *remove):
    return {'keep': keep, 'remove': list(remove)}


def test_merge_many_starts_one_dedupe_job(client, started):
    response = _admin(client).post(
        URL,
        json={
            'merges': [
                _merge('a/One.mp3', 'b/One.mp3', 'c/One.mp3'),
                _merge('b/Two.mp3', 'a/Two.mp3'),
            ]
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()['kind'] == 'dedupe'
    assert started == [
        [
            ('a/One.mp3', ['b/One.mp3', 'c/One.mp3']),
            ('b/Two.mp3', ['a/Two.mp3']),
        ]
    ]


@pytest.mark.parametrize(
    ('merges', 'status', 'code'),
    [
        ([], 422, None),
        ([_merge('a/One.mp3')], 422, None),
        (
            [_merge('a/One.mp3', *[f'x{i}.mp3' for i in range(21)])],
            422,
            None,
        ),
        ([_merge('a/One.mp3', 'a/One.mp3')], 400, 'dedupe_invalid'),
        (
            [
                _merge('a/One.mp3', 'b/One.mp3'),
                _merge('c/One.mp3', 'b/One.mp3'),
            ],
            400,
            'dedupe_twice',
        ),
        (
            # Two merges into one group, each keeping a copy.
            [
                _merge('a/One.mp3', 'b/One.mp3'),
                _merge('c/One.mp3', 'd/One.mp3'),
            ],
            400,
            'dedupe_twice',
        ),
        ([_merge('a/One.mp3', 'a/Two.mp3')], 409, 'dedupe_rescan'),
        ([_merge('a/One.mp3', 'z/Other.mp3')], 409, 'dedupe_rescan'),
    ],
)
def test_merge_many_refuses_what_the_last_check_did_not_group(
    client, started, merges, status, code
):
    response = _admin(client).post(URL, json={'merges': merges})

    assert response.status_code == status, response.text
    if code:
        assert response.json()['detail']['code'] == code
    assert started == []


def test_merge_many_takes_at_most_its_limit_of_groups(client):
    merges = [_merge('a/One.mp3', 'b/One.mp3')] * (
        doctor_routes.MERGE_MANY_MAX + 1
    )

    response = _admin(client).post(URL, json={'merges': merges})

    assert response.status_code == 422


def test_merge_many_waits_for_a_new_check_and_for_the_doctor(
    client, started, monkeypatch
):
    body = {'merges': [_merge('a/One.mp3', 'b/One.mp3')]}
    _admin(client)

    monkeypatch.setattr(doctor_routes, '_stale', {'duplicates'})
    stale = client.post(URL, json=body)
    assert stale.status_code == 409
    assert stale.json()['detail'] == {
        'code': 'rescan_first',
        'section': 'duplicates',
    }

    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(doctor_routes, '_job', {'state': 'running'})
    busy = client.post(URL, json=body)
    assert busy.status_code == 409
    assert busy.json()['detail'] == {'code': 'doctor_busy'}

    monkeypatch.setattr(doctor_routes, '_state', {})
    unchecked = client.post(URL, json=body)
    assert unchecked.status_code == 409
    # No health check since this start: its groups went with a restart.
    assert unchecked.json()['detail']['code'] == 'restarted_since_check'
    assert started == []


def test_merge_many_is_for_admins(client):
    body = {'merges': [_merge('a/One.mp3', 'b/One.mp3')]}

    assert client.post(URL, json=body).status_code == 401


# --- batches -------------------------------------------------------------


def test_references_move_once_per_batch_of_groups(doctor, monkeypatch):
    groups = _groups(doctor, doctor_routes.MERGE_BATCH + 3)
    _m3u(doctor, 'Mix', [_extra(i) for i in range(len(groups))])
    passes = []
    real = duplicate_merge.rewrite_playlists

    def rewrite(*args, **kwargs):
        passes.append(len(args[2]))
        return real(*args, **kwargs)

    monkeypatch.setattr(duplicate_merge, 'rewrite_playlists', rewrite)

    result = _run(_merges(groups))

    # Two playlist passes (25 groups, then 3), not one per group.
    assert passes == [doctor_routes.MERGE_BATCH, 3]
    assert len(result['merged']) == len(groups)
    assert result['failed_groups'] == []
    text = _text(doctor, 'Mix')
    assert 'Old/' not in text
    assert all(_keep(i) in text for i in range(len(groups)))


def test_a_batch_the_pass_refuses_is_merged_group_by_group(
    doctor, monkeypatch
):
    groups = _groups(doctor, 3)

    def refuse(plans, stores):
        raise RuntimeError('disk hiccup')

    monkeypatch.setattr(doctor_routes, 'relink_many', refuse)

    result = _run(_merges(groups))

    assert [m['kept'] for m in result['merged']] == [
        _keep(i) for i in range(3)
    ]
    assert result['failed_groups'] == []


def test_a_group_refused_when_checked_leaves_its_batch_merging(doctor):
    groups = _groups(doctor, 3)
    (doctor.root / _extra(1)).unlink()  # gone since the health check

    result = _run(_merges(groups))

    assert [m['kept'] for m in result['merged']] == [_keep(0), _keep(2)]
    assert [g['keep'] for g in result['failed_groups']] == [_keep(1)]
    assert (doctor.root / _keep(1)).exists()
