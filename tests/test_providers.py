"""Tests for YouTube Music provider helpers."""

from __future__ import annotations

import pytest

from downtify.sources import providers
from downtify.sources.providers import (
    DEFAULT_COVER_RESOLUTION,
    _albums_match,
    _artists_overlap,
    _find_match_via_album,
    _pick_best,
    _titles_match,
    _upgrade_thumbnail,
    album_tracks_from_browse_id,
    artist_albums_from_channel_id,
    artist_full_top_songs_from_channel_id,
    artist_info_from_channel_id,
    artist_similar_from_channel_id,
    artist_top_albums_from_channel_id,
    artist_top_songs_from_channel_id,
    enrich_from_match,
    find_match,
    parse_youtube_url,
    playlist_cover_url_from_id,
    resolve_artist_id,
    search_albums,
    search_artists,
    set_cover_resolution,
    song_from_video_id,
    youtube_music_track_index_for_match,
)


def _song_row(title, artist, album, duration, video_id):
    return {
        'videoId': video_id,
        'title': title,
        'artists': [{'name': artist}],
        'album': {'name': album},
        'duration_seconds': duration,
    }


@pytest.fixture(autouse=True)
def clear_ytm_album_cache():
    """Isolate tests that manipulate the in-memory get_album cache."""

    providers._album_track_cache.clear()
    providers._album_meta_cache.clear()
    providers._album_browse_search_cache.clear()
    providers._album_search_artist_cache.clear()
    providers._omv_preference_cache.clear()
    providers._shared_video_cache.clear()
    providers._artist_channel_name_cache.clear()
    providers._artist_channel_name_failed.clear()
    yield
    providers._album_track_cache.clear()
    providers._album_meta_cache.clear()
    providers._album_browse_search_cache.clear()
    providers._album_search_artist_cache.clear()
    providers._omv_preference_cache.clear()
    providers._shared_video_cache.clear()
    providers._artist_channel_name_cache.clear()
    providers._artist_channel_name_failed.clear()


@pytest.fixture(autouse=True)
def no_real_youtube_search(monkeypatch):
    """find_match's standard-YouTube fallback must never hit the network;
    tests that exercise it override this stub with their own results."""

    monkeypatch.setattr(providers, '_youtube_search', lambda q, limit: [])


def test_enrich_from_match_backfills_artists_when_empty():
    song = {
        'name': 'Test Song',
        'artists': [],
        'source': 'spotify',
        'song_id': 'spotifyTrack1',
    }
    match = {
        'videoId': 'yt123',
        'title': 'Test Song',
        'artists': [{'name': 'AliasFromYT'}],
        'thumbnails': [{'url': 'https://example.com/t.jpg'}],
        'duration_seconds': 180,
    }
    out = enrich_from_match(song, match)
    assert out['artists'] == ['AliasFromYT']
    assert out['artist'] == 'AliasFromYT'


@pytest.mark.parametrize(
    ('url', 'canonical'),
    [
        (
            'https://www.soundcloud.com/artist/track?si=abc&utm_source=x',
            'https://soundcloud.com/artist/track',
        ),
        (
            'm.soundcloud.com/artist/track',
            'https://soundcloud.com/artist/track',
        ),
        (
            'https://soundcloud.com/artist/track/s-AbC123',
            'https://soundcloud.com/artist/track/s-AbC123',
        ),
    ],
)
def test_parse_soundcloud_url_accepts_tracks(url, canonical):
    assert providers.parse_soundcloud_url(url) == ('track', canonical)


@pytest.mark.parametrize(
    'url',
    [
        'https://soundcloud.com/artist/sets/album',
        'https://soundcloud.com/artist/likes',
        'https://soundcloud.com/artist/tracks',
        'https://soundcloud.com/discover/sets',
        'https://soundcloud.com/artist',
        'https://soundcloud.com/artist/track/extra',
        'https://on.soundcloud.com/AbC123',
        'https://soundcloud.com.evil.example/artist/track',
        'https://user:pw@soundcloud.com/artist/track',
        'ftp://soundcloud.com/artist/track',
        'artist track',
        '',
    ],
)
def test_parse_soundcloud_url_rejects_everything_else(url):
    assert providers.parse_soundcloud_url(url) is None


def test_soundcloud_track_url_of_a_song():
    url = 'https://soundcloud.com/artist/track'
    assert providers.soundcloud_track_url({'soundcloud_url': url}) == url
    assert (
        providers.soundcloud_track_url({'source': 'soundcloud', 'url': url})
        == url
    )
    # Only a SoundCloud song's own link counts.
    assert providers.soundcloud_track_url({'url': url}) is None
    assert providers.soundcloud_track_url({'source': 'spotify'}) is None


def _soundcloud_ydl(result, seen: list):
    class _YoutubeDL:
        def __init__(self, opts):
            seen.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        @staticmethod
        def extract_info(url, download=False, process=True):
            seen.append((url, download, process))
            if isinstance(result, Exception):
                raise result
            return result

    return _YoutubeDL


def test_soundcloud_track_metadata_uses_yt_dlp(monkeypatch):
    seen = []
    url = 'https://soundcloud.com/label/a-track'
    monkeypatch.setattr(
        providers.yt_dlp,
        'YoutubeDL',
        _soundcloud_ydl(
            {
                'id': '123',
                'title': 'A Track',
                'uploader': 'A Label',
                'artists': ['An Artist'],
                'genres': ['House'],
                'thumbnails': [
                    {'id': 't300x300', 'url': 'https://i1.sndcdn.com/a-t300'},
                    {'id': 't500x500', 'url': 'https://i1.sndcdn.com/a-t500'},
                    {'id': 'original', 'url': 'https://i1.sndcdn.com/a-orig'},
                ],
                'duration': 181.4,
                'release_timestamp': 1700000000,
                'webpage_url': url,
            },
            seen,
        ),
    )

    song = providers.soundcloud_track_from_url(f'{url}?si=share')

    # The metadata only: no format is picked, nothing is downloaded.
    assert seen[1] == (url, False, False)
    assert song == {
        'song_id': 'soundcloud:123',
        'name': 'A Track',
        'artists': ['An Artist'],
        'artist': 'An Artist',
        'album_name': 'A Track',
        'album_artist': 'An Artist',
        'cover_url': 'https://i1.sndcdn.com/a-t500',
        'duration': 181,
        'year': '2023',
        'release_date': '2023-11-14',
        'genre': 'House',
        'url': url,
        'soundcloud_url': url,
        'source': 'soundcloud',
    }


def test_soundcloud_track_metadata_falls_back_to_the_uploader(monkeypatch):
    monkeypatch.setattr(
        providers.yt_dlp,
        'YoutubeDL',
        _soundcloud_ydl(
            {'id': '1', 'title': 'Song', 'uploader': 'Someone'}, []
        ),
    )

    song = providers.soundcloud_track_from_url(
        'https://soundcloud.com/someone/song'
    )

    assert song['artists'] == ['Someone']
    assert not song['year']
    assert not song['cover_url']


def test_soundcloud_track_metadata_refuses_other_links():
    with pytest.raises(ValueError, match='Not a SoundCloud track'):
        providers.soundcloud_track_from_url(
            'https://soundcloud.com/artist/sets/album'
        )


def _entry(title, uploader='Artist', duration=200, slug='track'):
    return {
        'title': title,
        'uploader': uploader,
        'duration': duration,
        'url': f'https://soundcloud.com/{uploader.lower()}/{slug}',
    }


def test_find_match_soundcloud_filters_unrelated_results(monkeypatch):
    seen = []
    monkeypatch.setattr(
        providers.yt_dlp,
        'YoutubeDL',
        _soundcloud_ydl(
            {
                'entries': [
                    _entry('Track (Live)', slug='live'),
                    _entry('Track (Someone Remix)', slug='remix'),
                    _entry('Track', duration=30, slug='short'),
                    _entry('Track', uploader='Other', slug='other'),
                    _entry('Track', slug='track'),
                    _entry('Track', slug='reupload'),
                ]
            },
            seen,
        ),
    )

    assert (
        providers.find_match_soundcloud({
            'name': 'Track',
            'artists': ['Artist'],
            'duration': 200,
        })
        == 'https://soundcloud.com/artist/track'
    )
    assert seen[1][0] == 'scsearch10:Artist Track'


def test_find_match_soundcloud_takes_artist_dash_title_uploads(monkeypatch):
    monkeypatch.setattr(
        providers.yt_dlp,
        'YoutubeDL',
        _soundcloud_ydl(
            {
                'entries': [
                    _entry('Artist - Track [Free DL]', uploader='Label')
                ]
            },
            [],
        ),
    )

    assert (
        providers.find_match_soundcloud({
            'name': 'Track',
            'artists': ['Artist'],
        })
        == 'https://soundcloud.com/label/track'
    )


def test_find_match_soundcloud_keeps_a_wanted_remix(monkeypatch):
    monkeypatch.setattr(
        providers.yt_dlp,
        'YoutubeDL',
        _soundcloud_ydl(
            {'entries': [_entry('Track (Someone Remix)', slug='remix')]}, []
        ),
    )

    assert (
        providers.find_match_soundcloud({
            'name': 'Track (Someone Remix)',
            'artists': ['Artist'],
        })
        == 'https://soundcloud.com/artist/remix'
    )


def test_find_match_soundcloud_survives_a_failed_search(monkeypatch):
    monkeypatch.setattr(
        providers.yt_dlp,
        'YoutubeDL',
        _soundcloud_ydl(RuntimeError('HTTP Error 429'), []),
    )

    assert (
        providers.find_match_soundcloud({'name': 'Track', 'artists': ['A']})
        is None
    )


def test_soundcloud_match_preserves_non_latin_text():
    assert (
        providers._soundcloud_candidate_score(
            '東京',
            'Artist',
            0,
            {
                'title': '大阪',
                'uploader': 'Artist',
                'webpage_url': 'https://soundcloud.com/artist/osaka',
            },
        )
        is None
    )


def test_enrich_from_match_does_not_replace_existing_artists():
    song = {
        'name': 'Test Song',
        'artists': ['KeepMe'],
        'source': 'spotify',
    }
    match = {
        'videoId': 'yt123',
        'title': 'Test Song',
        'artists': [{'name': 'Other'}],
    }
    out = enrich_from_match(song, match)
    assert out['artists'] == ['KeepMe']


def test_enrich_from_match_sets_track_index_from_album(monkeypatch):
    def fake_cached(browse_id: str):
        assert browse_id == 'MPREb_test'
        return (
            [
                {'videoId': 'aaaaaaaaaaa', 'trackNumber': 1},
                {'videoId': 'bbbbbbbbbbb', 'trackNumber': 2},
            ],
            12,
        )

    monkeypatch.setattr(
        providers, '_cached_album_tracks_and_count', fake_cached
    )
    match = {
        'videoId': 'bbbbbbbbbbb',
        'title': 'B-side',
        'album': {'name': 'Test LP', 'id': 'MPREb_test'},
    }
    out = enrich_from_match({'name': 'B-side', 'source': 'spotify'}, match)
    assert out['track_number'] == 2
    assert out['album_track_total'] == 12


def test_youtube_music_track_number_zero_falls_back_to_list_position(
    monkeypatch,
):
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _browse_id: (
            [{'videoId': 'ccccccccccc', 'trackNumber': 0}],
            None,
        ),
    )
    n, total = youtube_music_track_index_for_match(
        {'videoId': 'ccccccccccc', 'album': {'name': '', 'id': 'x'}},
        None,
    )
    assert n == 1
    assert total == 1


def test_youtube_music_no_album_id_returns_no_track(monkeypatch):
    monkeypatch.setattr(
        providers, '_album_browse_id_from_search', lambda *_: ''
    )
    assert youtube_music_track_index_for_match(
        {'videoId': 'solo', 'album': {'name': 'Loose singles only'}},
        None,
    ) == (None, None)


def test_enrich_preserves_preset_track_number(monkeypatch):
    def fake_cached(_browse_id: str):
        return ([{'videoId': 'vin', 'trackNumber': 2}], 9)

    monkeypatch.setattr(
        providers, '_cached_album_tracks_and_count', fake_cached
    )
    monkeypatch.setattr(
        providers, '_album_browse_id', lambda *_args, **_kw: 'any'
    )
    out = enrich_from_match(
        {'track_number': 7, 'album_track_total': 11},
        {'videoId': 'vin', 'album': {'id': 'mbid'}},
    )
    assert out['track_number'] == 7
    assert out['album_track_total'] == 11


def _stub_album_lookup(monkeypatch, year: str) -> None:
    """Resolve every match to one cached album carrying ``year``."""

    monkeypatch.setattr(
        providers, '_cached_album_tracks_and_count', lambda _b: ([], None)
    )
    monkeypatch.setattr(
        providers, '_album_browse_id', lambda *_args, **_kw: 'MPREb_year'
    )
    providers._album_meta_cache['MPREb_year'] = {
        'title': 'Homework',
        'year': year,
        'type': 'Album',
        'thumbnails': [],
        'artists': ['Daft Punk'],
    }


def test_enrich_from_match_fills_year_from_cached_album_meta(monkeypatch):
    _stub_album_lookup(monkeypatch, '1997')
    out = enrich_from_match(
        {'name': 'Around the World', 'source': 'spotify'},
        {'videoId': 'ytyear00001', 'title': 'Around the World'},
    )
    assert out['year'] == '1997'
    assert out['release_date'] == '1997'


def test_enrich_from_match_keeps_year_already_on_the_song(monkeypatch):
    _stub_album_lookup(monkeypatch, '1997')
    out = enrich_from_match(
        {
            'name': 'Around the World',
            'source': 'spotify',
            'year': '2001',
            'release_date': '2001-03-12',
        },
        {'videoId': 'ytyear00001', 'title': 'Around the World'},
    )
    assert out['year'] == '2001'
    assert out['release_date'] == '2001-03-12'


def test_enrich_from_match_ignores_non_four_digit_album_year(monkeypatch):
    _stub_album_lookup(monkeypatch, 'n/a')
    out = enrich_from_match(
        {'name': 'Around the World', 'source': 'spotify'},
        {'videoId': 'ytyear00001', 'title': 'Around the World'},
    )
    assert not out.get('year')
    assert not out.get('release_date')


# ── _artists_overlap ───────────────────────────────────────────────────────────


def test_artists_overlap_true_when_shared_artist():
    result = {'artists': [{'name': 'Mica Ferreira'}]}
    assert _artists_overlap(['Mica Ferreira'], result)


def test_artists_overlap_false_for_unrelated_artist():
    result = {'artists': [{'name': 'Kid Spirit'}, {'name': 'Maggie Szabo'}]}
    assert not _artists_overlap(['Mica Ferreira'], result)


def test_artists_overlap_true_when_any_credited_artist_matches():
    # A multi-artist target (e.g. a feature) only needs one match.
    result = {'artists': [{'name': 'Solenne'}]}
    assert _artists_overlap(['Solenne', 'Mica Ferreira'], result)


def test_artists_overlap_vacuously_true_without_target_artists():
    result = {'artists': [{'name': 'Anyone'}]}
    assert _artists_overlap([], result)
    assert _artists_overlap(None, result)


def test_artists_overlap_case_insensitive():
    result = {'artists': [{'name': 'MICA FERREIRA'}]}
    assert _artists_overlap(['mica ferreira'], result)


# ── _albums_match ─────────────────────────────────────────────────────────────


def test_albums_match_exact_casefold():
    assert _albums_match('Equilibristi', 'equilibristi')


def test_albums_match_tolerates_cosmetic_edition_suffix():
    # Regression: "Amber Field" must still match "Amber Field (Deluxe)"
    # — a reissue is the same release, not a different one.
    assert _albums_match('Amber Field', 'Amber Field (Deluxe)')
    assert _albums_match('Equilibristi', 'Equilibristi (Deluxe Edition)')
    assert _albums_match('Unplugged', 'Unplugged [Remastered 2011]')


def test_albums_match_rejects_version_qualified_suffix():
    # "Live" (and friends) mark a genuinely different recording, so
    # unlike a cosmetic edition tag it is never tolerated.
    assert not _albums_match('Nevermind', 'Nevermind - Live')


def test_albums_match_rejects_different_albums():
    assert not _albums_match(
        'Equilibristi', 'Ferretti Bruno Conti Live al Foro Italico'
    )


def test_albums_match_short_names_do_not_collide():
    assert not _albums_match('RIP', 'Drip')


def test_albums_match_empty_is_false():
    assert not _albums_match('', 'Equilibristi')
    assert not _albums_match('Equilibristi', '')


# ── _pick_best album disambiguation ───────────────────────────────────────────


def test_pick_best_prefers_correct_album_over_closer_duration():
    # The "La mia strada" case: the wrong (live) take has the *closer*
    # duration, so without the album signal it would win.
    correct = _song_row(
        'La mia strada', 'Marco Ferretti', 'Equilibristi', 240, 'right'
    )
    wrong = _song_row(
        'La mia strada',
        'Marco Ferretti',
        'Ferretti Bruno Conti Live al Foro Italico',
        238,
        'wrong',
    )
    best = _pick_best(
        [wrong, correct],
        target_duration=238,
        target_title='La mia strada',
        target_artists=['Marco Ferretti'],
        target_album='Equilibristi',
    )
    assert best['videoId'] == 'right'


def test_pick_best_without_album_is_unchanged():
    # No target album → duration remains the tiebreaker (legacy behaviour).
    a = _song_row('La mia strada', 'Marco Ferretti', 'Equilibristi', 240, 'a')
    b = _song_row('La mia strada', 'Marco Ferretti', 'Live', 238, 'b')
    best = _pick_best(
        [a, b],
        target_duration=238,
        target_title='La mia strada',
        target_artists=['Marco Ferretti'],
    )
    assert best['videoId'] == 'b'


def test_pick_best_prefers_exact_album_match():
    correct = _song_row('Song', 'Artist', 'The Album', 200, 'right')
    other = _song_row('Song', 'Artist', 'Some Compilation', 200, 'other')
    best = _pick_best(
        [other, correct],
        target_duration=200,
        target_title='Song',
        target_artists=['Artist'],
        target_album='The Album',
    )
    assert best['videoId'] == 'right'


def test_pick_best_does_not_penalise_albumless_video_results():
    # `videos`-filter fallback rows have no album; they must stay eligible
    # when nothing else matches the album.
    only = {
        'videoId': 'vid',
        'title': 'Song',
        'artists': [{'name': 'Artist'}],
        'duration_seconds': 200,
    }
    best = _pick_best(
        [only],
        target_duration=200,
        target_title='Song',
        target_artists=['Artist'],
        target_album='Some Album',
    )
    assert best['videoId'] == 'vid'


# ── _titles_match ─────────────────────────────────────────────────────────────


def test_titles_match_exact_casefold():
    assert _titles_match('Quiet Static', 'quiet static')


def test_titles_match_tolerates_only_whitespace_differences():
    assert _titles_match('Quiet  Static', 'Quiet Static')


def test_titles_match_tolerates_cosmetic_suffix():
    # A cosmetic edition tag (remaster, radio edit, …) does not make it
    # a different recording, so the bare title still matches.
    assert _titles_match(
        'Quiet Static - Remastered 2023', 'Quiet Static - Remastered 2023'
    )
    assert _titles_match('Quiet Static - Remastered 2023', 'Quiet Static')
    assert _titles_match('Song (Radio Edit)', 'Song')


def test_titles_match_rejects_unrelated_titles():
    assert not _titles_match('Quiet Static', 'Paper Weight')
    assert not _titles_match('Quiet Static', 'Faint Signal')


def test_titles_match_short_names_do_not_collide():
    assert not _titles_match('U', 'You & We')


def test_titles_match_rejects_containment():
    # Regression: "Storm - Live" must not match "A Perfect Storm" just
    # because the base name ("storm") is a substring of the candidate.
    assert not _titles_match('Storm - Live', 'A Perfect Storm')
    assert not _titles_match('Storm', 'A Perfect Storm')


def test_titles_match_live_target_rejects_studio_candidate():
    # Regression: "Wait It Out - Live" was matching the plain studio
    # "Wait It Out" hit, downloading the wrong (non-live) recording
    # under live metadata.
    assert not _titles_match('Wait It Out - Live', 'Wait It Out')


def test_titles_match_accepts_differently_formatted_live_tag():
    # Spotify's "- Live" and YouTube Music's "(Live)" name the same take;
    # rejecting it failed whole live albums/playlists. A different take
    # ("Live at …") is still a different title.
    assert _titles_match('Wait It Out - Live', 'Wait It Out (Live)')
    assert _titles_match('Wait It Out - Live', 'Wait It Out - Live')
    assert not _titles_match(
        'Wait It Out - Live', 'Wait It Out (Live at Wembley)'
    )


@pytest.mark.parametrize(
    ('target', 'candidate', 'expected'),
    [
        # A title that itself contains " - " still matches its upload with
        # a "(feat. …)" suffix (#433).
        (
            'Tu - Na Sever, Ya - Na Yug',
            'Tu - Na Sever, Ya - Na Yug (feat. Ирина Билык)',
            True,
        ),
        ('Song - Remastered 2011', 'Song (Remastered 2011)', True),
        ('Yellow - Live', 'Yellow (Live)', True),
        ('Tubarões - Ao Vivo', 'Tubarões', False),
        ('Yellow', 'Yellow - Live', False),
        ('A - B', 'A - B (Live)', False),
        # Text that continues the shared dash segment names another take.
        ('Wait It Out - Live', 'Wait It Out - Live at Wembley', False),
        ('A - B', 'A - B - Bonus', False),
        ('U', 'Unplugged', False),
    ],
)
def test_titles_match_title_with_dash_and_feat_suffix(
    target, candidate, expected
):
    assert _titles_match(target, candidate) is expected


@pytest.mark.parametrize(
    ('target', 'candidate', 'expected'),
    [
        # One catalog credits the guests before the version tag, the other
        # after it, and they don't always name the same ones.
        (
            'Lantern Road (feat. Ines Baur, Tom Okoye & Vale) (Metal Cover)',
            'Lantern Road (Metal Cover) (feat. Ines Baur & Tom Okoye)',
            True,
        ),
        # A guest written into the title, and once more in brackets.
        (
            'Paper Doll (Metal Version)',
            'Paper Doll feat. Ines Baur (feat. Ines Baur & Tom Okoye)',
            True,
        ),
        ('Paper Doll [ft. Ines Baur] (Live)', 'Paper Doll (Live)', True),
        # What is left still has to name the same recording.
        (
            'Paper Doll (feat. Ines Baur)',
            'Paper Doll (Live) (feat. Ines Baur)',
            False,
        ),
        (
            'Paper Doll (feat. Ines Baur) (Live)',
            'Paper Doll (feat. Tom Okoye)',
            False,
        ),
        (
            'Paper Doll (feat. Ines Baur)',
            'Glass Doll (feat. Ines Baur)',
            False,
        ),
        # A title that is nothing but a credit matches no other one.
        ('(feat. Ines Baur)', '(feat. Tom Okoye)', False),
        # Outside brackets only the dotted abbreviation is a credit.
        ('Six Ft Under (Demo)', 'Six (Demo)', False),
    ],
)
def test_titles_match_ignores_featuring_credits(target, candidate, expected):
    assert _titles_match(target, candidate) is expected


def test_titles_match_studio_target_rejects_live_candidate():
    # The mirror case: a plain studio target must not accept a live take.
    assert not _titles_match('Wait It Out', 'Wait It Out (Live)')


def test_titles_match_rejects_remix_for_plain_target():
    # Regression: "Fernglow" must not match "Fernglow (DJ Koze Remix)" — a
    # remix is a different recording, not just a different pressing.
    assert not _titles_match('Fernglow', 'Fernglow (DJ Koze Remix)')


def test_titles_match_qualifier_words_are_word_bounded():
    # The word "Olive" contains the letters "live" but is not the
    # qualifier "live" — the check on the extra suffix text must use
    # word boundaries, not a bare substring search.
    assert _titles_match('Storm', 'Storm (Olive Edition)')


# ── _pick_best rejects title-mismatched candidates ────────────────────────────


def test_pick_best_rejects_all_candidates_with_wrong_title():
    # Reproduces the "Quiet Static" bug: YouTube Music returns only unrelated
    # songs by the same artist with plausible durations/artist overlap, and
    # none of them should be accepted.
    candidates = [
        _song_row('Steps We Never Made', 'Mica Ferreira', '', 307, 'a'),
        _song_row('Faint Signal', 'Mica Ferreira', '', 161, 'b'),
        _song_row('Paper Weight', 'Mica Ferreira', '', 172, 'c'),
    ]
    best = _pick_best(
        candidates,
        target_duration=172,
        target_title='Quiet Static - Remastered 2023',
        target_artists=['Mica Ferreira'],
    )
    assert best is None


def test_pick_best_rejects_title_collision_across_unrelated_artists():
    # Regression: "Fallen Wires" exists as three unrelated songs
    # (Mica Ferreira's own bonus track, Solenne's "Nightfall" track, and a
    # Kid Spirit & Maggie Szabo single). None of the wrong-artist hits
    # should win just for having the closer duration to the target.
    kid_spirit = _song_row(
        'Fallen Wires', 'Kid Spirit', 'Fallen Wires', 165, 'wrong-close'
    )
    avicii = _song_row(
        'Fallen Wires', 'Solenne', 'Nightfall', 233, 'wrong-far'
    )
    best = _pick_best(
        [kid_spirit, avicii],
        target_duration=118,
        target_title='Fallen Wires',
        target_artists=['Mica Ferreira'],
    )
    assert best is None


def test_pick_best_accepts_featured_artist_not_in_candidate_list():
    # A target with multiple credited artists (e.g. a feature) must
    # still match a candidate that only lists one of them.
    candidate = _song_row('Fallen Wires', 'Solenne', 'Nightfall', 233, 'right')
    best = _pick_best(
        [candidate],
        target_duration=233,
        target_title='Fallen Wires',
        target_artists=['Solenne', 'Mica Ferreira'],
    )
    assert best['videoId'] == 'right'


def test_pick_best_accepts_guests_credited_after_the_version_tag():
    # The source names the guests before "(Metal Cover)"; YouTube Music
    # names them after it, in the title only, and lists the main act alone.
    candidate = _song_row(
        'Lantern Road (Metal Cover) (feat. Ines Baur & Tom Okoye)',
        'Solenne',
        '',
        639,
        'right',
    )
    best = _pick_best(
        [candidate],
        target_duration=638,
        target_title=(
            'Lantern Road (feat. Ines Baur, Tom Okoye & Vale) (Metal Cover)'
        ),
        target_artists=['Solenne', 'Ines Baur', 'Tom Okoye', 'Vale'],
    )
    assert best is not None
    assert best['videoId'] == 'right'


def test_pick_best_rejects_containment_match():
    # Regression: "Storm - Live" was matching "A Perfect Storm" (an
    # unrelated song) via substring containment on the base title.
    candidates = [
        _song_row('A Perfect Storm', 'Mica Ferreira', '', 185, 'wrong'),
    ]
    best = _pick_best(
        candidates,
        target_duration=185,
        target_title='Storm - Live',
        target_artists=['Mica Ferreira'],
    )
    assert best is None


def test_pick_best_rejects_remix_when_no_plain_take_available():
    # Regression: "Fernglow" (from the "Amber Field (Deluxe)" bonus disc)
    # only turns up as "Fernglow (DJ Koze Remix)" on YouTube Music — a
    # different recording, so this must error rather than download it.
    candidates = [
        _song_row(
            'Fernglow (DJ Koze Remix)',
            'Mica Ferreira',
            'Amber Field (Deluxe)',
            363,
            'remix',
        ),
    ]
    best = _pick_best(
        candidates,
        target_duration=154,
        target_title='Fernglow',
        target_artists=['Mica Ferreira'],
        target_album='Amber Field',
    )
    assert best is None


def test_pick_best_accepts_deluxe_album_for_plain_target():
    # The album counterpart of the same regression: the correct plain
    # take lives on the "(Deluxe)" reissue and must still be accepted.
    candidates = [
        _song_row(
            'Fernglow', 'Mica Ferreira', 'Amber Field (Deluxe)', 154, 'right'
        ),
    ]
    best = _pick_best(
        candidates,
        target_duration=154,
        target_title='Fernglow',
        target_artists=['Mica Ferreira'],
        target_album='Amber Field',
    )
    assert best['videoId'] == 'right'


def test_pick_best_prefers_exact_title_match_over_studio_take():
    # Regression: "Wait It Out - Live" / "North Bend - Live" were matching
    # the plain studio hit from the Driftlight album instead of the actual
    # live recording, even when an exactly-titled live take was present
    # among the search results.
    studio = _song_row(
        'North Bend', 'Mica Ferreira', 'Driftlight', 441, 'studio'
    )
    live = _song_row(
        'North Bend - Live', 'Mica Ferreira', 'After Hours', 430, 'live'
    )
    best = _pick_best(
        [studio, live],
        target_duration=430,
        target_title='North Bend - Live',
        target_artists=['Mica Ferreira'],
    )
    assert best['videoId'] == 'live'


def test_pick_best_errors_out_when_only_studio_take_available():
    # No live-tagged candidate exists at all → must not silently fall
    # back to the studio recording.
    studio_only = [
        _song_row('Wait It Out', 'Mica Ferreira', 'Driftlight', 200, 'studio'),
    ]
    best = _pick_best(
        studio_only,
        target_duration=200,
        target_title='Wait It Out - Live',
        target_artists=['Mica Ferreira'],
    )
    assert best is None


def test_pick_best_accepts_title_matching_candidate_among_noise():
    candidates = [
        _song_row('Paper Weight', 'Mica Ferreira', '', 172, 'wrong'),
        _song_row(
            'Quiet Static - Remastered 2023',
            'Mica Ferreira',
            'Driftlight',
            172,
            'right',
        ),
    ]
    best = _pick_best(
        candidates,
        target_duration=172,
        target_title='Quiet Static - Remastered 2023',
        target_artists=['Mica Ferreira'],
        target_album='Driftlight',
    )
    assert best['videoId'] == 'right'


# ── find_match errors the song instead of downloading a mismatch ─────────────


class _FakeYTM:
    def __init__(self, results):
        self._results = results

    def search(self, query, filter=None, limit=10):
        return self._results


class _FakeYTMByFilter:
    """Routes ``search()`` results by the ``filter`` kwarg, so tests can
    tell find_match's staged search attempts (unfiltered top-result,
    `songs`, `videos`) apart."""

    def __init__(self, by_filter):
        self._by_filter = by_filter

    def search(self, query, filter=None, limit=10):
        return self._by_filter.get(filter, [])


def test_find_match_uses_unfiltered_top_result_when_present(monkeypatch):
    # Regression: "Fallen Wires (Remastered 2023)" (like "Held Together" and
    # "Hollow Anchor") is absent from the `songs`-filtered
    # search entirely, but resolves instantly as the unfiltered "Top
    # result" — find_match must try that first.
    top_result = {
        'category': 'Top result',
        'resultType': 'song',
        'videoId': 'right',
        'title': 'Fallen Wires',
        'artists': [{'name': 'Mica Ferreira'}],
        'duration_seconds': 118,
    }
    songs_filtered = [
        _song_row('Fallen Wires', 'Kid Spirit', 'Fallen Wires', 165, 'wrong'),
        _song_row('Fallen Wires', 'Solenne', 'Nightfall', 233, 'also-wrong'),
    ]
    fake = _FakeYTMByFilter({None: [top_result], 'songs': songs_filtered})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, match = find_match({
        'name': 'Fallen Wires',
        'artists': ['Mica Ferreira'],
        'duration': 118,
    })
    assert video_id == 'right'


def test_find_match_ignores_non_song_or_video_top_result(monkeypatch):
    # An album/artist/playlist Top result must not short-circuit the
    # match; find_match should fall through to the filtered search.
    top_result = {
        'category': 'Top result',
        'resultType': 'artist',
        'browseId': 'x',
    }
    songs_filtered = [
        _song_row(
            'Fallen Wires', 'Mica Ferreira', 'Fallen Wires', 118, 'right'
        ),
    ]
    fake = _FakeYTMByFilter({None: [top_result], 'songs': songs_filtered})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, match = find_match({
        'name': 'Fallen Wires',
        'artists': ['Mica Ferreira'],
        'duration': 118,
    })
    assert video_id == 'right'


def test_find_match_falls_through_when_top_result_fails_gates(monkeypatch):
    # Same strictness as everywhere else: a Top result that doesn't pass
    # the title/artist gates is not accepted just for being "Top result".
    top_result = {
        'category': 'Top result',
        'resultType': 'song',
        'videoId': 'wrong',
        'title': 'Something Else Entirely',
        'artists': [{'name': 'Unrelated Artist'}],
        'duration_seconds': 118,
    }
    songs_filtered = [
        _song_row(
            'Fallen Wires', 'Mica Ferreira', 'Fallen Wires', 118, 'right'
        ),
    ]
    fake = _FakeYTMByFilter({None: [top_result], 'songs': songs_filtered})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, match = find_match({
        'name': 'Fallen Wires',
        'artists': ['Mica Ferreira'],
        'duration': 118,
    })
    assert video_id == 'right'


def test_find_match_returns_none_when_no_title_matches(monkeypatch):
    # Only the `songs` filter is exercised; `videos` fallback is unused here
    # since `songs` already returned non-empty results. No `album_name` is
    # given, so the album-tracklist fallback short-circuits immediately
    # rather than attempting a real network call.
    fake = _FakeYTM([
        _song_row('Steps We Never Made', 'Mica Ferreira', '', 307, 'a'),
        _song_row('Faint Signal', 'Mica Ferreira', '', 161, 'b'),
        _song_row('Paper Weight', 'Mica Ferreira', '', 172, 'c'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, match = find_match({
        'name': 'Quiet Static - Remastered 2023',
        'artists': ['Mica Ferreira'],
        'duration': 172,
    })
    assert video_id is None
    assert match is None


def test_find_match_rejects_title_collision_across_unrelated_artists(
    monkeypatch,
):
    # Regression: "Fallen Wires" turns up as three unrelated songs; the
    # fallback loop must reject the wrong-artist hits just like
    # _pick_best does, rather than picking "the first result" by title
    # alone. No album_name here, so the tracklist fallback is a no-op.
    fake = _FakeYTM([
        _song_row('Fallen Wires', 'Kid Spirit', 'Fallen Wires', 165, 'wrong'),
        _song_row('Fallen Wires', 'Solenne', 'Nightfall', 233, 'also-wrong'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, match = find_match({
        'name': 'Fallen Wires',
        'artists': ['Mica Ferreira'],
        'duration': 118,
    })
    assert video_id is None
    assert match is None


def test_find_match_falls_back_to_album_tracklist_when_search_misses(
    monkeypatch,
):
    # End-to-end reproduction of the "Held Together" bug: YouTube Music's own
    # "artist + title" search for "Mica Ferreira Held Together" never returns
    # "Held Together" among its results (confirmed against production logs) —
    # find_match must fall back to the album tracklist and still resolve
    # the correct video.
    fake = _FakeYTM([
        _song_row('Hollow Anchor', 'Mica Ferreira', 'Driftlight', 207, 'x'),
        _song_row('North Bend', 'Mica Ferreira', 'Driftlight', 162, 'y'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    monkeypatch.setattr(
        providers,
        '_find_match_via_album',
        lambda song: (
            'TzIpcPo8UIo',
            {'videoId': 'TzIpcPo8UIo', 'title': 'Held Together'},
        ),
    )
    video_id, match = find_match({
        'name': 'Held Together',
        'album_name': 'Driftlight',
        'artists': ['Mica Ferreira'],
        'duration': 226,
    })
    assert video_id == 'TzIpcPo8UIo'
    assert match['title'] == 'Held Together'


def test_find_match_returns_none_when_album_fallback_also_fails(monkeypatch):
    fake = _FakeYTM([
        _song_row('Paper Weight', 'Mica Ferreira', 'Driftlight', 172, 'c'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    monkeypatch.setattr(
        providers, '_find_match_via_album', lambda song: (None, None)
    )
    video_id, match = find_match({
        'name': 'Held Together',
        'album_name': 'Driftlight',
        'artists': ['Mica Ferreira'],
        'duration': 226,
    })
    assert video_id is None
    assert match is None


# ── find_match title-first query retry ───────────────────────────────────────


class _FakeYTMByQuery:
    """Routes ``search()`` results by query text and records every query,
    so tests can tell the artist-first and title-first searches apart."""

    def __init__(self, by_query):
        self._by_query = by_query
        self.queries = []

    def search(self, query, filter=None, limit=10):
        self.queries.append(query)
        return self._by_query.get(query, [])


def _no_album_fallback(song):
    return None, None


def test_find_match_retries_title_first_when_artist_first_misses(
    monkeypatch,
):
    fake = _FakeYTMByQuery({
        'Mica Ferreira Held Together': [
            _song_row('Hollow Anchor', 'Mica Ferreira', '', 207, 'x'),
        ],
        'Held Together Mica Ferreira': [
            _song_row('Held Together', 'Mica Ferreira', '', 226, 'right'),
        ],
    })
    monkeypatch.setattr(providers, '_ytm', lambda: fake)

    def _boom(song):
        raise AssertionError('album fallback must not run after a hit')

    monkeypatch.setattr(providers, '_find_match_via_album', _boom)
    video_id, match = find_match({
        'name': 'Held Together',
        'artists': ['Mica Ferreira'],
        'duration': 226,
    })
    assert video_id == 'right'
    assert match['title'] == 'Held Together'
    assert fake.queries[0] == 'Mica Ferreira Held Together'
    assert 'Held Together Mica Ferreira' in fake.queries


def test_find_match_skips_title_first_query_after_artist_first_hit(
    monkeypatch,
):
    fake = _FakeYTMByQuery({
        'Mica Ferreira Held Together': [
            _song_row('Held Together', 'Mica Ferreira', '', 226, 'right'),
        ],
    })
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, _ = find_match({
        'name': 'Held Together',
        'artists': ['Mica Ferreira'],
        'duration': 226,
    })
    assert video_id == 'right'
    assert 'Held Together Mica Ferreira' not in fake.queries


def test_find_match_title_first_joins_all_artists(monkeypatch):
    fake = _FakeYTMByQuery({})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    monkeypatch.setattr(providers, '_find_match_via_album', _no_album_fallback)
    assert find_match({
        'name': 'Azulejo - Ao Vivo',
        'artists': ['Mayke & Rodrigo', 'Clayton & Romário'],
        'duration': 142,
    }) == (None, None)
    assert set(fake.queries) == {
        'Mayke & Rodrigo Clayton & Romário Azulejo - Ao Vivo',
        'Azulejo - Ao Vivo Mayke & Rodrigo Clayton & Romário',
    }


def test_find_match_without_artists_searches_only_once_per_stage(
    monkeypatch,
):
    fake = _FakeYTMByQuery({})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    monkeypatch.setattr(providers, '_find_match_via_album', _no_album_fallback)
    assert find_match({'name': 'Held Together', 'artists': []}) == (
        None,
        None,
    )
    assert set(fake.queries) == {'Held Together'}
    # top result + songs + videos, and no repeated title-first round.
    assert len(fake.queries) == 3


def test_find_match_album_fallback_runs_after_both_query_orders_miss(
    monkeypatch,
):
    fake = _FakeYTMByQuery({})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    seen = []

    def _album(song):
        seen.append(list(fake.queries))
        return 'album-vid', {'videoId': 'album-vid', 'title': 'Held Together'}

    monkeypatch.setattr(providers, '_find_match_via_album', _album)
    video_id, _ = find_match({
        'name': 'Held Together',
        'album_name': 'Driftlight',
        'artists': ['Mica Ferreira'],
        'duration': 226,
    })
    assert video_id == 'album-vid'
    assert 'Held Together Mica Ferreira' in seen[0]


# ── find_match standard-YouTube fallback ─────────────────────────────────────


def _yt_entry(video_id, title, channel, duration, **extra):
    return {
        'id': video_id,
        'title': title,
        'channel': channel,
        'duration': duration,
        **extra,
    }


def _stub_youtube(monkeypatch, entries):
    calls = []

    def _search(query, limit):
        calls.append(query)
        return entries

    monkeypatch.setattr(providers, '_youtube_search', _search)
    return calls


_HIPS = {
    'name': "Hips Don't Lie (feat. Wyclef Jean)",
    'artists': ['Shakira', 'Wyclef Jean'],
    'duration': 218,
}


def test_find_match_falls_back_to_youtube_when_music_has_nothing(
    monkeypatch,
):
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTM([]))
    _stub_youtube(
        monkeypatch,
        [
            _yt_entry(
                'yt-right',
                'Shakira - Hips Don’t Lie (featuring Wyclef Jean) '
                '(Official 4K Video) ft. Wyclef Jean',
                'Shakira',
                219,
            )
        ],
    )
    video_id, match = find_match(_HIPS)
    assert video_id == 'yt-right'
    # A standard-YouTube hit carries no catalog metadata to enrich from.
    assert match is None


def test_find_match_replaces_weak_music_match_with_closer_youtube_hit(
    monkeypatch,
):
    # The reported bug: YouTube Music only has the dubbed version, which
    # shares title and artist but not length; YouTube has the original.
    fake = _FakeYTMByFilter({
        'songs': [_song_row('Song', 'Artist', '', 245, 'ytm-dub')],
    })
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    _stub_youtube(
        monkeypatch,
        [_yt_entry('yt-original', 'Artist - Song (Official Audio)', 'x', 201)],
    )
    video_id, match = find_match({
        'name': 'Song',
        'artists': ['Artist'],
        'duration': 200,
    })
    assert video_id == 'yt-original'
    assert match is None


def test_find_match_keeps_weak_music_match_when_youtube_is_not_closer(
    monkeypatch,
):
    row = _song_row('Song', 'Artist', '', 215, 'ytm-hit')
    monkeypatch.setattr(
        providers, '_ytm', lambda: _FakeYTMByFilter({'songs': [row]})
    )
    _stub_youtube(
        monkeypatch, [_yt_entry('yt-far', 'Artist - Song', 'Artist', 222)]
    )
    video_id, match = find_match({
        'name': 'Song',
        'artists': ['Artist'],
        'duration': 200,
    })
    assert video_id == 'ytm-hit'
    assert match is row


def test_find_match_skips_youtube_when_music_match_is_strong(monkeypatch):
    row = _song_row('Song', 'Artist', '', 203, 'ytm-hit')
    monkeypatch.setattr(
        providers, '_ytm', lambda: _FakeYTMByFilter({'songs': [row]})
    )

    def _boom(query, limit):
        raise AssertionError('YouTube must not be searched')

    monkeypatch.setattr(providers, '_youtube_search', _boom)
    video_id, _ = find_match({
        'name': 'Song',
        'artists': ['Artist'],
        'duration': 200,
    })
    assert video_id == 'ytm-hit'


def test_find_match_returns_none_when_youtube_search_fails(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTM([]))

    def _boom(query, limit):
        raise RuntimeError('network down')

    monkeypatch.setattr(providers, '_youtube_search', _boom)
    assert find_match({'name': 'Song', 'artists': ['Artist']}) == (
        None,
        None,
    )


def test_youtube_fallback_rejects_variants_hidden_by_title_noise(
    monkeypatch,
):
    # "(Instrumental Audio)" / "(8D Audio)" would be stripped as "audio"
    # noise before the title gate — the variant check must see the raw
    # title first.
    _stub_youtube(
        monkeypatch,
        [
            _yt_entry('inst', 'Artist - Song (Instrumental Audio)', 'x', 200),
            _yt_entry('8d', 'Artist - Song (8D Audio)', 'x', 200),
        ],
    )
    assert providers._find_match_via_youtube({
        'name': 'Song',
        'artists': ['Artist'],
        'duration': 200,
    }) == (None, None)


def test_youtube_fallback_enforces_duration_cap(monkeypatch):
    _stub_youtube(
        monkeypatch,
        [_yt_entry('long', 'Artist - Song (Official Video)', 'x', 260)],
    )
    assert providers._find_match_via_youtube({
        'name': 'Song',
        'artists': ['Artist'],
        'duration': 200,
    }) == (None, None)


def test_youtube_fallback_rejects_unrelated_artist_and_other_language(
    monkeypatch,
):
    _stub_youtube(
        monkeypatch,
        [
            _yt_entry('other', 'Someone Else - Song', 'Someone Else', 200),
            _yt_entry('es', 'Artist - Song (Spanish Version)', 'x', 200),
            _yt_entry(
                'live', 'Artist - Song', 'Artist', 200, live_status='is_live'
            ),
        ],
    )
    assert providers._find_match_via_youtube({
        'name': 'Song',
        'artists': ['Artist'],
        'duration': 200,
    }) == (None, None)


def test_youtube_fallback_credits_topic_channel_as_artist(monkeypatch):
    calls = _stub_youtube(
        monkeypatch, [_yt_entry('topic', 'Song', 'Artist - Topic', 199)]
    )
    assert providers._find_match_via_youtube({
        'name': 'Song',
        'artists': ['Artist'],
        'duration': 200,
    }) == ('topic', 1)
    assert calls == ['Artist Song']


def test_youtube_entry_to_result_splits_combined_artist_credit():
    result = providers._youtube_entry_to_result(
        _yt_entry(
            'id1',
            'Florence and the Machine & Artist B - Song (Lyric Video)',
            'SomeChannelVEVO',
            180,
        )
    )
    names = [a['name'] for a in result['artists']]
    assert 'Florence and the Machine & Artist B' in names
    assert 'Artist B' in names
    assert 'SomeChannel' in names
    assert result['title'] == 'Song'
    assert result['duration_seconds'] == 180


@pytest.mark.parametrize(
    ('spotify_title', 'ytm_title'),
    [
        ('Tubarões - Ao Vivo', 'Tubarões (Ao Vivo)'),
        (
            'Ai Cowboy - BeM Interior, Ao Vivo',
            'Ai Cowboy (BeM Interior, Ao Vivo)',
        ),
        (
            'Voltinha de Trator (Bom de Cama) - Ao Vivo',
            'Voltinha de Trator (Bom de Cama) (Ao Vivo)',
        ),
        ('Yellow - Live', 'Yellow (Live)'),
        ('Song - Remastered 2011', 'Song (Remastered 2011)'),
    ],
)
def test_titles_match_spotify_dash_suffix_vs_parenthesised(
    spotify_title, ytm_title
):
    # Regression: 17 of 19 tracks of a live sertanejo playlist failed with
    # "Could not find a YouTube match" — Spotify's "Title - Ao Vivo"
    # never matched YouTube Music's "Title (Ao Vivo)", on either site.
    assert _titles_match(spotify_title, ytm_title)
    assert _titles_match(ytm_title, spotify_title)


def test_titles_match_keeps_live_and_studio_apart():
    assert not _titles_match('Tubarões - Ao Vivo', 'Tubarões')
    assert not _titles_match('Tubarões', 'Tubarões (Ao Vivo)')
    assert not _titles_match('Canción', 'Canción (En Vivo)')


@pytest.mark.parametrize(
    ('target', 'candidate'),
    [
        # Native script + romanization, uploaded by the artist.
        ('Kuchizuke Diamond', 'くちづけDiamond - Kuchizuke Diamond'),
        # "Game OST - Title (edition) - Artist" fan upload.
        (
            'Smash Hit Theme',
            'Smash Hit OST - Smash Hit Theme Full Version - Douglas Holmquist',
        ),
        ('Tubarões - Ao Vivo', 'Diego & Victor Hugo - Tubarões (Ao Vivo)'),
    ],
)
def test_titles_match_accepts_title_as_dash_segment(target, candidate):
    assert _titles_match(target, candidate)
    assert _titles_match(candidate, target)


@pytest.mark.parametrize(
    ('target', 'candidate'),
    [
        # A segment shorter than the title is a different, broader name.
        ('Smash Hit Theme', 'Smash Hit - All Boss Soundtracks - Artist'),
        # The other segments name a different recording.
        ('Yellow', 'Yellow - Live'),
        ('Yellow', 'Coldplay - Yellow - Remix'),
        ('Tubarões - Ao Vivo', 'Diego & Victor Hugo - Tubarões'),
        # Title merely contained in a segment.
        ('Storm', 'Artist - A Perfect Storm'),
    ],
)
def test_titles_match_segment_rejections(target, candidate):
    assert not _titles_match(target, candidate)


def test_artists_overlap_ignores_leading_the():
    # Regression: Spotify's "Eden Project" vs YouTube Music's
    # "The Eden Project" failed "Crazy in Love".
    assert _artists_overlap(
        ['Eden Project'], {'artists': [{'name': 'The Eden Project'}]}
    )
    assert _artists_overlap(
        ['The Beatles'], {'artists': [{'name': 'Beatles, and Someone'}]}
    )
    assert not _artists_overlap(
        ['Eden Project'], {'artists': [{'name': 'EDEN'}]}
    )


def test_youtube_fallback_credits_artist_from_any_title_segment(monkeypatch):
    # Regression: "Smash Hit Theme" only exists as a fan upload whose
    # title ends with the artist and whose channel isn't the artist.
    _stub_youtube(
        monkeypatch,
        [
            _yt_entry(
                'looping',
                'Smash Hit OST - Smash Hit Theme (Looping) - Douglas Holmquist',
                'Den1136',
                77,
            ),
            _yt_entry(
                'full',
                'Smash Hit OST - Smash Hit Theme Full Version - '
                'Douglas Holmquist',
                'Den1136',
                89,
            ),
            _yt_entry(
                'talk', 'How I wrote the Smash Hit Theme music', 'x', 315
            ),
        ],
    )
    assert providers._find_match_via_youtube({
        'name': 'Smash Hit Theme',
        'artists': ['Douglas Holmquist'],
        'duration': 88,
    }) == ('full', 1)


def test_find_match_accepts_artist_upload_with_romanized_segment(
    monkeypatch,
):
    top = [
        {
            'resultType': 'video',
            'videoId': 'fan',
            'title': 'Kuchizuke Diamond - WEAVER「Opening Full Lyrics」',
            'artists': [{'name': 'VE4MIX'}],
        },
        {
            'resultType': 'video',
            'videoId': 'weaver',
            'title': 'くちづけDiamond - Kuchizuke Diamond',
            'artists': [{'name': 'WEAVER'}],
        },
    ]
    fake = _FakeYTMByFilter({None: top})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, _ = find_match({
        'name': 'Kuchizuke Diamond',
        'artists': ['WEAVER'],
        'duration': 236,
    })
    assert video_id == 'weaver'


def test_artists_overlap_splits_packed_credit():
    packed = {
        'artists': [
            {'name': 'JIRAYAUAI, DOUTH!, VITOR BUENO, and SAM SAM'},
        ]
    }
    assert _artists_overlap(['JIRAYAUAI', 'Douth!'], packed)
    assert _artists_overlap(['Sam Sam'], packed)
    assert not _artists_overlap(['Ana Castela'], packed)
    duo = {'artists': [{'name': 'Rionegro & Solimões'}]}
    assert _artists_overlap(['Rionegro & Solimões'], duo)


def test_find_match_resolves_dash_suffixed_live_title(monkeypatch):
    fake = _FakeYTMByFilter({
        'songs': [
            _song_row(
                'Azulejo (Ao Vivo)', 'Clayton & Romário', '', 143, 'right'
            ),
        ],
    })
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, match = find_match({
        'name': 'Azulejo - Ao Vivo',
        'artists': ['Mayke & Rodrigo', 'Clayton & Romário'],
        'duration': 142,
    })
    assert video_id == 'right'
    assert match['title'] == 'Azulejo (Ao Vivo)'


def test_titles_match_rejects_other_language_version():
    assert not _titles_match('Song', 'Song (Spanish Version)')
    assert not _titles_match('Song', 'Song (Versión en Español)')
    assert _titles_match('Song', 'Song (Remastered 2011)')


# ── _album_title_hints ────────────────────────────────────────────────────────


def test_album_title_hints_empty_when_nothing_known():
    # Regression: an empty `song['album_name']` used to still get appended
    # as a hint (an empty string isn't already "in" an empty list), which
    # degraded the later album search down to just the artist name.
    assert providers._album_title_hints({}, {'album_name': ''}) == []
    assert providers._album_title_hints({}, None) == []


def test_album_title_hints_includes_match_album():
    match = {'album': {'name': 'Driftlight'}}
    assert providers._album_title_hints(match, None) == ['Driftlight']


def test_album_title_hints_includes_song_album_name():
    assert providers._album_title_hints({}, {'album_name': 'Driftlight'}) == [
        'Driftlight'
    ]


def test_album_title_hints_dedupes_case_insensitively():
    match = {'album': {'name': 'Driftlight'}}
    song = {'album_name': 'driftlight'}
    assert providers._album_title_hints(match, song) == ['Driftlight']


# ── _album_browse_id_from_search ────────────────────────────────────────────────


def _album_result(browse_id, title, artist='Turf Rebels'):
    return {
        'title': title,
        'browseId': browse_id,
        'artists': [{'name': artist}],
    }


def test_album_browse_id_from_search_returns_empty_without_hints(
    monkeypatch,
):
    def _boom(*_a, **_kw):
        raise AssertionError(
            'should not search when there is no title hint at all'
        )

    monkeypatch.setattr(providers, '_ytm', _boom)
    assert not providers._album_browse_id_from_search({}, {'album_name': ''})


def test_album_browse_id_from_search_picks_matching_title_not_first_result(
    monkeypatch,
):
    # Regression: a real "Shut The Lights Off" (Turf Rebels) download got
    # tagged with the album "LOCAL HERO" instead. The albums search returned
    # LOCAL HERO first (most prominent/relevant Turf Rebels album) and the
    # matching code used to always accept whatever result came first,
    # regardless of whether its title matched what we were looking for.
    fake = _FakeYTM([
        _album_result('MPREb_fenian', 'LOCAL HERO'),
        _album_result('MPREb_brits', 'Shut The Lights Off'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    browse_id = providers._album_browse_id_from_search(
        {'artists': [{'name': 'Turf Rebels'}]},
        {'album_name': 'Shut The Lights Off', 'artists': ['Turf Rebels']},
    )
    assert browse_id == 'MPREb_brits'


def test_album_browse_id_from_search_returns_empty_when_no_title_matches(
    monkeypatch,
):
    # None of the search results actually match the hint we're looking
    # for — must not fall back to "the first result anyway".
    fake = _FakeYTM([
        _album_result('MPREb_fenian', 'LOCAL HERO'),
        _album_result('MPREb_fineart', 'Fine Art'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    browse_id = providers._album_browse_id_from_search(
        {'artists': [{'name': 'Turf Rebels'}]},
        {'album_name': 'Shut The Lights Off', 'artists': ['Turf Rebels']},
    )
    assert not browse_id


# ── _find_match_via_album ─────────────────────────────────────────────────────


def test_find_match_via_album_finds_track_missing_from_text_search(
    monkeypatch,
):
    monkeypatch.setattr(
        providers,
        '_album_browse_id_from_search',
        lambda *_a, **_kw: 'MPREb_r66dI91cUVz',
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _browse_id: (
            [
                {'videoId': 'eAX90iTkiPk', 'title': 'Quiet Static'},
                {'videoId': 'TzIpcPo8UIo', 'title': 'Held Together'},
            ],
            10,
        ),
    )
    video_id, match = _find_match_via_album({
        'name': 'Held Together',
        'album_name': 'Driftlight',
        'artists': ['Mica Ferreira'],
    })
    assert video_id == 'TzIpcPo8UIo'
    assert match['title'] == 'Held Together'


def test_find_match_via_album_returns_none_without_album_name(monkeypatch):
    def _boom(*_a, **_kw):
        raise AssertionError('should not be called without an album name')

    monkeypatch.setattr(providers, '_album_browse_id_from_search', _boom)
    video_id, match = _find_match_via_album({
        'name': 'Held Together',
        'album_name': '',
        'artists': ['Mica Ferreira'],
    })
    assert video_id is None
    assert match is None


def test_find_match_via_album_returns_none_when_album_not_resolved(
    monkeypatch,
):
    monkeypatch.setattr(
        providers, '_album_browse_id_from_search', lambda *_a, **_kw: ''
    )
    video_id, match = _find_match_via_album({
        'name': 'Held Together',
        'album_name': 'Driftlight',
        'artists': ['Mica Ferreira'],
    })
    assert video_id is None
    assert match is None


def test_find_match_via_album_returns_none_when_title_absent_from_tracklist(
    monkeypatch,
):
    monkeypatch.setattr(
        providers,
        '_album_browse_id_from_search',
        lambda *_a, **_kw: 'MPREb_r66dI91cUVz',
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _browse_id: (
            [{'videoId': 'eAX90iTkiPk', 'title': 'Quiet Static'}],
            10,
        ),
    )
    video_id, match = _find_match_via_album({
        'name': 'Held Together',
        'album_name': 'Driftlight',
        'artists': ['Mica Ferreira'],
    })
    assert video_id is None
    assert match is None


def test_find_match_via_album_still_rejects_version_mismatch(monkeypatch):
    # Same qualifier-aware strictness as the direct search path: a remix
    # sitting in the tracklist must not stand in for the plain studio cut.
    monkeypatch.setattr(
        providers,
        '_album_browse_id_from_search',
        lambda *_a, **_kw: 'MPREb_pWSf6KQ4ms0',
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _browse_id: (
            [{'videoId': 'JOgU2SajisQ', 'title': 'Fernglow (DJ Koze Remix)'}],
            11,
        ),
    )
    video_id, match = _find_match_via_album({
        'name': 'Fernglow',
        'album_name': 'Amber Field',
        'artists': ['Mica Ferreira'],
    })
    assert video_id is None
    assert match is None


# ── parse_youtube_url ─────────────────────────────────────────────────────────


def test_parse_youtube_url_watch():
    assert parse_youtube_url(
        'https://music.youtube.com/watch?v=eAX90iTkiPk'
    ) == ('track', 'eAX90iTkiPk')


def test_parse_youtube_url_short_link():
    assert parse_youtube_url('https://youtu.be/eAX90iTkiPk') == (
        'track',
        'eAX90iTkiPk',
    )


def test_parse_youtube_url_plain_youtube_watch():
    assert parse_youtube_url(
        'https://www.youtube.com/watch?v=eAX90iTkiPk&t=5s'
    ) == ('track', 'eAX90iTkiPk')


def test_parse_youtube_url_album_browse():
    assert parse_youtube_url(
        'https://music.youtube.com/browse/MPREb_r66dI91cUVz'
    ) == ('album', 'MPREb_r66dI91cUVz')


def test_parse_youtube_url_album_playlist_form():
    assert parse_youtube_url(
        'https://music.youtube.com/playlist?list=OLAK5uy_l3gkZ6IpW'
    ) == ('album', 'OLAK5uy_l3gkZ6IpW')


def test_parse_youtube_url_artist_channel():
    assert parse_youtube_url(
        'https://music.youtube.com/channel/UCAjidy3vxRkgGVNIFqZMl_Q'
    ) == ('artist', 'UCAjidy3vxRkgGVNIFqZMl_Q')


def test_parse_youtube_url_rejects_non_youtube_url():
    assert parse_youtube_url('https://open.spotify.com/track/abc') is None


def test_parse_youtube_url_rejects_empty_string():
    assert parse_youtube_url('') is None


# ── _split_combined_featuring_artist ────────────────────────────────────────────


@pytest.mark.parametrize(
    'combined_name',
    [
        'Nova Ashworth feat. Wexler',
        'Nova Ashworth feat Wexler',
        'Nova Ashworth featuring Wexler',
        'Nova Ashworth ft. Wexler',
        'Nova Ashworth ft Wexler',
    ],
)
def test_split_combined_featuring_artist_recognizes_common_separators(
    combined_name,
):
    # Regression: YouTube Music sometimes returns a featuring track's
    # artists as a single combined-name entry (no separate channel id)
    # instead of one dict per artist — this used to land the track in the
    # wrong artist folder and tag it with the raw combined string.
    result = providers._split_combined_featuring_artist(
        [combined_name], ['Nova Ashworth']
    )
    assert result == ['Nova Ashworth', 'Wexler']


def test_split_combined_featuring_artist_splits_ampersand_separator():
    result = providers._split_combined_featuring_artist(
        ['Nova Ashworth & Wexler'], ['Nova Ashworth']
    )
    assert result == ['Nova Ashworth', 'Wexler']


@pytest.mark.parametrize(
    'combined_name',
    [
        # "and"/","/"with"/"x" are deliberately NOT treated as featuring
        # separators — they're too common inside real band names (e.g.
        # "Harbor and the Wren") to split safely even with the
        # known-album-artist anchor. "&" is handled separately (see
        # test_split_combined_featuring_artist_splits_ampersand_separator)
        # since it's re-enabled despite the same risk.
        'Nova Ashworth and Wexler',
        'Nova Ashworth, Wexler',
        'Nova Ashworth with Wexler',
        'Nova Ashworth x Wexler',
    ],
)
def test_split_combined_featuring_artist_ignores_ambiguous_separators(
    combined_name,
):
    result = providers._split_combined_featuring_artist(
        [combined_name], ['Nova Ashworth']
    )
    assert result == [combined_name]


def test_split_combined_featuring_artist_leaves_unrelated_name_alone():
    # Only split when prefixed by a *known* album artist — an unrelated
    # name that happens to contain "feat." must be left alone.
    result = providers._split_combined_featuring_artist(
        ['Random Artist feat. Someone'], ['Nova Ashworth']
    )
    assert result == ['Random Artist feat. Someone']


def test_split_combined_featuring_artist_leaves_multi_artist_list_alone():
    result = providers._split_combined_featuring_artist(
        ['Nova Ashworth', 'KYE'], ['Nova Ashworth']
    )
    assert result == ['Nova Ashworth', 'KYE']


def test_split_combined_featuring_artist_no_album_artists_known():
    result = providers._split_combined_featuring_artist(
        ['Nova Ashworth feat. Wexler'], []
    )
    assert result == ['Nova Ashworth feat. Wexler']


# ── _extract_title_featuring_artist ─────────────────────────────────────────────


def test_extract_title_featuring_artist_adds_missing_credit():
    # Regression: a real "Fine Art" (KNEECAP) track came back from
    # YouTube Music with artists=[{"name": "KNEECAP"}] only — no entry
    # at all for the featured artist named in the title.
    result = providers._extract_title_featuring_artist(
        'Better Way To Live (feat. Grian Chatten)', ['Turf Rebels']
    )
    assert result == ['Turf Rebels', 'Grian Chatten']


@pytest.mark.parametrize(
    'title',
    [
        'Song (feat. Guest Artist)',
        'Song (feat Guest Artist)',
        'Song (featuring Guest Artist)',
        'Song (ft. Guest Artist)',
        'Song (ft Guest Artist)',
        'Song [feat. Guest Artist]',
    ],
)
def test_extract_title_featuring_artist_recognizes_common_forms(title):
    result = providers._extract_title_featuring_artist(title, ['Main Act'])
    assert result == ['Main Act', 'Guest Artist']


def test_extract_title_featuring_artist_no_match_leaves_artists_unchanged():
    result = providers._extract_title_featuring_artist(
        'Plain Song Title', ['Main Act']
    )
    assert result == ['Main Act']


def test_extract_title_featuring_artist_skips_already_credited_artist():
    # The featured artist already has their own entry — don't duplicate.
    result = providers._extract_title_featuring_artist(
        'Song (feat. Guest Artist)', ['Main Act', 'Guest Artist']
    )
    assert result == ['Main Act', 'Guest Artist']


def test_extract_title_featuring_artist_case_insensitive_dedupe():
    result = providers._extract_title_featuring_artist(
        'Song (feat. GUEST ARTIST)', ['Main Act', 'Guest Artist']
    )
    assert result == ['Main Act', 'Guest Artist']


def test_extract_title_featuring_artist_handles_empty_title():
    assert providers._extract_title_featuring_artist('', ['Main Act']) == [
        'Main Act'
    ]


def test_result_to_song_adds_title_featuring_artist():
    # search_songs / find_match results go through the same title-based
    # featuring-artist backfill as album tracks.
    result = {
        'videoId': 'aaaaaaaaaaa',
        'title': 'Better Way To Live (feat. Grian Chatten)',
        'artists': [{'name': 'Turf Rebels'}],
        'duration_seconds': 177,
    }
    song = providers._result_to_song(result)
    assert song['artists'] == ['Turf Rebels', 'Grian Chatten']


def test_result_to_song_links_album_and_artists():
    # The search page links a row's album and artists to their YouTube
    # Music pages; an artist without a channel id stays plain text.
    result = {
        'videoId': 'aaaaaaaaaaa',
        'title': 'Innerbloom',
        'artists': [
            {'name': 'RÜFÜS DU SOL', 'id': 'UCabc'},
            {'name': 'Guest', 'id': None},
        ],
        'album': {'name': 'Bloom', 'id': 'MPREb_xyz'},
        'duration_seconds': 579,
    }
    song = providers._result_to_song(result)
    assert song['album_url'] == 'https://music.youtube.com/browse/MPREb_xyz'
    assert song['artist_urls'] == {
        'RÜFÜS DU SOL': 'https://music.youtube.com/channel/UCabc'
    }


def test_result_to_song_without_album_id_has_no_album_url():
    result = {
        'videoId': 'aaaaaaaaaaa',
        'title': 'Loose',
        'artists': [{'name': 'Someone'}],
        'album': {'name': 'Bloom'},
    }
    song = providers._result_to_song(result)
    assert not song['album_url']
    assert song['artist_urls'] == {}


# ── _prefer_official_audio_track ────────────────────────────────────────────────


def _search_hit(video_id, title, artist, video_type, duration_seconds=200):
    return {
        'videoId': video_id,
        'title': title,
        'artists': [{'name': artist}],
        'videoType': video_type,
        'duration_seconds': duration_seconds,
    }


def test_prefer_official_audio_track_swaps_omv_for_atv(monkeypatch):
    # A music-video (OMV) upload sometimes uses a different edit (extended
    # intro, spoken word, ...) than the actual album recording — prefer
    # the official-audio (ATV) upload of the same song when one exists.
    fake = _FakeYTM([
        _search_hit('omv-id', 'Song', 'Artist', 'MUSIC_VIDEO_TYPE_OMV', 240),
        _search_hit('atv-id', 'Song', 'Artist', 'MUSIC_VIDEO_TYPE_ATV', 200),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, duration = providers._prefer_official_audio_track(
        'omv-id', 240, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_OMV'
    )
    assert video_id == 'atv-id'
    assert duration == 200


def test_prefer_official_audio_track_leaves_non_omv_untouched(monkeypatch):
    def _boom(*_a, **_kw):
        raise AssertionError('should not search when track is not an OMV')

    monkeypatch.setattr(providers, '_ytm', _boom)
    video_id, duration = providers._prefer_official_audio_track(
        'atv-id', 200, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_ATV'
    )
    assert video_id == 'atv-id'
    assert duration == 200


def test_prefer_official_audio_track_keeps_omv_when_no_atv_found(
    monkeypatch,
):
    fake = _FakeYTM([
        _search_hit('omv-id', 'Song', 'Artist', 'MUSIC_VIDEO_TYPE_OMV', 240),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, duration = providers._prefer_official_audio_track(
        'omv-id', 240, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_OMV'
    )
    assert video_id == 'omv-id'
    assert duration == 240


def test_prefer_official_audio_track_rejects_wrong_title_match(monkeypatch):
    # An ATV result exists but for an unrelated song — must not swap to it.
    fake = _FakeYTM([
        _search_hit(
            'atv-id', 'Unrelated Song', 'Artist', 'MUSIC_VIDEO_TYPE_ATV'
        ),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, duration = providers._prefer_official_audio_track(
        'omv-id', 240, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_OMV'
    )
    assert video_id == 'omv-id'
    assert duration == 240


def test_prefer_official_audio_track_rejects_wrong_artist_match(monkeypatch):
    fake = _FakeYTM([
        _search_hit('atv-id', 'Song', 'Someone Else', 'MUSIC_VIDEO_TYPE_ATV'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    video_id, duration = providers._prefer_official_audio_track(
        'omv-id', 240, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_OMV'
    )
    assert video_id == 'omv-id'
    assert duration == 240


class _FakeYTMSearchRaises:
    @staticmethod
    def search(*_a, **_kw):
        raise RuntimeError('network blew up')


def test_prefer_official_audio_track_survives_search_exception(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMSearchRaises)
    video_id, duration = providers._prefer_official_audio_track(
        'omv-id', 240, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_OMV'
    )
    assert video_id == 'omv-id'
    assert duration == 240


def test_prefer_official_audio_track_caches_swap_per_video_and_title(
    monkeypatch,
):
    # Regression: album_tracks_from_browse_id gets called several times
    # over for the same album within a single download (once per caller
    # resolving the tracklist, once more server-side when the download
    # itself resolves it again) — without caching this by video id, every
    # one of those calls reruns a live search per music-video track, which
    # is most of what made an album slow to *start* downloading.
    calls = {'count': 0}

    class _CountingYTM:
        @staticmethod
        def search(*_a, **_kw):
            calls['count'] += 1
            return [
                _search_hit(
                    'atv-id', 'Song', 'Artist', 'MUSIC_VIDEO_TYPE_ATV', 200
                )
            ]

    monkeypatch.setattr(providers, '_ytm', _CountingYTM)
    for _ in range(3):
        video_id, duration = providers._prefer_official_audio_track(
            'omv-id', 240, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_OMV'
        )
        assert video_id == 'atv-id'
        assert duration == 200
    assert calls['count'] == 1


def test_prefer_official_audio_track_caches_no_match_result(monkeypatch):
    calls = {'count': 0}

    class _CountingYTM:
        @staticmethod
        def search(*_a, **_kw):
            calls['count'] += 1
            return []

    monkeypatch.setattr(providers, '_ytm', _CountingYTM)
    for _ in range(3):
        video_id, duration = providers._prefer_official_audio_track(
            'omv-id', 240, 'Song', ['Artist'], 'MUSIC_VIDEO_TYPE_OMV'
        )
        assert video_id == 'omv-id'
        assert duration == 240
    assert calls['count'] == 1


def test_prefer_official_audio_track_answers_each_title_on_its_own(
    monkeypatch,
):
    # Issue #662: an album listing gives "Divine Intervention (Choir)" and
    # "Divine Intervention (No Choir)" the same music video. Cached by the
    # video alone, the second title got the first one's official audio.
    hits = {
        'Divine Intervention (Choir)': 'choir-atv',
        'Divine Intervention (No Choir)': 'no-choir-atv',
    }

    class _ByTitleYTM:
        @staticmethod
        def search(query, **_kw):
            title = query.removeprefix('Two Steps from Hell ')
            return [
                _search_hit(
                    hits[title],
                    title,
                    'Two Steps from Hell',
                    'MUSIC_VIDEO_TYPE_ATV',
                )
            ]

    monkeypatch.setattr(providers, '_ytm', _ByTitleYTM)
    chosen = [
        providers._prefer_official_audio_track(
            'dx7WbhET7kk',
            300,
            title,
            ['Two Steps from Hell'],
            'MUSIC_VIDEO_TYPE_OMV',
        )[0]
        for title in hits
    ]
    assert chosen == ['choir-atv', 'no-choir-atv']


def test_album_track_song_prefers_official_audio(monkeypatch):
    # End-to-end: an album track whose own videoType is OMV gets swapped
    # to its ATV counterpart when building the song dict.
    fake = _FakeYTM([
        _search_hit('atv-id', 'Song', 'Artist', 'MUSIC_VIDEO_TYPE_ATV', 200),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    track = {
        'videoId': 'omv-id',
        'title': 'Song',
        'artists': [{'name': 'Artist'}],
        'trackNumber': 1,
        'duration_seconds': 240,
        'isExplicit': False,
        'videoType': 'MUSIC_VIDEO_TYPE_OMV',
    }
    song = providers._album_track_song(
        track, 'omv-id', 1, 1, {'title': 'Album', 'artists': ['Artist']}
    )
    assert song['song_id'] == 'atv-id'
    assert song['url'] == 'https://music.youtube.com/watch?v=atv-id'
    assert song['duration'] == 200


# ── album_tracks_from_browse_id ────────────────────────────────────────────────


def _album_track_row(video_id, title, track_number, artist='Mica Ferreira'):
    return {
        'videoId': video_id,
        'title': title,
        'artists': [{'name': artist}],
        'trackNumber': track_number,
        'duration_seconds': 200,
        'isExplicit': False,
    }


def test_album_tracks_from_browse_id_resolves_full_tracklist(monkeypatch):
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _browse_id: (
            [
                _album_track_row('aaaaaaaaaaa', 'Quiet Static', 1),
                _album_track_row('bbbbbbbbbbb', 'Held Together', 2),
            ],
            10,
        ),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _browse_id: {
            'title': 'Driftlight',
            'year': '2003',
            'thumbnails': [{'url': 'https://img/cover.jpg'}],
            'type': 'Album',
        },
    )
    songs = album_tracks_from_browse_id('MPREb_r66dI91cUVz')
    assert len(songs) == 2
    assert songs[0]['name'] == 'Quiet Static'
    assert songs[0]['album_name'] == 'Driftlight'
    assert songs[0]['track_number'] == 1
    assert songs[0]['album_track_total'] == 10
    assert songs[0]['year'] == '2003'
    assert songs[0]['source'] == 'youtube'
    assert songs[0]['song_id'] == 'aaaaaaaaaaa'
    assert songs[0]['release_type'] == 'Album'
    assert songs[1]['name'] == 'Held Together'
    assert songs[1]['track_number'] == 2


def _album_listing(monkeypatch, rows):
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _browse_id: (rows, len(rows)),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _browse_id: {'title': '40K HEAVY METAL', 'type': 'Album'},
    )


def test_album_tracks_from_browse_id_gives_shared_video_tracks_their_own(
    monkeypatch,
):
    # Issue #662: YouTube Music lists one music video for three different
    # songs of an album. Each title is searched for on its own: the one the
    # video is keeps it, the others get the song the search found.
    artist = 'Jonathan Young'
    _album_listing(
        monkeypatch,
        [
            _album_track_row('h21NK3f-9dc', 'Ultramarines', 1, artist),
            _album_track_row('h21NK3f-9dc', 'Death Korps of Krieg', 2, artist),
            _album_track_row('h21NK3f-9dc', 'Tyranids', 3, artist),
        ],
    )
    found = {
        'Ultramarines': 'h21NK3f-9dc',
        'Death Korps of Krieg': 'krieg-atv',
        'Tyranids': 'tyranids-atv',
    }
    queries = []

    class _ByTitleYTM:
        @staticmethod
        def search(query, **_kw):
            queries.append(query)
            title = query.removeprefix(f'{artist} ')
            return [
                _search_hit(
                    found[title], title, artist, 'MUSIC_VIDEO_TYPE_ATV', 180
                )
            ]

    monkeypatch.setattr(providers, '_ytm', _ByTitleYTM)
    songs = album_tracks_from_browse_id('MPREb_x')
    assert [s['song_id'] for s in songs] == [
        'h21NK3f-9dc',
        'krieg-atv',
        'tyranids-atv',
    ]
    assert songs[1]['url'] == 'https://music.youtube.com/watch?v=krieg-atv'
    assert songs[1]['duration'] == 180
    assert not any(s.get('_match_by_metadata') for s in songs)

    # The listing is read several times per download: searched once.
    album_tracks_from_browse_id('MPREb_x')
    assert len(queries) == 3


def test_album_tracks_from_browse_id_matches_unfound_shared_tracks_by_name(
    monkeypatch,
):
    # Nothing found for either title: the first keeps the listed video,
    # the other is downloaded by matching its name, with no length (the
    # listed one was the shared video's).
    _album_listing(
        monkeypatch,
        [
            _album_track_row('XIExyEe3WGI', 'I Know', 7, 'Eivør'),
            _album_track_row('XIExyEe3WGI', 'Eg Veit', 11, 'Eivør'),
        ],
    )
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTM([]))
    first, second = album_tracks_from_browse_id('MPREb_y')
    assert first['song_id'] == 'XIExyEe3WGI'
    assert not first.get('_match_by_metadata')
    assert first['duration'] == 200
    assert second['_match_by_metadata'] is True
    assert second['download_by_metadata'] is True
    assert second['duration'] == 0


def test_album_tracks_from_browse_id_splits_version_titles(monkeypatch):
    # "(History Version)" passes title matching against the plain title,
    # but it is another recording: searched for, and the exact title wins
    # over a plain-title hit listed first.
    _album_listing(
        monkeypatch,
        [
            _album_track_row('ddddddddddd', 'Varg', 1),
            _album_track_row('ddddddddddd', 'Varg (History Version)', 2),
        ],
    )

    class _ByTitleYTM:
        @staticmethod
        def search(query, **_kw):
            return [
                _search_hit(
                    'ddddddddddd',
                    'Varg',
                    'Mica Ferreira',
                    'MUSIC_VIDEO_TYPE_ATV',
                ),
                _search_hit(
                    'history-atv',
                    'Varg (History Version)',
                    'Mica Ferreira',
                    'MUSIC_VIDEO_TYPE_ATV',
                ),
            ]

    monkeypatch.setattr(providers, '_ytm', _ByTitleYTM)
    songs = album_tracks_from_browse_id('MPREb_v')
    assert [s['song_id'] for s in songs] == ['ddddddddddd', 'history-atv']


def test_album_tracks_from_browse_id_keeps_shared_video_of_one_song(
    monkeypatch,
):
    # Two listings of the same song (a reissue in a box set) may share a
    # video: nothing is searched.
    _album_listing(
        monkeypatch,
        [
            _album_track_row('ccccccccccc', 'Held Together', 1),
            _album_track_row('ccccccccccc', 'Held Together', 2),
        ],
    )

    def _no_search():
        raise AssertionError('one song: nothing to search')

    monkeypatch.setattr(providers, '_ytm', _no_search)
    songs = album_tracks_from_browse_id('MPREb_z')
    assert [s['song_id'] for s in songs] == ['ccccccccccc'] * 2
    assert not any(s.get('_match_by_metadata') for s in songs)


def test_album_tracks_from_browse_id_backfills_title_featuring_artist(
    monkeypatch,
):
    # Regression: a real "Fine Art" (KNEECAP) track, "Better Way To Live
    # (feat. Grian Chatten)", came back from YouTube Music with
    # artists=[{"name": "KNEECAP"}] only — no entry at all for the
    # featured artist, who is only named in the title. Unlike the
    # combined-name bug, there's nothing to split here; the featured
    # artist has to be read out of the title instead.
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: (
            [
                _album_track_row(
                    'aaaaaaaaaaa', 'PULSE WIRE', 1, artist='Turf Rebels'
                ),
                {
                    'videoId': 'bbbbbbbbbbb',
                    'title': 'Better Way To Live (feat. Grian Chatten)',
                    'artists': [{'name': 'Turf Rebels'}],
                    'trackNumber': 2,
                    'duration_seconds': 177,
                    'isExplicit': False,
                },
            ],
            2,
        ),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _bid: {'title': 'Fine Art', 'artists': ['Turf Rebels']},
    )
    songs = album_tracks_from_browse_id('MPREb_test')
    track = next(
        s for s in songs if s['name'].startswith('Better Way To Live')
    )
    assert track['artists'] == ['Turf Rebels', 'Grian Chatten']
    assert track['artist'] == 'Turf Rebels, Grian Chatten'
    # album_artist stays the album's own artist, unaffected by the
    # featured-artist backfill on this one track.
    assert track['album_artist'] == 'Turf Rebels'


def test_album_tracks_from_browse_id_splits_combined_featuring_artist(
    monkeypatch,
):
    # A featuring track using an unambiguous separator ("feat.") gets its
    # combined artist name split into the album's own artist plus the
    # featured one.
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: (
            [
                _album_track_row(
                    'aaaaaaaaaaa', 'PULSE WIRE', 1, artist='Nova Ashworth'
                ),
                {
                    'videoId': 'bbbbbbbbbbb',
                    'title': 'DUSK ROW',
                    'artists': [{'name': 'Nova Ashworth feat. Wexler'}],
                    'trackNumber': 2,
                    'duration_seconds': 233,
                    'isExplicit': False,
                },
            ],
            2,
        ),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _bid: {
            'title': 'NORTHFIRE & THE QUIET STORM',
            'artists': ['Nova Ashworth'],
        },
    )
    songs = album_tracks_from_browse_id('MPREb_nQ0wPNHCFH9')
    hellstar = next(s for s in songs if s['name'] == 'DUSK ROW')
    stampede = next(s for s in songs if s['name'] == 'PULSE WIRE')
    assert hellstar['artists'] == ['Nova Ashworth', 'Wexler']
    assert hellstar['artist'] == 'Nova Ashworth, Wexler'
    # The album artist tag must stay consistent across the whole album,
    # regardless of a track's own (possibly multi-artist) `artists` list.
    assert hellstar['album_artist'] == 'Nova Ashworth'
    assert stampede['album_artist'] == 'Nova Ashworth'


def test_album_tracks_from_browse_id_album_artist_consistent_even_when_unsplit(
    monkeypatch,
):
    # A track can come back from YouTube Music with a single combined
    # artist entry using a separator that's intentionally not auto-split
    # (too ambiguous — see the ignores_ambiguous_separators tests), so
    # `artists` stays as the raw combined string. `album_artist` must
    # still stay consistent with the rest of the album, independent of
    # whether the track's own artists got split — that's what actually
    # fixes the folder/tag mismatch.
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: (
            [
                _album_track_row(
                    'aaaaaaaaaaa', 'PULSE WIRE', 1, artist='Nova Ashworth'
                ),
                {
                    'videoId': 'bbbbbbbbbbb',
                    'title': 'DUSK ROW',
                    'artists': [{'name': 'Nova Ashworth, Wexler'}],
                    'trackNumber': 2,
                    'duration_seconds': 233,
                    'isExplicit': False,
                },
            ],
            2,
        ),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _bid: {
            'title': 'NORTHFIRE & THE QUIET STORM',
            'artists': ['Nova Ashworth'],
        },
    )
    songs = album_tracks_from_browse_id('MPREb_nQ0wPNHCFH9')
    hellstar = next(s for s in songs if s['name'] == 'DUSK ROW')
    stampede = next(s for s in songs if s['name'] == 'PULSE WIRE')
    assert hellstar['artists'] == ['Nova Ashworth, Wexler']
    assert hellstar['album_artist'] == 'Nova Ashworth'
    assert stampede['album_artist'] == 'Nova Ashworth'


def test_album_tracks_from_browse_id_propagates_single_release_type(
    monkeypatch,
):
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: ([_album_track_row('aaaaaaaaaaa', 'LOCAL HERO', 1)], 3),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _bid: {'title': 'LOCAL HERO', 'type': 'Single'},
    )
    songs = album_tracks_from_browse_id('MPREb_8qovY23NPvW')
    assert songs[0]['release_type'] == 'Single'


def test_album_tracks_from_browse_id_missing_type_defaults_empty(
    monkeypatch,
):
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: ([_album_track_row('aaaaaaaaaaa', 'Track', 1)], 1),
    )
    monkeypatch.setattr(
        providers, '_cached_album_meta', lambda _bid: {'title': 'No Type'}
    )
    songs = album_tracks_from_browse_id('MPREb_notype')
    assert not songs[0]['release_type']


def test_album_tracks_from_browse_id_converts_playlist_id(monkeypatch):
    calls = []

    class _Fake:
        @staticmethod
        def get_album_browse_id(playlist_id):
            calls.append(playlist_id)
            return 'MPREb_resolved'

    monkeypatch.setattr(providers, '_ytm', _Fake)
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda browse_id: (
            ([_album_track_row('aaaaaaaaaaa', 'Quiet Static', 1)], 1)
            if browse_id == 'MPREb_resolved'
            else ([], None)
        ),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _browse_id: {'title': 'Driftlight'},
    )
    songs = album_tracks_from_browse_id('OLAK5uy_someplaylistid')
    assert calls == ['OLAK5uy_someplaylistid']
    assert len(songs) == 1
    assert songs[0]['album_name'] == 'Driftlight'


def test_album_tracks_from_browse_id_returns_empty_when_playlist_unresolvable(
    monkeypatch,
):
    class _Fake:
        @staticmethod
        def get_album_browse_id(playlist_id):
            return None

    monkeypatch.setattr(providers, '_ytm', _Fake)
    assert album_tracks_from_browse_id('OLAK5uy_bogus') == []


def test_album_tracks_from_browse_id_returns_empty_when_no_tracks(
    monkeypatch,
):
    monkeypatch.setattr(
        providers, '_cached_album_tracks_and_count', lambda _bid: ([], None)
    )
    assert album_tracks_from_browse_id('MPREb_empty') == []


def test_album_tracks_from_browse_id_skips_rows_without_video_id(monkeypatch):
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: (
            [
                {'title': 'No video id here'},
                _album_track_row('aaaaaaaaaaa', 'Quiet Static', 1),
            ],
            2,
        ),
    )
    monkeypatch.setattr(
        providers, '_cached_album_meta', lambda _bid: {'title': 'Driftlight'}
    )
    songs = album_tracks_from_browse_id('MPREb_r66dI91cUVz')
    assert len(songs) == 1
    assert songs[0]['song_id'] == 'aaaaaaaaaaa'


# ── search_albums / _album_summary ────────────────────────────────────────────


def _album_search_row(browse_id, title, artist, year, release_type='Album'):
    return {
        'category': 'Albums',
        'resultType': 'album',
        'title': title,
        'browseId': browse_id,
        'year': year,
        'artists': [{'name': artist}],
        'thumbnails': [{'url': 'https://img/cover.jpg'}],
        'isExplicit': False,
        'type': release_type,
    }


def test_search_albums_returns_album_summaries(monkeypatch):
    fake = _FakeYTM([
        _album_search_row('MPREb_x', 'Driftlight', 'Mica Ferreira', '2003'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    albums = search_albums('Mica Ferreira Driftlight')
    assert len(albums) == 1
    assert albums[0]['album_id'] == 'MPREb_x'
    assert albums[0]['name'] == 'Driftlight'
    assert albums[0]['artist'] == 'Mica Ferreira'
    assert albums[0]['year'] == '2003'
    assert albums[0]['source'] == 'youtube'
    assert albums[0]['url'] == 'https://music.youtube.com/browse/MPREb_x'
    assert albums[0]['release_type'] == 'Album'


def test_search_albums_differentiates_single_and_ep(monkeypatch):
    # Regression: two same-titled releases by the same artist can be a
    # genuine Album and a Single (e.g. Turf Rebels's "LOCAL HERO" album vs. the
    # "LOCAL HERO" title-track single) — the type must reflect each one.
    fake = _FakeYTM([
        _album_search_row(
            'MPREb_album',
            'LOCAL HERO',
            'Turf Rebels',
            '2026',
            release_type='Album',
        ),
        _album_search_row(
            'MPREb_single',
            'LOCAL HERO',
            'Turf Rebels',
            '2026',
            release_type='Single',
        ),
        _album_search_row(
            'MPREb_ep',
            'Last Orders',
            'Turf Rebels',
            '2026',
            release_type='EP',
        ),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    albums = search_albums('Turf Rebels')
    types = {a['album_id']: a['release_type'] for a in albums}
    assert types == {
        'MPREb_album': 'Album',
        'MPREb_single': 'Single',
        'MPREb_ep': 'EP',
    }


def test_album_summary_missing_type_defaults_empty():
    row = _album_search_row('MPREb_x', 'Driftlight', 'Mica Ferreira', '2003')
    del row['type']
    assert not providers._album_summary(row)['release_type']


def test_search_albums_skips_rows_without_browse_id(monkeypatch):
    fake = _FakeYTM([{'title': 'No browseId', 'artists': []}])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    assert search_albums('anything') == []


def test_search_albums_empty_query_returns_empty_without_network(monkeypatch):
    def _boom(*_a, **_kw):
        raise AssertionError('should not search for an empty query')

    monkeypatch.setattr(providers, '_ytm', _boom)
    assert search_albums('   ') == []


def test_search_albums_caches_artist_for_later_album_artist_fallback(
    monkeypatch,
):
    fake = _FakeYTM([
        _album_search_row('MPREb_x', 'Driftlight', 'Mica Ferreira', '2003'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    search_albums('Mica Ferreira Driftlight')
    assert providers._album_search_artist_cache['MPREb_x'] == ['Mica Ferreira']


class _FakeYTMGetAlbum:
    def __init__(self, response):
        self._response = response

    def get_album(self, _browse_id):
        return self._response


def test_album_meta_falls_back_to_search_cached_artist_when_get_album_lacks_it(
    monkeypatch,
):
    # Regression: `get_album`'s own response doesn't always carry an
    # `artists` field, even though the earlier albums-filter search that
    # found this browse id already told us the artist — reuse it instead
    # of losing it and falling back to the "Various Artists" tag heuristic.
    providers._album_search_artist_cache['MPREb_nQ0wPNHCFH9'] = [
        'Nova Ashworth'
    ]
    monkeypatch.setattr(
        providers,
        '_ytm',
        lambda: _FakeYTMGetAlbum({
            'title': 'NORTHFIRE & THE QUIET STORM',
            'tracks': [_album_track_row('aaaaaaaaaaa', 'PULSE WIRE', 1)],
            # No 'artists' key at all in this get_album response.
        }),
    )
    tracks, _total = providers._cached_album_tracks_and_count(
        'MPREb_nQ0wPNHCFH9'
    )
    assert tracks
    meta = providers._cached_album_meta('MPREb_nQ0wPNHCFH9')
    assert meta['artists'] == ['Nova Ashworth']


def test_album_meta_prefers_get_album_artist_over_search_cache(monkeypatch):
    # get_album's own artists field, when present, wins over the (possibly
    # stale) search-time cache rather than being silently overridden.
    providers._album_search_artist_cache['MPREb_nQ0wPNHCFH9'] = ['Stale Name']
    monkeypatch.setattr(
        providers,
        '_ytm',
        lambda: _FakeYTMGetAlbum({
            'title': 'NORTHFIRE & THE QUIET STORM',
            'tracks': [_album_track_row('aaaaaaaaaaa', 'PULSE WIRE', 1)],
            'artists': [{'name': 'Nova Ashworth'}],
        }),
    )
    providers._cached_album_tracks_and_count('MPREb_nQ0wPNHCFH9')
    meta = providers._cached_album_meta('MPREb_nQ0wPNHCFH9')
    assert meta['artists'] == ['Nova Ashworth']


# ── song_from_video_id ────────────────────────────────────────────────────────


def test_song_from_video_id_enriches_with_catalog_match(monkeypatch):
    base_song = {
        'song_id': 'eAX90iTkiPk',
        'name': 'Quiet Static',
        'artists': ['Mica Ferreira'],
        'album_name': '',
        'cover_url': 'https://img/thumb.jpg',
        'duration': 172,
        'url': 'https://music.youtube.com/watch?v=eAX90iTkiPk',
        'explicit': False,
        'year': '',
        'release_date': '',
        'source': 'youtube',
    }
    monkeypatch.setattr(
        providers, '_song_from_video_details', lambda _vid: dict(base_song)
    )
    catalog_match = {
        'videoId': 'eAX90iTkiPk',
        'title': 'Quiet Static',
        'album': {'name': 'Driftlight', 'id': 'MPREb_r66dI91cUVz'},
    }
    monkeypatch.setattr(
        providers,
        '_find_youtube_music_match',
        lambda _song: ('eAX90iTkiPk', catalog_match),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: ([{'videoId': 'eAX90iTkiPk', 'trackNumber': 1}], 10),
    )
    song = song_from_video_id('eAX90iTkiPk')
    assert song['album_name'] == 'Driftlight'
    assert song['track_number'] == 1
    assert song['album_track_total'] == 10
    # Identity fields describe the requested video, not the match.
    assert song['song_id'] == 'eAX90iTkiPk'
    assert song['source'] == 'youtube'
    assert song['url'] == 'https://music.youtube.com/watch?v=eAX90iTkiPk'


def test_song_from_video_id_falls_back_when_no_catalog_match(monkeypatch):
    base_song = {
        'song_id': 'xyz',
        'name': 'Some Upload',
        'artists': ['A Channel'],
        'album_name': '',
        'cover_url': '',
        'duration': 60,
        'url': 'https://music.youtube.com/watch?v=xyz',
        'explicit': False,
        'year': '',
        'release_date': '',
        'source': 'youtube',
    }
    monkeypatch.setattr(
        providers, '_song_from_video_details', lambda _vid: dict(base_song)
    )
    monkeypatch.setattr(
        providers, '_find_youtube_music_match', lambda _song: (None, None)
    )
    song = song_from_video_id('xyz')
    assert song == base_song


def test_song_from_video_id_returns_early_without_a_title(monkeypatch):
    def _boom(_song):
        raise AssertionError('find_match must not run without a title')

    monkeypatch.setattr(
        providers,
        '_song_from_video_details',
        lambda _vid: {'song_id': 'xyz', 'name': ''},
    )
    monkeypatch.setattr(providers, '_find_youtube_music_match', _boom)
    song = song_from_video_id('xyz')
    assert song == {'song_id': 'xyz', 'name': ''}


def test_song_from_video_id_survives_find_match_exception(monkeypatch):
    base_song = {'song_id': 'xyz', 'name': 'Some Upload'}

    def _boom(_song):
        raise RuntimeError('network blew up')

    monkeypatch.setattr(
        providers, '_song_from_video_details', lambda _vid: dict(base_song)
    )
    monkeypatch.setattr(providers, '_find_youtube_music_match', _boom)
    song = song_from_video_id('xyz')
    assert song == base_song


# ── enrich_from_match album-name fallback via browse_id ───────────────────────


def test_enrich_from_match_backfills_album_name_via_browse_id(monkeypatch):
    # Regression: a search-derived `match` sometimes lacks `album.name`
    # even though `youtube_music_track_index_for_match` still manages to
    # resolve the album's browseId (via an albums-filter search) while
    # computing the track index. That browseId must be reused to
    # backfill the album title too, rather than leaving it empty.
    match = {'videoId': 'vidvidvidvi', 'title': 'Quiet Static', 'album': None}
    monkeypatch.setattr(
        providers, '_album_browse_id', lambda *_a, **_kw: 'MPREb_r66dI91cUVz'
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: ([{'videoId': 'vidvidvidvi', 'trackNumber': 1}], 10),
    )
    monkeypatch.setattr(
        providers, '_cached_album_title', lambda _bid: 'Driftlight'
    )
    out = enrich_from_match(
        {'name': 'Quiet Static', 'source': 'youtube'}, match
    )
    assert out['album_name'] == 'Driftlight'
    assert out['track_number'] == 1


def test_enrich_from_match_backfills_release_type_via_browse_id(monkeypatch):
    match = {'videoId': 'vidvidvidvi', 'title': 'Quiet Static', 'album': None}
    monkeypatch.setattr(
        providers, '_album_browse_id', lambda *_a, **_kw: 'MPREb_r66dI91cUVz'
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: ([{'videoId': 'vidvidvidvi', 'trackNumber': 1}], 10),
    )
    monkeypatch.setattr(
        providers, '_cached_album_title', lambda _bid: 'Driftlight'
    )
    monkeypatch.setattr(
        providers, '_cached_album_release_type', lambda _bid: 'Album'
    )
    out = enrich_from_match(
        {'name': 'Quiet Static', 'source': 'youtube'}, match
    )
    assert out['release_type'] == 'Album'


def test_enrich_from_match_preserves_existing_release_type(monkeypatch):
    # If the caller already knows the release type (e.g. it came from
    # album_tracks_from_browse_id), enrichment must not overwrite it.
    match = {
        'videoId': 'vidvidvidvi',
        'title': 'Quiet Static',
        'album': {'name': 'Driftlight', 'id': 'MPREb_r66dI91cUVz'},
    }
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: ([{'videoId': 'vidvidvidvi', 'trackNumber': 1}], 10),
    )

    def _boom(_bid):
        raise AssertionError('should not be called when already set')

    monkeypatch.setattr(providers, '_cached_album_release_type', _boom)
    out = enrich_from_match(
        {
            'name': 'Quiet Static',
            'source': 'youtube',
            'release_type': 'Single',
        },
        match,
    )
    assert out['release_type'] == 'Single'


# ── search_artists / _artist_summary ──────────────────────────────────────────


def _artist_search_row(channel_id, name):
    return {
        'category': 'Artists',
        'resultType': 'artist',
        'artist': name,
        'browseId': channel_id,
        'thumbnails': [{'url': 'https://img/artist.jpg'}],
    }


def test_search_artists_returns_artist_summaries(monkeypatch):
    fake = _FakeYTM([_artist_search_row('UCxxx', 'Mica Ferreira')])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    artists = search_artists('Mica Ferreira')
    assert len(artists) == 1
    assert artists[0]['artist_id'] == 'UCxxx'
    assert artists[0]['name'] == 'Mica Ferreira'
    assert artists[0]['source'] == 'youtube'
    assert artists[0]['url'] == 'https://music.youtube.com/channel/UCxxx'


def test_search_artists_skips_rows_without_browse_id():
    assert providers._artist_summary({'artist': 'No id'}) is None


def test_search_artists_empty_query_returns_empty_without_network(monkeypatch):
    def _boom(*_a, **_kw):
        raise AssertionError('should not search for an empty query')

    monkeypatch.setattr(providers, '_ytm', _boom)
    assert search_artists('   ') == []


class _FakeYTMArtistSearchRaises:
    @staticmethod
    def search(*_a, **_kw):
        raise RuntimeError('network down')


def test_search_artists_returns_empty_on_ytm_error(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMArtistSearchRaises)
    assert search_artists('anything') == []


# ── resolve_artist_id ────────────────────────────────────────────────────────────


def test_resolve_artist_id_matches_case_insensitively(monkeypatch):
    fake = _FakeYTM([
        _artist_search_row('UCother', 'Some Other Band'),
        _artist_search_row('UCxxx', 'mica ferreira'),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    assert resolve_artist_id('Mica Ferreira') == 'UCxxx'


def test_resolve_artist_id_no_exact_match_returns_none(monkeypatch):
    fake = _FakeYTM([_artist_search_row('UCother', 'Someone Else')])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    assert resolve_artist_id('Mica Ferreira') is None


def test_resolve_artist_id_empty_name_returns_none(monkeypatch):
    def _boom(*_a, **_kw):
        raise AssertionError('should not search for an empty name')

    monkeypatch.setattr(providers, '_ytm', _boom)
    assert resolve_artist_id('   ') is None


# ── _fetch_full_artist_section ──────────────────────────────────────────────────


def test_artist_discography_browse_id_prefixes_mpad():
    # This is literally what YouTube Music's own "More" button on an
    # artist's Albums/Singles shelf links to.
    assert (
        providers._artist_discography_browse_id('UCGexNm_Kw4rdQjLxmpb2EKw')
        == 'MPADUCGexNm_Kw4rdQjLxmpb2EKw'
    )


def _grid_album_item(browse_id, title):
    return {
        'musicTwoRowItemRenderer': {
            'title': {
                'runs': [
                    {
                        'text': title,
                        'navigationEndpoint': {
                            'browseEndpoint': {'browseId': browse_id}
                        },
                    }
                ]
            },
            'subtitle': {'runs': [{'text': 'Album'}]},
            'thumbnailRenderer': {
                'musicThumbnailRenderer': {'thumbnail': {'thumbnails': []}}
            },
        }
    }


def _discography_response(items, continuation_token=None):
    """The shape of the *first* page's response (nested under the tab/
    section-list structure a fresh 'browse' call returns)."""
    grid = {'items': items}
    if continuation_token:
        grid['continuations'] = [
            {'nextContinuationData': {'continuation': continuation_token}}
        ]
    return {
        'contents': {
            'singleColumnBrowseResultsRenderer': {
                'tabs': [
                    {
                        'tabRenderer': {
                            'content': {
                                'sectionListRenderer': {
                                    'contents': [{'gridRenderer': grid}]
                                }
                            }
                        }
                    }
                ]
            }
        }
    }


def _continuation_page_response(items):
    """The shape of a *subsequent* page's response — ytmusicapi's
    `get_continuations` unwraps this differently from the first page (via
    `continuationContents`), not the tab/section-list structure above."""
    return {'continuationContents': {'gridContinuation': {'items': items}}}


class _FakeYTMSendRequest:
    """Fake YTMusic client exercising `_fetch_full_artist_section`'s real
    navigation/parsing path against realistic (if minimal) raw responses,
    rather than mocking around it — this is the exact path that broke in
    ytmusicapi's own `get_artist_albums()` (issue #595), so it's worth
    testing against real response shapes, not just a mocked return value.
    """

    def __init__(self, initial_response, continuation_response=None):
        self._initial_response = initial_response
        self._continuation_response = continuation_response
        self.requested_browse_ids = []
        self.continuation_requested = False

    def _send_request(self, _endpoint, body, additional_params=None):
        self.requested_browse_ids.append(body['browseId'])
        if additional_params is not None:
            self.continuation_requested = True
            return self._continuation_response
        return self._initial_response


def test_fetch_full_artist_section_parses_single_page(monkeypatch):
    fake = _FakeYTMSendRequest(
        _discography_response([
            _grid_album_item('MPREb_1', 'First'),
            _grid_album_item('MPREb_2', 'Second'),
        ])
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)

    albums = providers._fetch_full_artist_section('UCxxx', 'params-token')
    assert [a['browseId'] for a in albums] == ['MPREb_1', 'MPREb_2']
    assert [a['title'] for a in albums] == ['First', 'Second']
    # requests the artist's discography browseId, not the channel id itself
    assert fake.requested_browse_ids == ['MPADUCxxx']
    assert not fake.continuation_requested


def test_fetch_full_artist_section_follows_continuation(monkeypatch):
    fake = _FakeYTMSendRequest(
        _discography_response(
            [_grid_album_item('MPREb_1', 'First')],
            continuation_token='next-page-token',
        ),
        continuation_response=_continuation_page_response([
            _grid_album_item('MPREb_2', 'Second')
        ]),
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)

    albums = providers._fetch_full_artist_section('UCxxx', 'params-token')
    assert [a['browseId'] for a in albums] == ['MPREb_1', 'MPREb_2']
    assert fake.continuation_requested


# ── artist_albums_from_channel_id ──────────────────────────────────────────────


class _FakeYTMArtist:
    """Fake YTMusic client for get_artist-based tests."""

    def __init__(self, artist_data):
        self._artist_data = artist_data
        self.get_album_calls = 0

    def get_artist(self, channel_id):
        return self._artist_data

    def get_album(self, browse_id):
        # listing an artist's albums must never resolve a tracklist
        self.get_album_calls += 1
        raise AssertionError('get_artist_albums must not resolve tracklists')


def _artist_release_row(browse_id, title, year=None, release_type=None):
    row = {'browseId': browse_id, 'title': title, 'thumbnails': []}
    if year is not None:
        row['year'] = year
    if release_type is not None:
        row['type'] = release_type
    return row


def test_artist_albums_resolves_albums_and_singles(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {
            'results': [
                _artist_release_row('MPREb_album', 'Driftlight', '2021')
            ],
        },
        'singles': {
            'results': [
                _artist_release_row(
                    'MPREb_single', 'Held Together', '2022', 'Single'
                )
            ],
        },
    }
    fake = _FakeYTMArtist(artist_data)
    monkeypatch.setattr(providers, '_ytm', lambda: fake)

    albums = artist_albums_from_channel_id('UCxxx')
    by_id = {a['album_id']: a for a in albums}
    assert set(by_id) == {'MPREb_album', 'MPREb_single'}
    assert by_id['MPREb_album']['release_type'] == 'Album'
    assert by_id['MPREb_album']['year'] == '2021'
    assert by_id['MPREb_album']['artist'] == 'Mica Ferreira'
    assert by_id['MPREb_single']['release_type'] == 'Single'
    assert fake.get_album_calls == 0


def test_artist_albums_uses_ytm_own_release_type_for_singles(monkeypatch):
    # The singles section carries YTM's own Single/EP split directly - it
    # must be preferred over the generic 'Single' section default.
    artist_data = {
        'name': 'Kneecap',
        'singles': {
            'results': [
                _artist_release_row(
                    'MPREb_ep', 'Irish Goodbye', release_type='EP'
                )
            ]
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    albums = artist_albums_from_channel_id('UCxxx')
    assert albums[0]['release_type'] == 'EP'


def test_artist_albums_fetches_full_list_when_paginated(monkeypatch):
    # The preview list under 'results' is short; a 'params' continuation
    # token means the full list must be fetched from the artist's
    # discography browse page (see _fetch_full_artist_section).
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {
            'results': [_artist_release_row('MPREb_preview', 'Preview Only')],
            'params': 'continuation-token',
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    monkeypatch.setattr(
        providers,
        '_fetch_full_artist_section',
        lambda _channel_id, _params: [
            {'browseId': 'MPREb_full_1', 'title': 'Full List 1'},
            {'browseId': 'MPREb_full_2', 'title': 'Full List 2'},
        ],
    )

    albums = artist_albums_from_channel_id('UCxxx')
    # the paginated (full) list replaces the short preview entirely
    assert {a['album_id'] for a in albums} == {'MPREb_full_1', 'MPREb_full_2'}


def test_artist_albums_falls_back_to_preview_when_full_fetch_fails(
    monkeypatch,
):
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {
            'results': [_artist_release_row('MPREb_preview', 'Preview Only')],
            'params': 'continuation-token',
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))

    def _boom(_channel_id, _params):
        raise RuntimeError('network blew up')

    monkeypatch.setattr(providers, '_fetch_full_artist_section', _boom)

    albums = artist_albums_from_channel_id('UCxxx')
    assert {a['album_id'] for a in albums} == {'MPREb_preview'}


def test_artist_albums_dedupes_overlapping_browse_ids(monkeypatch):
    # The same release occasionally shows up under both sections.
    row = _artist_release_row('MPREb_dup', 'Same Release')
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {'results': [row]},
        'singles': {'results': [row]},
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    albums = artist_albums_from_channel_id('UCxxx')
    assert len(albums) == 1


# ── artist_top_albums_from_channel_id ───────────────────────────────────────────


def test_artist_top_albums_uses_popularity_sorted_fetch(monkeypatch):
    # Regression: "top albums" used to be the shelf's own (unsorted, ~10
    # entry) preview. It must instead reflect YouTube Music's own
    # "Popularity" sort on the discography page - same as picking
    # "Popularity" from the sort dropdown on the artist's page.
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {
            'results': [_artist_release_row('MPREb_preview', 'Preview Only')],
            'params': 'continuation-token',
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    monkeypatch.setattr(
        providers,
        '_fetch_artist_section_by_popularity',
        lambda _channel_id, _params, _limit: [
            {'browseId': 'MPREb_popular_1', 'title': 'Most Popular'},
            {'browseId': 'MPREb_popular_2', 'title': 'Second Most Popular'},
        ],
    )
    albums = artist_top_albums_from_channel_id('UCxxx')
    assert [a['album_id'] for a in albums] == [
        'MPREb_popular_1',
        'MPREb_popular_2',
    ]
    assert albums[0]['release_type'] == 'Album'
    assert albums[0]['artist'] == 'Mica Ferreira'


def test_artist_top_albums_falls_back_to_preview_without_params(monkeypatch):
    # No 'params' continuation at all (too few releases to paginate) -
    # there's no sort menu to reach either, so use the shelf's own preview.
    def _boom(*_a, **_kw):
        raise AssertionError('should not attempt a popularity fetch')

    monkeypatch.setattr(
        providers, '_fetch_artist_section_by_popularity', _boom
    )
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {
            'results': [_artist_release_row('MPREb_1', 'Driftlight', '2021')]
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    albums = artist_top_albums_from_channel_id('UCxxx')
    assert [a['album_id'] for a in albums] == ['MPREb_1']


def test_artist_top_albums_falls_back_to_preview_when_popularity_fetch_fails(
    monkeypatch,
):
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {
            'results': [_artist_release_row('MPREb_1', 'Driftlight')],
            'params': 'continuation-token',
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))

    def _boom(_channel_id, _params, _limit):
        raise RuntimeError('network blew up')

    monkeypatch.setattr(
        providers, '_fetch_artist_section_by_popularity', _boom
    )
    albums = artist_top_albums_from_channel_id('UCxxx')
    assert [a['album_id'] for a in albums] == ['MPREb_1']


def test_artist_top_albums_falls_back_when_popularity_fetch_returns_empty(
    monkeypatch,
):
    # e.g. no sort menu found on the discography page for this artist.
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {
            'results': [_artist_release_row('MPREb_1', 'Driftlight')],
            'params': 'continuation-token',
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    monkeypatch.setattr(
        providers,
        '_fetch_artist_section_by_popularity',
        lambda _channel_id, _params, _limit: [],
    )
    albums = artist_top_albums_from_channel_id('UCxxx')
    assert [a['album_id'] for a in albums] == ['MPREb_1']


def test_artist_top_albums_ignores_singles_section(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'albums': {'results': [_artist_release_row('MPREb_1', 'Driftlight')]},
        'singles': {
            'results': [_artist_release_row('MPREb_2', 'Held Together')]
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    albums = artist_top_albums_from_channel_id('UCxxx')
    assert [a['album_id'] for a in albums] == ['MPREb_1']


def test_artist_top_albums_returns_empty_when_no_albums_section(monkeypatch):
    monkeypatch.setattr(
        providers, '_ytm', lambda: _FakeYTMArtist({'name': 'Mica Ferreira'})
    )
    assert artist_top_albums_from_channel_id('UCxxx') == []


def test_artist_top_albums_returns_empty_on_ytm_error(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMGetArtistRaises)
    assert artist_top_albums_from_channel_id('UCxxx') == []


# ── _fetch_artist_section_by_popularity ─────────────────────────────────────────


def _sort_menu_option(title, continuation_token=None):
    option = {'title': {'runs': [{'text': title}]}}
    if continuation_token:
        option['selectedCommand'] = {
            'commandExecutorCommand': {
                'commands': [
                    {
                        'browseSectionListReloadEndpoint': {
                            'continuation': {
                                'reloadContinuationData': {
                                    'continuation': continuation_token
                                }
                            }
                        }
                    }
                ]
            }
        }
    return {'musicMultiSelectMenuItemRenderer': option}


def _sort_menu_header(popularity_continuation_token):
    return {
        'musicSideAlignedItemRenderer': {
            'endItems': [
                {
                    'musicSortFilterButtonRenderer': {
                        'menu': {
                            'musicMultiSelectMenuRenderer': {
                                'options': [
                                    _sort_menu_option('Default'),
                                    _sort_menu_option(
                                        'Popularity',
                                        popularity_continuation_token,
                                    ),
                                ]
                            }
                        }
                    }
                }
            ]
        }
    }


def _sort_menu_response(discography_grid, popularity_continuation_token):
    """The initial discography page response, carrying both the default-
    order grid and the sort-order dropdown menu (with a "Popularity"
    option) in the shape ytmusicapi's own navigation constants expect.

    ``header`` is a sibling of ``contents`` directly under
    ``sectionListRenderer`` — not nested inside a content item.
    """
    return {
        'contents': {
            'singleColumnBrowseResultsRenderer': {
                'tabs': [
                    {
                        'tabRenderer': {
                            'content': {
                                'sectionListRenderer': {
                                    'contents': [
                                        {'gridRenderer': discography_grid}
                                    ],
                                    'header': _sort_menu_header(
                                        popularity_continuation_token
                                    ),
                                }
                            }
                        }
                    }
                ]
            }
        }
    }


def _popularity_reload_response(items):
    """Shape of the response to the reloadable-continuation request that
    picking "Popularity" from the sort menu triggers."""
    return {
        'continuationContents': {
            'sectionListContinuation': {
                'contents': [{'gridRenderer': {'items': items}}]
            }
        }
    }


def test_fetch_artist_section_by_popularity_reorders_and_truncates(
    monkeypatch,
):
    fake = _FakeYTMSendRequest(
        _sort_menu_response(
            {'items': [_grid_album_item('MPREb_default', 'Default Order')]},
            popularity_continuation_token='reload-token',
        ),
        continuation_response=_popularity_reload_response([
            _grid_album_item('MPREb_1', 'Most Popular'),
            _grid_album_item('MPREb_2', 'Second Most Popular'),
            _grid_album_item('MPREb_3', 'Third Most Popular'),
        ]),
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)

    albums = providers._fetch_artist_section_by_popularity(
        'UCxxx', 'params-token', limit=2
    )
    # popularity order, not default order, and truncated to the limit
    assert [a['browseId'] for a in albums] == ['MPREb_1', 'MPREb_2']
    assert fake.continuation_requested


def test_fetch_artist_section_by_popularity_returns_empty_without_sort_menu(
    monkeypatch,
):
    # A discography page with no sort menu at all (e.g. artist has too
    # few releases for YouTube Music to bother offering one).
    fake = _FakeYTMSendRequest(_discography_response([]))
    monkeypatch.setattr(providers, '_ytm', lambda: fake)

    albums = providers._fetch_artist_section_by_popularity(
        'UCxxx', 'params-token', limit=5
    )
    assert albums == []
    assert not fake.continuation_requested


# ── artist_top_songs_from_channel_id ────────────────────────────────────────────


def _artist_song_row(video_id, title, artist='Mica Ferreira', album=None):
    row = {
        'videoId': video_id,
        'title': title,
        'artists': [{'name': artist}],
    }
    if album:
        row['album'] = {'name': album}
    return row


def test_artist_top_songs_resolves_songs_section(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'songs': {
            'results': [
                _artist_song_row(
                    'aaaaaaaaaaa', 'Quiet Static', album='Driftlight'
                ),
                _artist_song_row('bbbbbbbbbbb', 'Held Together'),
            ]
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    songs = artist_top_songs_from_channel_id('UCxxx')
    assert [s['song_id'] for s in songs] == ['aaaaaaaaaaa', 'bbbbbbbbbbb']
    assert songs[0]['album_name'] == 'Driftlight'
    assert songs[0]['artists'] == ['Mica Ferreira']


def test_artist_top_songs_returns_empty_when_no_songs_section(monkeypatch):
    monkeypatch.setattr(
        providers, '_ytm', lambda: _FakeYTMArtist({'name': 'Mica Ferreira'})
    )
    assert artist_top_songs_from_channel_id('UCxxx') == []


def test_artist_top_songs_returns_empty_on_ytm_error(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMGetArtistRaises)
    assert artist_top_songs_from_channel_id('UCxxx') == []


class _FakeYTMArtistAndPlaylist:
    """Fake YTMusic client serving both get_artist and get_playlist, for
    the 'full top songs' shelf which resolves a browseId through the
    latter."""

    def __init__(self, artist_data, playlists):
        self._artist_data = artist_data
        self._playlists = playlists

    def get_artist(self, _channel_id):
        return self._artist_data

    def get_playlist(self, playlist_id, limit=None):
        return self._playlists[playlist_id]


def test_artist_full_top_songs_resolves_shelf_playlist(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'songs': {
            'browseId': 'VLPLshelf123',
            'results': [_artist_song_row('aaaaaaaaaaa', 'Quiet Static')],
        },
    }
    playlists = {
        'VLPLshelf123': {
            'title': 'Mica Ferreira - Top songs',
            'tracks': [
                _song_row(
                    'Quiet Static',
                    'Mica Ferreira',
                    'Driftlight',
                    200,
                    'aaaaaaaaaaa',
                ),
                _song_row(
                    'Held Together',
                    'Mica Ferreira',
                    'Driftlight',
                    210,
                    'bbbbbbbbbbb',
                ),
                _song_row(
                    'Runaway',
                    'Mica Ferreira',
                    'Driftlight',
                    190,
                    'ccccccccccc',
                ),
            ],
        }
    }
    monkeypatch.setattr(
        providers,
        '_ytm',
        lambda: _FakeYTMArtistAndPlaylist(artist_data, playlists),
    )
    songs = artist_full_top_songs_from_channel_id('UCxxx')
    assert [s['song_id'] for s in songs] == [
        'aaaaaaaaaaa',
        'bbbbbbbbbbb',
        'ccccccccccc',
    ]


def test_artist_full_top_songs_returns_empty_when_no_browse_id(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'songs': {
            'results': [_artist_song_row('aaaaaaaaaaa', 'Quiet Static')]
        },
    }
    monkeypatch.setattr(
        providers, '_ytm', lambda: _FakeYTMArtistAndPlaylist(artist_data, {})
    )
    assert artist_full_top_songs_from_channel_id('UCxxx') == []


def test_artist_full_top_songs_returns_empty_when_no_songs_section(
    monkeypatch,
):
    monkeypatch.setattr(
        providers,
        '_ytm',
        lambda: _FakeYTMArtistAndPlaylist({'name': 'Mica Ferreira'}, {}),
    )
    assert artist_full_top_songs_from_channel_id('UCxxx') == []


def test_artist_full_top_songs_returns_empty_on_get_artist_error(
    monkeypatch,
):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMGetArtistRaises)
    assert artist_full_top_songs_from_channel_id('UCxxx') == []


class _FakeYTMGetArtistRaises:
    @staticmethod
    def get_artist(_channel_id):
        raise RuntimeError('network down')


def test_artist_albums_returns_empty_on_get_artist_error(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMGetArtistRaises)
    assert artist_albums_from_channel_id('UCxxx') == []


# ── artist_info_from_channel_id ─────────────────────────────────────────────────


def test_artist_info_resolves_profile_fields(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'description': 'A solo artist known for quiet, understated songs.',
        'thumbnails': [
            {'url': 'https://img/small.jpg'},
            {'url': 'https://img/big.jpg'},
        ],
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    info = artist_info_from_channel_id('UCxxx')
    assert info['artist_id'] == 'UCxxx'
    assert info['name'] == 'Mica Ferreira'
    assert info['description'] == (
        'A solo artist known for quiet, understated songs.'
    )
    assert info['cover_url']
    assert info['url'] == 'https://music.youtube.com/channel/UCxxx'
    assert info['source'] == 'youtube'


def test_artist_info_missing_description_returns_empty_string(monkeypatch):
    artist_data = {'name': 'Mica Ferreira'}
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    info = artist_info_from_channel_id('UCxxx')
    assert not info['description']


def test_artist_info_returns_empty_dict_on_ytm_error(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMGetArtistRaises)
    assert artist_info_from_channel_id('UCxxx') == {}


# ── artist_similar_from_channel_id ──────────────────────────────────────────────


def _related_artist_row(browse_id, title):
    return {
        'title': title,
        'browseId': browse_id,
        'thumbnails': [{'url': 'https://img/cover.jpg'}],
    }


def test_artist_similar_resolves_related_section(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'related': {
            'results': [
                _related_artist_row('UCyyy', 'The Night Owls'),
                _related_artist_row('UCzzz', 'Marco Ferretti'),
            ]
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    artists = artist_similar_from_channel_id('UCxxx')
    assert [a['artist_id'] for a in artists] == ['UCyyy', 'UCzzz']
    assert artists[0]['name'] == 'The Night Owls'
    assert artists[0]['cover_url']
    assert artists[0]['url'] == 'https://music.youtube.com/channel/UCyyy'


def test_artist_similar_returns_empty_when_no_related_section(monkeypatch):
    monkeypatch.setattr(
        providers, '_ytm', lambda: _FakeYTMArtist({'name': 'Mica Ferreira'})
    )
    assert artist_similar_from_channel_id('UCxxx') == []


def test_artist_similar_skips_entries_without_browse_id(monkeypatch):
    artist_data = {
        'name': 'Mica Ferreira',
        'related': {
            'results': [
                {'title': 'No Channel'},
                _related_artist_row('UCyyy', 'The Night Owls'),
            ]
        },
    }
    monkeypatch.setattr(providers, '_ytm', lambda: _FakeYTMArtist(artist_data))
    artists = artist_similar_from_channel_id('UCxxx')
    assert [a['artist_id'] for a in artists] == ['UCyyy']


def test_artist_similar_returns_empty_on_ytm_error(monkeypatch):
    monkeypatch.setattr(providers, '_ytm', _FakeYTMGetArtistRaises)
    assert artist_similar_from_channel_id('UCxxx') == []


# ── cover art resolution ────────────────────────────────────────────────────

_RAW_THUMB = 'https://yt3.googleusercontent.com/abc123=w120-h120-l90-rj'


def test_upgrade_thumbnail_uses_default_resolution():
    assert _upgrade_thumbnail(_RAW_THUMB) == (
        f'https://yt3.googleusercontent.com/abc123'
        f'=w{DEFAULT_COVER_RESOLUTION}-h{DEFAULT_COVER_RESOLUTION}-l90-rj'
    )


def test_upgrade_thumbnail_empty_url_stays_empty():
    assert not _upgrade_thumbnail('')


def test_set_cover_resolution_changes_the_requested_size(monkeypatch):
    monkeypatch.setattr(
        providers, '_cover_resolution', DEFAULT_COVER_RESOLUTION
    )
    set_cover_resolution(1200)
    try:
        assert _upgrade_thumbnail(_RAW_THUMB) == (
            'https://yt3.googleusercontent.com/abc123=w1200-h1200-l90-rj'
        )
    finally:
        set_cover_resolution(DEFAULT_COVER_RESOLUTION)


def test_minimum_cover_size_raises_the_first_request(monkeypatch):
    # A smaller first request would only be swapped for a larger cover
    # from another source, so the minimum raises it - up to the largest
    # master YouTube Music keeps (it sends the master when asked for more).
    monkeypatch.setattr(providers, '_cover_resolution', 600)
    monkeypatch.setattr(providers, '_cover_minimum', 0)
    assert providers.cover_resolution() == 600
    providers.set_cover_minimum(1000)
    assert providers.cover_resolution() == 1000
    assert _upgrade_thumbnail(_RAW_THUMB).endswith('=w1000-h1000-l90-rj')
    providers.set_cover_minimum(5000)
    assert providers.cover_resolution() == 3000
    monkeypatch.setattr(providers, '_cover_resolution', 1200)
    providers.set_cover_minimum(800)
    assert providers.cover_resolution() == 1200


def test_upgrade_thumbnail_replaces_any_prior_size(monkeypatch):
    monkeypatch.setattr(providers, '_cover_resolution', 900)
    # A URL that already carries a completely different size/param tail
    # (e.g. from a raw ytmusicapi search hit) must still be rewritten,
    # not left with a mismatched suffix.
    raw = 'https://yt3.googleusercontent.com/abc123=w544-h544-p-rw-l90-rj'
    assert _upgrade_thumbnail(raw) == (
        'https://yt3.googleusercontent.com/abc123=w900-h900-l90-rj'
    )


# ── playlist_cover_url_from_id ──────────────────────────────────────────────


class _FakeYTMPlaylistHeader:
    def __init__(self, data):
        self._data = data
        self.calls: list[tuple] = []

    def get_playlist(self, playlist_id, limit=100):
        self.calls.append((playlist_id, limit))
        return self._data


def test_playlist_cover_url_picks_largest_thumbnail_and_upgrades_it(
    monkeypatch,
):
    client = _FakeYTMPlaylistHeader({
        'title': 'Chill Mix',
        'thumbnails': [
            {'url': 'https://yt3.googleusercontent.com/small=w60-h60-l90-rj'},
            {'url': 'https://yt3.googleusercontent.com/big=w544-h544-l90-rj'},
        ],
    })
    monkeypatch.setattr(providers, '_ytm', lambda: client)
    cover = playlist_cover_url_from_id('PLxyz')
    assert cover == 'https://yt3.googleusercontent.com/big=w1200-h1200-l90-rj'
    # Only the header is requested — no track pages are paginated.
    assert client.calls == [('PLxyz', 0)]


def test_playlist_cover_url_ignores_user_cover_resolution_setting(
    monkeypatch,
):
    # Playlist cover art always targets the max size, independent of the
    # per-track cover_resolution setting (mirrors Spotify's behavior).
    monkeypatch.setattr(providers, '_cover_resolution', 300)
    client = _FakeYTMPlaylistHeader({
        'title': 'Chill Mix',
        'thumbnails': [
            {'url': 'https://yt3.googleusercontent.com/big=w544-h544-l90-rj'}
        ],
    })
    monkeypatch.setattr(providers, '_ytm', lambda: client)
    cover = playlist_cover_url_from_id('PLxyz')
    assert cover == 'https://yt3.googleusercontent.com/big=w1200-h1200-l90-rj'


def test_playlist_cover_url_empty_when_no_thumbnails(monkeypatch):
    client = _FakeYTMPlaylistHeader({'title': 'Chill Mix', 'thumbnails': []})
    monkeypatch.setattr(providers, '_ytm', lambda: client)
    assert not playlist_cover_url_from_id('PLxyz')


@pytest.mark.parametrize(
    ('text', 'expected'),
    [
        ('1.2B plays', 1_200_000_000),
        ('500M plays', 500_000_000),
        ('4.4M plays', 4_400_000),
        ('950K plays', 950_000),
        ('1B plays', 1_000_000_000),
        ('12,345 plays', 12_345),
        ('950 plays', 950),
        ('1 play', 1),
        ('Play next', 0),
        ('plays', 0),
        ('', 0),
        (None, 0),
    ],
)
def test_parse_play_count(text, expected):
    assert providers._parse_play_count(text) == expected


def _plays_response(rows):
    """A playlist ``browse`` response: (videoId, [flex column texts])."""

    return {
        'contents': {
            'section': [
                {
                    'musicResponsiveListItemRenderer': {
                        'playlistItemData': {'videoId': video_id},
                        'flexColumns': [
                            {
                                'musicResponsiveListItemFlexColumnRenderer': {
                                    'text': {'runs': [{'text': text}]}
                                }
                            }
                            for text in columns
                        ],
                    }
                }
                for video_id, columns in rows
            ]
        }
    }


class _FakeYTMWithPlays(_FakeYTMArtistAndPlaylist):
    def __init__(self, artist_data, playlists, response=None, error=None):
        super().__init__(artist_data, playlists)
        self._response = response
        self._error = error
        self.requests = []

    def _send_request(self, endpoint, body, *_args, **_kwargs):
        self.requests.append((endpoint, body))
        if self._error is not None:
            raise self._error
        return self._response


def test_playlist_play_counts_read_the_plays_column(monkeypatch):
    response = _plays_response([
        ('aaaaaaaaaaa', ['Quiet Static', 'Mica', '1.2B plays', 'Driftlight']),
        ('bbbbbbbbbbb', ['Held Together', 'Mica', 'Driftlight']),
        ('ccccccccccc', ['Runaway', 'Mica', '4.4M plays', 'Driftlight']),
    ])
    fake = _FakeYTMWithPlays({}, {}, response=response)
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    counts = providers._playlist_play_counts('PLshelf123')
    assert counts == {'aaaaaaaaaaa': 1_200_000_000, 'ccccccccccc': 4_400_000}
    assert fake.requests == [('browse', {'browseId': 'VLPLshelf123'})]


def test_playlist_play_counts_are_empty_when_the_request_fails(monkeypatch):
    fake = _FakeYTMWithPlays({}, {}, error=RuntimeError('boom'))
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    assert providers._playlist_play_counts('VLPLshelf123') == {}


def _top_songs_client(response=None, error=None):
    artist_data = {
        'name': 'Mica Ferreira',
        'songs': {'browseId': 'VLPLshelf123', 'results': []},
    }
    playlists = {
        'VLPLshelf123': {
            'title': 'Mica Ferreira - Top songs',
            'tracks': [
                _song_row(
                    'Quiet Static',
                    'Mica Ferreira',
                    'Driftlight',
                    200,
                    'aaaaaaaaaaa',
                ),
                _song_row(
                    'Held Together',
                    'Mica Ferreira',
                    'Driftlight',
                    210,
                    'bbbbbbbbbbb',
                ),
            ],
        }
    }
    return _FakeYTMWithPlays(artist_data, playlists, response, error)


def test_artist_full_top_songs_carry_approximate_play_counts(monkeypatch):
    response = _plays_response([
        ('aaaaaaaaaaa', ['Quiet Static', 'Mica', '1.2B plays', 'Driftlight']),
    ])
    monkeypatch.setattr(providers, '_ytm', lambda: _top_songs_client(response))
    songs = artist_full_top_songs_from_channel_id('UCxxx')
    first, second = songs
    assert first['play_count'] == 1_200_000_000
    assert first['play_count_approx'] is True
    assert 'play_count' not in second


def test_artist_full_top_songs_survive_missing_play_counts(monkeypatch):
    monkeypatch.setattr(
        providers, '_ytm', lambda: _top_songs_client(error=RuntimeError('x'))
    )
    songs = artist_full_top_songs_from_channel_id('UCxxx')
    assert [s['song_id'] for s in songs] == ['aaaaaaaaaaa', 'bbbbbbbbbbb']
    assert all('play_count' not in s for s in songs)


# ── resolve_artist_id: names as the disk keeps them ────────────────────


def test_resolve_artist_id_finds_the_artist_by_the_name_the_disk_kept(
    monkeypatch,
):
    fake = _FakeYTM([_artist_search_row('UCacdc', 'AC/DC')])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    assert resolve_artist_id('ACDC') == 'UCacdc'


def test_resolve_artist_id_does_not_match_a_different_artist_by_disk_name(
    monkeypatch,
):
    fake = _FakeYTM([_artist_search_row('UCother', 'AC/DC Tribute')])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    assert resolve_artist_id('ACDC') is None


def test_resolve_artist_id_with_nothing_left_of_the_name_searches_nothing(
    monkeypatch,
):
    def boom():
        raise AssertionError('no search expected')

    monkeypatch.setattr(providers, '_ytm', boom)
    assert resolve_artist_id('???') is None


# ── Several artists, and the album artist ────────────────────────────────


class _FakeYTMVideo:
    """``get_song`` with a joined ``author``, and a watch playlist that
    lists the same artists one by one."""

    def __init__(
        self,
        author,
        watch_artists,
        *,
        watch_fails=False,
        watch_title='',
        channels=None,
    ):
        self._author = author
        self._watch_artists = watch_artists
        self._watch_fails = watch_fails
        self._watch_title = watch_title
        # Artist channel id -> its own name; get_artist fails without one.
        self._channels = channels or {}
        self.artist_lookups = []

    def get_artist(self, channel_id):
        self.artist_lookups.append(channel_id)
        if channel_id not in self._channels:
            raise RuntimeError('no such channel')
        return {'name': self._channels[channel_id]}

    def get_song(self, video_id):
        return {
            'videoDetails': {
                'title': 'Harbor Lights',
                'author': self._author,
                'lengthSeconds': '200',
            }
        }

    def get_watch_playlist(self, video_id, limit=25):
        if self._watch_fails:
            raise RuntimeError('watch playlist down')
        return {
            'tracks': [
                {
                    'videoId': video_id,
                    'title': self._watch_title or 'Harbor Lights',
                    'artists': [
                        {'name': name, 'id': f'UC{i}'}
                        for i, name in enumerate(self._watch_artists)
                    ],
                }
            ]
        }


def test_video_details_reads_artists_one_by_one(monkeypatch):
    fake = _FakeYTMVideo(
        'Mica Ferreira, Kid Spirit, & Solenne',
        ['Mica Ferreira', 'Kid Spirit', 'Solenne'],
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica Ferreira', 'Kid Spirit', 'Solenne']


def test_video_details_keeps_a_name_with_a_comma_whole(monkeypatch):
    fake = _FakeYTMVideo('Coast, Hill & Vale', ['Coast, Hill & Vale'])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Coast, Hill & Vale']


def test_video_details_adds_a_guest_named_only_in_the_title(monkeypatch):
    # The watch playlist credits the lead alone; the guest is in the title.
    fake = _FakeYTMVideo(
        'Mica Ferreira',
        ['Mica Ferreira'],
        watch_title='Harbor Lights (feat. Kid Spirit)',
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica Ferreira', 'Kid Spirit']


def test_video_details_falls_back_to_the_author(monkeypatch):
    fake = _FakeYTMVideo('Mica Ferreira', [], watch_fails=True)
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica Ferreira']


# ── An act YouTube Music credits as its members ─────────────────────────────


def test_a_duo_split_into_its_members_is_joined_back(monkeypatch):
    # The first member links to the duo's own channel, the second to an
    # unrelated namesake; the guest after them stays a guest.
    fake = _FakeYTMVideo(
        'Mica & Tomas',
        ['Mica', 'Tomas', 'Solenne'],
        watch_title='Harbor Lights (feat. Kid Spirit)',
        channels={'UC0': 'Mica & Tomas', 'UC1': 'Tomas', 'UC2': 'Solenne'},
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica & Tomas', 'Solenne', 'Kid Spirit']


def test_a_real_collaboration_is_not_joined(monkeypatch):
    # Each artist under their own channel's name: a collaboration, even
    # though the joined credit reads like one act.
    fake = _FakeYTMVideo(
        'Mica & Tomas',
        ['Mica', 'Tomas'],
        channels={'UC0': 'Mica', 'UC1': 'Tomas'},
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica', 'Tomas']
    assert fake.artist_lookups == ['UC0', 'UC1']


def test_a_duo_credited_backwards_is_joined_back(monkeypatch):
    # The namesake first, then the member linked to the duo's channel.
    fake = _FakeYTMVideo(
        'Tomas & Mica',
        ['Tomas', 'Mica', 'Solenne'],
        channels={'UC0': 'Tomas', 'UC1': 'Mica & Tomas', 'UC2': 'Solenne'},
    )
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica & Tomas', 'Solenne']


def test_a_single_artist_credit_is_not_looked_up(monkeypatch):
    fake = _FakeYTMVideo('Mica', ['Mica'], channels={'UC0': 'Mica & Tomas'})
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica']
    assert fake.artist_lookups == []


def test_an_unreadable_channel_keeps_the_credit_as_is(monkeypatch):
    fake = _FakeYTMVideo('Mica & Tomas', ['Mica', 'Tomas'])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    song = providers._song_from_video_details('vid00000001')
    assert song['artists'] == ['Mica', 'Tomas']


def test_a_failed_channel_lookup_is_retried_later(monkeypatch):
    fake = _FakeYTMVideo('Mica & Tomas', ['Mica', 'Tomas'])
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    clock = [1000.0]
    monkeypatch.setattr(providers.time, 'monotonic', lambda: clock[0])
    assert not providers._artist_channel_name('UC0')
    # Not on every credit of the same playlist...
    assert not providers._artist_channel_name('UC0')
    assert fake.artist_lookups == ['UC0']
    # ...but a while later, and then it's kept.
    fake._channels['UC0'] = 'Mica & Tomas'
    clock[0] += providers._CHANNEL_NAME_RETRY_SECONDS + 1
    assert providers._artist_channel_name('UC0') == 'Mica & Tomas'
    assert providers._artist_channel_name('UC0') == 'Mica & Tomas'
    assert fake.artist_lookups == ['UC0', 'UC0']


class _FakeYTMDuoPlaylist:
    """A playlist whose rows credit a duo as its members, next to a solo
    song (never looked up)."""

    def __init__(self):
        self.artist_lookups = []
        members = [
            {'name': 'Mica', 'id': 'UCduo'},
            {'name': 'Tomas', 'id': 'UCnamesake'},
        ]
        self._tracks = [
            {
                'videoId': 'vid00000001',
                'title': 'Tide Line',
                'artists': members,
                'album': {'name': 'Driftlight'},
            },
            {
                'videoId': 'vid00000002',
                'title': 'PULSE WIRE',
                'artists': [{'name': 'Solenne', 'id': 'UCsolo'}],
                'album': {'name': 'Glass Harbor'},
            },
        ]

    def get_playlist(self, playlist_id, limit=None):
        return {'title': 'Road Trip', 'tracks': self._tracks}

    def get_artist(self, channel_id):
        self.artist_lookups.append(channel_id)
        return {'name': {'UCduo': 'Mica & Tomas'}.get(channel_id, 'Tomas')}


def test_a_playlist_joins_a_duo_reading_its_channels_up_front(monkeypatch):
    fake = _FakeYTMDuoPlaylist()
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    title, songs = providers.playlist_info_and_tracks_from_id('PLduo')
    assert title == 'Road Trip'
    assert [song['artists'] for song in songs] == [
        ['Mica & Tomas'],
        ['Solenne'],
    ]
    # Both channels of the two-artist credit, once each; never the solo.
    assert sorted(fake.artist_lookups) == ['UCduo', 'UCnamesake']


class _FakeYTMDuoAlbum:
    """An album YouTube Music credits, like each of its tracks, to the
    duo's members."""

    def __init__(self):
        self.artist_lookups = []
        members = [
            {'name': 'Mica', 'id': 'UCduo'},
            {'name': 'Tomas', 'id': 'UCnamesake'},
        ]
        self._album = {
            'title': 'Driftlight',
            'artists': members,
            'tracks': [
                {
                    'videoId': f'vid0000000{n}',
                    'title': title,
                    'artists': members,
                    'trackNumber': n,
                }
                for n, title in enumerate(['PULSE WIRE', 'Tide Line'], 1)
            ],
        }

    def get_album(self, browse_id):
        return self._album

    def get_artist(self, channel_id):
        self.artist_lookups.append(channel_id)
        return {'name': {'UCduo': 'Mica & Tomas'}.get(channel_id, 'Tomas')}


def test_an_album_credited_to_a_duos_members_belongs_to_the_duo(
    monkeypatch,
):
    fake = _FakeYTMDuoAlbum()
    monkeypatch.setattr(providers, '_ytm', lambda: fake)
    monkeypatch.setattr(
        providers,
        '_prefer_official_audio_track',
        lambda vid, duration, *_a: (vid, duration),
    )
    songs = album_tracks_from_browse_id('MPREb_duo')
    assert [song['album_artist'] for song in songs] == ['Mica & Tomas'] * 2
    assert [song['artists'] for song in songs] == [['Mica & Tomas']] * 2
    # One lookup for the whole album.
    assert fake.artist_lookups == ['UCduo']


@pytest.mark.parametrize(
    ('album_artists', 'expected'),
    [
        # A duo album: the first artist, never both joined.
        (
            ['Nova Ashworth', 'Wexler'],
            {'album_artist': 'Nova Ashworth', 'compilation': None},
        ),
        (
            ['Various Artists'],
            {'album_artist': 'Various Artists', 'compilation': True},
        ),
    ],
)
def test_album_tracks_carry_the_album_artist(
    monkeypatch, album_artists, expected
):
    monkeypatch.setattr(
        providers,
        '_cached_album_tracks_and_count',
        lambda _bid: (
            [_album_track_row('aaaaaaaaaaa', 'PULSE WIRE', 1, 'Kid Spirit')],
            1,
        ),
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _bid: {'title': 'Driftlight', 'artists': album_artists},
    )
    (song,) = album_tracks_from_browse_id('MPREb_nQ0wPNHCFH9')
    assert {k: song.get(k) for k in expected} == expected


def test_a_single_video_is_never_a_compilation_by_its_catalog_album(
    monkeypatch,
):
    # YouTube Music links an audio video to whichever release sharing
    # it it likes - often a compilation that doesn't list that video.
    monkeypatch.setattr(
        providers,
        '_song_from_video_details',
        lambda _vid: {
            'song_id': 'vid00000001',
            'name': 'Harbor Lights',
            'artists': ['Mica Ferreira', 'Kid Spirit'],
            'source': 'youtube',
        },
    )
    match = {
        'videoId': 'vid00000001',
        'title': 'Harbor Lights',
        'album': {'name': 'Glass Harbor', 'id': 'MPREb_compilation'},
    }
    monkeypatch.setattr(
        providers, '_find_youtube_music_match', lambda _s: ('x', match)
    )
    monkeypatch.setattr(
        providers, 'youtube_music_track_index_for_match', lambda *_a: (2, 9)
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _bid: {'title': 'Glass Harbor', 'artists': ['Various Artists']},
    )
    song = song_from_video_id('vid00000001')
    assert song['album_name'] == 'Glass Harbor'
    assert 'album_artist' not in song
    assert 'compilation' not in song


def test_enrich_from_match_leaves_a_spotify_song_album_artist_alone(
    monkeypatch,
):
    # The match may be another release (a compilation) of the same
    # recording: a Spotify song keeps its own album's artist.
    monkeypatch.setattr(
        providers, 'youtube_music_track_index_for_match', lambda *_a: (2, 9)
    )
    monkeypatch.setattr(
        providers,
        '_cached_album_meta',
        lambda _bid: {'title': 'Glass Harbor', 'artists': ['Various Artists']},
    )
    match = {'album': {'name': 'Glass Harbor', 'id': 'MPREb_compilation'}}
    song = {
        'name': 'Harbor Lights',
        'artists': ['Mica Ferreira'],
        'album_name': 'Glass Harbor',
        'year': '2001',
        'release_type': 'album',
        'source': 'spotify',
    }
    out = providers.enrich_from_match(song, match)
    assert 'album_artist' not in out
    assert 'compilation' not in out


@pytest.mark.parametrize(
    'candidate',
    [
        'Home (2019 Remastered)',
        'Home (Remastered 2019)',
        'Home - Remastered 2019',
        'Home [2011 Remastered Version]',
        'Home (Digitally Remastered)',
    ],
)
def test_titles_match_remaster_tags_worded_differently(candidate):
    # Apple Music writes "(2019 Remaster)", YouTube Music and Spotify
    # word the same remaster their own way.
    assert _titles_match('Home (2019 Remaster)', candidate)


@pytest.mark.parametrize(
    'candidate',
    [
        'Home (Live, 2019 Remaster)',
        'Home (Remix) (2019 Remaster)',
        'Homeward (2019 Remaster)',
        'Home Again (Remastered)',
    ],
)
def test_titles_match_remaster_rule_adds_no_other_take(candidate):
    assert not _titles_match('Home (2019 Remaster)', candidate)


@pytest.mark.parametrize(
    ('target', 'candidate'),
    [
        (
            'Edward Sharpe and the Magnetic Zeros',
            'Edward Sharpe & The Magnetic Zeros',
        ),
        ('Florence and the Machine', 'Florence + The Machine'),
    ],
)
def test_artists_overlap_and_ampersand_plus_are_one_joiner(target, candidate):
    result = {'artists': [{'name': candidate}]}
    assert providers._artists_overlap([target], result)


def test_artists_overlap_joiner_rule_keeps_other_acts_apart():
    result = {'artists': [{'name': 'Edward Sharpe & The Magnetic Zeros'}]}
    assert not providers._artists_overlap(
        ['Edward Sharpe and Friends'], result
    )
