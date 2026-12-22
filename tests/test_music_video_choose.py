"""Choosing a song's music video by hand: the choices the dialog offers
(a search, or the one video a pasted link names), how each is judged
against the song, and what saving one does. Offline: YouTube Music's
search and YouTube's oEmbed answers are fakes."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from downtify.auth.core import CLIENT, classify
from downtify.downloads import music_video
from downtify.downloads.music_video import (
    KIND_LIVE,
    KIND_OTHER,
    KIND_VIDEO,
    MusicVideos,
    judge_choice,
    video_id_from_link,
)
from downtify.library import library_only
from downtify.services import state as app_state
from downtify.web.routes import downloads as downloads_routes

SONG_ENTRY = {
    'file': 'Nora Vale/Harbor/03 - Night Drive.mp3',
    'title': 'Night Drive',
    'artist': 'Nora Vale',
    'album': 'Harbor',
    'duration': 200,
}


def _request(admin: bool = False) -> Request:
    principal = SimpleNamespace(is_admin=admin, user_id=2)
    return Request({
        'type': 'http',
        'headers': [],
        'state': {'principal': principal},
    })


def _card(title: str, vid: str = 'abcdefghijk', **values: Any) -> dict:
    card = {
        'video_id': vid,
        'title': title,
        'song_title': 'Night Drive',
        'artists': ['Nora Vale'],
        'song_artists': ['Nora Vale'],
        'duration': '3:20',
        'duration_seconds': 200,
        'thumbnail_url': f'https://i.ytimg.com/vi/{vid}/hqdefault.jpg',
        'official': False,
        'views': '',
        'url': f'https://www.youtube.com/watch?v={vid}',
    }
    card.update(values)
    return card


# ── A pasted link ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    'link',
    [
        'https://www.youtube.com/watch?v=abc-EFG_ijk',
        'https://music.youtube.com/watch?v=abc-EFG_ijk&list=RDAMVM1',
        'https://youtu.be/abc-EFG_ijk?t=3',
        'https://www.youtube.com/shorts/abc-EFG_ijk',
        'https://www.youtube.com/live/abc-EFG_ijk?si=x',
        'youtube.com/watch?v=abc-EFG_ijk',
        ' abc-EFG_ijk ',
    ],
)
def test_a_video_link_gives_its_id(link):
    assert video_id_from_link(link) == 'abc-EFG_ijk'


@pytest.mark.parametrize(
    'text',
    [
        'https://www.youtube.com/playlist?list=PLabcdefghijk',
        'https://www.youtube.com/channel/UCabcdefghijklmnop',
        'https://music.youtube.com/browse/MPREb_abcdefghijk',
        'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC',
        'https://www.youtube.com/watch?v=short',
        'night drive',
        '',
    ],
)
def test_anything_else_gives_no_id(text):
    assert not video_id_from_link(text)


# ── Judging a choice ─────────────────────────────────────────────────


def test_a_music_video_is_judged_fine():
    judged = judge_choice(
        _card('Nora Vale - Night Drive (Official Video)', official=True),
        SONG_ENTRY,
    )
    assert judged == {'kind': KIND_VIDEO, 'note': '', 'reason': ''}


def test_a_playthrough_is_judged_not_the_video():
    judged = judge_choice(
        _card('Nora Vale - Night Drive Drum Playthrough'), SONG_ENTRY
    )
    assert judged['kind'] == KIND_OTHER
    assert judged['note'] == (
        'The video is about the song, not its music video'
    )
    assert judged['reason'] == 'about'


def test_another_version_is_noted():
    judged = judge_choice(
        _card('Nora Vale - Night Drive (Acoustic Version)'), SONG_ENTRY
    )
    assert judged['reason'] == 'version'
    assert judged['note'] == 'The video is another version of the song'


def test_a_video_far_longer_than_the_song_is_noted():
    judged = judge_choice(
        _card('Nora Vale - Night Drive', duration_seconds=320), SONG_ENTRY
    )
    assert judged['note'] == 'The video is 5:20 long, the song 3:20'
    assert judged['reason'] == 'length'


def test_a_live_video_is_judged_live():
    judged = judge_choice(
        _card('Nora Vale - Night Drive (Live at Harbor Hall)'), SONG_ENTRY
    )
    assert judged == {'kind': KIND_LIVE, 'note': '', 'reason': ''}


def test_a_video_of_unknown_length_gets_no_length_note():
    judged = judge_choice(
        _card('Nora Vale - Night Drive', duration_seconds=None), SONG_ENTRY
    )
    assert not judged['note']


# ── The choices route ────────────────────────────────────────────────


@pytest.fixture
def choices(monkeypatch, tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    monkeypatch.setattr(
        downloads_routes.access,
        'entries_for_request',
        lambda request: [SONG_ENTRY],
    )
    searched: list[str] = []

    def search(query: str, limit: int = 12) -> list[dict[str, Any]]:
        searched.append(query)
        return [
            _card('Nora Vale - Night Drive (Official Video)', 'vvvvvvvvvvv'),
            _card('Nora Vale - Night Drive Drum Cam', 'ddddddddddd'),
        ]

    monkeypatch.setattr(music_video, 'search_videos', search)
    oembed: dict[str, dict[str, Any]] = {}

    def fake_oembed(video_id: str) -> dict[str, Any]:
        return oembed.get(video_id, {})

    monkeypatch.setattr(music_video, '_oembed', fake_oembed)

    def ask(query: str = '', file: str = SONG_ENTRY['file']) -> Any:
        return asyncio.run(
            downloads_routes.music_video_choices(
                _request(), file=file, query=query
            )
        )

    return store, searched, oembed, ask


def test_choices_search_for_the_song_by_default(choices):
    _store, searched, _oembed, ask = choices

    answer = ask()

    assert searched == ['Nora Vale Night Drive official music video']
    assert answer['song'] == {
        'file': SONG_ENTRY['file'],
        'title': 'Night Drive',
        'artist': 'Nora Vale',
        'album': 'Harbor',
        'duration': 200,
        'video_id': '',
    }
    assert [c['video_id'] for c in answer['choices']] == [
        'vvvvvvvvvvv',
        'ddddddddddd',
    ]
    assert [c['kind'] for c in answer['choices']] == [KIND_VIDEO, KIND_OTHER]
    assert answer['choices'][1]['note']
    assert not answer['choices'][0]['saved']


def test_a_typed_search_is_used_as_it_is(choices):
    _store, searched, _oembed, ask = choices
    ask(query='  nora vale night drive live ')
    assert searched == ['nora vale night drive live']


def test_a_pasted_link_gives_that_video_only(choices):
    _store, searched, oembed, ask = choices
    oembed['lllllllllll'] = {
        'title': 'Nora Vale - Night Drive (Director’s Cut)',
        'author_name': 'Harbor Records',
        'thumbnail_url': 'https://i.ytimg.com/vi/lllllllllll/hqdefault.jpg',
    }

    answer = ask(query='https://youtu.be/lllllllllll')

    assert searched == []
    (card,) = answer['choices']
    assert card['video_id'] == 'lllllllllll'
    assert card['title'] == 'Nora Vale - Night Drive (Director’s Cut)'
    assert card['artists'] == ['Harbor Records']
    assert card['duration_seconds'] is None
    assert card['url'] == 'https://www.youtube.com/watch?v=lllllllllll'


def test_a_link_youtube_says_nothing_about_still_gives_its_video(choices):
    _store, _searched, _oembed, ask = choices
    (card,) = ask(query='https://youtu.be/lllllllllll')['choices']
    # Private or not embeddable: no title, but it can still be chosen.
    assert card['video_id'] == 'lllllllllll'
    assert not card['title']
    assert not card['kind']


def test_a_link_to_no_video_is_refused(choices):
    _store, searched, _oembed, ask = choices
    with pytest.raises(HTTPException) as err:
        ask(query='https://www.youtube.com/playlist?list=PLabcdefghijk')
    assert err.value.status_code == 400
    assert err.value.detail == 'That link is not a YouTube video'
    assert searched == []


def test_a_song_one_cant_see_has_no_choices(choices):
    *_rest, ask = choices
    with pytest.raises(HTTPException) as err:
        ask(file='Someone/Else/01 - Hidden.mp3')
    assert err.value.status_code == 404


def test_the_saved_video_is_marked(choices):
    store, _searched, _oembed, ask = choices
    store.set(SONG_ENTRY['file'], 'night-video.mp4', 'vvvvvvvvvvv')

    answer = ask()

    assert answer['song']['video_id'] == 'vvvvvvvvvvv'
    assert [c['saved'] for c in answer['choices']] == [True, False]


def test_the_choices_route_is_a_client_route():
    path = '/api/music-video/choices'
    assert classify('GET', path) == CLIENT
    assert library_only.remote_route(path, 'GET')


# ── Saving a choice ──────────────────────────────────────────────────


class _Checks:
    def __init__(self) -> None:
        self.recorded: list[tuple[str, list[str]]] = []

    def record_checks(self, entries: Any, *, app_version: str) -> int:
        self.recorded.extend(entries)
        return len(self.recorded)


@pytest.fixture
def chosen(monkeypatch, tmp_path):
    store = MusicVideos(tmp_path / 'lib.db')
    monkeypatch.setattr(app_state.state, 'music_videos', store)
    monkeypatch.setattr(app_state.state, 'downloader', object())
    checks = _Checks()
    runner = SimpleNamespace(db=checks, deps=SimpleNamespace(version='9.9'))
    monkeypatch.setattr(app_state.state, 'upgrade_runner', runner)
    monkeypatch.setattr(
        downloads_routes.access,
        'entries_for_request',
        lambda request: [SONG_ENTRY],
    )

    async def nothing(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(
        downloads_routes.quota, 'ensure_storage_quota', nothing
    )
    monkeypatch.setattr(
        downloads_routes.activity_service, 'log_activity', nothing
    )

    async def save(
        entry: dict[str, Any], video_id: str, *, target: str = ''
    ) -> str:
        store.set(entry['file'], 'night-video.mp4', video_id)
        return 'night-video.mp4'

    monkeypatch.setattr(
        downloads_routes.download_service, 'save_chosen_music_video', save
    )
    titles: dict[str, str] = {}
    monkeypatch.setattr(
        music_video, 'youtube_title', lambda video_id: titles.get(video_id, '')
    )

    def post(video_id: str) -> Any:
        async def body(_request: Any) -> dict[str, Any]:
            return {'video_id': video_id, 'file': SONG_ENTRY['file']}

        monkeypatch.setattr(downloads_routes.deps, 'json_object', body)
        return asyncio.run(
            downloads_routes.download_music_video(_request(admin=True))
        )

    return store, checks, titles, post


def _row(store: MusicVideos) -> dict[str, Any]:
    (row,) = [r for r in store.all() if r['file'] == SONG_ENTRY['file']]
    return row


def test_a_chosen_video_is_kept(chosen):
    store, checks, titles, post = chosen
    store.remember_find(
        SONG_ENTRY['file'],
        {'video_id': 'fffffffffff', 'video_title': 'Night Drive (Video)'},
    )
    titles['vvvvvvvvvvv'] = 'Nora Vale - Night Drive (Live at Harbor Hall)'

    post('vvvvvvvvvvv')

    assert _row(store)['kind'] == KIND_LIVE
    assert store.find(SONG_ENTRY['file']) is None
    assert checks.recorded == [
        (SONG_ENTRY['file'], ['music_video', 'music_video_title'])
    ]


def test_a_chosen_playthrough_is_not_listed_by_the_check(chosen):
    store, _checks, titles, post = chosen
    titles['ddddddddddd'] = 'Nora Vale - Night Drive Drum Playthrough'

    post('ddddddddddd')

    assert _row(store)['kind'] == KIND_OTHER
    assert store.flagged() == []
    assert store.count_flagged() == 0


def test_a_choice_whose_title_is_unknown_is_still_kept(chosen):
    store, checks, _titles, post = chosen

    answer = post('ppppppppppp')

    assert answer['video_id'] == 'ppppppppppp'
    assert not _row(store)['kind']
    assert checks.recorded
