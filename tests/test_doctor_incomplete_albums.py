"""The Doctor's Incomplete albums: every library album missing songs
(issue #724).

Offline: Deezer and YouTube Music are stand-ins; the kept editions and
the "not interested" list are real stores on temporary databases. See
``downtify/doctor/incomplete_albums.py``.
"""

from __future__ import annotations

import asyncio
import base64
import json
import zlib
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.requests import Request

from downtify.auth.core import Principal
from downtify.discovery.discover import album_key
from downtify.doctor import incomplete_albums
from downtify.doctor.incomplete_albums import (
    CataloguesUnreachable,
    IgnoredAlbums,
    Scope,
    check_albums,
    sort_key,
)
from downtify.library import album_completion, album_editions, library_only
from downtify.library.album_editions import AlbumEditions
from downtify.library.catalog import LibraryContext, _filter_entries
from downtify.library.kept_versions import KeptVersions
from downtify.services import access
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.web.admin_access import admin_user
from downtify.web.routes import doctor as doctor_routes
from downtify.web.routes import library as library_routes

DAY = 86_400
# The class itself, before a test swaps the module's name for a factory.
_LOOKUP = album_completion.Lookup


def _row(artist: str, album: str, title: str, duration: float, **extra):
    return {
        'file': f'{artist}/{album}/{artist} - {title}.mp3',
        'title': title,
        'artist': extra.pop('track_artist', artist),
        'album': album,
        'album_artist': artist,
        'year': '1998',
        'release_date': '1998-04-20',
        'duration': duration,
        'has_cover': True,
        **extra,
    }


def _edition(
    album_id: str, artist: str, name: str, songs: list[tuple[str, int]]
) -> dict[str, Any]:
    tracks = [
        {
            'song_id': f'deezer-{album_id}-{number}',
            'name': title,
            'artists': [artist],
            'album_name': name,
            'album_artist': artist,
            'duration': seconds,
            'track_number': number,
            'album_track_total': len(songs),
            'year': '2019',
            'release_date': '2019-01-01',
            'preview_url': 'https://cdnt-preview/expiring?hdnea=exp=1',
            'source': 'deezer',
        }
        for number, (title, seconds) in enumerate(songs, start=1)
    ]
    return {
        'album_id': album_id,
        'name': name,
        'artist': artist,
        'year': '2019',
        'cover_url': f'https://cdn/{album_id}.jpg',
        'url': f'https://www.deezer.com/album/{album_id}',
        'release_type': 'Album',
        'track_count': len(tracks),
        'tracks': tracks,
    }


MEZZANINE = [
    ('Angel', 379),
    ('Risingson', 298),
    ('Teardrop', 330),
    ('Inertia Creeps', 357),
    ('Exchange', 251),
    ('Dissolved Girl', 366),
]
DUMMY = [('Mysterons', 302), ('Sour Times', 254), ('Strangers', 238)]
MOON_SAFARI = [('La Femme d’Argent', 429), ('Sexy Boy', 298)]
NOW = [('Song A', 200), ('Song B', 210), ('Song C', 220)]


class Catalogue:
    """Deezer and YouTube Music as :class:`album_completion.Lookup` asks
    them; counts every request."""

    def __init__(self, editions=()):
        self.editions = {e['album_id']: e for e in editions}
        self.down = False
        self.failing: set[str] = set()
        self.calls = 0
        self.searches: list[tuple[str, str]] = []
        self.reads: list[str] = []

    def search_deezer(self, artist, title):
        self.calls += 1
        self.searches.append((artist, title))
        if self.down or album_key(artist, title) in self.failing:
            raise ValueError('Could not reach Deezer')
        wanted = album_key(artist, title)
        rows = [
            {
                'album_id': e['album_id'],
                'name': e['name'],
                'artist': e['artist'],
            }
            for e in self.editions.values()
            if album_key(e['artist'], e['name']) == wanted
        ]
        return [*rows, {'album_id': '999', 'name': title, 'artist': 'Other'}]

    def read_deezer(self, album_id):
        self.calls += 1
        self.reads.append(album_id)
        if album_id not in self.editions:
            raise ValueError('Deezer refused the request')
        return self.editions[album_id]

    def search_youtube(self, query, limit=10):
        self.calls += 1
        return []

    def read_youtube(self, browse_id):
        self.calls += 1
        return []

    def lookup(self):
        return _LOOKUP(
            search_deezer=self.search_deezer,
            read_deezer=self.read_deezer,
            search_youtube=self.search_youtube,
            read_youtube=self.read_youtube,
        )


def _catalogue() -> Catalogue:
    return Catalogue([
        _edition('1', 'Massive Attack', 'Mezzanine', MEZZANINE),
        _edition('2', 'Portishead', 'Dummy', DUMMY),
        _edition('3', 'Air', 'Moon Safari', MOON_SAFARI),
        _edition('4', 'Various Artists', 'Now 50', NOW),
    ])


def _library() -> list[dict[str, Any]]:
    return [
        # 2 of 6.
        _row('Massive Attack', 'Mezzanine', 'Angel', 380),
        _row('Massive Attack', 'Mezzanine', 'Teardrop', 331),
        # 1 of 3 (one song, from a playlist).
        _row('Portishead', 'Dummy', 'Sour Times', 255),
        # Complete.
        _row('Air', 'Moon Safari', 'La Femme d’Argent', 430),
        _row('Air', 'Moon Safari', 'Sexy Boy', 300),
        # No catalogue lists it.
        _row('Nobody', 'Imaginary', 'Nothing', 100),
        _row('Nobody', 'Imaginary', 'Nothing Else', 100),
        _row('Nobody', 'Imaginary', 'Nothing More', 100),
        # A compilation (the flag makes it one album).
        _row(
            'Various Artists',
            'Now 50',
            'Song A',
            200,
            track_artist='Band A',
            compilation=True,
        ),
    ]


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def _fresh_cache():
    album_completion.clear_cache()
    yield
    album_completion.clear_cache()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    return AlbumEditions(tmp_path / 'library.db', clock=clock)


def _check(entries, catalogue, store=None, **kwargs):
    kwargs.setdefault('scope', Scope())
    return check_albums(
        entries, lookup=catalogue.lookup(), store=store, **kwargs
    )


def _verdicts(result):
    return {(a['artist'], a['title']): a for a in result['albums']}


# ── scope ───────────────────────────────────────────────────────────────


def test_the_scope_takes_albums_by_size_and_leaves_compilations_out():
    entries = _library()
    catalogue = _catalogue()

    every = _check(entries, catalogue)
    assert set(_verdicts(every)) == {
        ('Massive Attack', 'Mezzanine'),
        ('Portishead', 'Dummy'),
    }
    assert every['counts'] == {
        'albums': 5,
        'in_scope': 4,
        'incomplete': 2,
        'to_check': 0,
        'other_versions': 0,
        'kept': 0,
        'complete': 1,
        'not_found': 1,
        'failed': 0,
        'ignored': 0,
        'left': 0,
    }

    two = _check(entries, catalogue, scope=Scope(min_songs=2))
    assert set(_verdicts(two)) == {('Massive Attack', 'Mezzanine')}
    assert two['counts']['in_scope'] == 3

    three = _check(entries, catalogue, scope=Scope(min_songs=3))
    assert three['counts']['in_scope'] == 1
    assert three['counts']['not_found'] == 1

    with_va = _check(entries, catalogue, scope=Scope(compilations=True))
    assert ('Various Artists', 'Now 50') in _verdicts(with_va)
    assert with_va['scope'] == {'min_songs': 1, 'compilations': True}


# ── the same verdict as Complete album ──────────────────────────────────


def test_the_check_decides_each_album_as_complete_album_does(monkeypatch):
    entries = [
        *_library(),
        # On a greatest hits: not this album's.
        _row('Massive Attack', 'Collected', 'Risingson', 298),
        # Another recording under the album's title (length).
        _row('Massive Attack', 'Mezzanine', 'Exchange', 290),
        # A few seconds off: still the album's.
        _row('Massive Attack', 'Mezzanine', 'Dissolved Girl', 372),
    ]
    catalogue = _catalogue()
    catalogue.editions['5'] = _edition(
        '5',
        'Massive Attack',
        'Mezzanine (Deluxe)',
        [*MEZZANINE, ('Superpredators', 315)],
    )
    result = _check(entries, catalogue, scope=Scope(compilations=True))
    monkeypatch.setattr(
        album_completion,
        'listing_for_request',
        lambda _ctx, *, allowed_keys=None: _filter_entries(
            entries, allowed_keys
        ),
    )
    listed = _verdicts(result)
    for artist, title in listed:
        album_completion.clear_cache()
        (best, *_others) = album_completion.complete_album(
            LibraryContext(Path('.')),
            artist,
            title,
            lookup=catalogue.lookup(),
        )['candidates']
        row = listed[(artist, title)]
        owned = [i for i, t in enumerate(best['tracks']) if t['owned']]
        assert row['edition']['id'] == best['id']
        assert row['owned'] == len(owned)
        assert row['total'] == best['track_count']
        assert row['missing_at'] == [
            i for i in range(best['track_count']) if i not in owned
        ]
    mezzanine = listed[('Massive Attack', 'Mezzanine')]
    assert (mezzanine['owned'], mezzanine['total']) == (3, 6)
    assert mezzanine['edition']['title'] == 'Mezzanine'
    assert mezzanine['editions'] == 2


def test_an_album_whose_songs_are_only_spelled_differently_is_complete():
    entries = [
        _row('J.B.O.', 'Nur die Besten werden alt', 'Ansage', 15.6),
        # No letter or digit to compare.
        _row('J.B.O.', 'Nur die Besten werden alt', '#', 14.3),
        # Tagged with the version twice.
        _row(
            'Iron Maiden',
            'Ed Hunter',
            'Iron Maiden (Live at Long Beach Arena) [1998 Remaster] '
            '(Live at Long Beach Arena; 1998 Remaster)',
            260.4,
        ),
        _row('Iron Maiden', 'Ed Hunter', 'The Trooper (1998 Remaster)', 250.7),
    ]
    catalogue = Catalogue([
        _edition(
            '1',
            'J.B.O.',
            'Nur die Besten werden alt',
            [('Ansage', 16), ('#', 14)],
        ),
        _edition(
            '2',
            'Iron Maiden',
            'Ed Hunter',
            [
                ('Iron Maiden (Live at Long Beach Arena; 1998 Remaster)', 260),
                ('The Trooper (1998 Remaster)', 250),
            ],
        ),
    ])
    result = _check(entries, catalogue)
    assert result['albums'] == []
    assert result['counts']['complete'] == 2


def test_a_song_in_another_version_is_told_apart_from_a_missing_one():
    entries = [
        _row('Portishead', 'Dummy', 'Mysterons', 302, track_number=1),
        # Listed as 254 s: the album has the song, in another version.
        _row('Portishead', 'Dummy', 'Sour Times', 280, track_number=2),
        # Nothing missing, one song in another version (listed as 298 s).
        _row('Air', 'Moon Safari', 'La Femme d’Argent', 430, track_number=1),
        _row('Air', 'Moon Safari', 'Sexy Boy', 180, track_number=2),
    ]
    result = _check(entries, _catalogue())
    albums = _verdicts(result)
    dummy = albums['Portishead', 'Dummy']
    assert (dummy['owned'], dummy['total']) == (1, 3)
    assert (dummy['missing'], dummy['other_version']) == (1, 1)
    assert dummy['missing_at'] == [2]
    assert dummy['other_at'] == [1]
    assert dummy['other_files'] == [
        'Portishead/Dummy/Portishead - Sour Times.mp3'
    ]
    # Lacking nothing else, it is to check, not incomplete.
    assert list(albums) == [('Portishead', 'Dummy')]
    others = {a['title']: a for a in result['to_check']}
    assert list(others) == ['Moon Safari', 'Dummy']
    safari = others['Moon Safari']
    assert safari['verdict'] == 'to_check'
    assert (safari['owned'], safari['total']) == (1, 2)
    assert (safari['missing'], safari['other_version']) == (0, 1)
    assert safari['missing_at'] == []
    assert others['Dummy']['verdict'] == 'incomplete'
    counts = result['counts']
    assert (counts['incomplete'], counts['to_check']) == (1, 1)
    assert (counts['other_versions'], counts['complete']) == (2, 0)


def _other_versions() -> list[dict[str, Any]]:
    return [
        _row('Portishead', 'Dummy', 'Mysterons', 302, track_number=1),
        _row('Portishead', 'Dummy', 'Sour Times', 280, track_number=2),
        _row('Air', 'Moon Safari', 'La Femme d’Argent', 430, track_number=1),
        _row('Air', 'Moon Safari', 'Sexy Boy', 180, track_number=2),
    ]


SEXY_BOY = 'Air/Moon Safari/Air - Sexy Boy.mp3'
SOUR_TIMES = 'Portishead/Dummy/Portishead - Sour Times.mp3'


def test_a_song_kept_in_its_own_version_is_the_albums():
    result = _check(_other_versions(), _catalogue(), kept_versions={SEXY_BOY})
    assert result['to_check'][0]['title'] == 'Dummy'
    assert len(result['to_check']) == 1
    counts = result['counts']
    assert (counts['to_check'], counts['complete'], counts['kept']) == (
        0,
        1,
        1,
    )


def test_the_page_gets_a_settled_copy_of_the_check():
    result = _check(_other_versions(), _catalogue())
    assert incomplete_albums.settled_kept(result, {'elsewhere.mp3'}) is result
    settled = incomplete_albums.settled_kept(result, {SEXY_BOY})
    assert [a['title'] for a in settled['to_check']] == ['Dummy']
    assert len(result['to_check']) == 2


def test_songs_kept_since_the_check_settle_its_result():
    result = _check(_other_versions(), _catalogue())
    assert incomplete_albums.settle_kept(result, {'/' + SEXY_BOY}) == 1
    # Moon Safari lacked nothing else: complete, off the list.
    assert [a['title'] for a in result['to_check']] == ['Dummy']
    counts = result['counts']
    assert (counts['to_check'], counts['complete']) == (0, 1)
    assert (counts['other_versions'], counts['kept']) == (1, 1)
    # Dummy still lacks a song: it stays incomplete, on both lists until
    # its other version is kept too.
    assert incomplete_albums.settle_kept(result, {SEXY_BOY, SOUR_TIMES}) == 1
    assert result['to_check'] == []
    (dummy,) = result['albums']
    assert (dummy['owned'], dummy['missing'], dummy['other_version']) == (
        2,
        1,
        0,
    )
    assert (dummy['verdict'], dummy['kept']) == ('incomplete', 1)
    assert result['counts']['other_versions'] == 0
    # Nothing new: nothing changes.
    assert incomplete_albums.settle_kept(result, {SEXY_BOY}) == 0


def test_the_check_reads_fewer_editions_and_the_dialog_reads_them_all(
    store,
):
    entries = [_row('Massive Attack', 'Mezzanine', 'Angel', 379)]
    catalogue = Catalogue([
        _edition(str(n), 'Massive Attack', f'Mezzanine [{n}]', MEZZANINE[:n])
        for n in range(1, 6)
    ])
    _check(entries, catalogue, store)
    assert len(catalogue.reads) == album_completion.SCAN_CANDIDATES

    album_completion.clear_cache()
    catalogue.reads.clear()
    rows = album_completion.album_rows(entries, 'Massive Attack', 'Mezzanine')
    answer = album_completion.completion_for(
        rows, lookup=catalogue.lookup(), store=store
    )
    # More editions than the check read: the dialog looks them all up.
    assert len(catalogue.reads) == album_completion.CANDIDATES_MAX
    assert len(answer['candidates']) == album_completion.CANDIDATES_MAX

    # And keeps them, for both.
    album_completion.clear_cache()
    catalogue.reads.clear()
    album_completion.completion_for(
        rows, lookup=catalogue.lookup(), store=store
    )
    _check(entries, catalogue, store)
    assert catalogue.reads == []


# ── kept answers ────────────────────────────────────────────────────────


def test_a_second_check_asks_no_catalogue(store):
    entries = _library()
    catalogue = _catalogue()
    first = _check(entries, catalogue, store)
    assert first['lookups']['looked_up'] == 4
    assert first['lookups']['kept'] == 0
    assert first['lookups']['requests'] == catalogue.calls > 0

    album_completion.clear_cache()
    catalogue.calls = 0
    # What the library has is worked out again every time.
    entries.append(_row('Portishead', 'Dummy', 'Mysterons', 302))
    second = _check(entries, catalogue, store)
    assert catalogue.calls == 0
    assert second['lookups'] == {'looked_up': 0, 'kept': 4, 'requests': 0}
    assert _verdicts(second)[('Portishead', 'Dummy')]['owned'] == 2


def test_expired_answers_are_looked_up_again(store, clock):
    entries = _library()
    catalogue = _catalogue()
    _check(entries, catalogue, store)

    album_completion.clear_cache()
    catalogue.searches.clear()
    # "Not found" goes first ...
    clock.now += (album_editions.NOT_FOUND_DAYS + 1) * DAY
    _check(entries, catalogue, store)
    assert catalogue.searches == [('Nobody', 'Imaginary')]

    album_completion.clear_cache()
    catalogue.searches.clear()
    # ... then everything.
    clock.now += album_editions.FOUND_DAYS * DAY
    _check(entries, catalogue, store)
    assert len(catalogue.searches) == 4


def test_a_failed_lookup_is_reported_and_not_kept(store):
    entries = _library()
    catalogue = _catalogue()
    catalogue.failing.add(album_key('Portishead', 'Dummy'))

    first = _check(entries, catalogue, store)
    assert first['counts']['failed'] == 1
    assert first['failed'] == [{'artist': 'Portishead', 'title': 'Dummy'}]
    # The others were checked all the same.
    assert first['counts']['incomplete'] + first['counts']['complete'] == 2

    album_completion.clear_cache()
    catalogue.failing.clear()
    catalogue.searches.clear()
    second = _check(entries, catalogue, store)
    assert catalogue.searches == [('Portishead', 'Dummy')]
    assert second['counts']['failed'] == 0


def test_catalogues_down_end_the_check_without_hammering(store):
    entries = [
        _row('Artist', f'Album {n}', f'Song {n}', 200) for n in range(40)
    ]
    catalogue = _catalogue()
    catalogue.down = True
    with pytest.raises(CataloguesUnreachable):
        _check(entries, catalogue, store)
    streak = incomplete_albums.FAIL_STREAK
    workers = incomplete_albums.SCAN_WORKERS
    assert len(catalogue.searches) <= streak + workers - 1
    assert store.count() == 0


def test_stop_keeps_what_was_checked(store):
    entries = _library()
    catalogue = _catalogue()
    done: list[int] = []
    result = _check(
        entries,
        catalogue,
        store,
        workers=1,
        progress=lambda d, t: done.append(d),
        should_stop=lambda: len(done) > 2,
    )
    counts = result['counts']
    checked = sum(
        counts[k] for k in ('incomplete', 'complete', 'not_found', 'failed')
    )
    assert result['cancelled'] is True
    assert checked == 2
    assert counts['left'] == counts['in_scope'] - checked == 2
    assert len(result['albums']) == counts['incomplete']


def test_closest_to_complete_comes_first():
    rows = [
        {
            'artist': 'A',
            'title': 'Half',
            'owned': 5,
            'total': 10,
            'missing': 5,
        },
        {'artist': 'B', 'title': 'One', 'owned': 1, 'total': 2, 'missing': 1},
        {
            'artist': 'C',
            'title': 'Big',
            'owned': 11,
            'total': 12,
            'missing': 1,
        },
        {'artist': 'D', 'title': 'Two', 'owned': 1, 'total': 3, 'missing': 2},
    ]
    assert [r['title'] for r in sorted(rows, key=sort_key)] == [
        'Big',
        'One',
        'Two',
        'Half',
    ]
    result = _check(_library(), _catalogue())
    assert [a['title'] for a in result['albums']] == ['Dummy', 'Mezzanine']


# ── the stores ──────────────────────────────────────────────────────────


def test_album_editions_store(backend_db, clock):
    store = AlbumEditions(backend_db, clock=clock, max_albums=3)
    edition = _edition('1', 'Massive Attack', 'Mezzanine', MEZZANINE)
    store.put('k1', [edition], candidates=3, more=False, artist='MA')
    store.put('k2', [], candidates=3, more=False)
    store.put('k3', [edition], candidates=3, more=True)

    (kept,) = store.get('k1', candidates=5)
    assert kept['tracks'][0]['name'] == 'Angel'
    # Deezer's preview links expire: not kept.
    assert 'preview_url' not in kept['tracks'][0]
    assert store.get('k2', candidates=3) == []
    assert store.get('k3', candidates=3) is not None
    # Fewer editions read than asked for, and more listed.
    assert store.get('k3', candidates=5) is None
    assert store.get('nope', candidates=1) is None

    clock.now += album_editions.NOT_FOUND_DAYS * DAY + 1
    assert store.get('k2', candidates=3) is None
    assert store.get('k1', candidates=3) is not None
    store.put('k4', [edition], candidates=3, more=False)
    clock.now += 1
    store.put('k5', [edition], candidates=3, more=False)
    # k2 expired; then the oldest beyond the bound.
    assert store.prune() == 2
    assert store.count() == 3
    assert store.get('k1', candidates=3) is None
    assert store.forget('k5') == 1
    assert store.forget() == 2


def _kept_by_an_older_downtify(store, key, editions):
    """Album *key*'s answer as Downtify kept it before it read a Deezer
    album past the 25 tracks its own answer embeds."""

    store.put(key, editions, candidates=3, more=False)
    raw = json.dumps(editions, separators=(',', ':')).encode('utf-8')
    with store.db.connect() as conn:
        conn.execute(
            'UPDATE album_editions SET editions = ? WHERE album_key = ?',
            (base64.b64encode(zlib.compress(raw)).decode('ascii'), key),
        )


def _edition_of(count: int, source: str = 'deezer'):
    songs = [(f'Song {n}', 200) for n in range(1, count + 1)]
    return {**_edition('1', 'Artist', 'Long Album', songs), 'source': source}


def test_a_deezer_album_kept_as_its_first_25_tracks_is_looked_up_again(
    backend_db, clock
):
    store = AlbumEditions(backend_db, clock=clock)
    _kept_by_an_older_downtify(store, 'cut', [_edition_of(25)])

    assert store.get('cut', candidates=3) is None


@pytest.mark.parametrize(
    'edition', [_edition_of(24), _edition_of(26), _edition_of(25, 'youtube')]
)
def test_other_answers_of_an_older_downtify_stay_kept(
    backend_db, clock, edition
):
    store = AlbumEditions(backend_db, clock=clock)
    _kept_by_an_older_downtify(store, 'whole', [edition])

    (kept,) = store.get('whole', candidates=3)
    assert len(kept['tracks']) == len(edition['tracks'])


def test_a_deezer_album_of_25_tracks_read_whole_stays_kept(backend_db, clock):
    store = AlbumEditions(backend_db, clock=clock)
    edition = _edition_of(25)
    store.put('whole', [edition], candidates=3, more=False)

    (kept,) = store.get('whole', candidates=3)
    assert len(kept['tracks']) == 25
    # As it was put: nothing of how it is kept comes back with it.
    assert set(kept) == set(edition)


def test_ignored_albums_store(backend_db):
    ignored = IgnoredAlbums(backend_db)
    assert ignored.ignore([('Massive Attack', 'Mezzanine'), ('', 'x')]) == 1
    assert ignored.ignore([('massive attack', 'MEZZANINE')]) == 0
    assert ignored.keys() == {
        incomplete_albums.identity('Massive Attack', 'Mezzanine')
    }
    assert ignored.forget() == 1
    assert ignored.keys() == set()


# ── the Doctor's routes ─────────────────────────────────────────────────


@pytest.fixture
def doctor(tmp_path, monkeypatch, store):
    entries = _library()
    catalogue = _catalogue()

    def listing(_ctx, *, allowed_keys=None):
        return _filter_entries(entries, allowed_keys)

    monkeypatch.setattr(doctor_routes, 'listing_for_request', listing)
    monkeypatch.setattr(album_completion, 'listing_for_request', listing)
    monkeypatch.setattr(access, 'listing_for_request', listing)
    monkeypatch.setattr(incomplete_albums, 'Lookup', catalogue.lookup)
    monkeypatch.setattr(album_completion, 'Lookup', catalogue.lookup)
    monkeypatch.setattr(
        app_state, 'library_context', lambda: LibraryContext(tmp_path)
    )
    monkeypatch.setattr(app_state.state, 'album_editions', store)
    kept = KeptVersions(tmp_path / 'kept.db')
    monkeypatch.setattr(app_state.state, 'kept_versions', kept)
    monkeypatch.setattr(app_state.state, 'downloader', object())
    monkeypatch.setattr(app_state.state, 'storage_quotas', None)
    monkeypatch.setattr(app_state.state, 'settings', {})
    monkeypatch.setattr(doctor_routes, '_last', {})
    monkeypatch.setattr(doctor_routes, '_state', {})
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(doctor_routes, '_job', {})
    monkeypatch.setattr(
        doctor_routes, '_ignored', IgnoredAlbums(tmp_path / 'dupes.db')
    )
    monkeypatch.setattr(doctor_routes, 'admin_user', lambda _request: 1)

    async def no_activity(*_args, **_kwargs):
        return None

    monkeypatch.setattr(
        doctor_routes.activity_service, 'log_activity', no_activity
    )
    queued: list[dict[str, Any]] = []

    async def submit(songs, playlist_url, **kwargs):
        queued.append({'songs': songs, 'url': playlist_url, **kwargs})
        return {'job_ids': [s['song_id'] for s in songs], 'count': len(songs)}

    monkeypatch.setattr(
        doctor_routes.batch_jobs, 'submit_playlist_batch', submit
    )
    return {
        'entries': entries,
        'catalogue': catalogue,
        'queued': queued,
        'kept': kept,
    }


def _request() -> Request:
    principal = Principal('session', 'web', '', 1, 'admin', 'admin')
    return Request({
        'type': 'http',
        'headers': [],
        'state': {'principal': principal},
    })


def _scan(**scope) -> dict[str, Any]:
    async def run():
        await doctor_routes.albums_scan(doctor_routes.AlbumsScan(**scope))
        while doctor_routes._job.get('state') == 'running':
            await asyncio.sleep(0.01)
        return dict(doctor_routes._job)

    return asyncio.run(run())


def _download(*albums) -> dict[str, Any]:
    payload = doctor_routes.AlbumsDownload(albums=list(albums))
    return asyncio.run(doctor_routes.albums_download(payload, _request()))


def test_the_check_is_a_doctor_job_kept_for_the_page(doctor):
    job = _scan(min_songs=1)
    assert job['state'] == 'done'
    assert job['kind'] == 'albums'
    last = asyncio.run(doctor_routes.doctor_status())['last']['albums']
    result = last['result']
    assert result['scanned_at']
    assert [a['title'] for a in result['albums']] == ['Dummy', 'Mezzanine']
    assert job['progress']['done'] == job['progress']['total'] == 4


def test_catalogues_down_fail_the_job_clearly(doctor):
    doctor['catalogue'].down = True
    doctor['entries'].extend(
        _row('Artist', f'Album {n}', f'Song {n}', 200) for n in range(20)
    )
    job = _scan()
    assert job['state'] == 'failed'
    assert job['error'] == {'code': 'albums_unreachable'}
    assert 'albums' not in doctor_routes._last


def test_not_interested_hides_an_album_until_listed_again(doctor):
    _scan()
    answer = asyncio.run(
        doctor_routes.albums_ignore(
            doctor_routes.AlbumsIgnore(
                albums=[{'artist': 'portishead', 'album': 'dummy'}]
            )
        )
    )
    assert answer == {'ignored': 1}
    last = doctor_routes._last_albums()
    assert [a['title'] for a in last['albums']] == ['Mezzanine']
    assert (last['counts']['incomplete'], last['counts']['ignored']) == (1, 1)

    doctor['catalogue'].searches.clear()
    album_completion.clear_cache()
    app_state.state.album_editions.forget()
    _scan()
    last = doctor_routes._last_albums()
    assert [a['title'] for a in last['albums']] == ['Mezzanine']
    assert last['counts']['ignored'] == 1
    # Not even looked up.
    assert ('Portishead', 'Dummy') not in doctor['catalogue'].searches

    reset = asyncio.run(doctor_routes.albums_ignore_reset())
    assert reset == {'forgotten': 1}
    _scan()
    last = doctor_routes._last_albums()
    assert [a['title'] for a in last['albums']] == ['Dummy', 'Mezzanine']


def test_download_queues_what_each_album_lacks_tagged_to_join_it(doctor):
    _scan()
    answer = _download(
        {'artist': 'Massive Attack', 'album': 'Mezzanine'},
        {
            'artist': 'Portishead',
            'album': 'Dummy',
            'edition': {'source': 'deezer', 'id': '2'},
        },
    )
    assert answer['queued'] == 6
    assert answer['albums'] == 2
    assert answer['skipped_owned'] == 0
    assert answer['skipped_held'] == 0
    assert answer['failed'] == []
    (batch,) = doctor['queued']
    assert not batch['url']
    assert batch['user_id'] == 1
    assert batch['generate_m3u'] is False
    songs = {(s['album_name'], s['name']): s for s in batch['songs']}
    assert sorted(songs) == [
        ('Dummy', 'Mysterons'),
        ('Dummy', 'Strangers'),
        ('Mezzanine', 'Dissolved Girl'),
        ('Mezzanine', 'Exchange'),
        ('Mezzanine', 'Inertia Creeps'),
        ('Mezzanine', 'Risingson'),
    ]
    risingson = songs[('Mezzanine', 'Risingson')]
    # The library album's title, album artist and year; the edition's
    # track number and count.
    assert risingson['album_artist'] == 'Massive Attack'
    assert risingson['compilation'] is False
    assert (risingson['year'], risingson['release_date']) == (
        '1998',
        '1998-04-20',
    )
    assert (risingson['track_number'], risingson['album_track_total']) == (
        2,
        6,
    )
    assert risingson['downtify_track_order'] == 1
    assert 'owned' not in risingson
    assert 'library_file' not in risingson
    # The rows say what was queued.
    queued = {
        a['title']: a.get('queued')
        for a in doctor_routes._last_albums()['albums']
    }
    assert queued == {'Dummy': 2, 'Mezzanine': 4}


def test_download_skips_songs_the_library_got_meanwhile(doctor):
    _scan()
    doctor['entries'].append(
        _row('Massive Attack', 'Mezzanine', 'Risingson', 300)
    )
    answer = _download({'artist': 'Massive Attack', 'album': 'Mezzanine'})
    assert answer['queued'] == 3
    assert answer['skipped_owned'] == 1
    names = [s['name'] for s in doctor['queued'][0]['songs']]
    assert 'Risingson' not in names


def test_download_leaves_a_song_in_another_version_alone(doctor):
    # "Strangers" is listed as 238 s; a download next to the file would
    # make it a second track 3.
    doctor['entries'].append(
        _row('Portishead', 'Dummy', 'Strangers', 270, track_number=3)
    )
    _scan()
    answer = _download({'artist': 'Portishead', 'album': 'Dummy'})
    assert answer['queued'] == 1
    assert answer['failed'] == []
    (song,) = doctor['queued'][0]['songs']
    assert song['name'] == 'Mysterons'
    assert 'other_version' not in song


def _last_albums() -> dict[str, Any]:
    status = asyncio.run(doctor_routes.doctor_status())
    return status['last']['albums']['result']


def test_a_song_kept_since_the_check_counts_when_the_page_reads_it(doctor):
    doctor['entries'].append(
        _row('Portishead', 'Dummy', 'Strangers', 270, track_number=3)
    )
    _scan()
    assert [a['title'] for a in _last_albums()['to_check']] == ['Dummy']
    doctor['kept'].keep('Portishead/Dummy/Portishead - Strangers.mp3')
    result = _last_albums()
    assert result['to_check'] == []
    dummy = next(a for a in result['albums'] if a['title'] == 'Dummy')
    assert (dummy['other_version'], dummy['kept']) == (0, 1)
    assert result['counts']['kept'] == 1
    # Offered for comparing again, it is back.
    doctor['kept'].forget(['Portishead/Dummy/Portishead - Strangers.mp3'])
    assert [a['title'] for a in _last_albums()['to_check']] == ['Dummy']
    doctor['kept'].keep('Portishead/Dummy/Portishead - Strangers.mp3')
    # And the next check counts it the same.
    _scan()
    assert _last_albums()['to_check'] == []
    assert _last_albums()['counts']['kept'] == 1


def test_not_interested_takes_an_album_off_both_lists(doctor):
    doctor['entries'].append(
        _row('Portishead', 'Dummy', 'Strangers', 270, track_number=3)
    )
    _scan()
    payload = doctor_routes.AlbumsIgnore(
        albums=[{'artist': 'Portishead', 'album': 'Dummy'}]
    )
    asyncio.run(doctor_routes.albums_ignore(payload))
    result = _last_albums()
    assert 'Dummy' not in [a['title'] for a in result['albums']]
    assert result['to_check'] == []
    assert result['counts']['other_versions'] == 0


def test_download_leaves_out_what_it_would_only_duplicate(doctor):
    doctor['entries'].extend([
        # Risingson as a single.
        _row('Massive Attack', 'Risingson', 'Risingson', 299),
        # Mezzanine's track 4 holds a song of no edition.
        _row('Massive Attack', 'Mezzanine', 'Interlude', 120, track_number=4),
    ])
    _scan()
    row = _verdicts(doctor_routes._last_albums())[
        ('Massive Attack', 'Mezzanine')
    ]
    assert (row['missing'], row['held'], row['taken']) == (4, 1, 1)
    assert row['to_download'] == 2
    answer = _download({'artist': 'Massive Attack', 'album': 'Mezzanine'})
    assert answer['queued'] == 2
    assert answer['skipped_held'] == 2
    songs = doctor['queued'][0]['songs']
    assert sorted(s['name'] for s in songs) == ['Dissolved Girl', 'Exchange']
    assert not any('in_library' in s or 'place_taken' in s for s in songs)


def test_a_song_two_picked_albums_lack_is_queued_once(doctor):
    doctor['catalogue'].editions['6'] = _edition(
        '6', 'Portishead', 'Roseland', [('Strangers', 238), ('Roads', 300)]
    )
    doctor['entries'].append(_row('Portishead', 'Roseland', 'Roads', 301))
    _scan()
    answer = _download(
        {'artist': 'Portishead', 'album': 'Dummy'},
        {'artist': 'Portishead', 'album': 'Roseland'},
    )
    assert answer['queued'] == 2
    assert answer['skipped_held'] == 1
    assert list(answer['album_songs'].values()) == [2]
    names = sorted(s['name'] for s in doctor['queued'][0]['songs'])
    assert names == ['Mysterons', 'Strangers']


def test_an_edition_that_is_another_release_downloads_nothing():
    entries = [
        _row('Tommee Profitt', 'Cinematic Songs', 'Rise', 292, track_number=1),
        _row(
            'Tommee Profitt', 'Cinematic Songs', 'Godly', 245, track_number=2
        ),
    ]
    catalogue = Catalogue([
        _edition(
            '5',
            'Tommee Profitt',
            'Cinematic Songs',
            [('Hero', 231), ('Tomorrow We Fight', 200), ('We Runnin', 231)],
        )
    ])
    (album,) = _check(entries, catalogue)['albums']
    assert (album['owned'], album['missing'], album['taken']) == (0, 3, 2)
    assert album['tracklist_differs'] is True
    assert album['to_download'] == 0


def test_download_takes_only_albums_and_editions_the_check_found(doctor):
    with pytest.raises(HTTPException) as err:
        _download({'artist': 'Massive Attack', 'album': 'Mezzanine'})
    assert err.value.status_code == 409
    assert err.value.detail == {'code': 'rescan_first', 'section': 'albums'}

    _scan()
    answer = _download(
        {'artist': 'Air', 'album': 'Moon Safari'},
        {
            'artist': 'Massive Attack',
            'album': 'Mezzanine',
            'edition': {'source': 'deezer', 'id': '777'},
        },
    )
    assert answer['queued'] == 0
    assert doctor['queued'] == []
    assert [f['error'] for f in answer['failed']] == [
        'albums_not_listed',
        'albums_edition_unknown',
    ]

    # Gone from the library since the check.
    doctor['entries'][:] = [
        e for e in doctor['entries'] if e['album'] != 'Dummy'
    ]
    answer = _download({'artist': 'Portishead', 'album': 'Dummy'})
    assert answer['failed'][0]['error'] == 'albums_not_in_library'

    # The kept editions expired meanwhile: check again first.
    app_state.state.album_editions.forget()
    album_completion.clear_cache()
    answer = _download({'artist': 'Massive Attack', 'album': 'Mezzanine'})
    assert answer['failed'][0]['error'] == 'albums_check_again'

    with pytest.raises(ValidationError):
        doctor_routes.AlbumsDownload(albums=[])
    with pytest.raises(ValidationError):
        doctor_routes.AlbumsScan(min_songs=4)


def test_library_only_mode_refuses_the_check_and_the_download(
    doctor, monkeypatch
):
    assert library_only.remote_route('/api/doctor/albums/scan', 'POST')
    assert library_only.remote_route('/api/doctor/albums/download', 'POST')
    assert not library_only.remote_route('/api/doctor/albums/ignore', 'POST')
    monkeypatch.setattr(
        app_state.state,
        'settings',
        {**app_settings.DEFAULT_SETTINGS, 'library_only': True},
    )
    app = FastAPI()
    app.include_router(doctor_routes.router)
    app.dependency_overrides[admin_user] = lambda: 1
    client = TestClient(app)
    for path in ('/api/doctor/albums/scan', '/api/doctor/albums/download'):
        response = client.post(path, json={})
        assert response.status_code == 409, path
        assert response.json()['detail'] == library_only.DETAIL
    assert doctor_routes._job == {}


def test_the_album_page_route_keeps_its_answer_and_uses_the_kept_editions(
    doctor,
):
    request = _request()
    first = library_routes.library_album_completion(
        request, artist='Massive Attack', album='Mezzanine'
    )
    assert set(first) == {'album', 'candidates', 'partial'}
    assert set(first['album']) == {'artist', 'title', 'year', 'track_count'}
    (candidate,) = first['candidates']
    assert {'owned_count', 'tracks', 'source', 'id', 'title'} <= set(candidate)

    # A restart forgets what's in memory, not what was kept.
    album_completion.clear_cache()
    doctor['catalogue'].calls = 0
    again = library_routes.library_album_completion(
        request, artist='Massive Attack', album='Mezzanine'
    )
    assert doctor['catalogue'].calls == 0
    assert [t['owned'] for t in again['candidates'][0]['tracks']] == [
        t['owned'] for t in candidate['tracks']
    ]
