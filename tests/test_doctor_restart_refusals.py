"""A Doctor repair needs what its check found, which is kept in memory
only. After a restart (a repair the queue resumes, or a page still
showing the check from before it) the repair says so in its own words,
"restarted since the last check", rather than blaming a repair
elsewhere."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from downtify.web.routes import doctor as doctor_routes


@pytest.fixture(autouse=True)
def fresh_start(monkeypatch, tmp_path):
    monkeypatch.setattr(doctor_routes, '_state', {})
    monkeypatch.setattr(doctor_routes, '_stale', set())
    monkeypatch.setattr(doctor_routes, '_downloads_root', lambda: tmp_path)


def _code(start, *args) -> str:
    with pytest.raises(HTTPException) as err:
        start(*args)
    assert err.value.status_code == 409
    return err.value.detail['code']


_MERGE = [doctor_routes.DuplicateMerge(keep='a.mp3', remove=['b.mp3'])]


@pytest.mark.parametrize(
    'start',
    [
        lambda: doctor_routes._slskd_clean_start([]),
        lambda: doctor_routes._redownload_start(['A/Song.mp3'], 1),
        lambda: doctor_routes._leftovers_start(['A/Song.mp3.part']),
        lambda: doctor_routes._dedupe_start(_MERGE, 1, many=False),
        lambda: doctor_routes._dedupe_start(_MERGE, 1, many=True),
    ],
    ids=['slskd', 'redownload', 'leftovers', 'merge', 'merge_many'],
)
def test_a_repair_with_no_check_since_start_says_so(start):
    assert _code(start) == 'restarted_since_check'


def test_navidrome_deletes_need_a_check_since_start():
    payload = doctor_routes.NavidromeRepair(delete=['pl-1'])

    assert (
        _code(doctor_routes._navidrome_start, payload)
        == 'restarted_since_check'
    )


def test_a_check_since_start_lifts_the_restart_refusal():
    doctor_routes._state['leftovers'] = {'A/Song.mp3.part'}

    assert doctor_routes._known_only('leftovers', ['A/Song.mp3.part']) == [
        'A/Song.mp3.part'
    ]
    # A file the check didn't find is still "check again first".
    assert _code(doctor_routes._known_only, 'leftovers', ['B.part']) == (
        'rescan_first'
    )
