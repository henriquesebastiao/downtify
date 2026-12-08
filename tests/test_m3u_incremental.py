"""End-to-end tests that the M3U lands on disk *before* a batch finishes.

These deliberately use the real `m3u.write_m3u`, the real
`Downloader.existing_filename_for` path resolution and real files in a
tmp dir — mocking `_regenerate_m3u` / `write_m3u` would only prove the
call happens, not that a playable file actually appears while a slow
track is still downloading, which is the whole point of the feature.
"""

from __future__ import annotations

import asyncio
import threading

from downtify.downloads.downloader import Downloader
from downtify.monitor import core as monitor
from downtify.services import batches as batch_jobs
from downtify.services import downloads as download_service
from downtify.services import state as app_state

PLAYLIST_NAME = 'My Playlist'


def _make_downloader(tmp_path) -> Downloader:
    return Downloader(download_dir=tmp_path, audio_format='mp3')


def _write_track_file(dl: Downloader, song: dict, subdir: str) -> str:
    """Create the file exactly where the downloader would have put it.

    Uses the downloader's own path resolution so the test exercises the
    real `existing_filename_for` lookup instead of a guessed layout.
    """
    parts = dl._format_output_parts(song)
    basename = parts[-1]
    target_dir, prefix = dl._resolve_target_dir(
        dl._effective_subdir(song, subdir)
    )
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / f'{basename}.{dl.audio_format}').write_bytes(b'audio')
    return f'{prefix}{basename}.{dl.audio_format}'


async def _wait_for(predicate, timeout=5.0):
    """Poll until *predicate* is true (or give up), yielding to the loop."""
    waited = 0.0
    while waited < timeout:
        if predicate():
            return True
        await asyncio.sleep(0.01)
        waited += 0.01
    return False


# ── manual playlist / CSV batch downloads (api._process_batch) ──────────────


def test_process_batch_writes_m3u_before_slow_track_finishes(
    monkeypatch, tmp_path
):
    songs = [
        {'song_id': 'a', 'name': 'Song A', 'artists': ['Artist A']},
        {'song_id': 'b', 'name': 'Song B', 'artists': ['Artist B']},
    ]
    dl = _make_downloader(tmp_path)
    monkeypatch.setattr(app_state.state, 'downloader', dl)
    monkeypatch.setattr(app_state.state, 'download_jobs', {})
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)

    release_slow = asyncio.Event()

    async def fake_run_download(
        song, song_id, subdir=None, delay_seconds=0, **_kwargs
    ):
        if song['song_id'] == 'b':
            await release_slow.wait()
        return _write_track_file(dl, song, subdir)

    monkeypatch.setattr(download_service, 'run_download', fake_run_download)

    m3u_path = tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u'

    async def _scenario():
        task = asyncio.create_task(
            batch_jobs.process_batch(
                songs,
                ['job-a', 'job-b'],
                playlist_url='',
                generate_m3u=True,
                playlist_name=PLAYLIST_NAME,
            )
        )

        appeared = await _wait_for(m3u_path.exists)
        assert appeared, 'M3U was not written before the slow track finished'
        early = m3u_path.read_text(encoding='utf-8')
        assert not task.done(), 'batch finished before the assertion ran'

        release_slow.set()
        await task
        return early, m3u_path.read_text(encoding='utf-8')

    early, final = asyncio.run(_scenario())

    # Early file is playable and holds only the track that finished.
    assert early.startswith('#EXTM3U')
    assert 'Song A' in early
    assert 'Song B' not in early
    # Final rewrite picks up the slow track too, in playlist order.
    assert 'Song A' in final
    assert 'Song B' in final
    assert final.index('Song A') < final.index('Song B')


def test_process_batch_m3u_grows_with_each_completed_track(
    monkeypatch, tmp_path
):
    """Each finished track must land in the M3U immediately — not be held
    back until the whole batch is done."""
    songs = [
        {'song_id': 'a', 'name': 'Song A', 'artists': ['Artist A']},
        {'song_id': 'b', 'name': 'Song B', 'artists': ['Artist B']},
        {'song_id': 'c', 'name': 'Song C', 'artists': ['Artist C']},
    ]
    dl = _make_downloader(tmp_path)
    monkeypatch.setattr(app_state.state, 'downloader', dl)
    monkeypatch.setattr(app_state.state, 'download_jobs', {})
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)

    release_b = asyncio.Event()
    release_c = asyncio.Event()

    async def fake_run_download(
        song, song_id, subdir=None, delay_seconds=0, **_kwargs
    ):
        if song['song_id'] == 'b':
            await release_b.wait()
        elif song['song_id'] == 'c':
            await release_c.wait()
        return _write_track_file(dl, song, subdir)

    monkeypatch.setattr(download_service, 'run_download', fake_run_download)

    m3u_path = tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u'

    def _m3u_text() -> str:
        return m3u_path.read_text(encoding='utf-8')

    async def _scenario():
        task = asyncio.create_task(
            batch_jobs.process_batch(
                songs,
                ['job-a', 'job-b', 'job-c'],
                playlist_url='',
                generate_m3u=True,
                playlist_name=PLAYLIST_NAME,
            )
        )

        assert await _wait_for(m3u_path.exists), 'no M3U after first track'
        after_a = _m3u_text()

        # Let B through; it must show up without waiting for C.
        release_b.set()
        assert await _wait_for(lambda: 'Song B' in _m3u_text()), (
            'Song B was not added to the M3U while Song C was still pending'
        )
        after_b = _m3u_text()
        assert not task.done(), 'batch finished before the assertion ran'

        release_c.set()
        await task
        return after_a, after_b, _m3u_text()

    after_a, after_b, final = asyncio.run(_scenario())

    assert 'Song A' in after_a
    assert 'Song B' not in after_a
    assert 'Song C' not in after_a

    assert 'Song A' in after_b
    assert 'Song B' in after_b
    assert 'Song C' not in after_b

    assert 'Song C' in final
    assert (
        final.index('Song A') < final.index('Song B') < final.index('Song C')
    )


def test_process_batch_skips_m3u_when_generation_disabled(
    monkeypatch, tmp_path
):
    songs = [{'song_id': 'a', 'name': 'Song A', 'artists': ['Artist A']}]
    dl = _make_downloader(tmp_path)
    monkeypatch.setattr(app_state.state, 'downloader', dl)
    monkeypatch.setattr(app_state.state, 'download_jobs', {})
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)

    async def fake_run_download(
        song, song_id, subdir=None, delay_seconds=0, **_kwargs
    ):
        return _write_track_file(dl, song, subdir)

    monkeypatch.setattr(download_service, 'run_download', fake_run_download)

    asyncio.run(
        batch_jobs.process_batch(
            songs,
            ['job-a'],
            playlist_url='',
            generate_m3u=False,
            playlist_name=PLAYLIST_NAME,
        )
    )

    assert not (tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u').exists()


def test_process_batch_m3u_keeps_playlist_order_not_completion_order(
    monkeypatch, tmp_path
):
    # The second song finishes first; the M3U must still list them in
    # playlist order.
    songs = [
        {'song_id': 'a', 'name': 'Song A', 'artists': ['Artist A']},
        {'song_id': 'b', 'name': 'Song B', 'artists': ['Artist B']},
    ]
    dl = _make_downloader(tmp_path)
    monkeypatch.setattr(app_state.state, 'downloader', dl)
    monkeypatch.setattr(app_state.state, 'download_jobs', {})
    monkeypatch.setattr(app_state.state, 'download_semaphore', None)

    b_done = asyncio.Event()

    async def fake_run_download(
        song, song_id, subdir=None, delay_seconds=0, **_kwargs
    ):
        if song['song_id'] == 'a':
            await b_done.wait()
        filename = _write_track_file(dl, song, subdir)
        if song['song_id'] == 'b':
            b_done.set()
        return filename

    monkeypatch.setattr(download_service, 'run_download', fake_run_download)

    asyncio.run(
        batch_jobs.process_batch(
            songs,
            ['job-a', 'job-b'],
            playlist_url='',
            generate_m3u=True,
            playlist_name=PLAYLIST_NAME,
        )
    )

    final = (tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u').read_text(
        encoding='utf-8'
    )
    assert final.index('Song A') < final.index('Song B')


# ── Playlist Monitor sweeps (monitor.check_playlist) ────────────────────────


class _FakeMonitorDB:
    @staticmethod
    def get_track_filenames(playlist_id):
        return {}

    @staticmethod
    def mark_track_downloaded(playlist_id, track_id, filename, **_kwargs):
        pass

    @staticmethod
    def update_playlist(playlist_id, **kwargs):
        pass


def _monitored_playlist():
    return monitor.MonitoredPlaylist(
        id=1,
        spotify_id='pl123',
        name=PLAYLIST_NAME,
        url='https://open.spotify.com/playlist/pl123',
        interval_minutes=60,
        enabled=True,
        last_checked=None,
        last_track_count=0,
        created_at='2026-01-01T00:00:00+00:00',
    )


def test_check_playlist_writes_m3u_before_slow_track_finishes(
    monkeypatch, tmp_path
):
    tracks = [
        {'song_id': 'a', 'name': 'Song A', 'artists': ['Artist A']},
        {'song_id': 'b', 'name': 'Song B', 'artists': ['Artist B']},
    ]
    dl = _make_downloader(tmp_path)

    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda spotify_id: tracks
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda track_id: {})

    # download() runs in a worker thread, so the slow track blocks on a
    # threading primitive rather than an asyncio one.
    release_slow = threading.Event()

    def fake_download(song, cb, subdir=None):
        if song['song_id'] == 'b':
            release_slow.wait(timeout=5)
        return _write_track_file(dl, song, subdir)

    monkeypatch.setattr(dl, 'download', fake_download)

    m3u_path = tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u'

    async def fake_broadcast(_msg):
        return None

    async def _scenario():
        task = asyncio.create_task(
            monitor.check_playlist(
                _monitored_playlist(),
                _FakeMonitorDB(),
                dl,
                fake_broadcast,
                asyncio.get_running_loop(),
                settings={'generate_m3u': True},
            )
        )

        appeared = await _wait_for(m3u_path.exists)
        assert appeared, 'M3U was not written before the slow track finished'
        early = m3u_path.read_text(encoding='utf-8')
        assert not task.done(), 'sweep finished before the assertion ran'

        release_slow.set()
        downloaded = await task
        return early, m3u_path.read_text(encoding='utf-8'), downloaded

    early, final, downloaded = asyncio.run(_scenario())

    assert downloaded == 2
    assert early.startswith('#EXTM3U')
    assert 'Song A' in early
    assert 'Song B' not in early
    assert 'Song A' in final
    assert 'Song B' in final


def test_check_playlist_m3u_grows_with_each_completed_track(
    monkeypatch, tmp_path
):
    """A monitor sweep must add each track to the M3U as it lands."""
    tracks = [
        {'song_id': 'a', 'name': 'Song A', 'artists': ['Artist A']},
        {'song_id': 'b', 'name': 'Song B', 'artists': ['Artist B']},
        {'song_id': 'c', 'name': 'Song C', 'artists': ['Artist C']},
    ]
    dl = _make_downloader(tmp_path)

    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda spotify_id: tracks
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda track_id: {})

    release_b = threading.Event()
    release_c = threading.Event()

    def fake_download(song, cb, subdir=None):
        if song['song_id'] == 'b':
            release_b.wait(timeout=5)
        elif song['song_id'] == 'c':
            release_c.wait(timeout=5)
        return _write_track_file(dl, song, subdir)

    monkeypatch.setattr(dl, 'download', fake_download)

    m3u_path = tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u'

    def _m3u_text() -> str:
        return m3u_path.read_text(encoding='utf-8')

    async def fake_broadcast(_msg):
        return None

    async def _scenario():
        task = asyncio.create_task(
            monitor.check_playlist(
                _monitored_playlist(),
                _FakeMonitorDB(),
                dl,
                fake_broadcast,
                asyncio.get_running_loop(),
                settings={'generate_m3u': True},
            )
        )

        assert await _wait_for(m3u_path.exists), 'no M3U after first track'
        after_a = _m3u_text()

        release_b.set()
        assert await _wait_for(lambda: 'Song B' in _m3u_text()), (
            'Song B was not added to the M3U while Song C was still pending'
        )
        after_b = _m3u_text()
        assert not task.done(), 'sweep finished before the assertion ran'

        release_c.set()
        await task
        return after_a, after_b, _m3u_text()

    after_a, after_b, final = asyncio.run(_scenario())

    assert 'Song A' in after_a
    assert 'Song B' not in after_a

    assert 'Song A' in after_b
    assert 'Song B' in after_b
    assert 'Song C' not in after_b

    assert 'Song C' in final
    assert (
        final.index('Song A') < final.index('Song B') < final.index('Song C')
    )


def test_check_playlist_reuses_files_from_earlier_sweeps_in_the_m3u(
    monkeypatch, tmp_path
):
    """Tracks downloaded in a previous sweep must stay in the M3U written
    during the current one, not be dropped until the final rewrite."""
    tracks = [
        {'song_id': 'old', 'name': 'Old Song', 'artists': ['Artist O']},
        {'song_id': 'new', 'name': 'New Song', 'artists': ['Artist N']},
    ]
    dl = _make_downloader(tmp_path)
    subdir = PLAYLIST_NAME

    # Pretend 'old' came from an earlier sweep: its file is on disk and
    # the DB knows its filename.
    old_filename = _write_track_file(dl, tracks[0], subdir)

    class _DBWithHistory:
        @staticmethod
        def get_track_filenames(playlist_id):
            return {'old': old_filename}

        @staticmethod
        def mark_track_downloaded(playlist_id, track_id, filename, **_kwargs):
            pass

        @staticmethod
        def update_playlist(playlist_id, **kwargs):
            pass

    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda spotify_id: tracks
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda track_id: {})
    monkeypatch.setattr(
        dl,
        'download',
        lambda song, cb, subdir=None: _write_track_file(dl, song, subdir),
    )

    async def fake_broadcast(_msg):
        return None

    async def _scenario():
        return await monitor.check_playlist(
            _monitored_playlist(),
            _DBWithHistory(),
            dl,
            fake_broadcast,
            asyncio.get_running_loop(),
            settings={'generate_m3u': True},
        )

    downloaded = asyncio.run(_scenario())
    final = (tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u').read_text(
        encoding='utf-8'
    )

    assert downloaded == 1  # only the new track was fetched
    assert 'Old Song' in final
    assert 'New Song' in final


def test_check_playlist_skips_m3u_when_generation_disabled(
    monkeypatch, tmp_path
):
    tracks = [{'song_id': 'a', 'name': 'Song A', 'artists': ['Artist A']}]
    dl = _make_downloader(tmp_path)

    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda spotify_id: tracks
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda track_id: {})
    monkeypatch.setattr(
        dl,
        'download',
        lambda song, cb, subdir=None: _write_track_file(dl, song, subdir),
    )

    async def fake_broadcast(_msg):
        return None

    async def _scenario():
        return await monitor.check_playlist(
            _monitored_playlist(),
            _FakeMonitorDB(),
            dl,
            fake_broadcast,
            asyncio.get_running_loop(),
            settings={'generate_m3u': False},
        )

    assert asyncio.run(_scenario()) == 1
    assert not (tmp_path / PLAYLIST_NAME / f'{PLAYLIST_NAME}.m3u').exists()
