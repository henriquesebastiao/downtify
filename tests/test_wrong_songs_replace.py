"""Replacing the songs marked wrong (wrong_songs.replace_one,
ReplaceRunner): slskd first, then YouTube without the rejected video."""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

import pytest

from downtify.maintenance import jobs
from downtify.upgrade import wrong_songs as ws
from downtify.upgrade.wrong_songs_store import WrongSongsStore
from downtify.upgrade.youtube_upgrade import Outcome
from downtify.web.routes import wrong_songs as _routes  # noqa: F401

SIG = {
    'codec': 'MP3Info',
    'sample_rate': 44100,
    'channels': 2,
    'length': 230.0,
}
NEW_SIG = {**SIG, 'length': 200.0}
FACTS = {
    'content_key': 'k',
    'video_id': 'wrongVid001',
    'video_explicit': 0,
    'reference_explicit': 1,
    'file_seconds': 230.0,
    'reference_seconds': 200.0,
    'title': 'Song',
    'artist': 'Artist',
    'album': 'Album',
    'signature': SIG,
}
GOOD_MATCH = {
    'videoId': 'rightVid001',
    'title': 'Song',
    'isExplicit': True,
    'duration_seconds': 200,
}


class Deps:
    """Fakes for everything replace_one reaches."""

    def __init__(
        self, *, slskd=None, slskd_ready=True, held=False, match=None
    ):
        self.slskd_outcome = slskd or Outcome('failed', 'no_results')
        self.slskd_ready_value = slskd_ready
        self.held_value = held
        self.match = (
            match if match is not None else ('rightVid001', GOOD_MATCH)
        )
        self.excluded: list[set[str]] = []
        self.replaced: list[str] = []
        self.searched_songs: list[dict] = []
        self.new_signature = NEW_SIG
        self.current_signature = SIG
        self.upgraded: list[str] = []
        self.replaced_paths: set[Path] = set()

    def deps(self, store):
        return ws.ReplaceDeps(
            store=lambda: store,
            resolve=lambda file: Path('/music') / file,
            read_entry=lambda path: {
                'title': 'Song',
                'artist': 'Artist',
                'album': 'Album',
                'duration': 230.0,
                'isrc': '',
            },
            slskd_ready=lambda: self.slskd_ready_value,
            slskd_settings=lambda: {'enabled': True},
            upgrade=self.upgrade,
            youtube_held=lambda: self.held_value,
            find_match=self.find_match,
            rejected_for=lambda song: {'olderVid001'},
            replace=self.replace,
            signature_of=lambda path: (
                self.new_signature
                if path in self.replaced_paths
                else self.current_signature
            ),
            explicit_of=lambda path: True,
            turn=contextlib.nullcontext,
        )

    async def upgrade(self, row, *, entry, settings, user_id, **_):
        self.upgraded.append(row['file'])
        return self.slskd_outcome

    def find_match(self, song, exclude):
        self.excluded.append(set(exclude))
        self.searched_songs.append(song)
        return self.match

    def replace(self, file, full, video_id, song, entry):
        self.replaced.append(video_id)
        self.replaced_paths.add(full)


@pytest.fixture
def store(tmp_path):
    found = WrongSongsStore(tmp_path / 'library.db')
    found.upsert_facts('a.mp3', FACTS)
    found.set_reasons('a.mp3', ['clean', 'length'])
    found.decide('a.mp3', 'wrong')
    return found


def _replace(store, fake, file='a.mp3'):
    return asyncio.run(
        ws.replace_one(store.get(file), user_id=1, deps=fake.deps(store))
    )


def test_slskd_copy_replaces_first(store):
    fake = Deps(slskd=Outcome('upgraded', new_file='a.flac'))
    store.rekey('k', 'k2', 'a.flac')  # what publishing does to the row
    assert _replace(store, fake, 'a.flac') == 'replaced'
    assert fake.replaced == []
    assert store.get('a.flac')['status'] == 'replaced'


def test_slskd_skipped_when_not_ready(store):
    fake = Deps(
        slskd=Outcome('upgraded', new_file='a.flac'), slskd_ready=False
    )
    assert _replace(store, fake) == 'replaced'
    assert fake.replaced == ['rightVid001']


def test_youtube_step_skips_the_rejected_video(store):
    fake = Deps()
    assert _replace(store, fake) == 'replaced'
    assert fake.excluded == [{'wrongVid001', 'olderVid001'}]
    row = store.get('a.mp3')
    assert row['status'] == 'replaced'
    assert row['video_id'] == 'rightVid001'
    assert row['reasons'] == []


def test_youtube_search_uses_the_songs_real_length(store):
    fake = Deps()
    _replace(store, fake)
    assert fake.searched_songs[0]['duration'] == 200


def test_no_video_id_refuses_same_length_candidate(store):
    store.upsert_facts('a.mp3', {'video_id': ''})
    same = {**GOOD_MATCH, 'duration_seconds': 230}
    fake = Deps(match=('rightVid001', same))
    assert _replace(store, fake) == 'wrong'
    assert fake.replaced == []
    assert store.get('a.mp3')['why'] == 'same_audio_again'


def test_youtube_paused_while_cookies_signed_out(store):
    fake = Deps(held=True)
    assert _replace(store, fake) == 'wrong'
    assert fake.excluded == []
    assert store.get('a.mp3')['why'] == 'youtube_paused'


def test_still_suspect_after_replace_goes_back_to_review(store):
    clean = {**GOOD_MATCH, 'isExplicit': False}
    fake = Deps(match=('rightVid001', clean))
    assert _replace(store, fake) == 'suspect'
    row = store.get('a.mp3')
    assert row['reasons'] == ['clean']
    assert 'replaced_still_suspect' in row['notes']


def test_nothing_found_stays_wrong_with_why(store):
    fake = Deps(match=(None, None))
    assert _replace(store, fake) == 'wrong'
    assert store.get('a.mp3')['why'] == 'no_youtube_match'


def test_replace_error_is_kept_as_why(store):
    fake = Deps()

    def boom(*args):
        raise RuntimeError('ffmpeg died')

    fake.replace = boom
    assert _replace(store, fake) == 'wrong'
    assert store.get('a.mp3')['why'] == 'replace_failed'


def test_runner_replaces_every_wrong_song_and_counts(store):
    store.upsert_facts('b.mp3', {**FACTS, 'content_key': 'kb'})
    store.decide('b.mp3', 'wrong')
    fake = Deps()
    runner = ws.ReplaceRunner(deps=fake.deps(store))
    asyncio.run(runner.run(user_id=1))
    status = runner.status()
    assert status['state'] == 'done'
    assert status['replaced'] == 2
    assert status['total'] == 2
    task = ws.replace_task(runner)
    assert task.title.startswith('Replace wrong songs')
    assert ('Replaced', '2') in task.summary


def test_retry_runs_only_the_given_files(store):
    store.upsert_facts('b.mp3', {**FACTS, 'content_key': 'kb'})
    store.decide('b.mp3', 'wrong')
    fake = Deps()
    runner = ws.ReplaceRunner(deps=fake.deps(store))
    asyncio.run(runner.run(user_id=1, files=['b.mp3']))
    assert store.get('a.mp3')['status'] == 'wrong'
    assert store.get('b.mp3')['status'] == 'replaced'


def test_replace_is_a_board_job():
    spec = jobs.get('wrong_songs_replace')
    assert spec.task_kind == 'wrong_songs'
    assert ws.ReplaceRunner.title.startswith(spec.task_title_prefix)


# -- review findings ---------------------------------------------------------


def test_audio_changed_since_marked_wrong_is_left_alone(store):
    """The mark followed the path onto other audio (an upgrade, a merge):
    that audio was never judged, so nothing touches it."""

    fake = Deps()
    fake.current_signature = {**SIG, 'codec': 'FLAC', 'length': 200.0}
    assert _replace(store, fake) == 'skipped'
    assert fake.replaced == []
    assert fake.upgraded == []
    assert store.get('a.mp3') is None


def test_undo_during_a_run_is_respected(store):
    stale = store.get('a.mp3')
    store.decide('a.mp3', 'suspect')  # what Undo does
    fake = Deps()
    result = asyncio.run(
        ws.replace_one(stale, user_id=1, deps=fake.deps(store))
    )
    assert result == 'skipped'
    assert fake.replaced == []
    assert fake.upgraded == []
    assert store.get('a.mp3')['status'] == 'suspect'


def _no_video_row(store, seconds):
    store.upsert_facts(
        'b.mp3',
        {
            **FACTS,
            'content_key': 'kb',
            'video_id': '',
            'file_seconds': seconds,
            'signature': {**SIG, 'length': seconds},
        },
    )
    store.set_reasons('b.mp3', ['length'])
    store.decide('b.mp3', 'wrong')


def test_same_audio_guard_allows_whole_second_rounding(store):
    _no_video_row(store, 230.7)
    fake = Deps(
        slskd_ready=False,
        match=('sameVid0001', {**GOOD_MATCH, 'duration_seconds': 230}),
    )
    fake.current_signature = {**SIG, 'length': 230.7}
    assert _replace(store, fake, 'b.mp3') == 'wrong'
    assert fake.replaced == []
    assert store.get('b.mp3')['why'] == 'same_audio_again'


def test_same_audio_guard_reads_a_clock_duration(store):
    _no_video_row(store, 230.2)
    match = {k: v for k, v in GOOD_MATCH.items() if k != 'duration_seconds'}
    fake = Deps(
        slskd_ready=False, match=('sameVid0001', {**match, 'duration': '3:50'})
    )
    fake.current_signature = {**SIG, 'length': 230.2}
    assert _replace(store, fake, 'b.mp3') == 'wrong'
    assert fake.replaced == []
