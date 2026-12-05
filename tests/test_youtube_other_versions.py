"""Ruling 12: the YouTube upgrade never takes another version of a song.

A Soulseek copy whose file name (or its folder) adds a version word the
song's own tags don't have - "(Josh Harris Mix)", "(Radio Edit)", "Live"
- is left out before picking, so the next-best clean copy can still win.
Since normal downloads learned the same rule (``other_version_word`` in
slskd's ranking), the Low-bitrate report leaves such a file out too.
"""

from __future__ import annotations

import asyncio

import pytest

from downtify.tagging.track_tag_match import (
    other_version_word,
    remote_adds_unwanted_variant,
)
from downtify.upgrade import low_bitrate as lb
from downtify.upgrade import youtube_upgrade as yu
from tests.test_youtube_upgrade import (
    SONG,
    FakeClient,
    Recorder,
    _entry_for,
    _peer_file,
    _settings,
    _yt_row,
)

TOLD = {
    'name': 'Somebody Told Me',
    'artists': ['The Killers'],
    'album_name': 'Hot Fuss',
    'duration': 197,
}
JOSH = (
    '004 - Hot Fuss\\2004 - Limited Edition 7-inch Box Set Vinyl Rip\\B\\'
    '01B - Somebody Told Me (Josh Harris Mix) .mp3'
)


def _other(filename, song=TOLD):
    return yu.other_version({'filename': filename}, song)


def test_the_josh_harris_mix_is_another_version():
    assert _other(JOSH) == 'mix'


@pytest.mark.parametrize(
    'filename',
    [
        'Killers\\Hot Fuss\\03 - Somebody Told Me.mp3',
        # Names of the song itself.
        'Killers\\Hot Fuss\\03 - Somebody Told Me (2011 Remaster).mp3',
        'Killers\\Hot Fuss (Remastered)\\03 - Somebody Told Me.mp3',
        'Killers\\Singles\\Somebody Told Me - Original Mix.mp3',
        'Killers\\Singles\\Somebody Told Me (Album Version).mp3',
        'Killers\\Singles\\Somebody Told Me (Original Version).mp3',
        # Album editions hold the usual recordings.
        'Killers\\Hot Fuss (Deluxe Version)\\03 - Somebody Told Me.mp3',
        'Killers\\Hot Fuss (Bonus Track Version)\\03 - Somebody Told Me.mp3',
        'Killers\\Hot Fuss (Explicit Version)\\03 - Somebody Told Me.mp3',
        # Whole words only.
        'Killers\\Mixtape 2004\\Somebody Told Me.mp3',
        'Killers\\Hot Fuss\\Somebody Told Me (Livewire Rip).mp3',
        'Killers\\Hot Fuss\\Somebody Told Me [Editor pick].mp3',
        # Only the file and its own folder count, not the folders above.
        'Live Stuff\\Killers\\Hot Fuss\\03 - Somebody Told Me.mp3',
    ],
)
def test_the_song_itself_is_kept(filename):
    assert not _other(filename)


@pytest.mark.parametrize(
    ('filename', 'word'),
    [
        ('Killers\\Singles\\Somebody Told Me (Radio Edit).mp3', 'edit'),
        ('Killers\\Live in London\\05 Somebody Told Me.mp3', 'live'),
        ('Killers\\B-sides\\Somebody Told Me (Acoustic).mp3', 'acoustic'),
        ('Killers\\Singles\\Somebody Told Me (Mark Remix).flac', 'remix'),
        ('Killers\\Singles\\Somebody Told Me (Radio Version).mp3', 'version'),
        (
            'Killers\\Singles\\Somebody Told Me - Instrumental.mp3',
            'instrumental',
        ),
        ('Covers\\Hot Fuss Cover\\Somebody Told Me.mp3', 'cover'),
    ],
)
def test_other_versions_are_named(filename, word):
    assert _other(filename) == word


def test_a_word_in_the_songs_own_title_or_album_is_allowed():
    radio = {**TOLD, 'name': 'Somebody Told Me (Radio Edit)'}
    edit = 'Killers\\Singles\\Somebody Told Me (Radio Edit).mp3'
    assert _other(edit) == 'edit'
    assert not _other(edit, radio)
    live_album = {**TOLD, 'album_name': 'Live from the Royal Albert Hall'}
    assert not _other('Killers\\Live\\Somebody Told Me.mp3', live_album)


# ── In the search: the clean copy wins, or the reason is no_match ───────

HALO_MIX = 'Beyonce\\Singles\\Beyonce - Halo (Olli Collins Mix).mp3'
HALO = 'Beyonce\\Beyonce - I Am... Sasha Fierce\\Beyonce - Halo.mp3'


def test_the_next_best_clean_copy_wins(tmp_path, monkeypatch):
    fetch = Recorder(result=None, error='transfer_failed')
    monkeypatch.setattr(lb, 'fetch_candidate', fetch.fetch)
    # The mix is in 320, the clean copy in 256: the mix would rank first.
    client = FakeClient([_peer_file(HALO_MIX), _peer_file(HALO, kbps=256)])

    asyncio.run(
        yu.upgrade_one(
            _yt_row(),
            entry=_entry_for(),
            settings=_settings(tmp_path),
            user_id=7,
            client=client,
            resolve=lambda file: tmp_path / file,
        )
    )

    assert [row['filename'] for _song, row in fetch.calls] == [HALO]


def test_only_other_versions_is_no_match(tmp_path, monkeypatch):
    fetch = Recorder()
    monkeypatch.setattr(lb, 'fetch_candidate', fetch.fetch)

    outcome = asyncio.run(
        yu.upgrade_one(
            _yt_row(),
            entry=_entry_for(),
            settings=_settings(tmp_path),
            user_id=7,
            client=FakeClient([_peer_file(HALO_MIX)]),
            resolve=lambda file: tmp_path / file,
        )
    )

    # slskd's ranking already drops the mix, so nothing matched at all.
    assert (outcome.status, outcome.reason) == ('failed', 'no_match')
    assert fetch.calls == []


def test_the_low_bitrate_report_leaves_other_versions_out_too(tmp_path):
    found = lb.search_candidates(
        SONG,
        _settings(tmp_path),
        128,
        client=FakeClient([_peer_file(HALO_MIX)]),
    )
    assert found == []
    # The older keyword filter still lets a plain "mix" by: the version
    # words are what catch it now.
    assert not remote_adds_unwanted_variant('Somebody Told Me', JOSH)
    assert other_version_word(TOLD, JOSH) == 'mix'
