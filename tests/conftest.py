from __future__ import annotations

import os
import uuid

import psycopg
import pytest
import requests

from downtify.core.db.core import Database
from downtify.core.db.migrations.runner import run_migrations
from downtify.downloads import downloader as downloader_mod
from downtify.downloads import music_video as music_video_mod
from downtify.library import name_index as library_name_index
from downtify.playlists import cover_upgrade
from downtify.playlists import names as playlist_names
from downtify.services import metrics as metrics_service
from downtify.sources import slskd as slskd_provider
from downtify.sources.ytdlp import cookie_refresh


@pytest.fixture(autouse=True)
def _offline_metadata_lookups(monkeypatch):
    """Keep tests off the network: ``Downloader.download()`` starts the
    iTunes genre, cover-art and ISRC lookups alongside yt-dlp, so even a
    test whose fake YoutubeDL aborts the download would otherwise fire
    real HTTP requests (and ``embed_metadata`` fetches the cover too).
    Tests that exercise these lookups override them with their own
    fakes."""

    monkeypatch.setattr(downloader_mod, '_fetch_itunes_genre', lambda s: '')
    monkeypatch.setattr(downloader_mod, '_download_cover', lambda url: None)
    monkeypatch.setattr(downloader_mod.isrc_mod, 'lookup', lambda song: None)
    # Every download below the cover size goal asks the cover sources for
    # a larger cover (downloader.cover_goal).
    monkeypatch.setattr(
        downloader_mod.cover_sources, '_source_url', lambda *a, **k: ''
    )


@pytest.fixture(autouse=True)
def _no_preview_frames(monkeypatch):
    """Keep tests off YouTube's image host: whether a music video is
    only a still image (``music_video.is_still_image``) is read from
    three preview frames fetched there. None to be had means "not a
    still image". Tests of the check install their own frames."""

    monkeypatch.setattr(music_video_mod, 'preview_frames', lambda video_id: [])


@pytest.fixture(autouse=True)
def _no_youtube_titles(monkeypatch):
    """Keep tests off YouTube: whether a search hit is a lyric video or
    an "official audio" upload is read from the video's own title
    (``music_video.youtube_title``). None to be had means "says nothing
    either way". Tests of the check install their own titles."""

    monkeypatch.setattr(music_video_mod, 'youtube_title', lambda video_id: '')


@pytest.fixture(autouse=True)
def _downloads_decode_cleanly(monkeypatch):
    """Fake YoutubeDLs write placeholder bytes, which the decode check
    (``verify_downloaded_audio``, on by default) would hand to ffmpeg:
    here every download decodes fine. Tests of the check install their
    own ``_decode_audio``."""

    monkeypatch.setattr(
        downloader_mod,
        '_decode_audio',
        lambda path: downloader_mod._DecodedAudio(None, None, 0),
    )


@pytest.fixture(autouse=True)
def _no_remembered_slskd_failures():
    """slskd candidates that failed are remembered process-wide
    (``slskd_provider.remember_failure``): each test starts with none."""

    slskd_provider.forget_failures()
    yield
    slskd_provider.forget_failures()


@pytest.fixture(autouse=True)
def _no_remembered_playlist_names():
    """Playlist names are remembered process-wide as they are fetched
    (``playlist_names.remember``): each test starts with none, so a name
    one test fetched never renames another test's watch."""

    playlist_names.forget_all()
    yield
    playlist_names.forget_all()


@pytest.fixture(autouse=True)
def _no_remembered_playlist_pictures():
    """Saved playlist pictures are remembered by path
    (``cover_upgrade.records``): each test starts with none, kept in
    memory only."""

    cover_upgrade.records.configure(None)
    yield
    cover_upgrade.records.configure(None)


@pytest.fixture(autouse=True)
def _no_remembered_library_names():
    """The library's file names are kept per folder for a minute
    (``library_name_index``): each test reads its folder afresh."""

    library_name_index.forget_all()
    yield
    library_name_index.forget_all()


@pytest.fixture(autouse=True)
def _no_background_metric_readings(monkeypatch):
    """The metrics page takes its slow readings (disks, library,
    watches, Maintenance, Wanted) on background threads
    (``downtify/services/metrics.py``). Started by one test, they would
    read whatever the next one has set up, so the shared collector
    starts none: a test of these readings builds its own."""

    monkeypatch.setattr(metrics_service.collector, 'spawn', lambda work: None)


@pytest.fixture(autouse=True)
def _offline_cookie_keepalive(monkeypatch):
    """An uploaded cookies.txt starts a keep-alive pass in the background
    (``downtify/sources/ytdlp/cookie_refresh.py``); without this it would call YouTube.
    Tests of the keep-alive install their own fake session."""

    def _refuse(*_args, **_kwargs):
        raise requests.ConnectionError('tests run offline')

    def _offline_session() -> requests.Session:
        session = requests.Session()
        session.request = _refuse
        return session

    monkeypatch.setattr(cookie_refresh, '_new_session', _offline_session)


@pytest.fixture(scope='session')
def pg_url():
    url = os.environ.get('TEST_DATABASE_URL')
    if not url:
        pytest.skip('TEST_DATABASE_URL not set')
    return url


@pytest.fixture
def pg_db(pg_url):
    """A migrated PostgreSQL ``Database`` in a schema unique to this test.

    The schema is dropped afterwards, with CASCADE, so no test sees another
    test's rows.
    """
    schema = f'sc_{uuid.uuid4().hex[:8]}'
    with psycopg.connect(pg_url, autocommit=True) as admin:
        admin.execute(f'create schema {schema}')
    database = Database.postgres(pg_url, search_path=schema, max_size=4)
    try:
        run_migrations(database)
        yield database
    finally:
        database.close()
        with psycopg.connect(pg_url, autocommit=True) as admin:
            admin.execute(f'drop schema if exists {schema} cascade')


@pytest.fixture
def sqlite_db(tmp_path):
    """A SQLite ``Database`` in a temporary file. Stores create their own
    tables on SQLite, so no migrations run here."""
    database = Database.sqlite(tmp_path / 'test.db')
    try:
        yield database
    finally:
        database.close()


@pytest.fixture(params=['sqlite', 'postgres'])
def backend_db(request):
    """Run a test once per backend. The postgres case skips unless
    ``TEST_DATABASE_URL`` is set."""
    fixture_name = {'sqlite': 'sqlite_db', 'postgres': 'pg_db'}[request.param]
    return request.getfixturevalue(fixture_name)
