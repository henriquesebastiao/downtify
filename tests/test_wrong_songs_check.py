"""Checking the YouTube downloads already in the library
(downtify/upgrade/wrong_songs.py: library_facts, CheckRunner)."""

from __future__ import annotations

import pytest

from downtify.upgrade import wrong_songs as ws
from downtify.upgrade.wrong_songs_store import WrongSongsStore

SIG = {
    'codec': 'MP3Info',
    'sample_rate': 44100,
    'channels': 2,
    'length': 200.0,
}


def _entry(file: str, **extra) -> dict:
    return {
        'file': file,
        'title': 'Song',
        'artist': 'Artist',
        'album': 'Album',
        'duration': 200.0,
        'explicit': True,
        'isrc': 'USAAA0000001',
        'content_key': f'key-{file}',
        **extra,
    }


class Lookups:
    """Fake YouTube Music / Deezer / title lookups that count calls."""

    def __init__(self, ytm=None, deezer=(200.0, 1), title='', fail=0):
        self.ytm_row = ytm
        self.deezer_answer = deezer
        self.title_answer = title
        self.fail = fail
        self.ytm_calls: list[str] = []
        self.deezer_calls: list[str] = []
        self.title_calls: list[str] = []

    def ytm(self, song, video_id):
        self.ytm_calls.append(video_id)
        if self.fail:
            self.fail -= 1
            raise ws.LookupFailed('YouTube Music unreachable')
        return self.ytm_row

    def deezer(self, isrc):
        self.deezer_calls.append(isrc)
        return self.deezer_answer

    def title(self, video_id):
        self.title_calls.append(video_id)
        return self.title_answer


YTM_CLEAN = {
    'videoId': 'vid00000001',
    'title': 'Song',
    'isExplicit': False,
    'duration_seconds': 200,
}


def _facts(
    lookups, entry=None, source='vid00000001', provider='youtube-music'
):
    return ws.library_facts(
        'a/x.mp3',
        entry or _entry('a/x.mp3'),
        {'source': source} if source is not None else None,
        provider,
        signature=SIG,
        ytm_lookup=lookups.ytm,
        deezer_lookup=lookups.deezer,
        title_lookup=lookups.title,
    )


def test_facts_from_ytm_row():
    facts = _facts(Lookups(ytm=YTM_CLEAN))
    assert facts['video_id'] == 'vid00000001'
    assert facts['plain_youtube'] == 0
    assert facts['video_explicit'] == 0
    assert facts['video_title'] == 'Song'
    assert facts['reference_seconds'] == 200.0
    assert facts['reference_explicit'] == 1
    assert facts['file_explicit'] == 1
    assert facts['file_seconds'] == 200.0
    assert facts['content_key'] == 'key-a/x.mp3'
    assert facts['signature'] == SIG


def test_missing_ytm_row_means_plain_youtube_and_title_lookup():
    lookups = Lookups(ytm=None, title='Artist - Song (Official Video)')
    facts = _facts(lookups)
    assert facts['plain_youtube'] == 1
    assert facts['video_explicit'] == -1
    assert facts['video_title'] == 'Artist - Song (Official Video)'
    assert lookups.title_calls == ['vid00000001']


def test_no_isrc_leaves_reference_unknown():
    lookups = Lookups(ytm=YTM_CLEAN)
    facts = _facts(lookups, entry=_entry('a/x.mp3', isrc=''))
    assert facts['reference_seconds'] == 0
    assert facts['reference_explicit'] == -1
    assert lookups.deezer_calls == []


def test_no_video_id_needs_no_youtube_lookup():
    lookups = Lookups(ytm=YTM_CLEAN)
    facts = _facts(lookups, source=None, provider='youtube')
    assert lookups.ytm_calls == []
    assert not facts['video_id']
    assert facts['plain_youtube'] == 1
    assert facts['video_explicit'] == -1


def test_song_from_entry_splits_artists():
    song = ws.song_from_entry(_entry('a.mp3', artist='One; Two'))
    assert song['artists'] == ['One', 'Two']
    assert song['name'] == 'Song'
    assert song['album_name'] == 'Album'


# -- the runner ---------------------------------------------------------


class Library:
    def __init__(self, files, providers=None):
        self.files = files
        self.providers = providers or dict.fromkeys(files, 'youtube-music')

    def __call__(self):
        return [
            (file, _entry(file), self.providers[file]) for file in self.files
        ]


@pytest.fixture
def store(tmp_path):
    return WrongSongsStore(tmp_path / 'library.db')


def _runner(store, library, lookups, *, stop_after=None, sources=None):
    runner = ws.CheckRunner(
        store=lambda: store,
        list_files=library,
        source_of=lambda file: (sources or {}).get(
            file, {'source': 'vid00000001'}
        ),
        signature_of=lambda file: SIG,
        ytm_lookup=lookups.ytm,
        deezer_lookup=lookups.deezer,
        title_lookup=lookups.title,
        sleep=lambda seconds: None,
    )
    if stop_after is not None:
        seen = []
        original = lookups.ytm

        def ytm(song, video_id):
            seen.append(video_id)
            if len(seen) >= stop_after:
                runner.stop()
            return original(song, video_id)

        runner._ytm = ytm
    return runner


def test_check_finds_a_clean_version(store):
    runner = _runner(store, Library(['a.mp3']), Lookups(ytm=YTM_CLEAN))
    runner.start(user_id=1, wait=True)
    assert store.get('a.mp3')['reasons'] == ['clean']
    status = runner.status()
    assert status['state'] == 'done'
    assert status['suspects'] == 1
    assert status['reason_counts'] == {'clean': 1}


def test_check_resumes_and_skips_checked(store):
    files = ['1.mp3', '2.mp3', '3.mp3', '4.mp3']
    lookups = Lookups(ytm=YTM_CLEAN)
    runner = _runner(store, Library(files), lookups, stop_after=2)
    runner.start(user_id=1, wait=True)
    assert runner.status()['state'] == 'stopped'
    assert len(lookups.ytm_calls) == 2
    lookups2 = Lookups(ytm=YTM_CLEAN)
    runner2 = _runner(store, Library(files), lookups2)
    runner2.start(user_id=1, wait=True)
    assert len(lookups2.ytm_calls) == 2
    status = runner2.status()
    assert status['state'] == 'done'
    assert status['suspects'] == 4
    assert status['checked'] == 4


def test_correct_asked_again_after_audio_changes(store):
    lookups = Lookups(ytm=YTM_CLEAN)
    _runner(store, Library(['a.mp3']), lookups).start(user_id=1, wait=True)
    store.decide('a.mp3', 'correct')
    again = _runner(store, Library(['a.mp3']), lookups)
    again.start(user_id=1, wait=True)
    assert store.get('a.mp3')['status'] == 'correct'
    changed = _runner(store, Library(['a.mp3']), lookups)
    changed._signature_of = lambda file: {**SIG, 'length': 260.0}
    changed.start(user_id=1, wait=True)
    assert store.get('a.mp3')['status'] == 'suspect'


def test_five_errors_in_a_row_end_the_run(store):
    files = [f'{n}.mp3' for n in range(8)]
    lookups = Lookups(ytm=YTM_CLEAN, fail=99)
    runner = _runner(store, Library(files), lookups)
    runner.start(user_id=1, wait=True)
    status = runner.status()
    assert status['state'] == 'failed'
    assert 'YouTube Music' in status['error']
    assert len(lookups.ytm_calls) == 5


def test_an_error_backs_off_then_carries_on(store):
    lookups = Lookups(ytm=YTM_CLEAN, fail=1)
    waits: list[float] = []
    runner = _runner(store, Library(['a.mp3']), lookups)
    runner._sleep = waits.append
    runner.start(user_id=1, wait=True)
    assert runner.status()['state'] == 'done'
    assert ws.BACKOFF_SECONDS[0] in waits
    assert store.get('a.mp3')['reasons'] == ['clean']


def test_only_youtube_files_are_checked(store):
    library = Library(
        ['a.mp3', 'b.mp3'], {'a.mp3': 'youtube-music', 'b.mp3': 'slskd'}
    )
    lookups = Lookups(ytm=YTM_CLEAN)
    _runner(store, library, lookups).start(user_id=1, wait=True)
    assert store.get('b.mp3') is None
    assert len(lookups.ytm_calls) == 1


def test_files_no_longer_from_youtube_are_pruned(store):
    lookups = Lookups(ytm=YTM_CLEAN)
    _runner(store, Library(['a.mp3', 'b.mp3']), lookups).start(
        user_id=1, wait=True
    )
    store.decide('b.mp3', 'wrong')
    _runner(store, Library([]), lookups).start(user_id=1, wait=True)
    # An empty listing says nothing: nothing pruned.
    assert store.get('a.mp3') is not None
    _runner(store, Library(['c.mp3']), lookups).start(user_id=1, wait=True)
    assert store.get('a.mp3') is None
    # A decision is kept.
    assert store.get('b.mp3')['status'] == 'wrong'


def test_lookups_are_paced(store):
    waits: list[float] = []
    runner = _runner(
        store, Library(['a.mp3', 'b.mp3']), Lookups(ytm=YTM_CLEAN)
    )
    runner._sleep = waits.append
    runner.start(user_id=1, wait=True)
    assert ws.YOUTUBE_PAUSE_SECONDS in waits


def test_task_reader_names_the_check(store):
    runner = _runner(store, Library(['a.mp3']), Lookups(ytm=YTM_CLEAN))
    runner.start(user_id=1, wait=True)
    task = ws.check_task(runner)
    assert task.kind == 'wrong_songs'
    assert task.title.startswith('Check YouTube downloads')
    assert task.state == 'done'
    assert ('Suspects', '1 suspect: 1 clean version') in task.summary


# -- rows follow the file (review findings) -------------------------------


class ListingLibrary:
    """Rows shaped like the real library listing: a size, no content key."""

    def __init__(self, files):
        self.files = files

    def __call__(self):
        out = []
        for file in self.files:
            entry = _entry(file, size=4_000_000)
            entry.pop('content_key')
            out.append((file, entry, 'youtube-music'))
        return out


def test_check_keys_rows_by_the_listing_content_key(store):
    from downtify.library.catalog import entry_content_key  # noqa: PLC0415

    library = ListingLibrary(['a/x.mp3'])
    _runner(store, library, Lookups(ytm=YTM_CLEAN)).start(user_id=1, wait=True)
    key = entry_content_key(library()[0][1])
    assert key
    assert store.get('a/x.mp3')['content_key'] == key
    # So a rewrite that changes the key carries the row along.
    store.rekey(key, 'new-key', 'a/x.flac')
    assert store.get('a/x.flac') is not None


def test_folder_move_keeps_the_decision(store):
    lookups = Lookups(ytm=YTM_CLEAN)
    _runner(store, ListingLibrary(['old/x.mp3']), lookups).start(
        user_id=1, wait=True
    )
    store.decide('old/x.mp3', 'correct')
    moved = Lookups(ytm=YTM_CLEAN)
    _runner(store, ListingLibrary(['new/x.mp3']), moved).start(
        user_id=1, wait=True
    )
    assert store.get('old/x.mp3') is None
    assert store.get('new/x.mp3')['status'] == 'correct'
    assert moved.ytm_calls == []
