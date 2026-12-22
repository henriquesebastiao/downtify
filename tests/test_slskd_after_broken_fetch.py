"""A YouTube or SoundCloud download that breaks goes back to the files
slskd kept as backup (``Downloader._fetch_or_slskd``)."""

from __future__ import annotations

import errno

import pytest

from downtify.downloads import downloader as dl
from downtify.downloads.downloader import Downloader, source_attempts
from downtify.sources.quality_ladder import DEFAULT_LADDER

SONG = {
    'song_id': 's1',
    'name': 'Track',
    'artists': ['Artist'],
    'album_name': 'Album',
}
#: A Poor file: a backup band of the default ladder.
POOR = {'username': 'u', 'filename': 'a.mp3', 'bitRate': 128}
EMPTY = 'ERROR: The downloaded file is empty'


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Download the song, YouTube failing with *error*: the slskd steps
    that ran and what was saved."""

    def start(
        error,
        *,
        rows=(POOR,),
        arrives=True,
        providers=('slskd', 'youtube-music'),
        overwrite=True,
    ):
        steps: list[str] = []
        saved: list[tuple] = []

        def slskd(song, settings, progress_cb=None, **kwargs):
            step = kwargs.get('step', 'main')
            steps.append(step)
            if step == 'main':
                kwargs['pool'].add(list(rows))
                return None
            if isinstance(arrives, Exception):
                raise arrives
            return tmp_path / 'poor.mp3' if arrives else None

        def fetch(self, *args):
            raise error

        def finalize(self, song, local, provider, *args):
            saved.append((local.name, provider))
            return 'Track.mp3', local

        monkeypatch.setattr(dl, 'download_from_slskd', slskd)
        monkeypatch.setattr(dl, 'find_match', lambda song: ('vid', {}))
        monkeypatch.setattr(
            dl.spotify_mod, 'enrich_track_from_spotify_if_sparse', lambda s: s
        )
        monkeypatch.setattr(
            dl.deezer_mod, 'enrich_track_from_deezer_if_sparse', lambda s: s
        )
        monkeypatch.setattr(Downloader, '_fetch_and_tag', fetch)
        monkeypatch.setattr(Downloader, '_finalize_local_source', finalize)
        downloader = Downloader(
            tmp_path / 'music',
            audio_format='mp3',
            audio_providers=list(providers),
            slskd_settings={'enabled': True, 'ladder': dict(DEFAULT_LADDER)},
        )
        downloader.overwrite_existing_files = overwrite
        done: list[str] = []
        downloader.on_downloaded = lambda song, name: done.append(
            song['download_provider']
        )
        try:
            result = downloader.download(dict(SONG))
        except Exception as exc:
            result = exc
        return result, steps, saved, done

    return start


@pytest.mark.parametrize('overwrite', [True, False])
@pytest.mark.parametrize(
    'message', [EMPTY, 'ERROR: [youtube] vid: Video unavailable']
)
def test_a_broken_download_takes_the_backup_file(run, message, overwrite):
    result, steps, saved, done = run(
        RuntimeError(message), overwrite=overwrite
    )
    assert result == 'Track.mp3'
    assert steps == ['main', 'backup']
    assert saved == [('poor.mp3', 'slskd')]
    assert done == ['slskd']


@pytest.mark.parametrize(
    'error',
    [
        RuntimeError("Sign in to confirm you're not a bot"),
        RuntimeError('HTTP Error 429: Too Many Requests'),
        RuntimeError('The read operation timed out'),
        RuntimeError('ERROR: [Errno 28] No space left on device'),
        OSError(errno.ENOSPC, 'disk full'),
    ],
)
def test_an_error_that_passes_takes_no_lesser_file(run, error):
    result, steps, saved, _ = run(error)
    assert result is error
    assert (steps, saved) == (['main'], [])


@pytest.mark.parametrize(
    'case',
    [
        {'rows': ()},
        {'arrives': False},
        {'arrives': RuntimeError('slskd went away')},
        {'providers': ('youtube-music', 'slskd')},
    ],
)
def test_without_a_backup_file_the_first_error_stands(run, case):
    error = RuntimeError(EMPTY)
    result, _, saved, done = run(error, **case)
    assert result is error
    assert (saved, done) == ([], [])


def test_the_failed_tab_lists_each_try_once(run):
    result, *_ = run(RuntimeError(EMPTY), arrives=False)
    assert [(a['provider'], a['result']) for a in source_attempts(result)] == [
        ('slskd', 'nothing'),
        ('youtube-music', 'failed'),
        ('slskd', 'nothing'),
    ]
