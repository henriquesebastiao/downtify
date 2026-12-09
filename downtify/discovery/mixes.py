"""Periodic playlists drawn exclusively from the caller's visible library."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from hashlib import blake2b
from heapq import nsmallest
from typing import Any

from downtify.player.play_history import first_genre, play_row

TRACKS_PER_MIX = 30
GENRE_MIXES = 4


def _rotation(seed: str, file: str) -> bytes:
    return blake2b(f'{seed}\0{file}'.encode(), digest_size=8).digest()


def _candidates(entries):
    unique = {}
    for entry in entries:
        file = entry.get('file')
        title = entry.get('title')
        if not file or not title:
            continue
        tags = play_row(artist=entry.get('artist'), title=title)
        isrc = str(entry.get('isrc') or '').strip().upper()
        # Prefer FLAC only where an ISRC identifies the same recording.
        identity = (isrc, tags['track_key']) if isrc else ('', file)
        previous = unique.get(identity)
        if previous is None or (
            not previous[1]['file'].lower().endswith('.flac')
            and file.lower().endswith('.flac')
        ):
            unique[identity] = (tags, entry)
    return list(unique.values())


def _card(kind, source, seed, score, *, genre=None):
    ordered = nsmallest(
        TRACKS_PER_MIX,
        source,
        key=lambda item: (score(item[0]), _rotation(seed, item[1]['file'])),
    )
    return {
        'kind': kind,
        'genre': genre,
        'tracks': [
            {
                'file': entry['file'],
                'title': entry['title'],
                'artist': entry.get('artist') or '',
                'album': entry.get('album') or '',
                'duration': entry.get('duration'),
                'has_cover': bool(entry.get('has_cover')),
            }
            for _, entry in ordered
        ],
    }


def _genre_cards(tracks, seed, score):
    genres = defaultdict(list)
    labels = {}
    for item in tracks:
        genre = first_genre(item[1].get('genre'))
        if genre:
            key = genre.casefold()
            genres[key].append(item)
            labels.setdefault(key, genre)

    by_size = sorted(genres, key=lambda key: (-len(genres[key]), key))
    return [
        _card('genre', genres[key], f'{seed}:{key}', score, genre=labels[key])
        for key in by_size[:GENRE_MIXES]
    ]


def make_mixes(
    entries: list[dict[str, Any]],
    plays: dict[str, tuple[int, str]],
    today: date,
    user_id: int,
) -> list[dict[str, Any]]:
    """Select familiar tracks, less-played tracks and popular library genres."""
    tracks = _candidates(entries)
    if not tracks:
        return []
    iso = today.isocalendar()
    day_seed = f'{user_id}:{today.isoformat()}'
    week_seed = f'{user_id}:{iso.year}-W{iso.week}'

    def played(tags):
        return min(5, plays.get(tags['track_key'], (0, ''))[0])

    artist_taste = defaultdict(int)
    for tags, _ in tracks:
        if tags['artist_key']:
            artist_taste[tags['artist_key']] += played(tags)

    daily = _card('daily', tracks, day_seed, lambda tags: -played(tags))
    weekly = _card(
        'weekly',
        tracks,
        week_seed,
        lambda tags: (
            bool(played(tags)),
            -min(10, artist_taste[tags['artist_key']]),
        ),
    )
    result = [daily]
    if weekly['tracks'] != daily['tracks']:
        result.append(weekly)
    return result + _genre_cards(tracks, week_seed, lambda tags: -played(tags))
