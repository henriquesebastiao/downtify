from unittest.mock import MagicMock, patch

import pytest

from downtify.integrations import navidrome
from downtify.integrations.navidrome import (
    NavidromeClient,
    _effective_navidrome_settings,
    _path_matches,
    _songs_for_playlist_sync,
    sync_playlist_to_navidrome,
)
from downtify.integrations.navidrome_index import NavidromeIndex
from downtify.library.catalog import LibraryContext
from downtify.library.delete import TagMismatchDeleteContext
from downtify.tagging.track_tag_match import spotify_aligns_with_file_tags


def _route_mock_get(responses: dict[str, MagicMock]):
    def _handler(url: str, *args, **kwargs):
        for key, resp in responses.items():
            if key in url:
                return resp
        raise AssertionError(f'unexpected GET {url}')

    return _handler


def test_effective_navidrome_settings_defaults():
    out = _effective_navidrome_settings({})
    assert out['enabled'] is False
    assert out['scan_wait_seconds'] == 120


def test_spotify_aligns_rejects_wrong_slskd_file():
    song = {
        'spotify_name': 'Non Stop',
        'spotify_artists': ['Stealth'],
        'name': 'Music Non Stop',
        'artists': ['Bassman'],
        'filename': (
            'slskd/Bassman - Bass 2 Tha Old School (1996)/'
            '09. Bassman - Music Non Stop.mp3'
        ),
        'library_from_tags': True,
    }
    assert not spotify_aligns_with_file_tags(song)


def test_songs_for_playlist_sync_deletes_mismatched_file(tmp_path):
    download_dir = tmp_path / 'downloads'
    pl_dir = download_dir / 'Albanian Car Songs'
    pl_dir.mkdir(parents=True)
    wrong = pl_dir / 'Buta - Edi Rama.mp3'
    wrong.write_bytes(b'audio')

    songs = [
        {
            'spotify_name': 'Edi Rama',
            'spotify_artists': ['Buta'],
            'name': 'Ama',
            'artists': ['Noizy', 'Era Istrefi'],
            'filename': 'Albanian Car Songs/Buta - Edi Rama.mp3',
            'library_from_tags': True,
        },
    ]
    del_ctx = TagMismatchDeleteContext(
        ctx=LibraryContext(download_dir=download_dir)
    )
    kept = _songs_for_playlist_sync(
        'Albanian Car Songs',
        songs,
        delete_mismatches=del_ctx,
    )
    assert kept == []
    assert not wrong.is_file()


def test_songs_for_playlist_sync_skips_mismatched_slskd_path():
    songs = [
        {
            'spotify_name': 'Katile',
            'spotify_artists': ['Don Xhoni'],
            'name': 'Katile',
            'artists': ['Don Xhoni'],
            'filename': 'Albanian Car Songs/Don Xhoni - Katile.mp3',
            'library_from_tags': True,
        },
        {
            'spotify_name': 'Non Stop',
            'spotify_artists': ['Stealth'],
            'name': 'Music Non Stop',
            'artists': ['Bassman'],
            'filename': 'slskd/other/09. Bassman - Music Non Stop.mp3',
            'library_from_tags': True,
        },
    ]
    kept = _songs_for_playlist_sync('Albanian Car Songs', songs)
    assert len(kept) == 1
    assert kept[0]['spotify_name'] == 'Katile'


def test_spotify_aligns_when_tags_match_playlist_row():
    song = {
        'spotify_name': 'I Need You (feat. Brandy)',
        'spotify_artists': ['Kehlani', 'Brandy'],
        'name': 'I Need You (feat. Brandy)',
        'artists': ['Kehlani', 'Brandy'],
        'filename': (
            'slskd/Kehlani - Kehlani (2026, WEB, 320)/'
            '05 - I Need You (feat. Brandy).mp3'
        ),
        'library_from_tags': True,
    }
    assert spotify_aligns_with_file_tags(song)


def test_spotify_aligns_apostrophe_title_difference():
    song = {
        'spotify_name': "If I Ain't Got You",
        'spotify_artists': ['Alicia Keys'],
        'name': 'If I Aint Got You',
        'artists': ['Alicia Keys'],
        'filename': (
            'slskd/The Diary Of Alicia Keys - 2003/'
            'Alicia Keys - 6 - If I Aint Got You.mp3'
        ),
        'library_from_tags': True,
    }
    assert spotify_aligns_with_file_tags(song)


def test_spotify_aligns_rejects_obvious_wrong_download():
    song = {
        'spotify_name': "Don't",
        'spotify_artists': ['Bryson Tiller'],
        'name': "Don't You Fear",
        'artists': ['Kraam', 'Santirini'],
        'filename': (
            "slskd/Afro House Radio/Kraam, Santirini - Don't You Fear.mp3"
        ),
        'library_from_tags': True,
    }
    assert not spotify_aligns_with_file_tags(song)


def test_songs_for_playlist_sync_keeps_slskd_leave_in_place():
    songs = [
        {
            'spotify_name': 'Katile',
            'spotify_artists': ['Don Xhoni'],
            'name': 'Katile',
            'artists': ['Don Xhoni'],
            'filename': 'slskd/peer/Don Xhoni - Katile.mp3',
            'library_from_tags': True,
        },
    ]
    kept = _songs_for_playlist_sync('Albanian Car Songs', songs)
    assert len(kept) == 1
    assert kept[0]['filename'].startswith('slskd/')


def test_search_song_id_exact_mutagen_tags():
    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })

    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'search3'
        return {
            'searchResult3': {
                'song': [
                    {
                        'id': 'wrong',
                        'title': 'Tona',
                        'artist': 'Other',
                        'duration': 200,
                        'path': 'other/tona.mp3',
                    },
                    {
                        'id': 'right',
                        'title': 'Tona',
                        'artist': 'Solo, DJ A-Boom, ARLENN',
                        'duration': 201,
                        'path': 'other/path.mp3',
                    },
                ]
            }
        }

    client._request = fake_request  # type: ignore[method-assign]
    sid = client.search_song_id({
        'name': 'Tona',
        'artists': ['Solo', 'DJ A-Boom', 'ARLENN'],
        'duration': 200,
        'filename': 'Albanian Car Songs/Solo, DJ A-Boom, ARLENN - Tona.mp3',
        'library_from_tags': True,
    })
    assert sid == 'right'


def test_search_song_id_matches_title_and_artist():
    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })

    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'search3'
        return {
            'searchResult3': {
                'song': [
                    {
                        'id': 'song-1',
                        'title': 'DRAMA KING',
                        'artist': 'Melxdie',
                        'duration': 152,
                        'path': 'Melxdie/DRAMA KING.mp3',
                    }
                ]
            }
        }

    client._request = fake_request  # type: ignore[method-assign]
    sid = client.search_song_id({
        'name': 'DRAMA KING',
        'artists': ['Melxdie'],
        'duration': 152,
    })
    assert sid == 'song-1'


def test_search_song_id_finds_a_song_over_1000_seconds():
    # Lengths over 1000 were taken for milliseconds, so an 18-minute song
    # never matched its Navidrome row and was left out of synced playlists.
    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })

    def fake_request(endpoint, extra=None, **kwargs):
        return {
            'searchResult3': {
                'song': [
                    {
                        'id': 'epic',
                        'title': 'Empire of the Clouds',
                        'artist': 'Iron Maiden',
                        'duration': 1082,
                        'path': 'Iron Maiden/11 - Empire of the Clouds.opus',
                    }
                ]
            }
        }

    client._request = fake_request  # type: ignore[method-assign]
    sid = client.search_song_id({
        'name': 'Empire of the Clouds',
        'artists': ['Iron Maiden'],
        'duration': 1082,
    })
    assert sid == 'epic'


@pytest.mark.parametrize(
    ('title', 'candidate_title', 'artist', 'filename'),
    [
        (
            'Mad Sounds',
            'Mad Sounds ([2156] PL)',
            'Arctic Monkeys',
            'slskd/AM (2013)/Arctic Monkeys - AM - 07 - Mad Sounds.mp3',
        ),
        (
            'Watercolor Eyes - From Euphoria An HBO Original Series',
            'Watercolor Eyes - From Euphoria An HBO Original Series (PMEDIA)',
            'Lana Del Rey',
            'Lana Del Rey - Watercolor Eyes.mp3',
        ),
    ],
)
def test_search_song_id_matches_navidrome_appended_title_suffix(
    title, candidate_title, artist, filename
):
    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })

    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'search3'
        return {
            'searchResult3': {
                'song': [
                    {
                        'id': 'wrong-recording',
                        'title': f'{title} (Live)',
                        'artist': artist,
                        'duration': 400,
                        'path': 'generated/unknown.mp3',
                    },
                    {
                        'id': 'right',
                        'title': candidate_title,
                        'artist': artist,
                        'duration': 200,
                        'path': 'generated/renamed-track.mp3',
                    },
                ]
            }
        }

    client._request = fake_request  # type: ignore[method-assign]
    sid = client.search_song_id({
        'name': title,
        'artists': [artist],
        'duration': 200,
        'filename': filename,
    })
    assert sid == 'right'


def test_path_matches_basename_when_parent_folder_differs():
    keys = ['albanian car songs/solo - tona.mp3', 'solo - tona.mp3']
    assert _path_matches(keys, 'Music/Imports/solo - tona.mp3')
    assert not _path_matches(keys, 'Music/Imports/other.mp3')


def test_path_matches_ampersand_in_artist_name():
    keys = ['albanian car songs/blunt & real, kaos, bardool - hey.mp3']
    assert _path_matches(keys, 'music/Blunt & Real, Kaos, Bardool - Hey.mp3')
    assert _path_matches(keys, 'music/Blunt and Real, Kaos, Bardool - Hey.mp3')


def test_path_matches_when_navidrome_has_extra_parent_folders():
    keys = ['albanian car songs/solo, dj a-boom, arlenn - tona.mp3']
    navidrome = 'my/local/root/downtify/Albanian Car Songs/Solo, DJ A-Boom, ARLENN - Tona.mp3'
    assert _path_matches(keys, navidrome)


def test_search_song_id_finds_track_by_filename_stem_first():
    """Filename search finds the row when title+artist search does not."""

    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })

    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'search3'
        query = str((extra or {}).get('query') or '')
        if query.casefold() == 'tona solo':
            return {'searchResult3': {'song': []}}
        if 'arlenn - tona' in query.casefold():
            return {
                'searchResult3': {
                    'song': [
                        {
                            'id': 'tona-id',
                            'title': 'Other Tags',
                            'artist': 'X',
                            'duration': 1,
                            'path': (
                                'library/imports/Albanian Car Songs/'
                                'Solo, DJ A-Boom, ARLENN - Tona.mp3'
                            ),
                        }
                    ]
                }
            }
        return {'searchResult3': {'song': []}}

    client._request = fake_request  # type: ignore[method-assign]
    sid = client.search_song_id({
        'name': 'Tona',
        'artists': ['Solo', 'DJ A-Boom', 'ARLENN'],
        'duration': 200,
        'filename': 'Albanian Car Songs/Solo, DJ A-Boom, ARLENN - Tona.mp3',
    })
    assert sid == 'tona-id'


def test_search_song_id_matches_by_filename_in_navidrome_path():
    """Track is in Navidrome under a different folder prefix than Downtify stored path."""

    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })
    calls: list[str] = []

    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'search3'
        calls.append(str((extra or {}).get('query')))
        return {
            'searchResult3': {
                'song': [
                    {
                        'id': 'song-82',
                        'title': 'Different Tag Title',
                        'artist': 'Someone Else',
                        'duration': 999,
                        'path': 'library/imports/solo, dj a-boom, arlenn - tona.mp3',
                    }
                ]
            }
        }

    client._request = fake_request  # type: ignore[method-assign]
    sid = client.search_song_id({
        'name': 'Tona',
        'artists': ['Solo', 'DJ A-Boom', 'ARLENN'],
        'duration': 200,
        'filename': 'Albanian Car Songs/Solo, DJ A-Boom, ARLENN - Tona.mp3',
    })
    assert sid == 'song-82'
    assert any('tona' in q.casefold() for q in calls)


@patch('downtify.integrations.navidrome.httpx.post')
@patch('downtify.integrations.navidrome.httpx.get')
def test_sync_playlist_creates_playlist(mock_get, mock_post):
    ping_resp = MagicMock()
    ping_resp.json.return_value = {'subsonic-response': {'status': 'ok'}}
    ping_resp.raise_for_status = MagicMock()

    scan_resp = MagicMock()
    scan_resp.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'scanStatus': {'scanning': False},
        }
    }
    scan_resp.raise_for_status = MagicMock()

    search_resp = MagicMock()
    search_resp.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'searchResult3': {
                'song': [
                    {
                        'id': 'abc',
                        'title': 'Track',
                        'artist': 'Artist',
                        'duration': 200,
                        'path': 'Artist/Track.mp3',
                    }
                ]
            },
        }
    }
    search_resp.raise_for_status = MagicMock()

    playlists_resp = MagicMock()
    playlists_resp.json.return_value = {
        'subsonic-response': {'status': 'ok', 'playlists': {}}
    }
    playlists_resp.raise_for_status = MagicMock()

    create_resp = MagicMock()
    create_resp.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'playlist': {'id': 'pl-1'},
        }
    }
    create_resp.raise_for_status = MagicMock()

    update_resp = MagicMock()
    update_resp.json.return_value = {'subsonic-response': {'status': 'ok'}}
    update_resp.raise_for_status = MagicMock()

    start_scan_resp = MagicMock()
    start_scan_resp.json.return_value = {'subsonic-response': {'status': 'ok'}}
    start_scan_resp.raise_for_status = MagicMock()

    mock_get.side_effect = _route_mock_get({
        '/rest/ping': ping_resp,
        '/rest/startScan': start_scan_resp,
        '/rest/getScanStatus': scan_resp,
        '/rest/search3': search_resp,
        '/rest/getPlaylists': playlists_resp,
        '/rest/updatePlaylist': update_resp,
    })
    mock_post.side_effect = [create_resp]

    settings = {
        'navidrome': {
            'enabled': True,
            'url': 'https://navidrome.test',
            'username': 'user',
            'password': 'pass',
            'scan_after_download': True,
            'scan_wait_seconds': 10,
            'scan_poll_seconds': 1,
        }
    }
    result = sync_playlist_to_navidrome(
        'My Spotify List',
        [
            {
                'name': 'Track',
                'artists': ['Artist'],
                'duration': 200,
                'filename': 'Artist/Track.mp3',
                'library_from_tags': True,
            }
        ],
        settings,
    )
    assert result is not None
    assert result.playlist_id == 'pl-1'
    assert result.matched == 1


@patch('downtify.integrations.navidrome.httpx.post')
@patch('downtify.integrations.navidrome.httpx.get')
def test_sync_playlist_updates_existing_by_id(mock_get, mock_post):
    """Existing playlists are replaced in place (createPlaylist + playlistId)."""

    ping_resp = MagicMock()
    ping_resp.json.return_value = {'subsonic-response': {'status': 'ok'}}
    ping_resp.raise_for_status = MagicMock()

    search_resp = MagicMock()
    search_resp.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'searchResult3': {
                'song': [
                    {
                        'id': 'abc',
                        'title': 'Track',
                        'artist': 'Artist',
                        'duration': 200,
                        'path': 'Artist/Track.mp3',
                    }
                ]
            },
        }
    }
    search_resp.raise_for_status = MagicMock()

    playlists_resp = MagicMock()
    playlists_resp.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'playlists': {
                'playlist': {'id': 'pl-existing', 'name': 'My List'}
            },
        }
    }
    playlists_resp.raise_for_status = MagicMock()

    replace_resp = MagicMock()
    replace_resp.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'playlist': {'id': 'pl-existing'},
        }
    }
    replace_resp.raise_for_status = MagicMock()

    update_resp = MagicMock()
    update_resp.json.return_value = {'subsonic-response': {'status': 'ok'}}
    update_resp.raise_for_status = MagicMock()

    mock_get.side_effect = _route_mock_get({
        '/rest/ping': ping_resp,
        '/rest/search3': search_resp,
        '/rest/getPlaylists': playlists_resp,
        '/rest/updatePlaylist': update_resp,
    })
    mock_post.side_effect = [replace_resp]

    settings = {
        'navidrome': {
            'enabled': True,
            'url': 'https://navidrome.test',
            'username': 'user',
            'password': 'pass',
            'scan_after_download': False,
        }
    }
    result = sync_playlist_to_navidrome(
        'My List',
        [
            {
                'name': 'Track',
                'artists': ['Artist'],
                'duration': 200,
                'filename': 'Artist/Track.mp3',
            }
        ],
        settings,
    )
    assert result is not None
    assert result.playlist_id == 'pl-existing'
    create_calls = [
        call
        for call in mock_post.call_args_list
        if 'createPlaylist' in call[0][0]
    ]
    assert len(create_calls) == 1
    assert create_calls[0][1]['params']['playlistId'] == 'pl-existing'
    all_get_urls = [call[0][0] for call in mock_get.call_args_list]
    assert not any('deletePlaylist' in url for url in all_get_urls)


@patch('downtify.integrations.navidrome.httpx.post')
@patch('downtify.integrations.navidrome.httpx.get')
def test_sync_playlist_uses_navidrome_index_cache(
    mock_get, mock_post, tmp_path
):
    """Cached Navidrome ids skip search3 during playlist sync."""

    ping_resp = MagicMock()
    ping_resp.json.return_value = {'subsonic-response': {'status': 'ok'}}
    ping_resp.raise_for_status = MagicMock()

    playlists_resp = MagicMock()
    playlists_resp.json.return_value = {
        'subsonic-response': {'status': 'ok', 'playlists': {}}
    }
    playlists_resp.raise_for_status = MagicMock()

    create_resp = MagicMock()
    create_resp.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'playlist': {'id': 'pl-cached'},
        }
    }
    create_resp.raise_for_status = MagicMock()

    mock_get.side_effect = _route_mock_get({
        '/rest/ping': ping_resp,
        '/rest/getPlaylists': playlists_resp,
    })
    mock_post.side_effect = [create_resp]

    track = tmp_path / 'Artist - Track.mp3'
    track.write_bytes(b'cached-audio')
    index = NavidromeIndex(tmp_path / 'nav.db')
    index.store('Artist/Track.mp3', 'cached-song-id', full_path=track)

    settings = {
        'navidrome': {
            'enabled': True,
            'url': 'https://navidrome.test',
            'username': 'user',
            'password': 'pass',
            'scan_after_download': False,
        }
    }
    result = sync_playlist_to_navidrome(
        'Cached List',
        [
            {
                'name': 'Track',
                'artists': ['Artist'],
                'filename': 'Artist/Track.mp3',
            }
        ],
        settings,
        navidrome_index=index,
    )
    assert result is not None
    assert result.matched == 1
    all_get_urls = [call[0][0] for call in mock_get.call_args_list]
    assert not any('search3' in url for url in all_get_urls)


@patch('downtify.integrations.navidrome.httpx.post')
def test_create_playlist_batches_many_songs(mock_post):
    """Large playlists use POST and batch songIdToAdd to avoid HTTP 414."""

    ok = MagicMock()
    ok.json.return_value = {
        'subsonic-response': {
            'status': 'ok',
            'playlist': {'id': 'pl-big'},
        }
    }
    ok.raise_for_status = MagicMock()
    mock_post.return_value = ok

    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })
    song_ids = [f'song-{index}' for index in range(150)]
    playlist_id = client.create_playlist('Big List', song_ids)
    assert playlist_id == 'pl-big'
    assert mock_post.call_count == 2
    create_url, create_kwargs = (
        mock_post.call_args_list[0][0][0],
        mock_post.call_args_list[0][1],
    )
    assert 'createPlaylist' in create_url
    assert len(create_kwargs['data']['songId']) == 80
    update_url, update_kwargs = (
        mock_post.call_args_list[1][0][0],
        mock_post.call_args_list[1][1],
    )
    assert 'updatePlaylist' in update_url
    assert update_kwargs['params']['playlistId'] == 'pl-big'
    assert len(update_kwargs['data']['songIdToAdd']) == 70


def test_get_playlist_songs_handles_a_single_entry(monkeypatch):
    client = NavidromeClient({})
    monkeypatch.setattr(
        client,
        '_request',
        lambda *_args, **_kwargs: {
            'playlist': {'entry': {'id': 'song-1', 'title': 'First'}}
        },
    )

    assert client.get_playlist_songs('playlist-1') == [
        {'id': 'song-1', 'title': 'First'}
    ]


def _rating_client(handler):
    client = NavidromeClient({
        'url': 'https://navidrome.test',
        'username': 'u',
        'password': 'p',
    })
    client._request = handler  # type: ignore[method-assign]
    return client


def test_artists_flattens_the_index():
    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'getArtists'
        return {
            'artists': {
                'index': [
                    {'name': 'A', 'artist': [{'id': 'a1', 'name': 'Abba'}]},
                    {
                        'name': 'B',
                        'artist': [
                            {'id': 'b1', 'name': 'Beck'},
                            {'id': 'b2', 'name': 'Bjork'},
                        ],
                    },
                ]
            }
        }

    assert _rating_client(fake_request).artists() == [
        {'id': 'a1', 'name': 'Abba'},
        {'id': 'b1', 'name': 'Beck'},
        {'id': 'b2', 'name': 'Bjork'},
    ]


def test_artist_albums_reads_song_counts():
    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'getArtist'
        assert extra == {'id': 'a1'}
        return {
            'artist': {
                'album': [
                    {'id': 'al1', 'name': 'One', 'songCount': 10},
                    {'id': 'al2', 'name': 'Two'},
                ]
            }
        }

    assert _rating_client(fake_request).artist_albums('a1') == [
        {'id': 'al1', 'name': 'One', 'song_count': 10},
        {'id': 'al2', 'name': 'Two', 'song_count': 0},
    ]


def test_album_reads_rating_and_starred():
    def fake_request(endpoint, extra=None, **kwargs):
        assert endpoint == 'getAlbum'
        assert extra == {'id': 'al1'}
        return {
            'album': {
                'id': 'al1',
                'name': 'One',
                'artist': 'Abba',
                'song': [
                    {
                        'id': 's1',
                        'title': 'Rated',
                        'userRating': 4,
                        'starred': '2026-01-02T03:04:05Z',
                        'artist': 'Abba',
                        'duration': 215,
                    },
                    {
                        'id': 's2',
                        'title': 'Plain',
                        'artist': 'Björn',
                        'duration': 'abc',
                    },
                ],
            }
        }

    album = _rating_client(fake_request).album('al1')
    assert album['name'] == 'One'
    assert album['artist'] == 'Abba'
    assert album['songs'] == [
        {
            'id': 's1',
            'title': 'Rated',
            'artist': 'Abba',
            'duration': 215,
            'starred': True,
            'rating': 4,
        },
        {
            'id': 's2',
            'title': 'Plain',
            'artist': 'Björn',
            'duration': 0,
            'starred': False,
            'rating': 0,
        },
    ]


def test_set_rating_sends_id_and_rating():
    calls = []

    def fake_request(endpoint, extra=None, **kwargs):
        calls.append((endpoint, extra))
        return {}

    client = _rating_client(fake_request)
    client.set_rating('s1', 3)
    client.set_rating('s1', 9)
    client.set_rating('s1', -2)
    assert calls == [
        ('setRating', {'id': 's1', 'rating': 3}),
        ('setRating', {'id': 's1', 'rating': 5}),
        ('setRating', {'id': 's1', 'rating': 0}),
    ]


def test_single_entries_and_empty_library():
    def one_artist(endpoint, extra=None, **kwargs):
        return {
            'artists': {
                'index': {'name': 'A', 'artist': {'id': 'a1', 'name': 'Abba'}}
            }
        }

    assert _rating_client(one_artist).artists() == [
        {'id': 'a1', 'name': 'Abba'}
    ]
    assert _rating_client(lambda *a, **k: {'artists': {}}).artists() == []

    def bare_album(endpoint, extra=None, **kwargs):
        return {'album': {'id': 'al1', 'name': 'One', 'artist': 'Abba'}}

    assert _rating_client(bare_album).album('al1')['songs'] == []

    def one_song(endpoint, extra=None, **kwargs):
        return {'album': {'id': 'al1', 'song': {'id': 's1', 'title': 'T'}}}

    album = _rating_client(one_song).album('al1')
    assert not album['name']
    assert album['songs'] == [
        {
            'id': 's1',
            'title': 'T',
            'artist': '',
            'duration': 0,
            'starred': False,
            'rating': 0,
        }
    ]


# ── Hold scans while someone is listening ─────────────────────────────────


class _ListeningClient:
    """A client whose now-playing list the test controls."""

    def __init__(self, playing):
        self.playing = playing
        self.scans = []

    def now_playing(self):
        if isinstance(self.playing, Exception):
            raise self.playing
        return self.playing

    def start_scan(self, *, full=False):
        self.scans.append(full)

    @staticmethod
    def wait_scan_complete(_seconds):
        return True


class _NoThread:
    """Stands in for the background thread: the test runs the checks."""

    def __init__(self, *_args, **_kwargs):
        pass

    def start(self):
        pass

    @staticmethod
    def is_alive():
        return False


@pytest.fixture
def held(monkeypatch):
    idle = navidrome.IdleScan()
    monkeypatch.setattr(navidrome, 'idle_scan', idle)
    monkeypatch.setattr(navidrome.threading, 'Thread', _NoThread)
    return idle


def test_scan_is_held_while_someone_listens(held):
    client = _ListeningClient([{'username': 'me', 'title': 'Song'}])
    cfg = {'scan_when_idle': True, 'scan_full': False}

    assert navidrome._trigger_library_scan(client, cfg, 10) is False
    assert client.scans == []
    assert held.pending

    # Still playing: still held.
    assert held.run_once() is True
    client.playing = []
    assert held.run_once() is False
    assert client.scans == [False]


@pytest.mark.parametrize(
    ('cfg', 'playing'),
    [
        ({'scan_when_idle': False}, [{'title': 'Song'}]),
        ({'scan_when_idle': True}, []),
        # A failed check never holds a scan.
        ({'scan_when_idle': True}, RuntimeError('down')),
    ],
)
def test_scan_runs_at_once_when_off_or_nobody_listens(held, cfg, playing):
    client = _ListeningClient(playing)
    cfg = {**navidrome._effective_navidrome_settings({}), **cfg}

    assert navidrome._trigger_library_scan(client, cfg, 10) is True
    assert client.scans == [False]
    assert not held.pending


def test_held_scans_merge_into_one_full_if_any_asked(held):
    client = _ListeningClient([{'title': 'Song'}])
    held.request(client, full=False)
    held.request(client, full=True)
    client.playing = []

    held.run_once()

    assert client.scans == [True]


def test_now_playing_reads_one_or_many_entries(monkeypatch):
    client = navidrome.NavidromeClient({
        'url': 'http://nd',
        'username': 'u',
        'password': 'p',
    })
    replies = iter([
        {'nowPlaying': {'entry': {'title': 'One'}}},
        {'nowPlaying': {'entry': [{'title': 'A'}, {'title': 'B'}]}},
        {'nowPlaying': {}},
    ])
    monkeypatch.setattr(client, '_request', lambda *_a, **_k: next(replies))

    assert [e['title'] for e in client.now_playing()] == ['One']
    assert len(client.now_playing()) == 2
    assert client.now_playing() == []
