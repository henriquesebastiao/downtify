"""Several music videos of one kind for a song: two concerts' live
videos beside the official one, added or swapped by hand ("Choose music
video…": add as another video, or in place of one of the song's)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi import HTTPException, Request

from downtify.downloads import music_video, music_video_files
from downtify.downloads.music_video import MusicVideos
from downtify.library.catalog import LibraryContext
from downtify.library.delete import remove_music_video
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.web.routes import downloads as downloads_routes
from tests.test_music_video import _downloader, _FakeYDL, _in_library

SUMMER = 'Kanonenfieber - Z-Vor! (Live at Summer Breeze 2025)'
KANONEN = 'Kanonenfieber - Z-Vor! (Live at Kanonenfest 2026)'
SONG = {
    'name': 'Z-Vor!',
    'artist': 'Kanonenfieber',
    'album': 'Die Urkatastrophe',
}


# ── Names ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('title', 'label'),
    [
        (SUMMER, 'Summer Breeze 2025'),
        (KANONEN, 'Kanonenfest 2026'),
        ('Track [Live in Ghent] 4K', 'Ghent'),
        ('Track - Live from Wacken Open Air 2024', 'Wacken Open Air 2024'),
        ('Track (live @ Rock Hard Festival)', 'Rock Hard Festival'),
        ('Track (Live at AC/DC Hall)', 'ACDC Hall'),
        ('Track (Official Video)', ''),
        ('', ''),
    ],
)
def test_a_videos_concert_tells_it_apart(title, label):
    assert music_video_files.describe(title) == label


@pytest.mark.parametrize(
    ('name', 'kind', 'label', 'expected'),
    [
        (
            '03 - Z-Vor!-video',
            'live',
            'Kanonenfest 2026',
            '03 - Z-Vor! - Kanonenfest 2026-live',
        ),
        ('03 - Z-Vor!-video', 'video', 'abc', '03 - Z-Vor! - abc-video'),
        ('03 - Z-Vor!-video', 'lyric', 'abc', '03 - Z-Vor! - abc-lyrics'),
        ('Z-Vor! clip', 'video', 'abc', 'Z-Vor! clip - abc'),
        ('Z-Vor! clip', 'live', 'abc', 'Z-Vor! clip - abc-live'),
    ],
)
def test_another_video_of_a_kind_names_itself_before_the_suffix(
    name, kind, label, expected
):
    """Plex: the track's file name first, the kind's suffix last."""

    assert music_video_files.other_name(name, kind, label) == expected


# ── Saving by hand ───────────────────────────────────────────────────


def _song(tmp_path: Path, *, video: bool = True, live: bool = True) -> Any:
    """03 - Z-Vor!.mp3 with its official video playing and the Summer
    Breeze live video beside it."""

    folder = tmp_path / 'Album'
    folder.mkdir()
    (folder / '03 - Z-Vor!.mp3').write_bytes(b'audio')
    store = MusicVideos(tmp_path / 'lib.db')
    if video:
        (folder / '03 - Z-Vor!-video.mp4').write_bytes(b'official')
        store.set(
            'Album/03 - Z-Vor!.mp3',
            'Album/03 - Z-Vor!-video.mp4',
            'M355O3YomHM',
        )
        store.review(
            'Album/03 - Z-Vor!.mp3', 'video', 'Z-Vor! (OFFICIAL VIDEO)'
        )
    if live:
        (folder / '03 - Z-Vor!-live.mp4').write_bytes(b'summer')
        store.add_extra(
            'Album/03 - Z-Vor!.mp3',
            'Album/03 - Z-Vor!-live.mp4',
            video_id='4AEp9x48qsY',
            kind='live',
            video_title=SUMMER,
            kept=False,
        )
    return folder, store


def _choose(
    tmp_path: Path,
    store: MusicVideos,
    monkeypatch: Any,
    *,
    ydl: Any = _FakeYDL,
    **chosen: str,
) -> Any:
    """The hand pick of *chosen* (``video_id``, ``target``, ``kind``,
    ``title``; Kanonenfest 2026 added by default)."""

    pick = {
        'video_id': 'hvUGuPiatig',
        'target': 'add',
        'kind': 'live',
        'title': KANONEN,
        **chosen,
    }
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', ydl)
    monkeypatch.setattr(music_video, 'detect_crop', lambda path: None)
    return music_video.fetch_chosen(
        video_id=pick['video_id'],
        song=SONG,
        stored='Album/03 - Z-Vor!.mp3',
        full=tmp_path / 'Album' / '03 - Z-Vor!.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
        target=pick['target'],
        kind=pick['kind'],
        video_title=pick['title'],
    )


def test_a_video_chosen_to_add_is_saved_beside_the_others(
    tmp_path, monkeypatch
):
    folder, store = _song(tmp_path)

    video = _choose(tmp_path, store, monkeypatch)

    assert video == 'Album/03 - Z-Vor! - Kanonenfest 2026-live.mp4'
    assert (folder / '03 - Z-Vor! - Kanonenfest 2026-live.mp4').is_file()
    assert store.get('Album/03 - Z-Vor!.mp3') == 'Album/03 - Z-Vor!-video.mp4'
    extras = store.extras('Album/03 - Z-Vor!.mp3')
    assert [e['video_id'] for e in extras] == ['4AEp9x48qsY', 'hvUGuPiatig']
    assert extras[1]['kept'] == '1'
    assert extras[1]['video_title'] == KANONEN
    assert (folder / '03 - Z-Vor!-live.mp4').read_bytes() == b'summer'
    assert (folder / '03 - Z-Vor!-video.mp4').read_bytes() == b'official'


def test_a_video_chosen_in_place_of_another_replaces_only_that_one(
    tmp_path, monkeypatch
):
    folder, store = _song(tmp_path)

    video = _choose(
        tmp_path,
        store,
        monkeypatch,
        target='Album/03 - Z-Vor!-live.mp4',
    )

    assert video == 'Album/03 - Z-Vor!-live.mp4'
    assert (folder / '03 - Z-Vor!-live.mp4').read_bytes() == b'video'
    [extra] = store.extras('Album/03 - Z-Vor!.mp3')
    assert extra['video_id'] == 'hvUGuPiatig'
    assert extra['kept'] == '1'
    assert store.get('Album/03 - Z-Vor!.mp3') == 'Album/03 - Z-Vor!-video.mp4'


class _NoFile(_FakeYDL):
    def download(self, urls: list[str]) -> None:
        self.urls.extend(urls)


def test_a_failed_download_leaves_the_video_to_replace(tmp_path, monkeypatch):
    folder, store = _song(tmp_path)

    video = _choose(
        tmp_path,
        store,
        monkeypatch,
        target='Album/03 - Z-Vor!-live.mp4',
        ydl=_NoFile,
    )

    assert video is None
    assert (folder / '03 - Z-Vor!-live.mp4').read_bytes() == b'summer'
    assert [e['video_id'] for e in store.extras('Album/03 - Z-Vor!.mp3')] == [
        '4AEp9x48qsY'
    ]


def test_a_video_the_song_has_already_is_not_added_twice(
    tmp_path, monkeypatch
):
    _folder, store = _song(tmp_path)

    video = _choose(tmp_path, store, monkeypatch, video_id='4AEp9x48qsY')

    assert video == 'Album/03 - Z-Vor!-live.mp4'
    assert _FakeYDL.urls == []
    assert len(store.extras('Album/03 - Z-Vor!.mp3')) == 1


def test_a_video_added_to_a_song_without_one_is_the_one_it_plays(
    tmp_path, monkeypatch
):
    _folder, store = _song(tmp_path, video=False, live=False)

    video = _choose(tmp_path, store, monkeypatch)

    assert video == 'Album/03 - Z-Vor!-video.mp4'
    assert store.get('Album/03 - Z-Vor!.mp3') == video
    assert store.extras('Album/03 - Z-Vor!.mp3') == []


def test_a_video_to_replace_must_be_one_of_the_songs(tmp_path, monkeypatch):
    _folder, store = _song(tmp_path)

    with pytest.raises(LookupError):
        _choose(tmp_path, store, monkeypatch, target='Album/other-live.mp4')


def test_the_live_video_moved_aside_gets_a_name_of_its_own(
    tmp_path, monkeypatch
):
    """The song plays its Summer Breeze video and has the Kanonenfest
    one beside it as …-live: the official video takes over, the Summer
    Breeze one moves aside under its concert's name."""

    folder, store = _song(tmp_path, video=False, live=False)
    stored = 'Album/03 - Z-Vor!.mp3'
    (folder / '03 - Z-Vor!-video.mp4').write_bytes(b'summer')
    store.set(stored, 'Album/03 - Z-Vor!-video.mp4', '4AEp9x48qsY')
    store.review(stored, 'live', SUMMER)
    (folder / '03 - Z-Vor!-live.mp4').write_bytes(b'kanonen')
    store.add_extra(
        stored,
        'Album/03 - Z-Vor!-live.mp4',
        video_id='hvUGuPiatig',
        kind='live',
    )
    _FakeYDL.urls.clear()
    monkeypatch.setattr(music_video.yt_dlp, 'YoutubeDL', _FakeYDL)
    monkeypatch.setattr(music_video, 'detect_crop', lambda path: None)

    video = music_video.save_beside(
        video_id='M355O3YomHM',
        song=SONG,
        stored=stored,
        full=folder / '03 - Z-Vor!.mp3',
        downloader=_downloader(),
        store=store,
        settings={},
        stored_of=lambda path: str(path.relative_to(tmp_path)),
        resolve_video=_in_library(tmp_path),
    )

    assert video == 'Album/03 - Z-Vor!-video.mp4'
    assert (
        folder / '03 - Z-Vor! - Summer Breeze 2025-live.mp4'
    ).read_bytes() == (b'summer')
    assert (folder / '03 - Z-Vor!-live.mp4').read_bytes() == b'kanonen'
    assert sorted(e['video'] for e in store.extras(stored)) == [
        'Album/03 - Z-Vor! - Summer Breeze 2025-live.mp4',
        'Album/03 - Z-Vor!-live.mp4',
    ]


# ── The song's videos to choose from, and saving through the API ─────

ENTRY = {
    'file': 'Album/03 - Z-Vor!.mp3',
    'title': 'Z-Vor!',
    'artist': 'Kanonenfieber',
    'album': 'Die Urkatastrophe',
    'duration': 234,
}


def test_the_choices_list_the_songs_videos(tmp_path, monkeypatch):
    _folder, store = _song(tmp_path)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    monkeypatch.setattr(
        music_video,
        'search_videos',
        lambda query, limit: [
            {'video_id': '4AEp9x48qsY', 'title': SUMMER, 'seconds': 240},
            {'video_id': 'hvUGuPiatig', 'title': KANONEN, 'seconds': 233},
        ],
    )

    answer = downloads_routes._choices(ENTRY, '')

    assert [
        (v['video'], v['kind'], v['playing']) for v in answer['videos']
    ] == [
        ('Album/03 - Z-Vor!-video.mp4', 'video', True),
        ('Album/03 - Z-Vor!-live.mp4', 'live', False),
    ]
    assert answer['videos'][1]['video_title'] == SUMMER
    assert answer['videos'][1]['label'] == 'Summer Breeze 2025'
    assert [c['saved'] for c in answer['choices']] == [True, False]


class _Request(SimpleNamespace):
    pass


@pytest.fixture
def posting(monkeypatch, tmp_path):
    _folder, store = _song(tmp_path)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    monkeypatch.setattr(app_state.state, 'downloader', object())
    monkeypatch.setattr(
        downloads_routes, '_visible_entry', lambda request, file: dict(ENTRY)
    )

    async def nothing(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(
        downloads_routes.quota, 'ensure_storage_quota', nothing
    )
    monkeypatch.setattr(
        downloads_routes.activity_service, 'log_activity', nothing
    )
    saved: list[dict[str, Any]] = []

    async def save(entry: dict[str, Any], video_id: str, **kw: Any) -> str:
        saved.append({'video_id': video_id, **kw})
        return 'Album/03 - Z-Vor! - Kanonenfest 2026-live.mp4'

    monkeypatch.setattr(
        downloads_routes.download_service, 'save_chosen_music_video', save
    )
    noted: list[tuple[Any, ...]] = []
    monkeypatch.setattr(
        downloads_routes.download_service,
        'note_chosen_video',
        lambda *a, **kw: noted.append((a, kw)),
    )

    def post(body: dict[str, Any], *, admin: bool = True) -> Any:
        async def payload(_request: Any) -> dict[str, Any]:
            return {'video_id': 'hvUGuPiatig', 'file': ENTRY['file'], **body}

        monkeypatch.setattr(downloads_routes.deps, 'json_object', payload)
        monkeypatch.setattr(
            downloads_routes.deps, 'request_is_admin', lambda request: admin
        )
        return asyncio.run(downloads_routes.download_music_video(_Request()))

    return post, saved, noted


def test_an_admin_adds_another_video(posting):
    post, saved, noted = posting

    answer = post({'target': 'add'})

    assert saved == [{'video_id': 'hvUGuPiatig', 'target': 'add'}]
    assert answer['target'] == 'add'
    assert answer['video'] == 'Album/03 - Z-Vor! - Kanonenfest 2026-live.mp4'
    [(args, kw)] = noted
    assert kw == {'target': 'add'}


def test_an_admin_replaces_one_of_the_songs_other_videos(posting):
    post, saved, _noted = posting

    post({'target': 'Album/03 - Z-Vor!-live.mp4'})

    assert saved[0]['target'] == 'Album/03 - Z-Vor!-live.mp4'


def test_only_an_admin_adds_to_a_song_that_has_a_video(posting):
    post, saved, _noted = posting

    with pytest.raises(HTTPException) as raised:
        post({'target': 'add'}, admin=False)

    assert raised.value.status_code == 403
    assert saved == []


def test_a_video_to_replace_that_the_song_lacks_is_refused(posting):
    post, saved, _noted = posting

    with pytest.raises(HTTPException) as raised:
        post({'target': 'Album/someone-else-live.mp4'})

    assert raised.value.status_code == 400
    assert saved == []


def test_an_added_video_is_named_from_its_youtube_title(monkeypatch, tmp_path):
    """The kind and the concert come from the video's title on YouTube,
    asked once before the download."""

    seen: dict[str, Any] = {}

    def fetch(**kw: Any) -> str:
        seen.update(kw)
        return 'x'

    monkeypatch.setattr(download_service.music_video, 'fetch_chosen', fetch)
    monkeypatch.setattr(
        download_service.music_video, 'youtube_title', lambda vid: KANONEN
    )
    monkeypatch.setattr(app_state.state, 'downloader', object())
    monkeypatch.setattr(app_state.state, 'music_videos', object())
    monkeypatch.setattr(
        download_service.app_state,
        'library_context',
        lambda: SimpleNamespace(
            download_dir=tmp_path, slskd_dir=None, extra_dirs=()
        ),
    )

    download_service._fetch_chosen_video(
        {'name': 'Z-Vor!', 'artist': 'Kanonenfieber'},
        'Album/03 - Z-Vor!.mp3',
        tmp_path / '03 - Z-Vor!.mp3',
        'hvUGuPiatig',
        target='add',
    )

    assert (seen['target'], seen['kind'], seen['video_title']) == (
        'add',
        'live',
        KANONEN,
    )


# ── Playing each of them ─────────────────────────────────────────────

KANONEN_FILE = 'Album/03 - Z-Vor! - Kanonenfest 2026-live.mp4'


@pytest.fixture
def three(tmp_path: Path, monkeypatch: Any) -> Any:
    """Z-Vor! playing its official video, with Summer Breeze and
    Kanonenfest 2026 beside it."""

    folder, store = _song(tmp_path)
    (tmp_path / KANONEN_FILE).write_bytes(b'kanonen')
    store.add_extra(
        'Album/03 - Z-Vor!.mp3',
        KANONEN_FILE,
        video_id='hvUGuPiatig',
        kind='live',
        video_title=KANONEN,
        crop='full',
    )
    (folder / 'stranger-live.mp4').write_bytes(b'not this song')
    ctx = LibraryContext(download_dir=tmp_path, slskd_dir=None)
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    return store


def _url(**query: str) -> str:
    return '/api/music-video/file?' + urlencode({
        'file': 'Album/03 - Z-Vor!.mp3',
        **query,
    })


def test_the_player_hears_of_every_other_video(three: Any) -> None:
    found = downloads_routes.get_music_video(
        Request({'type': 'http', 'headers': []}),
        file='Album/03 - Z-Vor!.mp3',
    )

    assert [
        (o['video'], o['kind'], o['label'], o['url']) for o in found['others']
    ] == [
        (
            'Album/03 - Z-Vor!-live.mp4',
            'live',
            'Summer Breeze 2025',
            _url(video='Album/03 - Z-Vor!-live.mp4'),
        ),
        (KANONEN_FILE, 'live', 'Kanonenfest 2026', _url(video=KANONEN_FILE)),
    ]
    assert found['others'][1]['video_title'] == KANONEN


def test_each_other_video_streams_by_its_path(three: Any) -> None:
    summer = downloads_routes.stream_music_video(
        file='Album/03 - Z-Vor!.mp3', video='Album/03 - Z-Vor!-live.mp4'
    )
    kanonen = downloads_routes.stream_music_video(
        file='Album/03 - Z-Vor!.mp3', video=KANONEN_FILE
    )

    assert str(summer.path).endswith('03 - Z-Vor!-live.mp4')
    assert str(kanonen.path).endswith('Kanonenfest 2026-live.mp4')
    with pytest.raises(HTTPException):
        downloads_routes.stream_music_video(
            file='Album/03 - Z-Vor!.mp3', video='Album/stranger-live.mp4'
        )


def test_each_other_video_has_its_own_poster(
    three: Any, monkeypatch: Any, tmp_path: Path
) -> None:
    taken: list[tuple[str, Any]] = []
    picture = tmp_path / 'poster.jpg'
    picture.write_bytes(b'\xff\xd8\xff\xd9')
    monkeypatch.setattr(
        app_state.state,
        'video_posters',
        SimpleNamespace(
            poster=lambda video, crop: (
                taken.append((video.name, crop)) or picture
            )
        ),
    )

    asyncio.run(
        downloads_routes.music_video_poster(
            file='Album/03 - Z-Vor!.mp3', v='', video=KANONEN_FILE
        )
    )

    assert taken == [
        (
            '03 - Z-Vor! - Kanonenfest 2026-live.mp4',
            music_video.parse_crop('full'),
        )
    ]


def test_an_official_video_added_by_hand_plays_first(tmp_path, monkeypatch):
    """The song plays its Summer Breeze video: the official one added to
    it takes the first place, the live one moves aside."""

    folder, store = _song(tmp_path, video=False, live=False)
    stored = 'Album/03 - Z-Vor!.mp3'
    (folder / '03 - Z-Vor!-video.mp4').write_bytes(b'summer')
    store.set(stored, 'Album/03 - Z-Vor!-video.mp4', '4AEp9x48qsY')
    store.review(stored, 'live', SUMMER)

    video = _choose(
        tmp_path,
        store,
        monkeypatch,
        video_id='M355O3YomHM',
        kind='video',
        title='KANONENFIEBER - Z-Vor! (OFFICIAL VIDEO)',
    )

    assert video == 'Album/03 - Z-Vor!-video.mp4'
    assert (folder / '03 - Z-Vor!-video.mp4').read_bytes() == b'video'
    assert store.video_id(stored) == 'M355O3YomHM'
    assert store.saved(stored)['kind'] == 'video'
    assert store.flagged() == []
    [extra] = store.extras(stored)
    assert (extra['video'], extra['video_id']) == (
        'Album/03 - Z-Vor!-live.mp4',
        '4AEp9x48qsY',
    )
    assert (folder / '03 - Z-Vor!-live.mp4').read_bytes() == b'summer'


# ── Removing, deleting, counting ─────────────────────────────────────


def test_removing_the_official_video_gives_the_song_its_first_live_one(
    three: Any, tmp_path: Path
) -> None:
    ctx = app_state.library_context()

    assert remove_music_video(three, 'Album/03 - Z-Vor!.mp3', ctx) is True

    assert three.get('Album/03 - Z-Vor!.mp3') == 'Album/03 - Z-Vor!-live.mp4'
    assert [e['video'] for e in three.extras('Album/03 - Z-Vor!.mp3')] == [
        KANONEN_FILE
    ]
    assert not (tmp_path / 'Album' / '03 - Z-Vor!-video.mp4').exists()


def test_deleting_the_song_takes_every_video(three: Any, tmp_path: Path):
    ctx = app_state.library_context()

    remove_music_video(three, 'Album/03 - Z-Vor!.mp3', ctx, every=True)

    assert three.get('Album/03 - Z-Vor!.mp3') is None
    assert three.extras('Album/03 - Z-Vor!.mp3') == []
    assert sorted(p.name for p in (tmp_path / 'Album').glob('*.mp4')) == [
        'stranger-live.mp4'
    ]


def test_the_totals_count_every_video(three: Any, tmp_path: Path) -> None:
    usage = music_video.disk_usage(three, lambda video: tmp_path / video)

    assert (usage['files'], usage['songs']) == (3, 1)


# ── After a video added by hand ──────────────────────────────────────


@pytest.fixture
def noting(monkeypatch, tmp_path):
    _folder, store = _song(tmp_path)
    store.remember_find(
        'Album/03 - Z-Vor!.mp3',
        {'video_id': 'officia0002', 'video_title': 'Z-Vor! (Official Video)'},
    )
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    written: list[str] = []
    monkeypatch.setattr(
        download_service,
        'write_media_files',
        lambda stored, **kw: written.append(stored),
    )
    return store, written


def test_a_video_added_beside_keeps_the_songs_pending_find(noting):
    store, written = noting

    download_service.note_chosen_video(
        'Album/03 - Z-Vor!.mp3', 'hvUGuPiatig', ENTRY, target='add'
    )

    assert store.find('Album/03 - Z-Vor!.mp3') is not None
    assert written == ['Album/03 - Z-Vor!.mp3']


def test_an_added_video_that_plays_first_drops_the_pending_find(noting):
    """An official video added by hand took the first place: a found
    one waiting for *Download all* must not replace it."""

    store, _written = noting

    download_service.note_chosen_video(
        'Album/03 - Z-Vor!.mp3', 'M355O3YomHM', ENTRY, target='add'
    )

    assert store.find('Album/03 - Z-Vor!.mp3') is None
