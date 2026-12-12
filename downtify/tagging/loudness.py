"""Read-only loudness measurement and a durable, CPU-bounded analysis queue."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from downtify.core.db.config import Dialect
from downtify.core.db.core import Database, as_database
from downtify.core.db.errors import DatabaseError
from downtify.library.catalog import LibraryContext, resolve_library_file

ALGORITHM_VERSION = 1
TARGET_LUFS = -18.0
MAX_GAIN_DB = 12.0
PEAK_CEILING_DBTP = -1.0
#: The longest one file's measurement may take.
MEASURE_TIMEOUT_SECONDS = 1800
_DEMUXERS = {
    '.mp3': 'mp3',
    '.flac': 'flac',
    '.wav': 'wav',
    '.ogg': 'ogg',
    '.opus': 'ogg',
    '.m4a': 'mov',
    '.m4b': 'mov',
    '.mp4': 'mov',
    '.aac': 'aac',
    '.aif': 'aiff',
    '.aiff': 'aiff',
    '.wma': 'asf',
    '.mka': 'matroska',
    '.alac': 'mov',
}


def normalization_gain(integrated: float, true_peak: float) -> float:
    """A constant track gain, capped by both amplification and true peak."""
    if not math.isfinite(integrated) or not math.isfinite(true_peak):
        return 0.0
    if not -120 <= integrated <= 20 or not -160 <= true_peak <= 20:
        raise ValueError('Invalid loudness measurement')
    return min(
        MAX_GAIN_DB, TARGET_LUFS - integrated, PEAK_CEILING_DBTP - true_peak
    )


def file_signature(path: Path) -> str:
    stat = path.stat()
    identity = (
        stat.st_size,
        stat.st_mtime_ns,
        stat.st_dev,
        stat.st_ino,
        ALGORITHM_VERSION,
    )
    return hashlib.sha256(repr(identity).encode()).hexdigest()


def file_etag(stat: os.stat_result) -> str:
    """The ETag Starlette's ``FileResponse`` sends for a file with ``stat``.

    The apps download the original through ``FileResponse`` and compare
    this to the header they got, to know the measurement is of their copy.
    """
    etag = hashlib.md5(
        f'{stat.st_mtime}-{stat.st_size}'.encode(), usedforsecurity=False
    ).hexdigest()
    return f'"{etag}"'


def analysis_workers() -> int:
    """Respect the container quota and leave a fixed upper bound for library IO."""
    capacity = float(os.cpu_count() or 1)
    try:
        capacity = min(capacity, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        pass
    try:
        quota, period = (
            Path('/sys/fs/cgroup/cpu.max').read_text(encoding='utf-8').split()
        )
        if quota != 'max':
            capacity = min(capacity, float(quota) / float(period))
    except (OSError, ValueError, ZeroDivisionError):
        try:
            quota = float(
                Path('/sys/fs/cgroup/cpu/cpu.cfs_quota_us').read_text(
                    encoding='utf-8'
                )
            )
            period = float(
                Path('/sys/fs/cgroup/cpu/cpu.cfs_period_us').read_text(
                    encoding='utf-8'
                )
            )
            if quota > 0:
                capacity = min(capacity, quota / period)
        except (OSError, ValueError, ZeroDivisionError):
            pass
    return max(1, min(2, int(capacity)))


def measurement_command(path: Path) -> list[str]:
    """The FFmpeg command that measures *path*; ``ValueError`` when FFmpeg
    or a demuxer for its format is missing."""

    executable = shutil.which('ffmpeg')
    demuxer = _DEMUXERS.get(path.suffix.lower())
    if not executable or not demuxer:
        raise ValueError('FFmpeg or the audio format is unavailable')
    return [
        executable,
        '-hide_banner',
        '-nostdin',
        '-nostats',
        '-protocol_whitelist',
        'file,pipe',
        '-threads',
        '1',
        '-f',
        demuxer,
        '-i',
        str(path),
        '-map',
        '0:a:0',
        '-vn',
        '-filter_threads',
        '1',
        '-af',
        # Keep the existing true-peak sampling rate, without normalizing
        # an unused output. Padding only this discarded analysis stream
        # flushes the final partial block, including its last sample peak.
        'aresample=192000,apad=pad_dur=0.1,'
        'ebur128=peak=sample:metadata=1,'
        'ametadata=print:key=lavfi.r128.I,'
        'ametadata=print:key=lavfi.r128.sample_peak',
        '-f',
        'null',
        '-',
    ]


def start_measurement(command: list[str]) -> subprocess.Popen:
    """Start *command* at a low CPU priority, its report on stderr."""

    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    if hasattr(os, 'setpriority'):
        try:
            os.setpriority(os.PRIO_PROCESS, process.pid, 10)
        except OSError:
            pass
    return process


def parse_measurement(stderr: str) -> dict[str, Any]:
    """The loudness profile in FFmpeg's ``ebur128`` report *stderr*."""

    levels = re.findall(r'lavfi\.r128\.I=([^\r\n]+)', stderr)
    peaks = re.findall(r'lavfi\.r128\.sample_peak=([^\r\n]+)', stderr)
    summary = stderr.rsplit('Summary:', 1)[-1]
    final_peaks = re.findall(r'Peak:\s+([-+\w.]+)\s+dBFS', summary)
    if not levels or not peaks or not final_peaks:
        raise ValueError('Audio measurement unavailable')
    integrated = float(levels[-1])
    amplitude = max(float(value) for value in peaks)
    peak = max(
        20 * math.log10(amplitude) if amplitude > 0 else float('-inf'),
        # The summary rounds to 0.1 dB: take its conservative bound.
        max(float(value) for value in final_peaks) + 0.05,
    )
    if integrated <= -70:
        integrated = float('-inf')
    if not math.isfinite(integrated) or not math.isfinite(peak):
        return {
            'state': 'silent',
            'gain_db': 0.0,
            'algorithm_version': ALGORITHM_VERSION,
        }
    return {
        'state': 'ready',
        'gain_db': normalization_gain(integrated, peak),
        'integrated_lufs': integrated,
        'true_peak_dbtp': peak,
        'algorithm_version': ALGORITHM_VERSION,
    }


def measure_loudness(
    path: Path,
    *,
    spawn: Callable[[list[str]], subprocess.Popen] = start_measurement,
    release: Callable[[subprocess.Popen], None] | None = None,
) -> dict[str, Any]:
    """Measure *path* with FFmpeg (EBU R128) without changing it.

    ``{state: 'ready', gain_db, integrated_lufs, true_peak_dbtp,
    algorithm_version}``, or ``state: 'silent'`` when there is nothing
    loud enough to measure. ``ValueError`` when the file can't be
    measured. The player's analysis (:class:`LoudnessAnalyzer`) and the
    ReplayGain tags (:mod:`downtify.tagging.replaygain`) both come from here, so
    they agree. *spawn* starts the process and *release* is told when it
    is over, for a caller that keeps track of its processes.
    """

    process = spawn(measurement_command(path))
    try:
        _, stderr = process.communicate(timeout=MEASURE_TIMEOUT_SECONDS)
        if process.returncode:
            raise ValueError('Audio could not be analyzed')
        return parse_measurement(stderr)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise ValueError('Analysis timed out') from None
    finally:
        if release is not None:
            release(process)


class LoudnessAnalyzer:
    """No analysis starts on construction or after a restart."""

    def __init__(
        self,
        db_path: str | Path | Database,
        context: Callable[[], LibraryContext],
        *,
        workers: int | None = None,
    ) -> None:
        self.db = as_database(db_path, 'library')
        if isinstance(db_path, Database):
            self.path: str | None = str(self.db.path) if self.db.path else None
        else:
            self.path = str(db_path)
        self.context = context
        self._lock = threading.RLock()
        self._pause = threading.Event()
        self._closed = threading.Event()
        self._thread: threading.Thread | None = None
        self._processes: set[subprocess.Popen] = set()
        #: The latest run since the app started (None before the first):
        #: ``{id, active, done, failed, pending, total, stop_asked}``; the
        #: counts are filled in when it ends. For the notifications.
        self._run_info: dict[str, Any] | None = None
        self._workers = max(
            1, min(2, workers if workers is not None else analysis_workers())
        )
        self._init_db()

    def _init_db(self) -> None:
        # On PostgreSQL the library migrations already created these tables.
        with self.db.connect() as conn:
            if self.db.dialect is Dialect.SQLITE:
                conn.execute("""CREATE TABLE IF NOT EXISTS loudness_measurements (
                    file TEXT PRIMARY KEY, signature TEXT NOT NULL, profile TEXT NOT NULL)""")
                conn.execute("""CREATE TABLE IF NOT EXISTS loudness_jobs (
                    file TEXT PRIMARY KEY, position INTEGER NOT NULL, status TEXT NOT NULL)""")
                conn.execute(
                    'CREATE INDEX IF NOT EXISTS loudness_jobs_pending ON loudness_jobs(status, position)'
                )
            # A job left running by a crash starts over on every backend.
            conn.execute(
                "UPDATE loudness_jobs SET status='pending' WHERE status='running'"
            )

    def info(self, file: str, full_path: Path) -> dict[str, Any] | None:
        try:
            signature = file_signature(full_path)
        except OSError:
            return None
        with self.db.connect() as conn:
            row = conn.execute(
                'SELECT profile FROM loudness_measurements WHERE file=? AND signature=?',
                (file, signature),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def status(self) -> dict[str, Any]:
        with self.db.connect() as conn:
            counts = dict(
                conn.execute(
                    'SELECT status, COUNT(*) FROM loudness_jobs GROUP BY status'
                )
            )
        with self._lock:
            active = self._thread is not None and self._thread.is_alive()
        return {
            'active': active,
            'pause_requested': self._pause.is_set(),
            'paused': not active and bool(counts.get('pending', 0)),
            'total': sum(counts.values()),
            'done': counts.get('done', 0),
            'failed': counts.get('failed', 0),
            'pending': counts.get('pending', 0),
            'running': counts.get('running', 0),
            'workers': self._workers,
        }

    def start(self, files: list[str]) -> None:
        with self._lock:
            self._check_idle()
            with self.db.connect() as conn:
                conn.execute('DELETE FROM loudness_jobs')
                conn.executemany(
                    'INSERT INTO loudness_jobs (file, position, status) '
                    "VALUES (?, ?, 'pending') ON CONFLICT DO NOTHING",
                    [(file, index) for index, file in enumerate(files)],
                )
            self.resume()

    def _check_idle(self) -> None:
        if self._closed.is_set():
            raise ValueError('Analyzer is closed')
        if self._thread is not None and self._thread.is_alive():
            raise ValueError('An analysis is already running')

    def resume(self) -> None:
        with self._lock:
            self._check_idle()
            self._pause.clear()
            self._run_info = {
                'id': uuid.uuid4().hex[:12],
                'active': True,
                'stop_asked': False,
            }
            self._thread = threading.Thread(
                target=self._run, name='loudness-analysis', daemon=True
            )
            self._thread.start()

    def pause(self) -> None:
        # Finish the current file, preserving the rest of the queue.
        with self._lock:
            self._pause.set()

    def close(self) -> None:
        self._closed.set()
        self._pause.set()
        with self._lock:
            thread = self._thread
            for process in self._processes:
                if process.poll() is None:
                    process.terminate()
        if thread is not None:
            thread.join(timeout=5)

    def _measure(self, path: Path) -> dict[str, Any]:
        return measure_loudness(path, spawn=self._spawn, release=self._release)

    def _spawn(self, command: list[str]) -> subprocess.Popen:
        # Checked and registered under one lock: close() misses no process.
        with self._lock:
            if self._closed.is_set():
                raise ValueError('Analyzer is closed')
            process = start_measurement(command)
            self._processes.add(process)
            return process

    def _release(self, process: subprocess.Popen) -> None:
        with self._lock:
            self._processes.discard(process)

    def run_report(self) -> dict[str, Any] | None:
        """The latest run: ``None`` before the first; while it runs, the
        live counts (:meth:`status`); once it ended, the counts it ended
        with, without reading the database again."""

        with self._lock:
            info = dict(self._run_info) if self._run_info else None
        if info is None:
            return None
        if info['active']:
            status = self.status()
            info.update(
                active=status['active'],
                done=status['done'],
                failed=status['failed'],
                pending=status['pending'],
                total=status['total'],
                stop_asked=status['pause_requested'],
            )
        return info

    def _run(self) -> None:
        try:
            self._run_workers()
        finally:
            self._end_run()

    def _end_run(self) -> None:
        try:
            with self.db.connect() as conn:
                counts = dict(
                    conn.execute(
                        'SELECT status, COUNT(*) FROM loudness_jobs GROUP BY status'
                    )
                )
        except DatabaseError:
            counts = {}
        with self._lock:
            if self._run_info is None:
                return
            self._run_info.update(
                active=False,
                done=counts.get('done', 0),
                failed=counts.get('failed', 0),
                pending=counts.get('pending', 0) + counts.get('running', 0),
                total=sum(counts.values()),
                stop_asked=self._pause.is_set(),
            )

    def _run_workers(self) -> None:
        if self._workers == 1:
            self._drain()
            return
        threads = [
            threading.Thread(
                target=self._drain,
                name=f'loudness-worker-{index}',
                daemon=True,
            )
            for index in range(self._workers)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    def _drain(self) -> None:
        while not self._pause.is_set() and not self._closed.is_set():
            with self._lock:
                if self._pause.is_set() or self._closed.is_set():
                    return
                with self.db.connect() as conn:
                    row = conn.execute(
                        "SELECT file FROM loudness_jobs WHERE status='pending' ORDER BY position LIMIT 1"
                    ).fetchone()
                    if row is None:
                        return
                    file = row[0]
                    conn.execute(
                        "UPDATE loudness_jobs SET status='running' WHERE file=?",
                        (file,),
                    )
            result = 'failed'
            try:
                full = resolve_library_file(file, self.context())
                if full is None:
                    raise ValueError('File unavailable')
                before = file_signature(full)
                profile = self.info(file, full)
                if profile is None:
                    profile = self._measure(full)
                    if self._closed.is_set():
                        raise ValueError('Analyzer is closed')
                    if file_signature(full) != before:
                        raise ValueError('File changed during analysis')
                    stat = full.stat()
                    profile['fingerprint'] = before
                    profile['source_size'] = stat.st_size
                    profile['source_etag'] = file_etag(stat)
                    with self.db.connect() as conn:
                        conn.execute(
                            'INSERT INTO loudness_measurements VALUES (?, ?, ?) '
                            'ON CONFLICT(file) DO UPDATE SET signature=excluded.signature, profile=excluded.profile',
                            (
                                file,
                                before,
                                json.dumps(profile, allow_nan=False),
                            ),
                        )
                result = 'done'
            except (OSError, ValueError, KeyError, IndexError, DatabaseError):
                # Do not export FFmpeg stderr: tags and filenames can be private.
                if self._closed.is_set():
                    result = 'pending'
            finally:
                with self.db.connect() as conn:
                    conn.execute(
                        'UPDATE loudness_jobs SET status=? WHERE file=?',
                        (result, file),
                    )
