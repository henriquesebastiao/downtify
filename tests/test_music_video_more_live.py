"""More live videos, on their own (``music_video_more_live``): a song by
one of the artists music videos are limited to, that has its video, is
looked up again now and then for the song filmed on stage, and each new
live video the rules accept is saved beside its videos - up to
:data:`MAX_LIVE_VIDEOS`, never one it has, never downloaded twice."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any, Optional

import pytest
from mutagen.id3 import ID3, TIT2

from downtify.downloads import music_video
from downtify.downloads.music_video import OFFICIAL_TYPE
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.sources import providers
from downtify.upgrade import live_videos
from downtify.upgrade import runner as runner_module
from downtify.upgrade.runner import (
    CATEGORY_VIDEO_LIVE,
    JOB_DONE,
    JOB_FAILED,
    JOB_SKIPPED,
    normalize_categories,
)
from downtify.web.routes import settings as settings_routes
from tests.test_music_video import _FakeYDL, _row
from tests.test_music_video_upgrade import _downloading, _library, _run

KANONENFEST = 'Kanonenfieber - Z-Vor! (Live at Kanonenfest 2026)'
SUMMER_BREEZE = 'Kanonenfieber - Z-Vor! (Live at Summer Breeze 2025)'

# ── Looked up on YouTube Music ───────────────────────────────────────

SONG = {'name': 'Z-Vor!', 'artist': 'Kanonenfieber', 'duration': 205}


def _live_row(title: str, vid: str, **values: Any) -> dict[str, Any]:
    return _row(title, vid=vid, artist='Kanonenfieber', **values)


@pytest.fixture
def youtube(monkeypatch: Any) -> dict[str, Any]:
    """YouTube Music offline: the hits the search gives (``rows``), the
    queries asked (``queries``), the videos read (``read``) and the
    ones that show one picture (``still``)."""

    seen: dict[str, Any] = {'rows': [], 'queries': [], 'read': []}
    seen['still'] = set()

    def search(query: str, limit: int = 20, *, strict: bool = False) -> Any:
        seen['queries'].append(query)
        return list(seen['rows'])

    def title(video_id: str) -> str:
        seen['read'].append(video_id)
        row = next(r for r in seen['rows'] if r['videoId'] == video_id)
        return str(row['title'])

    monkeypatch.setattr(providers, 'search_music_videos', search)
    monkeypatch.setattr(music_video, 'youtube_title', title)
    monkeypatch.setattr(
        music_video, 'is_still_image', lambda vid: vid in seen['still']
    )
    return seen


def test_the_search_asks_for_the_song_on_stage(youtube):
    music_video.find_live_videos(SONG, have=set(), want=3)

    assert youtube['queries'] == ['Kanonenfieber Z-Vor! live']


def test_only_live_videos_the_song_lacks_are_taken(youtube):
    youtube['rows'] = [
        _live_row(
            'Kanonenfieber - Z-Vor! (Official Video)',
            'M355O3YomHM',
            videoType=OFFICIAL_TYPE,
        ),
        _live_row(SUMMER_BREEZE, '4AEp9x48qsY'),
        _live_row(KANONENFEST, 'hvUGuPiatig'),
        _live_row('Kanonenfieber - Z-Vor! (Drum Playthrough)', 'drums000001'),
    ]

    found = music_video.find_live_videos(
        SONG, have={'M355O3YomHM', '4AEp9x48qsY'}, want=3
    )

    assert [row['videoId'] for row in found] == ['hvUGuPiatig']
    assert found[0]['kind'] == music_video.KIND_LIVE
    assert found[0]['youtube_title'] == KANONENFEST


def test_a_live_video_that_shows_one_picture_is_not_taken(youtube):
    youtube['rows'] = [_live_row(KANONENFEST, 'hvUGuPiatig')]
    youtube['still'].add('hvUGuPiatig')

    assert music_video.find_live_videos(SONG, have=set(), want=3) == []


def test_a_fans_recording_is_not_taken(youtube):
    youtube['rows'] = [
        _row(KANONENFEST, vid='hvUGuPiatig', artist='Some Fan 1987')
    ]

    assert music_video.find_live_videos(SONG, have=set(), want=3) == []


def test_another_length_is_not_taken(youtube):
    """A medley or a whole set, uploaded under the song's name."""

    youtube['rows'] = [_live_row(KANONENFEST, 'hvUGuPiatig', seconds=1800)]

    assert music_video.find_live_videos(SONG, have=set(), want=3) == []


def test_no_more_than_wanted_are_taken(youtube):
    youtube['rows'] = [
        _live_row(KANONENFEST, 'hvUGuPiatig'),
        _live_row(SUMMER_BREEZE, '4AEp9x48qsY'),
    ]

    found = music_video.find_live_videos(SONG, have=set(), want=1)

    assert [row['videoId'] for row in found] == ['hvUGuPiatig']


def test_only_a_few_hits_are_read(youtube):
    """Each one looked at is one more question to YouTube."""

    youtube['rows'] = [
        _live_row(f'Kanonenfieber - Z-Vor! (Live in Town {n})', f'town{n:07d}')
        for n in range(8)
    ]
    youtube['still'].update(row['videoId'] for row in youtube['rows'])

    assert music_video.find_live_videos(SONG, have=set(), want=3) == []
    assert len(youtube['read']) == music_video.LIVE_TRIES


def test_a_live_recording_is_not_looked_up_for_more(youtube):
    youtube['rows'] = [_live_row(KANONENFEST, 'hvUGuPiatig')]

    found = music_video.find_live_videos(
        {**SONG, 'name': 'Z-Vor! (Live)'}, have=set(), want=3
    )

    assert found == []
    assert youtube['queries'] == []


# ── Saved by Upgrade library ─────────────────────────────────────────

ON = {
    'music_video_more_live': True,
    'music_video_artists': ['Artist'],
    'min_free_space_gb': 0,
}
FOUND = {
    'videoId': 'kanonen0001',
    'title': 'Track (Live at Kanonenfest 2026)',
    'youtube_title': 'Artist - Track (Live at Kanonenfest 2026)',
    'kind': 'live',
}


def _song_with_video(tmp_path: Path, *names: str, **settings: Any) -> Any:
    """a.mp3 (plus *names*) with its official video saved, the switch
    on for the artist "Artist"."""

    ctx, store, runner = _library(tmp_path, 'a.mp3', *names)
    (ctx.download_dir / 'a-video.mp4').write_bytes(b'official video')
    store.set('a.mp3', 'a-video.mp4', 'official001')
    store.review('a.mp3', 'video', 'Track (Official Video)')
    runner.deps.settings = lambda: {**ON, **settings}
    return ctx, store, runner


def _finding(
    monkeypatch: Any, answer: Any = (), *, only: str = ''
) -> list[dict[str, Any]]:
    """Every lookup asked (the song, what it has, how many it wants);
    *answer* is what each finds, or raised when an exception. With
    *only*, the songs of other titles find nothing."""

    asked: list[dict[str, Any]] = []

    def find(
        song: dict[str, Any], *, have: set[str], want: int
    ) -> list[dict[str, Any]]:
        asked.append({'song': song.get('name'), 'have': have, 'want': want})
        if isinstance(answer, Exception):
            raise answer
        if only and song.get('name') != only:
            return []
        return [dict(row) for row in answer]

    monkeypatch.setattr(music_video, 'find_live_videos', find)
    return asked


def test_more_live_videos_are_a_run_of_their_own() -> None:
    assert normalize_categories(['music_video_live', 'artwork']) == (
        CATEGORY_VIDEO_LIVE,
    )
    assert normalize_categories(['music_video_live', 'music_video']) == (
        CATEGORY_VIDEO_LIVE,
    )


def test_a_new_live_video_is_saved_beside_the_songs_videos(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _song_with_video(tmp_path)
    asked = _finding(monkeypatch, [FOUND])
    _downloading(monkeypatch)

    job = _run(runner, CATEGORY_VIDEO_LIVE)['a.mp3']

    assert job['status'] == JOB_DONE
    assert job['detail'] == '1 live video saved: Kanonenfest 2026'
    assert asked == [
        {'song': 'Track', 'have': {'official001'}, 'want': 3},
    ]
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=kanonen0001']
    # The song still plays its official video first.
    assert store.get('a.mp3') == 'a-video.mp4'
    [extra] = store.extras('a.mp3')
    # Its only live one: Plex's plain -live name.
    assert (extra['kind'], extra['video'], extra['video_id']) == (
        'live',
        'a-live.mp4',
        'kanonen0001',
    )
    # Found by the rules, not picked by hand: a check may list it.
    assert extra['kept'] != '1'
    assert (ctx.download_dir / 'a-live.mp4').is_file()


def test_the_lookup_is_not_repeated_within_recheck_days(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _song_with_video(tmp_path)
    asked = _finding(monkeypatch)

    job = _run(runner, CATEGORY_VIDEO_LIVE)['a.mp3']

    assert job['status'] == JOB_SKIPPED
    assert job['detail'] == 'No other live video found'
    assert _run(runner, CATEGORY_VIDEO_LIVE) == {}
    assert len(asked) == 1


def test_a_failed_search_is_asked_again(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _song_with_video(tmp_path)
    asked = _finding(monkeypatch, RuntimeError('YouTube Music is down'))

    job = _run(runner, CATEGORY_VIDEO_LIVE)['a.mp3']

    assert job['status'] == JOB_FAILED
    _run(runner, CATEGORY_VIDEO_LIVE)
    assert len(asked) == 2


def test_without_the_switch_nothing_is_looked_up(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _song_with_video(
        tmp_path, music_video_more_live=False
    )
    asked = _finding(monkeypatch, [FOUND])

    assert _run(runner, CATEGORY_VIDEO_LIVE) == {}
    assert asked == []


@pytest.mark.parametrize('artists', [[], ['Someone Else']])
def test_only_the_listed_artists_are_looked_up(
    tmp_path: Path, monkeypatch: Any, artists: list[str]
) -> None:
    _ctx, _store, runner = _song_with_video(
        tmp_path, music_video_artists=artists
    )
    asked = _finding(monkeypatch, [FOUND])

    assert _run(runner, CATEGORY_VIDEO_LIVE) == {}
    assert asked == []


def test_a_song_without_a_video_is_left_to_the_lookup(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _song_with_video(tmp_path)
    store.forget('a.mp3')
    asked = _finding(monkeypatch, [FOUND])

    assert _run(runner, CATEGORY_VIDEO_LIVE) == {}
    assert asked == []


def test_a_live_recording_is_not_looked_up(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, _store, runner = _song_with_video(tmp_path)
    tags = ID3(ctx.download_dir / 'a.mp3')
    tags.add(TIT2(encoding=3, text='Track (Live)'))
    tags.save()
    asked = _finding(monkeypatch, [FOUND])

    assert _run(runner, CATEGORY_VIDEO_LIVE) == {}
    assert asked == []


def test_a_song_with_enough_live_videos_is_not_looked_up(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _song_with_video(tmp_path)
    for n in range(music_video.MAX_LIVE_VIDEOS):
        store.add_extra(
            'a.mp3', f'a - {n}-live.mp4', video_id=f'live{n:07d}', kind='live'
        )
    asked = _finding(monkeypatch, [FOUND])

    assert _run(runner, CATEGORY_VIDEO_LIVE) == {}
    assert asked == []


def test_the_live_video_a_song_plays_counts_too(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _song_with_video(tmp_path)
    store.review('a.mp3', 'live', 'Track (Live at Harbor Hall)')
    store.add_extra(
        'a.mp3', 'a - 1-live.mp4', video_id='live0000001', kind='live'
    )
    asked = _finding(monkeypatch)

    _run(runner, CATEGORY_VIDEO_LIVE)

    assert asked[0]['want'] == music_video.MAX_LIVE_VIDEOS - 2
    assert asked[0]['have'] == {'official001', 'live0000001'}


def test_a_video_another_song_has_is_linked_not_downloaded(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _song_with_video(tmp_path, 'b.mp3')
    tags = ID3(ctx.download_dir / 'b.mp3')
    tags.add(TIT2(encoding=3, text='Other'))
    tags.save()
    (ctx.download_dir / 'b-video.mp4').write_bytes(b'kanonenfest')
    store.set('b.mp3', 'b-video.mp4', 'kanonen0001')
    _finding(monkeypatch, [FOUND], only='Track')
    _downloading(monkeypatch)

    _run(runner, CATEGORY_VIDEO_LIVE)

    assert _FakeYDL.urls == []
    saved = ctx.download_dir / 'a-live.mp4'
    assert saved.read_bytes() == b'kanonenfest'
    assert (
        os.stat(saved).st_ino
        == os.stat(ctx.download_dir / 'b-video.mp4').st_ino
    )


def test_a_disk_at_its_limit_pauses_the_run(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _song_with_video(tmp_path, min_free_space_gb=10**9)
    _finding(monkeypatch, [FOUND])
    _downloading(monkeypatch)

    _run(runner, CATEGORY_VIDEO_LIVE)

    assert _FakeYDL.urls == []
    assert store.extras('a.mp3') == []
    assert runner.status()['state'] == 'paused'


def test_youtubes_bot_check_pauses_the_run(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _song_with_video(tmp_path)
    _finding(monkeypatch, [FOUND])
    _downloading(
        monkeypatch,
        RuntimeError("Sign in to confirm you're not a bot"),
    )

    _run(runner, CATEGORY_VIDEO_LIVE)

    assert store.extras('a.mp3') == []
    assert runner.status()['state'] == 'paused'


def test_a_scan_takes_a_batch_at_a_time(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The rest are asked about the next night: few questions at once."""

    ctx, store, runner = _song_with_video(tmp_path, 'b.mp3')
    (ctx.download_dir / 'b-video.mp4').write_bytes(b'video')
    store.set('b.mp3', 'b-video.mp4', 'official002')
    monkeypatch.setattr(runner_module, 'LIVE_BATCH', 1)
    asked = _finding(monkeypatch)

    assert list(_run(runner, CATEGORY_VIDEO_LIVE)) == ['a.mp3']
    assert list(_run(runner, CATEGORY_VIDEO_LIVE)) == ['b.mp3']
    assert len(asked) == 2


# ── Every night ──────────────────────────────────────────────────────


@pytest.fixture
def queued(monkeypatch: Any) -> list[tuple[str, Optional[dict[str, Any]]]]:
    from downtify.maintenance import gate  # noqa: PLC0415

    calls: list[tuple[str, Optional[dict[str, Any]]]] = []

    def queue(kind: str, options: Optional[dict[str, Any]] = None) -> None:
        calls.append((kind, options))

    monkeypatch.setattr(gate, 'queue_scheduled_or_start', queue)
    monkeypatch.setattr(app_state.state, 'settings', dict(ON))
    return calls


def test_the_night_looks_for_more_live_videos(queued):
    assert live_videos.start_nightly() is True

    [(kind, options)] = queued
    assert kind == 'upgrade_scan'
    assert options['categories'] == ['music_video_live']
    assert options['options']['categories'] == ['music_video_live']
    assert options['options']['start_after_scan'] is True


@pytest.mark.parametrize(
    'settings',
    [{'music_video_more_live': False}, {'music_video_artists': []}],
)
def test_the_night_leaves_it_while_off_or_no_artist_is_listed(
    queued, monkeypatch, settings
):
    monkeypatch.setattr(app_state.state, 'settings', {**ON, **settings})

    assert live_videos.start_nightly() is False
    assert queued == []


def test_the_nightly_loop_starts_once_a_day(queued):
    from datetime import datetime, timedelta  # noqa: PLC0415

    clock = [datetime(2026, 12, 18, 1, 0)]
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        if len(slept) > 2:
            raise asyncio.CancelledError
        clock[0] += timedelta(seconds=seconds)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(
            live_videos.live_videos_nightly_loop(
                now=lambda: clock[0], sleep=sleep
            )
        )

    assert slept[0] == 3 * 3600
    assert len(queued) == 2


# ── The switch ───────────────────────────────────────────────────────


class _Payload:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def json(self) -> dict[str, Any]:
        return self._payload


def test_the_switch_is_off_until_turned_on():
    assert app_settings.DEFAULT_SETTINGS['music_video_more_live'] is False


@pytest.mark.parametrize(
    ('raw', 'expected'), [(True, True), ('yes', False), (1, False)]
)
def test_only_a_real_yes_turns_more_live_videos_on(monkeypatch, raw, expected):
    monkeypatch.setattr(
        app_state.state, 'settings', dict(app_settings.DEFAULT_SETTINGS)
    )
    monkeypatch.setattr(app_state.state, 'settings_path', None)

    result = asyncio.run(
        settings_routes.update_settings_endpoint(
            _Payload({'music_video_more_live': raw})
        )
    )

    assert result['music_video_more_live'] is expected


def test_the_run_status_says_whether_the_switch_is_on(tmp_path: Path):
    _ctx, _store, runner = _song_with_video(tmp_path)

    assert runner.status()['music_video_more_live'] is True
