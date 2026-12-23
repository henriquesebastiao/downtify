"""Discover, the Finder and Charts once Deezer closed its public API."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from downtify.discovery import (
    artist_photo_proxy,
    catalogue_fallback,
    discover,
)
from downtify.metadata import deezer, deezer_access
from downtify.sources import providers
from downtify.web.routes import discover as discover_routes
from downtify.web.routes import search as search_routes

AIR = 'UCairairairairairairair1'
BLUR = 'UCblurblurblurblurblur01'
ALBUM = 'MPREb_moonsafari1'


def thumbs(name):
    return [{'url': f'https://yt3.googleusercontent.com/{name}=w60-h60'}]


def song_row(title='La Femme', video='abcdefghijk', artist='Air'):
    return {
        'videoId': video,
        'title': title,
        'artists': [{'name': artist, 'id': AIR}],
        'album': {'name': 'Moon Safari', 'id': ALBUM},
        'duration_seconds': 200,
        'thumbnails': thumbs('song'),
    }


def album_row(title='Moon Safari', artist='Air', browse_id=ALBUM):
    return {
        'browseId': browse_id,
        'title': title,
        'type': 'Album',
        'year': '1998',
        'artists': [{'name': artist, 'id': AIR}],
        'thumbnails': thumbs('album'),
    }


class FakeYtm:
    """The few ytmusicapi calls the module makes."""

    def __init__(self):
        self.searches = []

    def search(self, query, filter, limit):  # noqa: A002
        self.searches.append((query, filter))
        return {
            'songs': [song_row()],
            'albums': [album_row()],
            'artists': [
                {'browseId': BLUR, 'artist': 'Airbourne'},
                {
                    'browseId': AIR,
                    'artist': 'Air',
                    'thumbnails': thumbs('air'),
                },
            ],
        }[filter]

    @staticmethod
    def get_artist(channel_id):
        return {
            'name': 'Air',
            'description': 'A French duo.',
            'subscribers': '1.07M',
            'thumbnails': thumbs('air'),
            'songs': {'results': [song_row()]},
            'albums': {
                'results': [
                    {'browseId': ALBUM, 'title': 'Moon Safari', 'year': '1998'}
                ]
            },
            'singles': {
                'results': [
                    {
                        'browseId': 'MPREb_newsingle1',
                        'title': 'New One',
                        'year': '2026',
                    }
                ]
            },
            'related': {
                'results': [
                    {
                        'browseId': BLUR,
                        'title': 'Blur',
                        'thumbnails': thumbs('blur'),
                    }
                ]
            },
        }

    @staticmethod
    def get_charts(country='ZZ'):
        return {
            'artists': [{'browseId': AIR, 'title': 'Air'}],
            'videos': [{'playlistId': 'PLtop', 'title': 'Top songs'}],
        }


@pytest.fixture
def ytm(monkeypatch):
    fake = FakeYtm()
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    catalogue_fallback._chart_cache.clear()
    yield fake
    catalogue_fallback._chart_cache.clear()


@pytest.fixture
def down(monkeypatch):
    class Down:
        def __getattr__(self, name):
            raise OSError('offline')

    monkeypatch.setattr(providers, '_ytm', Down)
    catalogue_fallback._chart_cache.clear()


@pytest.fixture
def closed():
    deezer_access.note_shut()
    deezer_access.note_shut()
    assert deezer_access.closed()


@pytest.fixture
def store(tmp_path):
    return discover.DiscoverStore(tmp_path / 'discover.db')


# ── Whose id ────────────────────────────────────────────────────────────


def test_an_id_says_whose_it_is():
    assert catalogue_fallback.is_youtube_artist(AIR)
    assert catalogue_fallback.is_youtube_album(ALBUM)
    for value in ('664', '', None, 'UC../x', ALBUM):
        assert not catalogue_fallback.is_youtube_artist(value)
    for value in ('664', '', None, 'MPREb_/x', AIR):
        assert not catalogue_fallback.is_youtube_album(value)


def test_only_a_closed_deezer_is_replaced():
    assert catalogue_fallback.or_fallback(lambda: 1, lambda: 2) == 1

    def shut():
        raise deezer_access.DeezerClosed()

    def busy():
        raise ValueError('Deezer: Quota limit exceeded')

    assert catalogue_fallback.or_fallback(shut, lambda: 2) == 2
    with pytest.raises(ValueError, match='Quota'):
        catalogue_fallback.or_fallback(busy, lambda: 2)


@pytest.mark.parametrize(
    ('text', 'number'),
    [
        ('1.07M', 1_070_000),
        ('2.38M subscribers', 2_380_000),
        ('512', 512),
        ('1,234', 1234),
        ('', 0),
        (None, 0),
        ('none', 0),
    ],
)
def test_subscriber_counts(text, number):
    assert catalogue_fallback._count(text) == number


# ── The Finder ──────────────────────────────────────────────────────────


def test_finder_search_when_deezer_is_closed(ytm, closed):
    found = search_routes.finder_search_endpoint(query='air', limit=25)
    song = found['songs'][0]
    assert (song['deezer_artist_id'], song['deezer_album_id']) == (AIR, ALBUM)
    assert song['source'] == 'youtube'
    assert song['download_by_metadata'] is True
    assert found['albums'][0]['album_id'] == ALBUM
    assert found['albums'][0]['artist_id'] == AIR
    assert [a['name'] for a in found['artists']] == ['Airbourne', 'Air']


def test_finder_search_still_asks_an_open_deezer(monkeypatch, ytm):
    monkeypatch.setattr(
        deezer, 'finder_search', lambda query, limit: {'songs': ['deezer']}
    )
    found = search_routes.finder_search_endpoint(query='air', limit=25)
    assert found == {'songs': ['deezer']}
    assert ytm.searches == []


def test_finder_artist_by_youtube_id(ytm):
    artist = search_routes.finder_artist_endpoint(artist_id=AIR, lang='en')
    assert artist['name'] == 'Air'
    assert artist['bio'] == 'A French duo.'
    assert artist['fans'] == 1_070_000
    assert artist['related'][0]['artist_id'] == BLUR
    assert artist['top_songs'][0]['deezer_album_id'] == ALBUM


def test_finder_albums_are_newest_first(ytm):
    albums = search_routes.finder_artist_albums_endpoint(artist_id=AIR)
    assert [a['name'] for a in albums] == ['New One', 'Moon Safari']
    assert all(a['artist_id'] == AIR for a in albums)


def test_finder_artist_songs_fall_back_to_the_page(ytm):
    found = search_routes.finder_artist_songs_endpoint(
        artist_id=AIR, name='Air'
    )
    assert [s['name'] for s in found['songs']] == ['La Femme']


def test_finder_album_by_youtube_id(monkeypatch, ytm):
    track = {
        'song_id': 'abcdefghijk',
        'name': 'La Femme',
        'artists': ['Air'],
        'album_name': 'Moon Safari',
        'cover_url': 'https://yt3.googleusercontent.com/c',
        'duration': 200,
        'year': '1998',
    }
    monkeypatch.setattr(
        providers, 'album_tracks_from_browse_id', lambda _id: [track]
    )
    monkeypatch.setattr(
        FakeYtm, 'get_album', lambda self, _id: album_row(), raising=False
    )
    album = search_routes.finder_album_endpoint(album_id=ALBUM)
    assert (album['name'], album['artist']) == ('Moon Safari', 'Air')
    assert (album['artist_id'], album['year']) == (AIR, '1998')
    assert (album['track_count'], album['duration']) == (1, 200)
    assert album['tracks'][0]['deezer_album_id'] == ALBUM


def test_an_unreachable_youtube_music_is_an_error_not_nothing(down, closed):
    with pytest.raises(HTTPException) as failed:
        search_routes.finder_search_endpoint(query='air', limit=25)
    assert failed.value.status_code == 502
    with pytest.raises(HTTPException):
        search_routes.finder_artist_albums_endpoint(artist_id=AIR)


# ── Artist pictures ─────────────────────────────────────────────────────


def test_artist_pictures_come_from_youtube_music(monkeypatch, ytm, closed):
    monkeypatch.setattr(artist_photo_proxy, '_url_cache', {})
    monkeypatch.setattr(
        artist_photo_proxy, '_download', lambda url: (url.encode(), 'x')
    )
    data, _type = artist_photo_proxy.fetch_proxied_photo('air')
    assert data.startswith(b'https://yt3.googleusercontent.com/air')


# ── Charts ──────────────────────────────────────────────────────────────


def apple_row(name, artist, **extra):
    return {
        'id': '1',
        'name': name,
        'artistName': artist,
        'artworkUrl100': 'https://is1-ssl.mzstatic.com/a.jpg/100x100bb.jpg',
        'url': 'https://music.apple.com/in/album/x/1?i=2',
        **extra,
    }


def feeds(monkeypatch, songs, albums=(), refused=()):
    asked = []

    def read(country, kind, limit):
        asked.append((country, kind))
        if country in refused:
            raise ValueError('Could not load the charts from Apple')
        return list({'songs': songs, 'albums': albums}[kind])

    monkeypatch.setattr(catalogue_fallback, '_apple_chart', read)
    return asked


def test_the_chart_when_deezer_is_closed(monkeypatch, ytm, closed):
    feeds(
        monkeypatch,
        [
            apple_row('La Femme', 'Air & Beth Hirsch'),
            apple_row('Unlisted', 'Air', releaseDate='2026-09-25'),
        ],
        [
            apple_row('Moon Safari - EP', 'Air'),
            apple_row('Not On YouTube', 'Air'),
        ],
    )
    chart = discover_routes.discover_chart_endpoint(limit=25, country='IN')
    assert (chart['source'], chart['country']) == ('applemusic', 'IN')
    listed, unlisted = chart['tracks']
    # YouTube Music's row, with an album and a length.
    assert (listed['source'], listed['artists']) == ('youtube', ['Air'])
    assert (listed['album_name'], listed['duration']) == ('Moon Safari', 200)
    # Not there under that title: what Apple says, never another song.
    assert (unlisted['name'], unlisted['source']) == ('Unlisted', 'applemusic')
    assert unlisted['year'] == '2026'
    assert unlisted['cover_url'].endswith('/1000x1000bb.jpg')
    # An album nothing could open is left out.
    assert [a['album_id'] for a in chart['albums']] == [ALBUM]
    assert chart['albums'][0]['name'] == 'Moon Safari'
    assert chart['artists'][0]['name'] == 'Air'
    assert chart['playlists'][0]['url'].endswith('list=PLtop')


@pytest.mark.parametrize('country', ['', 'zz', '../x', 'IND'])
def test_a_country_without_a_chart_gets_the_default(monkeypatch, ytm, country):
    asked = feeds(monkeypatch, [apple_row('La Femme', 'Air')], refused=['zz'])
    chart = catalogue_fallback.chart(10, country)
    assert chart['country'] == 'US'
    assert ('us', 'songs') in asked


def test_the_chart_is_kept_for_an_hour(monkeypatch, ytm):
    asked = feeds(monkeypatch, [apple_row('La Femme', 'Air')])
    first = catalogue_fallback.chart(10, 'in')
    count = len(asked)
    assert catalogue_fallback.chart(10, 'IN') is first
    assert len(asked) == count
    catalogue_fallback.chart(10, 'us')
    assert len(asked) > count


def test_a_failed_chart_is_not_kept(monkeypatch, ytm):
    feeds(monkeypatch, [], refused=['us', 'in'])
    with pytest.raises(ValueError, match='Apple'):
        catalogue_fallback.chart(10, 'in')
    feeds(monkeypatch, [apple_row('La Femme', 'Air')])
    assert catalogue_fallback.chart(10, 'in')['tracks']


def test_songs_alone_are_enough_for_a_chart(monkeypatch, down):
    feeds(monkeypatch, [apple_row('La Femme', 'Air')])
    chart = catalogue_fallback.chart(10, 'in')
    assert [t['source'] for t in chart['tracks']] == ['applemusic']
    assert chart['artists'] == chart['playlists'] == []


# ── Discover ────────────────────────────────────────────────────────────

LIBRARY = [{'name': 'Air', 'tracks': 5, 'liked': 1}]


def test_discover_when_deezer_is_closed(ytm, closed, store):
    found = catalogue_fallback.discover(
        discover.recommendations, store, LIBRARY
    )
    assert [a['name'] for a in found['artists']] == ['Blur']
    assert found['artists'][0]['deezer_id'] == BLUR
    assert found['partial'] is False


def test_discover_albums_open_on_youtube_music(
    monkeypatch, ytm, closed, store
):
    monkeypatch.setattr(
        providers,
        'artist_top_albums_from_channel_id',
        lambda _id: [
            providers._album_summary(album_row('Best', browse_id=i))
            for i in ('MPREb_first', 'MPREb_second')
        ],
    )
    found = catalogue_fallback.discover(
        discover.deezer_collections, store, LIBRARY
    )
    # The most popular one of the suggested artist.
    assert [a['deezer_album_id'] for a in found['albums']] == ['MPREb_first']
    assert found['albums'][0]['source'] == 'youtube'
    assert found['albums'][0]['url'].endswith('/browse/MPREb_first')
    assert found['playlists'] == []


def test_the_two_services_answers_are_cached_apart(monkeypatch, ytm, store):
    store.save_related(
        'air', '664', [{'deezer_id': '1', 'name': 'Zero 7', 'fans': 1}]
    )
    names = lambda: [  # noqa: E731
        a['name']
        for a in catalogue_fallback.discover(
            discover.recommendations, store, LIBRARY
        )['artists']
    ]
    assert names() == ['Zero 7']
    monkeypatch.setattr(deezer_access, '_closed_since', 1.0)
    assert names() == ['Blur']
    monkeypatch.setattr(deezer_access, '_closed_since', None)
    assert names() == ['Zero 7']


def test_deezer_closing_midway_asks_again(monkeypatch, ytm, store):
    def answer(_store, _library, **instead):
        if not instead:
            deezer_access.note_shut()
            deezer_access.note_shut()
            return {'artists': [], 'partial': True}
        return {'artists': ['youtube'], 'partial': False}

    answer.__name__ = 'recommendations'
    found = catalogue_fallback.discover(answer, store, LIBRARY)
    assert found['artists'] == ['youtube']


def test_the_block_list_still_counts(ytm, closed, store):
    store.block('Blur')
    found = catalogue_fallback.discover(
        discover.recommendations, store, LIBRARY
    )
    assert found['artists'] == []
