"""Finding the library files that came from YouTube."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from downtify.downloads.file_providers import FileProviders
from downtify.library.catalog import entry_content_key
from downtify.sources import slskd
from downtify.upgrade import low_bitrate as lb
from downtify.upgrade import youtube_upgrade as yu
from downtify.upgrade.true_quality import Verdict
from downtify.upgrade.youtube_store import YoutubeUpgradeStore


def _entry(file, codec='mp3', size=4000):
    return {
        'file': file,
        'title': file,
        'artist': 'A',
        'codec': codec,
        'bitrate': 320000,
        'size': size,
    }


def _entries(*items):
    return {item['file']: item for item in items}


def test_recorded_youtube_files_are_found_at_128():
    entries = _entries(
        _entry('a.mp3'), _entry('b.m4a', 'aac'), _entry('c.mp3')
    )
    providers = {
        'a.mp3': 'youtube-music',
        'b.m4a': 'youtube',
        'c.mp3': 'deemix',
    }

    rows = yu.find_by_source(entries, providers)

    assert sorted(row['file'] for row in rows) == ['a.mp3', 'b.m4a']
    by_file = {row['file']: row for row in rows}
    assert by_file['a.mp3']['source'] == 'youtube-music'
    assert by_file['b.m4a']['source'] == 'youtube'
    assert all(row['real_kbps'] == yu.YOUTUBE_REAL_KBPS == 128 for row in rows)
    assert by_file['a.mp3']['content_key'] == entry_content_key(
        entries['a.mp3']
    )


def test_lossless_and_slskd_files_are_never_found():
    entries = _entries(
        _entry('a.flac', 'flac'),
        _entry('b.wav', 'wav'),
        _entry('c.mp3'),
        _entry('d.mp3'),
        _entry('e.mp3'),
    )
    providers = {
        'a.flac': 'youtube',
        'b.wav': 'youtube-music',
        'c.mp3': 'slskd',
        'd.mp3': 'folder',
        'e.mp3': 'soundcloud',
    }

    assert yu.find_by_source(entries, providers) == []
    assert yu.untracked_lossy(entries, providers, set()) == []


def test_untracked_lossy_skips_sourced_lossless_and_analysed():
    entries = _entries(
        _entry('new.mp3', size=1),
        _entry('done.mp3', size=2),
        _entry('lossless.flac', 'flac', size=3),
        _entry('yt.mp3', size=4),
    )
    providers = {'yt.mp3': 'youtube'}
    analysed = {entry_content_key(entries['done.mp3'])}

    rows = yu.untracked_lossy(entries, providers, analysed)

    assert [row['file'] for row in rows] == ['new.mp3']


def test_untracked_low_file_is_queued_and_full_is_fine(tmp_path):
    store = YoutubeUpgradeStore(tmp_path / 'lib.db')
    rows = [
        {'file': 'low.mp3', 'content_key': 'k1'},
        {'file': 'full.mp3', 'content_key': 'k2'},
        {'file': 'odd.mp3', 'content_key': 'k3'},
        {'file': 'gone.mp3', 'content_key': 'k4'},
    ]
    verdicts = {
        'low.mp3': Verdict('low', 128, 16000, 'cutoff 16 kHz'),
        'full.mp3': Verdict('full', 320, 20000, ''),
        'odd.mp3': Verdict('unsure', 0, 0, 'short'),
    }
    seen = []

    def resolve(file):
        return None if file == 'gone.mp3' else Path('/lib') / file

    def analyse(path):
        seen.append(path.name)
        return verdicts[path.name]

    count = yu.analyse_untracked(
        rows, store, resolve=resolve, analyse=analyse, stop=lambda: False
    )

    assert count == 3
    assert sorted(seen) == ['full.mp3', 'low.mp3', 'odd.mp3']
    by_file = {
        row['file']: row
        for status in ('waiting', 'fine')
        for row in store.rows(status)
    }
    assert set(by_file) == {'low.mp3', 'full.mp3', 'odd.mp3'}
    low = by_file['low.mp3']
    assert (low['status'], low['source'], low['real_kbps']) == (
        'waiting',
        'analysed',
        128,
    )
    assert low['detail'] == 'cutoff 16 kHz'
    assert (by_file['full.mp3']['status'], by_file['full.mp3']['reason']) == (
        'fine',
        'full',
    )
    assert (by_file['odd.mp3']['status'], by_file['odd.mp3']['reason']) == (
        'fine',
        'unsure',
    )
    assert store.analysed_keys() >= {'k1', 'k2', 'k3'}


def test_analyse_stops_between_files(tmp_path):
    store = YoutubeUpgradeStore(tmp_path / 'lib.db')
    rows = [{'file': f'{n}.mp3', 'content_key': n} for n in 'abc']
    calls = []

    def analyse(path):
        calls.append(path.name)
        return Verdict('full', 320, 20000, '')

    count = yu.analyse_untracked(
        rows,
        store,
        resolve=Path,
        analyse=analyse,
        stop=lambda: len(calls) >= 1,
    )

    assert count == 1
    assert calls == ['a.mp3']


def test_upgraded_file_is_never_found_again(tmp_path):
    providers_db = FileProviders(tmp_path / 'providers.db')
    old = _entry('old.mp3', size=10)
    new = _entry('new.flac', 'flac', size=20)
    new_mp3 = _entry('new.mp3', size=30)
    entries = _entries(new, new_mp3)
    # The upgrade's new copy is recorded as slskd, so it is sourced.
    providers_db.record(entry_content_key(new), 'new.flac', 'slskd')
    providers_db.record(entry_content_key(new_mp3), 'new.mp3', 'slskd')
    keys = {f: entry_content_key(e) for f, e in entries.items()}
    providers = providers_db.lookup(keys)

    assert yu.find_by_source(entries, providers) == []
    assert yu.untracked_lossy(entries, providers, set()) == []
    assert old['file'] not in entries


@pytest.mark.parametrize('file', ['x.mp3', 'x.flac'])
def test_untracked_needs_no_recorded_source(file):
    entries = _entries(
        _entry(file, 'flac' if file.endswith('flac') else 'mp3')
    )
    rows = yu.untracked_lossy(entries, {}, set())
    assert bool(rows) is file.endswith('mp3')


def test_path_guessed_sources_are_never_found_or_analysed():
    entries = _entries(
        _entry('slskd/x.mp3', size=1),
        _entry('ext/y.mp3', size=2),
        _entry('slskd\\z.mp3', size=3),
    )

    assert yu.find_by_source(entries, {}) == []
    assert yu.untracked_lossy(entries, {}, set()) == []


def test_providers_lookup_tolerates_backslashes():
    entries = _entries(_entry('a\\b.mp3'))

    rows = yu.find_by_source(entries, {'a/b.mp3': 'youtube'})

    assert [row['file'] for row in rows] == ['a\\b.mp3']


# ── Upgrading one file ──────────────────────────────────────────────────

FFMPEG = shutil.which('ffmpeg')
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason='needs ffmpeg')

SONG = {
    'name': 'Halo',
    'artists': ['Beyonce'],
    'album_name': 'I Am... Sasha Fierce',
    'duration': 261,
}
HALO = 'Beyonce\\Beyonce - I Am... Sasha Fierce\\Beyonce - Halo.mp3'


def _peer_file(filename=HALO, kbps=320, length=261, **extra):
    return {
        'filename': filename,
        'size': 9_000_000,
        'bitRate': kbps,
        'length': length,
        **extra,
    }


class FakeClient:
    """slskd, faked as in tests/test_low_bitrate.py; *answers* is one
    list of files per search (the last one repeats)."""

    def __init__(self, *answers, connect=True, logged_in=True):
        self.answers = list(answers) or [[]]
        self.connect = connect
        self.logged_in = logged_in
        self.searches = 0
        self.deleted = []
        self.enqueued = []

    @staticmethod
    def configured():
        return True

    def can_connect(self):
        return self.connect

    def server_state(self):
        return {'state': 'Connected, LoggedIn', 'isLoggedIn': self.logged_in}

    def start_search(self, query, **kwargs):
        self.searches += 1
        return f'search-{self.searches}'

    @staticmethod
    def wait_search_complete(*args, **kwargs):
        return True

    def search_responses(self, search_id):
        index = min(int(search_id.split('-')[1]), len(self.answers)) - 1
        files = self.answers[index]
        if not files:
            return []
        return [
            {
                'username': 'peer',
                'fileCount': len(files),
                'hasFreeUploadSlot': True,
                'queueLength': 0,
                'files': files,
            }
        ]

    def delete_search(self, search_id):
        self.deleted.append(search_id)

    def enqueue_download(self, row):
        self.enqueued.append(row)
        return True

    @staticmethod
    def remote_download_directories():
        return []


def _settings(tmp_path, **extra):
    """slskd settings under which HALO is a sure match (it scores the
    match minimum plus the margin), unless *extra* says otherwise."""

    base = {
        'enabled': True,
        'base_url': 'x',
        'api_key': 'y',
        'source_dir': str(tmp_path / 'slskd'),
    }
    sure = _score_of(_peer_file(), base) - yu.AUTO_SCORE_MARGIN
    assert sure > 0
    return {**base, 'match_min_score': sure, **extra}


def _why(client, settings, old_kbps=128):
    why = {}
    found = lb.search_candidates(
        SONG, settings, old_kbps, client=client, why=why
    )
    return found, why.get('reason')


def _score_of(row, settings):
    response = FakeClient([row]).search_responses('search-1')
    ranked = slskd._rank_slskd_candidates(
        SONG, response, settings, include_busy=True
    )
    return int(ranked[0]['match_score'])


def test_search_reports_why_nothing_was_found(tmp_path):
    settings = _settings(tmp_path)
    other = _peer_file('Other\\Somebody - Something Else.mp3', length=100)

    assert _why(FakeClient([]), settings) == ([], 'no_results')
    assert _why(FakeClient([other]), settings) == ([], 'no_match')
    strict = {**settings, 'match_min_score': 9999}
    assert _why(FakeClient([_peer_file()]), strict) == ([], 'low_confidence')
    # A good match, but no better than what the file really is.
    assert _why(FakeClient([_peer_file()]), settings, 320) == (
        [],
        'not_better',
    )
    # A good match, but under the 256 kbps floor (or a format to avoid).
    assert _why(FakeClient([_peer_file(kbps=192)]), settings) == (
        [],
        'quality_filtered',
    )
    ogg = _peer_file(HALO[:-4] + '.ogg')
    avoid = {**settings, 'avoid_formats': ['ogg']}
    assert _why(FakeClient([ogg]), avoid) == ([], 'quality_filtered')
    # The furthest any query got wins: a later empty search doesn't hide
    # that an earlier one found the song.
    found, reason = _why(FakeClient([_peer_file(kbps=192)], []), settings)
    assert (found, reason) == ([], 'quality_filtered')
    # Found: no reason.
    found, reason = _why(FakeClient([_peer_file()]), settings)
    assert [row['filename'] for row in found] == [HALO]
    assert reason is None


def _entry_for(file='Halo.mp3'):
    return {
        'file': file,
        'title': 'Halo',
        'artist': 'Beyonce',
        'album': 'I Am... Sasha Fierce',
        'duration': 261,
        'bitrate': 320_000,
        'codec': 'mp3',
    }


def _yt_row(file='Halo.mp3'):
    return {
        'file': file,
        'content_key': 'k',
        'source': 'youtube-music',
        'real_kbps': yu.YOUTUBE_REAL_KBPS,
    }


def _make(path: Path, kbps: int, seconds: float = 6.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    args = [FFMPEG, '-nostdin', '-v', 'error', '-y', '-f', 'lavfi']
    args += ['-i', f'sine=frequency=440:duration={seconds}']
    args += ['-ac', '2', '-c:a', 'libmp3lame', '-b:a', f'{kbps}k', str(path)]
    subprocess.run(args, check=True, capture_output=True)
    return path


class Recorder:
    """Stands in for fetch_candidate / publish_replacement."""

    def __init__(self, result=None, error=None):
        self.calls = []
        self.result = result
        self.error = error

    def fetch(self, song, settings, row, **kwargs):
        self.calls.append((song, row))
        if self.error:
            raise lb.UpgradeError(self.error)
        return self.result

    async def publish(self, file, new, downloaded, user_id):
        self.calls.append((file, new, downloaded, user_id))
        if self.error:
            raise lb.UpgradeError(self.error)
        return {'new_file': new.name, 'trashed': True}


def _slskd_copy(tmp_path):
    downloaded = tmp_path / 'slskd' / 'Halo.mp3'
    downloaded.parent.mkdir(exist_ok=True)
    downloaded.write_bytes(b'x')
    return downloaded


def _verdict(kind):
    def analyse(path):
        return Verdict(kind, 320 if kind == 'full' else 128, 0, kind)

    return analyse


def _upgrade(tmp_path, client, *, old=None, analyse=None, publish=None, **kw):
    lib = tmp_path / 'lib'
    return asyncio.run(
        yu.upgrade_one(
            _yt_row(),
            entry=_entry_for(),
            settings=kw.pop('settings', None) or _settings(tmp_path),
            user_id=7,
            publish=publish or Recorder().publish,
            analyse=analyse or _verdict('full'),
            client=client,
            resolve=lambda file: old if old is not None else lib / file,
            **kw,
        )
    )


@needs_ffmpeg
def test_youtube_file_labelled_320_is_upgraded_by_a_real_320(
    tmp_path, monkeypatch
):
    old = _make(tmp_path / 'lib' / 'Halo.mp3', 320)
    downloaded = _make(tmp_path / 'slskd' / 'Beyonce - Halo.mp3', 320)
    # The file says 320: compared with what it says, 320 is no better.
    with pytest.raises(lb.UpgradeError):
        lb.check_quality(old, downloaded)
    fetch = Recorder(result=downloaded)
    monkeypatch.setattr(lb, 'fetch_candidate', fetch.fetch)
    publish = Recorder()

    outcome = _upgrade(
        tmp_path,
        FakeClient([_peer_file()]),
        old=old,
        publish=publish.publish,
    )

    assert (outcome.status, outcome.reason) == ('upgraded', '')
    assert outcome.new_file == 'Halo (HQ).mp3'
    assert fetch.calls[0][1]['filename'] == HALO
    file, new, got, user_id = publish.calls[0]
    assert (file, new.name, got, user_id) == (
        'Halo.mp3',
        'Halo (HQ).mp3',
        downloaded,
        7,
    )
    assert new.is_file()
    assert old.is_file()  # publish (faked here) merges and trashes it


def _weak_settings(tmp_path):
    # Over the match minimum, but by less than the margin.
    score = _score_of(_peer_file(), {})
    return _settings(
        tmp_path, match_min_score=score - (yu.AUTO_SCORE_MARGIN - 1)
    )


@pytest.mark.parametrize(
    ('over_minimum', 'status'), [(3, 'upgraded'), (2, 'failed')]
)
def test_a_match_three_over_the_minimum_upgrades_alone(
    tmp_path, monkeypatch, over_minimum, status
):
    assert yu.AUTO_SCORE_MARGIN == 3
    downloaded = tmp_path / 'slskd' / 'Halo.mp3'
    downloaded.parent.mkdir()
    downloaded.write_bytes(b'x')
    fetch = Recorder(result=downloaded)
    monkeypatch.setattr(lb, 'fetch_candidate', fetch.fetch)
    placed = tmp_path / 'lib' / 'Halo (HQ).mp3'
    monkeypatch.setattr(
        lb, 'place_upgrade', lambda old, new, *, old_kbps=None: (placed, {})
    )
    score = _score_of(_peer_file(), {})
    settings = _settings(tmp_path, match_min_score=score - over_minimum)

    outcome = _upgrade(tmp_path, FakeClient([_peer_file()]), settings=settings)

    assert outcome.status == status
    assert bool(fetch.calls) is (status == 'upgraded')


def test_weak_match_is_left_as_the_youtube_copy(tmp_path, monkeypatch):
    fetch = Recorder()
    monkeypatch.setattr(lb, 'fetch_candidate', fetch.fetch)
    settings = _weak_settings(tmp_path)

    outcome = _upgrade(tmp_path, FakeClient([_peer_file()]), settings=settings)

    assert (outcome.status, outcome.reason) == ('failed', 'weak_match')
    assert fetch.calls == []  # nothing downloaded, nothing replaced
    needed = settings['match_min_score'] + yu.AUTO_SCORE_MARGIN
    assert f'needs {needed}' in outcome.detail
    assert 'Halo.mp3' in outcome.detail  # the copy it found

    # Not tried again by itself: only Try again brings it back.
    store = YoutubeUpgradeStore(tmp_path / 'lib.db')
    store.upsert_found([_yt_row()])
    yu._record(store, 'Halo.mp3', outcome)
    assert store.next_waiting() is None
    assert store.reasons() == [{'reason': 'weak_match', 'count': 1}]


def test_transcoded_copy_is_dropped_as_copy_is_transcode(
    tmp_path, monkeypatch
):
    downloaded = tmp_path / 'slskd' / 'Halo.mp3'
    downloaded.parent.mkdir()
    downloaded.write_bytes(b'fake 320 made from a 128')
    monkeypatch.setattr(
        lb, 'fetch_candidate', Recorder(result=downloaded).fetch
    )
    publish = Recorder()

    outcome = _upgrade(
        tmp_path,
        FakeClient([_peer_file()]),
        analyse=_verdict('low'),
        publish=publish.publish,
    )

    assert (outcome.status, outcome.reason) == ('failed', 'copy_is_transcode')
    assert not downloaded.exists()  # slskd's copy is thrown away
    assert publish.calls == []


def test_unsure_copy_is_placed_like_a_full_one(tmp_path, monkeypatch):
    downloaded = _slskd_copy(tmp_path)
    monkeypatch.setattr(
        lb, 'fetch_candidate', Recorder(result=downloaded).fetch
    )
    placed = tmp_path / 'lib' / 'Halo (HQ).mp3'
    monkeypatch.setattr(
        lb, 'place_upgrade', lambda old, new, *, old_kbps=None: (placed, {})
    )
    publish = Recorder()

    outcome = _upgrade(
        tmp_path,
        FakeClient([_peer_file()]),
        analyse=_verdict('unsure'),
        publish=publish.publish,
    )

    assert (outcome.status, outcome.new_file) == ('upgraded', 'Halo (HQ).mp3')
    assert publish.calls[0][0] == 'Halo.mp3'
    assert publish.calls[0][2] == downloaded


def test_file_gone_before_its_turn_is_marked_missing(tmp_path):
    client = FakeClient([_peer_file()])

    outcome = asyncio.run(
        yu.upgrade_one(
            _yt_row(),
            entry=_entry_for(),
            settings=_settings(tmp_path),
            user_id=7,
            publish=Recorder().publish,
            analyse=_verdict('full'),
            client=client,
            resolve=lambda file: None,
        )
    )

    assert outcome.status == 'missing'
    assert client.searches == 0


@pytest.mark.parametrize(
    ('client', 'settings', 'reason'),
    [
        (FakeClient([_peer_file()], connect=False), {}, 'unreachable'),
        (FakeClient([_peer_file()], logged_in=False), {}, 'offline'),
        (FakeClient([_peer_file()]), {'enabled': False}, 'not_configured'),
    ],
)
def test_slskd_unreachable_stops_the_run_without_failing_the_rest(
    tmp_path, client, settings, reason
):
    outcome = _upgrade(
        tmp_path, client, settings={**_settings(tmp_path), **settings}
    )

    assert (outcome.status, outcome.reason) == ('stopped', reason)
    assert client.searches == 0


@pytest.mark.parametrize(
    ('code', 'status', 'reason'),
    [
        ('slskd_unreachable', 'stopped', 'unreachable'),
        ('enqueue_failed', 'failed', 'transfer_failed'),
        ('transfer_failed', 'failed', 'transfer_failed'),
        ('tag_mismatch', 'failed', 'tag_mismatch'),
    ],
)
def test_download_errors_map_to_reasons(
    tmp_path, monkeypatch, code, status, reason
):
    monkeypatch.setattr(lb, 'fetch_candidate', Recorder(error=code).fetch)

    outcome = _upgrade(tmp_path, FakeClient([_peer_file()]))

    assert (outcome.status, outcome.reason) == (status, reason)


def test_publishing_defaults_to_the_low_bitrate_reports_own():
    from downtify.web.routes import low_bitrate as routes  # noqa: PLC0415

    assert yu._default_publish() is routes.publish_replacement


def test_search_reasons_become_failures(tmp_path):
    outcome = _upgrade(tmp_path, FakeClient([_peer_file(kbps=192)]))
    assert (outcome.status, outcome.reason) == ('failed', 'quality_filtered')


def test_a_refused_publish_fails_and_drops_the_download(tmp_path, monkeypatch):
    downloaded = tmp_path / 'slskd' / 'Halo.mp3'
    downloaded.parent.mkdir()
    downloaded.write_bytes(b'x')
    monkeypatch.setattr(
        lb, 'fetch_candidate', Recorder(result=downloaded).fetch
    )
    placed = tmp_path / 'lib' / 'Halo (HQ).mp3'
    seen = {}

    def place(old, new, *, old_kbps=None):
        seen['old_kbps'] = old_kbps
        return placed, {}

    monkeypatch.setattr(lb, 'place_upgrade', place)

    outcome = _upgrade(
        tmp_path,
        FakeClient([_peer_file()]),
        publish=Recorder(error='trash_refused').publish,
    )

    assert (outcome.status, outcome.reason) == ('failed', 'trash_refused')
    assert seen['old_kbps'] == yu.YOUTUBE_REAL_KBPS
    assert not downloaded.exists()


def test_an_analysis_that_crashes_fails_and_drops_the_download(
    tmp_path, monkeypatch
):
    downloaded = _slskd_copy(tmp_path)
    monkeypatch.setattr(
        lb, 'fetch_candidate', Recorder(result=downloaded).fetch
    )
    publish = Recorder()

    def crash(path):
        raise OSError('ffmpeg went away')

    outcome = _upgrade(
        tmp_path,
        FakeClient([_peer_file()]),
        analyse=crash,
        publish=publish.publish,
    )

    assert (outcome.status, outcome.reason) == ('failed', 'failed')
    assert 'ffmpeg went away' in outcome.detail
    assert not downloaded.exists()
    assert publish.calls == []


def test_a_publish_that_crashes_after_the_merge_drops_the_download(
    tmp_path, monkeypatch
):
    downloaded = _slskd_copy(tmp_path)
    monkeypatch.setattr(
        lb, 'fetch_candidate', Recorder(result=downloaded).fetch
    )
    placed = tmp_path / 'lib' / 'Halo (HQ).mp3'
    monkeypatch.setattr(
        lb, 'place_upgrade', lambda old, new, *, old_kbps=None: (placed, {})
    )

    async def crash(file, new, got, user_id):
        raise RuntimeError('trash broke')

    outcome = _upgrade(tmp_path, FakeClient([_peer_file()]), publish=crash)

    assert (outcome.status, outcome.reason) == ('failed', 'failed')
    assert not downloaded.exists()


# ── The real publish path, end to end ───────────────────────────────────


@pytest.fixture
def real_publish(tmp_path, monkeypatch):
    """The low-bitrate report's real publish (merge into the new copy,
    real Doctor merge stores, real store); only the music trash, the
    library listing and the announcements are faked."""

    from downtify.library.catalog import LibraryContext  # noqa: PLC0415
    from downtify.services import state as app_state  # noqa: PLC0415
    from downtify.upgrade.deemix_store import (  # noqa: PLC0415
        AudioReplacementStore,
    )
    from downtify.web.routes import doctor as doctor_routes  # noqa: PLC0415
    from downtify.web.routes import low_bitrate as lb_routes  # noqa: PLC0415
    from downtify.web.routes import playlists as playlists_routes  # noqa: PLC0415

    lib = tmp_path / 'lib'
    lib.mkdir()
    db = tmp_path / 'library.db'
    store = YoutubeUpgradeStore(db)
    ctx = LibraryContext(download_dir=lib)
    fake = SimpleNamespace(
        downloader=SimpleNamespace(slskd_settings=_settings(tmp_path)),
        audio_replacements=AudioReplacementStore(db),
        youtube_upgrade=store,
        monitor_db=None,
        library_visibility=None,
        playlist_hidden=None,
        file_providers=FileProviders(db),
        playlist_catalog=None,
        metadata_cache=None,
        library_trash=object(),
    )
    monkeypatch.setattr(app_state, 'state', fake)
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    monkeypatch.setattr(
        lb_routes, 'merge_library_listing_file', lambda *a: None
    )
    monkeypatch.setattr(lb_routes, '_trash_preview', lambda f, u: 'batch')

    async def remove(plan, ctx_, user_id, batch):
        for _name, path in plan.extras:
            path.unlink()
        return [name for name, _path in plan.extras], []

    async def nothing(*_a, **_k):
        return None

    monkeypatch.setattr(doctor_routes, '_remove_copies', remove)
    monkeypatch.setattr(doctor_routes, '_publish_library', lambda c: None)
    monkeypatch.setattr(
        playlists_routes, 'announce_playlists_changed', nothing
    )
    monkeypatch.setattr(
        lb_routes.playlist_sync,
        'schedule_playlist_refresh_after_delete',
        nothing,
    )
    return SimpleNamespace(lib=lib, store=store)


def _assert_upgraded_and_nothing_waiting(store, new_file):
    row = store.get('Halo.mp3')
    assert (row['status'], row['new_file']) == ('upgraded', new_file)
    assert store.get(new_file) is None  # the new copy is never queued
    assert store.counts() == {'upgraded': 1}
    assert store.next_waiting() is None


@needs_ffmpeg
def test_an_upgrade_through_the_real_publish_is_stored_upgraded(
    tmp_path, monkeypatch, real_publish
):
    old = _make(real_publish.lib / 'Halo.mp3', 320)
    downloaded = _make(tmp_path / 'slskd' / 'Beyonce - Halo.mp3', 320)
    monkeypatch.setattr(
        lb, 'fetch_candidate', Recorder(result=downloaded).fetch
    )
    store = real_publish.store
    entry = {**_entry_for(), 'size': old.stat().st_size}
    runner = yu.Runner(
        store=lambda: store,
        entries=lambda: {'Halo.mp3': entry},
        providers=lambda entries: {'Halo.mp3': 'youtube-music'},
        settings=lambda: _settings(tmp_path),
        resolve=lambda file: real_publish.lib / file,
        upgrade=lambda row, **kw: yu.upgrade_one(
            row, client=FakeClient([_peer_file()]), **kw
        ),
        can_analyse=lambda: False,
        announce=lambda: None,
        spawn=lambda coro, name: asyncio.get_running_loop().create_task(coro),
        pause=0,
    )

    async def go():
        runner.start(7)
        await runner.task

    asyncio.run(go())

    assert not old.exists()
    assert (real_publish.lib / 'Halo (HQ).mp3').is_file()
    _assert_upgraded_and_nothing_waiting(store, 'Halo (HQ).mp3')


def test_an_outcome_follows_a_row_moved_to_the_new_copy(tmp_path):
    store = YoutubeUpgradeStore(tmp_path / 'lib.db')
    store.upsert_found([_yt_row()])
    store.rename('Halo.mp3', 'Halo (HQ).mp3')  # e.g. a merge moved it

    yu._record(
        store, 'Halo.mp3', yu.Outcome('upgraded', new_file='Halo (HQ).mp3')
    )

    assert store.get('Halo (HQ).mp3')['status'] == 'upgraded'
    assert store.next_waiting() is None


def test_the_long_slskd_waits_use_the_download_threads(tmp_path, monkeypatch):
    """Every slot can hold one for minutes: on asyncio's own few threads
    they would stall the rest of the app."""

    old = tmp_path / 'Halo.mp3'
    old.write_bytes(b'old')
    new = _slskd_copy(tmp_path)
    threads = []

    def note(result):
        def call(*_a, **_k):
            threads.append(threading.current_thread().name)
            return result

        return call

    monkeypatch.setattr(lb, 'search_candidates', note([_peer_file()]))
    monkeypatch.setattr(yu, '_sure_candidates', lambda picked, *_a: picked)
    monkeypatch.setattr(lb, 'fetch_candidate', note(new))
    monkeypatch.setattr(
        lb, 'place_upgrade', lambda o, n, *, old_kbps=None: (new, {})
    )

    _upgrade(tmp_path, FakeClient([_peer_file()]), old=old)

    assert len(threads) == 2
    assert all(name.startswith('downtify-download') for name in threads)


# ── slskd's copy, never the library's (ruling 10) ───────────────────────


def test_the_youtube_upgrade_never_takes_the_old_or_an_older_file(
    tmp_path, monkeypatch
):
    import os  # noqa: PLC0415
    import time  # noqa: PLC0415

    old = tmp_path / 'lib' / 'Halo.mp3'
    old.parent.mkdir()
    old.write_bytes(b'old')
    other = tmp_path / 'lib' / 'Beyonce - Halo.mp3'
    other.write_bytes(b'older')
    an_hour_ago = time.time() - 3600
    os.utime(other, (an_hour_ago, an_hour_ago))
    new = _slskd_copy(tmp_path)
    skips = []

    def fetch(song, settings, row, *, client=None, skip=None, **kw):
        skips.append(skip)
        return new

    monkeypatch.setattr(lb, 'fetch_candidate', fetch)
    monkeypatch.setattr(
        lb, 'place_upgrade', lambda o, n, *, old_kbps=None: (new, {})
    )

    _upgrade(tmp_path, FakeClient([_peer_file()]), old=old)

    assert len(skips) == 1
    new = _slskd_copy(tmp_path)  # slskd's copy, written after the start
    for skip in skips:
        assert skip(old) is True
        assert skip(other) is True
        assert skip(new) is False


def test_fetch_candidate_passes_skip_to_the_disk_search(tmp_path, monkeypatch):
    seen = {}

    def wait(*args, skip=None, **kw):
        seen['wait'] = skip

    def resolve(*args, skip=None, **kw):
        seen['resolve'] = skip

    monkeypatch.setattr(slskd, '_wait_for_slskd_file', wait)
    monkeypatch.setattr(slskd, '_resolve_downloaded_file', resolve)
    monkeypatch.setattr(slskd, '_search_roots', lambda s, c: [])

    def skip(path):
        return True

    with pytest.raises(lb.UpgradeError):
        lb.fetch_candidate(
            SONG,
            _settings(tmp_path),
            _peer_file(username='peer'),
            client=FakeClient(),
            skip=skip,
        )
    assert seen == {'wait': skip, 'resolve': skip}


# ── A search nobody answered is no_results (ruling 11) ──────────────────


class _UnfinishedSearch(FakeClient):
    def __init__(self, empty):
        super().__init__([])
        self.empty = empty

    def wait_search_complete(self, *args, **kwargs):
        self.last_search_empty = self.empty
        return False


def test_a_search_slskd_finished_empty_is_no_results(tmp_path):
    settings = _settings(tmp_path)
    why = {}
    found = lb.search_candidates(
        SONG, settings, 128, client=_UnfinishedSearch(True), why=why
    )
    assert (found, why['reason']) == ([], 'no_results')

    why = {}
    found = lb.search_candidates(
        SONG, settings, 128, client=_UnfinishedSearch(False), why=why
    )
    assert (found, why['reason'], why['detail']) == (
        [],
        'search_failed',
        'timed out',
    )


def test_wait_search_complete_tells_empty_from_timed_out(monkeypatch):
    client = slskd.SlskdClient({
        'base_url': 'http://slskd',
        'api_key': 'k',
        'search_retries': 1,
    })
    answers = iter([
        {'isComplete': True, 'fileCount': 0, 'lockedFileCount': 0},
        {'isComplete': False},
    ])
    monkeypatch.setattr(client, '_request', lambda *a, **k: next(answers))

    assert client.wait_search_complete('s1', 'Halo') is False
    assert client.last_search_empty is True
    assert client.wait_search_complete('s2', 'Halo') is False
    assert client.last_search_empty is False
