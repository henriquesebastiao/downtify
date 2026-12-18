"""Library upgrade: music videos for songs already in the library, in two
steps - look them up and list them (nothing is downloaded), then save the
ones picked. Offline: the YouTube Music search and yt-dlp are faked."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import pytest
from fastapi import HTTPException

from downtify.auth.core import ADMIN, classify
from downtify.downloads import disk_guard, music_video, music_video_files
from downtify.downloads.music_video import OFFICIAL_TYPE, MusicVideos
from downtify.services import state as app_state
from downtify.upgrade.runner import (
    CATEGORY_ISRC,
    CATEGORY_VIDEO,
    CATEGORY_VIDEO_CHECK,
    CATEGORY_VIDEO_FILES,
    CATEGORY_VIDEO_LOOKUP,
    VIDEO_LOOKUP_GAP,
    UpgradeOptions,
    normalize_categories,
)
from downtify.upgrade.store import (
    JOB_DONE,
    JOB_FAILED,
    JOB_QUEUED,
    JOB_SKIPPED,
    STATE_DONE,
    STATE_PAUSED,
    STATE_READY,
)
from downtify.web.routes import library_tools
from tests.test_library_upgrade import (
    _context,
    _runner,
    _wait,
    _write_track,
)
from tests.test_music_video import FIND as _FOUND
from tests.test_music_video import _downloader, _FakeYDL, _row

# A video as long as the songs these tests write (_write_track: 2.6 s),
# so that only what a test changes can make it the wrong one.
FIND = {**_FOUND, 'seconds': 3}

ROW = _row(
    'Night Drive (Official Video)',
    vid='abcdefghijk',
    videoType=OFFICIAL_TYPE,
)


def _library(tmp_path: Path, *names: str):
    """A library of *names* and an upgrade runner that can save videos."""

    ctx = _context(tmp_path)
    for name in names:
        _write_track(ctx.download_dir / name)
    store = MusicVideos(tmp_path / 'lib.db')
    runner = _runner(tmp_path, ctx)
    runner.deps.music_videos = store
    runner.deps.downloader = _downloader
    # Whatever the machine running the tests has free.
    runner.deps.settings = lambda: {'min_free_space_gb': 0}
    # No waiting between two searches (see _waits).
    runner.video_lookup_gap = 0
    return ctx, store, runner


def _waits(runner: Any, gap: float) -> list[float]:
    """Space the lookups *gap* seconds apart without sleeping; how long
    the run waited, each time."""

    waited: list[float] = []
    stop = runner._stop

    def wait(timeout: Optional[float] = None) -> bool:
        waited.append(timeout)
        return stop.is_set()

    stop.wait = wait
    runner.video_lookup_gap = gap
    return waited


def _searching(monkeypatch: Any, answer: Any) -> list[str]:
    """Fake the YouTube Music lookup; the song titles it was asked for."""

    asked: list[str] = []

    def find_video(
        song: dict[str, Any], *, strict: bool = False, **_kw: Any
    ) -> Any:
        assert strict, 'the lookup must tell an outage from "no video"'
        asked.append(str(song.get('name')))
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(music_video, 'find_video', find_video)
    return asked


def _downloading(monkeypatch: Any, error: Optional[Exception] = None) -> None:
    _FakeYDL.urls.clear()
    if error is None:
        monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
        return

    class _Refused(_FakeYDL):
        @staticmethod
        def download(urls: list[str]) -> None:
            raise error

    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _Refused)


def _scan(runner: Any, category: str, **options: Any) -> None:
    runner.start_scan(UpgradeOptions(categories=(category,), **options))
    _wait(runner)


def _run(runner: Any, category: str, **options: Any) -> dict[str, Any]:
    """Scan and run *category*; the run's jobs by file."""

    _scan(runner, category, **options)
    if runner.status()['counts']['total']:
        runner.start((category,))
        _wait(runner)
    jobs = runner.db.jobs(runner.db.latest_run()['id'])
    return {job['file']: job for job in jobs}


# ── Two runs of their own ────────────────────────────────────────────


def test_music_videos_are_runs_of_their_own() -> None:
    assert normalize_categories(['music_video_lookup', 'artwork']) == (
        CATEGORY_VIDEO_LOOKUP,
    )
    assert normalize_categories(['music_video', 'lyrics']) == (CATEGORY_VIDEO,)
    # Asked for both, only the step that downloads nothing runs.
    assert normalize_categories(['music_video', 'music_video_lookup']) == (
        CATEGORY_VIDEO_LOOKUP,
    )
    # The older runs keep their place first.
    assert normalize_categories(['isrc', 'music_video']) == (CATEGORY_ISRC,)
    # Checking the saved ones first: it changes nothing.
    assert normalize_categories([
        'music_video_check',
        'music_video_lookup',
    ]) == (CATEGORY_VIDEO_CHECK,)
    # Writing the files for media servers: after the check, before the
    # steps that look up or download.
    assert normalize_categories(['music_video_files', 'artwork']) == (
        CATEGORY_VIDEO_FILES,
    )
    assert normalize_categories([
        'music_video_check',
        'music_video_files',
    ]) == (CATEGORY_VIDEO_CHECK,)
    assert normalize_categories([
        'music_video_files',
        'music_video_lookup',
        'music_video',
    ]) == (CATEGORY_VIDEO_FILES,)
    # The default never includes them.
    assert CATEGORY_VIDEO_FILES not in normalize_categories(None)
    assert CATEGORY_VIDEO not in normalize_categories(None)
    assert CATEGORY_VIDEO_CHECK not in normalize_categories(None)
    assert CATEGORY_VIDEO_LOOKUP not in normalize_categories(['nonsense'])


# ── Step 1: look up and list ─────────────────────────────────────────


def test_the_lookup_scan_queues_songs_with_no_video_and_none_found(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3', 'has.mp3', 'found.mp3')
    store.set('has.mp3', 'has-video.mp4', 'zyxwvutsrqp')
    store.remember_find('found.mp3', FIND)
    asked = _searching(monkeypatch, ROW)

    _scan(runner, CATEGORY_VIDEO_LOOKUP)

    assert runner.status()['state'] == STATE_READY
    assert runner.scan_summary()['categories'] == {
        'artwork': 0,
        'lyrics': 0,
        'metadata': 0,
        'music_video_lookup': 1,
    }
    jobs = runner.db.jobs(runner.db.latest_run()['id'])
    assert [job['file'] for job in jobs] == ['a.mp3']
    # The scan asks nobody: the lookups wait for the run.
    assert asked == []


def test_the_lookup_lists_the_video_and_downloads_nothing(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    asked = _searching(monkeypatch, ROW)
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']

    assert job['status'] == JOB_DONE
    # Worded as a find: this run saved nothing.
    assert job['detail'] == (
        'Found, not downloaded: "Night Drive (Official Video)" '
        'by Nora Vale (3:25, official)'
    )
    assert job['changed'] == []
    assert asked == ['Track']
    found = store.find('a.mp3')
    assert found['video_id'] == 'abcdefghijk'
    assert found['song_title'] == 'Track'
    assert found['song_artist'] == 'Artist'
    assert store.get('a.mp3') is None
    assert sorted(p.name for p in ctx.download_dir.iterdir()) == ['a.mp3']

    # Looked up again: the song is on the list already, nobody is asked.
    asked.clear()
    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert asked == []


def test_a_song_without_a_video_is_not_asked_about_again_for_a_while(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    asked = _searching(monkeypatch, None)

    job = _run(runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == 'No music video found'
    assert store.find('a.mp3') is None

    asked.clear()
    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert asked == []
    assert runner.scan_summary()['recently_checked'] == 1
    # "Always check every track" goes past the memory.
    assert list(_run(runner, CATEGORY_VIDEO_LOOKUP, recheck_days=0)) == [
        'a.mp3'
    ]
    assert asked == ['Track']


def test_a_failed_search_is_not_remembered_as_no_video(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    _searching(monkeypatch, OSError('timed out'))

    job = _run(runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']

    assert job['status'] == JOB_FAILED
    assert 'timed out' in job['detail']
    assert store.find('a.mp3') is None
    # The next lookup asks about it again.
    _searching(monkeypatch, ROW)
    assert _run(runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']['status'] == JOB_DONE


def test_the_lookup_pauses_when_the_search_keeps_failing(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _library(
        tmp_path, 'a.mp3', 'b.mp3', 'c.mp3', 'd.mp3', 'e.mp3'
    )
    asked = _searching(monkeypatch, OSError('timed out'))

    jobs = _run(runner, CATEGORY_VIDEO_LOOKUP)

    # Three in a row is an outage, not three odd songs: stop asking.
    assert len(asked) == 3
    assert [job['status'] for job in jobs.values()].count(JOB_FAILED) == 3
    assert [job['status'] for job in jobs.values()].count(JOB_QUEUED) == 2
    status = runner.status()
    assert status['state'] == STATE_PAUSED
    assert 'timed out' in status['pause_reason']

    # Resumed once the search works again, the rest is looked up.
    _searching(monkeypatch, ROW)
    runner.resume()
    _wait(runner)
    status = runner.status()
    assert status['state'] == STATE_DONE
    assert 'pause_reason' not in status
    assert status['counts']['completed'] == 2


def test_a_lookup_drops_found_videos_of_songs_that_are_gone(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    store.remember_find('moved-away.mp3', FIND)
    _searching(monkeypatch, ROW)

    _scan(runner, CATEGORY_VIDEO_LOOKUP)

    assert [row['file'] for row in store.finds()] == ['a.mp3']


# ── Step 2: save the ones picked ─────────────────────────────────────


def test_the_download_scan_queues_only_songs_with_a_found_video(
    tmp_path: Path,
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3', 'none.mp3')
    store.remember_find('a.mp3', FIND)
    store.remember_find('b.mp3', FIND)

    _scan(runner, CATEGORY_VIDEO)

    assert runner.scan_summary()['categories']['music_video'] == 2
    jobs = runner.db.jobs(runner.db.latest_run()['id'])
    assert sorted(job['file'] for job in jobs) == ['a.mp3', 'b.mp3']

    # Only the songs picked by hand, when some were.
    _scan(runner, CATEGORY_VIDEO, files=('b.mp3', 'none.mp3'))
    jobs = runner.db.jobs(runner.db.latest_run()['id'])
    assert [job['file'] for job in jobs] == ['b.mp3']


def test_the_found_video_is_saved_next_to_the_song(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    _downloading(monkeypatch)
    # Saved as found: nobody is asked a second time.
    monkeypatch.setattr(music_video, 'find_video', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_DONE
    assert job['detail'] == 'Music video saved (0 MB)'
    assert job['changed'] == [CATEGORY_VIDEO]
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abcdefghijk']
    assert (ctx.download_dir / 'a-video.mp4').read_bytes() == b'video'
    assert store.get('a.mp3') == 'a-video.mp4'
    assert store.video_id('a.mp3') == 'abcdefghijk'
    assert store.find('a.mp3') is None
    assert runner.status()['state'] == STATE_DONE


def test_a_saved_video_gets_its_media_server_files(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    _downloading(monkeypatch)
    written: list[tuple[str, bool]] = []

    def media_files(stored: str, *, ask: bool = False) -> str:
        # As a live video renamed for Plex: the run reports the new file.
        renamed = ctx.download_dir / 'a-live.mp4'
        (ctx.download_dir / 'a-video.mp4').replace(renamed)
        store.move(stored, 'a-live.mp4')
        written.append((stored, ask))
        return music_video_files.TAGGED

    runner.deps.media_files = media_files

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_DONE
    assert job['detail'] == 'Music video saved (0 MB)'
    # Just saved: YouTube may be asked what it is.
    assert written == [('a.mp3', True)]
    assert store.get('a.mp3') == 'a-live.mp4'


def test_a_linked_video_gets_its_media_server_files(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3')
    (ctx.download_dir / 'a-video.mp4').write_bytes(b'video')
    store.set('a.mp3', 'a-video.mp4', 'abcdefghijk')
    store.remember_find('b.mp3', FIND)
    _downloading(monkeypatch)
    written: list[tuple[str, bool]] = []
    runner.deps.media_files = lambda stored, ask=False: (
        written.append((stored, ask)) or music_video_files.TAGGED
    )

    job = _run(runner, CATEGORY_VIDEO)['b.mp3']

    assert job['status'] == JOB_DONE
    assert _FakeYDL.urls == []
    assert written == [('b.mp3', True)]


def test_the_bot_check_pauses_the_run_and_keeps_the_song_queued(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3')
    store.remember_find('a.mp3', FIND)
    store.remember_find('b.mp3', FIND)
    _downloading(
        monkeypatch,
        RuntimeError("ERROR: Sign in to confirm you're not a bot."),
    )

    jobs = _run(runner, CATEGORY_VIDEO)

    # Not one more request after YouTube said no.
    assert {job['status'] for job in jobs.values()} == {JOB_QUEUED}
    status = runner.status()
    assert status['state'] == STATE_PAUSED
    assert 'not a bot' in status['pause_reason']
    assert store.count_finds() == 2
    assert not (ctx.download_dir / 'a-video.mp4').exists()


def test_a_video_that_is_gone_leaves_the_list(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    _downloading(monkeypatch, RuntimeError('ERROR: Video unavailable'))

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == (
        'Not available on YouTube (Video unavailable); taken off the list'
    )
    assert store.find('a.mp3') is None
    assert runner.status()['state'] == STATE_DONE
    # And it isn't looked up again straight away.
    _searching(monkeypatch, ROW)
    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}


def test_a_still_image_on_the_list_is_not_downloaded(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    checked: list[str] = []

    def is_still_image(video_id: str) -> bool:
        checked.append(video_id)
        return True

    monkeypatch.setattr(music_video, 'is_still_image', is_still_image)
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert checked == [FIND['video_id']]
    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == (
        'Only a still image on YouTube, not a video; taken off the list'
    )
    assert store.find('a.mp3') is None
    assert not (ctx.download_dir / 'a-video.mp4').exists()
    assert runner.status()['state'] == STATE_DONE
    # The next lookup asks again at once: the song may have a real
    # video further down the search.
    asked = _searching(monkeypatch, None)
    _run(runner, CATEGORY_VIDEO_LOOKUP)
    assert asked == ['Track']


@pytest.mark.parametrize(
    ('find', 'reason'),
    [
        (
            {'video_title': 'Track (Neon Remix)'},
            'The video is another version of the song',
        ),
        (
            {'official': False, 'video_title': 'Track', 'seconds': 64},
            'The video is 1:04 long, the song 0:03',
        ),
    ],
)
def test_a_listed_video_the_rules_now_reject_is_not_downloaded(
    tmp_path: Path, monkeypatch: Any, find: dict[str, Any], reason: str
) -> None:
    """Listed under an older rule: checked again, offline, first."""

    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', {**FIND, **find})
    monkeypatch.setattr(music_video, 'video_kind', pytest.fail)
    monkeypatch.setattr(music_video, 'is_still_image', pytest.fail)
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == f'{reason}; taken off the list'
    assert store.find('a.mp3') is None
    assert not (ctx.download_dir / 'a-video.mp4').exists()
    # Not remembered as looked at: the next lookup, under the rules in
    # force, may find the song's own video.
    asked = _searching(monkeypatch, None)
    _run(runner, CATEGORY_VIDEO_LOOKUP)
    assert asked == ['Track']


def test_a_version_only_youtube_musics_listing_names_is_downloaded(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """YouTube Music copied the album's edition onto the video's listing:
    the uploader's own title, read once, says it is the song's video."""

    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find(
        'a.mp3', {**FIND, 'video_title': 'Track (Gold Edition)'}
    )
    asked: list[str] = []

    def youtube_title(video_id: str) -> str:
        asked.append(video_id)
        return 'Nora Vale - Track (Official Music Video)'

    monkeypatch.setattr(music_video, 'youtube_title', youtube_title)
    _downloading(monkeypatch)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_DONE
    assert store.get('a.mp3') == 'a-video.mp4'
    assert asked == [FIND['video_id']]


def test_a_version_the_uploader_names_too_is_still_taken_off_the_list(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', {**FIND, 'video_title': 'Track (Neon Remix)'})
    monkeypatch.setattr(
        music_video,
        'youtube_title',
        lambda video_id: 'Nora Vale - Track (Neon Remix) [Official Video]',
    )
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == (
        'The video is another version of the song; taken off the list'
    )
    assert store.find('a.mp3') is None


def test_a_video_found_for_several_songs_is_downloaded_once(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3', 'c.mp3')
    for name in ('a.mp3', 'b.mp3', 'c.mp3'):
        store.remember_find(name, FIND)
    _downloading(monkeypatch)
    checked: list[str] = []

    def is_still_image(video_id: str) -> bool:
        checked.append(video_id)
        return False

    monkeypatch.setattr(music_video, 'is_still_image', is_still_image)

    jobs = _run(runner, CATEGORY_VIDEO)

    assert {job['status'] for job in jobs.values()} == {JOB_DONE}
    # One request to YouTube: the other songs get the file saved first.
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=abcdefghijk']
    assert checked == [FIND['video_id']]
    first = ctx.download_dir / 'a-video.mp4'
    for name in ('b', 'c'):
        assert (ctx.download_dir / f'{name}-video.mp4').samefile(first)
        assert store.video_id(f'{name}.mp3') == 'abcdefghijk'
    assert jobs['b.mp3']['detail'] == (
        'Music video saved (the file a.mp3 has, not downloaded again)'
    )
    assert store.count_finds() == 0


def test_each_song_downloads_its_video_when_links_are_off(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3')
    runner.deps.settings = lambda: {
        'min_free_space_gb': 0,
        'music_video_shared': 'download',
    }
    for name in ('a.mp3', 'b.mp3'):
        store.remember_find(name, FIND)
    _downloading(monkeypatch)
    checked: list[str] = []

    def is_still_image(video_id: str) -> bool:
        checked.append(video_id)
        return False

    monkeypatch.setattr(music_video, 'is_still_image', is_still_image)

    jobs = _run(runner, CATEGORY_VIDEO)

    assert {job['status'] for job in jobs.values()} == {JOB_DONE}
    assert _FakeYDL.urls == [
        'https://www.youtube.com/watch?v=abcdefghijk',
        'https://www.youtube.com/watch?v=abcdefghijk',
    ]
    # Each download is checked like any other.
    assert checked == [FIND['video_id'], FIND['video_id']]
    assert not (ctx.download_dir / 'b-video.mp4').samefile(
        ctx.download_dir / 'a-video.mp4'
    )
    assert jobs['b.mp3']['detail'].startswith('Music video saved (')
    assert 'not downloaded again' not in jobs['b.mp3']['detail']


def test_a_failed_download_keeps_the_found_video(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    _downloading(
        monkeypatch, RuntimeError('Requested format is not available')
    )

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_FAILED
    assert 'Requested format is not available' in job['detail']
    assert store.find('a.mp3')['video_id'] == 'abcdefghijk'


def test_downloads_pause_when_they_keep_failing(
    tmp_path: Path, monkeypatch: Any
) -> None:
    names = ('a.mp3', 'b.mp3', 'c.mp3', 'd.mp3')
    _ctx, store, runner = _library(tmp_path, *names)
    for name in names:
        store.remember_find(name, FIND)
    _downloading(
        monkeypatch, RuntimeError('Requested format is not available')
    )

    jobs = _run(runner, CATEGORY_VIDEO)

    statuses = [job['status'] for job in jobs.values()]
    assert statuses.count(JOB_FAILED) == 3
    assert statuses.count(JOB_QUEUED) == 1
    status = runner.status()
    assert status['state'] == STATE_PAUSED
    assert 'Requested format is not available' in status['pause_reason']


def test_too_little_free_space_pauses_before_downloading(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    runner.deps.settings = lambda: {'min_free_space_gb': 5}
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)
    looked_at: list[Path] = []

    def lowest(paths: Any) -> disk_guard.Low:
        looked_at.extend(paths)
        return disk_guard.Low(str(ctx.download_dir), 2 * disk_guard.GB)

    monkeypatch.setattr(disk_guard, 'lowest', lowest)

    jobs = _run(runner, CATEGORY_VIDEO)

    assert jobs['a.mp3']['status'] == JOB_QUEUED
    status = runner.status()
    assert status['state'] == STATE_PAUSED
    assert status['pause_reason'] == (
        f'Only 2.0 GB free in {ctx.download_dir}, below the 5 GB limit '
        '(Settings > Downloads & files)'
    )
    # The folder the video would be written to is the one looked at.
    assert looked_at == [ctx.download_dir]
    assert store.find('a.mp3') is not None


def test_the_free_space_limit_can_be_off(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    monkeypatch.setattr(disk_guard, 'lowest', pytest.fail)
    _downloading(monkeypatch)

    assert _run(runner, CATEGORY_VIDEO)['a.mp3']['status'] == JOB_DONE


# ── YouTube Music isn't asked faster than it would put up with ───────


def test_lookups_are_spaced_out(tmp_path: Path, monkeypatch: Any) -> None:
    _ctx, _store, runner = _library(tmp_path, 'a.mp3', 'b.mp3')
    _searching(monkeypatch, ROW)
    waited = _waits(runner, 1.5)

    _run(runner, CATEGORY_VIDEO_LOOKUP)

    assert waited == [1.5, 1.5]


def test_a_failed_search_is_followed_by_the_same_wait(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _library(tmp_path, 'a.mp3')
    _searching(monkeypatch, RuntimeError('no route to host'))
    waited = _waits(runner, 1.5)

    _run(runner, CATEGORY_VIDEO_LOOKUP)

    assert waited == [1.5]


def test_downloads_are_not_held_back(tmp_path: Path, monkeypatch: Any) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    _downloading(monkeypatch)
    waited = _waits(runner, 1.5)

    jobs = _run(runner, CATEGORY_VIDEO)

    assert jobs['a.mp3']['status'] == JOB_DONE
    assert waited == []


def test_the_wait_is_a_second_unless_set_otherwise(tmp_path: Path) -> None:
    runner = _runner(tmp_path, _context(tmp_path))
    assert runner.video_lookup_gap == VIDEO_LOOKUP_GAP == 1.0


# ── The list an admin picks from ─────────────────────────────────────


@pytest.fixture
def served(tmp_path: Path, monkeypatch: Any):
    """A library with two found videos, behind the routes."""

    ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3')
    store.remember_find('a.mp3', FIND)
    store.remember_find('b.mp3', {**FIND, 'official': False})
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    return ctx, store, runner


def test_the_found_videos_are_listed_for_picking(served: Any) -> None:
    listed = library_tools.library_upgrade_music_videos()
    assert listed['total'] == 2
    assert [row['file'] for row in listed['found']] == ['a.mp3', 'b.mp3']
    first = listed['found'][0]
    assert first['video_id'] == 'abcdefghijk'
    assert first['video_title'] == 'Night Drive (Official Video)'
    assert first['song_title'] == 'Night Drive'
    assert first['official'] is True
    assert first['seconds'] == 3


def test_the_list_says_how_a_shared_video_is_saved(
    served: Any, monkeypatch: Any
) -> None:
    """The dialog counts downloads by it: with links one per video,
    otherwise one per song."""

    settings = dict(app_state.state.settings)
    settings.pop('music_video_shared', None)
    monkeypatch.setattr(app_state.state, 'settings', settings)
    assert library_tools.library_upgrade_music_videos()['shared'] == 'link'

    settings['music_video_shared'] = 'download'
    assert library_tools.library_upgrade_music_videos()['shared'] == (
        'download'
    )


def test_each_found_video_names_its_songs_album(served: Any) -> None:
    """Songs that share a video (an album's and a single's) are told
    apart by their album; a song whose file is gone has none."""

    ctx, store, _runner = served
    _write_track(ctx.download_dir / 'b.mp3', album='Night Drive (Single)')
    store.remember_find('gone.mp3', FIND)

    found = library_tools.library_upgrade_music_videos()['found']

    assert {row['file']: row['album'] for row in found} == {
        'a.mp3': 'Album',
        'b.mp3': 'Night Drive (Single)',
        'gone.mp3': '',
    }


def test_every_status_says_how_many_videos_wait(served: Any) -> None:
    _ctx, store, runner = served
    assert runner.status()['music_videos_found'] == 2
    store.forget_finds(['a.mp3'])
    assert library_tools.library_upgrade_status()['music_videos_found'] == 1


def test_a_found_video_taken_off_the_list_is_not_looked_up_again(
    served: Any, monkeypatch: Any
) -> None:
    _ctx, store, runner = served

    out = library_tools.library_upgrade_discard_music_videos({
        'files': ['a.mp3', 'never-found.mp3']
    })

    assert out == {'removed': 1, 'total': 1}
    assert [row['file'] for row in store.finds()] == ['b.mp3']
    # Not on the list, and not asked about again straight away either.
    asked = _searching(monkeypatch, ROW)
    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert asked == []


def test_the_whole_list_can_be_dropped(served: Any) -> None:
    _ctx, store, _runner_ = served
    out = library_tools.library_upgrade_discard_music_videos({'all': True})
    assert out == {'removed': 2, 'total': 0}
    assert store.finds() == []


def test_dropping_needs_to_know_which(served: Any) -> None:
    _ctx, store, _runner_ = served
    for body in ({}, {'files': []}, {'files': 'a.mp3'}, {'all': 'yes'}):
        with pytest.raises(HTTPException) as refused:
            library_tools.library_upgrade_discard_music_videos(body)
        assert refused.value.status_code == 400
    assert store.count_finds() == 2


def test_the_list_is_for_admins() -> None:
    assert classify('GET', '/api/library/upgrade/music-videos') == ADMIN
    assert (
        classify('POST', '/api/library/upgrade/music-videos/discard') == ADMIN
    )


# ── Lyric videos, "official audio" and the artist list ───────────────


def test_the_lookup_follows_the_lyric_video_setting(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _library(tmp_path, 'a.mp3', 'b.mp3')
    wanted: list[Any] = []

    def find_video(song: dict[str, Any], **kw: Any) -> None:
        wanted.append(kw.get('lyric_videos'))

    monkeypatch.setattr(music_video, 'find_video', find_video)

    _run(runner, CATEGORY_VIDEO_LOOKUP, recheck_days=0)
    runner.deps.settings = lambda: {'music_video_lyric_videos': True}
    _run(runner, CATEGORY_VIDEO_LOOKUP, recheck_days=0)

    assert wanted == [False, False, True, True]


def test_a_lyric_video_is_listed_as_one(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    _searching(monkeypatch, {**ROW, 'kind': 'lyric'})

    job = _run(runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']

    assert job['detail'] == (
        'Found, not downloaded: "Night Drive (Official Video)" '
        'by Nora Vale (3:25, official, lyric video)'
    )
    assert store.find('a.mp3')['kind'] == 'lyric'


def test_the_lookup_only_asks_about_the_listed_artists(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, _store, runner = _library(tmp_path, 'a.mp3')
    _write_track(ctx.download_dir / 'nora.mp3', album_artist='Nora Vale')
    _write_track(ctx.download_dir / 'kite.mp3', album_artist='Kite & Co')
    runner.deps.settings = lambda: {'music_video_artists': ['nora vale']}
    _searching(monkeypatch, None)

    _scan(runner, CATEGORY_VIDEO_LOOKUP)

    jobs = runner.db.jobs(runner.db.latest_run()['id'])
    assert [job['file'] for job in jobs] == ['nora.mp3']
    # Left out, not looked at: no song counts as checked.
    assert runner.scan_summary()['recently_checked'] == 0

    # No list: every artist again.
    runner.deps.settings = lambda: {'music_video_artists': []}
    _scan(runner, CATEGORY_VIDEO_LOOKUP)
    jobs = runner.db.jobs(runner.db.latest_run()['id'])
    assert sorted(job['file'] for job in jobs) == [
        'a.mp3',
        'kite.mp3',
        'nora.mp3',
    ]


def _titled(monkeypatch: Any, title: str) -> None:
    monkeypatch.setattr(music_video, 'youtube_title', lambda video_id: title)


def test_a_lyric_video_on_the_list_is_not_downloaded(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    # Listed before lyric videos were told apart.
    store.remember_find('a.mp3', FIND)
    _titled(monkeypatch, 'Nora Vale - "Track" (Official Lyric Video)')
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == (
        'A lyric video on YouTube, not a music video; taken off the list'
    )
    assert store.find('a.mp3') is None
    assert not (ctx.download_dir / 'a-video.mp4').exists()
    # Not remembered as checked: the next lookup takes the next hit.
    asked = _searching(monkeypatch, None)
    _run(runner, CATEGORY_VIDEO_LOOKUP)
    assert asked == ['Track']


def test_a_lyric_video_on_the_list_is_downloaded_when_they_are_wanted(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', {**FIND, 'kind': 'lyric'})
    runner.deps.settings = lambda: {
        'min_free_space_gb': 0,
        'music_video_lyric_videos': True,
    }
    _titled(monkeypatch, 'Nora Vale - "Track" (Official Lyric Video)')
    _downloading(monkeypatch)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_DONE
    assert (ctx.download_dir / 'a-video.mp4').exists()
    assert store.get('a.mp3') == 'a-video.mp4'


@pytest.mark.parametrize('lyric_videos', [False, True])
def test_official_audio_on_the_list_is_not_downloaded(
    tmp_path: Path, monkeypatch: Any, lyric_videos: bool
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', FIND)
    runner.deps.settings = lambda: {
        'min_free_space_gb': 0,
        'music_video_lyric_videos': lyric_videos,
    }
    _titled(monkeypatch, 'Nora Vale - "Track" (Official Audio)')
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == (
        'Only the audio with a picture on YouTube, not a music video; '
        'taken off the list'
    )
    assert store.find('a.mp3') is None
    assert not (ctx.download_dir / 'a-video.mp4').exists()


def test_a_playthrough_on_the_list_is_not_downloaded(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    # Listed under the song's plain name, before these were told apart.
    store.remember_find('a.mp3', FIND)
    _titled(monkeypatch, 'Nora Vale - Track Drum Playthrough')
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == (
        'A video about the song on YouTube (a playthrough or the like), '
        'not a music video; taken off the list'
    )
    assert store.find('a.mp3') is None
    assert not (ctx.download_dir / 'a-video.mp4').exists()


def test_a_live_video_is_listed_as_one(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    _searching(monkeypatch, {**ROW, 'kind': 'live'})

    job = _run(runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']

    assert job['detail'] == (
        'Found, not downloaded: "Night Drive (Official Video)" '
        'by Nora Vale (3:25, official, live video)'
    )
    assert store.find('a.mp3')['kind'] == 'live'


def test_a_live_video_on_the_list_is_downloaded(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    store.remember_find('a.mp3', {**FIND, 'kind': 'live'})
    _titled(monkeypatch, 'Nora Vale - Track (Live at Wembley)')
    _downloading(monkeypatch)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_DONE
    assert store.get('a.mp3') == 'a-video.mp4'


def test_the_download_only_takes_the_listed_artists(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """Videos found before the artist list was made, or for an artist
    taken off it since, are not downloaded: they leave the list, and a
    later lookup asks again once their artist is on it."""

    ctx, store, runner = _library(tmp_path, 'a.mp3')
    _write_track(ctx.download_dir / 'nora.mp3', album_artist='Nora Vale')
    for name in ('a.mp3', 'nora.mp3'):
        store.remember_find(name, FIND)
    runner.deps.settings = lambda: {
        'min_free_space_gb': 0,
        'music_video_artists': ['nora vale'],
    }
    _downloading(monkeypatch)

    jobs = _run(runner, CATEGORY_VIDEO)

    assert list(jobs) == ['nora.mp3']
    assert store.get('nora.mp3') == 'nora-video.mp4'
    assert store.find('a.mp3') is None
    # Not remembered as looked at: once listed, the next lookup asks.
    runner.deps.settings = lambda: {'music_video_artists': ['artist']}
    asked = _searching(monkeypatch, None)
    _run(runner, CATEGORY_VIDEO_LOOKUP)
    assert asked == ['Track']


def test_a_lookup_takes_the_unlisted_artists_off_the_list(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    _write_track(ctx.download_dir / 'nora.mp3', album_artist='Nora Vale')
    for name in ('a.mp3', 'nora.mp3'):
        store.remember_find(name, FIND)
    runner.deps.settings = lambda: {'music_video_artists': ['Nora Vale']}
    _searching(monkeypatch, None)

    _run(runner, CATEGORY_VIDEO_LOOKUP)

    assert [row['file'] for row in store.finds()] == ['nora.mp3']
    assert runner.status()['music_videos_found'] == 1


def test_the_list_shows_only_the_listed_artists(
    served: Any, monkeypatch: Any
) -> None:
    ctx, store, _runner = served
    # A song by two artists, one of them listed, stays.
    _write_track(ctx.download_dir / 'b.mp3', album_artist='Nora Vale')
    settings = {
        **app_state.state.settings,
        'music_video_artists': ['nora vale'],
    }
    monkeypatch.setattr(app_state.state, 'settings', settings)

    listed = library_tools.library_upgrade_music_videos()

    assert [row['file'] for row in listed['found']] == ['b.mp3']
    assert listed['total'] == 1
    # Only shown apart, not dropped: the list may be widened again.
    assert store.count_finds() == 2


def test_a_job_links_the_video_it_is_about(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3', 'c.mp3')
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'music_videos', store)

    def find_video(song: dict[str, Any], **_kw: Any) -> Any:
        return ROW

    monkeypatch.setattr(music_video, 'find_video', find_video)
    _run(runner, CATEGORY_VIDEO_LOOKUP)
    # One saved since, one taken off the list.
    store.set('b.mp3', 'b-video.mp4', 'zyxwvutsrqp')
    store.forget_finds(['c.mp3'])

    jobs = {
        job['file']: job
        for job in library_tools.library_upgrade_jobs(status=None, limit=100)
    }

    assert jobs['a.mp3']['video_url'] == (
        'https://www.youtube.com/watch?v=abcdefghijk'
    )
    assert jobs['b.mp3']['video_url'] == (
        'https://www.youtube.com/watch?v=zyxwvutsrqp'
    )
    assert 'video_url' not in jobs['c.mp3']


def test_other_runs_jobs_carry_no_video_link(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _library(tmp_path, 'a.mp3')
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    store.remember_find('a.mp3', FIND)
    monkeypatch.setattr(store, 'finds', pytest.fail)

    _scan(runner, CATEGORY_ISRC)

    for job in library_tools.library_upgrade_jobs(status=None, limit=100):
        assert 'video_url' not in job


def test_the_status_says_whether_media_server_files_are_on(
    served: Any,
) -> None:
    _ctx, _store, runner = served
    assert runner.status()['music_video_media_files'] is False
    runner.deps.settings = lambda: {'music_video_media_files': True}
    assert runner.status()['music_video_media_files'] is True


def test_the_status_says_how_many_artists_the_lookup_is_limited_to(
    served: Any,
) -> None:
    _ctx, _store, runner = served
    assert runner.status()['music_video_artists'] == 0
    runner.deps.settings = lambda: {
        'music_video_artists': ['Nora Vale', 'nora vale', 'Kite & Co']
    }
    assert runner.status()['music_video_artists'] == 2  # noqa: PLR2004


# ── Checking the saved ones ──────────────────────────────────────────

SAVED_TITLES = {
    'aaaaaaaaaaa': 'Nora Vale - Track Drum Playthrough',
    'bbbbbbbbbbb': 'Nora Vale - Track (Live at Wembley)',
    'ccccccccccc': 'Nora Vale - Track (Official Audio)',
    'ddddddddddd': 'Nora Vale - Track (Official Video)',
}


def _saved(ctx: Any, store: MusicVideos, name: str, video_id: str) -> None:
    video = f'{name}-video.mp4'
    (ctx.download_dir / video).write_bytes(b'video')
    store.set(f'{name}.mp3', video, video_id)


def _youtube_titles(monkeypatch: Any, titles: dict[str, str]) -> list[str]:
    asked: list[str] = []

    def youtube_title(video_id: str) -> str:
        asked.append(video_id)
        return titles.get(video_id, '')

    monkeypatch.setattr(music_video, 'youtube_title', youtube_title)
    return asked


@pytest.fixture
def checked(tmp_path: Path, monkeypatch: Any):
    """Four songs with a saved video and one without, checked once."""

    ctx, store, runner = _library(
        tmp_path, 'a.mp3', 'b.mp3', 'c.mp3', 'd.mp3', 'e.mp3'
    )
    for name, video_id in zip('abcd', SAVED_TITLES):
        _saved(ctx, store, name, video_id)
    asked = _youtube_titles(monkeypatch, SAVED_TITLES)
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', pytest.fail)
    jobs = _run(runner, CATEGORY_VIDEO_CHECK)
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    return ctx, store, runner, jobs, asked


def test_the_check_reads_each_saved_videos_youtube_title(checked: Any) -> None:
    _ctx, store, runner, jobs, asked = checked

    # A song without a video is not checked; nothing is downloaded.
    assert sorted(jobs) == ['a.mp3', 'b.mp3', 'c.mp3', 'd.mp3']
    assert sorted(asked) == sorted(SAVED_TITLES)
    assert {name: job['detail'] for name, job in jobs.items()} == {
        'a.mp3': (
            'About the song, not its music video: '
            '"Nora Vale - Track Drum Playthrough"; listed to look at'
        ),
        'b.mp3': 'A live video: "Nora Vale - Track (Live at Wembley)"',
        'c.mp3': (
            'Only the audio with a picture: '
            '"Nora Vale - Track (Official Audio)"; listed to look at'
        ),
        'd.mp3': 'A music video: "Nora Vale - Track (Official Video)"',
    }
    assert {job['status'] for job in jobs.values()} == {JOB_DONE}
    assert {row['file']: row['kind'] for row in store.all()} == {
        'a.mp3': 'other',
        'b.mp3': 'live',
        'c.mp3': 'audio',
        'd.mp3': 'video',
    }
    assert runner.status()['music_videos_flagged'] == 2


def test_a_checked_video_is_not_asked_about_again(
    checked: Any, monkeypatch: Any
) -> None:
    _ctx, _store, runner, _jobs, _asked = checked
    asked = _youtube_titles(monkeypatch, SAVED_TITLES)

    assert _run(runner, CATEGORY_VIDEO_CHECK) == {}
    assert asked == []
    assert runner.scan_summary()['recently_checked'] == 4


def test_a_title_youtube_doesnt_give_is_asked_for_next_time(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3')
    _saved(ctx, store, 'a', 'aaaaaaaaaaa')
    _youtube_titles(monkeypatch, {})

    job = _run(runner, CATEGORY_VIDEO_CHECK)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == (
        "YouTube doesn't give this video's title (removed, private, or "
        'not to be embedded)'
    )
    asked = _youtube_titles(monkeypatch, SAVED_TITLES)
    _run(runner, CATEGORY_VIDEO_CHECK)
    assert asked == ['aaaaaaaaaaa']


def test_the_check_waits_between_two_titles(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3')
    _saved(ctx, store, 'a', 'aaaaaaaaaaa')
    _saved(ctx, store, 'b', 'bbbbbbbbbbb')
    _youtube_titles(monkeypatch, SAVED_TITLES)
    waited = _waits(runner, 1.5)

    _run(runner, CATEGORY_VIDEO_CHECK)

    assert waited == [1.5, 1.5]


def test_the_flagged_videos_are_listed(checked: Any) -> None:
    listed = library_tools.library_upgrade_flagged_music_videos()

    assert listed['total'] == 2
    assert [row['file'] for row in listed['flagged']] == ['a.mp3', 'c.mp3']
    first = listed['flagged'][0]
    assert first['video_id'] == 'aaaaaaaaaaa'
    assert first['video_title'] == 'Nora Vale - Track Drum Playthrough'
    assert first['kind'] == 'other'
    assert first['song_title'] == 'Track'
    assert first['song_artist'] == 'Artist'
    assert first['album'] == 'Album'


def test_a_flagged_video_can_be_removed(
    checked: Any, monkeypatch: Any
) -> None:
    ctx, store, runner, _jobs, _asked = checked
    runner.db.record_checks(
        [('a.mp3', ['music_video'])], app_version=runner.deps.version
    )

    answer = library_tools.library_upgrade_remove_music_videos({
        'files': ['a.mp3', 'd.mp3', 'gone.mp3']
    })

    # Only what is listed: d.mp3's music video stays.
    assert answer == {'removed': 1, 'flagged': 1}
    assert store.get('a.mp3') is None
    assert not (ctx.download_dir / 'a-video.mp4').exists()
    assert store.get('d.mp3') == 'd-video.mp4'
    # Its song is looked up again: "Look for another" starts a lookup
    # for it, which an earlier answer doesn't hold back.
    asked = _searching(monkeypatch, None)
    _run(runner, CATEGORY_VIDEO_LOOKUP, files=('a.mp3',))
    assert asked == ['Track']


def test_a_video_saved_in_a_removed_ones_place_is_checked_again(
    checked: Any, monkeypatch: Any
) -> None:
    ctx, store, runner, _jobs, _asked = checked
    library_tools.library_upgrade_remove_music_videos({'files': ['a.mp3']})
    _saved(ctx, store, 'a', 'ddddddddddd')
    asked = _youtube_titles(monkeypatch, SAVED_TITLES)

    jobs = _run(runner, CATEGORY_VIDEO_CHECK)

    # What the check said was about the removed video, not this one.
    assert asked == ['ddddddddddd']
    assert jobs['a.mp3']['detail'] == (
        'A music video: "Nora Vale - Track (Official Video)"'
    )


def test_a_flagged_video_can_be_kept(checked: Any) -> None:
    _ctx, store, _runner, _jobs, _asked = checked

    answer = library_tools.library_upgrade_keep_music_videos({
        'files': ['c.mp3']
    })

    assert answer == {'kept': 1, 'flagged': 1}
    assert store.get('c.mp3') == 'c-video.mp4'
    listed = library_tools.library_upgrade_flagged_music_videos()
    assert [row['file'] for row in listed['flagged']] == ['a.mp3']


@pytest.mark.parametrize(
    'route',
    [
        'library_upgrade_remove_music_videos',
        'library_upgrade_keep_music_videos',
    ],
)
def test_removing_or_keeping_needs_to_know_which(
    checked: Any, route: str
) -> None:
    with pytest.raises(HTTPException) as caught:
        getattr(library_tools, route)({})
    assert caught.value.status_code == 400


def test_the_flagged_list_is_for_admins() -> None:
    for method, path in (
        ('GET', '/api/library/upgrade/music-videos/flagged'),
        ('POST', '/api/library/upgrade/music-videos/remove'),
        ('POST', '/api/library/upgrade/music-videos/keep'),
    ):
        assert classify(method, path) == ADMIN


def test_a_checked_video_is_linked_from_its_job(checked: Any) -> None:
    jobs = {
        job['file']: job
        for job in library_tools.library_upgrade_jobs(status=None, limit=100)
    }

    assert jobs['a.mp3']['video_url'] == (
        'https://www.youtube.com/watch?v=aaaaaaaaaaa'
    )


# ── Files for media servers, for the videos saved before ─────────────

FILES_ON = {'music_video_media_files': True, 'min_free_space_gb': 0}


def _filed(tmp_path: Path, *saved: tuple[str, str]) -> Any:
    """Songs a.mp3 to c.mp3, *saved* ``(name, video_id)`` with a video,
    the files switch on, and what the run asked to be written."""

    ctx, store, runner = _library(tmp_path, 'a.mp3', 'b.mp3', 'c.mp3')
    for name, video_id in saved:
        _saved(ctx, store, name, video_id)
        store.review(f'{name}.mp3', 'video', 'Track (Official Video)')
    runner.deps.settings = lambda: dict(FILES_ON)
    written: list[str] = []

    def media_files(stored: str, *, ask: bool = False) -> str:
        # The run may ask YouTube what a video is, as a save does.
        assert ask is True
        written.append(stored)
        video = ctx.download_dir / store.get(stored)
        music_video_files.sidecars(video)[0].write_text('<musicvideo/>')
        if video.suffix != '.mp4':
            return music_video_files.NOT_TAGGED
        return music_video_files.TAGGED

    runner.deps.media_files = media_files
    return ctx, store, runner, written


def test_the_files_run_writes_each_saved_videos_files(tmp_path: Path) -> None:
    _ctx, _store, runner, written = _filed(
        tmp_path, ('a', 'aaaaaaaaaaa'), ('b', 'bbbbbbbbbbb')
    )

    jobs = _run(runner, CATEGORY_VIDEO_FILES)

    assert sorted(jobs) == ['a.mp3', 'b.mp3']
    assert {job['status'] for job in jobs.values()} == {JOB_DONE}
    assert jobs['a.mp3']['detail'] == 'Media server files written'
    assert sorted(written) == ['a.mp3', 'b.mp3']


def test_a_files_job_links_its_video(tmp_path: Path, monkeypatch: Any) -> None:
    _ctx, store, runner, _written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    _run(runner, CATEGORY_VIDEO_FILES)

    jobs = library_tools.library_upgrade_jobs(status=None, limit=100)

    assert [job['video_url'] for job in jobs] == [
        'https://www.youtube.com/watch?v=aaaaaaaaaaa'
    ]


def test_a_second_files_run_has_nothing_to_do(tmp_path: Path) -> None:
    _ctx, _store, runner, written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    _run(runner, CATEGORY_VIDEO_FILES)

    _scan(runner, CATEGORY_VIDEO_FILES)

    assert runner.status()['counts']['total'] == 0
    assert written == ['a.mp3']


def test_a_files_run_can_write_them_all_again(tmp_path: Path) -> None:
    _ctx, _store, runner, written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    _run(runner, CATEGORY_VIDEO_FILES)

    jobs = _run(runner, CATEGORY_VIDEO_FILES, recheck_days=0)

    assert jobs['a.mp3']['status'] == JOB_DONE
    assert written == ['a.mp3', 'a.mp3']


def test_the_files_run_waits_for_the_switch(tmp_path: Path) -> None:
    _ctx, _store, runner, written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    runner.deps.settings = lambda: {'min_free_space_gb': 0}

    jobs = _run(runner, CATEGORY_VIDEO_FILES)

    assert jobs['a.mp3']['status'] == JOB_SKIPPED
    assert jobs['a.mp3']['detail'] == (
        'Turn on Files for media servers first (Settings > Downloads & files)'
    )
    assert written == []
    # Not remembered as done: the next run, with the switch on, takes it.
    runner.deps.settings = lambda: dict(FILES_ON)
    assert _run(runner, CATEGORY_VIDEO_FILES)['a.mp3']['status'] == JOB_DONE


def test_the_files_run_says_when_it_renamed_a_video_for_plex(
    tmp_path: Path,
) -> None:
    ctx, store, runner, written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))

    def media_files(stored: str, *, ask: bool = False) -> str:
        (ctx.download_dir / 'a-video.mp4').replace(
            ctx.download_dir / 'a-live.mp4'
        )
        store.move(stored, 'a-live.mp4')
        return music_video_files.TAGGED

    runner.deps.media_files = media_files

    job = _run(runner, CATEGORY_VIDEO_FILES)['a.mp3']

    assert job['detail'] == (
        'Media server files written; renamed to "a-live.mp4" for Plex'
    )


def test_an_mkv_is_written_without_tags(tmp_path: Path) -> None:
    ctx, store, runner, written = _filed(tmp_path)
    (ctx.download_dir / 'a-video.mkv').write_bytes(b'video')
    store.set('a.mp3', 'a-video.mkv', 'aaaaaaaaaaa')
    store.review('a.mp3', 'video', 'Track (Official Video)')

    job = _run(runner, CATEGORY_VIDEO_FILES)['a.mp3']

    assert job['detail'] == 'Not an MP4: written without tags'


def test_a_failed_write_is_tried_again_next_time(tmp_path: Path) -> None:
    _ctx, _store, runner, _written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    runner.deps.media_files = lambda stored, ask=False: ''

    job = _run(runner, CATEGORY_VIDEO_FILES)['a.mp3']

    assert job['status'] == JOB_FAILED
    assert job['detail'] == 'Could not write the media server files'
    runner.deps.media_files = lambda stored, ask=False: (
        music_video_files.TAGGED
    )
    assert _run(runner, CATEGORY_VIDEO_FILES)['a.mp3']['status'] == JOB_DONE


def test_the_files_run_says_when_the_tags_could_not_be_written(
    tmp_path: Path,
) -> None:
    _ctx, _store, runner, _written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    runner.deps.media_files = lambda stored, ask=False: (
        music_video_files.TAG_FAILED
    )

    job = _run(runner, CATEGORY_VIDEO_FILES)['a.mp3']

    assert job['status'] == JOB_FAILED
    assert job['detail'] == (
        'The .nfo and poster are written, but not the MP4 tags (see the log)'
    )
    # Not remembered as done: the next run tries the tags again.
    runner.deps.media_files = lambda stored, ask=False: (
        music_video_files.TAGGED
    )
    assert _run(runner, CATEGORY_VIDEO_FILES)['a.mp3']['status'] == JOB_DONE


def test_a_files_run_takes_a_video_saved_since_the_last_one(
    tmp_path: Path,
) -> None:
    ctx, store, runner, written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    _run(runner, CATEGORY_VIDEO_FILES)
    # Another video in its place, saved while the switch was off.
    (ctx.download_dir / 'a-video.mp4').unlink()
    (ctx.download_dir / 'a-video.nfo').unlink()
    (ctx.download_dir / 'a-clip.mp4').write_bytes(b'video')
    store.set('a.mp3', 'a-clip.mp4', 'ccccccccccc')

    jobs = _run(runner, CATEGORY_VIDEO_FILES)

    assert jobs['a.mp3']['status'] == JOB_DONE
    assert written == ['a.mp3', 'a.mp3']


def test_the_files_run_waits_only_after_asking_youtube(
    tmp_path: Path,
) -> None:
    ctx, store, runner, _written = _filed(tmp_path, ('a', 'aaaaaaaaaaa'))
    # Saved before the check: what it is, YouTube's title has to say.
    _saved(ctx, store, 'b', 'bbbbbbbbbbb')
    waited = _waits(runner, 1.5)

    _run(runner, CATEGORY_VIDEO_FILES)

    assert waited == [1.5]
