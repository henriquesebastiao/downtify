"""Library upgrade: ReplayGain tags for files already in the library
(opt-in, a run of its own). The measurement is faked."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from downtify.tagging import loudness, replaygain
from downtify.tagging.replaygain import TrackGain
from downtify.upgrade import runner as library_upgrade
from downtify.upgrade.runner import (
    CATEGORY_ARTWORK,
    CATEGORY_ISRC,
    CATEGORY_REPLAYGAIN,
    UpgradeOptions,
    normalize_categories,
)
from tests.test_library_upgrade import (
    _context,
    _runner,
    _wait,
    _write_track,
)

PROFILE = {
    'state': 'ready',
    'gain_db': 1.0,
    'integrated_lufs': -11.52,
    'true_peak_dbtp': -0.2,
    'algorithm_version': loudness.ALGORITHM_VERSION,
}
OLD_MTIME_NS = 1_600_000_000_000_000_000


def _library(tmp_path: Path):
    ctx = _context(tmp_path)
    old = _write_track(ctx.download_dir / 'old.mp3', cover_px=300)
    os.utime(old, ns=(OLD_MTIME_NS, OLD_MTIME_NS))
    tagged = _write_track(ctx.download_dir / 'tagged.mp3', cover_px=300)
    replaygain.write(tagged, TrackGain(-8.0, -0.1))
    return ctx, old, tagged


def _measured(monkeypatch: Any, profile: Any) -> list[Path]:
    asked: list[Path] = []

    def measure(path, **_kw):
        asked.append(Path(path))
        if isinstance(profile, Exception):
            raise profile
        return dict(profile)

    monkeypatch.setattr(
        library_upgrade.loudness_mod, 'measure_loudness', measure
    )
    return asked


def _scan(runner) -> None:
    runner.start_scan(UpgradeOptions(categories=(CATEGORY_REPLAYGAIN,)))
    _wait(runner)


def _run(runner) -> dict[str, Any]:
    _scan(runner)
    runner.start((CATEGORY_REPLAYGAIN,))
    _wait(runner)
    return runner.db.jobs(runner.db.latest_run()['id'])[0]


def test_replaygain_is_a_run_of_its_own() -> None:
    assert normalize_categories(['replaygain', 'artwork']) == (
        CATEGORY_REPLAYGAIN,
    )
    # ISRCs keep their place first.
    assert normalize_categories(['isrc', 'replaygain']) == (CATEGORY_ISRC,)
    # The default never includes it.
    assert CATEGORY_REPLAYGAIN not in normalize_categories(None)
    assert CATEGORY_REPLAYGAIN not in normalize_categories(['nonsense'])


def test_a_normal_scan_never_looks_for_replaygain(tmp_path: Path) -> None:
    ctx, _old, _tagged = _library(tmp_path)
    runner = _runner(tmp_path, ctx)
    runner.start_scan(UpgradeOptions(categories=library_upgrade.CATEGORIES))
    _wait(runner)
    summary = runner.scan_summary()
    assert CATEGORY_REPLAYGAIN not in summary['categories']
    assert summary['categories'][CATEGORY_ARTWORK] == 2


def test_a_replaygain_scan_queues_only_files_without_a_track_gain(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, _old, _tagged = _library(tmp_path)
    asked = _measured(monkeypatch, PROFILE)
    runner = _runner(tmp_path, ctx)
    _scan(runner)
    summary = runner.scan_summary()
    # Nothing else is looked for, though both covers are small.
    assert summary['categories'] == {
        'artwork': 0,
        'lyrics': 0,
        'metadata': 0,
        'replaygain': 1,
    }
    jobs = runner.db.jobs(runner.db.latest_run()['id'])
    assert [j['file'] for j in jobs] == ['old.mp3']
    # The scan only reads tags: measuring waits for the run.
    assert asked == []


def test_the_track_gain_is_written_through_a_verified_copy(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, tagged = _library(tmp_path)
    tagged_before = tagged.read_bytes()
    asked = _measured(monkeypatch, PROFILE)
    rekeyed: list[tuple[str, str, str]] = []
    runner = _runner(tmp_path, ctx)
    runner.deps.rekey_owners = lambda a, b, s: rekeyed.append((a, b, s))

    job = _run(runner)

    assert job['status'] == 'done'
    assert job['detail'] == '-11.5 LUFS; ReplayGain -6.48 dB'
    assert job['changed'] == [CATEGORY_REPLAYGAIN]
    assert asked == [old]
    assert replaygain.read(old) == {
        'REPLAYGAIN_TRACK_GAIN': '-6.48 dB',
        'REPLAYGAIN_TRACK_PEAK': '0.977237',
    }
    # Only the gain changed: the other tags and the cover are kept, and so
    # is the date "recently added" sorts by.
    tags = library_upgrade.MutagenFile(str(old)).tags
    assert tags['TIT2'].text == ['Track']
    assert 'APIC:Cover' in tags
    assert old.stat().st_mtime_ns == OLD_MTIME_NS
    assert not library_upgrade.staging_path(old).exists()
    # The file grew, so whatever pointed at it follows the new key.
    assert len(rekeyed) == 1
    assert rekeyed[0][2] == 'old.mp3'
    assert tagged.read_bytes() == tagged_before
    # Done: the next scan finds nothing left.
    _scan(runner)
    assert runner.status()['counts']['total'] == 0


def test_a_valid_player_measurement_is_reused(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    asked = _measured(monkeypatch, PROFILE)
    stored: list[tuple[str, Path]] = []
    runner = _runner(tmp_path, ctx)

    def info(file: str, full: Path):
        stored.append((file, full))
        return {**PROFILE, 'integrated_lufs': -9.0}

    runner.deps.loudness_info = info
    job = _run(runner)

    assert job['status'] == 'done'
    assert stored == [('old.mp3', old)]
    assert asked == []
    assert replaygain.read(old)['REPLAYGAIN_TRACK_GAIN'] == '-9.00 dB'


def test_without_a_valid_player_measurement_the_file_is_measured(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    asked = _measured(monkeypatch, PROFILE)
    runner = _runner(tmp_path, ctx)
    # None: never measured, or measured before the file last changed.
    runner.deps.loudness_info = lambda file, full: None
    job = _run(runner)
    assert job['status'] == 'done'
    assert asked == [old]


def test_the_players_own_store_measures_the_same_bytes(
    tmp_path: Path,
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    analyzer = loudness.LoudnessAnalyzer(tmp_path / 'lib.db', lambda: ctx)
    try:
        with analyzer.db.connect() as conn:
            conn.execute(
                'INSERT INTO loudness_measurements VALUES (?, ?, ?)',
                (
                    'old.mp3',
                    loudness.file_signature(old),
                    '{"state": "ready", "gain_db": 1.0, '
                    '"integrated_lufs": -14.0, "true_peak_dbtp": -1.0, '
                    '"algorithm_version": 1}',
                ),
            )
        gain = library_upgrade._measured_gain(
            'old.mp3',
            old,
            library_upgrade.UpgradeDeps(
                context=lambda: ctx,
                settings=dict,
                loudness_info=analyzer.info,
            ),
        )
        assert gain == TrackGain(-14.0, -1.0)
    finally:
        analyzer.close()


def test_a_silent_file_is_left_and_not_measured_again_soon(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    before = old.read_bytes()
    asked = _measured(
        monkeypatch,
        {
            'state': 'silent',
            'gain_db': 0.0,
            'algorithm_version': loudness.ALGORITHM_VERSION,
        },
    )
    runner = _runner(tmp_path, ctx)
    job = _run(runner)
    assert job['status'] == 'skipped'
    assert job['detail'] == 'Silent; no ReplayGain tags written'
    assert old.read_bytes() == before
    assert len(asked) == 1
    # Checked: the next scan doesn't measure it again (until the "don't
    # check again for" days have passed).
    _scan(runner)
    assert runner.status()['counts']['total'] == 0


def test_a_file_that_cant_be_measured_fails_and_is_kept(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    before = old.read_bytes()
    _measured(monkeypatch, ValueError('Audio could not be analyzed'))
    runner = _runner(tmp_path, ctx)
    job = _run(runner)
    assert job['status'] == 'failed'
    assert job['detail'] == (
        'Could not measure the loudness: Audio could not be analyzed'
    )
    assert old.read_bytes() == before
    # A failure is not a check: the next scan tries again.
    _scan(runner)
    assert runner.status()['counts']['total'] == 1


def test_a_file_that_got_a_track_gain_meanwhile_is_left_alone(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    asked = _measured(monkeypatch, PROFILE)
    runner = _runner(tmp_path, ctx)
    _scan(runner)
    replaygain.write(old, TrackGain(-7.0, -0.5))  # between scan and run
    runner.start((CATEGORY_REPLAYGAIN,))
    _wait(runner)
    job = runner.db.jobs(runner.db.latest_run()['id'])[0]
    assert (job['status'], job['detail']) == (
        'skipped',
        'Already has ReplayGain tags',
    )
    assert asked == []
    assert replaygain.read(old)['REPLAYGAIN_TRACK_GAIN'] == '-11.00 dB'


def test_a_write_that_does_not_verify_keeps_the_original(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    before = old.read_bytes()
    _measured(monkeypatch, PROFILE)
    monkeypatch.setattr(library_upgrade, '_commit', lambda stage: False)
    runner = _runner(tmp_path, ctx)
    job = _run(runner)
    assert job['status'] == 'failed'
    assert 'kept the original' in job['detail']
    assert old.read_bytes() == before


def test_formats_without_replaygain_tags_are_not_queued(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ctx, old, _tagged = _library(tmp_path)
    old.rename(old.with_suffix('.wav'))
    _measured(monkeypatch, PROFILE)
    runner = _runner(tmp_path, ctx)
    _scan(runner)
    assert runner.status()['counts']['total'] == 0
