"""Logging: loguru for everything, stdlib ``logging`` (uvicorn,
httpx, ...) routed into it."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from downtify.core.telemetry import redact_url_secrets


class InterceptHandler(logging.Handler):
    """Redirect all stdlib logging records into loguru."""

    @staticmethod
    def emit(record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back  # type: ignore[assignment]
            depth += 1
        # Request lines (uvicorn.access) may carry a signed URL's
        # signature or a WebSocket ticket.
        logger.opt(depth=depth, exception=record.exc_info).log(
            level, redact_url_secrets(record.getMessage())
        )


#: When this process started (for Export diagnostics).
STARTED_AT = time.time()

#: Where the log file lives, under the data folder (``DATABASE_DIR``).
LOG_DIRNAME = 'logs'
LOG_FILENAME = 'downtify.log'
#: The log file starts over past this size; one older file is kept, so the
#: logs take about 10 MB at most.
LOG_ROTATE_BYTES = 5_000_000

_FILE_FORMAT = '{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name} - {message}'


def log_file_path(data_dir: Path) -> Path:
    """The current log file in *data_dir* (it may not exist yet)."""

    return Path(data_dir) / LOG_DIRNAME / LOG_FILENAME


def _redact(record: Any) -> None:
    record['message'] = redact_url_secrets(record['message'])


def _add_file_sink(level: str, data_dir: Path) -> Optional[Path]:
    path = log_file_path(data_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        logger.add(
            path,
            format=_FILE_FORMAT,
            level=level.upper(),
            colorize=False,
            # Tracebacks without each frame's variable values: those can
            # hold passwords and keys, and this file is shared in bug
            # reports.
            diagnose=False,
            encoding='utf-8',
            rotation=LOG_ROTATE_BYTES,
            retention=1,
            enqueue=True,
        )
    except OSError as exc:
        logger.warning(
            'Could not write the log file in {} ({}); logging to the '
            'terminal only',
            path.parent,
            exc,
        )
        return None
    return path


def setup_logging(
    level: str, data_dir: Optional[Path] = None
) -> Optional[Path]:
    """Log to the terminal and, given *data_dir*, to a log file there
    (kept across restarts, read by Export diagnostics). Returns the log
    file's path, or None when there is none."""

    logger.remove()
    # Every message, ours or a library's, is masked the same way before
    # it reaches the terminal or the file.
    logger.configure(patcher=_redact)
    logger.add(
        sys.stderr,
        format=(
            '<green>{time:YYYY-MM-DD HH:mm:ss}</green> | '
            '<level>{level: <8}</level> | '
            '<cyan>{name}</cyan> - '
            '<level>{message}</level>'
        ),
        level=level.upper(),
        colorize=None,
    )
    log_path = _add_file_sink(level, data_dir) if data_dir else None
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)
    # Explicitly override uvicorn's loggers before it starts — uvicorn will
    # still write to these logger names, and we want them flowing through
    # loguru rather than being printed raw by uvicorn's default handler.
    for _name in ('uvicorn', 'uvicorn.error', 'uvicorn.access', 'fastapi'):
        _log = logging.getLogger(_name)
        _log.handlers = [InterceptHandler()]
        _log.propagate = False
        _log.setLevel(level.upper())
    for _name in ('httpx', 'httpcore'):
        logging.getLogger(_name).setLevel(logging.WARNING)
    logging.getLogger('uvicorn.access').setLevel(
        logging.DEBUG if level.upper() == 'DEBUG' else logging.WARNING
    )
    return log_path
