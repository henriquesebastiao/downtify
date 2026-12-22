"""Tests for downtify/integrations/navidrome_ratings.py: dztnr's star scale, the
options sanitiser and the repeat-schedule rule. All pure and offline.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from downtify.integrations import navidrome_ratings
from downtify.integrations.navidrome import SubsonicError
from downtify.integrations.ytmusic_popularity import (
    LookupStopped,
    NoAnswer,
    title_key,
)
from downtify.metadata import deezer

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ('rank', 'stars'),
    [
        (0, 0),
        (9_999, 0),
        (10_000, 1),
        (99_999, 1),
        (100_000, 2),
        (299_999, 2),
        (300_000, 3),
        (599_999, 3),
        (600_000, 4),
        (849_999, 4),
        (850_000, 5),
        (1_000_000, 5),
    ],
)
def test_absolute_stars_match_dztnr(rank, stars):
    assert navidrome_ratings.stars_from_rank(rank) == stars


@pytest.mark.parametrize(
    ('rank', 'top', 'stars'),
    [
        (800, 1000, 5),
        (799, 1000, 4),
        (600, 1000, 4),
        (400, 1000, 3),
        (200, 1000, 2),
        (199, 1000, 1),
        (1, 1000, 1),
        (0, 1000, 0),
        (500, None, 0),
        (500, 0, 0),
    ],
)
def test_relative_stars_match_dztnr(rank, top, stars):
    assert navidrome_ratings.stars_from_relative_rank(rank, top) == stars


def test_effective_settings_defaults_and_bad_values():
    assert navidrome_ratings.effective_settings(None) == {
        'repeat': 'off',
        'skip_rated': True,
        'skip_starred': False,
        'grading': 'absolute',
        'source': 'deezer',
    }
    assert navidrome_ratings.effective_settings({
        'repeat': 'hourly',
        'grading': 'x',
        'skip_rated': 0,
    }) == {
        'repeat': 'off',
        'skip_rated': False,
        'skip_starred': False,
        'grading': 'absolute',
        'source': 'deezer',
    }


def test_effective_settings_keeps_valid_values_and_drops_unknown_keys():
    assert navidrome_ratings.effective_settings({
        'repeat': 'monthly',
        'grading': 'album',
        'skip_starred': 1,
        'other': 'x',
    }) == {
        'repeat': 'monthly',
        'skip_rated': True,
        'skip_starred': True,
        'grading': 'album',
        'source': 'deezer',
    }
    assert navidrome_ratings.effective_settings('nope') == (
        navidrome_ratings.effective_settings(None)
    )


def test_effective_settings_returns_a_fresh_dict():
    first = navidrome_ratings.effective_settings(None)
    first['repeat'] = 'daily'
    assert navidrome_ratings.effective_settings(None)['repeat'] == 'off'
    assert navidrome_ratings.DEFAULTS['repeat'] == 'off'


def test_next_run_at():
    weekly = {'repeat': 'weekly'}
    done = {'started_at': '2026-11-01T04:00:00+00:00', 'state': 'done'}
    failed = {**done, 'state': 'failed'}
    assert navidrome_ratings.next_run_at({'repeat': 'off'}, done) is None
    assert navidrome_ratings.next_run_at(weekly, None) == EPOCH
    assert navidrome_ratings.next_run_at(weekly, done) == datetime(
        2026, 11, 8, 4, tzinfo=timezone.utc
    )
    assert navidrome_ratings.next_run_at(weekly, failed) == datetime(
        2026, 11, 1, 10, tzinfo=timezone.utc
    )


@pytest.mark.parametrize(
    'last', [{}, {'started_at': None}, {'started_at': 'not a date'}]
)
def test_next_run_at_without_a_usable_last_run_is_due_now(last):
    assert navidrome_ratings.next_run_at({'repeat': 'daily'}, last) == EPOCH


def test_next_run_at_treats_naive_timestamps_as_utc():
    last = {'started_at': '2026-11-01T04:00:00', 'state': 'done'}
    assert navidrome_ratings.next_run_at({'repeat': 'daily'}, last) == (
        datetime(2026, 11, 2, 4, tzinfo=timezone.utc)
    )


def test_next_run_at_converts_offsets_to_utc():
    last = {'started_at': '2026-11-01T06:00:00+02:00', 'state': 'done'}
    assert navidrome_ratings.next_run_at({'repeat': 'daily'}, last) == (
        datetime(2026, 11, 2, 4, tzinfo=timezone.utc)
    )


@pytest.mark.parametrize('repeat', [[], {}, ['daily']])
def test_unhashable_repeat_is_treated_as_off(repeat):
    assert (
        navidrome_ratings.effective_settings({'repeat': repeat})['repeat']
        == 'off'
    )
    assert navidrome_ratings.next_run_at({'repeat': repeat}, None) is None


# --- the rating run ---------------------------------------------------------


class FakeClient:
    """A Navidrome stand-in: ``library`` maps artist name to a list of
    ``(album_id, album_name, album_artist, songs)``."""

    def __init__(self, library):
        self.library = library
        self.set_calls = []
        self.missing_albums = set()
        self.missing_songs = set()

    def artists(self):
        return [{'id': f'ar-{name}', 'name': name} for name in self.library]

    def _albums(self):
        seen = {}
        for albums in self.library.values():
            for album_id, name, artist, songs in albums:
                seen[album_id] = (name, artist, songs)
        return seen

    def artist_albums(self, artist_id):
        name = artist_id.removeprefix('ar-')
        return [
            {'id': album_id, 'name': album, 'song_count': len(songs)}
            for album_id, album, _artist, songs in self.library[name]
        ]

    def album(self, album_id):
        if album_id in self.missing_albums:
            raise SubsonicError('Data not found', 70)
        name, artist, songs = self._albums()[album_id]
        return {'id': album_id, 'name': name, 'artist': artist, 'songs': songs}

    def set_rating(self, song_id, rating):
        if song_id in self.missing_songs:
            raise SubsonicError('Data not found', 70)
        self.set_calls.append((song_id, rating))


def song(song_id, title, starred=False, rating=0):
    return {
        'id': song_id,
        'title': title,
        'starred': starred,
        'rating': rating,
    }


def one_album(*songs, artist='Drake'):
    return {artist: [('al1', 'Views', artist, list(songs))]}


class FakeDeezer:
    """``routes`` maps ``(url, q)`` to a payload, an exception, or a list
    of them answered in turn (the last one repeats)."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, url, **params):
        self.calls.append((url, params))
        answer = self.routes.get((url, params.get('q')), {'data': []})
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


SEARCH = 'https://api.deezer.com/search'
ARTIST_SEARCH = 'https://api.deezer.com/search/artist'
ALBUM_SEARCH = 'https://api.deezer.com/search/album'
#: The known-good request that tells "Deezer is down" from "this one
#: song can't be looked up".
PROBE = (navidrome_ratings.DEEZER_PROBE_URL, None)


def deezer_down(routes):
    """*routes*, with Deezer's known-good request failing too."""
    return {**routes, PROBE: ValueError('down')}


def hit(rank):
    return {'data': [{'rank': rank}]}


def make_run(monkeypatch, client, routes, **kwargs):
    fake = FakeDeezer(routes)
    monkeypatch.setattr(navidrome_ratings.deezer, '_get_json', fake)
    sleeps = []
    options = {**navidrome_ratings.DEFAULTS, **kwargs.pop('options', {})}
    run = navidrome_ratings.RatingRun(
        client, options, sleep=sleeps.append, **kwargs
    )
    return run, fake, sleeps


def queries(fake):
    return [params['q'] for _url, params in fake.calls if 'q' in params]


def test_rates_every_song_with_absolute_stars(monkeypatch):
    client = FakeClient(one_album(song('s1', 'Hit'), song('s2', 'Deep')))
    routes = {
        (SEARCH, 'Drake Hit'): hit(900_000),
        (SEARCH, 'Drake Deep'): hit(50_000),
    }
    run, _fake, sleeps = make_run(monkeypatch, client, routes)
    summary = run.run()
    assert client.set_calls == [('s1', 5), ('s2', 1)]
    assert summary['state'] == 'done'
    assert summary['rated'] == 2
    assert summary['total'] == 2
    assert sleeps == [0.2, 0.2]


def test_skips_rated_and_starred_by_option(monkeypatch):
    songs = [
        song('s1', 'Rated', rating=3),
        song('s2', 'Starred', starred=True),
        song('s3', 'Plain'),
    ]
    routes = {
        (SEARCH, 'Drake Starred'): hit(900_000),
        (SEARCH, 'Drake Plain'): hit(900_000),
    }
    run, fake, _ = make_run(monkeypatch, FakeClient(one_album(*songs)), routes)
    summary = run.run()
    assert summary['skipped'] == 1
    assert summary['skipped_by'] == {
        'already_rated': 1,
        'starred': 0,
        'resumed': 0,
        'removed': 0,
    }
    assert queries(fake) == ['Drake Starred', 'Drake Plain']

    client = FakeClient(one_album(*songs))
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'skip_starred': True}
    )
    summary = run.run()
    assert summary['skipped'] == 2
    assert summary['skipped_by']['already_rated'] == 1
    assert summary['skipped_by']['starred'] == 1
    assert queries(fake) == ['Drake Plain']
    assert client.set_calls == [('s3', 5)]


def test_not_found_leaves_stars_alone(monkeypatch):
    client = FakeClient(one_album(song('s1', 'Nope')))
    run, _fake, _ = make_run(monkeypatch, client, {})
    summary = run.run()
    assert client.set_calls == []
    assert summary['not_found'] == 1
    assert summary['rated'] == 0
    assert summary['unmatched'] == ['Drake – Views – Nope']


def test_low_rank_clears_stars(monkeypatch):
    client = FakeClient(one_album(song('s1', 'Quiet', rating=3)))
    run, _fake, _ = make_run(
        monkeypatch,
        client,
        {(SEARCH, 'Drake Quiet'): hit(5_000)},
        options={'skip_rated': False},
    )
    summary = run.run()
    assert client.set_calls == [('s1', 0)]
    assert summary['rated'] == 1


def test_unchanged_stars_are_not_written_again(monkeypatch):
    songs = [song('s1', 'Same', rating=5), song('s2', 'Zero')]
    client = FakeClient(one_album(*songs))
    routes = {
        (SEARCH, 'Drake Same'): hit(900_000),
        (SEARCH, 'Drake Zero'): hit(5_000),
    }
    run, _fake, _ = make_run(
        monkeypatch, client, routes, options={'skip_rated': False}
    )
    summary = run.run()
    assert client.set_calls == []
    assert summary['rated'] == 2
    assert [c['stars'] for c in summary['changes']] == [5, 0]


def test_empty_library_is_done_with_zero_counts(monkeypatch):
    run, _fake, _ = make_run(monkeypatch, FakeClient({}), {})
    summary = run.run()
    assert summary['state'] == 'done'
    assert [
        summary[k] for k in ('total', 'rated', 'skipped', 'not_found')
    ] == [0, 0, 0, 0]
    assert summary['changes'] == summary['unmatched'] == []


def test_reference_top_of_zero_falls_back_to_absolute(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    top = 'https://api.deezer.com/artist/77/top'
    routes = {
        (ARTIST_SEARCH, 'Drake'): {'data': [{'id': 77, 'name': 'Drake'}]},
        (top, None): {'data': [{'rank': 0}]},
        (SEARCH, 'Drake A'): hit(900_000),
    }
    run, _fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'artist'}
    )
    run.run()
    assert client.set_calls == [('s1', 5)]


def test_preview_sets_nothing(monkeypatch):
    client = FakeClient(one_album(song('s1', 'Hit', rating=2)))
    run, _fake, _ = make_run(
        monkeypatch,
        client,
        {(SEARCH, 'Drake Hit'): hit(900_000)},
        preview=True,
        options={'skip_rated': False},
    )
    summary = run.run()
    assert client.set_calls == []
    assert summary['preview'] is True
    assert summary['rated'] == 1
    assert summary['changes'] == [
        {
            'artist': 'Drake',
            'album': 'Views',
            'title': 'Hit',
            'rank': 900_000,
            'stars': 5,
            'was': 2,
        }
    ]


def test_artist_grading_uses_the_top_track(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    top = 'https://api.deezer.com/artist/77/top'
    routes = {
        (ARTIST_SEARCH, 'Drake'): {'data': [{'id': 77, 'name': 'Drake'}]},
        (top, None): {'data': [{'rank': 1000}, {'rank': 500}]},
        (SEARCH, 'Drake A'): hit(450),
        (SEARCH, 'Drake B'): hit(1000),
    }
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'artist'}
    )
    run.run()
    assert client.set_calls == [('s1', 3), ('s2', 5)]
    assert [u for u, _p in fake.calls].count(ARTIST_SEARCH) == 1
    assert next(p for u, p in fake.calls if u == top) == {'limit': 100}


def test_artist_grading_without_reference_is_absolute_once(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    routes = {
        (SEARCH, 'Drake A'): hit(900_000),
        (SEARCH, 'Drake B'): hit(50_000),
    }
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'artist'}
    )
    run.run()
    assert client.set_calls == [('s1', 5), ('s2', 1)]
    assert [u for u, _p in fake.calls].count(ARTIST_SEARCH) == 1


def test_album_grading_uses_the_album_tracks(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    tracks = 'https://api.deezer.com/album/9/tracks'
    routes = {
        (ALBUM_SEARCH, 'Drake Views'): {'data': [{'id': 9, 'title': 'Views'}]},
        (tracks, None): {'data': [{'rank': 200}, {'rank': 1000}]},
        (SEARCH, 'Drake A'): hit(500),
        (SEARCH, 'Drake B'): hit(100),
    }
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'album'}
    )
    run.run()
    assert client.set_calls == [('s1', 3), ('s2', 1)]
    assert [u for u, _p in fake.calls].count(ALBUM_SEARCH) == 1


def test_artist_reference_skips_a_namesake_with_few_fans(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    top = 'https://api.deezer.com/artist/77/top'
    routes = {
        (ARTIST_SEARCH, 'Drake'): {
            'data': [
                {'id': 5, 'name': 'Drake', 'nb_fan': 201},
                {'id': 6, 'name': 'Drake Bell', 'nb_fan': 900_000},
                {'id': 77, 'name': 'Drake', 'nb_fan': 14_000_000},
            ]
        },
        (top, None): {'data': [{'rank': 1000}]},
        (SEARCH, 'Drake A'): hit(500),
    }
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'artist'}
    )
    run.run()
    assert top in [u for u, _p in fake.calls]
    assert 'https://api.deezer.com/artist/5/top' not in [
        u for u, _p in fake.calls
    ]
    assert client.set_calls == [('s1', 3)]
    searched = next(p for u, p in fake.calls if u == ARTIST_SEARCH)
    assert searched == {'q': 'Drake', 'limit': 25}


def test_artist_without_an_exact_name_is_absolute(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    routes = {
        (ARTIST_SEARCH, 'Drake'): {
            'data': [{'id': 6, 'name': 'Drake Bell', 'nb_fan': 900_000}]
        },
        (SEARCH, 'Drake A'): hit(900_000),
    }
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'artist'}
    )
    run.run()
    assert client.set_calls == [('s1', 5)]
    assert not [u for u, _p in fake.calls if u.endswith('/top')]


def test_album_reference_skips_a_single_with_another_title(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    mashup = 'https://api.deezer.com/album/1/tracks'
    tracks = 'https://api.deezer.com/album/9/tracks'
    routes = {
        (ALBUM_SEARCH, 'Drake Views'): {
            'data': [
                {'id': 1, 'title': 'Views Mashup'},
                {'id': 9, 'title': 'Views'},
            ]
        },
        (tracks, None): {'data': [{'rank': 1000}]},
        (SEARCH, 'Drake A'): hit(500),
    }
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'album'}
    )
    run.run()
    urls = [u for u, _p in fake.calls]
    assert tracks in urls
    assert mashup not in urls
    assert client.set_calls == [('s1', 3)]
    searched = next(p for u, p in fake.calls if u == ALBUM_SEARCH)
    assert searched == {'q': 'Drake Views', 'limit': 25}


def test_album_without_an_exact_title_is_absolute(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    routes = {
        (ALBUM_SEARCH, 'Drake Views'): {
            'data': [{'id': 1, 'title': 'Views Mashup'}]
        },
        (SEARCH, 'Drake A'): hit(900_000),
    }
    run, fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'album'}
    )
    run.run()
    assert client.set_calls == [('s1', 5)]
    assert not [u for u, _p in fake.calls if '/album/' in u]


def test_album_under_two_artists_is_rated_once(monkeypatch):
    shared = [song('s1', 'A')]
    library = {
        'Drake': [('al1', 'Views', 'Drake', shared)],
        'Future': [('al1', 'Views', 'Drake', shared)],
    }
    client = FakeClient(library)
    run, _fake, _ = make_run(
        monkeypatch, client, {(SEARCH, 'Drake A'): hit(900_000)}
    )
    summary = run.run()
    assert client.set_calls == [('s1', 5)]
    assert summary['total'] == 1


def test_deezer_failing_after_every_retry_stops_the_run(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    fail = ValueError('down')
    routes = deezer_down({
        (SEARCH, 'Drake A'): hit(900_000),
        (SEARCH, 'Drake B'): [fail, fail],
    })
    run, _fake, sleeps = make_run(monkeypatch, client, routes)
    with pytest.raises(navidrome_ratings.DeezerUnavailable):
        run.run()
    assert client.set_calls == [('s1', 5)]
    # Every retry pause was waited out (in steps of at most 5 s) first.
    waited = sum(s for s in sleeps if s != navidrome_ratings.DEEZER_PAUSE)
    assert waited == sum(navidrome_ratings.RETRY_PAUSES)
    assert max(sleeps) <= 5.0


def test_one_failure_is_retried(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    routes = {(SEARCH, 'Drake A'): [ValueError('blip'), hit(900_000)]}
    run, _fake, sleeps = make_run(monkeypatch, client, routes)
    run.run()
    assert client.set_calls == [('s1', 5)]
    assert sleeps == [5.0, 0.2]


def test_cancel_returns_stopped_with_counts(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    routes = {
        (SEARCH, 'Drake A'): hit(900_000),
        (SEARCH, 'Drake B'): hit(900_000),
    }
    # One artist in the library pass, then one song before the stop.
    flags = iter([False, False, True])
    run, _fake, _ = make_run(
        monkeypatch, client, routes, cancelled=lambda: next(flags, True)
    )
    summary = run.run()
    assert summary['state'] == 'stopped'
    assert summary['rated'] == 1
    assert client.set_calls == [('s1', 5)]


def test_progress_reports_library_then_songs(monkeypatch):
    library = {
        'Drake': [('al1', 'Views', 'Drake', [song('s1', 'A')])],
        'Future': [('al2', 'Hndrxx', 'Future', [song('s2', 'B')])],
    }
    routes = {
        (SEARCH, 'Drake A'): hit(900_000),
        (SEARCH, 'Future B'): hit(900_000),
    }
    calls = []
    run, _fake, _ = make_run(
        monkeypatch,
        FakeClient(library),
        routes,
        progress=lambda *args: calls.append(args),
    )
    run.run()
    assert calls[:2] == [(1, 2, 'library'), (2, 2, 'library')]
    assert calls[-1] == (2, 2, 'rating')


def refused(code):
    return deezer.DeezerRefused('Deezer refused the request', code)


@pytest.mark.parametrize('grading', ['artist', 'album'])
def test_reference_refused_with_no_data_is_absolute(monkeypatch, grading):
    client = FakeClient(one_album(song('s1', 'A')))
    routes = {
        (ARTIST_SEARCH, 'Drake'): refused(800),
        (ALBUM_SEARCH, 'Drake Views'): refused(800),
        (SEARCH, 'Drake A'): hit(900_000),
    }
    run, _fake, sleeps = make_run(
        monkeypatch, client, routes, options={'grading': grading}
    )
    summary = run.run()
    assert summary['state'] == 'done'
    assert client.set_calls == [('s1', 5)]
    assert 5.0 not in sleeps


def test_reference_top_refused_is_absolute(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    top = 'https://api.deezer.com/album/9/tracks'
    routes = {
        (ALBUM_SEARCH, 'Drake Views'): {'data': [{'id': 9, 'title': 'Views'}]},
        (top, None): refused(800),
        (SEARCH, 'Drake A'): hit(900_000),
    }
    run, _fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'album'}
    )
    run.run()
    assert client.set_calls == [('s1', 5)]


def test_song_search_refused_counts_as_not_found(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    routes = {
        (SEARCH, 'Drake A'): refused(800),
        (SEARCH, 'Drake B'): hit(900_000),
    }
    run, _fake, sleeps = make_run(monkeypatch, client, routes)
    summary = run.run()
    assert summary['state'] == 'done'
    assert summary['not_found'] == 1
    assert client.set_calls == [('s2', 5)]
    assert sleeps == [0.2, 0.2]


@pytest.mark.parametrize('code', [4, 700])
def test_quota_or_busy_every_time_is_unavailable(monkeypatch, code):
    client = FakeClient(one_album(song('s1', 'A')))
    routes = deezer_down({(SEARCH, 'Drake A'): [refused(code)]})
    run, fake, sleeps = make_run(monkeypatch, client, routes)
    with pytest.raises(navidrome_ratings.DeezerUnavailable):
        run.run()
    searches = [call for call in fake.calls if call[0] == SEARCH]
    assert len(searches) == len(navidrome_ratings.RETRY_PAUSES) + 1
    assert sum(sleeps) == sum(navidrome_ratings.RETRY_PAUSES)


def test_a_few_failures_in_a_row_are_waited_out(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    down = ValueError('down')
    routes = {
        (SEARCH, 'Drake A'): [down, refused(4), down, hit(900_000)],
        # Deezer as a whole is down too while the song keeps failing.
        PROBE: [down, down, {'id': 0}],
    }
    run, _fake, sleeps = make_run(monkeypatch, client, routes)
    summary = run.run()
    assert summary['state'] == 'done'
    assert client.set_calls == [('s1', 5)]
    # 5 + 15 + 30 s of waiting (in steps), then the usual pacing.
    assert sum(sleeps) == pytest.approx(50.2)


def test_stop_during_a_retry_wait_stops_without_failing(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    routes = {(SEARCH, 'Drake A'): [ValueError('down')]}
    stop = {'now': False}
    run, _fake, sleeps = make_run(
        monkeypatch, client, routes, cancelled=lambda: stop['now']
    )

    def sleep(seconds):
        sleeps.append(seconds)
        stop['now'] = True  # the user presses Stop during the wait

    run._sleep = sleep
    summary = run.run()
    assert summary['state'] == 'stopped'
    assert client.set_calls == []
    assert len(sleeps) == 1


def test_long_runs_rest_between_batches(monkeypatch):
    songs = [song(f's{n}', f'T{n}') for n in range(250)]
    client = FakeClient(one_album(*songs))
    run, fake, sleeps = make_run(monkeypatch, client, {})
    run.run()
    assert len(fake.calls) == 250
    # A rest before the 101st and the 201st call.
    rests = sum(sleeps) - 250 * navidrome_ratings.DEEZER_PAUSE
    assert rests == pytest.approx(2 * navidrome_ratings.BATCH_PAUSE)


def test_albums_a_previous_run_finished_are_skipped(monkeypatch):
    library = {
        'Drake': [('al1', 'Views', 'Drake', [song('s1', 'A')])],
        'Future': [('al2', 'Hndrxx', 'Future', [song('s2', 'B')])],
    }
    client = FakeClient(library)
    routes = {
        (SEARCH, 'Drake A'): hit(900_000),
        (SEARCH, 'Future B'): hit(900_000),
    }
    finished = []
    run, fake, _ = make_run(
        monkeypatch,
        client,
        routes,
        done_albums={'al1'},
        album_done=finished.append,
    )
    summary = run.run()
    assert queries(fake) == ['Future B']
    assert client.set_calls == [('s2', 5)]
    assert summary['skipped'] == 1
    assert summary['skipped_by']['resumed'] == 1
    assert finished == ['al2']


def test_an_album_cut_short_is_not_counted_as_finished(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    routes = deezer_down({(SEARCH, 'Drake B'): [ValueError('down')]})
    finished = []
    run, _fake, _ = make_run(
        monkeypatch, client, routes, album_done=finished.append
    )
    with pytest.raises(navidrome_ratings.DeezerUnavailable):
        run.run()
    assert finished == []


def test_quota_once_is_retried(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))
    routes = {(SEARCH, 'Drake A'): [refused(4), hit(900_000)]}
    run, _fake, sleeps = make_run(monkeypatch, client, routes)
    run.run()
    assert client.set_calls == [('s1', 5)]
    assert sleeps == [5.0, 0.2]


def test_album_removed_during_the_run_is_skipped(monkeypatch):
    library = {
        'Drake': [
            ('al1', 'Views', 'Drake', [song('s1', 'A'), song('s2', 'B')]),
            ('al2', 'Care', 'Drake', [song('s3', 'C')]),
        ]
    }
    client = FakeClient(library)
    client.missing_albums.add('al1')
    calls = []
    run, _fake, _ = make_run(
        monkeypatch,
        client,
        {(SEARCH, 'Drake C'): hit(900_000)},
        progress=lambda *args: calls.append(args),
    )
    summary = run.run()
    assert summary['state'] == 'done'
    assert summary['total'] == 3
    assert summary['skipped'] == 2
    assert summary['skipped_by']['removed'] == 2
    assert summary['rated'] == 1
    assert client.set_calls == [('s3', 5)]
    assert calls[-1] == (3, 3, 'rating')


def test_other_navidrome_errors_still_propagate(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A')))

    def boom(album_id):
        raise SubsonicError('Wrong username or password', 40)

    client.album = boom
    run, _fake, _ = make_run(monkeypatch, client, {})
    with pytest.raises(SubsonicError):
        run.run()


def test_song_removed_during_the_run_counts_as_skipped(monkeypatch):
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    client.missing_songs.add('s1')
    routes = {
        (SEARCH, 'Drake A'): hit(900_000),
        (SEARCH, 'Drake B'): hit(900_000),
    }
    run, _fake, _ = make_run(monkeypatch, client, routes)
    summary = run.run()
    assert summary['state'] == 'done'
    assert summary['skipped'] == 1
    assert summary['skipped_by']['removed'] == 1
    assert summary['rated'] == 1
    assert [c['title'] for c in summary['changes']] == ['B']
    assert client.set_calls == [('s2', 5)]


# --- one song Deezer can't look up, while Deezer itself answers ------------


def test_one_song_that_always_fails_is_skipped_while_deezer_answers(
    monkeypatch,
):
    # A song whose lookup keeps failing used to end the whole run as
    # "Deezer is not answering"; the run retried 6 hours later from the
    # same album and failed on the same song again, every time.
    client = FakeClient(one_album(song('s1', 'A'), song('s2', 'B')))
    routes = {
        (SEARCH, 'Drake A'): [ValueError('bad request')],
        (SEARCH, 'Drake B'): hit(900_000),
    }
    run, fake, sleeps = make_run(monkeypatch, client, routes)
    summary = run.run()
    assert summary['state'] == 'done'
    assert summary['not_found'] == 1
    assert client.set_calls == [('s2', 5)]
    # Tried, retried once after the first pause, then Deezer was checked
    # once: no four-minute wait for a song Deezer will never answer.
    assert queries(fake).count('Drake A') == 2
    assert fake.calls.count((navidrome_ratings.DEEZER_PROBE_URL, {})) == 1
    assert sum(s for s in sleeps if s != navidrome_ratings.DEEZER_PAUSE) == 5.0


def test_a_reference_that_always_fails_is_absolute_while_deezer_answers(
    monkeypatch,
):
    client = FakeClient(one_album(song('s1', 'A')))
    routes = {
        (ARTIST_SEARCH, 'Drake'): [ValueError('bad request')],
        (SEARCH, 'Drake A'): hit(900_000),
    }
    run, _fake, _ = make_run(
        monkeypatch, client, routes, options={'grading': 'artist'}
    )
    summary = run.run()
    assert summary['state'] == 'done'
    assert client.set_calls == [('s1', 5)]


def test_a_title_with_a_broken_character_is_still_looked_up(monkeypatch):
    # A lone surrogate (a broken emoji in a tag) can't be put in a URL:
    # httpx raised UnicodeEncodeError, which read as Deezer not answering.
    client = FakeClient(one_album(song('s1', 'A\ud83d')))
    routes = {(SEARCH, 'Drake A'): hit(900_000)}
    run, fake, _ = make_run(monkeypatch, client, routes)
    summary = run.run()
    assert summary['state'] == 'done'
    assert client.set_calls == [('s1', 5)]
    for _url, params in fake.calls:
        for value in params.values():
            if isinstance(value, str):
                value.encode('utf-8')  # never raises


def test_get_json_with_a_broken_character_does_not_crash_the_request():
    """The real request builder: a lone surrogate must not reach httpx."""
    assert navidrome_ratings.sendable('Drake A\ud83d') == 'Drake A'
    assert navidrome_ratings.sendable('Beyoncé 🔥') == 'Beyoncé 🔥'


@pytest.mark.parametrize('state', ['running', 'interrupted'])
def test_a_run_a_restart_cut_off_is_due_again_at_once(state):
    started = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)
    last = {'started_at': started.isoformat(), 'state': state}
    assert (
        navidrome_ratings.next_run_at({'repeat': 'monthly'}, last) == started
    )


# --- YouTube Music -----------------------------------------------------------


class FakePlays:
    """Stands in for PlayCounts. ``albums`` maps an album name to
    ``{title: plays}``, ``songs`` a title to plays, ``tops`` an artist to
    the top song's plays."""

    def __init__(self, albums=None, songs=None, tops=None, stop_at=None):
        self.albums = albums or {}
        self.songs = songs or {}
        self.tops = tops or {}
        self.stop_at = stop_at
        self.unreadable = ()
        self.failures = 0
        self.calls = []

    def album(self, artist, name, titles):
        self.calls.append(('album', artist, name))
        self.failures += name in self.unreadable
        by = {title_key(title): one for title, one in titles}
        return {
            (title_key(title), by.get(title_key(title), '')): plays
            for title, plays in self.albums.get(name, {}).items()
        }

    def song(self, artist, title, duration, album_artist=''):
        if title == self.stop_at:
            raise LookupStopped
        self.calls.append(('song', artist, title, duration, album_artist))
        return self.songs.get((title, artist), self.songs.get(title))

    def artist_top(self, artist):
        self.calls.append(('top', artist))
        top = self.tops.get(artist)
        if isinstance(top, Exception):
            raise top
        return top


def plays_run(monkeypatch, client, plays, **kwargs):
    def never(*_args, **_kwargs):
        raise AssertionError('Deezer was asked')

    monkeypatch.setattr(navidrome_ratings.deezer, '_get_json', never)
    options = {
        **navidrome_ratings.DEFAULTS,
        'source': 'youtube_music',
        **kwargs.pop('options', {}),
    }
    return navidrome_ratings.RatingRun(client, options, plays=plays, **kwargs)


def test_source_defaults_to_deezer_and_bad_values_are_cleaned():
    clean = navidrome_ratings.effective_settings
    assert clean({})['source'] == 'deezer'
    assert clean({'source': 'spotify'})['source'] == 'deezer'
    assert clean({'source': 'youtube_music'})['source'] == 'youtube_music'


@pytest.mark.parametrize(
    ('source', 'saved', 'used'),
    [
        ('deezer', 'absolute', 'absolute'),
        ('youtube_music', 'absolute', 'artist'),
        ('youtube_music', 'album', 'album'),
    ],
)
def test_worldwide_becomes_artist_only_for_youtube_music(source, saved, used):
    options = navidrome_ratings.effective_settings({
        'source': source,
        'grading': saved,
    })
    assert options['grading'] == saved
    assert navidrome_ratings.grading_for(options) == used


def test_youtube_music_rates_against_the_artist(monkeypatch):
    plays = {'A': 1000, 'B': 250, 'C': 50, 'D': 10, 'E': 5, 'F': 1}
    client = FakeClient(one_album(*[song(t, t) for t in plays]))
    fake = FakePlays(albums={'Views': plays}, tops={'Drake': 1000})
    result = plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == [
        ('A', 5),
        ('B', 5),
        ('C', 4),
        ('D', 3),
        ('E', 2),
        ('F', 1),
    ]
    assert result['source'] == 'youtube_music'
    assert result['rated'] == 6
    assert result['changes'][1]['rank'] == 250


def test_the_artists_own_album_can_hold_a_bigger_hit(monkeypatch):
    client = FakeClient(one_album(song('a', 'A'), song('b', 'B')))
    fake = FakePlays(
        albums={'Views': {'A': 4000, 'B': 900}}, tops={'Drake': 1000}
    )
    plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == [('a', 5), ('b', 4)]


def test_album_comparison_uses_the_album_top(monkeypatch):
    client = FakeClient(one_album(song('b', 'B')))
    options = {'grading': 'album'}
    fake = FakePlays(
        albums={'Views': {'A': 1000, 'B': 300, 'C': 1}},
        tops={'Drake': 100_000},
    )
    plays_run(monkeypatch, client, fake, options=options).run()
    assert client.set_calls == [('b', 5)]

    # Two counted songs say too little: the artist's top song decides.
    client = FakeClient(one_album(song('b', 'B')))
    fake.albums = {'Views': {'A': 1000, 'B': 300}}
    plays_run(monkeypatch, client, fake, options=options).run()
    assert client.set_calls == [('b', 1)]


def test_fully_skipped_album_makes_no_request(monkeypatch):
    client = FakeClient(one_album(song('a', 'A', rating=3)))
    fake = FakePlays()
    result = plays_run(monkeypatch, client, fake).run()
    assert fake.calls == []
    assert result['skipped_by']['already_rated'] == 1
    assert client.set_calls == []


def test_missing_track_is_searched_by_itself(monkeypatch):
    found = {**song('b', 'B'), 'artist': 'Wizkid', 'duration': 180}
    client = FakeClient(one_album(song('a', 'A'), found))
    fake = FakePlays(
        albums={'Views': {'A': 1000}}, songs={'B': 60}, tops={'Drake': 1000}
    )
    plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == [('a', 5), ('b', 4)]
    assert ('song', 'Wizkid', 'B', 180, 'Drake') in fake.calls


@pytest.mark.parametrize(
    ('count', 'top', 'given'),
    [
        (999, 1_000_001, []),
        (1000, 1_000_001, [('a', 1)]),
        (999, 5000, [('a', 4)]),
    ],
)
def test_tiny_count_beside_a_huge_artist_is_not_found(
    monkeypatch, count, top, given
):
    client = FakeClient(one_album(song('a', 'A')))
    fake = FakePlays(songs={'A': count}, tops={'Drake': top})
    result = plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == given
    assert result['not_found'] == (0 if given else 1)


def test_lone_single_without_artist_top_is_not_found(monkeypatch):
    client = FakeClient(one_album(song('a', 'A')))
    fake = FakePlays(albums={'Views': {'A': 1000}})
    result = plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == []
    assert result['unmatched'] == ['Drake – Views – A']

    # Three counted songs are enough to compare with each other.
    fake.albums = {'Views': {'A': 100, 'B': 1000, 'C': 5}}
    plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == [('a', 4)]


def test_various_artists_uses_each_songs_artist(monkeypatch):
    songs = [
        {**song('a', 'A'), 'artist': 'Abba'},
        {**song('b', 'B'), 'artist': 'Blur'},
    ]
    client = FakeClient(one_album(*songs, artist='Various Artists'))
    fake = FakePlays(
        albums={'Views': {'A': 100, 'B': 100}},
        tops={'Abba': 100, 'Blur': 10_000, 'Various Artists': 1},
    )
    plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == [('a', 5), ('b', 3)]


def test_unknown_album_artist_falls_back_to_the_songs_artist(monkeypatch):
    songs = [{**song('a', 'A'), 'artist': 'Arijit Singh'}]
    client = FakeClient(one_album(*songs, artist='Some Films Ltd'))
    fake = FakePlays(
        albums={'Views': {'A': 100}}, tops={'Arijit Singh': 10_000}
    )
    plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == [('a', 3)]


def test_stop_midway_does_not_mark_the_album_done(monkeypatch):
    client = FakeClient(one_album(song('a', 'A'), song('b', 'B')))
    fake = FakePlays(songs={'A': 5}, tops={'Drake': 5}, stop_at='B')
    done = []
    result = plays_run(monkeypatch, client, fake, album_done=done.append).run()
    assert result['state'] == 'stopped'
    assert done == []


def test_youtube_music_preview_writes_nothing(monkeypatch):
    client = FakeClient(one_album(song('a', 'A', rating=2)))
    fake = FakePlays(albums={'Views': {'A': 100}}, tops={'Drake': 100})
    result = plays_run(
        monkeypatch,
        client,
        fake,
        preview=True,
        options={'skip_rated': False},
    ).run()
    assert client.set_calls == []
    assert (result['changes'][0]['was'], result['changes'][0]['stars']) == (
        2,
        5,
    )


def test_a_failed_artist_lookup_gives_no_stars(monkeypatch):
    # Against each other these would get 5 stars, whatever the artist's
    # real hits have.
    client = FakeClient(one_album(*[song(t, t) for t in 'ABC']))
    fake = FakePlays(
        albums={'Views': {'A': 1000, 'B': 900, 'C': 800}},
        tops={'Drake': NoAnswer()},
    )
    result = plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == []
    assert result['not_found'] == 3


def test_an_album_that_could_not_be_read_is_not_marked_done(monkeypatch):
    client = FakeClient(one_album(song('a', 'A')))
    fake = FakePlays()
    fake.unreadable = ('Views',)
    done = []
    plays_run(monkeypatch, client, fake, album_done=done.append).run()
    assert done == []


def test_same_title_by_two_artists_is_searched_for_each(monkeypatch):
    songs = [
        {**song('a', 'Hello'), 'artist': 'Adele'},
        {**song('b', 'Hello'), 'artist': 'Tiny'},
    ]
    client = FakeClient(one_album(*songs, artist='Various Artists'))
    fake = FakePlays(
        songs={('Hello', 'Adele'): 3000, ('Hello', 'Tiny'): 2},
        tops={'Adele': 3000, 'Tiny': 900},
    )
    plays_run(monkeypatch, client, fake).run()
    assert client.set_calls == [('a', 5), ('b', 1)]
