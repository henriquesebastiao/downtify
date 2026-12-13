"""The rules a YouTube song was judged by, remembered with the outcome."""

from __future__ import annotations

import asyncio
import sqlite3

import pytest

from downtify.upgrade import copy_rules
from downtify.upgrade import youtube_upgrade as yu
from downtify.upgrade.youtube_store import YoutubeUpgradeStore

DEFAULT = {
    'formats': ['mp3', 'm4a', 'ogg', 'opus'],
    'min_kbps': 256,
    'min_match': 8,
    'length_seconds': 10,
    'length_percent': 15,
    'mix_percent': 50,
}


@pytest.fixture
def store(tmp_path):
    found = YoutubeUpgradeStore(tmp_path / 'lib.db')
    found.upsert_found([
        {'file': 'a.mp3', 'content_key': 'k', 'source': 'youtube'}
    ])
    return found


def test_snapshot_of_default_settings():
    assert copy_rules.snapshot({}) == DEFAULT


def test_snapshot_ignores_what_the_job_ignores():
    changed = {
        'min_bitrate': 320,
        'extensions': ['flac'],
        'strict_format_priority': True,
        'format_min_bitrate': {'mp3': 300},
        'download_timeout_seconds': 999,
        'avoid_formats': ['flac'],
    }
    assert copy_rules.snapshot(changed) == DEFAULT


def test_snapshot_changes_with_avoided_format():
    snap = copy_rules.snapshot({'avoid_formats': ['ogg']})
    assert snap['formats'] == ['mp3', 'm4a', 'opus']


def test_snapshot_follows_the_rules_it_reads():
    snap = copy_rules.snapshot({
        'match_min_score': 7,
        'duration_tolerance_seconds': 20,
        'duration_tolerance_percent': 30,
        'mix_duration_tolerance_percent': 80,
    })
    assert (
        snap['min_match'],
        snap['length_seconds'],
        snap['length_percent'],
        snap['mix_percent'],
    ) == (10, 20, 30, 80)


def test_dump_and_load_round_trip():
    text = copy_rules.dump(DEFAULT)
    assert ' ' not in text
    assert text == copy_rules.dump(dict(reversed(list(DEFAULT.items()))))
    assert copy_rules.load(text) == DEFAULT
    assert copy_rules.load('') is None
    assert copy_rules.load('{nope') is None
    assert copy_rules.load('[1]') is None


@pytest.mark.parametrize('reason', copy_rules.NO_COPY_REASONS)
def test_no_copy_outcome_keeps_settings(store, reason):
    yu._record(store, 'a.mp3', yu.Outcome('failed', reason), {})
    assert store.get('a.mp3')['settings'] == copy_rules.dump(DEFAULT)


@pytest.mark.parametrize(
    'outcome',
    [
        yu.Outcome('upgraded', new_file='b.mp3'),
        yu.Outcome('missing', 'missing'),
        yu.Outcome('failed', 'search_failed'),
        yu.Outcome('failed', 'transfer_failed'),
        yu.Outcome('failed', 'no_tags'),
    ],
)
def test_other_outcomes_keep_none(store, outcome):
    yu._record(store, 'a.mp3', yu.Outcome('failed', 'no_match'), {})
    assert store.get('a.mp3')['settings']
    yu._record(store, 'a.mp3', outcome, {})
    assert not store.get('a.mp3')['settings']


def test_old_database_gets_the_column(tmp_path):
    path = tmp_path / 'lib.db'
    with sqlite3.connect(path) as conn:
        conn.execute("""
            CREATE TABLE youtube_upgrade_files (
                file TEXT PRIMARY KEY,
                content_key TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'youtube',
                status TEXT NOT NULL DEFAULT 'waiting',
                reason TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT '',
                real_kbps INTEGER,
                tried_at TEXT,
                new_file TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute(
            'INSERT INTO youtube_upgrade_files (file, status, reason) '
            "VALUES ('old.mp3', 'failed', 'no_match')"
        )
    store = YoutubeUpgradeStore(path)
    assert not store.get('old.mp3')['settings']
    assert [r['file'] for r in store.rows('failed')] == ['old.mp3']
    YoutubeUpgradeStore(path)  # opening again changes nothing


def test_rename_keeps_settings(store):
    yu._record(store, 'a.mp3', yu.Outcome('failed', 'no_match'), {})
    store.rename('a.mp3', 'b.mp3')
    assert store.get('b.mp3')['settings'] == copy_rules.dump(DEFAULT)


def test_try_again_clears_settings(store):
    yu._record(store, 'a.mp3', yu.Outcome('failed', 'no_match'), {})
    store.mark_retry()
    row = store.get('a.mp3')
    assert (row['status'], row['settings']) == ('waiting', '')


def test_a_missing_file_found_again_starts_without_settings(store):
    yu._record(store, 'a.mp3', yu.Outcome('failed', 'no_match'), {})
    store.finish('a.mp3', 'missing', 'missing', settings='{"x":1}')
    store.upsert_found([
        {'file': 'a.mp3', 'content_key': 'k', 'source': 'youtube'}
    ])
    assert not store.get('a.mp3')['settings']


def test_the_runner_stores_the_rules_it_searched_with(store):
    rules = {'avoid_formats': ['ogg'], 'match_min_score': 6}
    seen = []

    async def upgrade(row, **kwargs):
        seen.append(kwargs['settings'])
        return yu.Outcome('failed', 'no_results')

    runner = yu.Runner(
        store=lambda: store,
        settings=lambda: rules,
        upgrade=upgrade,
        resolve=lambda file: None,
    )
    asyncio.run(
        runner._one(store, store.get('a.mp3'), {'a.mp3': {'file': 'a.mp3'}}, 1)
    )

    assert seen == [rules]
    stored = copy_rules.load(store.get('a.mp3')['settings'])
    assert stored == copy_rules.snapshot(rules)
    assert stored['formats'] == ['mp3', 'm4a', 'opus']
