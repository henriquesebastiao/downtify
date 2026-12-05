"""The Monitor page's progress rings (``downtify/monitor/watch_progress.py``
and ``GET /api/monitor/progress``)."""

from __future__ import annotations

from downtify.monitor import watch_progress as wp


def _release(state, have, total, wanted=True):
    return {'state': state, 'have': have, 'total': total, 'wanted': wanted}


def test_artist_counts_the_tracks_of_the_releases_it_downloads():
    releases = [
        _release('complete', 10, 10),
        _release('partly', 4, 12),
        _release('missing', 0, 3),
        # Not the watch's job: a type it doesn't download, switched off.
        _release('not_watched', 0, 20, wanted=False),
        _release('off', 5, 5, wanted=False),
        # Announced, not out: counted on its day.
        _release('upcoming', 0, 9),
    ]
    assert wp.artist_progress(releases, failing=2) == {
        'done': 14,
        'failed': 2,
        'to_go': 9,
        'total': 25,
        'unread': 0,
    }


def test_artist_release_without_a_tracklist_is_unread():
    releases = [
        _release('missing', 0, 0),
        # Processed, nothing in it: nothing to count, nothing to read.
        _release('complete', 0, 0),
        _release('complete', 3, 3),
    ]
    part = wp.artist_progress(releases)
    assert (part['done'], part['total'], part['unread']) == (3, 3, 1)


def test_failures_never_exceed_what_is_not_done():
    assert wp.playlist_progress(10, 9, failing=5) == {
        'done': 9,
        'failed': 1,
        'to_go': 0,
        'total': 10,
        'unread': 0,
    }


def test_playlist_holding_more_than_it_lists_is_complete():
    # Tracks the playlist dropped stay held by the watch.
    part = wp.playlist_progress(4, 6)
    assert (part['done'], part['to_go'], part['total']) == (6, 0, 6)


def test_add_up_and_rows():
    rows = [
        wp.progress_row(1, 'artist', wp.playlist_progress(10, 5, 1), 2),
        wp.progress_row(2, 'artist', wp.playlist_progress(4, 4), None),
    ]
    assert rows[1]['repeats'] == 0
    assert wp.add_up(rows) == {
        'done': 9,
        'failed': 1,
        'to_go': 4,
        'total': 14,
        'unread': 0,
        'repeats': 2,
    }


def test_repeats_only_for_the_current_target():
    repeats = {(1, 'new'): 3, (1, 'old'): 7, (2, 'x'): 1}
    assert wp.repeats_by_watch(repeats, {1: 'new', 3: 'y'}) == {1: 3, 3: 0}


def test_held_by_watch():
    rows = [{'playlist_id': 1}, {'playlist_id': 1}, {'playlist_id': '2'}]
    assert wp.held_by_watch(rows) == {1: 2, 2: 1}
