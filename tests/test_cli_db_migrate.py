from __future__ import annotations

import argparse
import os
import sys
import uuid

import psycopg
import pytest
from loguru import logger

from downtify import cli
from downtify.auth.activity import ActivityLog
from downtify.core.db import runtime
from downtify.web import app as web_app

_TEST_URL_ENV = 'TEST_DATABASE_URL'
_DB_ENV = (
    'DATABASE_URL',
    'POSTGRES_HOST',
    'POSTGRES_PORT',
    'POSTGRES_USER',
    'POSTGRES_PASSWORD',
    'POSTGRES_DB',
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in _DB_ENV:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(f'{name}_FILE', raising=False)
    monkeypatch.delenv('DB_SEARCH_PATH', raising=False)
    yield
    runtime.shutdown()


@pytest.fixture
def captured_logs():
    records: list[str] = []
    sink_id = logger.add(
        lambda message: records.append(str(message)), level='DEBUG'
    )
    yield records
    logger.remove(sink_id)


def _namespace(**overrides) -> argparse.Namespace:
    values = {'from_sqlite': '', 'to': '', 'force': False}
    values.update(overrides)
    return argparse.Namespace(**values)


def test_db_migrate_without_url_exits_1_and_hides_nothing(
    monkeypatch, tmp_path, captured_logs
):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    status = cli._db_migrate(_namespace(from_sqlite=str(tmp_path), to=''))
    assert status == 1
    text = '\n'.join(captured_logs)
    assert 'DATABASE_URL' in text
    assert 'secret' not in text


def test_db_migrate_parser_reads_flags(monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys,
        'argv',
        [
            'main.py',
            'db-migrate',
            '--from-sqlite',
            str(tmp_path),
            '--to',
            'postgresql://u:secret@localhost:1/db',
            '--force',
        ],
    )
    args = cli._parse_args()
    assert args.mode == 'db-migrate'
    assert args.from_sqlite == str(tmp_path)
    assert args.to == 'postgresql://u:secret@localhost:1/db'
    assert args.force is True


def _pg_schema(monkeypatch):
    url = os.environ.get(_TEST_URL_ENV)
    if not url:
        pytest.skip(f'{_TEST_URL_ENV} not set')
    schema = f'mig_{uuid.uuid4().hex[:8]}'
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(f'create schema {schema}')
    monkeypatch.setenv('DB_SEARCH_PATH', schema)
    return url, schema


def _drop_schema(url, schema):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(f'drop schema if exists {schema} cascade')


def _count_activity(url, schema) -> int:
    with psycopg.connect(url) as conn:
        conn.execute(f'set search_path to {schema}')
        row = conn.execute('select count(*) from activity').fetchone()
        return int(row[0])


def _sqlite_install(tmp_path):
    ActivityLog(tmp_path / 'downtify_activity.db').record(
        'test', summary='one entry'
    )


def test_db_migrate_end_to_end(monkeypatch, tmp_path, capsys):
    url, schema = _pg_schema(monkeypatch)
    try:
        _sqlite_install(tmp_path)
        monkeypatch.setattr(
            sys,
            'argv',
            [
                'main.py',
                'db-migrate',
                '--from-sqlite',
                str(tmp_path),
                '--to',
                url,
            ],
        )
        args = cli._parse_args()
        assert cli._db_migrate(args) == 0
        assert (tmp_path / 'MIGRATED_TO_POSTGRES').exists()
        assert _count_activity(url, schema) == 1
        assert 'activity' in capsys.readouterr().out

        assert cli._db_migrate(args) == 1
        assert _count_activity(url, schema) == 1

        forced = _namespace(from_sqlite=str(tmp_path), to=url, force=True)
        assert cli._db_migrate(forced) == 0
        assert _count_activity(url, schema) == 1
    finally:
        runtime.shutdown()
        _drop_schema(url, schema)


def test_startup_warning_when_marker_and_sqlite_mode(
    monkeypatch, tmp_path, captured_logs
):
    monkeypatch.setenv('DATABASE_DIR', str(tmp_path))
    (tmp_path / 'MIGRATED_TO_POSTGRES').write_text('x')
    web_app._warn_if_migrated_to_sqlite()
    text = '\n'.join(captured_logs)
    assert 'migrated to PostgreSQL' in text
    assert 'DATABASE_URL' in text


def test_no_startup_warning_without_marker(
    monkeypatch, tmp_path, captured_logs
):
    monkeypatch.setenv('DATABASE_DIR', str(tmp_path))
    web_app._warn_if_migrated_to_sqlite()
    assert not captured_logs


# ── PostgreSQL from secrets / POSTGRES_* parts (#693) ──────────────────


class _FakeDb:
    closed = False

    def close(self):
        self.closed = True


def _capture_target(monkeypatch) -> list:
    """Stop db-migrate right before it touches PostgreSQL; return the
    configs it would have connected with."""

    seen: list = []

    def for_group(cfg, group):
        seen.append(cfg)
        return _FakeDb()

    def migrate(*_args, **_kwargs):
        raise cli.MigrationError('stopped by the test')

    monkeypatch.setattr(cli.Database, 'for_group', staticmethod(for_group))
    monkeypatch.setattr(cli, 'migrate', migrate)
    return seen


def test_db_migrate_parser_leaves_to_unset(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'postgresql://u:secret@h/db')
    monkeypatch.setattr(sys, 'argv', ['main.py', 'db-migrate'])
    assert not cli._parse_args().to


def test_db_migrate_defaults_to_postgres_parts(monkeypatch, tmp_path):
    seen = _capture_target(monkeypatch)
    monkeypatch.setenv('POSTGRES_HOST', 'pg')
    monkeypatch.setenv('POSTGRES_USER', 'downtify')
    (tmp_path / 'pw').write_text('secret\n', encoding='utf-8')
    monkeypatch.setenv('POSTGRES_PASSWORD_FILE', str(tmp_path / 'pw'))
    status = cli._db_migrate(_namespace(from_sqlite=str(tmp_path)))
    assert status == 1  # the fake migrate stops it
    assert [cfg.url for cfg in seen] == [
        'postgresql://downtify:secret@pg:5432/downtify'
    ]


def test_db_migrate_to_flag_wins_over_url_file(monkeypatch, tmp_path):
    seen = _capture_target(monkeypatch)
    (tmp_path / 'url').write_text('postgresql://a@env/db', encoding='utf-8')
    monkeypatch.setenv('DATABASE_URL_FILE', str(tmp_path / 'url'))
    cli._db_migrate(
        _namespace(from_sqlite=str(tmp_path), to='postgresql://b@flag/db')
    )
    assert [cfg.url for cfg in seen] == ['postgresql://b@flag/db']


def test_db_migrate_bad_secret_file_exits_1(
    monkeypatch, tmp_path, captured_logs
):
    monkeypatch.setenv('DATABASE_URL_FILE', str(tmp_path / 'missing'))
    status = cli._db_migrate(_namespace(from_sqlite=str(tmp_path)))
    assert status == 1
    assert 'DATABASE_URL_FILE' in '\n'.join(captured_logs)


def test_no_startup_warning_with_postgres_parts(
    monkeypatch, tmp_path, captured_logs
):
    monkeypatch.setenv('DATABASE_DIR', str(tmp_path))
    monkeypatch.setenv('POSTGRES_HOST', 'pg')
    (tmp_path / 'MIGRATED_TO_POSTGRES').write_text('x')
    web_app._warn_if_migrated_to_sqlite()
    assert not captured_logs
