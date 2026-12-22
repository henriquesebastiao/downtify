"""Picking a Soulseek file by hand in "Replace audio"
(downtify/upgrade/soulseek_pick.py and /api/library/replace/soulseek)."""

from __future__ import annotations

import asyncio
import os
import shutil
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from downtify.library import library_only
from downtify.library.metadata import read_audio_metadata
from downtify.maintenance import jobs
from downtify.services import state as app_state
from downtify.sources import slskd
from downtify.upgrade import audio_replace, soulseek_pick
from downtify.upgrade import low_bitrate as lb
from downtify.upgrade.hand_replaced import HandReplacedFiles
from downtify.web.routes import library_tools
from tests.test_audio_replace import _audio, _tagged, client  # noqa: F401

_needs_ffmpeg = pytest.mark.skipif(
    shutil.which('ffmpeg') is None, reason='no ffmpeg'
)
ENTRY = {
    'title': 'Halo',
    'artist': 'Beyonce',
    'album': 'I Am... Sasha Fierce',
    'duration': 261,
}
SETTINGS = {
    'enabled': True,
    'base_url': 'http://slskd',
    'api_key': 'placeholder',
}


def _file(name, *, kbps=320, length=261, size=9_000_000, **extra):
    return {
        'filename': name,
        'bitRate': kbps,
        'length': length,
        'size': size,
        **extra,
    }


def _peer(name, files, *, free=True, queue=0, **extra):
    return {
        'username': name,
        'fileCount': len(files),
        'hasFreeUploadSlot': free,
        'queueLength': queue,
        'files': files,
        **extra,
    }


class Client:
    """An slskd that answers each search with the next of *answers*."""

    def __init__(self, *answers, up=True):
        self.answers = list(answers)
        self.up = up
        self.asked = []
        self.deleted = []
        self.last_search_empty = False

    @staticmethod
    def configured():
        return True

    def can_connect(self):
        return self.up

    def start_search(self, query):
        self.asked.append(query)
        return f'search-{len(self.asked)}' if self.answers else None

    def wait_search_complete(self, search_id, label, **_kw):
        self.last_search_empty = not self.answers[0]
        if self.last_search_empty:
            self.answers.pop(0)
            return False
        return True

    def search_responses(self, search_id):
        return self.answers.pop(0)

    def delete_search(self, search_id):
        self.deleted.append(search_id)


# ── Searching ───────────────────────────────────────────────────────────


def test_every_file_is_listed_the_likely_ones_first():
    answer = [
        _peer(
            'one',
            [
                _file('Music\\Beyonce\\Halo (Live).mp3', length=300),
                _file('Music\\Beyonce\\Halo.mp3'),
                _file('Music\\Beyonce\\cover.jpg'),
            ],
        ),
        _peer('busy', [_file('x\\Beyonce - Halo.flac')], free=False, queue=4),
    ]
    rows = soulseek_pick.search_files(ENTRY, SETTINGS, client=Client(answer))

    names = [Path(r['filename'].replace('\\', '/')).name for r in rows]
    assert names == ['Halo.mp3', 'Beyonce - Halo.flac', 'Halo (Live).mp3']
    shown = [soulseek_pick.public_file(r, 261) for r in rows]
    assert [s['matches'] for s in shown] == [True, True, False]
    assert shown[1]['queue'] == 4
    assert shown[1]['free_slot'] is False
    assert shown[2]['duration_diff'] == 39
    assert 'score' not in shown[0]


def test_the_length_of_wrong_audio_does_not_decide_the_match():
    """The track holds a 6-minute live cut; the right one is shorter."""

    answer = [_peer('one', [_file('Beyonce - Halo.mp3', length=261)])]
    entry = {**ENTRY, 'duration': 372}
    (row,) = soulseek_pick.search_files(entry, SETTINGS, client=Client(answer))
    shown = soulseek_pick.public_file(row, 372)
    assert shown['matches'] is True
    assert shown['duration_diff'] == -111


@pytest.mark.parametrize(
    ('fmt', 'order'),
    [
        ('mp3', ['320.mp3', 'x.flac', '192.mp3']),
        ('flac', ['x.flac', '320.mp3', '192.mp3']),
    ],
)
def test_full_quality_in_the_tracks_own_format_comes_first(fmt, order):
    files = [
        _file('Beyonce - Halo 192.mp3', kbps=192),
        _file('Beyonce - Halo x.flac', kbps=0),
        _file('Beyonce - Halo 320.mp3'),
    ]
    rows = soulseek_pick.search_files(
        ENTRY, SETTINGS, fmt=fmt, client=Client([_peer('one', files)])
    )
    assert [r['filename'].split()[-1] for r in rows] == order


def test_locked_files_and_repeats_are_left_out():
    answer = [
        _peer(
            'one',
            [
                _file('a\\Halo.mp3'),
                _file('b\\Halo.mp3'),
                _file('c\\Halo 2.mp3', isLocked=True),
                _file('d\\Halo 3.mp3'),
            ],
            lockedFiles=[{'filename': 'd\\Halo 3.mp3'}],
        )
    ]
    rows = soulseek_pick.search_files(ENTRY, SETTINGS, client=Client(answer))
    assert [r['filename'] for r in rows] == ['a\\Halo.mp3']


def test_the_tags_are_searched_until_something_is_found():
    fake = Client([], [_peer('one', [_file('Halo.mp3')])])
    rows = soulseek_pick.search_files(ENTRY, SETTINGS, client=fake)
    assert len(rows) == 1
    assert len(fake.asked) == 2
    # slskd isn't left with old searches.
    assert fake.deleted == ['search-1', 'search-2']


def test_typed_words_are_searched_as_typed_and_only_once():
    fake = Client([])
    found = soulseek_pick.search_files(
        ENTRY, SETTINGS, 'halo (homecoming)', client=fake
    )
    assert found == []
    assert fake.asked == ['halo homecoming']


@pytest.mark.parametrize(
    ('settings', 'fake', 'code'),
    [
        ({**SETTINGS, 'enabled': False}, Client([]), 'slskd_off'),
        (SETTINGS, Client([], up=False), 'slskd_unreachable'),
        # slskd refused every search: that isn't "nobody has it".
        (SETTINGS, Client(), 'search_failed'),
    ],
)
def test_a_search_that_could_not_run_says_why(settings, fake, code):
    with pytest.raises(lb.UpgradeError) as caught:
        soulseek_pick.search_files(ENTRY, settings, client=fake)
    assert caught.value.code == code


def test_a_new_search_ends_the_one_before():
    searches = soulseek_pick.Searches()
    old = searches.begin('a.mp3', 'one')
    new = searches.begin('a.mp3', 'two')
    with pytest.raises(soulseek_pick.Superseded):
        old()
    searches.finish('a.mp3', old, [{'username': 'x', 'filename': 'y.mp3'}])
    assert searches.view('a.mp3')['state'] == 'searching'

    row = {'username': 'peer', 'filename': 'Halo.mp3', 'size': 5}
    searches.finish('a.mp3', new, [row], 261)
    view = searches.view('a.mp3')
    assert (view['state'], view['query']) == ('done', 'two')
    file_id = view['files'][0]['id']
    # Closing the dialog ends the search; a retry still knows the file.
    assert searches.forget('a.mp3') is True
    assert searches.view('a.mp3')['state'] == 'none'
    assert searches.file(file_id) == row
    assert searches.file('made-up') is None


def test_only_so_many_files_are_remembered(monkeypatch):
    monkeypatch.setattr(soulseek_pick, 'KEPT_FILES', 2)
    monkeypatch.setattr(soulseek_pick, 'KEPT_SEARCHES', 1)
    searches = soulseek_pick.Searches()
    rows = [{'username': 'p', 'filename': f'{n}.mp3'} for n in range(3)]
    searches.finish('a.mp3', searches.begin('a.mp3', ''), rows)
    searches.begin('b.mp3', '')
    assert searches.file(lb.candidate_id(rows[0])) is None
    assert searches.file(lb.candidate_id(rows[2]))['filename'] == '2.mp3'
    assert searches.view('a.mp3')['state'] == 'none'


# ── Replacing ───────────────────────────────────────────────────────────


@pytest.fixture
def transfer(monkeypatch, tmp_path):
    """slskd's folder, and what lands in it when a file is asked for."""

    folder = tmp_path / 'slskd'
    folder.mkdir()
    asked = []

    def fetch(song, settings, row, **kw):
        asked.append((song, row, kw))
        path = folder / Path(row['filename'].replace('\\', '/')).name
        _audio(path, 5)
        assert not kw['skip'](path)
        return path

    monkeypatch.setattr(lb, 'fetch_candidate', fetch)
    return SimpleNamespace(
        folder=folder, asked=asked, settings={'source_dir': str(folder)}
    )


@_needs_ffmpeg
@pytest.mark.parametrize('name', ['Halo.mp3', 'Halo.flac'])
def test_the_picked_file_becomes_the_tracks_audio(tmp_path, transfer, name):
    target = _tagged(tmp_path / 'music' / 'Roads.mp3', seconds=2)
    before = target.stat().st_mtime
    row = {'username': 'peer', 'filename': f'Album\\{name}', 'size': 1}

    result = soulseek_pick.replace_with_file(target, row, transfer.settings)

    after = read_audio_metadata(target)
    assert after['title'] == 'Roads'
    assert after['duration'] > 4
    assert target.stat().st_mtime == pytest.approx(before, abs=1)
    assert result['converted'] is (name != 'Halo.mp3')
    # Nothing left over to join the library as a second song.
    assert list(transfer.folder.iterdir()) == []
    assert [p.name for p in target.parent.glob('Roads*.mp3')] == ['Roads.mp3']
    # Chosen by hand: its tags may say anything.
    assert transfer.asked[0][2]['check_tags'] is False


@_needs_ffmpeg
def test_a_file_that_is_not_audio_changes_nothing(
    tmp_path, transfer, monkeypatch
):
    target = _tagged(tmp_path / 'Roads.mp3', seconds=1)
    original = target.read_bytes()

    def fetch(song, settings, row, **kw):
        path = transfer.folder / 'Halo.mp3'
        path.write_bytes(b'not audio' * 100)
        return path

    monkeypatch.setattr(lb, 'fetch_candidate', fetch)
    with pytest.raises(audio_replace.ReplaceError, match='not readable'):
        soulseek_pick.replace_with_file(
            target,
            {'username': 'p', 'filename': 'Halo.mp3'},
            transfer.settings,
        )
    assert target.read_bytes() == original
    assert list(transfer.folder.iterdir()) == []


@pytest.mark.parametrize(
    ('code', 'words'),
    [('enqueue_failed', 'did not accept'), ('transfer_failed', 'in time')],
)
def test_a_peer_that_does_not_deliver_is_said_plainly(
    tmp_path, monkeypatch, code, words
):
    def fetch(*_a, **_k):
        raise lb.UpgradeError(code)

    monkeypatch.setattr(lb, 'fetch_candidate', fetch)
    target = tmp_path / 'Roads.mp3'
    target.write_bytes(b'x')
    with pytest.raises(audio_replace.ReplaceError, match=words):
        soulseek_pick.replace_with_file(
            target, {'username': 'p', 'filename': 'a.mp3'}, {}
        )
    assert target.read_bytes() == b'x'


def test_the_track_itself_is_never_taken_for_the_transfer(tmp_path):
    target = tmp_path / 'Halo.mp3'
    target.write_bytes(b'x')
    older = tmp_path / 'older.mp3'
    older.write_bytes(b'x')
    os.utime(older, (time.time() - 60, time.time() - 60))
    skip = soulseek_pick._not_the_transfer(target)
    fresh = tmp_path / 'fresh.mp3'
    fresh.write_bytes(b'x')
    assert skip(target)
    assert skip(older)
    assert skip(tmp_path / 'gone.mp3')
    assert not skip(fresh)


def test_a_hand_picked_file_is_not_refused_for_its_tags(tmp_path, monkeypatch):
    found = tmp_path / 'x.mp3'
    fake = SimpleNamespace(
        configured=lambda: True,
        can_connect=lambda: True,
        enqueue_download=lambda row: True,
    )
    monkeypatch.setattr(slskd, '_search_roots', lambda s, c: [tmp_path])
    monkeypatch.setattr(slskd, '_wait_for_slskd_file', lambda *a, **k: found)
    monkeypatch.setattr(
        slskd, 'verify_downloaded_file_matches_spotify', lambda *a: False
    )
    row = {'username': 'p', 'filename': 'x.mp3'}
    song = {'name': 'Halo', 'artists': ['Beyonce']}
    got = lb.fetch_candidate(song, {}, row, client=fake, check_tags=False)
    assert got == found
    with pytest.raises(lb.UpgradeError) as caught:
        lb.fetch_candidate(song, {}, row, client=fake)
    assert caught.value.code == 'tag_mismatch'


# ── Over HTTP ───────────────────────────────────────────────────────────


@pytest.fixture
def web(client, monkeypatch, tmp_path):  # noqa: F811
    """The app with slskd set up, and its background work run by hand."""

    monkeypatch.setattr(library_tools, '_soulseek', soulseek_pick.Searches())
    monkeypatch.setattr(
        app_state.state.downloader,
        'slskd_settings',
        {**SETTINGS, 'source_dir': ''},
        raising=False,
    )
    monkeypatch.setattr(
        app_state.state, 'hand_replaced', HandReplacedFiles(tmp_path / 'h.db')
    )
    client.spawned = []
    monkeypatch.setattr(
        app_state,
        'spawn_task',
        lambda coro, name=None: client.spawned.append(coro),
    )
    return client


URL = '/api/library/replace/soulseek'


@_needs_ffmpeg
def test_search_then_replace_with_a_file(web, monkeypatch, transfer):
    target = _tagged(web.downloads / 'Roads.mp3', seconds=2)
    asked = []

    def search(entry, settings, query, *, fmt, cancel_check):
        asked.append((query, fmt))
        return [
            {
                'username': 'peer',
                'filename': 'Dummy\\Roads.mp3',
                'size': 7,
                'length': 303,
            }
        ]

    monkeypatch.setattr(soulseek_pick, 'search_files', search)
    # The box's own text is the track's tags, not typed words.
    started = web.post(
        URL, json={'file': 'Roads.mp3', 'query': 'Portishead - Roads'}
    ).json()
    assert started['state'] == 'searching'
    assert started['available'] is True
    asyncio.run(web.spawned.pop())
    assert asked == [('', 'mp3')]
    found = web.get(URL, params={'file': 'Roads.mp3'}).json()
    assert found['state'] == 'done'
    assert found['files'][0]['username'] == 'peer'

    made_up = web.post(
        '/api/library/replace', json={'file': 'Roads.mp3', 'soulseek': 'nope'}
    )
    assert made_up.status_code == 404
    monkeypatch.setattr(app_state.state, 'loop', None)
    job_id = web.post(
        '/api/library/replace',
        json={'file': 'Roads.mp3', 'soulseek': found['files'][0]['id']},
    ).json()['job_id']
    asyncio.run(web.spawned.pop())

    job = app_state.state.download_jobs[job_id]
    assert job['status'] == 'done', job
    assert job['song']['replace'] == {
        'file': 'Roads.mp3',
        'soulseek': found['files'][0]['id'],
    }
    assert read_audio_metadata(target)['duration'] > 4
    kept = web.get(
        '/api/library/replace/protected', params={'file': 'Roads.mp3'}
    ).json()
    assert kept['hand_replaced']['source'] == 'slskd'


def test_a_failed_search_and_a_closed_dialog(web, monkeypatch):
    web.downloads.mkdir(parents=True, exist_ok=True)
    (web.downloads / 'Roads.mp3').write_bytes(b'')

    def search(*_a, **_k):
        raise lb.UpgradeError('slskd_unreachable')

    monkeypatch.setattr(soulseek_pick, 'search_files', search)
    web.post(URL, json={'file': 'Roads.mp3', 'query': 'roads live'})
    asyncio.run(web.spawned.pop())
    view = web.get(URL, params={'file': 'Roads.mp3'}).json()
    assert (view['state'], view['error']) == ('error', 'slskd_unreachable')
    assert view['query'] == 'roads live'

    gone = web.delete(URL, params={'file': 'Roads.mp3'}).json()
    assert gone == {'file': 'Roads.mp3', 'stopped': True}
    assert web.get(URL, params={'file': 'Roads.mp3'}).json()['state'] == 'none'
    assert web.post(URL, json={'file': 'no.mp3'}).status_code == 404


def test_without_slskd_the_dialog_does_not_offer_it(web, monkeypatch):
    monkeypatch.setattr(app_state.state.downloader, 'slskd_settings', {})
    assert web.get(URL, params={'file': 'a.mp3'}).json()['available'] is False
    assert web.post(URL, json={'file': 'a.mp3'}).status_code == 409


def test_a_replacement_that_waited_is_rebuilt_after_a_restart(monkeypatch):
    started = []
    monkeypatch.setattr(
        library_tools,
        '_start_soulseek_replacement',
        lambda file, row: started.append((file, row)),
    )
    row = {'id': 'x', 'username': 'p', 'filename': 'a.mp3', 'size': 1}
    options = {'file': 'Roads.mp3', 'soulseek': row}
    jobs.get('replace_audio').build(options)()
    assert started == [('Roads.mp3', row)]


def test_library_only_mode_does_not_reach_soulseek():
    assert URL in ' '.join(
        str(v)
        for name, v in vars(library_only).items()
        if name.isupper() and isinstance(v, (tuple, set, frozenset))
    )
