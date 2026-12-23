"""Downloads in the metrics: how long one took, how it ended, and the
time each of its stages took - offline, nothing is really downloaded."""

from __future__ import annotations

import time

import pytest

from downtify.core import metrics
from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import Downloader
from downtify.services import downloads as download_service
from downtify.services import state as app_state

SONG = {
    'source': 'youtube',
    'song_id': 'vid',
    'name': 'Thunderstruck',
    'artists': ['AC/DC'],
    # With both of these, download() doesn't look the video up first.
    'album_name': 'The Razors Edge',
    'cover_url': 'https://img.test/c.jpg',
}
FILE = 'AC-DC - Thunderstruck.mp3'
#: How long the pretend download takes.
WORK_SECONDS = 0.05


def value(name: str, **labels: str) -> float:
    return metrics.REGISTRY.get_sample_value(name, labels) or 0.0


def staged(stage: str) -> float:
    return value('downtify_download_stage_duration_seconds_count', stage=stage)


@pytest.fixture
def downloader(tmp_path, monkeypatch):
    dl = Downloader(tmp_path)
    monkeypatch.setattr(
        downloader_mod, 'enrich_from_match', lambda song, match: song
    )
    return dl


@pytest.fixture
def outcomes(downloader):
    """What the outcome hook heard: ``(song, outcome, filename)``."""

    heard: list[tuple] = []
    downloader.on_outcome = lambda *told: heard.append(told)
    return heard


# ── How long a download took ────────────────────────────────────────────


def test_the_outcome_hook_learns_how_long_the_download_took(
    downloader, outcomes, monkeypatch
):
    def fetch_and_tag(self, *args):
        time.sleep(WORK_SECONDS)
        return FILE

    monkeypatch.setattr(Downloader, '_fetch_and_tag', fetch_and_tag)

    assert downloader.download(SONG) == FILE

    [(song, outcome, filename)] = outcomes
    assert (outcome, filename) == ('completed', FILE)
    assert WORK_SECONDS <= song['download_seconds'] < WORK_SECONDS + 5


def test_a_failed_download_is_timed_too(downloader, outcomes, monkeypatch):
    def fetch_and_tag(self, *args):
        time.sleep(WORK_SECONDS)
        raise RuntimeError('no audio')

    monkeypatch.setattr(Downloader, '_fetch_and_tag', fetch_and_tag)

    with pytest.raises(RuntimeError, match='no audio'):
        downloader.download(SONG)

    [(song, outcome, filename)] = outcomes
    assert (outcome, filename) == ('failed', '')
    assert WORK_SECONDS <= song['download_seconds'] < WORK_SECONDS + 5


def test_the_song_itself_is_not_given_a_duration(
    downloader, outcomes, monkeypatch
):
    monkeypatch.setattr(Downloader, '_fetch_and_tag', lambda self, *a: FILE)
    song = dict(SONG)

    downloader.download(song)

    assert 'download_seconds' not in song


# ── The stages ──────────────────────────────────────────────────────────


def test_looking_for_a_source_is_timed(tmp_path, monkeypatch):
    dl = Downloader(
        tmp_path, audio_format='mp3', audio_providers=['youtube-music']
    )
    monkeypatch.setattr(
        downloader_mod,
        'find_match',
        lambda song: ('yt123', {'name': song.get('name')}),
    )
    before = staged('search')

    video_id, _match, provider, _local = dl._resolve_source(
        {'name': 'Track', 'artists': ['Artist']}, None
    )

    assert (video_id, provider) == ('yt123', 'youtube-music')
    assert staged('search') == before + 1


def test_fetching_the_audio_is_timed_even_when_it_fails(tmp_path, monkeypatch):
    class _NoYoutube:
        def __init__(self, params):
            raise RuntimeError('no network in tests')

    monkeypatch.setattr(downloader_mod.yt_dlp, 'YoutubeDL', _NoYoutube)
    before = staged('fetch')

    with pytest.raises(RuntimeError):
        Downloader(tmp_path).fetch_audio('vid', tmp_path, 'Song', song=SONG)

    assert staged('fetch') == before + 1


def test_tagging_is_timed(tmp_path, monkeypatch):
    tagged: list = []
    monkeypatch.setattr(
        downloader_mod,
        'embed_metadata',
        lambda path, song, **options: tagged.append(path),
    )
    path = tmp_path / FILE
    path.write_bytes(b'not really audio')
    found = downloader_mod._LookupResults(None, None, None)
    before = staged('tag')

    assert Downloader(tmp_path)._tag_file(
        path, tmp_path, SONG, found, save_album_cover=False
    )

    assert tagged == [path]
    assert staged('tag') == before + 1


# ── Recording the outcome ───────────────────────────────────────────────


@pytest.fixture
def no_log(monkeypatch):
    """A server that keeps no download log: the metrics still count."""

    monkeypatch.setattr(app_state.state, 'download_log', None)


def test_recording_an_outcome_feeds_the_metrics(no_log, monkeypatch, tmp_path):
    new_file = tmp_path / 'x.mp3'
    new_file.write_bytes(b'7 bytes')
    monkeypatch.setattr(
        download_service, 'resolve_library_file', lambda name, ctx: new_file
    )
    labels = {'outcome': 'completed', 'provider': 'youtube'}
    count = value('downtify_downloads_total', **labels)
    timed = value('downtify_download_duration_seconds_count', **labels)
    seconds = value('downtify_download_duration_seconds_sum', **labels)
    size = value('downtify_downloaded_bytes_total', provider='youtube')

    download_service.record_download_outcome(
        {'name': 'x', 'download_provider': 'youtube', 'download_seconds': 3.0},
        'completed',
        'x.mp3',
    )

    assert value('downtify_downloads_total', **labels) == count + 1
    assert (
        value('downtify_download_duration_seconds_count', **labels)
        == timed + 1
    )
    assert value(
        'downtify_download_duration_seconds_sum', **labels
    ) == pytest.approx(seconds + 3.0)
    assert (
        value('downtify_downloaded_bytes_total', provider='youtube')
        == size + 7
    )


def test_a_failed_download_names_no_provider(no_log):
    labels = {'outcome': 'failed', 'provider': ''}
    count = value('downtify_downloads_total', **labels)

    download_service.record_download_outcome(
        {'name': 'x', 'download_provider': 'slskd', 'download_seconds': 1.0},
        'failed',
    )

    assert value('downtify_downloads_total', **labels) == count + 1


def test_a_song_the_queue_skips_is_counted_without_a_duration(no_log):
    labels = {'outcome': 'skipped', 'provider': ''}
    count = value('downtify_downloads_total', **labels)
    timed = value('downtify_download_duration_seconds_count', **labels)

    download_service.record_download_outcome({'name': 'x'}, 'skipped', 'x.mp3')

    assert value('downtify_downloads_total', **labels) == count + 1
    assert value('downtify_download_duration_seconds_count', **labels) == timed


def test_a_file_that_cannot_be_sized_is_still_counted(no_log, monkeypatch):
    def broken(name, ctx):
        raise OSError('the disk is gone')

    monkeypatch.setattr(download_service, 'resolve_library_file', broken)
    labels = {'outcome': 'completed', 'provider': 'youtube'}
    count = value('downtify_downloads_total', **labels)

    download_service.record_download_outcome(
        {'name': 'x', 'download_provider': 'youtube'}, 'completed', 'x.mp3'
    )

    assert value('downtify_downloads_total', **labels) == count + 1


# ── Why a download failed ───────────────────────────────────────────────


def _ytdlp(message: str) -> Exception:
    return downloader_mod.yt_dlp.utils.DownloadError(message)


@pytest.mark.parametrize(
    ('exc', 'reason'),
    [
        (downloader_mod.NoAudioMatchError('nothing found'), 'no_match'),
        (downloader_mod.TrackTooLongError('an hour long'), 'too_long'),
        (
            _ytdlp(
                "ERROR: [youtube] vid: Sign in to confirm you're not a bot."
            ),
            'bot_check',
        ),
        (_ytdlp('ERROR: [youtube] vid: Private video'), 'unavailable'),
        (_ytdlp('ERROR: unable to download: timed out'), 'network'),
        (
            _ytdlp('ERROR: [youtube] vid: Requested format is not available'),
            'youtube',
        ),
        (OSError('No space left on device'), 'other'),
        # Sounds like the network, but is not yt-dlp speaking.
        (TimeoutError('slskd timed out'), 'other'),
    ],
)
def test_a_failure_is_put_under_a_reason(exc, reason):
    assert downloader_mod.failure_reason(exc) == reason
    assert reason in downloader_mod.FAILURE_REASONS


def test_a_reworded_error_keeps_the_reason_of_its_cause():
    cause = _ytdlp("Sign in to confirm you're not a bot")
    reworded = RuntimeError('"Thunderstruck" could not be downloaded')
    reworded.__cause__ = cause

    assert downloader_mod.failure_reason(reworded) == 'bot_check'


def test_the_outcome_hook_learns_why_a_download_failed(
    downloader, outcomes, monkeypatch
):
    def fetch_and_tag(self, *args):
        raise downloader_mod.NoAudioMatchError('nothing found')

    monkeypatch.setattr(Downloader, '_fetch_and_tag', fetch_and_tag)

    with pytest.raises(downloader_mod.NoAudioMatchError):
        downloader.download(SONG)

    [(song, outcome, _filename)] = outcomes
    assert (outcome, song['failure_reason']) == ('failed', 'no_match')


def failures(reason: str) -> float:
    return value('downtify_download_failures_total', reason=reason)


def test_a_failed_download_is_counted_under_its_reason(no_log):
    before = failures('bot_check')

    download_service.record_download_outcome(
        {'name': 'x', 'failure_reason': 'bot_check'}, 'failed'
    )

    assert failures('bot_check') == before + 1


@pytest.mark.parametrize('song', [{'name': 'x'}, {'failure_reason': 'x' * 9}])
def test_a_failure_without_a_known_reason_is_other(no_log, song):
    before = failures('other')

    download_service.record_download_outcome(song, 'failed')

    assert failures('other') == before + 1
    assert failures('x' * 9) == 0


def test_a_download_that_worked_counts_no_failure(no_log, monkeypatch):
    monkeypatch.setattr(
        download_service, 'resolve_library_file', lambda name, ctx: None
    )
    before = failures('bot_check')

    download_service.record_download_outcome(
        {'name': 'x', 'failure_reason': 'bot_check'}, 'completed', 'x.mp3'
    )

    assert failures('bot_check') == before


# ── slskd had nothing ───────────────────────────────────────────────────


def misses(reason: str) -> float:
    return value('downtify_slskd_misses_total', reason=reason)


@pytest.fixture
def no_miss_store(no_log, monkeypatch):
    monkeypatch.setattr(app_state.state, 'slskd_misses', None)
    monkeypatch.setattr(
        download_service, 'resolve_library_file', lambda name, ctx: None
    )


def _missed(reason: str, provider: str = 'youtube') -> dict:
    return {
        'name': 'x',
        'download_provider': provider,
        'slskd_miss': {'reason': reason, 'detail': ''},
    }


def test_an_slskd_miss_is_counted_by_reason(no_miss_store):
    before = misses('no_results')

    download_service.record_download_outcome(
        _missed('no_results'), 'completed', 'x.mp3'
    )

    assert misses('no_results') == before + 1


def test_a_miss_for_a_reason_slskd_does_not_name_is_unknown(no_miss_store):
    before = misses('unknown')

    download_service.record_download_outcome(_missed('made-up'), 'failed')

    assert misses('unknown') == before + 1
    assert misses('made-up') == 0


def test_a_song_slskd_delivered_is_no_miss(no_miss_store):
    before = misses('no_results')

    download_service.record_download_outcome(
        _missed('no_results', provider='slskd'), 'completed', 'x.mp3'
    )

    assert misses('no_results') == before


# ── Counters start at zero ──────────────────────────────────────────────
# Prometheus only sees an increase between two samples: a series that
# first shows up at 1 hides the very failure someone is looking for.


@pytest.mark.parametrize('reason', downloader_mod.FAILURE_REASONS)
def test_every_failure_reason_is_on_the_page_from_the_start(reason):
    assert (
        metrics.REGISTRY.get_sample_value(
            'downtify_download_failures_total', {'reason': reason}
        )
        is not None
    )


@pytest.mark.parametrize('reason', ['no_results', 'timeout', 'unknown'])
def test_every_slskd_miss_reason_is_on_the_page_from_the_start(reason):
    assert (
        metrics.REGISTRY.get_sample_value(
            'downtify_slskd_misses_total', {'reason': reason}
        )
        is not None
    )


@pytest.mark.parametrize('outcome', ['failed', 'skipped'])
def test_downloads_that_name_no_provider_start_at_zero(outcome):
    assert (
        metrics.REGISTRY.get_sample_value(
            'downtify_downloads_total', {'outcome': outcome, 'provider': ''}
        )
        is not None
    )


@pytest.mark.parametrize('provider', downloader_mod.AUDIO_PROVIDERS)
def test_every_source_starts_at_zero(provider):
    get = metrics.REGISTRY.get_sample_value
    labels = {'outcome': 'completed', 'provider': provider}

    assert get('downtify_downloads_total', labels) is not None
    assert get('downtify_download_duration_seconds_count', labels) is not None
    assert (
        get('downtify_downloaded_bytes_total', {'provider': provider})
        is not None
    )


@pytest.mark.parametrize('outcome', ['failed', 'skipped'])
def test_the_time_of_downloads_without_a_source_starts_at_zero(outcome):
    assert (
        metrics.REGISTRY.get_sample_value(
            'downtify_download_duration_seconds_count',
            {'outcome': outcome, 'provider': ''},
        )
        is not None
    )


# ── A duration only the downloader may give ─────────────────────────────


def test_a_song_the_queue_already_had_never_carries_a_duration(no_log):
    """The queue hands the client's own song over: a number it put
    there must not end up in the sum."""

    labels = {'outcome': 'skipped', 'provider': ''}
    count = value('downtify_downloads_total', **labels)
    timed = value('downtify_download_duration_seconds_count', **labels)
    total = value('downtify_download_duration_seconds_sum', **labels)

    download_service.record_queue_skip(
        {'name': 'x', 'download_seconds': 1e300}, 'x.mp3'
    )

    assert value('downtify_downloads_total', **labels) == count + 1
    assert value('downtify_download_duration_seconds_count', **labels) == timed
    assert value('downtify_download_duration_seconds_sum', **labels) == total


def test_the_downloader_passes_on_no_duration_it_did_not_measure(
    downloader, outcomes
):
    downloader_mod._ATTEMPTS.started = None

    downloader._report_outcome({**SONG, 'download_seconds': 1e300}, 'skipped')

    [(song, _outcome, _filename)] = outcomes
    assert song['download_seconds'] is None
