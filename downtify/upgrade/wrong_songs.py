"""Finding YouTube downloads that are probably the wrong audio.

When Downtify falls back to YouTube Music or YouTube, it sometimes saves
the wrong audio for a song: the music video (with an intro or a skit), a
remix, a live cut, or the clean edit with the swear words beeped out. The
cover, title and artist still look right - they come from Spotify or
Deezer - so the mistake only shows when the song plays.

Nothing here replaces anything on its own. Each YouTube download gets
*reasons* (:func:`reasons`); a file with at least one is a suspect, and
the admin listens and decides on the Maintenance page.

The reasons, surest first:

* ``clean``: the song is explicit but the YouTube Music upload is not:
  the clean edit. A file's explicit tag is "explicit if Spotify/Deezer
  *or* YouTube Music says so" (``providers.enrich_from_match``), so a file
  tagged explicit whose YouTube Music upload is clean means the song is
  explicit, even when the song's own flag wasn't kept.
* ``other_recording``: AcoustID heard another recording (Listen deeper).
* ``title_word``: the video's title names another version (Official
  Video, Live, Remix, Sped up...) that the song's own title doesn't.
* ``length``: the file is more than 10 s *and* more than 5 % longer or
  shorter than the song.
* ``maybe_clean``: a plain YouTube upload of an explicit song. Plain
  YouTube has no explicit flag, so it can't tell; listed last.
"""

from __future__ import annotations

from typing import Any

from downtify.tagging.track_tag_match import (
    SAME_VERSION_PHRASES,
    _plain_words,
    _without_phrases,
)
from downtify.upgrade.wrong_songs_store import REASONS

#: More than this many seconds *and* :data:`LENGTH_SHARE` of the song's
#: length apart: another cut of the song (a video's intro, a radio edit).
LENGTH_SECONDS = 10.0
LENGTH_SHARE = 0.05

#: Words in a video's title that point at another version of the song.
TITLE_WORDS = (
    'official music video',
    'official video',
    'music video',
    'lyric video',
    'lyrics video',
    'visualizer',
    'visualiser',
    'live',
    'remix',
    'mix',
    'sped up',
    'slowed',
    'nightcore',
    'cover',
    'karaoke',
    'instrumental',
    'clean',
    'censored',
    'radio edit',
    'compilation',
    'megamix',
    'full album',
    '1 hour',
)

#: How each reason reads in a notification.
_SUMMARY_WORDS = {
    'clean': 'clean version',
    'other_recording': 'other recording',
    'title_word': 'title',
    'length': 'length',
    'maybe_clean': 'maybe clean',
}


def _own_words(song: dict[str, Any]) -> set[str]:
    artists = song.get('artists') or []
    if isinstance(artists, str):
        artists = [artists]
    return set(
        _plain_words(song.get('name') or song.get('title'))
        + _plain_words(song.get('album_name') or song.get('album'))
        + _plain_words(' '.join(str(a) for a in artists))
        + _plain_words(song.get('artist'))
    )


def title_word(video_title: str, song: dict[str, Any]) -> str:
    """The first of :data:`TITLE_WORDS` in *video_title* that the song's
    own title, album and artists don't have; ``''`` when none.
    :data:`SAME_VERSION_PHRASES` ("Original Mix", "Explicit Version")
    never count."""

    words = _without_phrases(_plain_words(video_title), SAME_VERSION_PHRASES)
    text = f' {" ".join(words)} '
    own = _own_words(song)
    for phrase in TITLE_WORDS:
        if f' {phrase} ' not in text:
            continue
        if all(word in own for word in phrase.split()):
            continue
        return phrase
    return ''


def _int(facts: dict[str, Any], key: str, default: int = -1) -> int:
    value = facts.get(key)
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _seconds(facts: dict[str, Any], key: str) -> float:
    try:
        return float(facts.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0


def length_differs(file_seconds: float, reference_seconds: float) -> bool:
    """Whether the two lengths are another cut of the song apart."""

    if file_seconds <= 0 or reference_seconds <= 0:
        return False
    gap = abs(file_seconds - reference_seconds)
    return gap > LENGTH_SECONDS and gap > LENGTH_SHARE * reference_seconds


def reasons(facts: dict[str, Any], song: dict[str, Any]) -> list[str]:
    """Why the file described by *facts* (the store's columns plus
    ``acoustid``) is probably the wrong audio for *song*, surest first."""

    found: set[str] = set()
    plain = bool(_int(facts, 'plain_youtube', 0))
    video_explicit = _int(facts, 'video_explicit')
    reference_explicit = _int(facts, 'reference_explicit')
    file_explicit = _int(facts, 'file_explicit')
    song_explicit = reference_explicit == 1 or (
        reference_explicit == -1 and file_explicit == 1
    )
    if plain:
        if reference_explicit == 1 or file_explicit == 1:
            found.add('maybe_clean')
    elif video_explicit == 0 and song_explicit:
        found.add('clean')
    if str(facts.get('acoustid') or '') == 'other':
        found.add('other_recording')
    if title_word(str(facts.get('video_title') or ''), song):
        found.add('title_word')
    if length_differs(
        _seconds(facts, 'file_seconds'), _seconds(facts, 'reference_seconds')
    ):
        found.add('length')
    return [reason for reason in REASONS if reason in found]


def summary_text(reason_counts: dict[str, int], suspects: int) -> str:
    """``63 suspects: 41 clean version, 15 length, 7 title``."""

    if not suspects:
        return 'No suspects'
    # Most common first.
    present = sorted(
        (reason for reason in REASONS if reason_counts.get(reason)),
        key=lambda reason: -reason_counts[reason],
    )
    parts = [f'{reason_counts[r]} {_SUMMARY_WORDS[r]}' for r in present]
    noun = 'suspect' if suspects == 1 else 'suspects'
    head = f'{suspects} {noun}'
    return f'{head}: {", ".join(parts)}' if parts else head
