"""Retrying YouTube's transient "The page needs to be reloaded" answer.

yt-dlp raises it as a final DownloadError, but the same video downloads
fine a few seconds later, so the download is retried with fresh options.
"""

from __future__ import annotations

import pytest
from yt_dlp.utils import DownloadError

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import Downloader

RELOAD = 'ERROR: [youtube] abcdefghijk: The page needs to be reloaded.'
URL = 'https://music.youtube.com/watch?v=abcdefghijk'


@pytest.fixture
def sleeps(monkeypatch):
    waited: list[float] = []
    monkeypatch.setattr(downloader_mod.time, 'sleep', waited.append)
    return waited


def _loader(tmp_path, monkeypatch, outcomes):
    """A Downloader whose yt-dlp run raises / returns *outcomes* in
    turn, recording the options each run got."""

    loader = Downloader(tmp_path / 'library')
    runs: list[dict] = []

    def run(url, ydl_opts, *args, **kwargs):
        runs.append(ydl_opts)
        outcome = outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(loader, '_run_ytdlp', run)
    return loader, runs


def _run(loader, tmp_path):
    return loader._run_readable(
        URL,
        {'format': 'bestaudio/best'},
        lambda: {'format': 'bestaudio/best', 'fresh': True},
        ('mp3', '192'),
        tmp_path,
    )


def test_a_page_reload_is_retried_until_the_download_works(
    tmp_path, monkeypatch, sleeps
):
    done = object()
    loader, runs = _loader(
        tmp_path,
        monkeypatch,
        [DownloadError(RELOAD), DownloadError(RELOAD), done],
    )

    assert _run(loader, tmp_path) is done
    assert len(runs) == 3
    assert all(opts.get('fresh') for opts in runs[1:])


def test_the_wait_grows_with_each_retry(tmp_path, monkeypatch, sleeps):
    loader, _ = _loader(
        tmp_path,
        monkeypatch,
        [DownloadError(RELOAD), DownloadError(RELOAD), object()],
    )

    _run(loader, tmp_path)

    base = downloader_mod._PAGE_RELOAD_BACKOFF_SECONDS
    assert sleeps == [base, base * 2]


def test_a_page_reload_that_persists_still_fails(
    tmp_path, monkeypatch, sleeps
):
    tries = downloader_mod._PAGE_RELOAD_RETRIES + 1
    loader, runs = _loader(
        tmp_path, monkeypatch, [DownloadError(RELOAD)] * tries
    )

    with pytest.raises(DownloadError, match='page needs to be reloaded'):
        _run(loader, tmp_path)
    assert len(runs) == tries


def test_other_download_errors_are_not_retried(tmp_path, monkeypatch, sleeps):
    loader, runs = _loader(
        tmp_path,
        monkeypatch,
        [DownloadError('ERROR: [youtube] abcdefghijk: Video unavailable')],
    )

    with pytest.raises(DownloadError, match='Video unavailable'):
        _run(loader, tmp_path)
    assert len(runs) == 1
    assert sleeps == []
