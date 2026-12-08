"""``GET /cover?size=``: grids and lists ask for a small, cached copy.

A Library grid showed every album at ~250 px from the full embedded
picture (~640 px, ~1.6 MB decoded each): scrolling 3,700 albums held
~2.4 GB in the browser.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest
from mutagen.id3 import APIC, ID3, TIT2
from starlette.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.services import state as app_state
from downtify.tagging import cover_thumbs
from downtify.tagging.cover_thumbs import CoverThumbs
from downtify.web import app as web_app

FULL = b'\xff\xd8\xff\xe0' + b'full-size-cover' * 100
SMALL = b'\xff\xd8\xff\xe0small'


def _tagged_mp3(path: Path, cover: bytes = FULL) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'\x00' * 1024)
    tags = ID3()
    tags.add(TIT2(encoding=3, text='Roads'))
    tags.add(APIC(encoding=3, mime='image/jpeg', type=3, data=cover))
    tags.save(str(path))
    return path


@pytest.fixture
def client(tmp_path, monkeypatch):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>')
    downloads = tmp_path / 'downloads'
    data = tmp_path / 'data'
    downloads.mkdir()
    data.mkdir()
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', downloads)
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', data)
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    for name in (
        'auth',
        'activity',
        'identity',
        'downloader',
        'settings',
        'cover_thumbs',
        'cover_cache',
        'metadata_cache',
        'track_index',
        'playlist_catalog',
    ):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name, None)
        )
    monkeypatch.setattr(
        CoverThumbs, '_scale', lambda _self, _data, _size: SMALL
    )
    app = web_app.build_app()
    web_app._open_library_stores(data / 'downtify_monitor.db')
    test_client = TestClient(app)
    test_client.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    _tagged_mp3(downloads / 'Portishead - Roads.mp3')
    return test_client


def test_a_sized_cover_is_the_scaled_copy(client):
    small = client.get('/cover', params={'file': 'Portishead - Roads.mp3'})
    sized = client.get(
        '/cover', params={'file': 'Portishead - Roads.mp3', 'size': '300'}
    )

    assert small.status_code == 200
    assert small.content == FULL
    assert sized.status_code == 200
    assert sized.content == SMALL
    assert sized.headers['content-type'] == 'image/jpeg'
    assert sized.headers['etag'].endswith('-300"')
    assert 'max-age' in sized.headers['cache-control']


def test_an_odd_size_rounds_up_and_a_huge_one_is_full_size(client):
    up = client.get(
        '/cover', params={'file': 'Portishead - Roads.mp3', 'size': '120'}
    )
    huge = client.get(
        '/cover', params={'file': 'Portishead - Roads.mp3', 'size': '5000'}
    )

    assert up.headers['etag'].endswith('-150"')
    assert huge.content == FULL


def test_a_sized_cover_of_an_unknown_file_is_404(client):
    missing = client.get('/cover', params={'file': 'nope.mp3', 'size': '150'})
    assert missing.status_code == 404


def test_sized_covers_do_not_leak_between_album_directories(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    covers = (FULL[:-1] + b'A', FULL[:-1] + b'B')
    names = ('Album A/Intro.mp3', 'Album B/Intro.mp3')
    paths = [
        _tagged_mp3(tmp_path / 'downloads' / name, cover)
        for name, cover in zip(names, covers)
    ]
    for path in paths:
        os.utime(path, ns=(1_700_000_000_000_000_000,) * 2)
    assert paths[0].stat().st_size == paths[1].stat().st_size
    assert paths[0].stat().st_mtime_ns == paths[1].stat().st_mtime_ns
    monkeypatch.setattr(
        CoverThumbs, '_scale', lambda _self, data, _size: SMALL + data[-1:]
    )

    first = client.get('/cover', params={'file': names[0], 'size': '300'})
    second = client.get('/cover', params={'file': names[1], 'size': '300'})

    assert first.status_code == second.status_code == 200
    assert first.content == SMALL + b'A'
    assert second.content == SMALL + b'B'
    assert first.headers['etag'] != second.headers['etag']
    assert (
        client.get('/cover', params={'file': names[0], 'size': '300'}).content
        == first.content
    )


def test_scaling_runs_a_bounded_number_of_ffmpeg_at_once(
    tmp_path, monkeypatch
):
    """A first scroll through a big library asks for thousands of
    thumbnails at once; only a few ffmpeg processes may run together."""

    thumbs = CoverThumbs(tmp_path / 'thumbs', ffmpeg='ffmpeg')
    running = 0
    peak = 0
    lock = threading.Lock()

    def slow_ffmpeg(_self, _data, _size):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1

        class Done:
            returncode = 0
            stdout = SMALL

        return Done()

    monkeypatch.setattr(CoverThumbs, '_run_ffmpeg', slow_ffmpeg)
    workers = [
        threading.Thread(target=thumbs._scale, args=(FULL, 150))
        for _ in range(cover_thumbs.MAX_PARALLEL_SCALES * 3)
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()

    assert peak == cover_thumbs.MAX_PARALLEL_SCALES


def test_a_cover_only_in_the_cover_cache_falls_back_to_full_size(
    client, tmp_path
):
    """Read-only extra folders keep their covers in the cover cache only:
    there is nothing embedded to scale, so a sized request still gets
    the picture (full size) instead of a 404."""

    bare = tmp_path / 'downloads' / 'Bare.mp3'
    bare.write_bytes(b'\x00' * 2048)
    app_state.state.cover_cache.store('Bare.mp3', bare, FULL, 'image/jpeg')

    sized = client.get('/cover', params={'file': 'Bare.mp3', 'size': '150'})

    assert sized.status_code == 200
    assert sized.content == FULL
