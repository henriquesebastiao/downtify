"""Keep yt-dlp working without waiting for a Downtify release.

YouTube changes its pages every few weeks and an older yt-dlp then fails
every download until someone updates it. With "Update yt-dlp by itself"
on (Settings > Sources > YouTube, off by default) this module, once a day:

1. asks PyPI for the newest yt-dlp release;
2. downloads its wheel and checks it against the SHA-256 PyPI lists;
3. unpacks only the ``yt_dlp`` package into ``<data>/yt-dlp/<version>/``
   (a wheel is a zip: nothing is installed and no setup code runs),
   together with the challenge solver (``yt_dlp_ejs``) of the exact
   version that yt-dlp asks for;
4. tests it in a separate Python process, with the options downloads
   really use (:mod:`downtify.sources.ytdlp.runtime`): it must read the
   formats of a known YouTube video and the first bytes of its audio;
5. when the test passes, saves it as the version to use. Downtify loads
   it at its next start (:mod:`downtify.sources.ytdlp.boot`) and, with "Restart
   when it's quiet" on, restarts itself as soon as nothing is downloading
   or running.

When YouTube downloads keep failing (:mod:`downtify.sources.ytdlp.health`), it
repairs instead, trying one fix after another until the test passes:

1. clear yt-dlp's cache (old player or solver data), test again;
2. ask the other player clients: yt-dlp's own instead of Downtify's list
   (or back), saved without a restart;
3. the newest stable yt-dlp, when newer;
4. the newest nightly build, when newer still: yt-dlp ships YouTube fixes
   there days before a stable release. Once a newer stable release
   passes, the daily check moves back to it;
5. a newer Deno, whenever the yt-dlp being tested asks for one or its
   test shows the JavaScript challenges can't be solved
   (:mod:`downtify.sources.ytdlp.deno`).

The first two need nothing downloaded, so they run with updating off
too. While YouTube is failing, a fix that needs a restart doesn't wait
for the queue to empty: the queue is saved and picks up again after it.

A version that fails the test while the one in use passes is never used
(``rejected``). When both fail, YouTube itself may be unreachable, so
nothing changes and the next check tries again. The previous version is
kept, so Settings can go back to it - or to the image's own yt-dlp. A
saved copy that won't load at start is dropped the same way.

Every step that matters goes out as the ``ytdlp`` notification.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import httpx
from loguru import logger

from downtify.integrations import notifications
from downtify.sources.ytdlp import boot as ytdlp_boot
from downtify.sources.ytdlp import deno as ytdlp_deno
from downtify.sources.ytdlp import runtime as ytdlp_runtime

PYPI_URL = 'https://pypi.org/pypi/yt-dlp/json'
EJS_URL = 'https://pypi.org/pypi/yt-dlp-ejs/{version}/json'
#: "Me at the zoo", YouTube's first upload: never taken down.
TEST_VIDEO = 'jNQXAC9IVRw'
#: Seconds between two checks of PyPI.
CHECK_SECONDS = 24 * 3600
#: A check asked for because downloads keep failing waits this long
#: after the previous one.
URGENT_GAP_SECONDS = 2 * 3600
#: Seconds between two looks at whether a restart can happen.
TICK_SECONDS = 60
#: The first check waits this long after start, so boot isn't slowed.
STARTUP_DELAY_SECONDS = 120
TEST_TIMEOUT_SECONDS = 180
REQUEST_TIMEOUT = 30
#: Largest wheel accepted (yt-dlp's is about 3 MB).
MAX_WHEEL_BYTES = 40 * 1024 * 1024
#: While YouTube is failing and a fix waits for a restart, downloads
#: still running get this long to finish before the restart.
DRAIN_SECONDS = 300

STABLE = 'stable'
NIGHTLY = 'nightly'

DEFAULTS: dict[str, Any] = {
    'enabled': True,
    # Someone chose on or off (otherwise it is on: the default).
    'enabled_set': False,
    'auto_restart': True,
    'active': None,
    'previous': None,
    'latest': None,
    'nightly': None,
    'channel': STABLE,
    'released': {},
    'player_clients': ytdlp_runtime.OWN_CLIENTS,
    'deno': None,
    'repair': None,
    'checked_at': None,
    'error': None,
    'rejected': {},
    'notified_available': None,
    'announced': None,
}

_TEST_SCRIPT = r"""
import json, sys
folder, config = sys.argv[1], json.loads(sys.argv[2])
if folder:
    sys.path.insert(0, folder)
out = {'ok': False}
notes = []


class _Log:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        notes.append(str(msg))

    def error(self, msg):
        notes.append(str(msg))


try:
    import yt_dlp
    out['version'] = yt_dlp.version.__version__
    opts = {
        'quiet': True,
        'logger': _Log(),
        'skip_download': True,
        'noplaylist': True,
    }
    opts.update(config.get('options') or {})
    if config.get('cookies'):
        opts['cookiefile'] = config['cookies']
    if config.get('ipv4'):
        opts['source_address'] = '0.0.0.0'
    with yt_dlp.YoutubeDL(opts) as ydl:
        if config.get('clear_cache'):
            try:
                ydl.cache.remove()
            except Exception as exc:
                notes.append('cache: ' + str(exc))
        try:
            runtime = (ydl._js_runtimes or {}).get('deno')
            found = runtime.info if runtime is not None else None
            out['deno'] = (
                {'version': found.version, 'supported': bool(found.supported)}
                if found
                else None
            )
        except Exception:
            pass
        info = ydl.extract_info(
            'https://music.youtube.com/watch?v=' + config['video'],
            download=False,
        )
        audio = [
            f for f in (info or {}).get('formats') or []
            if f.get('acodec') not in (None, 'none')
            and f.get('vcodec') in (None, 'none')
            and f.get('url')
            and str(f.get('protocol') or '').startswith('http')
            and 'm3u8' not in str(f.get('protocol') or '')
        ]
        if not audio:
            raise RuntimeError('no audio formats found')
        # The start of the audio itself: reading the formats can work
        # while YouTube refuses the stream (HTTP 403).
        best = max(audio, key=lambda f: f.get('abr') or 0)
        from yt_dlp.networking import Request
        headers = dict(best.get('http_headers') or {})
        headers['Range'] = 'bytes=0-65535'
        resp = ydl.urlopen(Request(best['url'], headers=headers))
        data = resp.read(65536)
        out['bytes'] = len(data)
        if not data:
            raise RuntimeError('the audio stream sent nothing')
        out['ok'] = True
except BaseException as exc:
    out['error'] = (type(exc).__name__ + ': ' + str(exc))[:400]
out['notes'] = [
    n[:200] for n in notes
    if any(w in n.lower() for w in ('challenge', 'runtime', 'deno'))
][-3:]
print('YTDLP_TEST ' + json.dumps(out))
"""

_EJS_PIN = re.compile(
    r'^Requires-Dist:\s*yt-dlp-ejs\s*==\s*([0-9][0-9.]*)\s*;'
    r'.*extra\s*==\s*["\']default["\']',
    re.MULTILINE,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def version_key(value: Optional[str]) -> tuple[int, ...]:
    """``'2026.11.23'`` -> ``(2026, 11, 23)``; a nightly
    ``'2026.12.6.3813.dev0'`` -> ``(2026, 12, 6, 3813)``; ``()`` for
    anything else."""

    if not value:
        return ()
    normal = ytdlp_boot.normalized(value)
    if not re.fullmatch(r'\d+(\.\d+)*', normal):
        return ()
    return tuple(int(part) for part in normal.split('.'))


def is_nightly(value: Optional[str]) -> bool:
    return bool(value) and '.dev' in str(value)


def image_version() -> Optional[str]:
    """The yt-dlp that came with the image (not a saved copy, whose
    folder is first on ``sys.path`` with its own metadata)."""

    try:
        from importlib.metadata import distributions  # noqa: PLC0415

        saved = ytdlp_boot.BOOT.get('path')
        paths = [p for p in sys.path if p != saved]
        for dist in distributions(name='yt-dlp', path=paths):
            return dist.version
    except Exception:
        pass
    return None


def running_version() -> Optional[str]:
    """The yt-dlp loaded in this process."""

    try:
        import yt_dlp.version  # noqa: PLC0415

        return str(yt_dlp.version.__version__)
    except Exception:
        return ytdlp_boot.BOOT.get('version')


def _zero_padding_rejection(version: str, reason: Any) -> bool:
    """A version turned down only because it calls itself ``2026.12.06``
    while PyPI says ``2026.12.6`` - it passed the test, so it may be
    installed after all."""

    prefix = 'it reported version '
    text = str(reason or '')
    return text.startswith(prefix) and ytdlp_boot.same_version(
        text[len(prefix) :].strip(), version
    )


class UpdateError(RuntimeError):
    """A step of an update failed; the message says which, in words."""


def _safe_member(name: str, version: str, package: str = 'yt_dlp') -> bool:
    parts = name.replace('\\', '/').split('/')
    if not parts or name.startswith('/') or '..' in parts:
        return False
    return parts[0] == package or parts[0] == f'{package}-{version}.dist-info'


def unpack_wheel(
    wheel: Path, target: Path, version: str, package: str = 'yt_dlp'
) -> None:
    """Unpack the *package* (``yt_dlp``) of *wheel* into *target*."""

    with zipfile.ZipFile(wheel) as archive:
        members = [
            m
            for m in archive.infolist()
            if not m.is_dir() and _safe_member(m.filename, version, package)
        ]
        if not any(m.filename == f'{package}/__init__.py' for m in members):
            raise UpdateError(f'the download has no {package} package')
        for member in members:
            dest = target / member.filename
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as src, dest.open('wb') as out:
                shutil.copyfileobj(src, out)


def _wheel_entry(
    version: str, files: list[dict[str, Any]], valid: Callable[[str], bool]
) -> Optional[dict[str, Any]]:
    if not valid(version):
        return None
    for entry in files or []:
        name = str(entry.get('filename') or '')
        sha = (entry.get('digests') or {}).get('sha256')
        if (
            entry.get('packagetype') == 'bdist_wheel'
            and name.endswith('-py3-none-any.whl')
            and not entry.get('yanked')
            and isinstance(sha, str)
            and len(sha) == 64
        ):
            return {
                'version': version,
                'url': entry.get('url'),
                'sha256': sha.lower(),
                'size': int(entry.get('size') or 0),
            }
    return None


def pick_wheel(release: dict[str, Any]) -> dict[str, Any]:
    """PyPI's entry for the pure-Python wheel of the newest release."""

    version = str((release.get('info') or {}).get('version') or '')
    if not ytdlp_boot.valid_version(version):
        raise UpdateError(f'PyPI named an unexpected version {version!r}')
    wheel = _wheel_entry(
        version, release.get('urls') or [], ytdlp_boot.valid_version
    )
    if wheel is None:
        raise UpdateError(f'PyPI has no wheel for yt-dlp {version}')
    return wheel


def _upload_time(files: list[dict[str, Any]]) -> str:
    return max(
        (
            str(f.get('upload_time_iso_8601') or f.get('upload_time') or '')
            for f in files or []
        ),
        default='',
    )[:19]


def read_releases(payload: dict[str, Any]) -> dict[str, Any]:
    """The newest stable release, the newest nightly build (``None``
    unless it came after that release) and when each was published."""

    stable = pick_wheel(payload)
    releases = payload.get('releases') or {}
    released = {}
    if stable['version'] in releases:
        released[stable['version']] = _upload_time(releases[stable['version']])
    nightly = None
    newest = ''
    for version, files in releases.items():
        if not is_nightly(version) or not ytdlp_boot.valid_version(version):
            continue
        when = _upload_time(files)
        if when > newest:
            entry = _wheel_entry(version, files, ytdlp_boot.valid_version)
            if entry is not None:
                nightly, newest = entry, when
    if nightly is not None:
        released[nightly['version']] = newest
        if newest <= released.get(stable['version'], ''):
            nightly = None
    return {'stable': stable, 'nightly': nightly, 'released': released}


def _short(result: dict[str, Any]) -> str:
    reason = str(result.get('error') or 'failed')
    if reason.startswith('DownloadError: ERROR: '):
        reason = reason[len('DownloadError: ERROR: ') :]
    return reason[:160]


def deno_trouble(result: dict[str, Any]) -> bool:
    """Whether a failed test points at Deno: none found, too old for
    yt-dlp, or the challenges it should solve failed."""

    if result.get('ok'):
        return False
    deno = result.get('deno', 'unknown')
    if deno is None or (isinstance(deno, dict) and not deno.get('supported')):
        return True
    return any(
        'challenge solving failed' in str(n).lower()
        for n in result.get('notes') or []
    )


def _clients_label(choice: str) -> str:
    return (
        "yt-dlp's own player clients"
        if choice == ytdlp_runtime.YTDLP_CLIENTS
        else "Downtify's player clients"
    )


class YtdlpUpdater:
    """The saved settings and the work of one Downtify process."""

    def __init__(
        self,
        base: Path,
        *,
        cookies_file: Callable[[], Optional[str]] = lambda: None,
        is_idle: Callable[[], bool] = lambda: True,
        is_failing: Callable[[], bool] = lambda: False,
        restart_while_failing: Callable[[float], bool] = lambda _s: False,
        on_repaired: Callable[[], None] = lambda: None,
        restart: Callable[[], bool] = lambda: False,
        http_get: Callable[..., Any] = httpx.get,
        run: Callable[..., Any] = subprocess.run,
        emit: Callable[[str, str, str], None] = notifications.emit,
        deno_version: Callable[[Optional[str]], Optional[str]] = (
            ytdlp_deno.program_version
        ),
        install_deno: Optional[Callable[[], dict[str, str]]] = None,
        boot: Optional[dict[str, Any]] = None,
    ) -> None:
        self.base = Path(base)
        self.cookies_file = cookies_file
        self.is_idle = is_idle
        self.is_failing = is_failing
        self.restart_while_failing = restart_while_failing
        self.on_repaired = on_repaired
        self.restart = restart
        self.http_get = http_get
        self.run = run
        self.emit = emit
        self.deno_version = deno_version
        self.install_deno = install_deno or (
            lambda: ytdlp_deno.install(self.base, http_get=self.http_get)
        )
        self.boot = boot if boot is not None else ytdlp_boot.BOOT
        self._lock = threading.Lock()
        self._busy = False
        self._last_check = 0.0
        self._urgent = False
        self._restarting = False
        self._failing_since: Optional[float] = None
        self._deno_seen: dict[Optional[str], Optional[str]] = {}
        self.phase: Optional[str] = None

    # -- saved state ----------------------------------------------------

    @property
    def path(self) -> Path:
        return self.base / ytdlp_boot.STATE_FILE

    def load(self) -> dict[str, Any]:
        raw = ytdlp_boot.read_state(self.base)
        state = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}
        state['enabled_set'] = state['enabled_set'] is True
        state['enabled'] = ytdlp_boot.updating_on(state)
        state['auto_restart'] = state['auto_restart'] is not False
        for key in ('active', 'previous', 'latest', 'nightly'):
            if not ytdlp_boot.valid_version(state[key]):
                state[key] = None
        if state['channel'] not in {STABLE, NIGHTLY}:
            state['channel'] = STABLE
        if state['player_clients'] != ytdlp_runtime.YTDLP_CLIENTS:
            state['player_clients'] = ytdlp_runtime.OWN_CLIENTS
        for key in ('released', 'rejected'):
            if not isinstance(state[key], dict):
                state[key] = {}
        if not isinstance(state['deno'], dict):
            state['deno'] = None
        if not isinstance(state['repair'], dict):
            state['repair'] = None
        state['rejected'] = {
            version: reason
            for version, reason in state['rejected'].items()
            if not _zero_padding_rejection(version, reason)
        }
        return state

    def save(self, state: dict[str, Any]) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(state, indent=2), 'utf-8')
        tmp.replace(self.path)

    def _update(self, **changes: Any) -> dict[str, Any]:
        with self._lock:
            state = self.load()
            state.update(changes)
            self.save(state)
            return state

    # -- what Settings shows ---------------------------------------------

    def restart_pending(self, state: Optional[dict[str, Any]] = None) -> bool:
        """Whether the yt-dlp to use differs from the one loaded."""

        state = state or self.load()
        if not state['enabled'] or not state['active']:
            return self.boot.get('source') == 'saved'
        return not ytdlp_boot.same_version(state['active'], running_version())

    def _deno_status(self) -> dict[str, Any]:
        saved = ytdlp_runtime.saved_deno()
        path = saved or ytdlp_deno.image_deno()
        if path not in self._deno_seen:
            self._deno_seen[path] = self.deno_version(path) if path else None
        return {
            'version': self._deno_seen[path],
            'source': 'saved' if saved else 'image',
        }

    def status(self) -> dict[str, Any]:
        state = self.load()
        return {
            'enabled': state['enabled'],
            'auto_restart': state['auto_restart'],
            'running': running_version(),
            'running_source': self.boot.get('source') or 'image',
            'image': image_version(),
            'active': state['active'],
            'previous': state['previous'],
            'latest': state['latest'],
            'nightly': state['nightly'],
            'channel': (
                NIGHTLY if is_nightly(state['active']) else state['channel']
            ),
            'player_clients': ytdlp_runtime.clients_choice(),
            'clients_locked': bool(
                os.getenv('DOWNTIFY_YT_PLAYER_CLIENTS', '').strip()
            ),
            'deno': self._deno_status(),
            'repair': state['repair'],
            'checked_at': state['checked_at'],
            'error': state['error'],
            'boot_error': self.boot.get('error'),
            'restart_pending': self.restart_pending(state),
            'busy': self._busy,
            'phase': self.phase,
            'update_available': bool(
                state['latest']
                and self._newer(state['latest'], running_version(), state)
            ),
        }

    def configure(
        self,
        *,
        enabled: Optional[bool] = None,
        auto_restart: Optional[bool] = None,
    ) -> dict[str, Any]:
        changes: dict[str, Any] = {}
        if enabled is not None:
            changes['enabled'] = bool(enabled)
            changes['enabled_set'] = True
        if auto_restart is not None:
            changes['auto_restart'] = bool(auto_restart)
        if changes:
            self._update(**changes)
        if enabled:
            self._last_check = 0.0
        return self.status()

    def use(self, which: str) -> dict[str, Any]:
        """Go back to the ``previous`` saved version or to the ``image``'s
        own yt-dlp (which applies at the next restart), or to Downtify's
        own player ``clients`` (at once)."""

        state = self.load()
        if which == 'image':
            # Off as well: otherwise the next check installs it again.
            # Everything the self-repair chose goes back with it.
            self._update(
                enabled=False,
                enabled_set=True,
                active=None,
                previous=state['active'] or state['previous'],
                channel=STABLE,
                player_clients=ytdlp_runtime.OWN_CLIENTS,
                deno=None,
            )
        elif which == 'previous':
            prev = state['previous']
            if not prev or not self._installed(prev):
                raise UpdateError('There is no previous version to go back to')
            rejected = dict(state['rejected'])
            if state['active']:
                # The next check must not bring it straight back.
                rejected[state['active']] = 'You went back from this version'
            self._update(
                active=prev,
                previous=state['active'],
                rejected=rejected,
                channel=NIGHTLY if is_nightly(prev) else STABLE,
            )
        elif which == 'clients':
            self._update(player_clients=ytdlp_runtime.OWN_CLIENTS)
        else:
            raise UpdateError(f'Unknown choice {which!r}')
        return self.status()

    # -- start ------------------------------------------------------------

    def after_boot(self) -> None:
        """Note what happened at start: a saved copy that wouldn't load
        is dropped; a newly used version is announced once."""

        state = self.load()
        wanted = self.boot.get('wanted')
        if wanted and self.boot.get('source') != 'saved':
            reason = self.boot.get('error') or 'it would not load'
            rejected = {**state['rejected'], wanted: reason}
            back = state['previous'] if state['previous'] != wanted else None
            if back and not self._installed(back):
                back = None
            self._update(active=back, previous=None, rejected=rejected)
            logger.warning(
                'yt-dlp {} did not load ({}); using {}',
                wanted,
                reason,
                back or 'the built-in yt-dlp',
            )
            self.emit(
                'ytdlp',
                f'{wanted} would not load',
                f'{reason}. Downtify uses '
                f'{back or "its built-in yt-dlp"} instead.',
            )
            return
        version = running_version()
        if (
            self.boot.get('source') == 'saved'
            and version
            and state['announced'] != version
        ):
            self._update(announced=version)
            self.emit(
                'ytdlp',
                f'Now using {version}',
                'Downtify restarted with the updated yt-dlp.',
            )

    # -- checking ---------------------------------------------------------

    def _installed(self, version: str) -> bool:
        folder = ytdlp_boot.version_dir(self.base, version)
        return (folder / 'yt_dlp' / '__init__.py').is_file()

    @staticmethod
    def _newer(
        a: Optional[str], b: Optional[str], state: dict[str, Any]
    ) -> bool:
        """Whether *a* came out after *b*. Published times decide when
        both are known: nightly ``2026.12.6.3813`` reads higher than the
        stable ``2026.12.6`` published an hour after it."""

        if not a:
            return False
        if not b:
            return True
        released = {
            ytdlp_boot.normalized(k): v
            for k, v in (state.get('released') or {}).items()
        }
        when_a = released.get(ytdlp_boot.normalized(a))
        when_b = released.get(ytdlp_boot.normalized(b))
        if when_a and when_b:
            return when_a > when_b
        return version_key(a) > version_key(b)

    def ask_soon(self) -> None:
        """YouTube downloads keep failing: repair before the day is over."""

        self._urgent = True

    def check_due(self, now: Optional[float] = None) -> bool:
        """Daily while switched on. While off, it only runs when YouTube
        downloads keep failing: the repairs that need no download, and
        saying an update is out."""

        now = time.monotonic() if now is None else now
        if not self._urgent and not self.load()['enabled']:
            return False
        gap = URGENT_GAP_SECONDS if self._urgent else CHECK_SECONDS
        return not self._last_check or now - self._last_check >= gap

    def latest_release(self) -> dict[str, Any]:
        return self._releases()['stable']

    def _releases(self) -> dict[str, Any]:
        resp = self.http_get(
            PYPI_URL,
            timeout=REQUEST_TIMEOUT,
            headers={'Accept': 'application/json'},
            follow_redirects=True,
        )
        resp.raise_for_status()
        return read_releases(resp.json())

    def repair_now(self) -> dict[str, Any]:
        """Run the repairs now, as if YouTube downloads kept failing."""

        self._urgent = True
        return self.check_now()

    def check_now(self) -> dict[str, Any]:
        """One full check (blocking: run it in a thread). Never raises:
        the outcome is in :meth:`status`."""

        with self._lock:
            if self._busy:
                return self.status()
            self._busy = True
        self._last_check = time.monotonic()
        urgent, self._urgent = self._urgent, False
        try:
            self._check(urgent)
        except UpdateError as exc:
            self._update(error=str(exc), checked_at=_now())
            logger.warning('yt-dlp update: {}', exc)
        except Exception as exc:
            self._update(
                error=f'{type(exc).__name__}: {exc}', checked_at=_now()
            )
            logger.opt(exception=True).warning('yt-dlp update check failed')
        finally:
            self._busy = False
            self.phase = None
        return self.status()

    def _check(self, urgent: bool) -> None:
        self.phase = 'checking'
        try:
            releases = self._releases()
        except UpdateError as exc:
            if not urgent:
                raise
            releases, pypi_error = None, str(exc)
        except Exception as exc:
            if not urgent:
                raise UpdateError(f'Could not ask PyPI: {exc}') from exc
            releases, pypi_error = None, f'Could not ask PyPI: {exc}'
        else:
            pypi_error = None
            state = self.load()
            keep = {
                ytdlp_boot.normalized(v)
                for v in (
                    state['active'],
                    state['previous'],
                    running_version(),
                )
                if v
            }
            released = {
                k: v
                for k, v in state['released'].items()
                if ytdlp_boot.normalized(k) in keep
            }
            released.update(releases['released'])
            nightly = releases['nightly']
            self._update(
                latest=releases['stable']['version'],
                nightly=nightly['version'] if nightly else None,
                released=released,
                checked_at=_now(),
                error=None,
            )
        if urgent:
            self._repair(releases, pypi_error)
            return
        self._routine(releases)

    def _routine(self, releases: dict[str, Any]) -> None:
        """The daily check: the newest stable release, when newer than
        what runs - which also brings a nightly back to stable."""

        state = self.load()
        wheel = releases['stable']
        latest = wheel['version']
        current = running_version()
        if not self._newer(latest, current, state) or (
            state['active'] and not self._newer(latest, state['active'], state)
        ):
            return
        if not state['enabled']:
            if state['notified_available'] != latest:
                self._update(notified_available=latest)
                self.emit(
                    'ytdlp',
                    f'Update available: {latest}',
                    f'Downtify uses yt-dlp {current}. Turn on "Update '
                    'yt-dlp by itself" in Settings > Sources, or update '
                    'Downtify when a release has it.',
                )
            return
        if latest in state['rejected']:
            return
        self._install(wheel, current, channel=STABLE)

    def _download(self, wheel: dict[str, Any], dest: Path) -> None:
        self.phase = 'downloading'
        resp = self.http_get(
            wheel['url'], timeout=REQUEST_TIMEOUT * 4, follow_redirects=True
        )
        resp.raise_for_status()
        data = resp.content
        if len(data) > MAX_WHEEL_BYTES:
            raise UpdateError('The download is far larger than expected')
        digest = hashlib.sha256(data).hexdigest()
        if digest != wheel['sha256']:
            raise UpdateError(
                'The download did not match the checksum PyPI lists'
            )
        dest.write_bytes(data)

    def test(
        self,
        folder: Optional[Path],
        *,
        choice: Optional[str] = None,
        deno: Optional[str] = None,
        clear_cache: bool = False,
    ) -> dict[str, Any]:
        """Run the test video through the yt-dlp in *folder* (``None``:
        the one in the image), in a separate Python process, with the
        options downloads use - *choice* of player clients and *deno*
        instead of the saved ones when given."""

        cookies_copy = None
        source = self.cookies_file()
        try:
            if source and Path(source).is_file():
                handle, name = tempfile.mkstemp(suffix='.txt')
                os.close(handle)
                shutil.copyfile(source, name)
                cookies_copy = name
            ipv4 = os.getenv('DOWNTIFY_FORCE_IPV4', '').strip().lower()
            config = {
                'video': TEST_VIDEO,
                'cookies': cookies_copy or '',
                'ipv4': ipv4 in {'1', 'true', 'yes'},
                'clear_cache': clear_cache,
                'options': ytdlp_runtime.youtube_options(
                    choice=choice, deno=deno
                ),
            }
            args = [
                sys.executable,
                '-I',
                '-c',
                _TEST_SCRIPT,
                str(folder) if folder else '',
                json.dumps(config),
            ]
            try:
                proc = self.run(
                    args,
                    capture_output=True,
                    text=True,
                    timeout=TEST_TIMEOUT_SECONDS,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return {'ok': False, 'error': 'the test took too long'}
            for line in (proc.stdout or '').splitlines():
                if line.startswith('YTDLP_TEST '):
                    try:
                        return json.loads(line[len('YTDLP_TEST ') :])
                    except ValueError:
                        break
            tail = (proc.stderr or '').strip().splitlines()[-1:] or ['']
            return {'ok': False, 'error': tail[0][:400] or 'no answer'}
        finally:
            if cookies_copy:
                try:
                    os.unlink(cookies_copy)
                except OSError:
                    pass

    def _current_folder(self) -> Optional[Path]:
        path = self.boot.get('path')
        return (
            Path(path) if path and self.boot.get('source') == 'saved' else None
        )

    # -- the challenge solver and Deno ---------------------------------

    def _add_solver(self, folder: Path, metadata: str) -> None:
        """Unpack the ``yt_dlp_ejs`` a yt-dlp asks for next to it, so
        its challenge solver needn't come from GitHub at download time.
        Best effort: yt-dlp still has its own built-in copy."""

        match = _EJS_PIN.search(metadata or '')
        if not match:
            return
        version = match.group(1)
        try:
            resp = self.http_get(
                EJS_URL.format(version=version),
                timeout=REQUEST_TIMEOUT,
                headers={'Accept': 'application/json'},
                follow_redirects=True,
            )
            resp.raise_for_status()
            payload = resp.json()
            wheel = _wheel_entry(
                version,
                payload.get('urls') or [],
                lambda v: bool(re.fullmatch(r'[0-9][0-9.]*', v)),
            )
            if wheel is None:
                raise UpdateError(f'PyPI has no yt-dlp-ejs {version} wheel')
            target = folder.parent / 'yt_dlp_ejs.whl'
            self._download(wheel, target)
            unpack_wheel(target, folder, version, package='yt_dlp_ejs')
            target.unlink()
        except Exception as exc:
            logger.info(
                'yt-dlp update: no challenge solver {} added ({})',
                version,
                exc,
            )

    def _deno_too_old(
        self, wanted: Optional[str], path: Optional[str]
    ) -> bool:
        if not wanted:
            return False
        have = self.deno_version(path or ytdlp_deno.image_deno())
        return ytdlp_deno.version_tuple(have) < ytdlp_deno.version_tuple(
            wanted
        )

    def _new_deno(self) -> Optional[dict[str, str]]:
        """Install the newest Deno; ``None`` when that fails."""

        self.phase = 'deno'
        try:
            installed = self.install_deno()
        except Exception as exc:
            logger.warning('yt-dlp update: could not install Deno: {}', exc)
            return None
        logger.info('Deno {} is ready for yt-dlp', installed.get('version'))
        return installed

    def _try(
        self,
        folder: Optional[Path],
        metadata: str,
        choices: list[str],
        *,
        clear_cache: bool = False,
    ) -> tuple[dict[str, Any], Optional[str], Optional[dict[str, str]]]:
        """Test *folder* with each player-client choice in turn, giving
        it a newer Deno when it asks for one or its test points there.

        ``(last result, the choice that passed, a newly installed Deno)``.
        """

        enabled = self.load()['enabled']
        new_deno: Optional[dict[str, str]] = None
        deno_path = ytdlp_runtime.saved_deno()
        if enabled and self._deno_too_old(
            ytdlp_deno.wanted_version(metadata), deno_path
        ):
            new_deno = self._new_deno()
            if new_deno:
                deno_path = new_deno['path']
        self.phase = 'testing'
        result: dict[str, Any] = {'ok': False, 'error': 'not tested'}
        for choice in choices:
            result = self.test(
                folder, choice=choice, deno=deno_path, clear_cache=clear_cache
            )
            clear_cache = False
            if result.get('ok'):
                return result, choice, new_deno
            if enabled and new_deno is None and deno_trouble(result):
                new_deno = self._new_deno()
                if new_deno:
                    deno_path = new_deno['path']
                    self.phase = 'testing'
                    result = self.test(folder, choice=choice, deno=deno_path)
                    if result.get('ok'):
                        return result, choice, new_deno
        return result, None, new_deno

    @staticmethod
    def _metadata(folder: Optional[Path]) -> str:
        try:
            if folder is not None:
                for path in folder.glob('yt_dlp-*.dist-info/METADATA'):
                    return path.read_text('utf-8')
                return ''
            from importlib.metadata import distribution  # noqa: PLC0415

            return distribution('yt-dlp').read_text('METADATA') or ''
        except Exception:
            return ''

    def _keep_deno(
        self, new_deno: Optional[dict[str, str]], *, passed: bool
    ) -> None:
        """Use a newly installed Deno only once a test passed with it;
        otherwise remove it again."""

        if not new_deno:
            return
        if passed:
            self._update(deno=new_deno)
            ytdlp_deno.prune(self.base, {new_deno['version']})
            return
        saved = self.load()['deno'] or {}
        ytdlp_deno.prune(self.base, {saved.get('version') or ''})

    # -- installing -------------------------------------------------------

    def _fetch(self, wheel: dict[str, Any], staging: Path) -> Path:
        """Download, check and unpack *wheel* (and its challenge solver)
        under *staging*; the folder to test."""

        wheel_file = staging / 'yt_dlp.whl'
        self._download(wheel, wheel_file)
        folder = staging / 'pkg'
        unpack_wheel(wheel_file, folder, wheel['version'])
        wheel_file.unlink()
        self._add_solver(folder, self._metadata(folder))
        return folder

    @staticmethod
    def _choices(*, both: bool) -> list[str]:
        """Player-client choices to test: the one in use first, and with
        *both* the other one too (unless the environment fixes them)."""

        first = ytdlp_runtime.clients_choice()
        if not both or os.getenv('DOWNTIFY_YT_PLAYER_CLIENTS', '').strip():
            return [first]
        other = (
            ytdlp_runtime.OWN_CLIENTS
            if first == ytdlp_runtime.YTDLP_CLIENTS
            else ytdlp_runtime.YTDLP_CLIENTS
        )
        return [first, other]

    def _install(
        self,
        wheel: dict[str, Any],
        current: Optional[str],
        *,
        channel: str,
        repairing: bool = False,
    ) -> Optional[str]:
        """Install and test *wheel*; the reason when it didn't pass
        (``None`` when it was kept)."""

        version = wheel['version']
        root = self.base / ytdlp_boot.VERSIONS_DIR
        root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=f'.new-{version}-', dir=root))
        try:
            folder = self._fetch(wheel, staging)
            result, choice, new_deno = self._try(
                folder, self._metadata(folder), self._choices(both=repairing)
            )
            passed = bool(
                result.get('ok')
                and choice
                and ytdlp_boot.same_version(result.get('version'), version)
            )
            self._keep_deno(new_deno, passed=passed)
            if passed and choice:
                self._keep(
                    folder,
                    version,
                    channel=channel,
                    choice=choice,
                    repairing=repairing,
                )
                return None
            reason = (
                result.get('error')
                if not result.get('ok')
                else f'it reported version {result.get("version")}'
            ) or 'failed'
            if repairing:
                # What runs fails too: say why, try the next fix.
                return reason
            baseline = self.test(self._current_folder())
            if baseline.get('ok'):
                state = self.load()
                self._update(rejected={**state['rejected'], version: reason})
                logger.warning(
                    'yt-dlp {} failed the test ({}); staying on {}',
                    version,
                    reason,
                    current,
                )
                self.emit(
                    'ytdlp',
                    f'{version} failed the test',
                    f'{reason}. Downtify stays on {current}, which works.',
                )
                return reason
            raise UpdateError(
                f'Could not test yt-dlp {version}: {reason}. The version '
                f'in use fails the same test, so YouTube may be '
                'unreachable or need fresh cookies. Trying again later.'
            )
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _keep(
        self,
        folder: Path,
        version: str,
        *,
        channel: str = STABLE,
        choice: str = ytdlp_runtime.OWN_CLIENTS,
        repairing: bool = False,
    ) -> None:
        final = ytdlp_boot.version_dir(self.base, version)
        if final.exists():
            shutil.rmtree(final)
        folder.replace(final)
        state = self.load()
        previous = state['active'] if state['active'] != version else None
        state = self._update(
            active=version,
            previous=previous,
            channel=channel,
            player_clients=choice,
            error=None,
        )
        self._prune(state)
        logger.info('yt-dlp {} passed the test and is ready', version)
        how = (
            'Downtify restarts to use it once nothing is downloading.'
            if state['auto_restart']
            else 'Restart Downtify to use it (Settings > Sources).'
        )
        if repairing:
            how = (
                'Downtify restarts to use it within a few minutes; the '
                'queue carries on after the restart.'
                if state['auto_restart']
                else 'Restart Downtify to use it (Settings > Sources).'
            )
        build = ' (nightly build)' if channel == NIGHTLY else ''
        self.emit(
            'ytdlp',
            f'Updated to {version}{build}',
            f'It passed the test. {how}',
        )

    def _prune(self, state: dict[str, Any]) -> None:
        keep = {
            ytdlp_boot.normalized(v)
            for v in (state['active'], state['previous'], running_version())
            if v
        }
        root = self.base / ytdlp_boot.VERSIONS_DIR
        for child in root.iterdir() if root.is_dir() else []:
            if not child.is_dir() or ytdlp_boot.normalized(child.name) in keep:
                continue
            # Old versions, and work folders left by a crash mid-update.
            if ytdlp_boot.valid_version(child.name) or child.name.startswith(
                '.new-'
            ):
                shutil.rmtree(child, ignore_errors=True)

    # -- repairing --------------------------------------------------------

    def _candidates(
        self, releases: Optional[dict[str, Any]]
    ) -> list[tuple[dict[str, Any], str]]:
        """Newer versions worth trying while YouTube is failing: the
        newest stable release, then the newest nightly build."""

        if not releases:
            return []
        state = self.load()
        newest = state['active'] or running_version()
        found = []
        for wheel, channel in (
            (releases['stable'], STABLE),
            (releases.get('nightly'), NIGHTLY),
        ):
            if not wheel or wheel['version'] in state['rejected']:
                continue
            if not self._newer(wheel['version'], newest, state):
                continue
            found.append((wheel, channel))
        return found

    def _repair(
        self, releases: Optional[dict[str, Any]], pypi_error: Optional[str]
    ) -> None:
        """YouTube downloads keep failing: try one fix after another
        until the test passes (see the module docstring)."""

        self.phase = 'repairing'
        tried: list[str] = []
        current = self._current_folder()
        metadata = self._metadata(current)
        result, choice, new_deno = self._try(
            current, metadata, self._choices(both=True), clear_cache=True
        )
        self._keep_deno(new_deno, passed=bool(result.get('ok') and choice))
        if result.get('ok') and choice:
            fixes = ["cleared yt-dlp's cache"]
            if choice != ytdlp_runtime.clients_choice():
                self._update(player_clients=choice)
                fixes.append(f'switched to {_clients_label(choice)}')
            if new_deno:
                fixes.append(f'installed Deno {new_deno["version"]}')
            self._repaired(fixes, restart=False)
            return
        tried.append(f'yt-dlp {running_version()}: {_short(result)}')
        state = self.load()
        if not state['enabled']:
            latest = releases['stable']['version'] if releases else None
            out = (
                f'yt-dlp {latest} is out. '
                if latest and self._newer(latest, running_version(), state)
                else ''
            )
            self._not_repaired(
                tried,
                f'{out}Turn on "Update yt-dlp by itself" in Settings > '
                'Sources so Downtify can also try newer yt-dlp builds and '
                'Deno.',
            )
            return
        if pypi_error:
            tried.append(pypi_error)
        for wheel, channel in self._candidates(releases):
            reason = self._install(
                wheel, running_version(), channel=channel, repairing=True
            )
            if reason is None:
                build = 'nightly build' if channel == NIGHTLY else 'release'
                self._repaired(
                    [f'yt-dlp {wheel["version"]} ({build}) passes'],
                    restart=True,
                )
                return
            tried.append(f'yt-dlp {wheel["version"]}: {reason[:160]}')
        self._not_repaired(tried, '')

    def _repaired(self, fixes: list[str], *, restart: bool) -> None:
        text = '; '.join(fixes)
        self._update(repair={'at': _now(), 'ok': True, 'text': text})
        logger.info('YouTube downloads repaired: {}', text)
        if restart:
            return  # _keep / the restart sends its own message
        self.emit(
            'ytdlp',
            'YouTube downloads repaired',
            f'The test passes again after Downtify {text}. Songs that '
            'failed meanwhile: use Retry failed in the Queue.',
        )
        try:
            self.on_repaired()
        except Exception:
            logger.opt(exception=True).debug('yt-dlp: on_repaired failed')

    def _not_repaired(self, tried: list[str], hint: str) -> None:
        text = ' | '.join(tried)
        self._update(repair={'at': _now(), 'ok': False, 'text': text})
        logger.warning('YouTube downloads could not be repaired: {}', text)
        self.emit(
            'ytdlp',
            'YouTube downloads still failing',
            f'Downtify tried: {text}. {hint}'.strip(),
        )

    # -- restarting -------------------------------------------------------

    def maybe_restart(self, now: Optional[float] = None) -> bool:
        """Restart when a different yt-dlp is waiting and nothing runs -
        or, while YouTube downloads keep failing, once no long job (other
        than downloads, which carry on after it) runs."""

        if self._restarting or self._busy:
            return False
        state = self.load()
        if not state['enabled'] or not state['auto_restart']:
            return False
        if not self.restart_pending(state):
            self._failing_since = None
            return False
        try:
            idle = self.is_idle()
        except Exception:
            logger.opt(exception=True).debug('yt-dlp update: idle check')
            idle = False
        if not idle:
            idle = self._failing_restart_ok(now)
        if not idle:
            return False
        self._restarting = True
        logger.info(
            'Restarting Downtify to use yt-dlp {}',
            state['active'] or 'from the image',
        )
        if not self.restart():
            self._restarting = False
            return False
        return True

    def _failing_restart_ok(self, now: Optional[float]) -> bool:
        try:
            failing = self.is_failing()
        except Exception:
            failing = False
        if not failing:
            self._failing_since = None
            return False
        now = time.monotonic() if now is None else now
        if self._failing_since is None:
            self._failing_since = now
        try:
            return bool(self.restart_while_failing(now - self._failing_since))
        except Exception:
            logger.opt(exception=True).debug('yt-dlp update: restart check')
            return False

    def restart_now(self) -> bool:
        self._restarting = True
        if not self.restart():
            self._restarting = False
            return False
        return True


async def ytdlp_update_loop(updater: YtdlpUpdater) -> None:
    """Background task: check PyPI daily (repair within two hours while
    YouTube downloads keep failing) and restart onto a tested version."""

    try:
        await asyncio.to_thread(updater.after_boot)
    except Exception:
        logger.exception('yt-dlp update: start-up note failed')
    await asyncio.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            if updater.check_due():
                await asyncio.to_thread(updater.check_now)
            updater.maybe_restart()
        except Exception:
            logger.exception('Unexpected error in yt-dlp update loop')
        await asyncio.sleep(TICK_SECONDS)
