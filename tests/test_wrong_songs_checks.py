"""The Wrong songs checker's quick checks (downtify/upgrade/wrong_songs.py)."""

from __future__ import annotations

from downtify.upgrade.wrong_songs import reasons, summary_text, title_word

SONG = {'name': 'Song', 'artists': ['Artist'], 'album_name': 'Album'}
F = {
    'video_id': 'vid00000001',
    'plain_youtube': 0,
    'video_title': 'Song',
    'video_explicit': 1,
    'file_seconds': 200.0,
    'reference_seconds': 200.0,
    'reference_explicit': 1,
    'file_explicit': 1,
    'acoustid': '',
}


def test_nothing_wrong():
    assert reasons(F, SONG) == []


def test_ytm_clean_of_explicit_song():
    facts = {**F, 'video_explicit': 0, 'reference_explicit': 1}
    assert reasons(facts, SONG) == ['clean']


def test_old_file_tag_says_explicit_but_video_clean():
    facts = {
        **F,
        'video_explicit': 0,
        'reference_explicit': -1,
        'file_explicit': 1,
    }
    assert 'clean' in reasons(facts, SONG)


def test_clean_song_clean_video_is_fine():
    facts = {
        **F,
        'video_explicit': 0,
        'reference_explicit': 0,
        'file_explicit': 0,
    }
    assert reasons(facts, SONG) == []


def test_unknown_video_flag_is_not_clean():
    facts = {**F, 'video_explicit': -1, 'reference_explicit': 1}
    assert reasons(facts, SONG) == []


def test_plain_youtube_is_only_maybe_clean():
    facts = {
        **F,
        'plain_youtube': 1,
        'video_explicit': -1,
        'reference_explicit': -1,
        'file_explicit': 1,
    }
    assert reasons(facts, SONG) == ['maybe_clean']


def test_plain_youtube_clean_song_is_fine():
    facts = {
        **F,
        'plain_youtube': 1,
        'video_explicit': -1,
        'reference_explicit': 0,
        'file_explicit': 0,
    }
    assert reasons(facts, SONG) == []


def test_title_word_in_own_title_is_fine():
    song = {**SONG, 'name': 'Song (Live at Wembley)'}
    assert not title_word('Artist - Song (Live at Wembley 2009)', song)


def test_official_video_flags():
    assert (
        title_word('Artist - Song (Official Music Video)', SONG)
        == 'official music video'
    )


def test_word_boundaries():
    # "Clean" inside another word, "mix" inside "Mixtape" don't count.
    assert not title_word('Artist - Cleaner Mixtape Song', SONG)
    assert title_word('Artist - Song (Sped Up)', SONG) == 'sped up'


def test_same_version_phrases_never_count():
    assert not title_word('Artist - Song (Original Mix)', SONG)
    assert not title_word('Artist - Song (Explicit Version)', SONG)


def test_artist_words_are_own():
    song = {**SONG, 'artists': ['Little Mix']}
    assert not title_word('Little Mix - Song', song)


def test_title_reason():
    facts = {**F, 'video_title': 'Artist - Song (Official Video)'}
    assert reasons(facts, SONG) == ['title_word']


def test_length_needs_both_10s_and_5_percent():
    # 11 s but only 1.8 %.
    long_song = {**F, 'file_seconds': 611, 'reference_seconds': 600}
    assert 'length' not in reasons(long_song, SONG)
    # 9 s, 4.5 %.
    assert 'length' not in reasons(
        {**F, 'file_seconds': 209, 'reference_seconds': 200}, SONG
    )
    assert 'length' in reasons(
        {**F, 'file_seconds': 239, 'reference_seconds': 200}, SONG
    )
    assert 'length' in reasons(
        {**F, 'file_seconds': 150, 'reference_seconds': 200}, SONG
    )
    assert 'length' not in reasons(
        {**F, 'file_seconds': 239, 'reference_seconds': 0}, SONG
    )


def test_other_recording_from_acoustid():
    assert reasons({**F, 'acoustid': 'other'}, SONG) == ['other_recording']
    assert reasons({**F, 'acoustid': 'same'}, SONG) == []


def test_reasons_in_order():
    facts = {
        **F,
        'video_explicit': 0,
        'video_title': 'Song (Official Video)',
        'file_seconds': 260,
        'acoustid': 'other',
    }
    assert reasons(facts, SONG) == [
        'clean',
        'other_recording',
        'title_word',
        'length',
    ]


def test_summary_text():
    assert (
        summary_text({'clean': 41, 'length': 15, 'title_word': 7}, 63)
        == '63 suspects: 41 clean version, 15 length, 7 title'
    )
    assert summary_text({}, 0) == 'No suspects'
    assert summary_text({'maybe_clean': 1}, 1) == '1 suspect: 1 maybe clean'
