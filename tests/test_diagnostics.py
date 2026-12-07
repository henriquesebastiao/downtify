"""Export diagnostics: the log file, the secret scrubber and the report
(downtify/core/log.py, downtify/core/diagnostics.py,
downtify/web/routes/diagnostics.py)."""

from __future__ import annotations

from pathlib import Path

import pytest
from loguru import logger

from downtify.core import log


@pytest.fixture
def restore_logging():
    yield
    logger.remove()


def test_setup_logging_writes_file(tmp_path: Path, restore_logging) -> None:
    path = log.setup_logging('INFO', tmp_path)

    assert path == tmp_path / 'logs' / 'downtify.log'
    logger.info('hello /stream?token=abc123')
    logger.complete()
    text = path.read_text(encoding='utf-8')
    assert 'hello /stream?token=<redacted>' in text
    assert 'abc123' not in text
    assert '\x1b[' not in text


def test_setup_logging_unwritable_dir_keeps_running(
    tmp_path: Path, restore_logging
) -> None:
    not_a_folder = tmp_path / 'file'
    not_a_folder.write_text('x')

    assert log.setup_logging('INFO', not_a_folder) is None
    logger.info('still logging')
