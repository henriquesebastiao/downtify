"""``download_from_slskd`` picks files with the quality ladder."""

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from downtify.downloads import downloader as dl
from downtify.downloads.downloader import Downloader
from downtify.sources import slskd, slskd_contacts
from downtify.sources.quality_ladder import (
    DEFAULT_LADDER,
    ladder_from_legacy,
    normalize_ladder,
)
from downtify.sources.slskd import _select_download_candidates
from downtify.sources.slskd_contacts import ChatMessage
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
        search_kwargs: list[dict[str, Any]] = []
        deleted: list[str] = []
        waits: list[dict[str, Any]] = []
        ranks = list(rank_per_query)
        runner.deleted = deleted
        runner.waits = waits
        runner.searches = searches
        runner.search_kwargs = search_kwargs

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
            def start_search(query: str, **kwargs: Any) -> str:
                searches.append(query)
                search_kwargs.append(kwargs)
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


def test_user_waiting_for_a_reply_leaves_room_for_others(run):
    now = datetime.now(timezone.utc)
    contacts = slskd_contacts.contacts
    contacts.asked('big', SONG, now=now)
    contacts.update('big', [ChatMessage(now, False, 'a human?')], now)
    rows = [_row(f'big{n}', 320, user='big') for n in range(3)]
    rows.append(_row('other', 320, user='other'))
    _result, enqueued, _searches = run(
        [rows], {'ladder': _ladder(), 'download_attempts': 2}
    )
    assert enqueued[0]['username'] == 'other'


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
    # Search harder: the two most likely queries again, each a longer
    # search with more answers, looked at more often at the normal pace.
    assert searches[len(queries) :] == queries[:2]
    assert run.search_kwargs[: len(queries)] == [{}] * len(queries)
    assert run.search_kwargs[len(queries) :] == [{'harder': True}] * 2
    harder_waits = run.waits[len(queries) :]
    assert [w.get('retries') for w in harder_waits] == [10, 10]
    assert all('poll_seconds' not in w for w in harder_waits)
    assert all('retries' not in w for w in run.waits[: len(queries)])
    assert _names(enqueued) == ['l.mp3']


def test_harder_search_asks_slskd_for_longer_search_and_more_answers(
    monkeypatch,
):
    client = slskd.SlskdClient({
        'base_url': 'https://slskd.example',
        'api_key': 'key',
    })
    bodies: list[dict[str, Any]] = []

    def request(method, path, *, json_body=None):
        bodies.append(json_body)
        return {'id': 'abc'}

    monkeypatch.setattr(client, '_request', request)
    assert client.start_search('a b') == 'abc'
    assert client.start_search('a b', harder=True) == 'abc'
    normal, harder = bodies
    assert 'searchTimeout' not in normal
    assert 'responseLimit' not in normal
    assert harder == {**normal, 'searchTimeout': 30000, 'responseLimit': 200}


def test_search_harder_finding_nothing_keeps_no_results_miss(run, clock):
    """Nobody shares the song: searching harder runs out of time but the
    more accurate reason stays."""

    harder: list[str] = []

    def wait_search(query, kwargs):
        if kwargs.get('retries'):  # a harder search
            harder.append(query)
            clock.now += 200  # past half of the 300 s step
        return True

    result, enqueued, _ = run(
        [[]],
        {'ladder': _ladder()},
        responses_for=lambda query: False,
        wait_search=wait_search,
    )
    assert result is None
    assert enqueued == []
    assert len(harder) == 1  # the next one had no time left
    assert slskd.take_miss()['reason'] == 'no_results'


def test_migrated_ladder_adds_no_time_after_normal_deadline(run, clock):
    """A ladder migrated from the old settings has no last-resort bands
    and search harder off: when the normal time runs out the song moves
    on, as before, without a second time window."""

    ladder = ladder_from_legacy({'extensions': ['mp3'], 'min_bitrate': 256})
    assert ladder['search_harder'] is False
    rows = [_row('h1', 320, user='u1'), _row('h2', 320, user='u2')]

    def wait_file(client, song, username, filename, *args, **kwargs):
        clock.now += 600  # the first file uses the whole normal step

    began = clock.now
    result, enqueued, searches = run(
        [rows],
        {'ladder': ladder, 'download_timeout_seconds': 600},
        wait_file=wait_file,
    )
    assert result is None
    assert _names(enqueued) == ['h1.mp3']
    assert len(searches) == 1
    assert clock.now - began == 600
    assert slskd.take_miss()['reason'] == 'timeout'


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
    library = tmp_path / 'library'
    library.mkdir()
    result, enqueued, _ = run(
        [[ogg, mp3]],
        {
            'ladder': _ladder(formats=case['formats']),
            'avoid_formats': case['avoid'],
            'output_dir': str(library),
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
        if kwargs.get('retries'):  # the first harder search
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


def _opus_probe(path):
    codec = 'opus' if Path(path).suffix == '.ogg' else 'mp3'
    return AudioQuality(codec, False, 320000.0)


@pytest.mark.parametrize('where', ['library', 'older'])
def test_opus_drop_never_deletes_library_or_older_files(
    run, monkeypatch, tmp_path, where
):
    """The disk scan may hand back a file that isn't this transfer's: a
    library .ogg, or one older than the enqueue. Those are skipped but
    never deleted."""

    library = tmp_path / 'library'
    library.mkdir()
    if where == 'library':
        ogg_file = library / 'a.ogg'
    else:
        ogg_file = tmp_path / 'a.ogg'
    ogg_file.write_bytes(b'old audio')
    if where == 'older':
        old = time.time() - 3600
        os.utime(ogg_file, (old, old))

    def wait_file(client, song, username, filename, *args, **kwargs):
        if filename == 'a.ogg':
            return None
        return _arrives(tmp_path)(client, song, username, filename)

    monkeypatch.setattr(audio_quality, 'probe_quality', _opus_probe)
    monkeypatch.setattr(
        slskd,
        '_resolve_downloaded_file',
        lambda roots, song, filename, **k: (
            ogg_file if filename == 'a.ogg' else None
        ),
    )
    result, enqueued, _ = run(
        [[_row('a', 320, 'ogg', 'u1'), _row('b', 320, 'mp3', 'u2')]],
        {
            'ladder': _ladder(formats=['ogg', 'mp3']),
            'avoid_formats': ['opus'],
            'output_dir': str(library),
        },
        wait_file=wait_file,
    )
    assert result == tmp_path / 'b.mp3'
    assert _names(enqueued) == ['a.ogg', 'b.mp3']
    assert ogg_file.exists()


def test_untried_normal_rows_go_before_lower_bands(run, clock):
    """The normal step's time runs out with a High file still untried:
    that file is tried before any Low one."""

    rows = [
        _row('h1', 320, user='u1'),
        _row('h2', 320, user='u2'),
        _row('l', 200, user='u3'),
    ]

    def wait_file(client, song, username, filename, *args, **kwargs):
        if username == 'u1':
            clock.now += 600

    _, enqueued, searches = run(
        [rows],
        {'ladder': _ladder(), 'download_timeout_seconds': 600},
        wait_file=wait_file,
    )
    assert _names(enqueued) == ['h1.mp3', 'h2.mp3', 'l.mp3']
    assert len(searches) == 1  # the normal step had files: no harder


def test_harder_searches_leave_half_the_budget_for_downloads(run, clock):
    song = {'name': 'Café', 'artists': ['Beyoncé'], 'album_name': 'X'}
    queries = slskd._slskd_search_queries(song)
    harder_deadlines: list[float] = []
    start: list[float] = []
    budgets: list[float] = []

    def wait_search(query, kwargs):
        if len(run.searches) > len(queries):
            if not start:
                start.append(clock.now)
            harder_deadlines.append(kwargs['deadline'])
            clock.now += 100
        return True

    def wait_file(client, song, username, filename, *args, **kwargs):
        budgets.append(kwargs['deadline'] - clock.now)

    _, enqueued, searches = run(
        [[_row('l', 200)]],
        {'ladder': _ladder()},
        song=song,
        wait_search=wait_search,
        wait_file=wait_file,
    )
    # Three harder searches were planned; the third would start with
    # less than half of the 300 s left.
    assert len(searches) == len(queries) + 2
    assert harder_deadlines == [start[0] + 150] * 2
    assert _names(enqueued) == ['l.mp3']
    assert budgets == [100]


def _stuck_client(monkeypatch):
    client = slskd.SlskdClient({
        'base_url': 'https://slskd.example',
        'api_key': 'key',
        'search_retries': 5,
        'search_poll_seconds': 15,
    })
    monkeypatch.setattr(
        client, '_request', lambda *a, **k: {'isComplete': False}
    )
    return client


def test_search_wait_never_sleeps_past_its_deadline(monkeypatch, clock):
    client = _stuck_client(monkeypatch)
    began = clock.now
    assert not client.wait_search_complete(
        'id', 'label', deadline=began + 10, poll_seconds=30
    )
    assert clock.now - began <= 11


def test_cancel_during_search_wait_reacts_promptly(monkeypatch, clock):
    client = _stuck_client(monkeypatch)
    began = clock.now

    def cancel_check():
        if clock.now - began >= 5:
            raise _Cancelled

    with pytest.raises(_Cancelled):
        client.wait_search_complete(
            'id',
            'label',
            deadline=began + 300,
            poll_seconds=30,
            cancel_check=cancel_check,
        )
    assert clock.now - began <= 6


# --- backup step from Downloader._resolve_source (Task 5) ---


def _backup_downloader(tmp_path, providers):
    return Downloader(
        tmp_path,
        audio_format='mp3',
        audio_providers=providers,
        slskd_settings={'enabled': True, 'ladder': dict(DEFAULT_LADDER)},
    )


#: A Poor file: a backup band of the default ladder.
_POOR_ROW = {'username': 'u', 'filename': 'a.mp3', 'bitRate': 128}


def _fake_slskd(  # noqa: PLR0913
    tmp_path, calls, *, backup_file=None, fill=True, backup_error=None
):
    def fake(song, settings, progress_cb=None, **kwargs):
        calls.append(kwargs)
        pool = kwargs.get('pool')
        if kwargs.get('step') == 'backup':
            if backup_error is not None:
                raise backup_error
            return backup_file
        if fill and pool is not None:
            pool.add([fill if isinstance(fill, dict) else _POOR_ROW])
        return None

    return fake


def test_backup_after_youtube_finds_nothing(monkeypatch, tmp_path):
    poor = tmp_path / 'Track.mp3'
    poor.write_bytes(b'ID3')
    calls: list = []
    monkeypatch.setattr(
        dl,
        'download_from_slskd',
        _fake_slskd(tmp_path, calls, backup_file=poor),
    )
    monkeypatch.setattr(dl, 'find_match', lambda song: (None, None))
    notes: list = []
    monkeypatch.setattr(dl, '_note_attempt', lambda *a: notes.append(a))

    out = _backup_downloader(
        tmp_path, ['slskd', 'youtube-music']
    )._resolve_source({'name': 'Track', 'artists': ['A']}, None)

    assert out == (None, None, 'slskd', poor)
    assert [c.get('step', 'main') for c in calls] == ['main', 'backup']
    assert calls[0]['later_sources'] is True
    assert calls[0]['pool'] is calls[1]['pool']
    assert any(n[0] == 'youtube-music' for n in notes)


def test_failed_backup_is_recorded_and_keeps_main_miss(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(
        dl, 'download_from_slskd', _fake_slskd(tmp_path, calls)
    )
    monkeypatch.setattr(dl, 'find_match', lambda song: (None, None))
    notes: list = []
    monkeypatch.setattr(dl, '_note_attempt', lambda *a: notes.append(a))
    dl._SLSKD_MISS.value = None

    out = _backup_downloader(
        tmp_path, ['slskd', 'youtube-music']
    )._resolve_source({'name': 'Track', 'artists': ['A']}, None)

    assert out == (None, None, None, None)
    assert [n[0] for n in notes].count('slskd') == 2
    assert dl._SLSKD_MISS.value['reason'] == 'unknown'  # main miss kept


def test_no_backup_when_youtube_matches(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(
        dl, 'download_from_slskd', _fake_slskd(tmp_path, calls)
    )
    monkeypatch.setattr(dl, 'find_match', lambda song: ('yt1', {'name': 'x'}))

    out = _backup_downloader(
        tmp_path, ['slskd', 'youtube-music']
    )._resolve_source({'name': 'Track', 'artists': ['A']}, None)

    assert out[0] == 'yt1'
    assert [c.get('step', 'main') for c in calls] == ['main']


def test_backup_runs_inline_when_slskd_only(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(
        dl, 'download_from_slskd', _fake_slskd(tmp_path, calls)
    )

    out = _backup_downloader(tmp_path, ['slskd'])._resolve_source(
        {'name': 'Track', 'artists': ['A']}, None
    )

    assert out == (None, None, None, None)
    assert [c.get('step', 'main') for c in calls] == ['main']
    assert calls[0]['later_sources'] is False


def test_avoided_backup_file_is_skipped(monkeypatch, tmp_path):
    flac = tmp_path / 'Track.flac'
    flac.write_bytes(b'fLaC')
    calls: list = []
    monkeypatch.setattr(
        dl,
        'download_from_slskd',
        _fake_slskd(tmp_path, calls, backup_file=flac),
    )
    monkeypatch.setattr(dl, 'find_match', lambda song: (None, None))
    d = _backup_downloader(tmp_path, ['slskd', 'youtube-music'])
    d.slskd_settings['avoid_formats'] = ['flac']

    assert d._resolve_source({'name': 'T', 'artists': ['A']}, None)[2] is None


def test_migrated_ladder_skips_backup_after_youtube_finds_nothing(
    monkeypatch, tmp_path
):
    """A migrated ladder has no backup bands: no second slskd call (so no
    slot, no connection checks) and no second slskd attempt."""

    calls: list = []
    monkeypatch.setattr(
        dl, 'download_from_slskd', _fake_slskd(tmp_path, calls)
    )
    monkeypatch.setattr(dl, 'find_match', lambda song: (None, None))
    notes: list = []
    monkeypatch.setattr(dl, '_note_attempt', lambda *a: notes.append(a))
    d = _backup_downloader(tmp_path, ['slskd', 'youtube-music'])
    d.slskd_settings['ladder'] = ladder_from_legacy({
        'extensions': ['mp3'],
        'min_bitrate': 128,
    })

    out = d._resolve_source({'name': 'Track', 'artists': ['A']}, None)

    assert out == (None, None, None, None)
    assert [c.get('step', 'main') for c in calls] == ['main']
    assert [n[0] for n in notes] == ['slskd', 'youtube-music']


def test_backup_skipped_without_backup_band_files(monkeypatch, tmp_path):
    calls: list = []
    high = {'username': 'u', 'filename': 'a.mp3', 'bitRate': 320}
    monkeypatch.setattr(
        dl, 'download_from_slskd', _fake_slskd(tmp_path, calls, fill=high)
    )
    monkeypatch.setattr(dl, 'find_match', lambda song: (None, None))

    out = _backup_downloader(
        tmp_path, ['slskd', 'youtube-music']
    )._resolve_source({'name': 'Track', 'artists': ['A']}, None)

    assert out == (None, None, None, None)
    assert [c.get('step', 'main') for c in calls] == ['main']


def test_backup_skipped_when_its_only_peer_was_slow(monkeypatch, tmp_path):
    calls: list = []

    def fake(song, settings, progress_cb=None, **kwargs):
        calls.append(kwargs)
        kwargs['pool'].add([_POOR_ROW])
        kwargs['pool'].slow_peers.add('u')

    monkeypatch.setattr(dl, 'download_from_slskd', fake)
    monkeypatch.setattr(dl, 'find_match', lambda song: (None, None))

    _backup_downloader(tmp_path, ['slskd', 'youtube-music'])._resolve_source(
        {'name': 'Track', 'artists': ['A']}, None
    )
    assert len(calls) == 1


def test_cancel_during_backup_propagates(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(
        dl,
        'download_from_slskd',
        _fake_slskd(tmp_path, calls, backup_error=_Cancelled()),
    )
    monkeypatch.setattr(dl, 'find_match', lambda song: (None, None))

    with pytest.raises(_Cancelled):
        _backup_downloader(
            tmp_path, ['slskd', 'youtube-music']
        )._resolve_source(
            {'name': 'Track', 'artists': ['A']},
            None,
            cancel_check=lambda: None,
        )
    assert [c.get('step', 'main') for c in calls] == ['main', 'backup']


def test_disabled_deemix_after_slskd_runs_backup_inline(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(
        dl, 'download_from_slskd', _fake_slskd(tmp_path, calls)
    )
    d = _backup_downloader(tmp_path, ['slskd', 'deemix'])
    d.deemix_settings['enabled'] = False

    out = d._resolve_source({'name': 'Track', 'artists': ['A']}, None)

    assert out == (None, None, None, None)
    assert [c.get('step', 'main') for c in calls] == ['main']
    assert calls[0]['later_sources'] is False
