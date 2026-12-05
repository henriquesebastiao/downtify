"""slskd never takes another version of a song.

A live test picked ``01B - Somebody Told Me (Josh Harris Mix) .mp3`` for
"Somebody Told Me": the variant filter knew "remix", "live" and
"extended" but not a plain "(X Mix)", "(Radio Edit)", "(Dub)" or
"(Acoustic Version)". A file whose name or own folder adds such a word,
one the song's title, album and artists don't have, is skipped now.
"""

from __future__ import annotations

from typing import Any

import pytest

from downtify.sources import slskd as sp
from downtify.tagging.track_tag_match import other_version_word

SOMEBODY = {
    'name': 'Somebody Told Me',
    'artists': ['The Killers'],
    'album_name': 'Hot Fuss',
    'duration': 197,
}


def _response(filename: str, length: int = 197) -> dict[str, Any]:
    return {
        'username': 'peer',
        'hasFreeUploadSlot': True,
        'fileCount': 1,
        'files': [{'filename': filename, 'length': length, 'bitRate': 320}],
    }


def _rank(song: dict[str, Any], filename: str, **kw: Any) -> list[Any]:
    return sp._rank_slskd_candidates(song, [_response(filename)], **kw)


@pytest.mark.parametrize(
    'filename',
    [
        r'music\The Killers\01B - Somebody Told Me (Josh Harris Mix) .mp3',
        r'music\The Killers - Somebody Told Me (Radio Edit).mp3',
        r'music\The Killers - Somebody Told Me (Single Edit).mp3',
        r'music\The Killers - Somebody Told Me (Acoustic Version).mp3',
        r'music\The Killers - Somebody Told Me (Dub).mp3',
        r'music\The Killers - Somebody Told Me [VIP].mp3',
        r'music\The Killers - Somebody Told Me (Demo).mp3',
        r'music\The Killers - Somebody Told Me (Mashup).mp3',
        r'music\The Killers - Somebody Told Me (Bootleg).mp3',
        r'music\The Killers - Somebody Told Me (Rework).mp3',
        r'music\The Killers - Somebody Told Me (Single Version).mp3',
        r'music\The Killers - Somebody Told Me - Club Mix.mp3',
        # The file's own folder counts: a DJ mix or a session album.
        r'music\The Killers - Somebody Told Me (DJ Mix)\01 - Somebody Told Me.mp3',
        r'music\Hot Fuss Sessions - Peel Session\Somebody Told Me.mp3',
    ],
)
def test_other_versions_are_dropped(filename: str) -> None:
    assert other_version_word(SOMEBODY, filename)
    assert _rank(SOMEBODY, filename) == []


@pytest.mark.parametrize(
    'filename',
    [
        r'music\The Killers - Hot Fuss\03 - Somebody Told Me.mp3',
        r'music\The Killers - Somebody Told Me (Original Mix).mp3',
        r'music\The Killers - Somebody Told Me (Album Version).mp3',
        r'music\The Killers - Somebody Told Me (Remastered 2014).mp3',
        r'music\The Killers - Somebody Told Me (2014 Remaster).mp3',
        # Edition folders hold the usual recordings.
        r'music\The Killers - Hot Fuss (Deluxe Version)\03 Somebody Told Me.mp3',
        r'music\The Killers - Hot Fuss (UK Version)\03 Somebody Told Me.mp3',
        r'music\The Killers - Hot Fuss (Anniversary Version)\03 Somebody Told Me.mp3',
        r'music\The Killers - Hot Fuss (Expanded Edition)\03 Somebody Told Me.mp3',
        # Whole words only.
        r'music\The Killers - Mixtape Vol 1\Somebody Told Me.mp3',
        r'music\The Killers - Dubstep Editions Mixed\Somebody Told Me.mp3',
    ],
)
def test_same_version_is_kept(filename: str) -> None:
    assert not other_version_word(SOMEBODY, filename)
    assert _rank(SOMEBODY, filename)


@pytest.mark.parametrize(
    ('song', 'filename'),
    [
        # The words are the song's own: its title...
        (
            {'name': 'Mix It Up', 'artists': ['Hoodie'], 'album_name': 'X'},
            r'music\Hoodie - Mix It Up.mp3',
        ),
        (
            {
                'name': 'Somebody Told Me - Josh Harris Mix',
                'artists': ['The Killers'],
                'album_name': 'Somebody Told Me',
            },
            r'music\The Killers - Somebody Told Me (Josh Harris Mix).mp3',
        ),
        (
            {
                'name': 'Levels - Radio Edit',
                'artists': ['Avicii'],
                'album_name': 'Levels',
            },
            r'music\Avicii - Levels (Radio Edit).mp3',
        ),
        # ...its artists...
        (
            {
                'name': 'Black Magic',
                'artists': ['Little Mix'],
                'album_name': 'Get Weird',
            },
            r'music\Little Mix - Get Weird\01 Little Mix - Black Magic.mp3',
        ),
        # ...or its album.
        (
            {
                'name': 'Hair',
                'artists': ['Little Mix'],
                'album_name': 'Get Weird (Edit Edition)',
            },
            r'music\Get Weird (Edit Edition)\Hair.mp3',
        ),
    ],
)
def test_song_own_words_count(song: dict[str, Any], filename: str) -> None:
    assert not other_version_word(song, filename)


def test_last_resort_still_takes_its_mix_labels_only() -> None:
    # The extended-mix last resort keeps working for the labels it was
    # made for, but never takes some other DJ's mix.
    extended = r'music\The Killers - Somebody Told Me (Extended Mix).mp3'
    radio = r'music\The Killers - Somebody Told Me (Radio Edit).mp3'
    other = r'music\The Killers - Somebody Told Me (Josh Harris Mix).mp3'
    assert _rank(SOMEBODY, extended) == []
    assert _rank(SOMEBODY, radio) == []
    assert (
        sp._contains_keyword(SOMEBODY, extended, allow_mix_variants=True)
        is False
    )
    assert (
        sp._contains_keyword(SOMEBODY, radio, allow_mix_variants=True) is False
    )
    assert (
        sp._contains_keyword(SOMEBODY, other, allow_mix_variants=True) is True
    )


def test_old_variant_filter_still_applies() -> None:
    # The filter adds to the old one, which keeps catching what it did.
    for label in ('Sped Up', 'Nightcore', 'Karaoke', 'Live at Wembley'):
        filename = rf'music\The Killers - Somebody Told Me ({label}).mp3'
        assert _rank(SOMEBODY, filename) == []


def test_scoring_of_kept_files_is_unchanged() -> None:
    # A file the rule keeps scores exactly as the scorer alone says.
    filename = r'music\The Killers - Hot Fuss (Deluxe Version)\03 - Somebody Told Me.mp3'
    row = {'filename': filename, 'length': 197, 'bitRate': 320}
    expected = sp._score_slskd_candidate(
        SOMEBODY, filename, row, target_duration=197
    )
    assert expected is not None
    ranked = _rank(SOMEBODY, filename)
    assert len(ranked) == 1
    assert ranked[0]['match_score'] == expected[0]
    assert ranked[0]['match_reasons'] == expected[1]
