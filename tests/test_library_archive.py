"""Tests for the Library page's "Download selected" ZIP stream."""

from __future__ import annotations

import asyncio
import gc
import io
import shutil
import subprocess
import zipfile
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

import pytest
from mutagen.mp3 import MP3
from starlette.requests import ClientDisconnect
from starlette.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.library import archive as library_archive
from downtify.library.archive import (
    ArchiveResponse,
    ArchiveSelection,
    ArchiveTicketStore,
    archive_filename,
    stream_library_zip,
)
from downtify.services import state as app_state
from downtify.web import app as web_app
from downtify.web.routes import files as files_routes


def _zip_from(entries: list[tuple[str, Path]]) -> zipfile.ZipFile:
    data = b''.join(stream_library_zip(entries))
    return zipfile.ZipFile(io.BytesIO(data))


def test_stream_library_zip_keeps_paths_and_contents(tmp_path: Path) -> None:
    flat = tmp_path / 'Artist - Song.mp3'
    flat.write_bytes(b'flat audio')
    nested = tmp_path / 'My Playlist' / 'Artist - Other.mp3'
    nested.parent.mkdir()
    nested.write_bytes(b'nested audio')

    archive = _zip_from([
        ('Artist - Song.mp3', flat),
        ('My Playlist/Artist - Other.mp3', nested),
    ])

    # Folders survive the round trip, so an extracted selection looks
    # like the library it came from.
    assert archive.namelist() == [
        'Artist - Song.mp3',
        'My Playlist/Artist - Other.mp3',
    ]
    assert archive.read('My Playlist/Artist - Other.mp3') == b'nested audio'
    assert archive.testzip() is None


def test_stream_library_zip_stores_without_compressing(tmp_path: Path) -> None:
    track = tmp_path / 'Artist - Song.flac'
    track.write_bytes(b'\x00' * 4096)

    archive = _zip_from([('Artist - Song.flac', track)])

    info = archive.getinfo('Artist - Song.flac')
    assert info.compress_type == zipfile.ZIP_STORED
    assert info.file_size == 4096
    assert info.extract_version == 20
    assert info.extra == b''


@pytest.mark.parametrize('size', [1023, 1024, 1025])
def test_stream_library_zip_supports_zip64_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: int
) -> None:
    # Exercise the real ZIP64 boundary without allocating a 2 GiB file.
    monkeypatch.setattr(zipfile, 'ZIP64_LIMIT', 1024)
    name = 'My Playlist/Artist - Long.wav'
    track = tmp_path / 'long.wav'
    content = b'x' * size
    track.write_bytes(content)
    following = tmp_path / 'following.mp3'
    following.write_bytes(b'next track')

    with _zip_from([(name, track), ('following.mp3', following)]) as archive:
        assert archive.namelist() == [name, 'following.mp3']
        assert archive.read(name) == content
        assert archive.getinfo(name).file_size == size
        assert archive.getinfo(name).compress_type == zipfile.ZIP_STORED
        assert archive.getinfo(name).extract_version == 45
        assert archive.read('following.mp3') == b'next track'
        assert archive.testzip() is None


def test_stream_library_zip_streams_zip64_before_reading_next_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(zipfile, 'ZIP64_LIMIT', 1024)
    track = tmp_path / 'long.wav'
    content = b'x' * (1024 * 1024)
    track.write_bytes(content)
    following = tmp_path / 'following.mp3'
    entries = stream_library_zip([
        ('long.wav', track),
        ('following.mp3', following),
    ])

    first = next(entries)
    # This file is created only after the first chunk reaches the client.
    following.write_bytes(b'next track')
    chunks = [first, *entries]

    assert len(chunks) > 1
    assert len(first) < len(content)
    with zipfile.ZipFile(io.BytesIO(b''.join(chunks))) as archive:
        assert archive.read('long.wav') == content
        assert archive.getinfo('long.wav').extract_version == 45
        assert archive.read('following.mp3') == b'next track'
        assert archive.testzip() is None


def test_stream_library_zip_yields_chunks_before_finishing(
    tmp_path: Path,
) -> None:
    # The response is streamed: a large file must not be buffered whole
    # before the first byte reaches the client.
    big = tmp_path / 'Artist - Long.wav'
    big.write_bytes(b'x' * (1024 * 1024))

    chunks = list(stream_library_zip([('Artist - Long.wav', big)]))

    assert len(chunks) > 1
    assert zipfile.ZipFile(io.BytesIO(b''.join(chunks))).testzip() is None


def test_stream_library_zip_skips_missing_files(tmp_path: Path) -> None:
    present = tmp_path / 'Artist - Song.mp3'
    present.write_bytes(b'audio')
    gone = tmp_path / 'Artist - Deleted.mp3'

    archive = _zip_from([
        ('Artist - Deleted.mp3', gone),
        ('Artist - Song.mp3', present),
    ])

    # A file deleted between selecting and downloading must not break
    # the archive for the rest of the selection.
    assert archive.namelist() == ['Artist - Song.mp3']


def test_archive_filename_is_timestamped() -> None:
    moment = datetime(2026, 9, 15, 20, 58, 1, tzinfo=timezone.utc)
    assert archive_filename(moment) == 'downtify-library-20260915-205801.zip'


def test_archive_ticket_is_single_use(tmp_path: Path) -> None:
    store = ArchiveTicketStore()
    entries = [('Artist - Song.mp3', tmp_path / 'Artist - Song.mp3')]

    token = store.create(entries)

    assert store.pop(token) == ArchiveSelection(entries)
    assert store.pop(token) is None


def test_archive_ticket_expires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(library_archive.time, 'monotonic', lambda: 1000.0)
    store = ArchiveTicketStore(ttl_seconds=60)
    token = store.create([('Artist - Song.mp3', tmp_path / 'x.mp3')])

    monkeypatch.setattr(library_archive.time, 'monotonic', lambda: 1061.0)
    assert store.pop(token) is None


def test_archive_tickets_are_independent(tmp_path: Path) -> None:
    store = ArchiveTicketStore()
    first = store.create([('a.mp3', tmp_path / 'a.mp3')])
    second = store.create([('b.mp3', tmp_path / 'b.mp3')])

    assert first != second
    assert store.pop(second).entries == [('b.mp3', tmp_path / 'b.mp3')]
    assert store.pop(first).entries == [('a.mp3', tmp_path / 'a.mp3')]


@pytest.mark.parametrize('spec_version', ['2.3', '2.4'])
def test_a_cancelled_download_is_closed_at_once(spec_version: str) -> None:
    # Python would only get to it at its next garbage collection, and the
    # converted copies would wait on the disk until then.
    closed: list[bool] = []

    def songs() -> Iterator[bytes]:
        try:
            while True:
                yield b'chunk'
        finally:
            closed.append(True)

    async def download() -> None:
        gone = asyncio.Event()

        async def receive() -> dict:
            await gone.wait()
            return {'type': 'http.disconnect'}

        async def send(message: dict) -> None:
            if message['type'] == 'http.response.body':
                gone.set()
                if spec_version == '2.4':
                    raise OSError('the browser is gone')
            await asyncio.sleep(0)

        scope = {'type': 'http', 'asgi': {'spec_version': spec_version}}
        try:
            await ArchiveResponse(songs())(scope, receive, send)
        except ClientDisconnect:
            pass

    gc.disable()
    try:
        asyncio.run(download())
        assert closed == [True]
    finally:
        gc.enable()


# ── the endpoint ──────────────────────────────────────────────────────


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>', encoding='utf-8')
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
        'library_sync',
        'metadata_cache',
        'track_index',
    ):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name, None)
        )
    app = TestClient(web_app.build_app(), base_url='http://testserver')
    app.downloads = downloads
    app.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    return app


def _sine(path: Path, codec: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            shutil.which('ffmpeg'),
            '-nostdin',
            '-v',
            'error',
            '-f',
            'lavfi',
            '-i',
            'sine=frequency=440:duration=1',
            '-c:a',
            codec,
            str(path),
        ],
        check=True,
    )


def _download(client: TestClient, body: dict) -> zipfile.ZipFile:
    prepared = client.post('/api/library/archive', json=body)
    assert prepared.status_code == 200, prepared.text
    answer = client.get(f'/api/library/archive/{prepared.json()["token"]}')
    assert answer.status_code == 200
    return zipfile.ZipFile(io.BytesIO(answer.content))


def test_the_original_files_are_the_default(client: TestClient) -> None:
    (client.downloads / 'Song.opus').write_bytes(b'opus audio')

    archive = _download(client, {'files': ['Song.opus']})

    assert archive.namelist() == ['Song.opus']
    assert archive.read('Song.opus') == b'opus audio'


@pytest.mark.skipif(shutil.which('ffmpeg') is None, reason='needs ffmpeg')
def test_a_zip_can_hold_mp3s_instead(
    client: TestClient, tmp_path: Path
) -> None:
    _sine(client.downloads / 'Gojira' / 'Silvera.opus', 'libopus')
    _sine(client.downloads / 'Gojira' / 'Stranded.mp3', 'libmp3lame')
    original = (client.downloads / 'Gojira' / 'Stranded.mp3').read_bytes()

    archive = _download(
        client,
        {
            'files': ['Gojira/Silvera.opus', 'Gojira/Stranded.mp3'],
            'format': 'mp3',
            'bitrate': 192,
        },
    )

    assert archive.namelist() == ['Gojira/Silvera.mp3', 'Gojira/Stranded.mp3']
    assert archive.read('Gojira/Stranded.mp3') == original
    converted = tmp_path / 'converted.mp3'
    converted.write_bytes(archive.read('Gojira/Silvera.mp3'))
    assert MP3(str(converted)).info.bitrate == 192000
    assert sorted(p.name for p in client.downloads.rglob('*.*')) == [
        'Silvera.opus',
        'Stranded.mp3',
    ]


@pytest.mark.parametrize(
    'choice',
    [{'format': 'wav'}, {'format': 'mp3', 'bitrate': 500}],
)
def test_other_formats_are_refused(client: TestClient, choice: dict) -> None:
    (client.downloads / 'Song.opus').write_bytes(b'opus audio')

    answer = client.post(
        '/api/library/archive', json={'files': ['Song.opus'], **choice}
    )

    assert answer.status_code == 400


def test_mp3s_need_ffmpeg(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    (client.downloads / 'Song.opus').write_bytes(b'opus audio')
    monkeypatch.setattr(files_routes, 'ffmpeg', lambda: None)

    answer = client.post(
        '/api/library/archive', json={'files': ['Song.opus'], 'format': 'mp3'}
    )

    assert answer.status_code == 501
