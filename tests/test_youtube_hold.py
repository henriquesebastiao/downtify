"""The YouTube hold: YouTube downloads wait while the cookies are
signed out (``downtify/sources/ytdlp/youtube_hold.py``)."""

from __future__ import annotations

from downtify.services.settings import DEFAULT_SETTINGS
from downtify.sources.ytdlp.youtube_hold import (
    HELD_STATES,
    YouTubeHeldError,
    YouTubeHold,
    is_held,
)


def test_held_only_for_signed_out_or_no_account():
    assert is_held(True, True, 'signed_out')
    assert is_held(True, True, 'no_account')
    for state in ('valid', 'error', 'unknown', None):
        assert not is_held(True, True, state)
    assert frozenset({'signed_out', 'no_account'}) == HELD_STATES


def test_no_cookies_never_holds():
    assert not is_held(True, False, 'signed_out')


def test_switch_off_never_holds():
    assert not is_held(False, True, 'signed_out')


def test_update_reports_changes_once():
    h = YouTubeHold()
    assert not h.held
    assert h.update(True, True, 'signed_out') == 'held'
    assert h.held
    assert h.update(True, True, 'signed_out') is None
    assert h.update(True, True, 'valid') == 'released'
    assert not h.held
    assert h.update(True, True, 'valid') is None


def test_take_parked_empties():
    h = YouTubeHold()
    h.park('a', {'song': {}})
    assert h.parked_count == 1
    assert [sid for sid, _ in h.take_parked()] == ['a']
    assert h.take_parked() == []
    assert h.parked_count == 0


def test_parking_twice_keeps_one():
    h = YouTubeHold()
    h.park('a', {'n': 1})
    h.park('a', {'n': 2})
    assert h.take_parked() == [('a', {'n': 2})]


def test_error_says_what_to_do():
    text = str(YouTubeHeldError())
    assert 'Waiting for YouTube cookies' in text
    assert 'YouTube cookies' in text


def test_setting_on_by_default():
    assert DEFAULT_SETTINGS['youtube_pause_when_signed_out'] is True


def test_unchecked_cookies_hold_only_while_a_check_is_coming():
    # After a restart (or an upload) the health is 'unknown' until the
    # first check: YouTube waits for it instead of risking a clean edit.
    assert is_held(True, True, 'unknown', waiting_first_check=True)
    assert not is_held(True, True, 'unknown', waiting_first_check=False)
    assert not is_held(True, False, 'unknown', waiting_first_check=True)
