"""Which songs the Release Radar holds (downtify/monitor/release_radar.py).

Fixed days throughout: "today" is Sunday, 27 December 2026.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from downtify.monitor.release_radar import (
    RadarRelease,
    pick_songs,
    play_key,
    recent_releases,
    released_on,
)

TODAY = date(2026, 12, 27)


def _row(name: str, **values: Any) -> dict[str, Any]:
    return {
        'playlist_id': 1,
        'album_id': f'MPREb_{name}',
        'name': name,
        'release_type': 'album',
        'kinds': '',
        'year': '2026',
        'source': 'youtube',
        'release_date': '',
        'first_listed_at': '2026-12-20T10:00:00+00:00',
        **values,
    }


def _release(
    name: str, days_ago: int, release_type: str = 'album', **values: Any
) -> RadarRelease:
    return RadarRelease(
        playlist_id=values.pop('playlist_id', 1),
        name=name,
        release_type=release_type,
        day=TODAY - timedelta(days=days_ago),
        album_ids=[name],
        **values,
    )


def _songs(*names: str, artist: str = 'Nora Vale') -> list[dict[str, Any]]:
    return [
        {
            'file': f'{artist}/{name}.opus',
            'name': name,
            'artists': [artist],
            'duration': 200,
            'position': position,
        }
        for position, name in enumerate(names, start=1)
    ]


def _radar(*releases: tuple[RadarRelease, list[dict[str, Any]]]) -> list[str]:
    songs = {id(release): found for release, found in releases}
    ordered = sorted((r for r, _ in releases), key=lambda r: r.day)
    return [
        song['name']
        for song in pick_songs(ordered, lambda r: songs[id(r)], TODAY)
    ]


# ── when a release came out ───────────────────────────────────────────


def test_the_release_date_counts_when_a_catalogue_has_it() -> None:
    rows = [
        _row('Tides', first_listed_at=''),
        _row('Tides', album_id='deezer:1', release_date='2026-12-04'),
    ]

    assert released_on(rows) == date(2026, 12, 4)


def test_without_a_date_it_is_the_day_the_watch_first_listed_it() -> None:
    assert released_on([_row('Tides')]) == date(2026, 12, 20)


def test_what_the_first_check_listed_is_no_news() -> None:
    assert released_on([_row('Tides', first_listed_at='')]) is None


def test_a_release_listed_again_under_another_id_is_no_news() -> None:
    rows = [_row('Tides', first_listed_at=''), _row('Tides', album_id='new')]

    assert released_on(rows) is None


@pytest.mark.parametrize('year', ['2019', ''])
def test_an_old_release_a_catalogue_adds_late_is_no_news(year: str) -> None:
    assert released_on([_row('Tides', year=year)]) is None


def test_the_turn_of_the_year() -> None:
    # Out on 31 December, seen on 2 January.
    new_year = _row('Tides', first_listed_at='2027-01-02T10:00:00+00:00')
    assert released_on([new_year]) == date(2027, 1, 2)

    # Last year's release, first listed at the end of January.
    late = _row('Tides', first_listed_at='2027-01-30T10:00:00+00:00')
    assert released_on([late]) is None


# ── which releases ────────────────────────────────────────────────────


def _names(rows: list[dict[str, Any]]) -> list[str]:
    return [r.name for r in recent_releases(rows, TODAY)]


def test_a_release_not_out_yet_or_long_out_is_left_out() -> None:
    rows = [
        _row('Out today', release_date='2026-12-27'),
        _row('Tomorrow', release_date='2026-12-28'),
        _row('Summer', release_date='2026-07-01'),
    ]

    assert _names(rows) == ['Out today']


@pytest.mark.parametrize(
    'name',
    [
        'Tides (Live)',
        'Tides (Live at Wembley)',
        'Tides - Live',
        'Live at the Harbor',
        'Live in Berlin',
        'Tides (Nightfall Remix)',
        'Tides (Remixes)',
        'Tides [Sped Up]',
        'Greatest Hits',
        'The Best of Nora Vale',
    ],
)
def test_live_albums_remixes_and_collections_stay_out(name: str) -> None:
    assert _names([_row(name)]) == []


@pytest.mark.parametrize(
    'name', ['Live Forever', 'Alive', 'Remixing Hearts', 'We Live']
)
def test_a_name_that_only_sounds_like_one_stays(name: str) -> None:
    assert _names([_row(name, release_type='single')]) == [name]


def test_musicbrainz_kinds_are_respected() -> None:
    assert _names([_row('Tides', kinds='live')]) == []
    assert _names([_row('Tides', kinds='soundtrack')]) == ['Tides']


def test_two_catalogues_list_one_release() -> None:
    [release] = recent_releases(
        [
            _row('Tides', album_id='deezer:1', source='deezer'),
            _row('Tides', album_id='MPREb_1'),
        ],
        TODAY,
    )

    assert release.album_ids == ['deezer:1', 'MPREb_1']
    assert release.youtube_id == 'MPREb_1'


# ── which songs ───────────────────────────────────────────────────────


def test_newest_first_two_of_an_album_one_of_a_single_or_ep() -> None:
    assert _radar(
        (_release('Tides', 20), _songs('One', 'Two', 'Three')),
        (_release('Lights', 3, 'single'), _songs('Lights')),
        (_release('Harbor', 10, 'ep'), _songs('Dock', 'Pier')),
    ) == ['Lights', 'Dock', 'One', 'Two']


def test_the_most_played_songs_of_an_album() -> None:
    plays = {
        play_key('Two'): 900,
        play_key('Three (feat. Dan Harbor)'): 5_000_000,
    }

    assert _radar((
        _release('Tides', 5, plays=plays),
        _songs('One', 'Two', 'Three (feat. Dan Harbor)', 'Four'),
    )) == ['Three (feat. Dan Harbor)', 'Two']


def test_a_single_gives_the_song_it_is_named_after() -> None:
    # YouTube Music puts the earlier singles behind the new one.
    songs = _songs('Older', 'Lights (feat. Dan Harbor)')
    plays = {play_key('Older'): 1_000_000}

    assert _radar((_release('Lights', 5, 'single', plays=plays), songs)) == [
        'Lights (feat. Dan Harbor)'
    ]


def test_an_album_does_not_repeat_its_advance_single() -> None:
    plays = {play_key('Lights'): 1000, play_key('Three'): 10}

    assert _radar(
        (_release('Lights', 20, 'single'), _songs('Lights')),
        (
            _release('Tides', 5, plays=plays),
            _songs('One', 'Lights', 'Three'),
        ),
    ) == ['Three', 'One', 'Lights']


def test_an_album_keeps_its_songs_when_the_single_drops_off() -> None:
    # The single is 30 days old and off the radar, the album is not: its
    # songs stay what they were, "Lights" doesn't come back.
    assert _radar(
        (_release('Lights', 30, 'single'), _songs('Lights')),
        (
            _release('Tides', 5, plays={play_key('Lights'): 1000}),
            _songs('One', 'Lights', 'Three'),
        ),
    ) == ['One', 'Three']


def test_a_single_after_its_album_is_not_listed_again() -> None:
    assert _radar(
        (_release('Tides', 20), _songs('One', 'Two', 'Three')),
        (_release('One', 5, 'single'), _songs('One', 'Three')),
    ) == ['One', 'Two']


def test_a_release_two_watched_artists_share_counts_once() -> None:
    shared = _songs('One', 'Two', 'Three', 'Four')

    assert _radar(
        (_release('Tides', 5), shared),
        (_release('Tides', 5, playlist_id=2), shared),
    ) == ['One', 'Two']


def test_two_artists_may_name_a_release_alike() -> None:
    assert _radar(
        (_release('Home', 6, 'single'), _songs('Home')),
        (
            _release('Home', 5, 'single', playlist_id=2),
            _songs('Home', artist='Dan Harbor'),
        ),
    ) == ['Home', 'Home']


def test_an_intro_is_only_taken_when_there_is_nothing_else() -> None:
    intro, *rest = _songs('Intro', 'One', 'Two')
    intro['duration'] = 40

    assert _radar((_release('Tides', 5), [intro, *rest])) == ['One', 'Two']
    assert _radar((_release('Tides', 5), [intro])) == ['Intro']


def test_a_release_the_library_does_not_have_is_not_listed() -> None:
    assert _radar((_release('Tides', 5), [])) == []


@pytest.mark.parametrize(('days', 'listed'), [(27, True), (28, False)])
def test_songs_leave_after_four_weeks(days: int, listed: bool) -> None:
    found = _radar((_release('Lights', days, 'single'), _songs('Lights')))

    assert bool(found) is listed
