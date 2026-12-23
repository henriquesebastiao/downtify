"""Apple Music's catalogue, asked in Deezer's place (no network)."""

from __future__ import annotations

import httpx
import pytest

from downtify.metadata import apple_catalogue, apple_music


def artists(*names):
    return {
        'data': [
            {'id': str(n), 'attributes': {'name': name}}
            for n, name in enumerate(names, start=1)
        ]
    }


def song(number, name, by, seconds, isrc='', **attributes):
    return {
        'id': str(number),
        'type': 'songs',
        'attributes': {
            'name': name,
            'artistName': ' & '.join(by),
            'albumName': 'Aashiqui 2 (Original Motion Picture Soundtrack)',
            'durationInMillis': seconds * 1000,
            'isrc': isrc,
            'releaseDate': '2013-04-08',
            'trackNumber': 1,
            'url': f'https://music.apple.com/us/album/x/9?i={number}',
            'previews': [{'url': f'https://audio.example/{number}.m4a'}],
            'artwork': {
                'url': 'https://img.example/{w}x{h}bb.jpg',
                'width': 3000,
            },
            **attributes,
        },
        'relationships': {'artists': artists(*by)},
    }


def album(number, name, by, songs, following='', **attributes):
    tracks = {'data': songs}
    if following:
        tracks['next'] = following
    return {
        'id': str(number),
        'type': 'albums',
        'attributes': {
            'name': name,
            'artistName': ' & '.join(by),
            'releaseDate': '2013-04-08',
            'url': f'https://music.apple.com/us/album/x/{number}',
            'artwork': {
                'url': 'https://img.example/{w}x{h}bb.jpg',
                'width': 600,
            },
            **attributes,
        },
        'relationships': {'artists': artists(*by), 'tracks': tracks},
    }


class Apple:
    """Answers in order (the last one again and again); what was asked."""

    def __init__(self, monkeypatch, *answers):
        self.answers = list(answers)
        self.asked: list[tuple[str, dict]] = []
        self.slept: list[float] = []
        monkeypatch.setattr(apple_catalogue, '_ask', self.ask)
        monkeypatch.setattr(apple_catalogue.time, 'sleep', self.slept.append)

    def ask(self, url, params):
        self.asked.append((url, params))
        answer = (
            self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        )
        if isinstance(answer, Exception):
            raise answer
        status, payload = (
            answer if isinstance(answer, tuple) else (200, answer)
        )
        return httpx.Response(
            status, json=payload, request=httpx.Request('GET', url)
        )


def results(kind, *rows):
    return {'results': {kind: {'data': list(rows)}}}


TUM_HI_HO = song(
    1, 'Tum Hi Ho', ['Mithoon', 'Arijit Singh'], 262, 'INS181303031'
)


def test_a_song_in_downtifys_shape(monkeypatch):
    apple = Apple(monkeypatch, results('songs', TUM_HI_HO))

    (found,) = apple_catalogue.search_songs('Arijit Singh', 'Tum Hi Ho')

    assert found['song_id'] == 'applemusic-1'
    assert found['artists'] == ['Mithoon', 'Arijit Singh']
    assert found['duration'] == 262
    assert found['isrc'] == 'INS181303031'
    assert found['release_date'] == '2013-04-08'
    assert found['year'] == '2013'
    assert found['preview_url'] == 'https://audio.example/1.m4a'
    # Nothing of Apple Music's can be downloaded: YouTube is searched.
    assert found['source'] == 'applemusic'
    assert found['download_by_metadata'] is True
    url, params = apple.asked[0]
    assert url == ('https://amp-api-edge.music.apple.com/v1/catalog/us/search')
    assert params['term'] == 'Arijit Singh Tum Hi Ho'


def test_hindi_titles(monkeypatch):
    Apple(
        monkeypatch,
        results('songs', song(1, 'तुम ही हो', ['अरिजीत सिंह'], 262)),
    )
    assert apple_catalogue.find_track('तुम ही हो', 'अरिजीत सिंह')
    assert apple_catalogue.find_track('तुम', 'अरिजीत सिंह') is None


def test_an_albums_editions_come_with_their_tracks(monkeypatch):
    film = 'Aashiqui 2 (Original Motion Picture Soundtrack)'
    apple = Apple(
        monkeypatch,
        results(
            'albums',
            album(
                9,
                film,
                ['Mithoon', 'Ankit Tiwari'],
                [
                    song(1, 'Tum Hi Ho', ['Mithoon', 'Arijit Singh'], 262),
                    {**song(5, 'Video', ['Mithoon'], 262), 'type': 'x'},
                    song(2, 'Sunn Raha Hai', ['Ankit Tiwari'], 390),
                ],
            ),
            album(8, 'Aashiqui 2 Mashup', ['Mithoon'], [TUM_HI_HO]),
            album(7, film, ['Cover Band'], [TUM_HI_HO]),
        ),
    )

    (found,) = apple_catalogue.search_albums_by('Ankit Tiwari', film)

    assert (found['album_id'], found['name']) == ('9', film)
    assert found['artist'] == 'Mithoon & Ankit Tiwari'
    assert found['cover_url'] == 'https://img.example/600x600bb.jpg'
    first, second = found['tracks']
    assert first['artists'] == ['Mithoon', 'Arijit Singh']
    assert (second['name'], second['track_number']) == ('Sunn Raha Hai', 2)
    assert second['album_track_total'] == 2
    assert second['album_artist'] == 'Mithoon'
    assert len(apple.asked) == 1


def test_a_long_album_is_read_to_its_end(monkeypatch):
    more = '/v1/catalog/us/albums/9/tracks?offset=1'
    apple = Apple(
        monkeypatch,
        results(
            'albums',
            album(
                9,
                'Live',
                ['Air'],
                [song(1, 'One', ['Air'], 9)],
                following=more,
            ),
        ),
        {'data': [song(2, 'Two', ['Air'], 9)]},
    )

    (found,) = apple_catalogue.search_albums_by('Air', 'Live')

    assert [t['name'] for t in found['tracks']] == ['One', 'Two']
    assert apple.asked[1][0] == f'https://amp-api.music.apple.com{more}'


@pytest.mark.parametrize(
    ('title', 'attributes', 'name', 'kind'),
    [
        ('Roads - Single', {'isSingle': True}, 'Roads', 'Single'),
        ('Roads - EP', {}, 'Roads', 'EP'),
        ('Roads', {'isSingle': True}, 'Roads', 'Single'),
        ('Roads', {}, 'Roads', 'Album'),
    ],
)
def test_what_kind_of_release(monkeypatch, title, attributes, name, kind):
    Apple(
        monkeypatch,
        results('albums', album(9, title, ['Air'], [TUM_HI_HO], **attributes)),
    )
    (found,) = apple_catalogue.search_albums_by('Air', 'Roads')
    assert (found['name'], found['release_type']) == (name, kind)


def test_a_preview_is_the_same_song_closest_in_length(monkeypatch):
    Apple(
        monkeypatch,
        results(
            'songs',
            song(1, 'Roads', ['Portishead'], 200),
            song(2, 'Roads', ['Portishead'], 304),
            song(3, 'Roads (Live)', ['Portishead'], 350),
            song(4, 'Roads', ['Cover Band'], 305),
        ),
    )
    find = apple_catalogue.find_track_preview
    assert find('Portishead', 'Roads', 305) == 'https://audio.example/2.m4a'
    assert not find('Portishead', 'Glory Box', 305)
    assert not find('', 'Roads')


def test_too_many_requests_are_waited_out(monkeypatch):
    busy = (429, {})
    apple = Apple(monkeypatch, busy, busy, results('songs', TUM_HI_HO))
    assert apple_catalogue.search_songs('Arijit Singh', 'Tum Hi Ho')
    assert apple.slept == list(apple_catalogue._RETRY_WAITS)


def test_a_refused_token_is_read_again(monkeypatch):
    apple_music._token_cache.update(token='old', exp=9e9)
    Apple(monkeypatch, (401, {}), results('songs', TUM_HI_HO))
    assert apple_catalogue.search_songs('Arijit Singh', 'Tum Hi Ho')
    assert not apple_music._token_cache['token']


@pytest.mark.parametrize(
    'answer', [(429, {}), (500, {}), httpx.ConnectError('offline'), []]
)
def test_no_answer_is_an_error_not_nothing(monkeypatch, answer):
    Apple(monkeypatch, answer)
    for ask in (
        apple_catalogue.search_songs,
        apple_catalogue.search_albums_by,
        apple_catalogue.find_track_preview,
    ):
        with pytest.raises(ValueError, match='Apple Music'):
            ask('Air', 'Roads')
    assert apple_catalogue.find_track('Roads', 'Air') is None


def test_the_next_page_is_really_the_next_one(monkeypatch):
    # Through httpx itself: its ``params=`` drops the link's own offset,
    # and the first page would be read for ever.
    first = album('1', 'Long', 'A', [song(1, 'One', 'A', 200)])
    first['relationships']['tracks']['next'] = '/v1/albums/1/tracks?offset=1'
    asked = []

    def get(url, **_kwargs):
        asked.append(str(url))
        body = (
            {'data': [song(2, 'Two', 'A', 200)]}
            if 'offset=1' in str(url)
            else results('albums', first)
        )
        return httpx.Response(
            200, json=body, request=httpx.Request('GET', url)
        )

    monkeypatch.setattr(apple_catalogue.httpx, 'get', get)
    monkeypatch.setattr(apple_catalogue._pace, 'wait', lambda: None)
    monkeypatch.setattr(
        apple_catalogue.apple_music, '_current_token', lambda: 'test'
    )

    (found,) = apple_catalogue.search_albums_by('A', 'Long')

    assert [t['name'] for t in found['tracks']] == ['One', 'Two']
    assert len(asked) == 2
    assert 'include=artists' in asked[1]
