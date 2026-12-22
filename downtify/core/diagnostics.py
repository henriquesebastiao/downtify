"""Export diagnostics: one plain-text file for a bug report.

It holds a short system summary, which features are on, the settings and
notification settings, the environment variables Downtify reads and the
most recent log lines - with every secret taken out, because the file is
meant to be pasted into an AI chat or attached to a public GitHub issue.

Kept on purpose (they help, and the user chose to share them): server
addresses, user names, folder paths, song, artist and playlist names.
Removed: passwords, API keys, tokens, webhook links, bot tokens, cookies,
signed-link signatures and email addresses.

Secrets are taken out three times over, so one gap is not a leak:

1. :func:`scrub_mapping` blanks settings fields whose *name* says they
   hold a secret.
2. :func:`scrub_text` blanks secret-looking *values* anywhere in the text
   (email addresses, webhook links, ``user:password@`` in links,
   ``api_key=...``).
3. The secret values actually set (:func:`live_secrets`) are removed
   wherever they still appear, log lines included.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from loguru import logger

from downtify import __version__
from downtify.core import log
from downtify.core.telemetry import redact_url_secrets

#: What a filled-in secret becomes. An empty one stays empty, so the
#: reader can still tell whether it was set.
REMOVED = '<removed>'

#: How much of the log goes in: about what an AI chat can take in.
LOG_TAIL_BYTES = 1_000_000

# A setting is a secret when its name contains one of these...
_SECRET_WORDS = (
    'password',
    'passwd',
    'secret',
    'token',
    'api_key',
    'apikey',
    'authorization',
    'cookie',
    'webhook',
    'private_key',
)
# ...or is exactly one of these.
_SECRET_NAMES = frozenset({'key', 'arl', 'pass', 'sig', 'auth'})
# Fields that are secrets only inside one section: a generic webhook's
# link carries its own key, and on ntfy.sh the topic is the only lock.
_SECRET_CHILDREN = frozenset({('webhook', 'url'), ('ntfy', 'topic')})

# Live secret values shorter than this are not searched for in the text:
# a three-letter password would blank every word that contains it.
_MIN_LIVE_SECRET = 6

# Not right after ``://``: ``http://alice@nas.lan`` is a user and a host.
_EMAIL = re.compile(
    r'(?<![\w.+/-])[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b'
)
_DISCORD_WEBHOOK = re.compile(
    r'https?://(?:[\w-]+\.)?discord(?:app)?\.com/api/webhooks/\S+', re.I
)
# scheme://user:password@host -> scheme://user:<removed>@host
_URL_PASSWORD = re.compile(
    r'(\b[a-z][a-z0-9+.-]*://[^\s:/@]*):[^\s@/]+@', re.I
)
_AUTH_SCHEMES = ('Bearer', 'Basic', 'Bot', 'Token')
_SCHEMES_CASEFOLD = frozenset(s.casefold() for s in _AUTH_SCHEMES)
_BEARER = re.compile(
    r'\b(' + '|'.join(_AUTH_SCHEMES) + r')\s+[A-Za-z0-9._~+/=-]+', re.I
)
_QUERY_SECRET = re.compile(
    r'([?&](?:sig|ticket|code|token|access_token|password|key|api_key|apikey'
    r'|auth)=)[^&\s"\'<>]+',
    re.I,
)
# api_key=abc / "token": "abc" / password: abc
_NAMED_VALUE = re.compile(
    r'(\b(?:[a-z_]*api[_-]?key|[a-z_]*token|[a-z_]*password|passwd|secret'
    r'|authorization)["\']?\s*[=:]\s*["\']?)([^\s"\',&<>]+)',
    re.I,
)

# Environment variables worth showing: the ones Downtify reads.
_ENV_NAMES = frozenset({
    'DATABASE_DIR',
    'DATABASE_URL',
    'DOWNLOAD_DIR',
    'YTDLP_DIR',
    'WEB_GUI_LOCATION',
    'HOST',
    'PORT',
    'TZ',
    'PUID',
    'PGID',
    'UMASK',
    'HTTP_PROXY',
    'HTTPS_PROXY',
    'NO_PROXY',
})
_ENV_PREFIXES = ('DOWNTIFY_', 'POSTGRES_')


# ── Scrubbing ───────────────────────────────────────────────────────────


def is_secret_name(name: Any, parent: Any = None) -> bool:
    """Whether a setting called *name* (inside *parent*) holds a secret."""

    lower = str(name).casefold()
    if lower in _SECRET_NAMES:
        return True
    if any(word in lower for word in _SECRET_WORDS):
        return True
    return (str(parent or '').casefold(), lower) in _SECRET_CHILDREN


def _blank(value: Any) -> Any:
    if value is None or isinstance(value, bool) or value in ('', [], {}):
        return value
    return REMOVED


def scrub_mapping(obj: Any, parent: Any = None) -> Any:
    """A copy of *obj* with every secret field's value replaced by
    :data:`REMOVED` (pass 1: by field name)."""

    if isinstance(obj, dict):
        return {
            key: (
                _blank(value)
                if is_secret_name(key, parent)
                and not isinstance(value, (dict, list))
                else scrub_mapping(value, key)
            )
            for key, value in obj.items()
        }
    if isinstance(obj, list):
        return [scrub_mapping(item, parent) for item in obj]
    return obj


def scrub_text(text: str, secrets: Iterable[str] = ()) -> str:
    """*text* with secret-looking values (pass 2) and the given live
    secret values (pass 3) removed."""

    # The live values first, longest first: a pattern below could rewrite
    # part of one and leave the rest behind.
    for secret in sorted(set(secrets), key=len, reverse=True):
        if len(secret) >= _MIN_LIVE_SECRET:
            text = _remove_live(text, secret)
    text = redact_url_secrets(text).replace('<redacted>', REMOVED)
    text = _DISCORD_WEBHOOK.sub(REMOVED, text)
    text = _URL_PASSWORD.sub(r'\1:' + REMOVED + '@', text)
    text = _BEARER.sub(r'\1 ' + REMOVED, text)
    text = _QUERY_SECRET.sub(r'\1' + REMOVED, text)
    text = _NAMED_VALUE.sub(_named_value, text)
    return _EMAIL.sub('<email removed>', text)


def _remove_live(text: str, secret: str) -> str:
    """*text* without *secret*. A password made only of letters may also be
    an ordinary word (``downtify``), so it is removed only where it stands
    on its own, not inside a name, a path or a module."""

    if not secret.isalpha():
        return text.replace(secret, REMOVED)
    alone = re.compile(
        r'(?<![\w./-])' + re.escape(secret) + r'(?![\w/-]|\.\w)'
    )
    return alone.sub(REMOVED, text)


def _named_value(match: re.Match) -> str:
    value = match.group(2)
    if value == REMOVED or value.casefold() in _SCHEMES_CASEFOLD:
        # Already gone, or ``Authorization: Bearer <removed>``.
        return match.group(0)
    return match.group(1) + REMOVED


def _secret_values(obj: Any, parent: Any = None) -> Iterable[str]:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if is_secret_name(key, parent) and isinstance(value, str):
                yield value
            else:
                yield from _secret_values(value, key)
    elif isinstance(obj, list):
        for item in obj:
            yield from _secret_values(item, parent)


def live_secrets(
    settings: Mapping[str, Any],
    notifications: Mapping[str, Any],
    env: Mapping[str, str],
) -> set[str]:
    """The secret values actually set, long enough to search for safely."""

    found = set(_secret_values(dict(settings)))
    found.update(_secret_values(dict(notifications)))
    for name, value in env.items():
        if is_secret_name(name):
            found.add(value)
        for match in _URL_PASSWORD.finditer(value or ''):
            password = match.group(0)[len(match.group(1)) + 1 : -1]
            found.add(password)
    return {s.strip() for s in found if len(s.strip()) >= _MIN_LIVE_SECRET}


def relevant_env(env: Mapping[str, str]) -> dict[str, str]:
    """The environment variables Downtify reads, cleaned, by name."""

    out: dict[str, str] = {}
    for name in sorted(env):
        if name not in _ENV_NAMES and not name.startswith(_ENV_PREFIXES):
            continue
        value = env[name]
        out[name] = (
            _blank(value) if is_secret_name(name) else scrub_text(value)
        )
    return out


# ── The log ─────────────────────────────────────────────────────────────


def _log_files(data_dir: Path) -> list[Path]:
    """The log files, oldest first (the current one last)."""

    current = log.log_file_path(data_dir)
    try:
        older = sorted(
            p
            for p in current.parent.glob('downtify*.log')
            if p.name != current.name
        )
    except OSError:
        older = []
    return [*older, current]


def read_log_tail(
    data_dir: Path, limit: int = LOG_TAIL_BYTES
) -> Optional[str]:
    """The last *limit* bytes of the log, from whole lines, across the
    current file and the rotated one before it. None with no log file."""

    chunks: list[bytes] = []
    wanted = limit
    found = False
    for path in reversed(_log_files(data_dir)):
        if wanted <= 0:
            break
        try:
            size = path.stat().st_size
            with path.open('rb') as handle:
                handle.seek(max(0, size - wanted))
                data = handle.read(wanted)
        except OSError:
            continue
        found = True
        chunks.insert(0, data)
        wanted -= len(data)
    if not found:
        return None
    data = b''.join(chunks)
    if wanted <= 0 and b'\n' in data:
        # Cut short: start at the first whole line.
        data = data[data.index(b'\n') + 1 :]
    return data.decode('utf-8', errors='replace')


# ── System facts ────────────────────────────────────────────────────────


def _size(value: Optional[int]) -> str:
    if value is None:
        return 'unknown'
    gb = value / 1024**3
    return f'{gb:.1f} GB' if gb >= 1 else f'{value / 1024**2:.0f} MB'


def _try(fn, default: Any = 'unknown') -> Any:
    try:
        return fn()
    except Exception:
        logger.opt(exception=True).debug('diagnostics: a fact failed')
        return default


def _ytdlp_version() -> str:
    from yt_dlp.version import __version__ as version  # noqa: PLC0415

    return str(version)


def _ffmpeg_version() -> str:
    program = shutil.which('ffmpeg')
    if not program:
        return 'not found'
    out = subprocess.run(
        [program, '-version'],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    ).stdout
    return (out.splitlines() or ['unknown'])[0]


def _memory() -> str:
    from downtify.maintenance import memory  # noqa: PLC0415

    reading = memory.read_memory()
    return (
        f'{_size(reading.used)} used, limit {_size(reading.limit)}, '
        f'machine {_size(reading.machine)} ({reading.source})'
    )


def _disk(path: Path) -> str:
    usage = shutil.disk_usage(path)
    return f'{_size(usage.free)} free of {_size(usage.total)} ({path})'


def _uptime() -> str:
    seconds = int(time.time() - log.STARTED_AT)
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    return f'{days}d {hours}h {rest // 60}m'


def collect_system(
    data_dir: Path, download_dir: Path, songs: Optional[int] = None
) -> dict[str, Any]:
    """Versions, machine, memory and disk, for the report's first part."""

    return {
        'Downtify': __version__,
        'yt-dlp': _try(_ytdlp_version),
        'Python': sys.version.split()[0],
        'ffmpeg': _try(_ffmpeg_version),
        'System': _try(platform.platform),
        'Architecture': _try(platform.machine),
        'In Docker': Path('/.dockerenv').exists(),
        'Memory': _try(_memory),
        'Download folder': _try(lambda: _disk(download_dir)),
        'Data folder': _try(lambda: _disk(data_dir)),
        'Running for': _try(_uptime),
        'Songs in library': 'unknown' if songs is None else songs,
    }


def features(
    settings: Mapping[str, Any], notifications: Mapping[str, Any]
) -> dict[str, Any]:
    """Which integrations and big switches are on."""

    def on(section: str) -> bool:
        value = settings.get(section)
        return bool(isinstance(value, dict) and value.get('enabled'))

    channels = notifications.get('channels') or {}
    return {
        'slskd': on('slskd'),
        'Navidrome': on('navidrome'),
        'Deemix': on('deemix'),
        'AudioMuse-AI': on('audiomuse'),
        'AcoustID': bool(settings.get('acoustid_enabled')),
        'Aurral': bool(settings.get('aurral_enabled')),
        'Subsonic API': bool(settings.get('subsonic_enabled')),
        'Library-only mode': bool(settings.get('library_only')),
        'Audio providers': ', '.join(settings.get('audio_providers') or []),
        'Notifications': bool(notifications.get('enabled')),
        'Notification channels on': ', '.join(
            name
            for name, channel in channels.items()
            if isinstance(channel, dict) and channel.get('enabled')
        )
        or 'none',
    }


# ── The report ──────────────────────────────────────────────────────────

_HEADER = """\
# Downtify diagnostics

Made {made}.

Attach this file to a GitHub issue, or give it to an AI chat, to help
find what went wrong.

Passwords, API keys, tokens, webhook links, cookies and email addresses
were removed. Server addresses, user names, folder paths and song names
were kept. Please check it before posting it anywhere public.
"""


def _facts(facts: Mapping[str, Any]) -> str:
    return '\n'.join(f'- {name}: {value}' for name, value in facts.items())


def _json(data: Any) -> str:
    return (
        '````json\n'
        + json.dumps(
            data, indent=2, sort_keys=True, ensure_ascii=False, default=str
        )
        + '\n````'
    )


def build_report(
    *,
    settings: Mapping[str, Any],
    notifications: Mapping[str, Any],
    env: Mapping[str, str],
    data_dir: Path,
    download_dir: Path,
    system: Mapping[str, Any],
    extra_secrets: Iterable[str] = (),
    extra_features: Optional[Mapping[str, Any]] = None,
    now: Optional[datetime] = None,
) -> str:
    """The whole diagnostics file, secrets removed."""

    made = (now or datetime.now(timezone.utc)).strftime('%Y-%m-%d %H:%M UTC')
    tail = read_log_tail(data_dir)
    if tail is None:
        logs = (
            'No log file yet. Logs are kept from this version on, in '
            f'{log.log_file_path(data_dir).parent}.'
        )
    else:
        logs = '````text\n' + tail.rstrip('\n') + '\n````'
    del download_dir  # in *system* already; kept for symmetry with it
    parts = [
        _HEADER.format(made=made),
        '## System\n\n' + _facts(system),
        '## Features\n\n'
        + _facts({
            **features(settings, notifications),
            **(extra_features or {}),
        }),
        '## Settings\n\n' + _json(scrub_mapping(dict(settings))),
        '## Notifications\n\n' + _json(scrub_mapping(dict(notifications))),
        '## Environment\n\n' + (_facts(relevant_env(env)) or '- (none set)'),
        '## Recent log lines (newest at the bottom)\n\n' + logs,
    ]
    text = '\n\n'.join(parts) + '\n'
    # Last: every pattern and every live secret over the whole file.
    secrets = live_secrets(settings, notifications, env)
    secrets.update(
        s.strip()
        for s in extra_secrets
        if s and len(s.strip()) >= _MIN_LIVE_SECRET
    )
    return scrub_text(text, secrets)


def filename(now: datetime) -> str:
    return now.strftime('downtify-diagnostics-%Y%m%d-%H%M%S.txt')


def current_env() -> dict[str, str]:
    return dict(os.environ)
