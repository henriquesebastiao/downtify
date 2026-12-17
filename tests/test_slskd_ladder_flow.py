"""``download_from_slskd`` picks files with the quality ladder."""

import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from downtify.sources import slskd
from downtify.sources.quality_ladder import DEFAULT_LADDER, normalize_ladder
from downtify.sources.slskd import _select_download_candidates
from downtify.upgrade import audio_quality
from downtify.upgrade.audio_quality import AudioQuality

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


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    """A clock for slskd only: ``clock.now`` moves when a test says so."""

    fake = _Clock()
    names = {n: getattr(time, n) for n in dir(time) if not n.startswith('_')}
    names.update(monotonic=fake.monotonic, sleep=fake.sleep)
    monkeypatch.setattr(slskd, 'time', SimpleNamespace(**names))
    return fake


def _arrives(tmp_path: Path):
    """A ``_wait_for_slskd_file`` whose every transfer arrives."""

    def wait_file(client, song, username, filename, *args, **kwargs):
        path = tmp_path / filename
        path.write_bytes(b'audio')
        return path

    return wait_file


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Run one download; returns ``(result, enqueued rows, searches)``."""

    def runner(  # noqa: PLR0913, PLR0917
        rank_per_query,
        settings_extra,
        *,
        song=None,
        wait_file=None,
        wait_search=None,
        responses_for=None,
        call=None,
    ):
        """*wait_file* stands in for ``_wait_for_slskd_file``,
        *wait_search(query, kwargs)* for the search wait,
        *responses_for(query)* for the peers that answered, and *call*
        holds extra keyword arguments for ``download_from_slskd``."""

        enqueued: list[dict[str, Any]] = []
        searches: list[str] = []
        deleted: list[str] = []
        waits: list[dict[str, Any]] = []
        ranks = list(rank_per_query)
        runner.deleted = deleted
        runner.waits = waits
        runner.searches = searches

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
            def wait_search_complete(search_id, *args, **kwargs) -> bool:
                waits.append(kwargs)
                if wait_search is not None:
                    query = searches[int(search_id.split('-')[1]) - 1]
                    return wait_search(query, kwargs)
                return True

            @staticmethod
            def search_responses(search_id: str) -> list[dict[str, Any]]:
                query = searches[int(search_id.split('-')[1]) - 1]
                if responses_for is not None and not responses_for(query):
                    return []
                return [
                    {
                        'username': 'peer',
                        'hasFreeUploadSlot': True,
                        'fileCount': 2,
                    }
                ]

            @staticmethod
            def delete_search(search_id: str) -> None:
                deleted.append(search_id)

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
            slskd,
            '_wait_for_slskd_file',
            wait_file or (lambda *a, **k: None),
        )
        monkeypatch.setattr(
            slskd,
            'verify_downloaded_file_matches_spotify',
            lambda *a, **k: True,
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
        result = slskd.download_from_slskd(
            song or SONG, settings, **(call or {})
        )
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


def _names(rows: list[dict[str, Any]]) -> list[str]:
    return [r['filename'] for r in rows]


def test_harder_runs_only_when_normal_empty(run):
    queries = slskd._slskd_search_queries(SONG)
    _, _, searches = run([[_row('h', 320)]], {'ladder': _ladder()})
    assert searches == queries[:1]

    _, enqueued, searches = run([[_row('l', 200)]], {'ladder': _ladder()})
    assert searches[: len(queries)] == queries
    # Search harder: the two most likely queries again, waiting longer.
    assert searches[len(queries) :] == queries[:2]
    assert [w.get('poll_seconds') for w in run.waits[len(queries) :]] == [
        30,
        30,
    ]
    assert _names(enqueued) == ['l.mp3']


def test_harder_reruns_silent_query_and_adds_plain_query(run):
    song = {'name': 'Café', 'artists': ['Beyoncé'], 'album_name': 'X'}
    queries = slskd._slskd_search_queries(song)
    silent = queries[2]
    _, _, searches = run(
        [[_row('l', 200)]],
        {'ladder': _ladder()},
        song=song,
        responses_for=lambda query: query != silent,
    )
    assert searches[len(queries) :] == [*queries[:2], silent, 'Cafe']
    assert 'Cafe' not in queries


def test_harder_off_skips_extra_searches(run):
    queries = slskd._slskd_search_queries(SONG)
    _, enqueued, searches = run(
        [[_row('l', 200)]], {'ladder': _ladder(search_harder=False)}
    )
    assert searches == queries
    assert _names(enqueued) == ['l.mp3']


def test_step_timers_independent(run, clock, tmp_path):
    high = _row('h', 320, user='u1')
    low = _row('l', 200, user='u2')
    budgets: list[tuple[str, float]] = []

    def wait_file(client, song, username, filename, *args, **kwargs):
        budgets.append((username, kwargs['deadline'] - clock.now))
        if username == 'u1':
            clock.now += 600  # the high file uses the whole normal step
            return None
        return _arrives(tmp_path)(client, song, username, filename)

    result, enqueued, _ = run(
        [[high, low]],
        {'ladder': _ladder(), 'download_timeout_seconds': 600},
        wait_file=wait_file,
    )
    assert result == tmp_path / 'l.mp3'
    assert _names(enqueued) == ['h.mp3', 'l.mp3']
    assert budgets == [('u1', 600), ('u2', 300)]


def test_slow_peer_skipped_in_later_step(run):
    high = _row('h', 320, user='slow')
    low_slow = _row('l', 200, user='slow')
    low_other = _row('m', 200, user='other')

    def wait_file(client, song, username, filename, *args, **kwargs):
        kwargs['on_slow_peer']()  # and nothing arrives

    _, enqueued, _ = run(
        [[high, low_slow, low_other]],
        {'ladder': _ladder()},
        wait_file=wait_file,
    )
    assert _names(enqueued) == ['h.mp3', 'm.mp3']


@pytest.mark.parametrize(
    ('case', 'dropped'),
    [
        ({'formats': ['ogg', 'mp3', 'opus'], 'avoid': ['opus']}, True),
        ({'formats': ['ogg', 'mp3'], 'avoid': []}, True),
        ({'formats': ['ogg', 'mp3', 'opus'], 'avoid': []}, False),
    ],
)
def test_ogg_containing_opus_dropped_when_opus_avoided(
    run, monkeypatch, tmp_path, case, dropped
):
    ogg = _row('a', 320, 'ogg', 'u1')
    mp3 = _row('b', 320, 'mp3', 'u2')

    def probe(path):
        codec = 'opus' if Path(path).suffix == '.ogg' else 'mp3'
        return AudioQuality(codec, False, 320000.0)

    monkeypatch.setattr(audio_quality, 'probe_quality', probe)
    result, enqueued, _ = run(
        [[ogg, mp3]],
        {
            'ladder': _ladder(formats=case['formats']),
            'avoid_formats': case['avoid'],
        },
        wait_file=_arrives(tmp_path),
    )
    if dropped:
        assert result == tmp_path / 'b.mp3'
        assert not (tmp_path / 'a.ogg').exists()
        assert _names(enqueued) == ['a.ogg', 'b.mp3']
    else:
        assert result == tmp_path / 'a.ogg'
        assert _names(enqueued) == ['a.ogg']


class _Cancelled(Exception):
    pass


def test_cancel_during_harder_step_deletes_search(run):
    def wait_search(query, kwargs):
        if kwargs.get('poll_seconds'):  # the first harder search
            raise _Cancelled
        return True

    with pytest.raises(_Cancelled):
        run(
            [[_row('l', 200)]],
            {'ladder': _ladder()},
            wait_search=wait_search,
            call={'cancel_check': lambda: None},
        )
    started = [f'search-{i}' for i in range(1, len(run.searches) + 1)]
    assert len(started) > len(slskd._slskd_search_queries(SONG))
    assert sorted(run.deleted) == sorted(started)


def test_backup_step_uses_pool_only(run, clock, tmp_path):
    pool = slskd.SlskdPool()
    poor = _row('p', 128)
    pool.add([poor, dict(poor)])
    assert len(pool.rows) == 1
    budgets: list[float] = []

    def wait_file(client, song, username, filename, *args, **kwargs):
        budgets.append(kwargs['deadline'] - clock.now)
        return _arrives(tmp_path)(client, song, username, filename)

    result, enqueued, searches = run(
        [[]],
        {'ladder': _ladder()},
        wait_file=wait_file,
        call={'step': 'backup', 'pool': pool},
    )
    assert searches == []
    assert _names(enqueued) == ['p.mp3']
    assert result == tmp_path / 'p.mp3'
    assert budgets == [180]


def test_main_step_fills_caller_pool_and_runs_backup_without_later_sources(
    run,
):
    poor = _row('p', 128)
    pool = slskd.SlskdPool()
    _, enqueued, _ = run([[poor]], {'ladder': _ladder()}, call={'pool': pool})
    assert enqueued == []
    assert _names(pool.rows) == ['p.mp3']

    _, enqueued, _ = run(
        [[poor]], {'ladder': _ladder()}, call={'later_sources': False}
    )
    assert _names(enqueued) == ['p.mp3']


def test_miss_detail_ignores_avoided_formats(run):
    rows = [_row('a', 320, 'ogg'), _row('b', 128, 'mp3')]
    result, _, _ = run([rows], {'ladder': _ladder(), 'avoid_formats': ['ogg']})
    assert result is None
    assert slskd.take_miss() == {
        'reason': 'quality_filtered',
        'detail': 'found only Poor',
    }


def test_nobody_answering_keeps_no_results_miss(run):
    result, enqueued, _ = run(
        [[]], {'ladder': _ladder()}, responses_for=lambda query: False
    )
    assert result is None
    assert enqueued == []
    assert slskd.take_miss()['reason'] == 'no_results'
