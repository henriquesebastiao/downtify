"""Search Soulseek once for a whole album and take it from one person.

A watched artist's release used to be searched for song by song: twelve
songs, twelve searches or more, and files from as many people. People
mostly share whole albums, so one search for "artist album" usually
finds all of it.

:func:`find_rows` runs that search, ranks its files for each song with
the rules any slskd download has (name, length, quality ladder), and
picks the one folder that has the most of the album. Each song's files
then go along with it (:data:`ROWS_KEY`), that folder's first, and
:func:`downtify.sources.slskd.download_from_slskd` tries them before it
searches. A song they don't have, or whose file doesn't arrive, is
searched for on its own as always.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from loguru import logger

from downtify.sources import slskd
from downtify.sources.quality_ladder import BANDS, classify, order_for_step
from downtify.upgrade.audio_formats import extensions_of

#: The song's own key for its files from the album search.
ROWS_KEY = '_slskd_album_rows'
#: Set on a file from the folder picked for the album.
FOLDER_KEY = 'album_folder'
#: Fewer missing songs than this are searched for one by one.
MIN_SONGS = 3
#: The picked folder must have at least this share of the songs.
MIN_SHARE = 0.5
#: Files kept per song: the folder's own and a few others.
ROWS_PER_SONG = 5

_DISC_FOLDER = re.compile(r'(?:cd|dis[ck])[\s_.-]*\d+', re.IGNORECASE)


def asks_slskd_first(downloader: Any) -> bool:
    """Whether *downloader* asks slskd before any other source, Deemix
    aside (it fetches song by song in any case)."""

    settings = getattr(downloader, 'slskd_settings', None) or {}
    order = [
        p
        for p in getattr(downloader, 'audio_providers', None) or ()
        if p != 'deemix'
    ]
    return bool(settings.get('enabled')) and order[:1] == ['slskd']


def _queries(songs: list[dict[str, Any]]) -> list[str]:
    """What to search for: the artist with the album's name, then without
    its bracketed extras (``(Deluxe Edition)``)."""

    artist = next((str(a) for a in songs[0].get('artists') or [] if a), '')
    album = str(songs[0].get('album_name') or '').strip()
    if not artist.strip() or not album:
        return []
    names = [album, re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', album).strip()]
    queries = [slskd._soulseek_words(f'{artist} {n}') for n in names if n]
    return [q for q in dict.fromkeys(queries) if q]


def _folder(row: dict[str, Any]) -> tuple[str, str]:
    """Whose folder a file is in; the discs of one album count as one."""

    parts = str(row.get('filename') or '').replace('\\', '/').split('/')[:-1]
    if len(parts) > 1 and _DISC_FOLDER.fullmatch(parts[-1].strip()):
        parts.pop()
    return str(row.get('username') or ''), '/'.join(parts)


def choose(
    songs: list[dict[str, Any]],
    responses: list[dict[str, Any]],
    settings: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    """``{song id: files}`` from one album search's *responses*, each
    song's in the order to try them; empty when no folder has enough of
    the album."""

    ladder = settings['ladder']
    avoid = frozenset(extensions_of(settings.get('avoid_formats') or ()))
    least = slskd._match_min_score(settings)
    found: dict[str, list[dict[str, Any]]] = {}
    folders: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(
        dict
    )
    for song in songs:
        song_id = str(song.get('song_id') or '')
        rows = order_for_step(
            [
                row
                for row in slskd._rank_slskd_candidates(
                    song, responses, settings
                )
                if int(row.get('match_score') or 0) >= least
            ],
            ladder,
            'normal',
            avoid,
        )
        found[song_id] = rows
        for row in rows:
            # The first is the folder's best file for the song.
            folders[_folder(row)].setdefault(song_id, row)

    def worth(files: dict[str, dict[str, Any]]) -> tuple:
        bands = [
            BANDS.index(classify(row, ladder) or 'unknown')
            for row in files.values()
        ]
        speed = max(int(r.get('uploadSpeed') or 0) for r in files.values())
        return len(files), -sum(bands), speed

    if not folders:
        return {}
    owner, files = max(folders.items(), key=lambda item: worth(item[1]))
    if len(files) < max(MIN_SHARE * len(songs), 2):
        return {}
    logger.info(
        'slskd: {} of {} songs of {!r} are in one folder of {!r}',
        len(files),
        len(songs),
        songs[0].get('album_name'),
        owner[0],
    )
    out: dict[str, list[dict[str, Any]]] = {}
    for song_id, rows in found.items():
        own = files.get(song_id)
        rest = [row for row in rows if row is not own]
        first = [{**own, FOLDER_KEY: True}] if own is not None else []
        if first or rest:
            out[song_id] = [*first, *rest][:ROWS_PER_SONG]
    return out


def _search(
    client: slskd.SlskdClient,
    query: str,
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    slskd.wait_for_search_turn(settings)
    search_id = client.start_search(query) or ''
    if not search_id:
        return []
    try:
        if not client.wait_search_complete(search_id, query):
            return []
        return slskd._filter_slskd_responses(
            client.search_responses(search_id)
        )
    finally:
        client.delete_search(search_id)


def find_rows(
    songs: list[dict[str, Any]], settings: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Search for the album *songs* (the missing ones of one release) are
    on: ``{song id: files}``, see :func:`choose`. Empty when there is
    nothing to gain or slskd can't be asked. Blocks while it searches,
    holding one of slskd's parallel slots as a download does."""

    if len(songs) < MIN_SONGS or not isinstance(settings.get('ladder'), dict):
        return {}
    queries = _queries(songs)
    if not queries:
        return {}
    client = slskd.SlskdClient(settings)
    if not client.configured() or client.logged_in() is not True:
        # Each song says why when it is its turn.
        return {}
    with slskd._download_slot(settings, None):
        for query in queries:
            rows = choose(songs, _search(client, query, settings), settings)
            if rows:
                return rows
    return {}
