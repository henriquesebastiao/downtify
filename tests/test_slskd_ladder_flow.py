"""``download_from_slskd`` picks files with the quality ladder."""

from pathlib import Path
from typing import Any

import pytest

from downtify.sources import slskd
from downtify.sources.quality_ladder import DEFAULT_LADDER, normalize_ladder
from downtify.sources.slskd import _select_download_candidates

SONG = {'name': 'Light', 'artists': ['Tom Jung'], 'album_name': 'Light'}


def _row(
    name: str, bitrate: int, ext: str = 'mp3', user: str = 'peer'
) -> dict:
    return {
        'username': user,
        'filename': f'{name}.{ext}',
        'size': 1000,
        'bitRate': bitrate,
        'match_score': 9,
    }


def _ladder(**changes: Any) -> dict[str, Any]:
    return normalize_ladder({**DEFAULT_LADDER, **changes})


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Run one download; returns ``(result, enqueued rows, searches)``."""

    def runner(rank_per_query, settings_extra):
        enqueued: list[dict[str, Any]] = []
        searches: list[str] = []
        ranks = list(rank_per_query)

        class FakeClient:
            base_url = 'https://slskd.example'

            def __init__(self, settings=None):
                pass

            @staticmethod
            def configured() -> bool:
                return True

            @staticmethod
            def can_connect() -> bool:
                return True

            @staticmethod
            def server_state() -> None:
                return None

            @staticmethod
            def start_search(query: str) -> str:
                searches.append(query)
                return f'search-{len(searches)}'

            @staticmethod
            def wait_search_complete(*args, **kwargs) -> bool:
                return True

            @staticmethod
            def search_responses(search_id: str) -> list[dict[str, Any]]:
                return [
                    {
                        'username': 'peer',
                        'hasFreeUploadSlot': True,
                        'fileCount': 2,
                    }
                ]

            @staticmethod
            def delete_search(search_id: str) -> None:
                pass

            @staticmethod
            def enqueue_download(row: dict[str, Any]) -> bool:
                enqueued.append(row)
                return True

            @staticmethod
            def remote_download_directories() -> list[str]:
                return []

        def fake_rank(song, responses, settings=None, **kwargs):
            return list(ranks.pop(0) if len(ranks) > 1 else ranks[0])

        monkeypatch.setattr(slskd, 'SlskdClient', FakeClient)
        monkeypatch.setattr(slskd, '_rank_slskd_candidates', fake_rank)
        monkeypatch.setattr(
            slskd, '_search_roots', lambda settings, client: [tmp_path]
        )
        monkeypatch.setattr(
            slskd, '_wait_for_slskd_file', lambda *a, **k: None
        )
        settings = {
            'enabled': True,
            'base_url': 'https://slskd.example',
            'api_key': 'key',
            'output_dir': str(tmp_path),
            'source_dir': str(tmp_path),
            'leave_in_place': True,
            'download_attempts': 5,
            **settings_extra,
        }
        slskd.take_miss()
        result = slskd.download_from_slskd(SONG, settings)
        return result, enqueued, searches

    return runner


def test_normal_step_picks_high_before_mid_across_formats(run):
    mp3 = _row('a', 256, 'mp3', 'u1')
    m4a = _row('b', 320, 'm4a', 'u2')
    _, enqueued, _ = run([[mp3, m4a]], {'ladder': _ladder()})
    assert enqueued[0]['filename'] == 'b.m4a'
    assert enqueued[1]['filename'] == 'a.mp3'


def test_no_ladder_key_uses_legacy_picker(run):
    rows = [_row('a', 256, 'mp3', 'u1'), _row('b', 320, 'mp3', 'u2')]
    extra = {'extensions': ['mp3'], 'min_bitrate': 200}
    expected = _select_download_candidates(rows, extra)
    _, enqueued, _ = run([rows], extra)
    assert [r['filename'] for r in enqueued] == [
        r['filename'] for r in expected
    ]


def test_miss_detail_names_best_band(run):
    poor = _row('a', 128)
    result, enqueued, _ = run([[poor]], {'ladder': _ladder()})
    assert result is None
    assert enqueued == []
    miss = slskd.take_miss()
    assert miss['reason'] == 'quality_filtered'
    assert miss['detail'] == 'found only Poor'


def test_pool_spans_queries_and_stops_at_first_normal_hit(run):
    poor = _row('p', 128, user='u1')
    high = _row('h', 320, user='u2')
    # The second query finds the good file; the pool also holds the poor
    # one from the first, but only the normal step is tried.
    _, enqueued, searches = run([[poor], [poor, high]], {'ladder': _ladder()})
    assert [r['filename'] for r in enqueued] == ['h.mp3']
    assert len(searches) == 2


def test_empty_effective_ladder_reports_quality_filtered(run):
    rows = [_row('a', 320, 'ogg'), _row('b', 320, 'm4a')]
    extra = {
        'ladder': _ladder(formats=['m4a', 'ogg']),
        'avoid_formats': ['m4a', 'ogg'],
    }
    result, enqueued, _ = run([rows], extra)
    assert result is None
    assert enqueued == []
    assert slskd.take_miss()['reason'] == 'quality_filtered'


def test_maintenance_jobs_never_go_through_the_ladder_picker():
    """Upgrade YouTube, Low-bitrate and Replace audio rank and pick with
    their own rules; none calls ``download_from_slskd`` (so none can
    receive the Downloader's ladder)."""

    root = Path(slskd.__file__).resolve().parents[1]
    for rel in (
        'upgrade/youtube_upgrade.py',
        'upgrade/low_bitrate.py',
        'upgrade/audio_replace.py',
        'web/routes/low_bitrate.py',
    ):
        text = (root / rel).read_text(encoding='utf-8')
        assert 'download_from_slskd' not in text, rel
