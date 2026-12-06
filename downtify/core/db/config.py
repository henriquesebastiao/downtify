from __future__ import annotations

import enum
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

_POSTGRES_PREFIXES = ('postgres://', 'postgresql://')
_MAX_PORT = 65535
_IDENTIFIER = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,62}$')


class Dialect(enum.Enum):
    SQLITE = 'sqlite'
    POSTGRES = 'postgres'


# DB group -> SQLite file, relative to the data directory.
GROUP_FILES: dict[str, str] = {
    'library': 'downtify_library.db',
    'monitor': 'downtify_monitor.db',
    'auth': 'downtify_auth.db',
    'activity': 'downtify_activity.db',
    'doctor_hashes': 'doctor/audio_hashes.db',
    'doctor_dupes': 'doctor/duplicates.db',
}


def _parse_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        raise ValueError(f'{name} must be an integer, got {raw.strip()!r}')


def _parse_float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError:
        raise ValueError(f'{name} must be a number, got {raw.strip()!r}')


def _env_or_file(env: Mapping[str, str], name: str) -> str | None:
    """The value of ``name``, or the contents of the file ``name_FILE``
    points to (Docker and Podman secrets). ``None`` when neither is set.

    A file's trailing line break is dropped; the rest is kept as written.
    Setting both is an error. Never put the value in an error message: it
    may be a password.
    """
    file_var = f'{name}_FILE'
    direct = env.get(name)
    has_direct = direct is not None and bool(direct.strip())
    path = (env.get(file_var) or '').strip()
    if not path:
        return direct if has_direct else None
    if has_direct:
        raise ValueError(f'{name} and {file_var} are both set: use only one')
    try:
        text = Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        reason = getattr(exc, 'strerror', None) or type(exc).__name__
        raise ValueError(
            f'{file_var}: cannot read {path} ({reason})'
        ) from None
    value = text.rstrip('\r\n')
    return value if value.strip() else None


def _url_from_parts(env: Mapping[str, str]) -> str | None:
    """A PostgreSQL URL built from ``POSTGRES_HOST`` and friends (each one
    also as ``*_FILE``), or ``None`` without ``POSTGRES_HOST``.

    The names and defaults are the official ``postgres`` image's, so one
    env file (or the same secrets) can serve both containers: the user
    defaults to ``postgres`` and the database to the user's name.
    """
    host = (_env_or_file(env, 'POSTGRES_HOST') or '').strip()
    if not host:
        return None
    user = (_env_or_file(env, 'POSTGRES_USER') or '').strip() or 'postgres'
    password = _env_or_file(env, 'POSTGRES_PASSWORD')
    dbname = (_env_or_file(env, 'POSTGRES_DB') or '').strip() or user
    port_raw = (_env_or_file(env, 'POSTGRES_PORT') or '').strip() or '5432'
    if not port_raw.isdigit() or not 1 <= int(port_raw) <= _MAX_PORT:
        raise ValueError(
            f'POSTGRES_PORT must be a port number, got {port_raw!r}'
        )
    auth = quote(user, safe='')
    if password:
        auth += ':' + quote(password, safe='')
    path = quote(dbname, safe='')
    if host.startswith('/'):
        # A Unix socket directory goes in the query string.
        socket_dir = quote(host, safe='')
        return f'postgresql://{auth}@:{port_raw}/{path}?host={socket_dir}'
    if ':' in host and not host.startswith('['):
        host = f'[{host}]'  # IPv6 literal
    return f'postgresql://{auth}@{host}:{port_raw}/{path}'


def resolve_database_url(env: Mapping[str, str] | None = None) -> str | None:
    """The PostgreSQL URL the environment asks for, or ``None`` (SQLite).

    In order: ``DATABASE_URL``, ``DATABASE_URL_FILE``, then a URL built
    from ``POSTGRES_HOST`` / ``POSTGRES_PORT`` / ``POSTGRES_USER`` /
    ``POSTGRES_PASSWORD`` / ``POSTGRES_DB`` (each also as ``*_FILE``),
    used only when ``POSTGRES_HOST`` is set. The first one set wins.
    """
    if env is None:
        env = os.environ
    # Never echo the URL in an error message: it may contain a password.
    url = (_env_or_file(env, 'DATABASE_URL') or '').strip() or None
    if url is not None:
        if not url.startswith(_POSTGRES_PREFIXES):
            raise ValueError(
                'DATABASE_URL must start with postgres:// or postgresql://'
            )
        return url
    return _url_from_parts(env)


@dataclass(frozen=True)
class DbConfig:
    url: str | None = None
    data_dir: Path = Path('/data')
    pool_min: int = 2
    pool_max: int = 20
    pool_timeout: float = 10.0
    #: PostgreSQL schema to use (``DB_SEARCH_PATH``); None keeps the
    #: server default (``public``).
    search_path: str | None = None

    @property
    def dialect(self) -> Dialect:
        return Dialect.POSTGRES if self.url else Dialect.SQLITE

    def sqlite_path(self, group: str) -> Path:
        try:
            filename = GROUP_FILES[group]
        except KeyError:
            raise ValueError(f'unknown DB group: {group!r}') from None
        return self.data_dir / filename

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> DbConfig:
        if env is None:
            env = os.environ

        url = resolve_database_url(env)
        data_dir = Path(env.get('DATABASE_DIR') or '/data')
        pool_min = _parse_int(env, 'DB_POOL_MIN', 2)
        pool_max = _parse_int(env, 'DB_POOL_MAX', 20)
        pool_timeout = _parse_float(env, 'DB_POOL_TIMEOUT', 10.0)

        if pool_min < 0:
            raise ValueError('DB_POOL_MIN must be >= 0')
        if pool_max < 1:
            raise ValueError('DB_POOL_MAX must be >= 1')
        if pool_max < pool_min:
            raise ValueError('DB_POOL_MAX must be >= DB_POOL_MIN')

        search_path = (env.get('DB_SEARCH_PATH') or '').strip() or None
        if search_path is not None and not _IDENTIFIER.match(search_path):
            raise ValueError(
                'DB_SEARCH_PATH must be a plain identifier (letters, digits '
                'and underscores, not starting with a digit)'
            )

        return cls(
            url=url,
            data_dir=data_dir,
            pool_min=pool_min,
            pool_max=pool_max,
            pool_timeout=pool_timeout,
            search_path=search_path,
        )
