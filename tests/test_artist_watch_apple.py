"""Artist Watch once Deezer has closed its public API: Apple Music's
releases of the same artist are read in its place (monitor._apple_releases).

All offline - the catalogues and the downloader are faked. The shapes and
the names come from Apple Music's real answers.
"""

from __future__ import annotations

import pytest

from downtify.metadata import apple_catalogue, deezer_access
from downtify.monitor import artist_catalogue
from downtify.monitor import core as monitor
from tests.test_apple_catalogue import Apple
from tests.test_artist_watch_deezer import _Deezer, _sweep, _watch
from tests.test_artist_watch_deezer import _release as _dz_release
from tests.test_artist_watch_duplicates import (
    _album,
    _FakeDownloader,
    _patch,
    _track,
)

ON = {'artist_watch_deezer': True}
DRAKE = '271256'


@pytest.fixture(autouse=True)
def closed():
    deezer_access.note_shut()
    deezer_access.note_shut()
    assert deezer_access.closed()


def _release(album_id, name, kind='Album', *, day='2016-04-29', kinds=()):
    return {
        'album_id': album_id,
        'name': name,
        'artist': 'Drake',
        'year': day[:4],
        'release_date': day,
        'source': 'applemusic',
        'release_type': kind,
        'kinds': list(kinds),
    }


def _song(number, name, album, *, duration):
    return {
        'song_id': f'applemusic-{album}-{number}',
        'name': name,
        'album_name': album,
        'track_number': number,
        'album_track_total': 1,
        'artists': ['Drake'],
        'duration': duration,
        'source': 'applemusic',
        'download_by_metadata': True,
    }


class _Apple:
    """Apple Music's artist, releases and albums, for a watch."""

    def __init__(self, monkeypatch, releases, artist=DRAKE):
        self.releases = releases
        self.lookups: list[tuple[str, list[str]]] = []
        self.albums: list[str] = []

        def find(name, titles):
            self.lookups.append((name, list(titles)))
            return artist

        def album(album_id):
            self.albums.append(album_id)
            name = next(
                r['name'] for r in self.releases if r['album_id'] == album_id
            )
            return {'tracks': [_song(1, f'{name} song', name, duration=200)]}

        monkeypatch.setattr(apple_catalogue, 'find_artist_id', find)
        monkeypatch.setattr(
            apple_catalogue,
            'artist_releases',
            lambda _id: [dict(r) for r in self.releases],
        )
        monkeypatch.setattr(apple_catalogue, 'album', album)


def _youtube(monkeypatch, *names):
    _patch(
        monkeypatch,
        [_album(name, name) for name in names],
        {name: [_track(name, name, name, 1, duration=300)] for name in names},
    )


def _views(db, watch, settings=None):
    watch = db.get_playlist(watch.id)
    return {
        r['name']: r
        for r in artist_catalogue.catalogue_view(
            db.catalogue.rows(watch.id),
            have=db.releases.counts(watch.id),
            seen=db.catalogue.seen(watch.id),
            types={'album', 'single', 'ep'},
            kinds=artist_catalogue.watch_kinds(watch, settings or {}),
        )
    }


def test_a_new_watch_gets_what_youtube_music_doesnt_list(
    monkeypatch, tmp_path
):
    _youtube(monkeypatch, 'Certified Lover Boy')
    apple = _Apple(
        monkeypatch,
        [
            _release('10', 'Certified Lover Boy', day='2021-09-03'),
            _release('20', 'Views'),
        ],
    )
    db, watch = _watch(tmp_path)
    dl = _FakeDownloader(tmp_path)

    _sweep(db, watch, dl, ON)
    _sweep(db, watch, dl, ON)

    assert dl.calls == ['Certified Lover Boy', 'applemusic-Views-1']
    # YouTube Music's own release isn't read a second time ...
    assert apple.albums == ['20']
    views = _views(db, watch)
    assert views['Certified Lover Boy']['sources'] == ['youtube']
    # ... but gets its day, which YouTube Music doesn't say.
    assert views['Certified Lover Boy']['release_date'] == '2021-09-03'
    assert views['Views']['sources'] == ['applemusic']
    # The artist is found once, by what the watch lists.
    assert apple.lookups == [('Drake', ['Certified Lover Boy'])]
    assert db.get_playlist(watch.id).apple_id == DRAKE


@pytest.mark.parametrize('new_only', [False, True])
def test_a_watch_from_before_gets_no_back_catalogue(
    monkeypatch, tmp_path, new_only
):
    _youtube(monkeypatch, 'Certified Lover Boy')
    db, watch = _watch(tmp_path, new_only=new_only)
    dl = _FakeDownloader(tmp_path)
    _sweep(db, watch, dl, {})
    _sweep(db, watch, dl, {})
    dl.calls.clear()

    apple = _Apple(
        monkeypatch,
        [_release('20', 'Views'), _release('21', 'Signs', 'Single')],
    )
    _sweep(db, watch, dl, ON)
    assert dl.calls == []
    assert _views(db, watch)['Views']['state'] == 'skipped'

    # What comes out from now on is news.
    apple.releases.append(_release('40', 'Iceman', day='2026-05-15'))
    _sweep(db, watch, dl, ON)
    assert dl.calls == ['applemusic-Iceman-1']

    # An older one can still be switched on by hand.
    db.catalogue.set_choice(watch.id, ['apple:20'], 'on')
    db.catalogue.forget_skipped(watch.id, ['apple:20'])
    _sweep(db, watch, dl, ON)
    assert dl.calls == ['applemusic-Iceman-1', 'applemusic-Views-1']


def test_youtube_music_failing_later_brings_no_back_catalogue(
    monkeypatch, tmp_path
):
    _youtube(monkeypatch, 'Certified Lover Boy')
    _Apple(monkeypatch, [_release('10', 'Certified Lover Boy')])
    db, watch = _watch(tmp_path, new_only=True)
    dl = _FakeDownloader(tmp_path)
    _sweep(db, watch, dl, ON)  # the baseline

    def fail(_channel):
        raise RuntimeError('no answer')

    monkeypatch.setattr(
        monitor.providers, 'artist_albums_from_channel_id', fail
    )
    _sweep(db, watch, dl, ON)

    assert dl.calls == []


def test_label_compilations_and_remixes_follow_the_watchs_kinds(
    monkeypatch, tmp_path
):
    _youtube(monkeypatch, 'Certified Lover Boy')
    _Apple(
        monkeypatch,
        [
            _release('1', 'Best of Drake', kinds=['compilation']),
            _release('2', 'Signs (Lofi Flip)', 'Single', kinds=['remix']),
            _release('3', 'The Film', kinds=['soundtrack']),
        ],
    )
    db, watch = _watch(tmp_path)
    dl = _FakeDownloader(tmp_path)

    _sweep(db, watch, dl, ON)
    assert dl.calls == ['Certified Lover Boy', 'applemusic-The Film-1']
    assert _views(db, watch)['Best of Drake']['state'] == 'not_watched'

    db.update_playlist(watch.id, musicbrainz_kinds='compilation')
    _sweep(db, watch, dl, ON)
    assert dl.calls[2:] == ['applemusic-Best of Drake-1']


def test_no_artist_with_the_same_releases_adds_nothing(monkeypatch, tmp_path):
    _youtube(monkeypatch, 'Certified Lover Boy')
    _Apple(monkeypatch, [_release('9', 'Lately')], artist='')
    db, watch = _watch(tmp_path)
    dl = _FakeDownloader(tmp_path)

    _sweep(db, watch, dl, ON)

    assert dl.calls == ['Certified Lover Boy']
    assert not db.get_playlist(watch.id).apple_id


def test_deezers_old_listing_helps_to_find_the_artist(monkeypatch, tmp_path):
    db, watch = _watch(tmp_path)
    dl = _FakeDownloader(tmp_path)
    _youtube(monkeypatch)
    deezer_access.reset()
    _Deezer(monkeypatch, [_dz_release('20', 'Views')], {'20': []})
    _sweep(db, watch, dl, ON)
    deezer_access.note_shut()
    deezer_access.note_shut()

    apple = _Apple(monkeypatch, [_release('20', 'Views')])
    _sweep(db, watch, dl, ON)

    assert apple.lookups == [('Drake', ['Views'])]
    assert dl.calls == []


def test_an_artist_only_musicbrainz_has(monkeypatch, tmp_path):
    # Its releases name the artist on Apple Music, so they are read first.
    group = '11111111-1111-1111-1111-111111111111'
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(
        monitor.musicbrainz_artist_key(group),
        'Drake',
        'url',
        60,
        monitor.KIND_ARTIST,
    )
    monkeypatch.setattr(
        monitor,
        '_musicbrainz_releases',
        lambda *_a: [{**_release('mb:1', 'So Far Gone'), 'source': ''}],
    )
    apple = _Apple(monkeypatch, [])
    db.mark_albums_skipped(watch.id, [{'album_id': 'mb:1'}])

    _sweep(db, watch, _FakeDownloader(tmp_path), ON)

    assert apple.lookups == [('Drake', ['So Far Gone'])]


@pytest.mark.parametrize('settings', [{}, {'artist_watch_deezer': False}])
def test_the_deezer_setting_covers_apple_music(
    monkeypatch, tmp_path, settings
):
    _youtube(monkeypatch, 'Certified Lover Boy')
    apple = _Apple(monkeypatch, [_release('20', 'Views')])
    db, watch = _watch(tmp_path)

    _sweep(db, watch, _FakeDownloader(tmp_path), settings)

    assert apple.lookups == []


def test_not_while_deezer_answers(monkeypatch, tmp_path):
    deezer_access.reset()
    _youtube(monkeypatch, 'Certified Lover Boy')
    _Deezer(monkeypatch, [], {})
    apple = _Apple(monkeypatch, [_release('20', 'Views')])
    db, watch = _watch(tmp_path)

    _sweep(db, watch, _FakeDownloader(tmp_path), ON)

    assert apple.lookups == []


def test_apple_music_failing_leaves_youtube_music(monkeypatch, tmp_path):
    _youtube(monkeypatch, 'Certified Lover Boy')

    def fail(*_a):
        raise ValueError('Could not reach Apple Music')

    monkeypatch.setattr(apple_catalogue, 'find_artist_id', fail)
    db, watch = _watch(tmp_path)
    dl = _FakeDownloader(tmp_path)

    _sweep(db, watch, dl, ON)

    assert dl.calls == ['Certified Lover Boy']


def test_retargeting_forgets_the_apple_artist(tmp_path):
    db, watch = _watch(tmp_path)
    db.update_playlist(watch.id, apple_id=DRAKE)

    moved = db.retarget_playlist(watch.id, 'UCother', 'Other', 'url')

    assert not moved.apple_id


def test_track_lists_are_read_where_they_still_can_be(monkeypatch, tmp_path):
    _youtube(monkeypatch, 'Views')
    db, watch = _watch(tmp_path)
    db.catalogue.record(
        watch.id,
        [
            {**_dz_release('1', 'Views'), 'album_id': 'deezer:1'},
            {**_release('Views', 'Views'), 'source': 'youtube'},
            {**_release('2', 'Signs'), 'album_id': 'apple:2'},
        ],
    )
    _Apple(monkeypatch, [_release('2', 'Signs')])

    done = monitor.take_inventory(db.get_playlist(watch.id), db)

    assert done == {'checked': 2, 'failed': 0, 'total': 2}
    assert set(db.catalogue.tracks(watch.id)) == {'Views', 'apple:2'}


# ── Apple Music's answers ───────────────────────────────────────────────


def _row(number, name, by, **attributes):
    return {
        'id': str(number),
        'type': 'albums',
        'attributes': {'name': name, 'artistName': by[0], **attributes},
        'relationships': {
            'artists': {
                'data': [{'id': b, 'attributes': {'name': b}} for b in by]
            }
        },
    }


def _namesake(number, name, *titles):
    return {
        'id': str(number),
        'type': 'artists',
        'attributes': {'name': name},
        'relationships': {
            'albums': {'data': [_row(1, title, [name]) for title in titles]}
        },
    }


NAMESAKES = {
    'results': {
        'artists': {
            'data': [
                _namesake(1696300499, 'Divine', 'Lately - Single', 'Gold'),
                _namesake(64901540, 'DIVINE JUDGMENT', 'Gunehgar', 'Kohinoor'),
                _namesake(
                    1086309021, 'DIVINE', 'Gunehgar', 'Kohinoor - Single'
                ),
            ]
        }
    }
}


@pytest.mark.parametrize(
    ('titles', 'found'),
    [
        (['Kohinoor', 'Gunehgar (Deluxe)', 'Gold'], '1086309021'),
        (['Lately'], '1696300499'),
        (['Gold', 'Gunehgar'], ''),  # two have as many
        (['Punya Paap'], ''),
        ([], ''),
    ],
)
def test_the_namesake_with_the_same_releases(monkeypatch, titles, found):
    Apple(monkeypatch, NAMESAKES)

    assert apple_catalogue.find_artist_id('DIVINE', titles) == found


def test_an_artists_releases(monkeypatch):
    apple = Apple(
        monkeypatch,
        {
            'data': [
                _row(1, 'Views', ['Drake'], contentRating='clean'),
                _row(
                    2,
                    'Views',
                    ['Drake'],
                    contentRating='explicit',
                    releaseDate='2016-04-29',
                ),
                _row(3, 'Signs - Single', ['Drake'], isSingle=True),
                # A guest there: another artist comes first.
                _row(4, 'MELTDOWN', ['Travis Scott', 'Drake']),
            ],
            'next': '/v1/catalog/us/artists/Drake/albums?offset=100',
        },
        {'data': [_row(5, 'Best Of', ['Drake'], isCompilation=True)]},
    )
    # An artist's id is its name here.
    releases = apple_catalogue.artist_releases('Drake')

    assert [
        (r['album_id'], r['name'], r['release_type'], r['kinds'])
        for r in releases
    ] == [
        ('2', 'Views', 'Album', []),
        ('3', 'Signs', 'Single', []),
        ('5', 'Best Of', 'Album', ['compilation']),
    ]
    assert releases[0]['release_date'] == '2016-04-29'
    assert len(apple.asked) == 2


@pytest.mark.parametrize(
    ('title', 'kinds'),
    [
        ('Views', []),
        ('Where I Live', []),
        ('Live Your Life', []),
        ('Alive', []),
        ('MTV Unplugged (Live)', ['live']),
        ('Live in Paris', ['live']),
        ('Coldplay - Live from Mumbai', ['live']),
        ('Pagglait (Original Motion Picture Soundtrack)', ['soundtrack']),
        ('Na Tum Jano Na Hum (LoFi Flip)', ['remix']),
        ('Kar Gayi Chull (Sped Up)', ['remix']),
        ('Laut Aana (Remix)', ['remix']),
        ('Haseena Parkar (Jhankar Beats)', ['remix']),
    ],
)
def test_what_a_title_says_about_a_release(title, kinds):
    assert apple_catalogue.release_kinds({'name': title}) == kinds
