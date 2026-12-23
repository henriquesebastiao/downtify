"""The metrics themselves: what is counted, the two switches and the
page ``GET /metrics`` serves (``downtify/core/metrics.py``)."""

from __future__ import annotations

import pytest

from downtify import __version__
from downtify.core import metrics


def value(name: str, **labels: str) -> float:
    return metrics.REGISTRY.get_sample_value(name, labels) or 0.0


def test_a_finished_download_is_counted_timed_and_sized():
    labels = {'outcome': 'completed', 'provider': 'youtube-music'}
    count = value('downtify_downloads_total', **labels)
    timed = value('downtify_download_duration_seconds_count', **labels)
    seconds = value('downtify_download_duration_seconds_sum', **labels)
    size = value('downtify_downloaded_bytes_total', provider='youtube-music')

    metrics.record_download(
        'completed', provider='youtube-music', size=4_000_000, seconds=12.5
    )

    assert value('downtify_downloads_total', **labels) == count + 1
    assert (
        value('downtify_download_duration_seconds_count', **labels)
        == timed + 1
    )
    assert value(
        'downtify_download_duration_seconds_sum', **labels
    ) == pytest.approx(seconds + 12.5)
    assert (
        value('downtify_downloaded_bytes_total', provider='youtube-music')
        == size + 4_000_000
    )


def test_a_download_without_a_duration_is_only_counted():
    labels = {'outcome': 'skipped', 'provider': ''}
    count = value('downtify_downloads_total', **labels)
    timed = value('downtify_download_duration_seconds_count', **labels)

    metrics.record_download('skipped')

    assert value('downtify_downloads_total', **labels) == count + 1
    assert value('downtify_download_duration_seconds_count', **labels) == timed


def test_a_stage_is_timed_and_keeps_the_result():
    timed = value(
        'downtify_download_stage_duration_seconds_count', stage='tag'
    )

    @metrics.stage('tag')
    def tag(name: str, *, loud: bool = False) -> str:
        return name.upper() if loud else name

    assert tag('song', loud=True) == 'SONG'
    assert (
        value('downtify_download_stage_duration_seconds_count', stage='tag')
        == timed + 1
    )


def test_a_stage_that_raises_is_timed_too():
    timed = value(
        'downtify_download_stage_duration_seconds_count', stage='fetch'
    )

    @metrics.stage('fetch')
    def fetch() -> None:
        raise ValueError('no audio')

    with pytest.raises(ValueError, match='no audio'):
        fetch()
    assert (
        value('downtify_download_stage_duration_seconds_count', stage='fetch')
        == timed + 1
    )


@pytest.mark.parametrize(
    ('raw', 'on'),
    [
        ('', False),
        ('0', False),
        ('false', False),
        ('no', False),
        ('1', True),
        ('true', True),
        ('TRUE', True),
        ('yes', True),
        ('on', True),
        (' true ', True),
    ],
)
def test_the_switch_reads_the_environment(monkeypatch, raw, on):
    monkeypatch.setenv('DOWNTIFY_METRICS', raw)

    assert metrics.enabled() is on


def test_metrics_are_off_when_nothing_is_set(monkeypatch):
    monkeypatch.delenv('DOWNTIFY_METRICS', raising=False)

    assert metrics.enabled() is False


def test_without_a_token_every_scrape_is_let_in(monkeypatch):
    monkeypatch.delenv('DOWNTIFY_METRICS_TOKEN', raising=False)

    assert metrics.authorized('') is True


@pytest.mark.parametrize(
    ('header', 'ok'),
    [
        ('Bearer s3cret-token', True),
        ('bearer s3cret-token', True),
        ('Bearer  s3cret-token ', True),
        ('Bearer wrong', False),
        ('', False),
        ('s3cret-token', False),
        ('Basic s3cret-token', False),
        ('Bearer s3crét-tokén', False),
    ],
)
def test_a_token_must_match(monkeypatch, header, ok):
    monkeypatch.setenv('DOWNTIFY_METRICS_TOKEN', 's3cret-token')

    assert metrics.authorized(header) is ok


def test_the_page_is_prometheus_text():
    metrics.record_download('failed', seconds=1.0)

    body, content_type = metrics.render()

    text = body.decode()
    assert content_type.startswith('text/plain')
    assert '# TYPE downtify_downloads_total counter' in text
    assert 'downtify_downloads_total{outcome="failed",provider=""}' in text
    assert f'downtify_build_info{{version="{__version__}"}} 1.0' in text
    assert '_created' not in text


@pytest.mark.parametrize('seconds', [float('nan'), float('inf')])
def test_a_duration_that_is_no_number_is_not_observed(seconds):
    labels = {'outcome': 'completed', 'provider': 'slskd'}
    timed = value('downtify_download_duration_seconds_count', **labels)

    metrics.record_download('completed', provider='slskd', seconds=seconds)

    assert value('downtify_download_duration_seconds_count', **labels) == timed


def test_a_failed_download_is_counted_by_reason():
    bot = value('downtify_download_failures_total', reason='bot_check')
    other = value('downtify_download_failures_total', reason='other')

    metrics.record_download('failed', seconds=2.0, failure='bot_check')

    assert (
        value('downtify_download_failures_total', reason='bot_check')
        == bot + 1
    )
    assert value('downtify_download_failures_total', reason='other') == other


def test_a_download_that_did_not_fail_counts_no_failure():
    def failures() -> float:
        return sum(
            sample.value
            for family in metrics.REGISTRY.collect()
            for sample in family.samples
            if sample.name == 'downtify_download_failures_total'
        )

    before = failures()

    metrics.record_download('completed', provider='youtube', seconds=2.0)

    assert failures() == before


def test_an_slskd_miss_is_counted_by_reason():
    before = value('downtify_slskd_misses_total', reason='no_results')

    metrics.record_slskd_miss('no_results')

    assert (
        value('downtify_slskd_misses_total', reason='no_results') == before + 1
    )


def test_the_library_scan_is_unknown_until_one_is_noted(monkeypatch):
    monkeypatch.setattr(metrics, '_library_scan', None)
    assert metrics.library_scanned_at() is None

    metrics.note_library_scan(now=1_800_000_000.0)

    assert metrics.library_scanned_at() == 1_800_000_000.0


def test_uptime_counts_from_the_start(monkeypatch):
    monkeypatch.setattr(metrics, 'STARTED', 1_800_000_000.0)

    assert metrics.uptime(now=1_800_000_090.0) == 90.0


def test_a_token_with_letters_beyond_ascii_lets_its_header_in(monkeypatch):
    monkeypatch.setenv('DOWNTIFY_METRICS_TOKEN', 'schlüssel')
    # The web server hands a header over as its bytes read as Latin-1.
    sent_as_utf8 = 'Bearer ' + 'schlüssel'.encode().decode('latin-1')

    assert metrics.authorized(sent_as_utf8) is True
    assert metrics.authorized('Bearer schlüssel') is True
    assert metrics.authorized('Bearer schlussel') is False


def test_a_token_that_is_no_text_does_not_break_the_check(monkeypatch):
    # Bytes that are no UTF-8 reach Python as lone surrogates.
    monkeypatch.setenv('DOWNTIFY_METRICS_TOKEN', 'ab\udcff')

    assert metrics.authorized('Bearer wrong') is False
    assert metrics.authorized('Bearer ab\xff') is True
