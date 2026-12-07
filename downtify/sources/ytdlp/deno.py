"""A newer Deno for yt-dlp's YouTube challenge solver.

yt-dlp solves YouTube's JavaScript challenges with Deno. The Docker image
brings the Deno of its build day, and newer yt-dlp versions ask for a
newer one (``deno>=X`` in their ``deno`` extra). This module reads that
wish from a yt-dlp wheel, tells which Deno is in use, and installs a
newer one from PyPI's ``deno`` package (the official Python
redistribution of Deno's binaries): its wheel is checked against the
SHA-256 PyPI lists, only the ``deno`` program is taken out, into
``<data>/deno/<version>/``, and it must answer ``deno --version`` with
that version before it is used.

Deno's Linux build needs glibc. The Alpine-based Docker image brings
glibc in ``/usr/local/lib/glibc`` and points its own Deno there; a Deno
from PyPI doesn't know that folder, so there it runs as ``deno-bin``
behind a two-line ``deno`` launcher that shows it the way.
"""

from __future__ import annotations

import hashlib
import io
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

PYPI_URL = 'https://pypi.org/pypi/deno/json'
#: Folder under the data folder holding one sub-folder per version.
DENO_DIR = 'deno'
#: Largest wheel accepted (Deno's is about 42 MB).
MAX_WHEEL_BYTES = 120 * 1024 * 1024
REQUEST_TIMEOUT = 300
#: Where the Docker image keeps the glibc its Deno runs on.
IMAGE_GLIBC = Path('/usr/local/lib/glibc')
_LAUNCHER = (
    '#!/bin/sh\n'
    '# Deno from PyPI, run on the glibc the Docker image brings.\n'
    'export LD_LIBRARY_PATH={glibc}\n'
    'exec "$(dirname "$0")/deno-bin" "$@"\n'
)

_VERSION_RE = re.compile(r'^\d+\.\d+\.\d+$')
_WANTED_RE = re.compile(
    r'^Requires-Dist:\s*deno\s*>=\s*([0-9.]+)\s*;.*extra\s*==\s*["\']deno["\']',
    re.MULTILINE,
)


class DenoError(RuntimeError):
    """Installing a Deno failed; the message says why, in words."""


def version_tuple(value: Optional[str]) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in str(value).split('.'))
    except (TypeError, ValueError):
        return ()


def wanted_version(metadata: str) -> Optional[str]:
    """The lowest Deno a yt-dlp's ``METADATA`` asks for, if it says."""

    match = _WANTED_RE.search(metadata or '')
    return match.group(1) if match else None


def program_version(
    path: Optional[str], run: Callable[..., Any] = subprocess.run
) -> Optional[str]:
    """What ``<path> --version`` says, e.g. ``'2.9.8'``; ``None`` when it
    can't run."""

    if not path:
        return None
    try:
        proc = run(
            [path, '--version'],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r'^deno (\S+)', proc.stdout or '', re.MULTILINE)
    return match.group(1) if match else None


def image_deno() -> Optional[str]:
    """The Deno on ``PATH`` (the image's)."""

    return shutil.which('deno')


def _wheel_tag() -> Optional[str]:
    machine = platform.machine().lower()
    if sys.platform.startswith('linux'):
        if machine in {'x86_64', 'amd64'}:
            return 'manylinux_2_27_x86_64'
        if machine in {'aarch64', 'arm64'}:
            return 'manylinux_2_27_aarch64'
        return None
    if sys.platform == 'win32' and machine in {'amd64', 'x86_64'}:
        return 'win_amd64'
    if sys.platform == 'darwin':
        return (
            'macosx_11_0_arm64'
            if machine == 'arm64'
            else 'macosx_10_12_x86_64'
        )
    return None


def pick_wheel(release: dict[str, Any], tag: Optional[str]) -> dict[str, Any]:
    """PyPI's entry for the newest Deno wheel for this machine."""

    version = str((release.get('info') or {}).get('version') or '')
    if not _VERSION_RE.match(version):
        raise DenoError(f'PyPI named an unexpected Deno version {version!r}')
    if not tag:
        raise DenoError('There is no Deno build for this machine on PyPI')
    for entry in release.get('urls') or []:
        name = str(entry.get('filename') or '')
        sha = (entry.get('digests') or {}).get('sha256')
        if (
            entry.get('packagetype') == 'bdist_wheel'
            and name.endswith(f'-{tag}.whl')
            and not entry.get('yanked')
            and isinstance(sha, str)
            and len(sha) == 64
        ):
            return {
                'version': version,
                'url': entry.get('url'),
                'sha256': sha.lower(),
            }
    raise DenoError(f'PyPI has no Deno {version} build for this machine')


def _program_member(archive: zipfile.ZipFile, version: str) -> str:
    for name in (
        f'deno-{version}.data/scripts/deno',
        f'deno-{version}.data/scripts/deno.exe',
    ):
        if name in archive.namelist():
            return name
    raise DenoError('The Deno download holds no deno program')


def install(
    base: Path,
    *,
    http_get: Callable[..., Any],
    run: Callable[..., Any] = subprocess.run,
) -> dict[str, str]:
    """Install PyPI's newest Deno under *base*; ``{version, path}``.

    Blocking (it downloads about 42 MB). Nothing is kept unless the
    program answers with the version it should be.
    """

    resp = http_get(
        PYPI_URL,
        timeout=30,
        headers={'Accept': 'application/json'},
        follow_redirects=True,
    )
    resp.raise_for_status()
    wheel = pick_wheel(resp.json(), _wheel_tag())
    version = wheel['version']
    root = Path(base) / DENO_DIR
    final = root / version
    name = 'deno.exe' if sys.platform == 'win32' else 'deno'
    if program_version(str(final / name), run) == version:
        return {'version': version, 'path': str(final / name)}
    resp = http_get(
        wheel['url'], timeout=REQUEST_TIMEOUT, follow_redirects=True
    )
    resp.raise_for_status()
    data = resp.content
    if len(data) > MAX_WHEEL_BYTES:
        raise DenoError('The Deno download is far larger than expected')
    if hashlib.sha256(data).hexdigest() != wheel['sha256']:
        raise DenoError(
            'The Deno download did not match the checksum PyPI lists'
        )
    root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f'.new-{version}-', dir=root))
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            member = _program_member(archive, version)
            program = staging / name
            with archive.open(member) as src, program.open('wb') as out:
                shutil.copyfileobj(src, out)
        program.chmod(
            program.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        )
        answered = program_version(str(program), run)
        if answered != version and _use_image_glibc(program):
            answered = program_version(str(program), run)
        if answered != version:
            raise DenoError(
                f'The new Deno {version} does not run here'
                + (f' (it says {answered})' if answered else '')
            )
        if final.exists():
            shutil.rmtree(final)
        staging.replace(final)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return {'version': version, 'path': str(final / name)}


def _use_image_glibc(program: Path) -> bool:
    """Put *program* behind a launcher that finds the image's glibc;
    ``False`` when there is no such glibc here."""

    if sys.platform == 'win32' or not IMAGE_GLIBC.is_dir():
        return False
    program.replace(program.with_name('deno-bin'))
    program.write_text(_LAUNCHER.format(glibc=IMAGE_GLIBC), encoding='utf-8')
    program.chmod(0o755)
    return True


def prune(base: Path, keep: set[str]) -> None:
    """Remove saved Deno versions not in *keep* and left-over work
    folders."""

    root = Path(base) / DENO_DIR
    if not root.is_dir():
        return
    for child in root.iterdir():
        if not child.is_dir() or child.name in keep:
            continue
        if _VERSION_RE.match(child.name) or child.name.startswith('.new-'):
            shutil.rmtree(child, ignore_errors=True)


def remove_all(base: Path) -> None:
    shutil.rmtree(Path(base) / DENO_DIR, ignore_errors=True)
