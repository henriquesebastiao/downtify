"""Scanning a library for tracks to repair, and repairing them safely."""

from __future__ import annotations

import errno
import os
import struct
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

import pytest
from mutagen.flac import VCFLACDict
from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, TPE2, TRCK

from downtify.library.catalog import LibraryContext
from downtify.library.metadata_cache import LibraryMetadataCache
from downtify.tagging import cover_sources
from downtify.tagging.lyrics import Lyrics
from downtify.upgrade import runner as library_upgrade
from downtify.upgrade.runner import (
    CATEGORY_ARTWORK,
    CATEGORY_LYRICS,
    CATEGORY_METADATA,
    LibraryUpgradeRunner,
    UpgradeDeps,
    UpgradeOptions,
    song_for_track,
    staging_path,
    track_findings,
    upgrade_track,
)
from downtify.upgrade.store import (
    JOB_DONE,
    JOB_QUEUED,
    JOB_SKIPPED,
    STATE_DONE,
    STATE_PAUSED,
    STATE_READY,
    STATE_RUNNING,
    LibraryUpgradeDB,
    check_is_fresh,
)


def test_upgrade_with_central_lyrics_on_another_volume(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3')
    before_mtime = track.stat().st_mtime_ns
    destination = tmp_path / 'central-lyrics' / 'a.lrc'
    monkeypatch.setattr(
        library_upgrade.lyrics_mod, '_lrc_resolve', lambda _audio: destination
    )
    monkeypatch.setattr(
        library_upgrade.lyrics_mod,
        'fetch',
        lambda *_a, **_k: Lyrics(plain='line', synced='[00:01.00] line'),
    )
    replace = os.replace

    def same_volume(src: str, dst: str) -> None:
        if Path(src).parent != Path(dst).parent:
            raise OSError(errno.EXDEV, 'Cross-device link')
        replace(src, dst)

    monkeypatch.setattr(library_upgrade.os, 'replace', same_volume)
    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_LYRICS,)),
    )
    assert outcome.status == JOB_DONE
    assert destination.is_file()
    assert '[00:01.00] line' in destination.read_text(encoding='utf-8')
    assert track.stat().st_mtime_ns == before_mtime
    assert not staging_path(track).with_suffix('.lrc').exists()


# One MPEG-1 Layer III frame at 128 kbit/s, 44.1 kHz. mutagen reads the
# duration from the header plus the file size, so a stream of these is a
# playable-looking file without shipping an audio fixture.
_MP3_FRAME = b'\xff\xfb\x90\x00' + b'\x00' * 413


def _png(size: int) -> bytes:
    return (
        b'\x89PNG\r\n\x1a\n'
        + struct.pack('>I', 13)
        + b'IHDR'
        + struct.pack('>II', size, size)
        + b'\x08\x06\x00\x00\x00'
    )


#: Tags a track downloaded by Downtify normally carries. A test blanks
#: one of these to stand for a track an older version tagged poorly.
_FULL_TAGS = {
    'album': 'Album',
    'album_artist': 'Artist',
    'year': '2020',
    'track_number': '3',
}


def _write_track(
    path: Path, *, cover_px: int = 0, frames: int = 100, **overrides: str
) -> Path:
    fields = {**_FULL_TAGS, **overrides}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_MP3_FRAME * frames)
    tags = ID3()
    tags.add(TIT2(encoding=3, text='Track'))
    tags.add(TPE1(encoding=3, text='Artist'))
    if fields['album']:
        tags.add(TALB(encoding=3, text=fields['album']))
    if fields['album_artist']:
        tags.add(TPE2(encoding=3, text=fields['album_artist']))
    if fields['year']:
        tags.add(TDRC(encoding=3, text=fields['year']))
    if fields['track_number']:
        tags.add(TRCK(encoding=3, text=str(fields['track_number'])))
    if cover_px:
        tags.add(
            APIC(
                encoding=3,
                mime='image/png',
                type=3,
                desc='Cover',
                data=_png(cover_px),
            )
        )
    tags.save(str(path), v2_version=4)
    return path


def _context(tmp_path: Path) -> LibraryContext:
    return LibraryContext(
        download_dir=tmp_path / 'downloads',
        metadata_cache=LibraryMetadataCache(tmp_path / 'lib.db'),
    )


def _deps(
    ctx: LibraryContext,
    *,
    version: str = '3.0.0',
    spotify_id: str = '',
    settings: Optional[dict[str, Any]] = None,
) -> UpgradeDeps:
    return UpgradeDeps(
        context=lambda: ctx,
        settings=lambda: settings or {'lyrics_providers': ['lrclib']},
        version=version,
        spotify_id_for=(lambda _path: spotify_id) if spotify_id else None,
    )


def _entry(ctx: LibraryContext, stored: str) -> dict[str, Any]:
    full = ctx.download_dir / stored
    return ctx.metadata_cache.get_entries_batch([(stored, full)])[0]


# ── What counts as behind ──────────────────────────────────────────
def test_a_small_cover_and_missing_lyrics_are_findings(
    tmp_path: Path,
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    entry = _entry(ctx, 'a.mp3')

    found = track_findings(
        entry, ctx.download_dir / 'a.mp3', artwork_min_px=600
    )

    assert found == [CATEGORY_ARTWORK, CATEGORY_LYRICS]


def test_a_large_cover_is_not_a_finding(tmp_path: Path) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=1200)
    entry = _entry(ctx, 'a.mp3')

    found = track_findings(
        entry, ctx.download_dir / 'a.mp3', artwork_min_px=600
    )

    assert CATEGORY_ARTWORK not in found


def test_a_cover_exactly_at_the_target_is_left_alone(tmp_path: Path) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=600)

    found = track_findings(
        _entry(ctx, 'a.mp3'), ctx.download_dir / 'a.mp3', artwork_min_px=600
    )

    assert CATEGORY_ARTWORK not in found


def test_missing_tag_fields_are_a_metadata_finding(tmp_path: Path) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=1200, album='', year='')

    found = track_findings(
        _entry(ctx, 'a.mp3'), ctx.download_dir / 'a.mp3', artwork_min_px=600
    )

    assert CATEGORY_METADATA in found


def test_an_lrc_sidecar_counts_as_having_lyrics(tmp_path: Path) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=1200)
    (ctx.download_dir / 'a.lrc').write_text('[00:01.00] line', 'utf-8')

    found = track_findings(
        _entry(ctx, 'a.mp3'), ctx.download_dir / 'a.mp3', artwork_min_px=600
    )

    assert found == []


# ── Describing the track ───────────────────────────────────────────
def test_song_without_a_spotify_id_is_only_the_files_own_tags(
    tmp_path: Path,
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=300)

    song = song_for_track(_entry(ctx, 'a.mp3'))

    assert song['name'] == 'Track'
    assert song['artists'] == ['Artist']
    assert song['album_name'] == 'Album'
    assert 'song_id' not in song


def test_refreshed_metadata_never_blanks_what_the_file_has(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    monkeypatch.setattr(
        library_upgrade.spotify,
        'track_from_id',
        lambda _id, **_kw: {
            'album_name': '',
            'year': '1999',
            'track_number': 7,
        },
    )

    song = song_for_track(
        _entry(ctx, 'a.mp3'),
        spotify_id='1' * 22,
        refresh_metadata=True,
    )

    assert song['album_name'] == 'Album'  # kept, the remote had none
    assert song['year'] == '1999'
    assert song['track_number'] == 7


def test_a_failing_spotify_lookup_falls_back_to_the_tags(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=300)

    def _boom(_id: str, **_kw: Any) -> dict[str, Any]:
        raise RuntimeError('no network')

    monkeypatch.setattr(library_upgrade.spotify, 'track_from_id', _boom)

    song = song_for_track(
        _entry(ctx, 'a.mp3'), spotify_id='1' * 22, refresh_metadata=True
    )

    assert song['album_name'] == 'Album'


# ── Upgrading one track ────────────────────────────────────────────
def _stub_cover(monkeypatch: Any, width: Optional[int]) -> None:
    def _best(
        _song: dict[str, Any],
        *,
        current: Any = None,
        preference: str = '',
        px: Optional[int] = None,
    ) -> Any:
        if width is None:
            return None
        return cover_sources.CoverCandidate(
            source='itunes', data=_png(width), width=width
        )

    monkeypatch.setattr(cover_sources, 'best_cover', _best)


def test_artwork_upgrade_replaces_the_cover_and_keeps_the_timestamp(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    before = track.stat().st_mtime_ns
    _stub_cover(monkeypatch, 1200)

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == JOB_DONE
    assert outcome.changed == [CATEGORY_ARTWORK]
    assert outcome.artwork_px == 1200
    assert '1200px' in outcome.detail
    # The new cover is in the file, the working copy is gone, and the
    # Library's "recently added" order is undisturbed.
    assert ID3(str(track)).getall('APIC')[0].data == _png(1200)
    assert not staging_path(track).exists()
    assert track.stat().st_mtime_ns == before


def test_an_upgraded_songs_music_video_files_follow_it(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    _stub_cover(monkeypatch, 1200)
    written: list[str] = []
    deps = _deps(ctx)
    deps.media_files = lambda stored, ask=False: (
        written.append((stored, ask)) or 'tagged'
    )

    upgrade_track(
        'a.mp3',
        deps=deps,
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    # A tag edit doesn't ask YouTube what the video is: saving it did.
    assert written == [('a.mp3', False)]


def test_a_song_left_as_it_was_leaves_its_video_files(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=1200)
    _stub_cover(monkeypatch, 1200)
    written: list[str] = []
    deps = _deps(ctx)
    deps.media_files = lambda stored, ask=False: (
        written.append((stored, ask)) or 'tagged'
    )

    outcome = upgrade_track(
        'a.mp3',
        deps=deps,
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == JOB_SKIPPED
    assert written == []


def test_artwork_upgrade_is_skipped_when_no_source_has_anything_bigger(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    _stub_cover(monkeypatch, None)

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == JOB_SKIPPED
    assert ID3(str(track)).getall('APIC')[0].data == _png(300)


def test_a_track_already_at_the_target_is_not_looked_up_at_all(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=1200)

    def _never(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError('should not ask a cover source')

    monkeypatch.setattr(cover_sources, 'best_cover', _never)

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == JOB_SKIPPED


def test_lyrics_upgrade_embeds_and_writes_a_sidecar(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=1200)
    monkeypatch.setattr(
        library_upgrade.lyrics_mod,
        'fetch',
        lambda *_a, **_k: Lyrics(plain='one line', synced='[00:01.00] one'),
    )

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_LYRICS,)),
    )

    assert outcome.status == JOB_DONE
    assert outcome.changed == [CATEGORY_LYRICS]
    assert (ctx.download_dir / 'a.lrc').exists()
    assert ID3(str(track)).getall('USLT')
    assert not staging_path(track).exists()
    assert not staging_path(track).with_suffix('.lrc').exists()


def test_a_track_that_has_lyrics_is_not_asked_about_again(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=1200)
    (ctx.download_dir / 'a.lrc').write_text('[00:01.00] line', 'utf-8')

    def _never(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError('should not ask a lyrics provider')

    monkeypatch.setattr(library_upgrade.lyrics_mod, 'fetch', _never)

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_LYRICS,)),
    )

    assert outcome.status == JOB_SKIPPED


def test_metadata_upgrade_fills_the_gaps_from_spotify(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(
        ctx.download_dir / 'a.mp3', cover_px=1200, album='', year=''
    )
    monkeypatch.setattr(
        library_upgrade.spotify,
        'track_from_id',
        lambda _id, **_kw: {
            'album_name': 'Real Album',
            'year': '2011',
            'release_date': '2011-05-06',
            'track_number': 4,
            'album_track_total': 12,
        },
    )

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx, spotify_id='1' * 22),
        options=UpgradeOptions(categories=(CATEGORY_METADATA,)),
    )

    assert outcome.status == JOB_DONE
    tags = ID3(str(track))
    assert str(tags['TALB']) == 'Real Album'
    assert str(tags['TRCK']) == '4/12'
    # Writing tags must not cost the track its artwork.
    assert tags.getall('APIC')[0].data == _png(1200)


def test_metadata_upgrade_needs_a_known_spotify_track(
    tmp_path: Path,
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=1200, album='')

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_METADATA,)),
    )

    assert outcome.status == JOB_SKIPPED


def test_a_failed_write_leaves_the_original_untouched(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    original = track.read_bytes()
    _stub_cover(monkeypatch, 1200)

    def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError('tagging blew up')

    monkeypatch.setattr(library_upgrade, 'embed_metadata', _boom)

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == 'failed'
    assert track.read_bytes() == original
    assert not staging_path(track).exists()


def test_a_copy_that_does_not_verify_is_thrown_away(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    original = track.read_bytes()
    _stub_cover(monkeypatch, 1200)

    def _truncate(path: Path, *_args: Any, **_kwargs: Any) -> None:
        path.write_bytes(b'')

    monkeypatch.setattr(library_upgrade, 'embed_metadata', _truncate)

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == 'failed'
    assert 'kept the original' in outcome.detail
    assert track.read_bytes() == original
    assert not staging_path(track).exists()


def test_a_missing_file_is_skipped(tmp_path: Path) -> None:
    ctx = _context(tmp_path)
    ctx.download_dir.mkdir(parents=True, exist_ok=True)

    outcome = upgrade_track(
        'gone.mp3', deps=_deps(ctx), options=UpgradeOptions()
    )

    assert outcome.status == JOB_SKIPPED
    assert 'no longer' in outcome.detail


@pytest.mark.parametrize('readonly_target', ['file', 'parent'])
def test_readonly_mount_is_skipped_before_remote_work(
    tmp_path: Path, monkeypatch: Any, readonly_target: str
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    original = track.read_bytes()
    before = track.stat().st_mtime_ns
    target = track if readonly_target == 'file' else track.parent
    monkeypatch.setattr(
        library_upgrade.os,
        'statvfs',
        lambda path: SimpleNamespace(f_flag=int(path == target)),
        raising=False,
    )
    # Permission checks alone can report writable for a privileged process.
    monkeypatch.setattr(library_upgrade.os, 'access', lambda *_a: True)

    def _never(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError('read-only files must not reach remote work')

    monkeypatch.setattr(library_upgrade, 'song_for_track', _never)
    monkeypatch.setattr(library_upgrade.cover_sources, 'best_cover', _never)
    monkeypatch.setattr(library_upgrade.lyrics_mod, 'fetch', _never)
    monkeypatch.setattr(library_upgrade, '_stage', _never)

    outcome = upgrade_track('a.mp3', deps=_deps(ctx), options=UpgradeOptions())

    assert outcome.status == JOB_SKIPPED
    assert 'Read-only filesystem' in outcome.detail
    assert not outcome.checked
    assert outcome.changed == []
    assert track.read_bytes() == original
    assert track.stat().st_mtime_ns == before
    assert not staging_path(track).exists()


@pytest.mark.parametrize(
    ('error_number', 'status'),
    [
        (errno.EROFS, JOB_SKIPPED),
        (errno.EACCES, 'failed'),
        (errno.EIO, 'failed'),
        (errno.ENOSPC, 'failed'),
    ],
)
def test_only_readonly_staging_errors_are_skipped(
    tmp_path: Path, monkeypatch: Any, error_number: int, status: str
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    original = track.read_bytes()
    _stub_cover(monkeypatch, 1200)
    monkeypatch.setattr(
        library_upgrade, '_read_only_filesystem', lambda _p: False
    )

    def _fail(*_args: Any, **_kwargs: Any) -> None:
        raise OSError(error_number, 'simulated staging failure')

    monkeypatch.setattr(library_upgrade.shutil, 'copy2', _fail)
    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == status
    if error_number == errno.EROFS:
        assert not outcome.checked
    else:
        assert 'Could not stage a copy' in outcome.detail
    assert track.read_bytes() == original
    assert not staging_path(track).exists()


def test_upgrade_still_works_when_statvfs_is_unavailable(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    _stub_cover(monkeypatch, 1200)
    monkeypatch.delattr(library_upgrade.os, 'statvfs', raising=False)

    outcome = upgrade_track(
        'a.mp3',
        deps=_deps(ctx),
        options=UpgradeOptions(categories=(CATEGORY_ARTWORK,)),
    )

    assert outcome.status == JOB_DONE
    assert outcome.checked
    assert ID3(str(track)).getall('APIC')[0].data == _png(1200)


# ── The queue ──────────────────────────────────────────────────────
def test_jobs_are_claimed_once_and_counted(tmp_path: Path) -> None:
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    run_id = db.create_run(['artwork'], {})
    db.add_jobs(
        run_id,
        [
            {'file': 'a.mp3', 'categories': ['artwork'], 'size': 10},
            {'file': 'b.mp3', 'categories': ['lyrics'], 'size': 20},
        ],
    )

    first = db.take_next(run_id)
    assert first is not None
    assert first['file'] == 'a.mp3'
    assert db.counts(run_id)['running'] == 1

    db.finish_job(run_id, 'a.mp3', JOB_DONE, detail='artwork 1200px')
    second = db.take_next(run_id)
    assert second is not None
    assert second['file'] == 'b.mp3'
    assert db.take_next(run_id) is None

    db.finish_job(run_id, 'b.mp3', JOB_SKIPPED)
    counts = db.counts(run_id)
    assert counts['completed'] == 1
    assert counts['skipped'] == 1
    assert counts['finished'] == 2
    assert counts['processed_bytes'] == 30


def test_adding_the_same_track_twice_does_not_duplicate_it(
    tmp_path: Path,
) -> None:
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    run_id = db.create_run(['artwork'], {})
    job = {'file': 'a.mp3', 'categories': ['artwork'], 'size': 1}
    db.add_jobs(run_id, [job])
    db.add_jobs(run_id, [job])

    assert db.counts(run_id)['total'] == 1


def test_a_job_interrupted_by_a_restart_goes_back_in_the_queue(
    tmp_path: Path,
) -> None:
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    run_id = db.create_run(['artwork'], {})
    db.add_jobs(run_id, [{'file': 'a.mp3', 'categories': ['artwork']}])
    db.take_next(run_id)

    assert db.requeue_running(run_id) == 1
    assert db.counts(run_id)['queued'] == 1
    assert db.jobs(run_id, status=JOB_QUEUED)[0]['file'] == 'a.mp3'


def test_a_check_is_only_fresh_for_the_version_that_made_it(
    tmp_path: Path,
) -> None:
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    db.record_check(
        'a.mp3', [CATEGORY_ARTWORK], app_version='3.0.0', artwork_px=1200
    )
    check = db.checks_for(['a.mp3'])['a.mp3'][CATEGORY_ARTWORK]

    assert check['artwork_px'] == 1200
    assert check_is_fresh(check, app_version='3.0.0', max_age_days=30)
    # A newer Downtify may do better, so its checks start over.
    assert not check_is_fresh(check, app_version='3.1.0', max_age_days=30)
    assert not check_is_fresh(check, app_version='3.0.0', max_age_days=0)
    assert not check_is_fresh(None, app_version='3.0.0', max_age_days=30)


def test_checks_are_kept_per_category(tmp_path: Path) -> None:
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    db.record_check('a.mp3', [CATEGORY_ARTWORK], app_version='3.0.0')

    checks = db.checks_for(['a.mp3'])['a.mp3']

    # Looking at a track's artwork says nothing about its lyrics.
    assert set(checks) == {CATEGORY_ARTWORK}
    assert check_is_fresh(
        checks.get(CATEGORY_ARTWORK), app_version='3.0.0', max_age_days=30
    )
    assert not check_is_fresh(
        checks.get(CATEGORY_LYRICS), app_version='3.0.0', max_age_days=30
    )


def test_a_check_expires(tmp_path: Path) -> None:
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    db.record_check('a.mp3', [CATEGORY_LYRICS], app_version='3.0.0')
    check = dict(db.checks_for(['a.mp3'])['a.mp3'][CATEGORY_LYRICS])
    check['checked_at'] = '2020-01-01T00:00:00+00:00'

    assert not check_is_fresh(check, app_version='3.0.0', max_age_days=30)


def test_a_recorded_artwork_size_is_never_lowered(tmp_path: Path) -> None:
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    db.record_check(
        'a.mp3', [CATEGORY_ARTWORK], app_version='3.0.0', artwork_px=1200
    )
    db.record_check(
        'a.mp3', [CATEGORY_ARTWORK], app_version='3.0.0', artwork_px=0
    )

    checks = db.checks_for(['a.mp3'])['a.mp3']
    assert checks[CATEGORY_ARTWORK]['artwork_px'] == 1200


# ── The runner ─────────────────────────────────────────────────────
def _runner(tmp_path: Path, ctx: LibraryContext) -> LibraryUpgradeRunner:
    return LibraryUpgradeRunner(
        LibraryUpgradeDB(tmp_path / 'lib.db'), _deps(ctx)
    )


def _wait(runner: LibraryUpgradeRunner) -> None:
    worker = runner._worker
    if worker is not None:
        worker.join(timeout=30)


def test_a_scan_queues_only_the_tracks_that_are_behind(
    tmp_path: Path,
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    _write_track(ctx.download_dir / 'fine.mp3', cover_px=1200)
    (ctx.download_dir / 'fine.lrc').write_text('[00:01.00] x', 'utf-8')
    runner = _runner(tmp_path, ctx)

    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    status = runner.status()
    assert status['state'] == STATE_READY
    assert status['counts']['total'] == 1
    summary = runner.scan_summary()
    assert summary['categories'][CATEGORY_ARTWORK] == 1
    assert summary['library_tracks'] == 2
    assert summary['library_bytes'] > 0


def test_scan_continues_after_unreadable_embedded_lyrics(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    broken = ctx.download_dir / 'broken.flac'
    healthy = ctx.download_dir / 'healthy.flac'
    broken.parent.mkdir(parents=True)
    broken.write_bytes(b'not audio')
    healthy.write_bytes(b'not audio')
    entries = [
        {'file': 'broken.flac', 'size': 10, 'cover_px': 0},
        {'file': 'healthy.flac', 'size': 20, 'cover_px': 0},
    ]
    monkeypatch.setattr(
        library_upgrade,
        'list_library_entries',
        lambda *_args, **_kwargs: entries,
    )
    monkeypatch.setattr(
        library_upgrade,
        'resolve_track',
        lambda stored, _ctx: ctx.download_dir / stored,
    )
    tags = VCFLACDict()

    def unreadable(_key: str) -> Any:
        raise ValueError('invalid Vorbis comment key')

    monkeypatch.setattr(tags, 'get', unreadable)
    monkeypatch.setattr(
        library_upgrade.lyrics_mod, '_file_tags', lambda _path: tags
    )
    runner = _runner(tmp_path, ctx)

    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    status = runner.status()
    assert status['state'] == STATE_READY
    assert status['scan'] == {'scanned': 2, 'total': 2}
    summary = runner.scan_summary()
    assert summary['library_tracks'] == 2
    assert summary['categories'][CATEGORY_LYRICS] == 2


def test_every_progress_message_carries_what_the_scan_found(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    _stub_cover(monkeypatch, 1200)
    sent: list[dict[str, Any]] = []
    deps = _deps(ctx)
    deps.publish = sent.append
    runner = LibraryUpgradeRunner(LibraryUpgradeDB(tmp_path / 'lib.db'), deps)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    runner.start((CATEGORY_ARTWORK,))
    _wait(runner)

    # A client that only ever sees these messages has to be able to
    # render the scan result, not just the counters.
    assert sent
    last = sent[-1]
    assert last['summary']['categories'][CATEGORY_ARTWORK] == 1
    assert last['summary']['library_tracks'] == 1
    assert all('summary' in message for message in sent)


def test_a_run_processes_only_the_chosen_categories(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    _stub_cover(monkeypatch, 1200)

    def _never(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError('lyrics were not selected')

    monkeypatch.setattr(library_upgrade.lyrics_mod, 'fetch', _never)
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    runner.start((CATEGORY_ARTWORK,))
    _wait(runner)

    status = runner.status()
    assert status['state'] == STATE_DONE
    assert status['counts']['completed'] == 1
    assert ID3(str(ctx.download_dir / 'small.mp3')).getall('APIC')[
        0
    ].data == _png(1200)


def test_a_finished_track_is_remembered_so_the_next_scan_skips_it(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    _stub_cover(monkeypatch, None)
    monkeypatch.setattr(
        library_upgrade.lyrics_mod, 'fetch', lambda *_a, **_k: None
    )
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)
    runner.start(library_upgrade.CATEGORIES)
    _wait(runner)

    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    assert runner.status()['counts']['total'] == 0


@pytest.mark.parametrize('remount_during_staging', [False, True])
def test_readonly_skips_do_not_mark_categories_checked(
    tmp_path: Path, monkeypatch: Any, remount_during_staging: bool
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions())
    _wait(runner)
    original_checks = runner.db.checks_for(['small.mp3'])
    monkeypatch.setattr(
        library_upgrade,
        '_read_only_filesystem',
        lambda _p: not remount_during_staging,
    )
    if remount_during_staging:
        _stub_cover(monkeypatch, 1200)
        monkeypatch.setattr(
            library_upgrade.lyrics_mod, 'fetch', lambda *_a, **_k: None
        )

        def _remounted(*_args: Any, **_kwargs: Any) -> None:
            raise OSError(errno.EROFS, 'remounted read-only')

        monkeypatch.setattr(library_upgrade.shutil, 'copy2', _remounted)

    runner.start(library_upgrade.CATEGORIES)
    _wait(runner)

    assert runner.status()['counts']['skipped'] == 1
    assert runner.status()['counts']['failed'] == 0
    assert runner.db.checks_for(['small.mp3']) == original_checks
    # If the mount becomes writable later, the work is still due.
    monkeypatch.setattr(
        library_upgrade, '_read_only_filesystem', lambda _p: False
    )
    runner.start_scan(UpgradeOptions())
    _wait(runner)
    assert runner.status()['counts']['total'] == 1


def test_filesystem_probe_errors_remain_failures(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    track = _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    original = track.read_bytes()
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions())
    _wait(runner)
    original_checks = runner.db.checks_for(['small.mp3'])

    def _io_error(_path: Path) -> Any:
        raise OSError(errno.EIO, 'filesystem probe failed')

    monkeypatch.setattr(
        library_upgrade.os, 'statvfs', _io_error, raising=False
    )
    runner.start(library_upgrade.CATEGORIES)
    _wait(runner)

    assert runner.status()['counts']['failed'] == 1
    assert (
        'filesystem probe failed'
        in runner.db.jobs(runner.status()['run']['id'], status='failed')[0][
            'detail'
        ]
    )
    assert runner.db.checks_for(['small.mp3']) == original_checks
    assert track.read_bytes() == original


def test_repairing_one_category_leaves_the_others_due(
    tmp_path: Path, monkeypatch: Any
) -> None:
    # Fixing a track's artwork must not make the next scan believe its
    # missing lyrics were ever looked for.
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    _stub_cover(monkeypatch, 1200)
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    runner.start((CATEGORY_ARTWORK,))
    _wait(runner)
    assert runner.status()['counts']['completed'] == 1

    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    summary = runner.scan_summary()
    assert summary['categories'][CATEGORY_LYRICS] == 1
    # The artwork is both done and remembered, so it isn't queued again.
    assert summary['categories'][CATEGORY_ARTWORK] == 0
    assert runner.status()['counts']['total'] == 1


def test_a_scan_reports_the_tracks_it_skipped_from_memory(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    _stub_cover(monkeypatch, None)
    monkeypatch.setattr(
        library_upgrade.lyrics_mod, 'fetch', lambda *_a, **_k: None
    )
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)
    runner.start(library_upgrade.CATEGORIES)
    _wait(runner)

    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    summary = runner.scan_summary()
    assert summary['tracks'] == 0
    # Reported rather than silently missing, so "nothing to upgrade"
    # is distinguishable from "everything was checked recently".
    assert summary['recently_checked'] == 1


def test_a_rescan_looks_again_once_the_memory_is_disabled(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'small.mp3', cover_px=300)
    _stub_cover(monkeypatch, None)
    monkeypatch.setattr(
        library_upgrade.lyrics_mod, 'fetch', lambda *_a, **_k: None
    )
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)
    runner.start(library_upgrade.CATEGORIES)
    _wait(runner)

    runner.start_scan(UpgradeOptions(artwork_min_px=600, recheck_days=0))
    _wait(runner)

    assert runner.status()['counts']['total'] == 1


def test_a_paused_run_keeps_its_queue_and_resumes(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    for name in ('a.mp3', 'b.mp3', 'c.mp3'):
        _write_track(ctx.download_dir / name, cover_px=300)
    _stub_cover(monkeypatch, 1200)
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    seen: list[str] = []
    real = library_upgrade.upgrade_track

    def _one_then_pause(stored: str, **kwargs: Any) -> Any:
        seen.append(stored)
        runner.pause()
        return real(stored, **kwargs)

    monkeypatch.setattr(library_upgrade, 'upgrade_track', _one_then_pause)
    runner.start((CATEGORY_ARTWORK,))
    _wait(runner)

    paused = runner.status()
    assert paused['state'] == STATE_PAUSED
    assert paused['counts']['queued'] == 2
    assert len(seen) == 1

    monkeypatch.setattr(library_upgrade, 'upgrade_track', real)
    runner.resume()
    _wait(runner)
    assert runner.status()['state'] == STATE_DONE
    assert runner.status()['counts']['completed'] == 3


def test_a_cancelled_run_drops_the_rest_of_the_queue(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    for name in ('a.mp3', 'b.mp3'):
        _write_track(ctx.download_dir / name, cover_px=300)
    _stub_cover(monkeypatch, 1200)
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    real = library_upgrade.upgrade_track

    def _cancel_after_first(stored: str, **kwargs: Any) -> Any:
        runner.cancel()
        return real(stored, **kwargs)

    monkeypatch.setattr(library_upgrade, 'upgrade_track', _cancel_after_first)
    runner.start((CATEGORY_ARTWORK,))
    _wait(runner)

    status = runner.status()
    assert status['state'] == 'cancelled'
    assert status['counts']['queued'] == 1


def test_a_restart_in_the_middle_picks_the_queue_back_up(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    _write_track(ctx.download_dir / 'a.mp3', cover_px=300)
    _stub_cover(monkeypatch, 1200)
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    run_id = db.create_run([CATEGORY_ARTWORK], {'artwork_min_px': 600})
    db.add_jobs(run_id, [{'file': 'a.mp3', 'categories': [CATEGORY_ARTWORK]}])
    db.set_state(run_id, STATE_RUNNING)
    db.take_next(run_id)  # as if the process died here

    runner = LibraryUpgradeRunner(db, _deps(ctx))
    runner.resume_after_restart()
    _wait(runner)

    assert runner.status()['state'] == STATE_DONE
    assert runner.status()['counts']['completed'] == 1


def test_a_scan_cut_short_by_a_restart_is_discarded(tmp_path: Path) -> None:
    ctx = _context(tmp_path)
    ctx.download_dir.mkdir(parents=True, exist_ok=True)
    db = LibraryUpgradeDB(tmp_path / 'lib.db')
    run_id = db.create_run([CATEGORY_ARTWORK], {})
    db.add_jobs(run_id, [{'file': 'a.mp3', 'categories': [CATEGORY_ARTWORK]}])

    runner = LibraryUpgradeRunner(db, _deps(ctx))
    runner.resume_after_restart()

    assert runner.status()['state'] == 'cancelled'
    assert db.counts(run_id)['total'] == 0


def test_starting_without_a_scan_is_refused(tmp_path: Path) -> None:
    ctx = _context(tmp_path)
    runner = _runner(tmp_path, ctx)

    with pytest.raises(RuntimeError):
        runner.start((CATEGORY_ARTWORK,))


def test_categories_from_a_request_are_filtered_and_ordered() -> None:
    assert library_upgrade.normalize_categories(['lyrics', 'artwork']) == (
        CATEGORY_ARTWORK,
        CATEGORY_LYRICS,
    )
    assert library_upgrade.normalize_categories(['nonsense']) == (
        library_upgrade.CATEGORIES
    )
    assert library_upgrade.normalize_categories(None) == (
        library_upgrade.CATEGORIES
    )


def test_options_are_clamped() -> None:
    options = library_upgrade.options_from({
        'artwork_min_px': 99999,
        'artwork_source': 'not-a-source',
        'recheck_days': -5,
    })

    assert options.artwork_min_px == 3000
    assert options.artwork_source == cover_sources.PREFERENCE_HIGHEST
    assert options.recheck_days == 0


def test_a_crashed_scan_says_why_for_the_notifications(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx = _context(tmp_path)
    runner = _runner(tmp_path, ctx)

    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise OSError('library folder unreadable')

    monkeypatch.setattr(library_upgrade, 'list_library_entries', broken)

    runner.start_scan(UpgradeOptions(artwork_min_px=600))
    _wait(runner)

    status = runner.status()
    assert status['state'] == 'cancelled'
    assert status['scan_error'] == 'library folder unreadable'
