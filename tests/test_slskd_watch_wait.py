"""A watch's songs wait for slskd before YouTube is asked
(``downtify/monitor/slskd_wait.py``)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import (
    Downloader,
    NoAudioMatchError,
    WaitingForSlskdError,
)
from downtify.monitor import core as monitor
from downtify.monitor import retry_backoff, slskd_wait
from downtify.services import settings as app_settings
from tests.test_artist_watch_duplicates import (
    CHANNEL_ID,
    _album,
    _FakeDownloader,
    _patch,
    _track,
)
from tests.test_watch_history import TRACK_A, _song, _watch

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
DAYS = timedelta(days=1)
SETTINGS = {
    'generate_m3u': False,
    'audio_providers': ['slskd', 'youtube-music', 'youtube'],
    'slskd': {'enabled': True, 'watch_wait_days': 3},
}


@pytest.fixture(autouse=True)
def _never_started_over():
    retry_backoff.set_started_over(None)
    yield
    retry_backoff.set_started_over(None)


# -- the setting --------------------------------------------------------


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [(None, 0), ('', 0), (0, 0), ('3', 3), (-1, 0), (400, 30), ('x', 0)],
)
def test_the_setting_is_whole_days_and_off_by_default(raw, expected):
    saved = app_settings.effective_slskd_settings({
        'slskd': {} if raw is None else {'watch_wait_days': raw}
    })
    assert saved['watch_wait_days'] == expected


@pytest.mark.parametrize(
    ('order', 'enabled', 'days'),
    [
        (['slskd', 'youtube-music'], True, 3),
        (['deemix', 'slskd', 'soundcloud'], True, 3),
        (['slskd', 'youtube-music'], False, 0),
        (['youtube-music', 'slskd'], True, 0),
        (['slskd'], True, 0),
        (['slskd', 'deemix'], True, 0),
        (['youtube-music'], True, 0),
    ],
)
def test_songs_only_wait_where_slskd_comes_first(order, enabled, days):
    settings = {
        'audio_providers': order,
        'slskd': {'enabled': enabled, 'watch_wait_days': 3},
    }
    assert slskd_wait.span(settings) == days * DAYS


def test_the_wait_ends_that_many_days_after_the_first_failure():
    until = NOW + 3 * DAYS
    assert slskd_wait.wait_until(None, 3 * DAYS, NOW) == until
    first = (NOW - 2 * DAYS).isoformat()
    assert slskd_wait.wait_until(first, 3 * DAYS, NOW) == NOW + DAYS
    first = (NOW - 3 * DAYS).isoformat()
    assert slskd_wait.wait_until(first, 3 * DAYS, NOW) is None
    assert slskd_wait.wait_until(None, timedelta(0), NOW) is None


# -- when it is tried again ---------------------------------------------


@pytest.mark.parametrize(
    ('failing_for', 'wait'),
    [
        (timedelta(0), timedelta(hours=12)),
        (timedelta(days=2), timedelta(hours=12)),
        # The next try is at the end of the wait, with every source.
        (timedelta(days=2, hours=20), timedelta(hours=4)),
        # Over: as any failing song (a quarter of the time failing).
        (timedelta(days=4), timedelta(days=1)),
    ],
)
def test_a_waiting_song_is_tried_twice_a_day(failing_for, wait):
    first = (NOW - failing_for).isoformat()
    found = retry_backoff.next_try(first, NOW.isoformat(), slskd_span=3 * DAYS)
    assert found == NOW + wait


# -- the downloader -----------------------------------------------------


def _downloader(monkeypatch, tmp_path, providers) -> tuple[Downloader, list]:
    asked: list[str] = []

    def nothing(name, answer=None):
        def ask(*args, **kwargs):
            asked.append(name)
            return answer

        return ask

    monkeypatch.setattr(
        downloader_mod, 'download_from_slskd', nothing('slskd')
    )
    monkeypatch.setattr(
        downloader_mod, 'download_from_deemix', nothing('deemix')
    )
    monkeypatch.setattr(
        downloader_mod, 'find_match', nothing('youtube-music', (None, None))
    )
    monkeypatch.setattr(
        downloader_mod, 'find_match_soundcloud', nothing('soundcloud')
    )
    downloader = Downloader(
        download_dir=tmp_path,
        audio_providers=providers,
        slskd_settings={'enabled': True},
        deemix_settings={'enabled': True},
    )
    return downloader, asked


def _waiting() -> dict:
    return {
        'name': 'Track',
        'artists': ['Artist'],
        slskd_wait.WAIT_KEY: '2026-12-24T12:00:00+00:00',
    }


def test_a_waiting_song_asks_no_youtube_or_soundcloud(monkeypatch, tmp_path):
    downloader, asked = _downloader(
        monkeypatch,
        tmp_path,
        ['slskd', 'youtube-music', 'soundcloud', 'deemix'],
    )
    with pytest.raises(WaitingForSlskdError, match='2026-12-24'):
        downloader._resolve_source(_waiting(), None)
    # Deemix isn't what the song waits to avoid.
    assert asked == ['slskd', 'deemix']
    assert issubclass(WaitingForSlskdError, NoAudioMatchError)


def test_a_song_that_does_not_wait_asks_every_source(monkeypatch, tmp_path):
    downloader, asked = _downloader(
        monkeypatch, tmp_path, ['slskd', 'youtube-music']
    )
    song = _waiting()
    del song[slskd_wait.WAIT_KEY]
    assert downloader._resolve_source(song, None) == (None, None, None, None)
    assert asked == ['slskd', 'youtube-music']


def test_sources_before_slskd_are_asked_as_always(monkeypatch, tmp_path):
    downloader, asked = _downloader(
        monkeypatch, tmp_path, ['soundcloud', 'slskd', 'youtube-music']
    )
    with pytest.raises(WaitingForSlskdError):
        downloader._resolve_source(_waiting(), None)
    assert asked == ['soundcloud', 'slskd']


def test_slskd_turned_off_meanwhile_holds_nothing(monkeypatch, tmp_path):
    downloader, asked = _downloader(
        monkeypatch, tmp_path, ['slskd', 'youtube-music']
    )
    downloader.slskd_settings = {'enabled': False}
    downloader._resolve_source(_waiting(), None)
    assert asked == ['youtube-music']


# -- the watches --------------------------------------------------------


class _Soulseek(_FakeDownloader):
    """Has nothing on slskd; anything goes once the song may use the
    other sources."""

    slskd_settings: dict = {}
    overwrite_existing_files = True

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.until: list[str | None] = []

    def download(self, song, progress_cb=None, subdir=None):
        until = song.get(slskd_wait.WAIT_KEY)
        self.until.append(until)
        if until:
            raise WaitingForSlskdError('Not on Soulseek yet')
        return super().download(song, progress_cb, subdir)


def _age(db, by: timedelta) -> None:
    """Every failure happened *by* earlier."""

    with db.history._connect() as conn:
        for row in conn.execute(
            'SELECT track_id, first_failed_at, last_failed_at '
            'FROM watch_failures'
        ).fetchall():
            conn.execute(
                'UPDATE watch_failures SET first_failed_at = ?, '
                'last_failed_at = ? WHERE track_id = ?',
                (
                    *(
                        (datetime.fromisoformat(row[k]) - by).isoformat()
                        for k in ('first_failed_at', 'last_failed_at')
                    ),
                    row['track_id'],
                ),
            )


def _check(kind, db, downloader, settings):
    [watch] = db.list_playlists()

    async def scenario():
        async def broadcast(_message):
            return None

        return await kind(
            watch,
            db,
            downloader,
            broadcast,
            asyncio.get_running_loop(),
            settings,
        )

    return asyncio.run(scenario())


def _three_checks(kind, db, downloader):
    """Now, an hour later, and once the three days are over."""

    assert _check(kind, db, downloader, SETTINGS) == 0
    assert len(downloader.until) == 1
    _age(db, timedelta(hours=1))
    assert _check(kind, db, downloader, SETTINGS) == 0
    assert len(downloader.until) == 1
    _age(db, 3 * DAYS)
    assert _check(kind, db, downloader, SETTINGS) == 1
    first, second = downloader.until
    assert first is not None
    assert second is None


def test_a_playlist_watch_waits_and_then_uses_every_source(
    monkeypatch, tmp_path
):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    _watch(db)
    song = {**_song(TRACK_A, 'Alpha'), 'album_name': 'A', 'track_number': 1}
    monkeypatch.setattr(
        monitor.spotify, 'playlist_tracks_from_id', lambda _id: [dict(song)]
    )
    monkeypatch.setattr(monitor.spotify, 'track_from_id', lambda _id: {})
    _three_checks(monitor.check_playlist, db, _Soulseek(tmp_path / 'music'))
    [watch] = db.list_playlists()
    assert db.history.failures(watch.id) == []


def test_an_artist_watch_waits_and_then_uses_every_source(
    monkeypatch, tmp_path
):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    db.add_playlist(CHANNEL_ID, 'Drake', 'url', 60, monitor.KIND_ARTIST)
    album = _album('MPREb_1', 'Single')
    track = _track('s1', 'Single', album['name'], 1, duration=200)
    _patch(monkeypatch, [album], {'MPREb_1': [track]})
    downloader = _Soulseek(tmp_path / 'music')
    _three_checks(monitor.check_artist, db, downloader)


def test_without_the_setting_nothing_waits(monkeypatch, tmp_path):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    db.add_playlist(CHANNEL_ID, 'Drake', 'url', 60, monitor.KIND_ARTIST)
    album = _album('MPREb_1', 'Single')
    track = _track('s1', 'Single', album['name'], 1, duration=200)
    _patch(monkeypatch, [album], {'MPREb_1': [track]})
    downloader = _Soulseek(tmp_path / 'music')
    settings = {**SETTINGS, 'slskd': {'enabled': True}}
    assert _check(monitor.check_artist, db, downloader, settings) == 1
    assert downloader.until == [None]


def test_an_unreadable_failure_list_makes_no_song_wait():
    class Broken:
        @staticmethod
        def failures(playlist_id):
            raise RuntimeError('locked')

    waits = slskd_wait.WatchWait(SETTINGS, Broken(), 1)
    song = {'song_id': 'a'}
    assert waits.mark(song) is song
