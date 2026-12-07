"""The command line: ``python main.py [web|auth-reset|db-migrate]``."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Optional

from loguru import logger
from uvicorn import Config, Server

# Must stay the first downtify import: it puts the yt-dlp saved by
# Settings > Sources > YouTube on sys.path before anything imports
# yt-dlp (downtify/sources/ytdlp/boot.py).
import downtify.sources.ytdlp.boot  # noqa: F401
from downtify import __version__
from downtify.core import paths
from downtify.core.db import runtime as db_runtime
from downtify.core.db.config import DbConfig, resolve_database_url
from downtify.core.db.core import Database
from downtify.core.db.migrate_sqlite import (
    MigrationError,
    format_report,
    migrate,
)
from downtify.core.log import setup_logging
from downtify.core.proxy import configure_outbound_proxy
from downtify.core.server_identity import ServerIdentity
from downtify.core.server_port import (
    resolve_port,
    restart_wanted,
    set_restart_handler,
    write_runtime_port,
)
from downtify.services import state as app_state
from downtify.web.app import (
    DEFAULT_HOST,
    LISTEN,
    build_app,
    open_auth_store,
)
from downtify.web.static import (
    fix_mime_types,
)


class _Server(Server):
    """Close tracked WebSockets before uvicorn waits on open connections.

    Uvicorn's shutdown order is: stop accepting, ask connections to
    close, *wait* for them, then run lifespan. The SPA keeps a
    WebSocket plus HTTP keep-alive (queue poll). Waiting on those is
    why the first Ctrl+C still served requests until a second press
    set ``force_exit``.
    """

    async def shutdown(self, sockets=None):
        try:
            await app_state.state.connections.close_all()
        except Exception:
            logger.exception('Could not close WebSockets on shutdown')
        await super().shutdown(sockets)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog='downtify')
    # The legacy entrypoint passed ``web`` as the subcommand plus a few
    # spotdl-only flags. We accept and ignore the unsupported ones so
    # existing Docker images keep starting cleanly.
    parser.add_argument('mode', nargs='?', default='web')
    parser.add_argument('--host', default=DEFAULT_HOST)
    # Unset: DOWNTIFY_PORT, then the port chosen in Settings, then 8000
    # (downtify/core/server_port.py).
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--log-level', default='info')
    parser.add_argument('--keep-alive', action='store_true')
    parser.add_argument('--keep-sessions', action='store_true')
    parser.add_argument('--web-use-output-dir', action='store_true')
    # db-migrate only: copy an SQLite install into PostgreSQL.
    parser.add_argument('--from-sqlite', default=str(paths.DATABASE_DIR))
    # Unset: the URL the server would use (DATABASE_URL, DATABASE_URL_FILE
    # or POSTGRES_HOST and friends), resolved in _db_migrate.
    parser.add_argument('--to', default='', metavar='URL')
    parser.add_argument('--force', action='store_true')
    args, _ = parser.parse_known_args()
    return args


def _auth_reset() -> None:
    """``python main.py auth-reset``: the way back in after a forgotten
    password - the admin ``admin`` gets the password ``downtify`` again
    (and is created, as an admin, if it was deleted or renamed). Other
    users and paired apps are left alone."""

    store = open_auth_store()
    store.reset()
    logger.info(
        'Sign-in reset: sign in as "admin" with the password "downtify", '
        'then change it in Settings.'
    )


def _db_migrate(args: argparse.Namespace) -> int:
    """``python main.py db-migrate --from-sqlite DIR --to URL [--force]``:
    copy an SQLite install into the PostgreSQL database at URL. Returns the
    exit status: 0 when every table checks out, 1 otherwise."""

    try:
        url = (args.to or '').strip() or resolve_database_url() or ''
        if not url:
            logger.error(
                'db-migrate needs a PostgreSQL URL: pass --to, or set '
                'DATABASE_URL (or POSTGRES_HOST and friends).'
            )
            return 1
        # --to wins over whatever the environment points to.
        cfg = DbConfig.from_env({
            **os.environ,
            'DATABASE_URL': url,
            'DATABASE_URL_FILE': '',
        })
    except ValueError as exc:
        logger.error('db-migrate: {}', exc)
        return 1
    data_dir = Path(args.from_sqlite)
    db = Database.for_group(cfg, 'library')
    try:
        report = migrate(data_dir, db, force=args.force)
    except MigrationError as exc:
        logger.error('db-migrate failed: {}', exc)
        return 1
    finally:
        db_runtime.shutdown()
        db.close()
    print(format_report(report))
    if not report.ok:
        logger.error('db-migrate: verification failed, see the report above')
        return 1
    logger.info(
        'db-migrate done. Set DATABASE_URL (or POSTGRES_HOST and friends) '
        'to use PostgreSQL; the SQLite '
        'files in {} are left as they were.',
        data_dir,
    )
    return 0


#: One-off commands, often run with ``docker exec`` while the server is
#: up: they log to the terminal only, so two processes never rotate the
#: same log file.
ONE_OFF_MODES = frozenset({'auth-reset', 'db-migrate'})


def log_dir_for(mode: str) -> Optional[Path]:
    """Where *mode* keeps its log file; None for the one-off commands."""

    return None if mode in ONE_OFF_MODES else paths.DATABASE_DIR


def main() -> None:
    args = _parse_args()
    setup_logging(args.log_level, log_dir_for(args.mode))
    if args.mode == 'auth-reset':
        _auth_reset()
        return None
    if args.mode == 'db-migrate':
        sys.exit(_db_migrate(args))

    configure_outbound_proxy()
    fix_mime_types()
    port, source = resolve_port(
        args.port, ServerIdentity(paths.DATABASE_DIR).port
    )
    LISTEN.update(host=args.host, port=port, source=source)
    write_runtime_port(port)
    app = build_app()

    loop = (
        asyncio.new_event_loop()
        if sys.platform != 'win32'
        else asyncio.ProactorEventLoop()  # type: ignore[attr-defined]
    )
    config = Config(
        app=app,
        host=args.host,
        port=port,
        loop=loop,  # type: ignore[arg-type]
        # setup_logging owns per-logger levels, including quiet access logs.
        log_level=None,
        log_config=None,
        workers=1,
        # Do not wait on the SPA's keep-alive HTTP / leftover WS.
        # A long wait is what kept answering requests after the first
        # Ctrl+C until a second press set force_exit.
        timeout_graceful_shutdown=1,
    )
    server = _Server(config)

    def stop_for_restart() -> None:
        # serve() returns after a graceful shutdown; __main__ then starts
        # the process again on the new port.
        server.should_exit = True

    set_restart_handler(stop_for_restart)

    logger.info(
        'Starting Downtify {} on http://{}:{}',
        __version__,
        args.host,
        port,
    )
    logger.info('Application log level (Loguru): {}', args.log_level.upper())
    loop.run_until_complete(server.serve())
    return loop


def run() -> None:
    """Run the CLI (``python main.py [web|auth-reset|db-migrate]``) and
    exit the process when it is done."""

    exit_code = 0
    loop = None
    try:
        loop = main()
    except KeyboardInterrupt:
        # uvicorn.capture_signals re-raises the captured SIGINT after a
        # clean serve(); treat that as a normal exit, not a crash.
        logger.info('Interrupted — exiting')
    except Exception:
        logger.exception('Server exited with an error')
        exit_code = 1
    finally:
        # Force-exit (second Ctrl+C) can skip lifespan; still release the
        # download pool so interpreter exit does not hang on yt-dlp.
        # Idempotent when lifespan already ran shutdown_resources.
        try:
            if loop is not None:
                loop.run_until_complete(app_state.shutdown_resources())
        except Exception:
            logger.exception('Shutdown cleanup failed')
        app_state.release_thread_pools()
        db_runtime.shutdown()
        if exit_code == 0 and restart_wanted():
            # A new port from Settings: the same process starts over.
            logger.info('Restarting Downtify')
            os.execv(sys.executable, [sys.executable, *sys.argv])
        # Skip threading._python_exit joins on in-flight yt-dlp / iTunes
        # / cover-fetch workers. Without this the process stays alive
        # (and can look like it is still serving) until a second Ctrl+C.
        # Do not loop.close() first — that waits on the same pools.
        os._exit(exit_code)
