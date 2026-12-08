"""What put a job in the queue (#394, item 8): ``song['queued_by']``."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from downtify.downloads.queue import PendingDownload, PendingDownloads
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.services.downloads import QUEUED_BY, mark_queued_by


def test_a_song_says_what_queued_it():
    song = mark_queued_by(
        {'name': 'A'}, 'playlist', 'F 2.0', 'https://open.spotify.com/x'
    )

    assert song[QUEUED_BY] == {
        'kind': 'playlist',
        'name': 'F 2.0',
        'url': 'https://open.spotify.com/x',
    }


def test_what_first_queued_a_song_is_kept_on_a_retry():
    song = mark_queued_by({}, 'album', 'AM')

    mark_queued_by(song, 'song')

    assert song[QUEUED_BY] == {'kind': 'album', 'name': 'AM'}


def test_unknown_kinds_and_odd_urls_are_left_out():
    assert QUEUED_BY not in mark_queued_by({}, 'something-new')
    song = mark_queued_by({}, 'song', '', 'javascript:alert(1)')
    assert song[QUEUED_BY] == {'kind': 'song'}


def test_it_survives_a_restart_in_the_saved_queue(tmp_path):
    store = PendingDownloads(tmp_path / 'queue.db')
    song = mark_queued_by({'song_id': 's1', 'name': 'A'}, 'csv', 'Mine')

    store.add([PendingDownload(song_id='s1', song=song)])

    (row,) = store.rows()
    assert row.song[QUEUED_BY] == {'kind': 'csv', 'name': 'Mine'}


@pytest.fixture
def no_batch_run(monkeypatch):
    """``submit_playlist_batch`` without running the batch."""

    spawned: list[Any] = []

    class _Connections:
        async def broadcast(self, message: dict[str, Any]) -> None:
            pass

    def spawn(coro, name=''):
        coro.close()
        spawned.append(name)
        return asyncio.get_running_loop().create_future()

    monkeypatch.setattr(batch_jobs.state, 'connections', _Connections())
    monkeypatch.setattr(app_state, 'spawn_task', spawn)
    monkeypatch.setattr(batch_jobs.state, 'download_jobs', {})
    return spawned


def _submit(songs: list[dict[str, Any]], url: str = '', **kwargs: Any):
    return asyncio.run(
        batch_jobs.submit_playlist_batch(
            songs, url, generate_m3u=False, **kwargs
        )
    )


def test_a_playlist_batch_is_a_playlist_download(no_batch_run):
    songs = [{'song_id': 'a'}, {'song_id': 'b'}]

    _submit(
        songs, 'https://open.spotify.com/playlist/p', playlist_name='F 2.0'
    )

    assert [s[QUEUED_BY] for s in songs] == [
        {
            'kind': 'playlist',
            'name': 'F 2.0',
            'url': 'https://open.spotify.com/playlist/p',
        }
    ] * 2


def test_an_album_batch_falls_back_to_the_songs_album(no_batch_run):
    songs = [{'song_id': 'a', 'album_name': 'AM'}]

    _submit(songs, as_album=True)

    assert songs[0][QUEUED_BY] == {'kind': 'album', 'name': 'AM'}


def test_doctor_and_backup_batches_say_so_without_a_name(no_batch_run):
    doctor = [{'song_id': 'a', 'album_name': 'AM'}]
    restored = [{'song_id': 'b'}]

    _submit(doctor, playlist_name='ignored', queued_by='doctor')
    _submit(restored, queued_by='backup')

    assert doctor[0][QUEUED_BY] == {'kind': 'doctor'}
    assert restored[0][QUEUED_BY] == {'kind': 'backup'}


def test_the_queue_lists_it_with_the_job(no_batch_run):
    songs = [{'song_id': 'a'}]

    _submit(songs, playlist_name='F 2.0')

    job = download_service.state.download_jobs['a']
    assert job['song'][QUEUED_BY]['name'] == 'F 2.0'
