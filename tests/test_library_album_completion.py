"""Complete album: the songs a library album is missing (issue #724).

Offline: Deezer and YouTube Music are stand-ins. See
``downtify/library/album_completion.py``.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from downtify.auth.core import Principal
from downtify.downloads.downloader import Downloader, embed_metadata
from downtify.library import album_completion, library_only
from downtify.library.album_completion import (
    LookupFailed,
    complete_album,
    find_editions,
    kept_editions,
)
from downtify.library.album_editions import AlbumEditions
from downtify.library.catalog import (
    LibraryContext,
    _filter_entries,
    library_album_index,
    list_library_entries,
)
from downtify.library.kept_versions import KeptVersions
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
    set_listing_refresh_fn,
)
from downtify.library.visibility import HiddenRules
from downtify.services import access
from downtify.services import state as app_state
from downtify.sources.providers import enrich_from_match
from downtify.web.routes import library as library_routes

ARTIST = 'Massive Attack'
ALBUM = 'Mezzanine'
# The class itself, before a test swaps the module's name for a factory.
_LOOKUP = album_completion.Lookup


def _row(title: str, duration: float, **extra: Any) -> dict[str, Any]:
    album = extra.pop('album', ALBUM)
    return {
        'file': f'{ARTIST}/{album}/{ARTIST} - {title}.mp3',
        'title': title,
        'artist': ARTIST,
        'artists': [ARTIST],
        'album': album,
        'album_artist': ARTIST,
        'year': '1998',
        'release_date': '1998-04-20',
        'duration': duration,
        'size': 1000 + int(duration),
        **extra,
    }


def _track(title: str, duration: int, number: int) -> dict[str, Any]:
    return {
        'song_id': f'deezer-{number}{duration}',
        'name': title,
        'artists': [ARTIST],
        'album_name': 'Mezzanine (Remastered)',
        'album_artist': ARTIST,
        'duration': duration,
        'track_number': number,
        'album_track_total': 0,
        'year': '2019',
        'release_date': '2019-01-01',
        'cover_url': 'https://cdn/cover.jpg',
        'source': 'deezer',
    }


def _edition(album_id: str, name: str, titles: list[tuple[str, int]]):
    tracks = [
        _track(title, duration, number)
        for number, (title, duration) in enumerate(titles, start=1)
    ]
    for track in tracks:
        track['album_track_total'] = len(tracks)
    return {
        'album_id': album_id,
        'name': name,
        'artist': ARTIST,
        'year': '2019',
        'cover_url': f'https://cdn/{album_id}.jpg',
        'url': f'https://www.deezer.com/album/{album_id}',
        'release_type': 'Album',
        'track_count': len(tracks),
        'tracks': tracks,
    }


STANDARD = [
    ('Angel', 379),
    ('Risingson', 298),
    ('Teardrop', 330),
    ('Inertia Creeps', 357),
    ('Exchange', 251),
    ('Dissolved Girl', 366),
]
DELUXE = [
    *STANDARD,
    ('Angel (Mad Professor Remix)', 400),
    ('Superpredators', 315),
]


class FakeCatalogues:
    """Deezer and YouTube Music, as :class:`album_completion.Lookup` asks
    them; counts the calls."""

    def __init__(self, editions=(), youtube=(), fail_search=False):
        self.editions = {e['album_id']: e for e in editions}
        self.youtube = list(youtube)
        self.fail_search = fail_search
        self.searches = 0
        self.reads: list[str] = []
        self.failing_reads: set[str] = set()
        # Title searched for -> the only album ids Deezer lists for it.
        self.listed: dict[str, list[str]] = {}

    def search_deezer(self, artist, title):
        self.searches += 1
        if self.fail_search:
            raise ValueError('Could not reach Deezer')
        rows = [
            {'album_id': e['album_id'], 'name': e['name'], 'artist': ARTIST}
            for e in self.editions.values()
            if e['album_id'] in self.listed.get(title, self.editions)
        ]
        # Another artist's album of the same name never counts.
        return [*rows, {'album_id': '999', 'name': ALBUM, 'artist': 'Other'}]

    def read_deezer(self, album_id):
        self.reads.append(album_id)
        if album_id in self.failing_reads or album_id not in self.editions:
            raise ValueError('Deezer refused the request')
        return self.editions[album_id]

    def search_youtube(self, query, limit=10):
        return (
            [
                {
                    'album_id': 'MPREb_1',
                    'name': ALBUM,
                    'artists': [ARTIST],
                    'artist': ARTIST,
                    'year': '1998',
                    'url': 'https://music.youtube.com/browse/MPREb_1',
                }
            ]
            if self.youtube
            else []
        )

    def read_youtube(self, browse_id):
        return [
            {**_track(title, duration, n), 'source': 'youtube'}
            for n, (title, duration) in enumerate(self.youtube, start=1)
        ]

    def lookup(self):
        return _LOOKUP(
            search_deezer=self.search_deezer,
            read_deezer=self.read_deezer,
            search_youtube=self.search_youtube,
            read_youtube=self.read_youtube,
        )


@pytest.fixture(autouse=True)
def _fresh_cache():
    album_completion.clear_cache()
    yield
    album_completion.clear_cache()


@pytest.fixture
def library(monkeypatch, tmp_path):
    rows: list[dict[str, Any]] = []

    def listing(_ctx, *, allowed_keys=None):
        return _filter_entries(rows, allowed_keys)

    monkeypatch.setattr(album_completion, 'listing_for_request', listing)
    monkeypatch.setattr(access, 'listing_for_request', listing)
    monkeypatch.setattr(
        app_state, 'library_context', lambda: LibraryContext(tmp_path)
    )
    # No editions kept from another test (the server opens a real store).
    monkeypatch.setattr(app_state.state, 'album_editions', None)
    monkeypatch.setattr(app_state.state, 'kept_versions', None)
    return rows


def _complete(catalogues, artist=ARTIST, title=ALBUM, allowed=None):
    return complete_album(
        LibraryContext(Path('.')),
        artist,
        title,
        allowed_keys=allowed,
        lookup=catalogues.lookup(),
    )


def _owned(candidate) -> list[str]:
    return [t['name'] for t in candidate['tracks'] if t['owned']]


# ── the pick ────────────────────────────────────────────────────────────


def test_the_edition_with_most_of_the_album_wins(library):
    library.extend([
        _row('Angel', 380),
        _row('Teardrop', 331),
        _row('Superpredators', 315),
    ])
    catalogues = FakeCatalogues([
        _edition('1', ALBUM, STANDARD),
        _edition('2', 'Mezzanine (Deluxe)', DELUXE),
    ])
    result = _complete(catalogues)
    assert [c['id'] for c in result['candidates']] == ['2', '1']
    assert [c['owned_count'] for c in result['candidates']] == [3, 2]
    assert result['album'] == {
        'artist': ARTIST,
        'title': ALBUM,
        'year': '1998',
        'track_count': 3,
    }
    assert result['partial'] is False


def test_a_tie_goes_to_the_edition_closest_in_length(library):
    library.extend([_row('Angel', 379), _row('Teardrop', 330)])
    catalogues = FakeCatalogues([
        # Deezer lists the deluxe edition first; the standard one wins.
        _edition('2', 'Mezzanine (Deluxe)', DELUXE),
        _edition('1', 'Mezzanine [Remastered]', STANDARD),
    ])
    result = _complete(catalogues)
    assert [c['id'] for c in result['candidates']] == ['1', '2']
    assert _owned(result['candidates'][0]) == ['Angel', 'Teardrop']


def test_one_release_listed_twice_is_offered_once(library):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues([
        _edition('1', ALBUM, STANDARD),
        _edition('3', ALBUM, STANDARD),
    ])
    assert [c['id'] for c in _complete(catalogues)['candidates']] == ['1']


# ── what the library has ────────────────────────────────────────────────


def test_a_song_only_counts_on_this_album(library):
    library.extend([
        _row('Angel', 379),
        # The same song on a greatest hits.
        _row('Teardrop', 330, album='Collected'),
        # A live version on this very album.
        _row('Inertia Creeps (Live)', 357),
        # The album's own Risingson, but another recording (length).
        _row('Risingson', 340),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == ['Angel']
    assert candidate['owned_count'] == 1
    owned = candidate['tracks'][0]
    assert owned['library_file'] == f'{ARTIST}/{ALBUM}/{ARTIST} - Angel.mp3'
    assert 'library_file' not in candidate['tracks'][2]


def test_a_length_a_few_seconds_off_still_counts(library):
    library.extend([
        _row('Angel', 381.5),
        # Unknown length: the song key on this album decides.
        _row('Teardrop', 0),
        # YouTube's audio often runs a few seconds longer.
        _row('Risingson', 305),
        # Too far off: another recording.
        _row('Exchange', 270),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == ['Angel', 'Risingson', 'Teardrop']


def test_a_title_without_letters_or_digits_still_counts(library):
    # J.B.O.'s "#", Parkway Drive's "...": the song key has nothing of
    # them to compare.
    library.extend([_row('#', 14.3), _row('...', 72.9)])
    catalogues = FakeCatalogues([
        _edition('1', ALBUM, [('#', 14), ('...', 72), ('***', 15)]),
    ])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == ['#', '...']


def test_a_song_at_its_place_and_length_counts_under_a_near_title(library):
    library.extend([
        # One letter off in the tag ("Reven Hill" for "Raven Hill").
        _row('Risengson', 298.3, track_number=2),
        # The bonus track the catalogue names by its version.
        _row('Teardrop (Bonus Track)', 330.4, track_number=3),
    ])
    edition = _edition(
        '1',
        ALBUM,
        [('Angel', 379), ('Risingson', 298), ('Teardrop (Hellenic Mix)', 330)],
    )
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert _owned(candidate) == ['Risingson', 'Teardrop (Hellenic Mix)']
    assert candidate['owned_count'] == 2


@pytest.mark.parametrize(
    ('song', 'title', 'duration', 'number'),
    [
        ('Risingson', 'Risengson', 302.5, 2),  # more than a few seconds off
        ('Risingson', 'Risengson', 298, 5),  # at another track number
        ('Risingson', 'Risengson', 0, 2),  # length unknown
        ('Risingson', 'Dissolved Girl', 298, 2),  # another title
        ('Part 1', 'Part 2', 298, 2),  # one letter off, but a number
    ],
)
def test_a_near_title_needs_its_place_and_length(
    library, song, title, duration, number
):
    library.append(_row(title, duration, track_number=number))
    edition = _edition('1', ALBUM, [('Angel', 379), (song, 298)])
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert _owned(candidate) == []


def test_a_title_spelled_another_way_still_counts(library):
    library.extend([
        # Tagged with the version twice, in two catalogues' spellings.
        _row(
            'Angel (Live at Brixton) [2019 Remaster] '
            '(Live at Brixton; 2019 Remaster)',
            380,
        ),
        _row('Teardrop (Epic Version) (Epic Version)', 330),
        # The catalogue says it is remastered, the tag only the year.
        _row('Exchange (2016)', 251),
    ])
    catalogues = FakeCatalogues([
        _edition(
            '1',
            ALBUM,
            [
                ('Angel (Live at Brixton; 2019 Remaster)', 379),
                ('Teardrop (Epic Version)', 330),
                ('Exchange (2016 Remastered)', 251),
                ('Risingson', 298),
            ],
        ),
    ])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == [
        'Angel (Live at Brixton; 2019 Remaster)',
        'Teardrop (Epic Version)',
        'Exchange (2016 Remastered)',
    ]
    assert candidate['owned_count'] == 3


def test_a_version_named_on_one_side_only_counts_at_its_place(library):
    library.extend([
        # YouTube Music names the version, Deezer doesn't ...
        _row('Risingson (Versione italiana)', 300, track_number=2),
        # ... and the other way round.
        _row('Teardrop', 330, track_number=3),
        # Guests in the title, and a slash.
        _row(
            'Exchange / Horace Andy feat. Massive Attack', 252, track_number=4
        ),
    ])
    edition = _edition(
        '1',
        ALBUM,
        [
            ('Angel', 379),
            ('Risingson', 298),
            ('Teardrop (EP Version)', 330),
            ('Exchange', 251),
        ],
    )
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert _owned(candidate) == [
        'Risingson',
        'Teardrop (EP Version)',
        'Exchange',
    ]
    assert candidate['owned_count'] == 3


def test_a_version_elsewhere_on_the_album_is_another_recording(library):
    library.extend([
        # A live take further down the album, not the song at 2.
        _row('Risingson (Live)', 300, track_number=9),
        # No track number in the tag: nothing says it is the song at 3.
        _row('Teardrop (Live)', 330),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == []


def test_a_version_at_its_place_needs_a_close_length(library):
    library.append(_row('Risingson (Extended Mix)', 420, track_number=2))
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == []


def test_another_song_at_the_same_place_does_not_count(library):
    # Same place, same length, another title: another album's track 2.
    library.append(_row('Rising Force', 298, track_number=2))
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == []


def test_a_version_the_edition_lists_too_is_not_borrowed(library):
    # The edition has the song and its live take; the library the take,
    # numbered as the song.
    library.append(_row('Angel (Live)', 380, track_number=1))
    edition = _edition('1', ALBUM, [('Angel', 379), ('Angel (Live)', 381)])
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert _owned(candidate) == ['Angel (Live)']


def test_a_song_credited_to_someone_else_first_still_counts(library):
    library.extend([
        # The album's own song, its singer credited first in the tag.
        _row(
            'Teardrop',
            331,
            artist='Elizabeth Fraser',
            artists=['Elizabeth Fraser', ARTIST],
        ),
        # Too far off: another recording, whoever is credited.
        _row('Exchange', 270, artist='Horace Andy', artists=['Horace Andy']),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == ['Teardrop']


def test_a_file_is_not_borrowed_from_another_song_of_the_edition(library):
    # Two bands on one album, each with an "Intro" of about the same
    # length; the library has the second one's.
    library.append(_row('Intro', 62, artist='Band B', artists=['Band B']))
    edition = _edition('1', ALBUM, [('Intro', 60), ('Intro', 62)])
    edition['tracks'][0]['artists'] = ['Band A']
    edition['tracks'][1]['artists'] = ['Band B']
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert [t['owned'] for t in candidate['tracks']] == [False, True]
    assert candidate['owned_count'] == 1


# ── another version ─────────────────────────────────────────────────────


def _other(candidate) -> dict[str, dict[str, Any]]:
    return {
        t['name']: t['other_version']
        for t in candidate['tracks']
        if t.get('other_version')
    }


def test_a_song_the_album_has_in_another_length_is_another_version(library):
    # The audio of the official video where the album track belongs: the
    # song's title at the song's track number, 13 s longer.
    library.extend([
        _row('Angel', 379, track_number=1),
        _row('Risingson', 311.5, track_number=2),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == ['Angel']
    assert candidate['owned_count'] == 1
    assert _other(candidate) == {
        'Risingson': {
            'library_file': f'{ARTIST}/{ALBUM}/{ARTIST} - Risingson.mp3',
            'duration': 311.5,
            # What the Compare view shows; unknown here but the title.
            'title': 'Risingson',
            'codec': None,
            'bitrate': None,
            'sample_rate': None,
            'source': None,
        }
    }
    assert 'library_file' not in candidate['tracks'][1]


RISINGSON = f'{ARTIST}/{ALBUM}/{ARTIST} - Risingson.mp3'


def test_a_version_kept_after_comparing_is_the_albums_song(library):
    library.extend([
        _row('Angel', 379, track_number=1),
        _row('Risingson', 311.5, track_number=2),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = complete_album(
        LibraryContext(Path('.')),
        ARTIST,
        ALBUM,
        lookup=catalogues.lookup(),
        kept=frozenset({RISINGSON}),
    )['candidates']
    assert _owned(candidate) == ['Angel', 'Risingson']
    assert candidate['owned_count'] == 2
    risingson = candidate['tracks'][1]
    assert risingson['library_file'] == RISINGSON
    assert risingson['kept_version'] is True
    assert _other(candidate) == {}


def test_the_compare_view_learns_the_files_format_and_source(library):
    library.append(
        _row(
            'Risingson',
            311.5,
            track_number=2,
            codec='opus',
            bitrate=160_000,
            sample_rate=48000,
        )
    )
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    asked: list[str] = []

    def source_of(file):
        asked.append(file)
        return {'kind': 'youtube', 'id': 'dQw4w9WgXcQ'}

    (candidate,) = complete_album(
        LibraryContext(Path('.')),
        ARTIST,
        ALBUM,
        lookup=catalogues.lookup(),
        source_of=source_of,
    )['candidates']
    other = _other(candidate)['Risingson']
    assert (other['codec'], other['bitrate'], other['sample_rate']) == (
        'opus',
        160_000,
        48000,
    )
    assert other['source'] == {'kind': 'youtube', 'id': 'dQw4w9WgXcQ'}
    # Only the files in another version are asked about.
    assert asked == [RISINGSON]


def test_a_files_source_says_where_its_audio_came_from(monkeypatch):
    class Sources:
        def __init__(self, rows):
            self.rows = rows

        def get(self, file):
            return self.rows.get(file)

    monkeypatch.setattr(
        app_state.state,
        'download_sources',
        Sources({
            'a.opus': {'source': 'dQw4w9WgXcQ'},
            'b.opus': {'source': 'https://soundcloud.com/band/song'},
            'c.opus': {'source': 'not a source'},
        }),
    )
    monkeypatch.setattr(
        app_state.state,
        'hand_replaced',
        Sources({'c.opus': {'source': 'file'}}),
    )
    source = library_routes._file_source
    assert source('a.opus') == {
        'kind': 'youtube',
        'id': 'dQw4w9WgXcQ',
        'url': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
        'replaced': '',
    }
    assert source('b.opus')['url'] == 'https://soundcloud.com/band/song'
    assert source('b.opus')['kind'] == 'link'
    assert source('c.opus') == {
        'kind': '',
        'id': '',
        'url': '',
        'replaced': 'file',
    }
    assert source('d.opus') is None


class _JsonRequest:
    def __init__(self, body):
        self.body = body

    async def json(self):
        return self.body


def test_keep_mine_and_forgetting_it(library, monkeypatch, tmp_path):
    library.append(_row('Risingson', 311.5, track_number=2))
    monkeypatch.setattr(
        library_routes, 'listing_for_request', lambda _ctx: library
    )
    store = KeptVersions(tmp_path / 'library.db')
    monkeypatch.setattr(app_state.state, 'kept_versions', store)

    def keep(body):
        return asyncio.run(
            library_routes.library_album_keep_version(_JsonRequest(body))
        )

    def forget(body):
        return asyncio.run(
            library_routes.library_album_forget_versions(_JsonRequest(body))
        )

    assert keep({'file': RISINGSON, 'album': ALBUM}) == {'kept': True}
    assert keep({'file': '/' + RISINGSON}) == {'kept': False}
    assert store.files() == {RISINGSON}
    with pytest.raises(HTTPException) as caught:
        keep({'file': f'{ARTIST}/{ALBUM}/elsewhere.mp3'})
    assert caught.value.status_code == 404
    with pytest.raises(HTTPException) as caught:
        keep({'file': ''})
    assert caught.value.status_code == 400
    assert forget({'files': [RISINGSON]}) == {'forgotten': 1}
    assert store.files() == frozenset()
    keep({'file': RISINGSON})
    assert forget({'all': True}) == {'forgotten': 1}
    with pytest.raises(HTTPException) as caught:
        forget({'files': []})
    assert caught.value.status_code == 400


def test_kept_versions_store(tmp_path):
    store = KeptVersions(tmp_path / 'library.db', clock=lambda: 1000.0)
    assert store.keep('a\\b.opus', artist='A', album='B', title='C')
    assert not store.keep('/a/b.opus')
    assert not store.keep(' ')
    assert store.files() == {'a/b.opus'}
    assert store.forget(['a/b.opus', 'x']) == 1
    assert store.forget([]) == 0
    assert store.forget_all() == 0


def test_another_version_may_spell_its_title_another_way(library):
    library.append(
        _row(
            'The Comeback (feat. Band & Guest of Band)', 268.5, track_number=1
        )
    )
    edition = _edition(
        '1', ALBUM, [('The Comeback (feat. Guest of Band)', 255)]
    )
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert list(_other(candidate)) == ['The Comeback (feat. Guest of Band)']


def test_another_version_may_credit_guests_the_album_leaves_out(library):
    # The tag credits the guests, the catalogue doesn't, and the file is
    # another recording (115 s shorter): still the song at its place.
    library.append(
        _row(
            'Risingson (feat. Guest & Other Guest)',
            200,
            artist=f'{ARTIST}; Guest & Other Guest',
            artists=[ARTIST, 'Guest & Other Guest'],
            track_number=2,
        )
    )
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == []
    assert list(_other(candidate)) == ['Risingson']
    assert _other(candidate)['Risingson']['duration'] == 200


def test_the_same_title_elsewhere_on_the_album_is_not_its_version(library):
    library.extend([
        # At another track number: a reprise, a bonus take.
        _row('Risingson', 340, track_number=7),
        # No track number in the tag.
        _row('Teardrop', 400),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _owned(candidate) == []
    assert _other(candidate) == {}


def test_another_title_at_the_songs_place_is_not_its_version(library):
    library.append(_row('Risingson (Live)', 340, track_number=2))
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _other(candidate) == {}


def test_another_song_of_the_edition_is_not_a_songs_other_version(library):
    # Two bands on one album, each with an "Intro"; the file is the
    # second one's, tagged as track 1.
    library.append(
        _row('Intro', 92, artist='Band B', artists=['Band B'], track_number=1)
    )
    edition = _edition('1', ALBUM, [('Intro', 60), ('Intro', 92)])
    edition['tracks'][0]['artists'] = ['Band A']
    edition['tracks'][1]['artists'] = ['Band B']
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert [t['owned'] for t in candidate['tracks']] == [False, True]
    assert _other(candidate) == {}


def _request(user_id: int, role: str = 'user') -> Request:
    principal = Principal('device', 'client', '', user_id, f'u{user_id}', role)
    return Request({
        'type': 'http',
        'headers': [],
        'state': {'principal': principal},
    })


def test_a_song_hidden_from_a_user_is_not_theirs(library, monkeypatch):
    library.extend([_row('Angel', 379), _row('Teardrop', 330)])
    hidden = HiddenRules(track_paths=frozenset({library[1]['file']}))
    monkeypatch.setattr(access, 'hidden_rules', lambda: hidden)
    monkeypatch.setattr(app_state.state, 'settings', {})
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    monkeypatch.setattr(album_completion, 'Lookup', catalogues.lookup)

    def owned_for(request):
        result = library_routes.library_album_completion(
            request, artist=ARTIST, album=ALBUM
        )
        return _owned(result['candidates'][0])

    assert owned_for(_request(5)) == ['Angel']
    assert owned_for(_request(1, 'admin')) == ['Angel', 'Teardrop']


# ── the downloads join the album ────────────────────────────────────────


def test_missing_tracks_carry_the_library_album(library):
    library.extend([_row('Angel', 379), _row('Teardrop', 330)])
    catalogues = FakeCatalogues([
        _edition('1', 'Mezzanine (Remastered)', STANDARD)
    ])
    (candidate,) = _complete(catalogues, 'massive attack', 'MEZZANINE')[
        'candidates'
    ]
    missing = [t for t in candidate['tracks'] if not t['owned']]
    assert [(t['name'], t['track_number']) for t in missing] == [
        ('Risingson', 2),
        ('Inertia Creeps', 4),
        ('Exchange', 5),
        ('Dissolved Girl', 6),
    ]
    for track in missing:
        assert track['album_name'] == ALBUM
        assert track['album_artist'] == ARTIST
        assert track['compilation'] is False
        assert (track['year'], track['release_date']) == ('1998', '1998-04-20')
        assert track['album_track_total'] == 6
    # A YouTube Music match only fills in what a song lacks.
    match = {'videoId': 'x', 'album': {'name': 'Mezzanine (Deluxe)'}}
    enriched = enrich_from_match(dict(missing[0]), match)
    assert enriched['album_name'] == ALBUM


def test_a_compilation_stays_a_compilation(library):
    library.extend([
        {
            **_row('Angel', 379),
            'album_artist': 'Various Artists',
            'compilation': True,
        },
    ])
    catalogues = FakeCatalogues([
        {**_edition('1', ALBUM, STANDARD), 'artist': 'Various Artists'}
    ])
    catalogues.search_deezer = lambda artist, title: [
        {'album_id': '1', 'name': ALBUM, 'artist': 'Various Artists'}
    ]
    (candidate,) = _complete(catalogues, 'Various Artists', ALBUM)[
        'candidates'
    ]
    track = candidate['tracks'][1]
    assert (track['album_artist'], track['compilation']) == (
        'Various Artists',
        True,
    )


needs_ffmpeg = pytest.mark.skipif(
    shutil.which('ffmpeg') is None, reason='no ffmpeg'
)


def _mp3(path: Path, seconds: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            'ffmpeg',
            '-nostdin',
            '-loglevel',
            'error',
            '-y',
            '-f',
            'lavfi',
            '-i',
            f'anullsrc=r=22050:cl=mono:d={seconds}',
            '-c:a',
            'libmp3lame',
            '-b:a',
            '32k',
            str(path),
        ],
        check=True,
    )
    return path


@pytest.fixture
def disk_library(tmp_path):
    """A library folder on disk, read like the server reads it."""

    ctx = LibraryContext(download_dir=tmp_path / 'downloads')
    invalidate_library_paths_cache()
    set_listing_refresh_fn(lambda: list_library_entries(ctx))
    yield ctx
    set_listing_refresh_fn(lambda: None)
    invalidate_library_paths_cache()


def _save(dl: Downloader, song: dict[str, Any], seconds: float) -> str:
    """Write *song* where a download of it lands, tagged as the downloader
    tags it; its folder, relative to the downloads folder."""

    folder, prefix, name = dl._expected_location(song, None)
    embed_metadata(
        _mp3(folder / f'{name}.mp3', seconds), song, download_cover=False
    )
    return prefix


@needs_ffmpeg
def test_a_completed_song_lands_in_the_same_album_and_folder(disk_library):
    """The Library shows one album with one more song, not two albums."""

    dl = Downloader(
        disk_library.download_dir,
        organize_by_artist=True,
        organize_by_album=True,
    )
    edition = _edition(
        '1', 'Mezzanine (Remastered)', [('Angel', 2), ('Risingson', 3)]
    )
    # The album as an earlier download left it: one song, in its folder.
    owned = {**edition['tracks'][0], 'album_name': ALBUM, 'year': '1998'}
    owned['release_date'] = '1998'
    folder = _save(dl, owned, 2)
    list_library_entries(disk_library)

    (candidate,) = complete_album(
        disk_library, ARTIST, ALBUM, lookup=FakeCatalogues([edition]).lookup()
    )['candidates']
    assert _owned(candidate) == ['Angel']
    assert (
        _save(dl, candidate['tracks'][1], 3) == folder == f'{ARTIST}/{ALBUM}/'
    )

    invalidate_library_paths_cache()
    rows = list_library_entries(disk_library)
    assert sorted(
        (r['track_number'], r['title'], r['album'], r['year']) for r in rows
    ) == [(1, 'Angel', ALBUM, '1998'), (2, 'Risingson', ALBUM, '1998')]
    assert [
        (a['artist'], a['title'], a['track_count'])
        for a in library_album_index(disk_library)
    ] == [(ARTIST, ALBUM, 2)]


# ── looking it up ───────────────────────────────────────────────────────


# ── what a download would only duplicate ───────────────────────────────


def _unowned(candidate, key: str) -> dict[str, Any]:
    return {
        t['name']: t.get(key) for t in candidate['tracks'] if not t['owned']
    }


def test_a_song_the_library_has_on_another_album_is_marked(library):
    library.extend([
        _row('Angel', 379),
        # On a greatest hits, and as a single.
        _row('Teardrop', 330, album='Collected'),
        _row('Risingson', 299, album='Risingson'),
        # Another recording on a live album.
        _row('Exchange (Live)', 251, album='Live'),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _unowned(candidate, 'in_library') == {
        'Risingson': f'{ARTIST}/Risingson/{ARTIST} - Risingson.mp3',
        'Teardrop': f'{ARTIST}/Collected/{ARTIST} - Teardrop.mp3',
        'Inertia Creeps': None,
        'Exchange': None,
        'Dissolved Girl': None,
    }
    assert 'tracklist_differs' not in candidate


def test_a_song_hidden_from_a_user_is_not_held_for_them(library, monkeypatch):
    library.extend([
        _row('Angel', 379),
        _row('Risingson', 299, album='Risingson'),
    ])
    hidden = HiddenRules(track_paths=frozenset({library[1]['file']}))
    monkeypatch.setattr(access, 'hidden_rules', lambda: hidden)
    monkeypatch.setattr(app_state.state, 'settings', {})
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    monkeypatch.setattr(album_completion, 'Lookup', catalogues.lookup)

    def held_for(request):
        result = library_routes.library_album_completion(
            request, artist=ARTIST, album=ALBUM
        )
        tracks = result['candidates'][0]['tracks']
        return [t['name'] for t in tracks if t.get('in_library')]

    assert held_for(_request(5)) == []
    assert held_for(_request(1, 'admin')) == ['Risingson']


@pytest.mark.parametrize(
    ('their_code', 'held'),
    [('GBAAA9800002', False), ('GBAAA9800001', True), ('', True)],
)
def test_two_codes_tell_recordings_of_one_title_apart(
    library, their_code, held
):
    library.extend([
        _row('Angel', 379),
        _row('Intro', 60, album='Earlier', isrc='GBAAA9800001'),
    ])
    edition = _edition('1', ALBUM, [('Intro', 61), *STANDARD[:2]])
    edition['tracks'][0]['isrc'] = their_code
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert bool(candidate['tracks'][0].get('in_library')) is held


def test_a_song_at_a_number_another_file_holds_is_marked(library):
    library.extend([
        _row('Angel', 379, track_number=1),
        # A song of no edition at Inertia Creeps' number: another
        # edition's track, or the same song under a title too far off.
        _row('Interlude', 120, track_number=4),
        _row('Exchange', 251, track_number=5),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert _unowned(candidate, 'place_taken') == {
        'Risingson': None,
        'Teardrop': None,
        'Inertia Creeps': f'{ARTIST}/{ALBUM}/{ARTIST} - Interlude.mp3',
        'Dissolved Girl': None,
    }
    assert 'tracklist_differs' not in candidate


def test_an_edition_whose_numbers_other_songs_hold_is_another_release(
    library,
):
    library.extend([
        _row('Rise', 292, track_number=1),
        _row('Godly', 245, track_number=2),
        _row('Legends', 238, track_number=3),
    ])
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    (candidate,) = _complete(catalogues)['candidates']
    assert candidate['owned_count'] == 0
    assert candidate['tracklist_differs'] is True
    assert sum(1 for t in candidate['tracks'] if t.get('place_taken')) == 3


def test_an_edition_repeating_its_numbers_takes_no_places(library):
    # Two discs: the files carry no disc to tell them apart.
    library.extend([
        _row('Angel', 379, track_number=1),
        _row('Bonus', 200, track_number=2),
    ])
    edition = _edition('1', ALBUM, STANDARD)
    for track, number in zip(edition['tracks'], [1, 2, 3, 1, 2, 3]):
        track['track_number'] = number
    (candidate,) = _complete(FakeCatalogues([edition]))['candidates']
    assert _owned(candidate) == ['Angel']
    assert not any(t.get('place_taken') for t in candidate['tracks'])


def test_no_listing_answers_no_candidates(library):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues()
    result = _complete(catalogues)
    assert result['candidates'] == []
    assert result['partial'] is False


def test_youtube_music_answers_when_deezer_has_nothing(library):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues(youtube=STANDARD)
    (candidate,) = _complete(catalogues)['candidates']
    assert (candidate['source'], candidate['id']) == ('youtube', 'MPREb_1')
    assert _owned(candidate) == ['Angel']


def test_youtube_music_answers_when_deezer_is_down(library):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues(youtube=STANDARD, fail_search=True)
    result = _complete(catalogues)
    assert result['partial'] is True
    assert [c['source'] for c in result['candidates']] == ['youtube']


def test_deezer_down_and_nothing_else_is_a_502(library, monkeypatch):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues(fail_search=True)
    with pytest.raises(LookupFailed):
        _complete(catalogues)
    monkeypatch.setattr(access, 'allowed_entry_keys', lambda _r: None)
    monkeypatch.setattr(album_completion, 'Lookup', catalogues.lookup)
    with pytest.raises(HTTPException) as caught:
        library_routes.library_album_completion(
            _request(1, 'admin'), artist=ARTIST, album=ALBUM
        )
    assert caught.value.status_code == 502
    assert 'Deezer' in caught.value.detail


def test_an_album_the_library_lacks_is_a_404(library, monkeypatch):
    library.append(_row('Angel', 379))
    monkeypatch.setattr(access, 'allowed_entry_keys', lambda _r: None)
    with pytest.raises(HTTPException) as caught:
        library_routes.library_album_completion(
            _request(1, 'admin'), artist=ARTIST, album='Protection'
        )
    assert caught.value.status_code == 404
    with pytest.raises(HTTPException) as caught:
        library_routes.library_album_completion(
            _request(1, 'admin'), artist=' ', album=ALBUM
        )
    assert caught.value.status_code == 400


def test_an_edition_that_cant_be_read_is_left_out(library):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues([
        _edition('1', ALBUM, STANDARD),
        _edition('2', 'Mezzanine (Deluxe)', DELUXE),
    ])
    catalogues.failing_reads.add('2')
    result = _complete(catalogues)
    assert [c['id'] for c in result['candidates']] == ['1']
    assert result['partial'] is True


def test_editions_are_kept_for_a_while(library):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues([_edition('1', ALBUM, STANDARD)])
    first = _complete(catalogues)
    library.append(_row('Teardrop', 330))
    second = _complete(catalogues)
    assert catalogues.searches == 1
    assert catalogues.reads == ['1']
    # What the library has is worked out again every time.
    assert _owned(first['candidates'][0]) == ['Angel']
    assert _owned(second['candidates'][0]) == ['Angel', 'Teardrop']


LIVE_ALBUM = 'Mezzanine (Live)'


def _studio_and_live():
    """Deezer with an album and its live album - one album by
    ``album_key`` - listing the live one alone under its own title."""

    catalogues = FakeCatalogues([
        _edition('1', ALBUM, STANDARD),
        _edition('2', LIVE_ALBUM, [('Angel (Live)', 421), ('Karmacoma', 300)]),
    ])
    catalogues.listed[LIVE_ALBUM] = ['2']
    return catalogues


def test_an_album_is_not_judged_by_another_albums_editions(library):
    library.extend([
        _row('Angel', 379),
        _row('Angel (Live)', 420, album=LIVE_ALBUM),
    ])
    catalogues = _studio_and_live()

    live = _complete(catalogues, title=LIVE_ALBUM)
    studio = _complete(catalogues)

    assert [c['id'] for c in live['candidates']] == ['2']
    assert studio['candidates'][0]['id'] == '1'
    assert _owned(studio['candidates'][0]) == ['Angel']


def test_kept_editions_are_the_albums_own(library, tmp_path):
    store = AlbumEditions(tmp_path / 'library.db')
    catalogues = _studio_and_live()
    find_editions(ARTIST, LIVE_ALBUM, catalogues.lookup(), store=store)
    album_completion.clear_cache()

    assert kept_editions(ARTIST, ALBUM, store) is None
    assert [e['id'] for e in kept_editions(ARTIST, LIVE_ALBUM, store)] == ['2']
    # The Library groups albums whatever the case: so are they kept.
    assert kept_editions(ARTIST, ' mezzanine (LIVE)', store) is not None


def test_a_partial_answer_is_not_kept(library):
    library.append(_row('Angel', 379))
    catalogues = FakeCatalogues(youtube=STANDARD, fail_search=True)
    find_editions(ARTIST, ALBUM, catalogues.lookup())
    find_editions(ARTIST, ALBUM, catalogues.lookup())
    assert catalogues.searches == 2


def test_library_only_mode_blocks_the_lookup():
    assert library_only.remote_route('/api/library/albums/complete', 'GET')
