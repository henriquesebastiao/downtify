"""Finding the library files that came from YouTube."""

from __future__ import annotations

from pathlib import Path

import pytest

from downtify.downloads.file_providers import FileProviders
from downtify.library.catalog import entry_content_key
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
