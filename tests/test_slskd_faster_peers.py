"""Of equally good slskd files, the faster peer's is tried first."""

from __future__ import annotations

from typing import Any

import pytest

from downtify.sources import slskd
from downtify.sources.quality_ladder import DEFAULT_LADDER

SONG = {'name': 'Lithium', 'artists': ['Nirvana'], 'duration': 257}


def _peer(name: str, speed: Any, *, kbps: int = 320) -> dict[str, Any]:
    return {
        'username': name,
        'hasFreeUploadSlot': True,
        'uploadSpeed': speed,
        'fileCount': 1,
        'files': [
            {
                'filename': 'Music\\Nirvana - Lithium.mp3',
                'size': 1,
                'length': 257,
                'bitRate': kbps,
            }
        ],
    }


def _order(peers: list[dict[str, Any]], **ladder: Any) -> list[str]:
    ranked = slskd._rank_slskd_candidates(SONG, peers)
    pool = slskd.SlskdPool()
    pool.add(ranked)
    by_ladder = [
        row['username']
        for row in pool.candidates(
            {**DEFAULT_LADDER, **ladder}, 'normal', frozenset()
        )
    ]
    assert by_ladder == [row['username'] for row in ranked]
    return by_ladder


@pytest.mark.parametrize('prefer_bitrate', [False, True])
def test_the_faster_peer_comes_first(prefer_bitrate):
    peers = [_peer('slow', 20_000), _peer('fast', 5_000_000)]
    assert _order(peers, prefer_bitrate=prefer_bitrate) == ['fast', 'slow']


def test_quality_still_wins_over_speed():
    peers = [_peer('fast', 5_000_000, kbps=256), _peer('slow', 1, kbps=320)]
    assert _order(peers) == ['slow', 'fast']


@pytest.mark.parametrize('speed', [None, '', 'x', -5])
def test_a_peer_without_a_known_speed_comes_last(speed):
    assert _order([_peer('odd', speed), _peer('known', 1)]) == ['known', 'odd']


def test_faster_peers_of_a_later_search_come_first_too():
    """The pool holds the files of several searches."""

    pool = slskd.SlskdPool()
    for peer in (_peer('slow', 1), _peer('fast', 9)):
        pool.add(slskd._rank_slskd_candidates(SONG, [peer]))
    found = pool.candidates(DEFAULT_LADDER, 'normal', frozenset())
    assert [row['username'] for row in found] == ['fast', 'slow']
