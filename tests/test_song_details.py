"""Song details (#394, item 3): what Downtify saved about one library
file, and how it matches in Navidrome."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException

from downtify.downloads.file_providers import FileProviders
from downtify.integrations.navidrome import (
    MATCH_PATH,
    MATCH_TITLE_ARTIST,
    NavidromeClient,
)
from downtify.integrations.navidrome_index import NavidromeIndex
from downtify.library import song_details as details_lib
from downtify.library.cache_keys import file_content_key
from downtify.library.catalog import LibraryContext
from downtify.library.track_index import TrackIndex
from downtify.monitor.core import PlaylistMonitorDB
from downtify.services import state as app_state
from downtify.web.routes import library_tools


def _client(songs: list[dict[str, Any]], seen: list | None = None):
    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })

    def fake_request(endpoint, extra=None, **kwargs):
        if seen is not None:
            seen.append((endpoint, dict(extra or {})))
        if endpoint == 'getSong':
            for song in songs:
                if song['id'] == (extra or {}).get('id'):
                    return {'song': song}
            raise RuntimeError('Song not found')
        return {'searchResult3': {'song': songs}}

    client._request = fake_request  # type: ignore[method-assign]
    return client


SONG = {
    'name': 'Mad Sounds',
    'artists': ['Arctic Monkeys'],
    'duration': 215,
    'library_from_tags': True,
}


def test_explain_says_how_the_match_was_made():
    client = _client([
        {
            'id': 'nd1',
            'title': 'Mad Sounds',
            'artist': 'Arctic Monkeys',
            'duration': 215,
            'path': '/music/Arctic Monkeys - Mad Sounds.mp3',
        }
    ])

    found = client.explain_song_match({
        **SONG,
        'filename': 'Arctic Monkeys - Mad Sounds.mp3',
    })

    assert found['matched']['id'] == 'nd1'
    assert found['matched']['method'] == MATCH_PATH
    assert found['queries'][0]['found'] == 1
    assert found['candidates'][0]['checks'] == {
        'path': True,
        'title': True,
        'artist': True,
        'length': True,
    }
    assert '_raw' not in found['candidates'][0]
    assert '_raw' not in found['matched']


def test_explain_without_a_path_matches_by_title_and_artist():
    client = _client([
        {
            'id': 'nd1',
            'title': 'Mad Sounds',
            'artist': 'Arctic Monkeys',
            'duration': 214,
        }
    ])

    found = client.explain_song_match({**SONG, 'library_from_tags': False})

    assert found['matched']['method'] == MATCH_TITLE_ARTIST


def test_explain_shows_why_nothing_matched():
    # The issue's own example: Navidrome adds a label to the title.
    client = _client([
        {
            'id': 'nd1',
            'title': 'Mad Sounds ([2156] PL) extra',
            'artist': 'Arctic Monkeys',
            'duration': 300,
            'path': 'Arctic Monkeys/AM/05 - Mad Sounds.mp3',
        }
    ])

    found = client.explain_song_match({
        **SONG,
        'filename': 'Arctic Monkeys - Mad Sounds.mp3',
    })

    assert found['matched'] is None
    # Every query playlist sync would make was tried.
    assert [q['phase'] for q in found['queries']].count('fallback') >= 1
    checks = found['candidates'][0]['checks']
    assert checks == {
        'path': False,
        'title': False,
        'artist': True,
        'length': False,
    }
    assert found['looked_for']['title'] == 'Mad Sounds'


def test_explain_and_search_agree():
    songs = [
        {'id': 'a', 'title': 'Other', 'artist': 'X', 'duration': 215},
        {'id': 'b', 'title': 'Mad Sounds', 'artist': 'Arctic Monkeys'},
    ]
    client = _client(songs)

    assert (
        client.explain_song_match(SONG)['matched']['id']
        == client.search_song_id(SONG)
        == 'b'
    )


# ── song_details ──────────────────────────────────────────────────────


@pytest.fixture
def library(tmp_path):
    downloads = tmp_path / 'downloads'
    downloads.mkdir()
    audio = downloads / 'Arctic Monkeys - Mad Sounds.mp3'
    audio.write_bytes(b'\xff\xfb' + b'\0' * 2000)
    ctx = LibraryContext(download_dir=downloads)
    return ctx, audio


def test_details_of_a_file_with_everything_saved(tmp_path, library):
    ctx, audio = library
    name = audio.name
    index = TrackIndex(tmp_path / 'index.db')
    index.register('4uLU6hMCjMI75M1A2tKUQC', name)
    providers = FileProviders(tmp_path / 'providers.db')
    key = file_content_key(audio) or ''
    providers.record(key, name, 'slskd')
    monitor = PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = monitor.add_playlist('pl1', 'F 2.0', 'url', 60)
    monitor.mark_track_downloaded(watch.id, '4uLU6hMCjMI75M1A2tKUQC', name)
    nav = NavidromeIndex(tmp_path / 'nav.db')
    nav.store(
        name,
        'nd-9',
        spotify_track_id='4uLU6hMCjMI75M1A2tKUQC',
        full_path=audio,
    )

    found = details_lib.song_details(
        name,
        ctx,
        details_lib.SongDetailsStores(
            track_index=index,
            file_providers=providers,
            monitor_db=monitor,
            navidrome_index=nav,
            navidrome_enabled=True,
        ),
    )

    assert found['file']['exists'] is True
    assert found['file']['size'] == audio.stat().st_size
    assert Path(found['file']['path']) == audio
    assert found['ids'] == {
        'spotify': '4uLU6hMCjMI75M1A2tKUQC',
        'content_key': key,
    }
    assert found['provider'] == 'slskd'
    assert found['watches'] == 1
    assert found['navidrome'] == {
        'enabled': True,
        'saved_id': 'nd-9',
        'saved_by': 'content_key',
    }


def test_details_of_a_missing_file(library):
    ctx, _ = library

    found = details_lib.song_details(
        'Gone - Song.mp3', ctx, details_lib.SongDetailsStores()
    )

    assert found['file']['exists'] is False
    assert found['tags'] == {}
    assert found['navidrome'] == {'enabled': False}


def test_details_refuse_paths_outside_the_library(library):
    ctx, _ = library

    found = details_lib.song_details(
        '../../etc/passwd', ctx, details_lib.SongDetailsStores()
    )

    assert found['file']['exists'] is False
    assert not found['file']['path']
    assert found['tags'] == {}


def test_navidrome_check_reports_a_saved_id_that_is_gone():
    details = {
        'file': {'stored': 'a.mp3'},
        'tags': {'title': 'Mad Sounds', 'artists': ['Arctic Monkeys']},
        'ids': {'spotify': ''},
        'navidrome': {'enabled': True, 'saved_id': 'old'},
    }
    client = _client([
        {'id': 'new', 'title': 'Mad Sounds', 'artist': 'Arctic Monkeys'}
    ])

    found = details_lib.navidrome_check(client, details)

    assert found['saved'] == {'id': 'old', 'found': False}
    assert found['match']['matched']['id'] == 'new'


def test_matching_uses_the_files_own_tags():
    song = details_lib.song_for_matching({
        'file': {'stored': 'x/a.mp3'},
        'tags': {'title': 'T', 'artists': ['A', ' '], 'duration': 200},
        'ids': {'spotify': 'sp'},
    })

    assert song == {
        'filename': 'x/a.mp3',
        'name': 'T',
        'artists': ['A'],
        'duration': 200,
        'library_from_tags': True,
        'song_id': 'sp',
    }


def test_routes_answer_404_and_409(library, monkeypatch):
    ctx, audio = library
    monkeypatch.setattr(app_state, 'library_context', lambda: ctx)
    for name in (
        'track_index',
        'file_providers',
        'monitor_db',
        'navidrome_index',
    ):
        monkeypatch.setattr(app_state.state, name, None, raising=False)
    monkeypatch.setattr(app_state.state, 'settings', {'sync_navidrome': False})

    found = asyncio.run(library_tools.library_song_details(audio.name))
    assert found['file']['exists'] is True
    assert found['navidrome'] == {'enabled': False}

    with pytest.raises(HTTPException) as missing:
        asyncio.run(library_tools.library_song_details(''))
    assert missing.value.status_code == 404

    with pytest.raises(HTTPException) as off:
        asyncio.run(library_tools.library_song_details_navidrome(audio.name))
    assert off.value.status_code == 409
    assert off.value.detail == 'navidrome_off'
