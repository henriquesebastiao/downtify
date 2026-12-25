"""Prefer time-synced lyrics (``lyrics_prefer_synced``): every provider is
asked for lyrics with timestamps before plain ones are taken (issue #858)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from mutagen.id3 import ID3, USLT

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import Downloader
from downtify.library.external import _lyrics_for_import
from downtify.services import state as app_state
from downtify.services.settings import DEFAULT_SETTINGS
from downtify.tagging import lyrics
from downtify.tagging.lyrics import Lyrics
from downtify.tagging.lyrics_cache import LyricsLookupCache
from downtify.upgrade import deemix as deemix_upgrade
from downtify.upgrade.runner import (
    CATEGORY_LYRICS,
    LibraryUpgradeRunner,
    UpgradeOptions,
)
from downtify.upgrade.store import LibraryUpgradeDB
from downtify.web.routes import settings as settings_routes
from tests.test_api_settings import _FakeRequest
from tests.test_library_upgrade import _context, _deps, _write_track
from tests.test_lyrics_providers import SONG, calls  # noqa: F401  # fixture

SYNCED = '[00:01.00]Never gonna give you up'
ALL = ['lrclib', 'netease', 'kugou']


# ── The lookup ───────────────────────────────────────────────────────


def test_a_later_providers_synced_lyrics_beat_plain_ones(calls):  # noqa: F811
    asked, answers = calls
    answers['lrclib'] = Lyrics(plain='words only')
    answers['netease'] = Lyrics(synced=SYNCED)

    found = lyrics.fetch(SONG, ALL, prefer_synced=True)

    assert found.synced == SYNCED
    # The first synced lyrics end the search.
    assert asked == ['lrclib', 'netease']


def test_plain_lyrics_are_kept_when_no_provider_has_synced_ones(calls):  # noqa: F811
    asked, answers = calls
    answers['netease'] = Lyrics(plain='first words')
    answers['kugou'] = Lyrics(plain='other words')

    found = lyrics.fetch(SONG, ALL, prefer_synced=True)

    assert found.plain == 'first words'
    assert asked == ALL


def test_a_provider_with_plain_lyrics_is_not_remembered_as_empty(
    calls,  # noqa: F811
    tmp_path,
):
    asked, answers = calls
    answers['lrclib'] = Lyrics(plain='words only')
    cache = LyricsLookupCache(tmp_path / 'lib.db')

    lyrics.fetch(SONG, ALL, cache, prefer_synced=True)
    asked.clear()
    again = lyrics.fetch(SONG, ALL, cache, prefer_synced=True)

    # A second download still gets the plain lyrics; the two providers
    # that had nothing at all aren't asked again.
    assert again.plain == 'words only'
    assert asked == ['lrclib']


# ── The setting ──────────────────────────────────────────────────────


def test_it_is_on_by_default():
    assert DEFAULT_SETTINGS['lyrics_prefer_synced'] is True
    assert DEFAULT_SETTINGS['lyrics_synced_only'] is False


def test_saving_it_reaches_the_running_downloader(tmp_path, monkeypatch):
    downloader = Downloader(tmp_path, lyrics_providers=ALL)
    downloader.lyrics_prefer_synced = True
    monkeypatch.setattr(app_state.state, 'downloader', downloader)
    monkeypatch.setattr(app_state.state, 'settings_path', None)
    monkeypatch.setattr(app_state.state, 'settings', dict(DEFAULT_SETTINGS))

    saved = asyncio.run(
        settings_routes.update_settings_endpoint(
            _FakeRequest({'lyrics_prefer_synced': False})
        )
    )

    assert saved['lyrics_prefer_synced'] is False
    assert downloader.lyrics_prefer_synced is False


@pytest.mark.parametrize('prefer', [True, False])
def test_a_download_looks_lyrics_up_as_set(tmp_path, monkeypatch, prefer):
    seen: list[dict] = []
    monkeypatch.setattr(
        downloader_mod.lyrics_mod,
        'fetch',
        lambda *_args, **options: seen.append(options),
    )
    monkeypatch.setattr(downloader_mod, '_fetch_itunes_genre', lambda _s: '')
    downloader = Downloader(tmp_path, lyrics_providers=ALL)
    downloader.download_cover_art = False
    downloader.write_isrc = False
    downloader.lyrics_prefer_synced = prefer

    downloader_mod._MetadataLookups(downloader, dict(SONG)).collect()

    assert seen == [{'prefer_synced': True} if prefer else {}]


@pytest.mark.parametrize('prefer', [True, False])
def test_songs_from_an_extra_folder_follow_it(
    calls,  # noqa: F811
    tmp_path,
    prefer,
):
    _asked, answers = calls
    answers['lrclib'] = Lyrics(plain='words only')
    answers['netease'] = Lyrics(synced=SYNCED)
    track = _write_track(tmp_path / 'a.mp3', cover_px=300)

    found, missed = _lyrics_for_import(
        track,
        dict(SONG),
        {
            'download_lyrics': True,
            'lyrics_providers': ALL,
            'lyrics_prefer_synced': prefer,
        },
        None,
    )

    assert not missed
    assert bool(found.synced) is prefer


@pytest.mark.parametrize('prefer', [True, False])
def test_deemix_songs_follow_it(calls, tmp_path, monkeypatch, prefer):  # noqa: F811
    _asked, answers = calls
    answers['lrclib'] = Lyrics(plain='words only')
    answers['netease'] = Lyrics(synced=SYNCED)
    track = _write_track(tmp_path / 'a.mp3', cover_px=300)
    dest = tmp_path / 'lyrics' / 'a.lrc'
    monkeypatch.setattr(lyrics, 'lrc_path_for', lambda _path: dest)
    service = SimpleNamespace(
        settings=lambda: {
            'lyrics_providers': ALL,
            'lyrics_prefer_synced': prefer,
        },
        lyrics_cache=None,
        _config=lambda: {'source_dir': str(tmp_path / 'deemix')},
    )

    deemix_upgrade.DeemixLibraryUpgrade._missing_lyrics(
        service,
        track,
        {'title': SONG['name'], 'artist': {'name': 'Rick Astley'}},
    )

    assert dest.read_text(encoding='utf-8') == (
        SYNCED if prefer else 'words only'
    )


# ── Upgrade library ──────────────────────────────────────────────────


def _runner(ctx, tmp_path, settings):
    return LibraryUpgradeRunner(
        LibraryUpgradeDB(tmp_path / 'lib.db'), _deps(ctx, settings=settings)
    )


def _run(runner, **options):
    runner.start_scan(
        UpgradeOptions(
            categories=(CATEGORY_LYRICS,), start_after_scan=True, **options
        )
    )
    for _ in range(2):  # the scan's thread, then the upgrade's
        worker = runner._worker
        if worker is not None:
            worker.join(timeout=30)
    return runner.status()


def _track(ctx, *, plain=''):
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=1200)
    if plain:
        tags = ID3(str(track))
        tags.add(USLT(encoding=3, lang='eng', desc='', text=plain))
        tags.save(str(track), v2_version=4)
    return track


def _tag(track):
    return [str(frame.text) for frame in ID3(str(track)).getall('USLT')]


PREFER = {'lyrics_providers': ALL, 'lyrics_prefer_synced': True}


def test_upgrade_swaps_plain_lyrics_for_synced_ones(calls, tmp_path):  # noqa: F811
    _asked, answers = calls
    answers['lrclib'] = Lyrics(plain='words only')
    answers['kugou'] = Lyrics(plain='Never gonna', synced=SYNCED)
    ctx = _context(tmp_path)
    track = _track(ctx, plain='words only')

    status = _run(_runner(ctx, tmp_path, PREFER))

    assert status['summary']['plain_lyrics_only'] == 1
    assert status['lyrics']['added'] == 1
    assert track.with_suffix('.lrc').read_text(encoding='utf-8') == SYNCED
    # The tag stays readable text: only Time-synced lyrics only puts
    # timestamps there.
    assert _tag(track) == ['Never gonna']


def test_upgrade_leaves_plain_lyrics_when_nothing_better_is_found(
    calls,  # noqa: F811
    tmp_path,
):
    _asked, answers = calls
    answers['lrclib'] = Lyrics(plain='other words')
    ctx = _context(tmp_path)
    track = _track(ctx, plain='my own words')
    before = track.read_bytes()
    runner = _runner(ctx, tmp_path, PREFER)

    status = _run(runner, recheck_days=30)

    assert status['lyrics']['added'] == 0
    assert status['lyrics']['not_found'] == 1
    assert track.read_bytes() == before
    # Remembered, so the next scan doesn't list it again.
    assert _run_scan(runner)['summary']['recently_checked'] == 1


def _run_scan(runner):
    runner.start_scan(
        UpgradeOptions(categories=(CATEGORY_LYRICS,), recheck_days=30)
    )
    runner._worker.join(timeout=30)
    return runner.status()


def test_upgrade_gives_a_song_without_lyrics_plain_ones(calls, tmp_path):  # noqa: F811
    _asked, answers = calls
    answers['lrclib'] = Lyrics(plain='words only')
    ctx = _context(tmp_path)
    track = _track(ctx)

    assert _run(_runner(ctx, tmp_path, PREFER))['lyrics']['added'] == 1
    assert _tag(track) == ['words only']


@pytest.mark.parametrize('before', [{}, {'lyrics_synced_only': True}])
def test_an_earlier_check_made_another_way_does_not_skip_the_song(
    tmp_path, monkeypatch, before
):
    monkeypatch.setattr(lyrics, 'fetch', lambda *_a, **_k: None)
    ctx = _context(tmp_path)
    _track(ctx, plain='words only')
    settings = {'lyrics_providers': ALL, **before}
    runner = _runner(ctx, tmp_path, settings)
    _run(runner, recheck_days=30)

    settings.pop('lyrics_synced_only', None)
    settings['lyrics_prefer_synced'] = True

    assert _run_scan(runner)['summary']['tracks'] == 1


def test_synced_only_stays_the_stricter_one(calls, tmp_path):  # noqa: F811
    _asked, answers = calls
    answers['lrclib'] = Lyrics(plain='words only')
    ctx = _context(tmp_path)
    track = _track(ctx)

    status = _run(
        _runner(ctx, tmp_path, {**PREFER, 'lyrics_synced_only': True})
    )

    assert status['lyrics']['not_found'] == 1
    assert _tag(track) == []
