from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.downloads.queue import PendingDownloads, queue_pause
from downtify.library import catalog_worker
from downtify.services import state as app_state
from downtify.web import app as web_app


def test_pause_is_restored_before_the_first_startup_monitor(
    monkeypatch, tmp_path
):
    data = tmp_path / 'data'
    downloads = tmp_path / 'downloads'
    data.mkdir()
    downloads.mkdir()
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>')
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    PendingDownloads(data / 'downtify_library.db').set_paused(True)
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', data)
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', downloads)
    monkeypatch.setattr(app_state, 'state', type(app_state.state)())
    # Real release clears Python's process-wide thread-pool exit hooks.
    # Replacing DOWNLOAD_EXECUTOR alone leaves earlier tests' workers alive
    # without the hook that wakes and joins them at interpreter shutdown.
    release = Mock()
    monkeypatch.setattr(app_state, 'release_thread_pools', release)
    monkeypatch.setattr(web_app, 'start_catalog_worker', lambda: None)
    monkeypatch.setattr(catalog_worker, 'stop_catalog_worker', lambda: None)
    monkeypatch.setattr(web_app, '_warm_library_listing', lambda: None)
    monkeypatch.setattr(web_app, 'discovery_enabled', lambda: False)
    monkeypatch.setattr(app_state, '_shutdown_done', False)
    monkeypatch.setenv('DOWNTIFY_DISABLE_AUTH', '1')
    observed = []
    reconcile_settings = []

    async def monitor_probe(*args, **kwargs):
        observed.append(queue_pause.paused)
        await asyncio.sleep(3600)

    async def idle_update_loop(*args, **kwargs):
        await asyncio.Event().wait()

    async def reconcile_probe(*args, **kwargs):
        reconcile_settings.append(kwargs.get('settings'))
        await asyncio.Event().wait()

    monkeypatch.setattr(web_app, 'update_check_loop', idle_update_loop)
    monkeypatch.setattr(web_app, 'monitor_loop', monitor_probe)
    monkeypatch.setattr(web_app, 'reconcile_loop', reconcile_probe)
    try:
        with TestClient(web_app.build_app()) as client:
            response = client.get('/api/queue/state')
            assert response.status_code == 200
            assert response.json()['paused']
            assert response.json()['global_pause_supported']
            assert response.json()['can_control']
            assert observed
            assert all(observed)
            assert reconcile_settings == [app_state.state.settings]
            assert reconcile_settings[0] is app_state.state.settings
        release.assert_called_once_with()
    finally:
        queue_pause.resume()


def test_startup_pause_allows_existing_download_workers_to_exit():
    # pytest's success summary is not enough: before the fix this child
    # returned 0 from pytest.main(), then hung joining an idle download
    # worker because the lifespan test had removed its exit hook.
    code = """
import pytest
from downtify.downloads.downloader import DOWNLOAD_EXECUTOR

DOWNLOAD_EXECUTOR.submit(lambda: None).result(timeout=5)
raise SystemExit(pytest.main([
    'tests/test_startup_pause.py::test_pause_is_restored_before_the_first_startup_monitor',
    '-q',
]))
"""
    result = subprocess.run(
        [sys.executable, '-c', code],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
