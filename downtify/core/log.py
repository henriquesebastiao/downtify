"""Logging: loguru for everything, stdlib ``logging`` (uvicorn,
httpx, ...) routed into it."""

from __future__ import annotations

import logging
import sys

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


def setup_logging(level: str) -> None:
    logger.remove()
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
