"""The Doctor's "Formats to convert": a FLAC in the library becomes an MP3
that takes over everything pointing at it (playlists, the track index,
watches), and the FLAC is removed - as a duplicate merge does.

Real stores on temporary databases and a real FLAC made by ffmpeg.
"""

from __future__ import annotations

import asyncio
import shutil

import pytest
from fastapi import HTTPException
from mutagen.mp3 import MP3

from downtify.playlists import m3u
from downtify.services import playlist_sync
from downtify.services import state as app_state
from downtify.services import usage as usage_service
from downtify.upgrade import format_convert
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import playlists as playlists_routes
from tests.test_duplicate_merge import ONE_DANCE, lib  # noqa: F401  # fixture
from tests.test_format_convert import _flac

pytestmark = pytest.mark.skipif(
    shutil.which('ffmpeg') is None, reason='needs ffmpeg'
)

FLAC_NAME = 'Drake/Drake - One Dance.flac'
MP3_NAME = 'Drake/Drake - One Dance.mp3'


@pytest.fixture
def doctor(monkeypatch, lib):  # noqa: F811  # the fixture above
    async def nothing(*_args, **_kwargs):
        return None

    state = app_state.state
    monkeypatch.setattr(doctor_routes, '_ctx', lambda: lib.ctx)
    monkeypatch.setattr(doctor_routes, '_merge_stores', lambda ctx: lib.merge)
    monkeypatch.setattr(doctor_routes, '_publish_library', lambda ctx: None)
    monkeypatch.setattr(state, 'library_trash', None)
    monkeypatch.setattr(state, 'track_index', lib.track_index)
    monkeypatch.setattr(state, 'playlist_catalog', lib.catalog)
    monkeypatch.setattr(state, 'cover_cache', None)
    monkeypatch.setattr(state, 'metadata_cache', None)
    monkeypatch.setattr(state, 'navidrome_index', None)
    monkeypatch.setattr(state, 'settings', {'bitrate': '320'})
    monkeypatch.setattr(
        playlists_routes, 'announce_playlists_changed', nothing
    )
    monkeypatch.setattr(
        playlist_sync, 'schedule_playlist_refresh_after_delete', nothing
    )
    monkeypatch.setattr(doctor_routes, '_state', {})
    monkeypatch.setattr(doctor_routes, '_stale', set())
    return lib


def _convert(files):
    return asyncio.run(doctor_routes._convert_files({}, files, 1))


def test_a_flac_is_replaced_by_an_mp3_that_keeps_its_references(doctor):
    stores = doctor
    flac = _flac(stores.root / FLAC_NAME)
    stores.track_index.register(ONE_DANCE, FLAC_NAME, full_path=flac)
    (stores.root / 'Chill Mix.m3u').write_text(
        f'#EXTM3U\n#EXTINF:3,One Dance\n{FLAC_NAME}\n', encoding='utf-8'
    )
    (stores.root / 'Mine.m3u').write_text(
        f'#EXTM3U\n{m3u.MANUAL_M3U_MARKER}\n{FLAC_NAME}\n', encoding='utf-8'
    )
    watch = stores.monitor.add_playlist('37i9dQZF1E4chill', 'Chill Mix', 'url')
    stores.monitor.mark_track_downloaded(watch.id, ONE_DANCE, FLAC_NAME)
    size_before = flac.stat().st_size

    result = _convert([FLAC_NAME])

    assert result['failed'] == []
    [done] = result['converted']
    assert (done['file'], done['new_file']) == (FLAC_NAME, MP3_NAME)
    assert done['size_before'] == size_before
    assert not flac.exists()
    mp3 = stores.root / MP3_NAME
    assert round(MP3(str(mp3)).info.bitrate / 1000) == 320
    assert stores.track_index.lookup(ONE_DANCE) == MP3_NAME
    assert stores.monitor.get_track_filenames(watch.id)[ONE_DANCE] == MP3_NAME
    for playlist in ('Chill Mix.m3u', 'Mine.m3u'):
        text = (stores.root / playlist).read_text(encoding='utf-8')
        assert MP3_NAME in text
        assert FLAC_NAME not in text


def test_a_file_that_cannot_be_converted_is_left_alone(doctor):
    stores = doctor
    broken = stores.root / 'Drake' / 'Broken.flac'
    broken.write_bytes(b'not audio')

    result = _convert(['Drake/Broken.flac'])

    assert result['converted'] == []
    assert result['failed'] == [
        {'file': 'Drake/Broken.flac', 'error': 'convert_failed'}
    ]
    assert broken.read_bytes() == b'not audio'
    assert not (stores.root / 'Drake' / 'Broken.mp3').exists()


def test_when_the_swap_is_refused_the_new_mp3_is_removed(doctor, monkeypatch):
    stores = doctor
    flac = _flac(stores.root / FLAC_NAME)

    def refuse(*_args):
        raise doctor_routes.MergeError('dedupe_replacement_pending', FLAC_NAME)

    monkeypatch.setattr(doctor_routes, 'plan_merge', refuse)

    result = _convert([FLAC_NAME])

    assert result['failed'][0]['error'] == 'dedupe_replacement_pending'
    assert flac.exists()
    assert not (stores.root / MP3_NAME).exists()


def test_a_stop_ends_the_run_between_files(doctor):
    stores = doctor
    _flac(stores.root / FLAC_NAME)
    job = {'cancel': True}

    result = asyncio.run(doctor_routes._convert_files(job, [FLAC_NAME], 1))

    assert result['converted'] == []
    assert result['cancelled']
    assert result['left'] == 1


def test_only_files_the_last_scan_listed_can_be_converted(doctor, monkeypatch):
    monkeypatch.setattr(format_convert, 'ffmpeg', lambda: 'ffmpeg')

    with pytest.raises(HTTPException) as err:
        asyncio.run(
            doctor_routes.formats_convert(
                doctor_routes.FormatConvert(files=[FLAC_NAME]), _Admin()
            )
        )

    assert err.value.status_code == 409
    assert err.value.detail['code'] == 'rescan_first'


def test_the_scan_lists_the_chosen_formats(doctor, monkeypatch):
    rows = [
        {'file': FLAC_NAME, 'size': 30_000_000, 'duration': 174},
        {'file': 'Drake/Other.mp3', 'size': 7_000_000, 'duration': 174},
    ]
    monkeypatch.setattr(
        usage_service,
        'usage_library_inputs',
        lambda ctx: {
            'entries': rows,
            'sources': {},
            'slskd_in_place': False,
        },
    )
    monkeypatch.setattr(doctor_routes, '_m3u_infos', lambda ctx: [])
    monkeypatch.setattr(doctor_routes, '_referenced', lambda *a: set())

    found = doctor_routes._formats_found({}, ['flac'])

    assert [f['file'] for f in found['files']] == [FLAC_NAME]
    assert found['count'] == 1
    assert found['estimated'] == 174 * 320 * 1000 // 8
    assert doctor_routes._state['formats'] == {FLAC_NAME}


class _Admin:
    scope: dict = {'state': {}}


def test_an_unexpected_error_on_one_file_does_not_end_the_run(
    doctor, monkeypatch
):
    stores = doctor
    first = _flac(stores.root / 'Drake' / 'First.flac')
    _flac(stores.root / FLAC_NAME)
    stores.track_index.register(ONE_DANCE, FLAC_NAME)
    real = doctor_routes.plan_merge

    def plan(keep, extras, ctx):
        if extras == ['Drake/First.flac']:
            raise RuntimeError('database is locked')
        return real(keep, extras, ctx)

    monkeypatch.setattr(doctor_routes, 'plan_merge', plan)
    published = []
    monkeypatch.setattr(
        doctor_routes, '_publish_library', lambda ctx: published.append(1)
    )

    result = _convert(['Drake/First.flac', FLAC_NAME])

    assert result['failed'] == [
        {
            'file': 'Drake/First.flac',
            'error': 'convert_error',
            'message': 'RuntimeError: database is locked',
        }
    ]
    assert [c['file'] for c in result['converted']] == [FLAC_NAME]
    # The failed file is left as it was, its MP3 removed.
    assert first.exists()
    assert not (stores.root / 'Drake' / 'First.mp3').exists()
    assert (stores.root / MP3_NAME).exists()
    assert published == [1]


def test_a_run_that_breaks_still_publishes_what_it_converted(
    doctor, monkeypatch
):
    stores = doctor
    _flac(stores.root / FLAC_NAME)
    stores.track_index.register(ONE_DANCE, FLAC_NAME)
    published = []
    monkeypatch.setattr(
        doctor_routes, '_publish_library', lambda ctx: published.append(1)
    )
    real_step = doctor_routes._step

    def step(job, name, done=0, total=0, **extra):
        if name == 'convert' and done == 1:
            raise RuntimeError('boom')
        real_step(job, name, done, total, **extra)

    monkeypatch.setattr(doctor_routes, '_step', step)

    with pytest.raises(RuntimeError):
        _convert([FLAC_NAME, 'Drake/Later.flac'])

    assert published == [1]
    assert FLAC_NAME not in doctor_routes._state.get('formats', set())


def test_a_song_that_is_playing_is_not_converted(doctor, monkeypatch):
    stores = doctor
    flac = _flac(stores.root / FLAC_NAME)

    def busy(files):
        raise doctor_routes.TrashError('track_is_playing')

    monkeypatch.setattr(app_state.state, 'library_trash', object())
    monkeypatch.setattr(doctor_routes.trash_routes, 'ensure_idle', busy)

    result = _convert([FLAC_NAME])

    assert result['failed'] == [
        {'file': FLAC_NAME, 'error': 'convert_playing'}
    ]
    assert flac.exists()
    assert not (stores.root / MP3_NAME).exists()


def test_the_scan_counts_copies_in_slskds_folder_apart(doctor, monkeypatch):
    rows = [
        {'file': FLAC_NAME, 'size': 30_000_000, 'duration': 174},
        {'file': 'slskd/Drake/One Dance.flac', 'size': 29_000_000},
    ]
    monkeypatch.setattr(
        usage_service,
        'usage_library_inputs',
        lambda ctx: {
            'entries': rows,
            'sources': {},
            'slskd_in_place': False,
        },
    )
    monkeypatch.setattr(doctor_routes, '_m3u_infos', lambda ctx: [])
    monkeypatch.setattr(doctor_routes, '_referenced', lambda *a: set())

    found = doctor_routes._formats_found({}, ['flac'])

    assert found['count'] == 1
    assert found['leftovers'] == 1
    assert found['leftover_bytes'] == 29_000_000


def test_a_batch_walks_the_playlists_once_for_all_its_files(
    doctor, monkeypatch
):
    """Handing over walks and reads every playlist: once a batch, not
    once a file (minutes a file on a big library)."""

    stores = doctor
    names = [f'Drake/Song {n}.flac' for n in range(3)]
    for name in names:
        _flac(stores.root / name)
    (stores.root / 'Mix.m3u').write_text(
        '#EXTM3U\n' + ''.join(f'{n}\n' for n in names), encoding='utf-8'
    )
    batches = []
    real = doctor_routes.relink_many

    def relink(plans, merge_stores):
        batches.append(len(plans))
        return real(plans, merge_stores)

    monkeypatch.setattr(doctor_routes, 'relink_many', relink)

    result = _convert(names)

    assert result['failed'] == []
    assert len(result['converted']) == 3
    assert batches == [3]
    text = (stores.root / 'Mix.m3u').read_text(encoding='utf-8')
    for name in names:
        assert name not in text
        assert name.replace('.flac', '.mp3') in text


def test_files_are_handed_over_in_batches(doctor, monkeypatch):
    stores = doctor
    names = [f'Drake/Song {n}.flac' for n in range(5)]
    for name in names:
        _flac(stores.root / name)
    monkeypatch.setattr(doctor_routes, 'CONVERT_BATCH', 2)
    batches = []
    real = doctor_routes.relink_many
    monkeypatch.setattr(
        doctor_routes,
        'relink_many',
        lambda plans, s: batches.append(len(plans)) or real(plans, s),
    )

    result = _convert(names)

    assert len(result['converted']) == 5
    assert batches == [2, 2, 1]


def test_a_stop_mid_batch_still_hands_over_what_was_made(doctor, monkeypatch):
    stores = doctor
    names = ['Drake/A.flac', 'Drake/B.flac']
    for name in names:
        _flac(stores.root / name)
    job = {}
    real_step = doctor_routes._step

    def step(j, name, done=0, total=0, **extra):
        if name == 'convert' and done == 1:
            j['cancel'] = True
        real_step(j, name, done, total, **extra)

    monkeypatch.setattr(doctor_routes, '_step', step)
    result = asyncio.run(doctor_routes._convert_files(job, names, 1))

    # A was made before the stop; B is the step the stop came on, and is
    # still converted with the batch.
    assert {c['file'] for c in result['converted']} >= {'Drake/A.flac'}
    for item in result['converted']:
        assert not (stores.root / item['file']).exists()
        assert (stores.root / item['new_file']).exists()
    # No MP3 is left beside an original.
    for name in names:
        mp3 = stores.root / name.replace('.flac', '.mp3')
        assert not ((stores.root / name).exists() and mp3.exists())


def test_a_refused_batch_hand_over_removes_every_new_mp3(doctor, monkeypatch):
    stores = doctor
    names = ['Drake/A.flac', 'Drake/B.flac']
    for name in names:
        _flac(stores.root / name)

    def refuse(plans, merge_stores):
        raise doctor_routes.MergeError('dedupe_replacement_pending', names[0])

    monkeypatch.setattr(doctor_routes, 'relink_many', refuse)

    result = _convert(names)

    assert result['converted'] == []
    assert [f['error'] for f in result['failed']] == [
        'dedupe_replacement_pending'
    ] * 2
    for name in names:
        assert (stores.root / name).exists()
        assert not (stores.root / name.replace('.flac', '.mp3')).exists()


class _Trash:
    def __init__(self, root, refuse_preview=False):
        self.root = root
        self.refuse_preview = refuse_preview
        self.previews = []
        self.moved = []

    def preview(self, user_id, tracks):
        if self.refuse_preview and len(tracks) > 1:
            raise doctor_routes.TrashError('track_is_playing')
        self.previews.append(list(tracks))
        return {'confirmation': f'batch-{len(self.previews)}'}

    def confirm(self, user_id, batch):
        tracks = self.previews[int(batch.split('-')[1]) - 1]
        for name in tracks:
            (self.root / name).unlink()
            self.moved.append(name)


def _with_trash(monkeypatch, stores, trash):
    monkeypatch.setattr(app_state.state, 'library_trash', trash)
    monkeypatch.setattr(
        doctor_routes.trash_routes, 'ensure_idle', lambda files: None
    )
    monkeypatch.setattr(
        doctor_routes.trash_routes,
        '_selection',
        lambda selection: list(selection.files),
    )

    async def nothing():
        return None

    monkeypatch.setattr(doctor_routes.trash_routes, 'publish_changes', nothing)
    monkeypatch.setattr(
        doctor_routes.trash_routes, 'wake_worker', lambda: None
    )


def test_a_batch_goes_to_the_music_trash_in_one_move(doctor, monkeypatch):
    stores = doctor
    names = ['Drake/A.flac', 'Drake/B.flac']
    for name in names:
        _flac(stores.root / name)
    trash = _Trash(stores.root)
    _with_trash(monkeypatch, stores, trash)

    result = _convert(names)

    assert len(result['converted']) == 2
    assert trash.previews == [names]
    assert sorted(trash.moved) == names


def test_a_batch_the_trash_refuses_is_handed_over_one_by_one(
    doctor, monkeypatch
):
    stores = doctor
    names = ['Drake/A.flac', 'Drake/B.flac']
    for name in names:
        _flac(stores.root / name)
    trash = _Trash(stores.root, refuse_preview=True)
    _with_trash(monkeypatch, stores, trash)

    result = _convert(names)

    assert len(result['converted']) == 2
    assert trash.previews == [['Drake/A.flac'], ['Drake/B.flac']]


def test_the_progress_says_converted_failed_and_the_file_it_is_on(
    doctor, monkeypatch
):
    stores = doctor
    _flac(stores.root / 'Drake/A.flac')
    (stores.root / 'Drake' / 'Broken.flac').write_bytes(b'not audio')
    _flac(stores.root / 'Drake/C.flac')
    seen = []
    real_step = doctor_routes._step

    def step(job, name, done=0, total=0, **extra):
        real_step(job, name, done, total, **extra)
        seen.append(dict(job['progress']))

    monkeypatch.setattr(doctor_routes, '_step', step)
    monkeypatch.setattr(doctor_routes, 'CONVERT_BATCH', 2)

    _convert(['Drake/A.flac', 'Drake/Broken.flac', 'Drake/C.flac'])

    converting = [p for p in seen if p['step'] == 'convert']
    assert [p['file'] for p in converting] == [
        'Drake/A.flac',
        'Drake/Broken.flac',
        'Drake/C.flac',
    ]
    # A counts as soon as its MP3 is made; Broken failed.
    assert (converting[1]['converted'], converting[1]['failed']) == (1, 0)
    assert (converting[2]['converted'], converting[2]['failed']) == (1, 1)
    assert [p['step'] for p in seen].count('convert_handover') == 2
    last = seen[-1]
    assert last['step'] == 'convert_publish'
    assert (last['converted'], last['failed'], last['file']) == (2, 1, '')


def test_a_run_resumed_after_a_restart_goes_on_with_what_is_left(
    doctor, monkeypatch
):
    """The scan's list goes with a restart; the run the line resumes from
    its saved options goes on with its files still to convert, instead of
    failing with "check again first". One converted before the restart
    (its MP3 is there, the FLAC gone) and one gone are left out."""

    monkeypatch.setattr(format_convert, 'ffmpeg', lambda: 'ffmpeg')
    left = 'Drake/Drake - Hotline Bling.flac'
    (doctor.root / 'Drake').mkdir(parents=True, exist_ok=True)
    _flac(doctor.root / left)
    (doctor.root / MP3_NAME).write_bytes(b'converted before the restart')
    assert 'formats' not in doctor_routes._state  # no scan since start
    started = []

    async def convert(job, files, user_id):
        started.append(files)
        return {}

    monkeypatch.setattr(doctor_routes, '_convert_files', convert)
    monkeypatch.setattr(
        doctor_routes, '_start', lambda kind, work: asyncio.run(work({}))
    )

    start = doctor_routes._convert_start(
        [FLAC_NAME, left, 'Gone/Gone - Song.flac'], 1
    )
    start()

    assert started == [[left]]


def test_a_resumed_run_with_nothing_left_asks_for_a_new_scan(
    doctor, monkeypatch
):
    monkeypatch.setattr(format_convert, 'ffmpeg', lambda: 'ffmpeg')

    with pytest.raises(HTTPException) as err:
        doctor_routes._convert_start([FLAC_NAME], 1)

    assert err.value.detail['code'] == 'restarted_since_check'
