"""More music videos for a song: the official one next to a live one
(``music_video_add_official``), or any added by hand (several live ones
from different concerts). The song's preferred video stays the
``music_videos`` row; the others are kept beside it."""

from __future__ import annotations

import asyncio
import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException, Request
from mutagen.id3 import ID3, TIT2

from downtify.core.db.migrations import versions as migration_versions
from downtify.downloads import music_video
from downtify.downloads.music_video import MusicVideos
from downtify.library.catalog import LibraryContext
from downtify.library.delete import remove_music_video
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.upgrade.runner import (
    CATEGORY_VIDEO,
    CATEGORY_VIDEO_LOOKUP,
    JOB_DONE,
    JOB_FAILED,
)
from downtify.web.routes import downloads as downloads_routes
from downtify.web.routes import library_tools
from downtify.web.routes import settings as settings_routes
from tests.test_music_video import _FakeYDL
from tests.test_music_video_upgrade import (
    FIND,
    ROW,
    _downloading,
    _library,
    _run,
)


def _live(store: MusicVideos, file: str = 'a.mp3') -> None:
    store.set(file, 'a-video.mp4', 'live0000001')
    store.review(file, 'live', 'Track (Live at Harbor Hall)')
    store.set_crop(file, 'full')


# ── The store ────────────────────────────────────────────────────────


def test_a_live_video_moves_aside_for_the_official_one(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    _live(store)

    store.demote('a.mp3', 'a-live.mp4')

    assert store.get('a.mp3') is None
    [extra] = store.extras('a.mp3')
    assert {k: extra[k] for k in ('file', 'kind', 'video', 'video_id')} == {
        'file': 'a.mp3',
        'kind': 'live',
        'video': 'a-live.mp4',
        'video_id': 'live0000001',
    }
    assert extra['crop'] == 'full'
    assert extra['added_at']


def test_a_song_keeps_several_videos_of_one_kind(tmp_path: Path):
    """Two concerts: both live videos stay, the older one first."""

    store = MusicVideos(tmp_path / 'lib.db')
    _live(store)
    store.demote('a.mp3', 'a-live.mp4')
    store.set('a.mp3', 'a-video.mp4', 'live0000002')
    store.review('a.mp3', 'live', 'Track (Live in Ghent)')

    store.demote('a.mp3', 'a - Ghent-live.mp4')

    assert [e['video_id'] for e in store.extras('a.mp3')] == [
        'live0000001',
        'live0000002',
    ]
    assert store.extras('a.mp3')[1]['video_title'] == 'Track (Live in Ghent)'


def test_a_video_is_added_beside_the_one_the_song_plays(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-video.mp4', 'official001')

    store.add_extra(
        'a.mp3',
        'a - Kanonenfest 2026-live.mp4',
        video_id='kanonen0001',
        kind='live',
        video_title='Track (Live at Kanonenfest 2026)',
    )

    assert store.get('a.mp3') == 'a-video.mp4'
    [extra] = store.extras('a.mp3')
    assert extra['video'] == 'a - Kanonenfest 2026-live.mp4'
    assert extra['kind'] == 'live'
    # Added by hand: kept as it is, also once it takes over.
    assert extra['kept'] == '1'
    store.forget('a.mp3')
    store.promote('a.mp3')
    assert store.saved('a.mp3')['kind'] == 'live'
    assert store.flagged() == []
    with sqlite3.connect(tmp_path / 'lib.db') as conn:
        assert conn.execute(
            'SELECT kept, video_title FROM music_videos'
        ).fetchone() == (1, 'Track (Live at Kanonenfest 2026)')


def test_one_of_a_songs_other_videos_can_go(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-video.mp4', 'official001')
    store.add_extra('a.mp3', 'a-live.mp4', video_id='live0000001', kind='live')
    store.add_extra(
        'a.mp3', 'a - Ghent-live.mp4', video_id='live0000002', kind='live'
    )

    assert store.forget_extra('a.mp3', 'a-live.mp4') is True

    assert [e['video'] for e in store.extras('a.mp3')] == [
        'a - Ghent-live.mp4'
    ]
    assert store.forget_extra('a.mp3', 'a-live.mp4') is False


def test_an_extras_table_from_before_keeps_its_rows(tmp_path: Path):
    """Started with one video of each kind (file, kind): the table is
    rebuilt for several, its rows kept."""

    path = tmp_path / 'lib.db'
    with sqlite3.connect(path) as conn:
        conn.execute(
            """CREATE TABLE music_video_extras (
                   file TEXT NOT NULL, kind TEXT NOT NULL,
                   video TEXT NOT NULL, video_id TEXT NOT NULL DEFAULT '',
                   added_at TEXT NOT NULL, crop TEXT NOT NULL DEFAULT '',
                   PRIMARY KEY (file, kind))"""
        )
        conn.execute(
            'INSERT INTO music_video_extras VALUES '
            "('a.mp3', 'live', 'a-live.mp4', 'live0000001', '2026', 'full')"
        )

    store = MusicVideos(path)
    store.add_extra(
        'a.mp3', 'a - Ghent-live.mp4', video_id='live0000002', kind='live'
    )

    assert [e['video'] for e in store.extras('a.mp3')] == [
        'a-live.mp4',
        'a - Ghent-live.mp4',
    ]
    assert store.extras('a.mp3')[0]['crop'] == 'full'
    # Opened again: nothing rebuilt twice, nothing lost.
    assert len(MusicVideos(path).extras('a.mp3')) == 2
    with sqlite3.connect(path) as conn:
        indexes = {
            row[1]
            for row in conn.execute("PRAGMA index_list('music_video_extras')")
        }
    assert 'music_video_extras_video_id' in indexes


def test_a_video_whose_kind_is_unknown_stays(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-video.mp4', 'abcdefghijk')

    assert store.demote('a.mp3', 'a-live.mp4') is False

    assert store.get('a.mp3') == 'a-video.mp4'
    assert store.extras('a.mp3') == []


def test_every_extra_is_listed(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    _live(store, 'a.mp3')
    _live(store, 'b.mp3')
    store.demote('a.mp3', 'a-live.mp4')
    store.demote('b.mp3', 'b-live.mp4')

    assert sorted(e['file'] for e in store.all_extras()) == ['a.mp3', 'b.mp3']
    assert store.count_extras() == 2


def test_an_extra_is_found_by_its_youtube_id(tmp_path: Path):
    """Another song wanting the same live video links to it."""

    store = MusicVideos(tmp_path / 'lib.db')
    _live(store)
    store.demote('a.mp3', 'a-live.mp4')

    assert [row['video'] for row in store.saved_as('live0000001')] == [
        'a-live.mp4'
    ]


def test_the_extra_takes_over_when_the_preferred_one_goes(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    _live(store)
    store.demote('a.mp3', 'a-live.mp4')
    store.set('a.mp3', 'a-video.mp4', 'official001')
    store.forget('a.mp3')

    assert store.promote('a.mp3') == 'a-live.mp4'

    assert store.saved('a.mp3')['kind'] == 'live'
    assert store.video_id('a.mp3') == 'live0000001'
    assert store.crop('a.mp3') == 'full'
    assert store.extras('a.mp3') == []


def test_nothing_takes_over_without_an_extra(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')

    assert store.promote('a.mp3') is None


def test_forgetting_the_extras_names_their_files(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    _live(store)
    store.demote('a.mp3', 'a-live.mp4')

    assert store.forget_extras('a.mp3') == ['a-live.mp4']

    assert store.extras('a.mp3') == []


def test_an_extra_can_be_renamed(tmp_path: Path):
    store = MusicVideos(tmp_path / 'lib.db')
    _live(store)
    store.demote('a.mp3', 'a-video (live).mp4')

    store.move_extra('a.mp3', 'a-video (live).mp4', 'a-live.mp4')

    assert store.extras('a.mp3')[0]['video'] == 'a-live.mp4'


def test_postgres_gets_the_extras_table():
    folder = Path(migration_versions.__file__).parent
    ddl = re.sub(
        r'\s+',
        ' ',
        '\n'.join(p.read_text() for p in sorted(folder.glob('0*.py'))),
    )
    created = re.search(
        r'CREATE TABLE IF NOT EXISTS music_video_extras \((.*?)\) ?"""', ddl
    )
    assert created is not None
    for column in (
        'file',
        'kind',
        'video',
        'video_id',
        'added_at',
        'crop',
        'video_title',
        'kept',
    ):
        assert re.search(rf'\b{column} ', created.group(1)), column
    assert 'PRIMARY KEY (file, video)' in created.group(1)


# ── The switch ───────────────────────────────────────────────────────


class _Payload:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def json(self) -> dict[str, Any]:
        return self._payload


def test_the_official_video_is_not_added_by_default():
    assert app_settings.DEFAULT_SETTINGS['music_video_add_official'] is False


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [(True, True), (False, False), ('true', False), (1, False)],
)
def test_only_a_real_yes_adds_the_official_video(monkeypatch, raw, expected):
    monkeypatch.setattr(
        app_state.state, 'settings', dict(app_settings.DEFAULT_SETTINGS)
    )
    monkeypatch.setattr(app_state.state, 'settings_path', None)

    result = asyncio.run(
        settings_routes.update_settings_endpoint(
            _Payload({'music_video_add_official': raw})
        )
    )

    assert result['music_video_add_official'] is expected


# ── Looked up and saved by Upgrade library ───────────────────────────

ADD_ON = {'music_video_add_official': True, 'min_free_space_gb': 0}
OFFICIAL = {**ROW, 'videoId': 'official001', 'kind': 'video'}


def _live_song(tmp_path: Path, *, title: str = 'Track') -> Any:
    """a.mp3 with its live video saved as a-video.mp4 (a check said
    so), the switch on."""

    ctx, store, runner = _library(tmp_path, 'a.mp3')
    if title != 'Track':
        tags = ID3(ctx.download_dir / 'a.mp3')
        tags.add(TIT2(encoding=3, text=title))
        tags.save()
    (ctx.download_dir / 'a-video.mp4').write_bytes(b'live video')
    store.set('a.mp3', 'a-video.mp4', 'live0000001')
    store.review('a.mp3', 'live', 'Track (Live at Harbor Hall)')
    runner.deps.settings = lambda: dict(ADD_ON)
    return ctx, store, runner


def _asking(monkeypatch: Any, answer: Any) -> list[dict[str, Any]]:
    asked: list[dict[str, Any]] = []

    def find_video(song: dict[str, Any], **kw: Any) -> Any:
        asked.append({'song': song.get('name'), **kw})
        return answer

    monkeypatch.setattr(music_video, 'find_video', find_video)
    return asked


def test_a_lookup_looks_for_the_official_video_beside_a_live_one(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, _runner = _live_song(tmp_path)
    asked = _asking(monkeypatch, OFFICIAL)

    job = _run(_runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']

    assert job['status'] == JOB_DONE
    assert [a['kinds'] for a in asked] == [(music_video.KIND_VIDEO,)]
    assert store.find('a.mp3')['video_id'] == 'official001'
    # Nothing downloaded yet: the live video is still the song's.
    assert store.get('a.mp3') == 'a-video.mp4'


def test_the_lookup_that_found_the_live_video_does_not_hold_it_back(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The song was looked up when it got its live video: that answer
    is about a video for a song without one, not about its official
    one, which is asked about at once and then not again for a while."""

    _ctx, store, runner = _live_song(tmp_path)
    runner.db.record_checks(
        [('a.mp3', ['music_video'])], app_version=runner.deps.version
    )
    asked = _asking(monkeypatch, None)

    job = _run(runner, CATEGORY_VIDEO_LOOKUP)['a.mp3']

    assert job['status'] != JOB_FAILED
    assert len(asked) == 1
    assert store.find('a.mp3') is None
    # No official video: not asked again inside recheck_days.
    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert len(asked) == 1


def test_an_official_video_taken_off_the_list_is_not_looked_up_again(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _live_song(tmp_path)
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    asked = _asking(monkeypatch, OFFICIAL)
    _run(runner, CATEGORY_VIDEO_LOOKUP)

    library_tools.library_upgrade_discard_music_videos({'files': ['a.mp3']})

    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert len(asked) == 1


def test_without_the_switch_a_live_video_is_left_alone(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _live_song(tmp_path)
    runner.deps.settings = lambda: {'min_free_space_gb': 0}
    asked = _asking(monkeypatch, OFFICIAL)

    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert asked == []


def test_a_live_recording_keeps_its_live_video_alone(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, _store, runner = _live_song(tmp_path, title='Track (Live)')
    asked = _asking(monkeypatch, OFFICIAL)

    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert asked == []


def test_a_video_no_check_has_read_is_left_alone(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _live_song(tmp_path)
    store.review('a.mp3', '', '')
    asked = _asking(monkeypatch, OFFICIAL)

    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert asked == []


def test_a_song_with_its_official_video_beside_is_not_asked_again(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _live_song(tmp_path)
    store.demote('a.mp3', 'a-live.mp4')
    store.set('a.mp3', 'a-video.mp4', 'official001')
    store.review('a.mp3', 'video', 'Track (Official Video)')
    asked = _asking(monkeypatch, OFFICIAL)

    assert _run(runner, CATEGORY_VIDEO_LOOKUP) == {}
    assert asked == []


def test_the_official_video_is_saved_next_to_the_live_one(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _live_song(tmp_path)
    store.remember_find('a.mp3', {**FIND, 'video_id': 'official001'})
    _downloading(monkeypatch)

    job = _run(runner, CATEGORY_VIDEO)['a.mp3']

    assert job['status'] == JOB_DONE
    assert job['detail'] == 'Music video saved next to the live one (0 MB)'
    assert _FakeYDL.urls == ['https://www.youtube.com/watch?v=official001']
    assert store.get('a.mp3') == 'a-video.mp4'
    assert store.video_id('a.mp3') == 'official001'
    assert (ctx.download_dir / 'a-video.mp4').read_bytes() == b'video'
    assert (ctx.download_dir / 'a-live.mp4').read_bytes() == b'live video'
    [extra] = store.extras('a.mp3')
    assert (extra['kind'], extra['video'], extra['video_id']) == (
        'live',
        'a-live.mp4',
        'live0000001',
    )


def test_a_failed_download_leaves_the_live_video_as_it_was(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _live_song(tmp_path)
    store.remember_find('a.mp3', {**FIND, 'video_id': 'official001'})
    _downloading(monkeypatch, OSError('connection reset'))

    _run(runner, CATEGORY_VIDEO)

    assert store.get('a.mp3') == 'a-video.mp4'
    assert store.extras('a.mp3') == []
    assert sorted(p.name for p in ctx.download_dir.iterdir()) == [
        'a-video.mp4',
        'a.mp3',
    ]


def test_a_name_of_ones_own_gets_live_added(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, store, runner = _live_song(tmp_path)
    settings = {**ADD_ON, 'music_video_name': '{filename} (clip)'}
    runner.deps.settings = lambda: dict(settings)
    (ctx.download_dir / 'a-video.mp4').rename(
        ctx.download_dir / 'a (clip).mp4'
    )
    store.move('a.mp3', 'a (clip).mp4')
    store.remember_find('a.mp3', {**FIND, 'video_id': 'official001'})
    _downloading(monkeypatch)

    _run(runner, CATEGORY_VIDEO)

    assert store.get('a.mp3') == 'a (clip).mp4'
    assert store.extras('a.mp3')[0]['video'] == 'a (clip)-live.mp4'


# ── Played, listed, counted, deleted ─────────────────────────────────


@pytest.fixture
def both(tmp_path: Path, monkeypatch: Any) -> Any:
    """a.mp3 with its official video (a-video.mp4) and its live one
    beside it (a-live.mp4)."""

    music = tmp_path / 'music'
    music.mkdir()
    (music / 'a.mp3').write_bytes(b'audio')
    (music / 'a-live.mp4').write_bytes(b'live video')
    (music / 'a-video.mp4').write_bytes(b'video')
    store = MusicVideos(tmp_path / 'lib.db')
    store.set('a.mp3', 'a-live.mp4', 'live0000001')
    store.review('a.mp3', 'live', 'Track (Live at Harbor Hall)')
    store.set_crop('a.mp3', 'full')
    store.demote('a.mp3', 'a-live.mp4')
    store.set('a.mp3', 'a-video.mp4', 'official001')
    store.review('a.mp3', 'video', 'Track (Official Video)')
    store.set_crop('a.mp3', 'full')
    ctx = LibraryContext(download_dir=music, slskd_dir=None)
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    return music, store, ctx


def _request() -> Request:
    return Request({'type': 'http', 'headers': []})


def test_the_player_plays_the_official_video_and_hears_of_the_live_one(
    both: Any,
) -> None:
    found = downloads_routes.get_music_video(_request(), file='a.mp3')

    assert found['url'] == '/api/music-video/file?file=a.mp3'
    assert found['kind'] == 'video'
    assert found['others'] == [
        {
            'video': 'a-live.mp4',
            'kind': 'live',
            'label': 'Harbor Hall',
            'video_title': 'Track (Live at Harbor Hall)',
            'url': '/api/music-video/file?file=a.mp3&video=a-live.mp4',
            'crop': None,
            'video_id': 'live0000001',
        }
    ]


def test_the_live_video_streams_by_its_kind(both: Any) -> None:
    official = downloads_routes.stream_music_video(file='a.mp3')
    live = downloads_routes.stream_music_video(file='a.mp3', kind='live')

    assert str(official.path).endswith('a-video.mp4')
    assert str(live.path).endswith('a-live.mp4')
    with pytest.raises(HTTPException):
        downloads_routes.stream_music_video(file='a.mp3', kind='lyric')


def test_the_live_videos_poster_is_its_own(
    both: Any, monkeypatch: Any, tmp_path: Path
) -> None:
    taken: list[str] = []
    picture = tmp_path / 'poster.jpg'
    picture.write_bytes(b'\xff\xd8\xff\xd9')

    posters = SimpleNamespace(
        poster=lambda video, crop: taken.append(video.name) or picture
    )
    monkeypatch.setattr(app_state.state, 'video_posters', posters)

    asyncio.run(
        downloads_routes.music_video_poster(file='a.mp3', v='', kind='live')
    )

    assert taken == ['a-live.mp4']


def test_the_videos_tab_shows_one_tile_with_the_other_video(
    both: Any, monkeypatch: Any
) -> None:
    monkeypatch.setattr(app_state.state, 'video_posters', None)
    monkeypatch.setattr(
        downloads_routes.access,
        'entries_for_request',
        lambda request: [{'file': 'a.mp3'}],
    )

    [video] = downloads_routes._saved_videos(_request())

    assert video['video'] == 'a-video.mp4'
    assert [(o['kind'], o['url']) for o in video['others']] == [
        ('live', '/api/music-video/file?file=a.mp3&video=a-live.mp4')
    ]


def test_the_totals_count_the_live_video_too(both: Any) -> None:
    music, store, _ctx = both

    assert music_video.disk_usage(store, lambda video: music / video) == {
        'files': 2,
        'songs': 1,
        'bytes': len(b'video') + len(b'live video'),
    }


def test_removing_the_official_video_gives_the_song_its_live_one(
    both: Any,
) -> None:
    music, store, ctx = both

    assert remove_music_video(store, 'a.mp3', ctx) is True

    assert not (music / 'a-video.mp4').exists()
    assert store.get('a.mp3') == 'a-live.mp4'
    assert (music / 'a-live.mp4').is_file()


def test_deleting_the_song_takes_both_videos(both: Any) -> None:
    music, store, ctx = both

    assert remove_music_video(store, 'a.mp3', ctx, every=True) is True

    assert not (music / 'a-video.mp4').exists()
    assert not (music / 'a-live.mp4').exists()
    assert store.get('a.mp3') is None
    assert store.extras('a.mp3') == []


def test_the_finds_list_says_a_song_has_a_live_video(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _ctx, store, runner = _live_song(tmp_path)
    store.remember_find('a.mp3', {**FIND, 'video_id': 'official001'})
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(app_state.state, 'music_videos', store)

    [found] = library_tools.library_upgrade_music_videos()['found']

    assert found['beside'] == 'live'
