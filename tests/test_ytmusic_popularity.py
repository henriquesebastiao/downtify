"""Play counts from YouTube Music for the star ratings (no network)."""

from __future__ import annotations

import pytest
from ytmusicapi.exceptions import YTMusicServerError

from downtify.integrations import ytmusic_popularity as pop


def _browse(counts):
    """A top songs page whose rows have these play counts."""

    return [
        {
            'musicResponsiveListItemRenderer': {
                'playlistItemData': {'videoId': f'v{i}'},
                'flexColumns': [
                    {
                        'musicResponsiveListItemFlexColumnRenderer': {
                            'text': {'runs': [{'text': f'{count} plays'}]}
                        }
                    }
                ],
            }
        }
        for i, count in enumerate(counts)
    ]


def _answer(value):
    if isinstance(value, list) and value and isinstance(value[0], Exception):
        value = value.pop(0) if len(value) > 1 else value[0]
    if isinstance(value, Exception):
        raise value
    return value


class FakeYTM:
    """Answers by request; an exception as an answer is raised."""

    def __init__(self, searches=None, albums=None, artists=None, tops=None):
        self.searches = searches or {}
        self.albums = albums or {}
        self.artists = artists or {}
        self.tops = tops or {}
        self.calls = []
        self.probe = []

    def search(self, query, filter=None, limit=20):
        self.calls.append(('search', filter, query))
        if query == pop.PROBE_QUERY:
            return _answer(self.probe)
        return _answer(self.searches.get((filter, query), []))

    def get_album(self, browse_id):
        self.calls.append(('album', browse_id))
        return _answer(self.albums.get(browse_id, {'tracks': []}))

    def get_artist(self, channel_id):
        self.calls.append(('artist', channel_id))
        return _answer(self.artists.get(channel_id, {}))

    def _send_request(self, endpoint, body):
        self.calls.append((endpoint, body['browseId']))
        return _answer(self.tops.get(body['browseId'], []))


def counts(fake, cancelled=lambda: False):
    sleeps = []
    return pop.PlayCounts(
        fake, sleep=sleeps.append, cancelled=cancelled
    ), sleeps


def album_hit(browse_id, title, *artists, kind='Album'):
    return {
        'browseId': browse_id,
        'title': title,
        'type': kind,
        'artists': [{'name': a} for a in artists],
    }


def track(title, views, *artists):
    return {
        'title': title,
        'views': views,
        'artists': [{'name': a} for a in artists],
    }


def song_hit(title, views, seconds=200, artist='Drake'):
    return {
        'title': title,
        'views': views,
        'duration_seconds': seconds,
        'artists': [{'name': artist}],
    }


@pytest.mark.parametrize(
    ('plays', 'stars'),
    [
        (1000, 5),
        (250, 5),
        (249, 4),
        (50, 4),
        (49, 3),
        (10, 3),
        (9, 2),
        (5, 2),
        (4, 1),
        (1, 1),
    ],
)
def test_scale_edges(plays, stars):
    assert pop.stars_from_plays(plays, 1000) == stars


@pytest.mark.parametrize(
    ('one', 'other', 'same'),
    [
        ('Kesariya (From "Brahmastra")', 'Kesariya', True),
        ('Kesariya - From "Brahmastra"', 'Kesariya', True),
        ('One Dance (feat. Wizkid)', 'One Dance', True),
        ('cold/mess', 'cold / mess', True),
        ('Déjà Vu', 'Deja vu', True),
        ('Yellow (Live)', 'Yellow', False),
        ('Yellow (Remix)', 'Yellow', False),
        ('की', 'का', False),
        ('÷', '×', False),
    ],
)
def test_title_key(one, other, same):
    assert (pop.title_key(one) == pop.title_key(other)) is same


def test_same_artist():
    assert pop.same_artist('Drake', ['drake'])
    assert pop.same_artist('Drake, Rihanna', ['Rihanna'])
    assert pop.same_artist(
        'Tyler, The Creator & Kali Uchis', ['Tyler, The Creator']
    )
    assert not pop.same_artist('Eminem', ['M'])
    assert not pop.same_artist('Drake Bell', ['Drake'])
    assert not pop.same_artist('', [''])


def test_album_reads_every_track_in_two_requests():
    fake = FakeYTM(
        searches={
            ('albums', 'Drake Views'): [album_hit('b1', 'Views', 'Drake')]
        },
        albums={
            'b1': {
                'tracks': [
                    track('One Dance (feat. Wizkid)', '2.1B plays'),
                    track('Hype', '90M plays'),
                    track('No count', None),
                ]
            }
        },
    )
    plays, _ = counts(fake)
    songs = [('One Dance', 'Drake'), ('Hype', 'Drake')]
    assert plays.album('Drake', 'Views', songs) == {
        pop.title_key('One Dance'): 2_100_000_000,
        pop.title_key('Hype'): 90_000_000,
    }
    assert len(fake.calls) == 2


@pytest.mark.parametrize(('shared', 'found'), [(2, True), (1, False)])
def test_album_by_another_artist_needs_half_the_titles(shared, found):
    titles = ['A1', 'B2', 'C3', 'D4']
    fake = FakeYTM(
        searches={
            ('albums', 'Pritam Film'): [album_hit('b1', 'Film', 'Arijit')]
        },
        albums={
            'b1': {
                'tracks': [
                    track(t, '5M plays', 'Pritam', 'Arijit')
                    for t in titles[:shared]
                ]
            }
        },
    )
    plays, _ = counts(fake)
    songs = [(title, 'Arijit') for title in titles]
    assert bool(plays.album('Pritam', 'Film', songs)) is found


def test_a_cover_with_the_albums_name_is_not_the_album():
    # The artist's own single isn't among the results.
    fake = FakeYTM(
        searches={
            ('albums', 'Gotye Used to Know'): [
                album_hit('b1', 'Used to Know', 'Kevin', kind='Single')
            ]
        },
        albums={'b1': {'tracks': [track('Used to Know', '511K', 'Kevin')]}},
    )
    plays, _ = counts(fake)
    songs = [('Used to Know', 'Gotye')]
    assert plays.album('Gotye', 'Used to Know', songs) == {}


def test_a_single_is_left_to_the_song_search():
    # An artist can have several singles of one song (a live one, a
    # re-upload); the search finds the most played.
    fake = FakeYTM(
        searches={
            ('albums', 'Cohen Hallelujah'): [
                album_hit('b1', 'Hallelujah', 'Cohen', kind='Single')
            ]
        },
        albums={'b1': {'tracks': [track('Hallelujah', '179K', 'Cohen')]}},
    )
    plays, _ = counts(fake)
    songs = [('Hallelujah', 'Cohen')]
    assert plays.album('Cohen', 'Hallelujah', songs) == {}
    assert ('album', 'b1') not in fake.calls


@pytest.mark.parametrize('library', [['Dil'], ['Dil', 'Kabira', 'Ilahi']])
def test_a_small_reupload_does_not_hide_the_film_album(library):
    fake = FakeYTM(
        searches={
            ('albums', 'Pritam Film'): [
                album_hit('b1', 'Film', 'Pritam', kind='Single'),
                album_hit('b2', 'Film', 'Various Artists'),
            ]
        },
        albums={
            'b1': {'tracks': [track('Dil', '29K plays', 'Pritam')]},
            'b2': {
                'tracks': [
                    track('Dil', '637M plays', 'Pritam', 'Benny'),
                    track('Kabira', '771M plays', 'Pritam', 'Rekha'),
                    track('Ilahi', '343M plays', 'Pritam', 'Arijit'),
                ]
            },
        },
    )
    plays, _ = counts(fake)
    found = plays.album('Pritam', 'Film', [(t, 'Benny') for t in library])
    assert found[pop.title_key('Dil')] == 637_000_000


def test_a_compilation_is_checked_song_by_song():
    # "Various Artists" names nobody: a same-named compilation of
    # covers isn't the library's.
    songs = [('bad guy', 'Billie'), ('Hello', 'Adele')]
    fake = FakeYTM(
        searches={
            ('albums', 'Various Artists Hits'): [
                album_hit('b1', 'Hits', 'Various Artists')
            ]
        },
        albums={
            'b1': {
                'tracks': [
                    track('bad guy', '5K plays', 'Cover Band'),
                    track('Hello', '2B plays', 'Adele'),
                ]
            }
        },
    )
    plays, _ = counts(fake)
    assert plays.album('Various Artists', 'Hits', songs) == {
        pop.title_key('Hello'): 2_000_000_000
    }


def test_remix_does_not_lend_its_plays():
    fake = FakeYTM(
        searches={('albums', 'Drake X'): [album_hit('b1', 'X', 'Drake')]},
        albums={
            'b1': {
                'tracks': [
                    track('Song', '100 plays'),
                    track('Song (Remix)', '900 plays'),
                ]
            }
        },
    )
    plays, _ = counts(fake)
    found = plays.album(
        'Drake', 'X', [('Song', 'Drake'), ('Song (Remix)', 'Drake')]
    )
    assert found[pop.title_key('Song')] == 100
    assert found[pop.title_key('Song (Remix)')] == 900


def test_song_takes_the_most_played_match():
    fake = FakeYTM(
        searches={
            ('songs', 'Drake Hype'): [
                song_hit('Hype', '528'),
                song_hit('Hype', '90M'),
                song_hit('Hype', '3B', artist='Someone'),
                song_hit('Hype (Live)', '4B'),
            ]
        }
    )
    plays, _ = counts(fake)
    assert plays.song('Drake', 'Hype', 200) == 90_000_000


@pytest.mark.parametrize(
    ('seconds', 'found'), [(210, 5000), (190, 5000), (211, None)]
)
def test_song_refuses_eleven_seconds_off(seconds, found):
    fake = FakeYTM(
        searches={('songs', 'Drake Hype'): [song_hit('Hype', '5K', seconds)]}
    )
    plays, _ = counts(fake)
    assert plays.song('Drake', 'Hype', 200) == found


def test_song_without_a_length_goes_by_title_and_artist():
    fake = FakeYTM(
        searches={('songs', 'Drake Hype'): [song_hit('Hype', '5K', 999)]}
    )
    plays, _ = counts(fake)
    assert plays.song('Drake', 'Hype', 0) == 5000


def test_song_may_be_by_the_album_artist():
    fake = FakeYTM(
        searches={
            ('songs', 'Arijit Hype'): [song_hit('Hype', '5K', artist='Pritam')]
        }
    )
    plays, _ = counts(fake)
    assert plays.song('Arijit', 'Hype', 200) is None
    assert plays.song('Arijit', 'Hype', 200, album_artist='Pritam') == 5000


def _artist_fake():
    return FakeYTM(
        searches={
            ('artists', 'Drake'): [
                {'artist': 'Drake Bell', 'browseId': 'UC0'},
                {'artist': 'Drake', 'browseId': 'UC1'},
            ]
        },
        artists={'UC1': {'songs': {'browseId': 'VLtop'}}},
        tops={'VLtop': _browse(['5M', '2.5B', '1K'])},
    )


def test_artist_top_is_looked_up_once():
    fake = _artist_fake()
    plays, _ = counts(fake)
    assert plays.artist_top('Drake') == 2_500_000_000
    assert plays.artist_top('drake') == 2_500_000_000
    assert len(fake.calls) == 3
    assert plays.artist_top('Nobody') is None
    assert plays.artist_top('Nobody') is None
    assert len(fake.calls) == 4


def test_artist_top_of_a_joint_credit_is_the_first_artists():
    fake = _artist_fake()
    plays, _ = counts(fake)
    assert plays.artist_top('Drake, 21 Savage') == 2_500_000_000


BUSY = YTMusicServerError('Server returned HTTP 503: Unavailable.\n')


@pytest.mark.parametrize('failure', [BUSY, OSError('down')])
def test_server_busy_is_retried_then_unavailable(failure):
    fake = FakeYTM(searches={('artists', 'Drake'): failure})
    fake.probe = failure
    plays, sleeps = counts(fake)
    with pytest.raises(pop.YTMusicUnavailable):
        plays.artist_top('Drake')
    assert sum(sleeps) == 5 + 15 + 30 + 60 + 120


def test_a_failure_is_waited_out():
    fake = _artist_fake()
    fake.tops['VLtop'] = [BUSY, _browse(['7K'])]
    plays, _ = counts(fake)
    assert plays.artist_top('Drake') == 7000


def test_one_bad_album_is_skipped_while_youtube_answers():
    fake = FakeYTM(
        searches={
            ('albums', 'Drake Views'): [album_hit('b1', 'Views', 'Drake')]
        },
        albums={'b1': BUSY},
    )
    plays, sleeps = counts(fake)
    assert plays.album('Drake', 'Views', [('Hype', 'Drake')]) == {}
    assert 15.0 not in sleeps


def test_a_refused_request_is_skipped_at_once():
    fake = FakeYTM(
        searches={
            ('artists', 'Drake'): YTMusicServerError(
                'Server returned HTTP 400: Bad Request.\n'
            )
        }
    )
    plays, _ = counts(fake)
    assert plays.artist_top('Drake') is None
    assert len(fake.calls) == 1


def test_twenty_unreadable_answers_stop_the_run():
    # The searches still work, only the album pages can't be read.
    fake = FakeYTM()
    for i in range(20):
        fake.searches['albums', f'Drake A{i}'] = [
            album_hit(f'b{i}', f'A{i}', 'Drake')
        ]
        fake.albums[f'b{i}'] = KeyError('contents')
    plays, _ = counts(fake)
    for i in range(19):
        assert plays.album('Drake', f'A{i}', [('x', 'Drake')]) == {}
    with pytest.raises(pop.YTMusicUnavailable):
        plays.album('Drake', 'A19', [('x', 'Drake')])


def test_a_readable_answer_starts_the_count_again():
    fake = FakeYTM()
    plays, _ = counts(fake)
    for i in range(60):
        fake.searches['songs', f'Drake S{i}'] = (
            [] if i % 15 == 14 else KeyError('x')
        )
        assert plays.song('Drake', f'S{i}', 0) is None


def test_rests_ten_seconds_after_a_hundred_requests():
    plays, sleeps = counts(FakeYTM())
    for i in range(100):
        plays.song('Drake', f'S{i}', 0)
    assert sum(sleeps) == pytest.approx(50)
    plays.song('Drake', 'S100', 0)
    assert sum(sleeps) == pytest.approx(60.5)


def test_cancel_during_a_wait():
    stop = []
    fake = FakeYTM(searches={('artists', 'Drake'): BUSY})
    plays = pop.PlayCounts(
        fake, sleep=stop.append, cancelled=lambda: bool(stop)
    )
    with pytest.raises(pop.LookupStopped):
        plays.artist_top('Drake')
    assert len(fake.calls) == 1
