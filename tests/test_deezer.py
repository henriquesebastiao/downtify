"""Tests for the Deezer artist-photo search and bio/social/related-artist
helpers (no network)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from downtify.metadata import deezer
from downtify.metadata.deezer import (
    exact_artist_picture,
    fetch_artist_full,
    fetch_chart,
    resolve_artist_id,
    search_artist,
)


def _mock_response(payload):
    resp = MagicMock()
    resp.raise_for_status = lambda: None
    resp.json = lambda: payload
    return resp


def test_search_artist_maps_picture_xl():
    payload = {
        'data': [
            {
                'name': 'TestArtist',
                'picture_xl': 'https://example.com/xl.jpg',
                'picture_big': 'https://example.com/big.jpg',
                'link': 'https://www.deezer.com/artist/1',
            },
        ],
    }
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(payload),
    ):
        results = search_artist('TestArtist')
    assert results == [
        {
            'source': 'deezer',
            'name': 'TestArtist',
            'image_url': 'https://example.com/xl.jpg',
            'url': 'https://www.deezer.com/artist/1',
        }
    ]


def test_search_artist_falls_back_to_smaller_pictures():
    payload = {
        'data': [
            {
                'name': 'TestArtist',
                'picture_medium': 'https://example.com/medium.jpg',
            },
        ],
    }
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(payload),
    ):
        results = search_artist('TestArtist')
    assert results[0]['image_url'] == 'https://example.com/medium.jpg'


def test_search_artist_skips_rows_without_image():
    payload = {'data': [{'name': 'NoPhotoArtist'}]}
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(payload),
    ):
        assert search_artist('NoPhotoArtist') == []


def test_search_artist_empty_query_returns_empty_without_request():
    with patch('downtify.metadata.deezer.httpx.get') as mock_get:
        assert search_artist('   ') == []
    mock_get.assert_not_called()


def test_search_artist_request_failure_returns_empty():
    with patch(
        'downtify.metadata.deezer.httpx.get', side_effect=Exception('boom')
    ):
        assert search_artist('TestArtist') == []


# ── fetch_chart ──────────────────────────────────────────────────────────


_CHART_PAYLOAD = {
    'tracks': {
        'data': [
            {
                'id': 111,
                'title': 'Chart Track',
                'link': 'https://www.deezer.com/track/111',
                'duration': 200,
                'explicit_lyrics': True,
                'preview': 'https://cdnt-preview.dzcdn.net/api/1/track111.mp3',
                'artist': {'id': 1, 'name': 'Main Artist'},
                'album': {
                    'title': 'Chart Album',
                    'cover_xl': 'https://example.com/album-xl.jpg',
                    'cover_big': 'https://example.com/album-big.jpg',
                },
                'contributors': [
                    {'name': 'Main Artist'},
                    {'name': 'Featured Artist'},
                ],
            },
            # Missing an id: skipped rather than crashing the whole chart.
            {'title': 'No id', 'artist': {'name': 'Nobody'}},
        ],
    },
    'albums': {
        'data': [
            {
                'id': 222,
                'title': 'Chart Album',
                'link': 'https://www.deezer.com/album/222',
                'cover_xl': 'https://example.com/album2-xl.jpg',
                'artist': {'name': 'Album Artist'},
            },
        ],
    },
    'artists': {
        'data': [
            {
                'id': 333,
                'name': 'Chart Artist',
                'link': 'https://www.deezer.com/artist/333',
                'picture_xl': 'https://example.com/artist-xl.jpg',
            },
            {
                'id': 444,
                'name': 'No Photo Artist',
                'link': 'https://www.deezer.com/artist/444',
                'picture_xl': (
                    'https://e-cdns-images.dzcdn.net/images/artist/'
                    'd41d8cd98f00b204e9800998ecf8427e/250x250.jpg'
                ),
            },
        ],
    },
    'playlists': {
        'data': [
            {
                'id': 555,
                'title': 'Chart Playlist',
                'link': 'https://www.deezer.com/playlist/555',
                'picture_xl': 'https://example.com/playlist-xl.jpg',
                'user': {'name': 'Editor Deezer'},
            },
        ],
    },
}


def test_fetch_chart_maps_every_section():
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(_CHART_PAYLOAD),
    ):
        chart = fetch_chart()

    assert chart['tracks'] == [
        {
            'song_id': 'deezer-111',
            'name': 'Chart Track',
            'artists': ['Main Artist', 'Featured Artist'],
            'album_name': 'Chart Album',
            'cover_url': 'https://example.com/album-xl.jpg',
            'duration': 200,
            'url': 'https://www.deezer.com/track/111',
            'preview_url': 'https://cdnt-preview.dzcdn.net/api/1/track111.mp3',
            'explicit': True,
            'year': '',
            'release_date': '',
            'source': 'deezer',
        }
    ]
    assert chart['albums'] == [
        {
            'album_id': '222',
            'name': 'Chart Album',
            'artist': 'Album Artist',
            'cover_url': 'https://example.com/album2-xl.jpg',
            'url': 'https://www.deezer.com/album/222',
            'source': 'deezer',
        }
    ]
    # The placeholder-picture artist keeps its id/name/url but no cover_url.
    assert chart['artists'] == [
        {
            'artist_id': '333',
            'name': 'Chart Artist',
            'cover_url': 'https://example.com/artist-xl.jpg',
            'url': 'https://www.deezer.com/artist/333',
            'source': 'deezer',
        },
        {
            'artist_id': '444',
            'name': 'No Photo Artist',
            'cover_url': '',
            'url': 'https://www.deezer.com/artist/444',
            'source': 'deezer',
        },
    ]
    assert chart['playlists'] == [
        {
            'playlist_id': '555',
            'name': 'Chart Playlist',
            'owner': 'Editor Deezer',
            'cover_url': 'https://example.com/playlist-xl.jpg',
            'url': 'https://www.deezer.com/playlist/555',
            'source': 'deezer',
        }
    ]


def test_fetch_chart_track_without_preview_has_empty_preview_url():
    payload = {
        'tracks': {
            'data': [
                {
                    'id': 111,
                    'title': 'No Preview',
                    'artist': {'name': 'Someone'},
                }
            ]
        },
        'albums': {},
        'artists': {},
        'playlists': {},
    }
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(payload),
    ):
        chart = fetch_chart()
    assert not chart['tracks'][0]['preview_url']


def test_fetch_chart_raises_on_request_failure():
    with patch(
        'downtify.metadata.deezer.httpx.get', side_effect=Exception('boom')
    ):
        with pytest.raises(ValueError, match='Could not reach Deezer'):
            fetch_chart()


def test_fetch_chart_raises_on_reported_error():
    payload = {'error': {'code': 4, 'message': 'Quota limit exceeded'}}
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(payload),
    ):
        with pytest.raises(ValueError, match='Deezer refused'):
            fetch_chart()


def test_fetch_chart_clamps_limit():
    captured = {}

    def fake_get(url, params=None, timeout=None):
        captured['limit'] = params['limit']
        return _mock_response({
            'tracks': {},
            'albums': {},
            'artists': {},
            'playlists': {},
        })

    with patch('downtify.metadata.deezer.httpx.get', side_effect=fake_get):
        fetch_chart(limit=999)
    assert captured['limit'] == 50


# ── resolve_artist_id ────────────────────────────────────────────────────


def test_resolve_artist_id_matches_case_insensitively():
    payload = {
        'data': [
            {'id': 111, 'name': 'Some Other Band'},
            {'id': 35, 'name': 'avril lavigne'},
        ]
    }
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(payload),
    ):
        assert resolve_artist_id('Avril Lavigne') == '35'


def test_resolve_artist_id_no_exact_match_returns_none():
    payload = {'data': [{'id': 111, 'name': 'Someone Else'}]}
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response(payload),
    ):
        assert resolve_artist_id('Avril Lavigne') is None


def test_resolve_artist_id_empty_name_returns_none_without_request():
    with patch('downtify.metadata.deezer.httpx.get') as mock_get:
        assert resolve_artist_id('   ') is None
    mock_get.assert_not_called()


def test_resolve_artist_id_request_failure_returns_none():
    with patch(
        'downtify.metadata.deezer.httpx.get', side_effect=Exception('boom')
    ):
        assert resolve_artist_id('Avril Lavigne') is None


# ── fetch_artist_full ────────────────────────────────────────────────────


def test_fetch_artist_full_parses_bio_social_and_related():
    auth_resp = _mock_response({'jwt': 'token123'})
    graphql_payload = {
        'data': {
            'artist': {
                'bio': {'full': '<p>Hello</p>'},
                'social': {
                    'twitter': 'https://twitter.com/x',
                    'facebook': '',
                    'website': '',
                    'instagram': '',
                },
                'relatedArtists': {
                    'edges': [
                        {'node': {'name': 'Simple Plan'}},
                        {'node': {'name': 'Paramore'}},
                    ]
                },
            }
        },
        'errors': [
            {'message': 'Unlogged token does not allow access to this field'}
        ],
    }
    with (
        patch('downtify.metadata.deezer.httpx.get', return_value=auth_resp),
        patch(
            'downtify.metadata.deezer.httpx.post',
            return_value=_mock_response(graphql_payload),
        ) as mock_post,
    ):
        result = fetch_artist_full('35', 'pt-BR')
    assert result == {
        'bio_html': '<p>Hello</p>',
        'social': {
            'twitter': 'https://twitter.com/x',
            'facebook': '',
            'website': '',
            'instagram': '',
        },
        'related_artist_names': ['Simple Plan', 'Paramore'],
    }
    call_kwargs = mock_post.call_args.kwargs
    assert call_kwargs['headers']['Authorization'] == 'Bearer token123'
    assert call_kwargs['headers']['Accept-Language'] == 'pt-BR'
    assert call_kwargs['json']['variables']['artistId'] == '35'


def test_fetch_artist_full_missing_token_raises():
    with patch(
        'downtify.metadata.deezer.httpx.get', return_value=_mock_response({})
    ):
        with pytest.raises(ValueError, match='Could not fetch'):
            fetch_artist_full('35', 'en')


def test_fetch_artist_full_request_failure_raises():
    with patch(
        'downtify.metadata.deezer.httpx.get', side_effect=Exception('boom')
    ):
        with pytest.raises(ValueError, match='Could not fetch'):
            fetch_artist_full('35', 'en')


# ── placeholder pictures and namesakes (the "Survivor" case) ───────────

_CDN = 'https://cdn-images.dzcdn.net/images/artist'
_EMPTY_HASH = 'd41d8cd98f00b204e9800998ecf8427e'


def _row(artist_id, name, fans, picture_hash):
    """A search row shaped like the real API's, all four sizes included."""

    return {
        'id': artist_id,
        'name': name,
        'nb_fan': fans,
        'link': f'https://www.deezer.com/artist/{artist_id}',
        'picture_small': f'{_CDN}/{picture_hash}/56x56-000000-80-0-0.jpg',
        'picture_medium': f'{_CDN}/{picture_hash}/250x250-000000-80-0-0.jpg',
        'picture_big': f'{_CDN}/{picture_hash}/500x500-000000-80-0-0.jpg',
        'picture_xl': f'{_CDN}/{picture_hash}/1000x1000-000000-80-0-0.jpg',
    }


# Real shape of Deezer's answer for "Survivor": an unknown namesake with
# only the placeholder listed BEFORE the real band.
_SURVIVOR = [
    _row(12593709, 'Survivor', 34, _EMPTY_HASH),
    _row(39, 'Survivor', 261382, '120fb04f94eca09d46b10bc661eb3044'),
    _row(288356791, 'Survivor', 2, '598a59731b3352ecd083f197911c9193'),
]


def _serve(rows):
    resp = MagicMock()
    resp.raise_for_status = lambda: None
    resp.json.return_value = {'data': rows}
    return patch('downtify.metadata.deezer.httpx.get', return_value=resp)


def test_resolve_artist_id_prefers_the_most_popular_namesake():
    with _serve(_SURVIVOR):
        assert resolve_artist_id('Survivor') == '39'


def test_resolve_artist_id_a_missing_fan_count_counts_as_zero():
    rows = [
        {**_row(1, 'Band', 0, 'a' * 32), 'nb_fan': None},
        _row(2, 'Band', 5, 'b' * 32),
    ]
    with _serve(rows):
        assert resolve_artist_id('Band') == '2'


def test_resolve_artist_id_ties_keep_the_first_result():
    rows = [_row(1, 'Band', 9, 'a' * 32), _row(2, 'Band', 9, 'b' * 32)]
    with _serve(rows):
        assert resolve_artist_id('Band') == '1'


def test_exact_artist_picture_picks_the_real_band_not_the_placeholder():
    with _serve(_SURVIVOR):
        url = exact_artist_picture('Survivor')
    assert (
        url
        == f'{_CDN}/120fb04f94eca09d46b10bc661eb3044/250x250-000000-80-0-0.jpg'
    )


def test_exact_artist_picture_is_none_when_the_artist_only_has_a_placeholder():
    with _serve([_row(12593709, 'Survivor', 34, _EMPTY_HASH)]):
        assert exact_artist_picture('Survivor') is None


def test_exact_artist_picture_never_swaps_in_a_lesser_namesakes_face():
    # The most popular "Band" has no photo; a fanless namesake does. The
    # namesake's face must not be shown under the real artist's name.
    rows = [
        _row(1, 'Band', 100000, _EMPTY_HASH),
        _row(2, 'Band', 3, 'c' * 32),
    ]
    with _serve(rows):
        assert exact_artist_picture('Band') is None


def test_exact_artist_picture_placeholder_is_recognised_at_any_size():
    row = _row(1, 'Band', 10, _EMPTY_HASH)
    row['picture_xl'] = ''
    row['picture_big'] = ''
    with _serve([row]):
        assert exact_artist_picture('Band') is None


def test_search_artist_leaves_out_placeholder_only_artists():
    with _serve(_SURVIVOR):
        results = search_artist('Survivor')
    assert [r['url'] for r in results] == [
        'https://www.deezer.com/artist/39',
        'https://www.deezer.com/artist/288356791',
    ]
    assert all(_EMPTY_HASH not in r['image_url'] for r in results)


# ── names as the disk keeps them ───────────────────────────────────────


def test_resolve_artist_id_finds_the_artist_by_the_name_the_disk_kept():
    rows = [_row(115, 'AC/DC', 5000, 'a' * 32)]
    with _serve(rows):
        assert resolve_artist_id('ACDC') == '115'


def test_exact_artist_picture_finds_the_artist_by_the_name_the_disk_kept():
    rows = [_row(115, 'AC/DC', 5000, 'a' * 32)]
    with _serve(rows):
        assert exact_artist_picture('ACDC') == (
            f'{_CDN}/{"a" * 32}/250x250-000000-80-0-0.jpg'
        )


def test_the_most_popular_namesake_wins_across_spellings():
    rows = [_row(1, 'ACDC', 10, 'b' * 32), _row(115, 'AC/DC', 9000, 'a' * 32)]
    with _serve(rows):
        assert resolve_artist_id('AC/DC') == '115'


def test_a_different_artist_is_not_matched_by_the_disk_name():
    with _serve([_row(2, 'ACDC Tribute', 1, 'c' * 32)]):
        assert resolve_artist_id('AC/DC') is None


@pytest.mark.parametrize('name', ['???', '///', '  '])
def test_a_name_with_nothing_left_makes_no_request(name):
    with _serve([]) as get:
        assert resolve_artist_id(name) is None
        assert exact_artist_picture(name) is None
    get.assert_not_called()


def test_exact_artist_picture_raises_when_deezer_cant_be_reached():
    """Not 'no photo': a caller mustn't remember an outage as a miss."""

    with (
        patch(
            'downtify.metadata.deezer.httpx.get',
            side_effect=Exception('network down'),
        ),
        pytest.raises(ValueError, match='Could not reach Deezer'),
    ):
        exact_artist_picture('Paramore')


_QUOTA_ANSWER = {
    'error': {
        'type': 'Exception',
        'message': 'Quota limit exceeded',
        'code': 4,
    }
}


def _ok_response(payload):
    request = httpx.Request('GET', 'https://api.deezer.com/search/artist')
    return httpx.Response(200, json=payload, request=request)


def test_exact_artist_picture_raises_when_deezer_reports_its_quota():
    """Over 50 requests per 5 s Deezer answers HTTP 200 with an ``error``
    object and no ``data`` - not "no such artist"."""

    with (
        patch(
            'downtify.metadata.deezer.httpx.get',
            return_value=_ok_response(_QUOTA_ANSWER),
        ),
        pytest.raises(ValueError, match='refused'),
    ):
        exact_artist_picture('Foo Fighters')


def test_resolve_artist_id_and_search_artist_do_not_take_the_quota_for_no_match():
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_ok_response(_QUOTA_ANSWER),
    ):
        assert resolve_artist_id('Foo Fighters') is None
        assert search_artist('Foo Fighters') == []


def test_a_search_answer_that_is_not_an_object_counts_as_a_failure():
    with (
        patch(
            'downtify.metadata.deezer.httpx.get',
            return_value=_ok_response([1, 2]),
        ),
        pytest.raises(ValueError, match='unexpected'),
    ):
        exact_artist_picture('Foo Fighters')


def test_exact_artist_picture_raises_on_a_refusal_such_as_a_rate_limit():
    request = httpx.Request('GET', 'https://api.deezer.com/search/artist')
    response = httpx.Response(429, request=request)
    with (
        patch('downtify.metadata.deezer.httpx.get', return_value=response),
        pytest.raises(ValueError, match='Could not reach Deezer'),
    ):
        exact_artist_picture('Paramore')


# ── _get_json ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('error', 'code'),
    [
        ({'type': 'DataException', 'code': 800}, 800),
        ({'type': 'Exception', 'code': 4}, 4),
        ({'type': 'Exception'}, 0),
        ({'type': 'Exception', 'code': 'x'}, 0),
        ('refused', 0),
    ],
)
def test_get_json_refusal_carries_the_code(error, code):
    with patch(
        'downtify.metadata.deezer.httpx.get',
        return_value=_mock_response({'error': error}),
    ):
        with pytest.raises(deezer.DeezerRefused) as exc:
            deezer._get_json('https://api.deezer.com/album/1')
    assert exc.value.code == code
    assert isinstance(exc.value, ValueError)
    assert str(exc.value) == 'Deezer refused the request'


def test_get_json_transport_failure_is_a_plain_value_error():
    with patch(
        'downtify.metadata.deezer.httpx.get', side_effect=Exception('boom')
    ):
        with pytest.raises(ValueError, match='reach Deezer') as exc:
            deezer._get_json('https://api.deezer.com/album/1')
    assert not isinstance(exc.value, deezer.DeezerRefused)
