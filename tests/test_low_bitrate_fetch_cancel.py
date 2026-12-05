"""fetch_candidate cancels the slskd transfer it stops waiting for - it
failed, could not be queued, or the wait was cancelled - as normal
downloads do, so a copy arriving late can't be taken for the next one
asked for."""

from __future__ import annotations

import pytest

from downtify.sources import slskd
from downtify.upgrade import low_bitrate as lb

ROW = {'username': 'peer', 'filename': 'Music\\Halo.mp3', 'size': 9_000_000}
SONG = {'name': 'Halo', 'artists': ['Beyonce']}


class Client:
    def __init__(self, *, enqueued=True, state='InProgress'):
        self.enqueued = enqueued
        self.state = state
        self.cancelled = []

    @staticmethod
    def configured():
        return True

    @staticmethod
    def can_connect():
        return True

    def enqueue_download(self, row):
        return self.enqueued

    def find_transfer(self, username, filename):
        if self.state is None:
            return None
        return {'id': 't1', 'state': self.state}

    def cancel_download(self, username, transfer_id):
        self.cancelled.append((username, transfer_id))
        return True


@pytest.fixture(autouse=True)
def _slskd(monkeypatch, tmp_path):
    monkeypatch.setattr(slskd, '_search_roots', lambda s, c: [tmp_path])
    monkeypatch.setattr(
        slskd, '_resolve_downloaded_file', lambda *a, **k: None
    )
    yield
    slskd._FAILED_FILES.clear()
    slskd._BUSY_PEERS.clear()


def _fetch(client, monkeypatch, wait, **kwargs):
    monkeypatch.setattr(slskd, '_wait_for_slskd_file', wait)
    return lb.fetch_candidate(SONG, {}, ROW, client=client, **kwargs)


def test_a_failed_transfer_is_cancelled(monkeypatch):
    client = Client()

    with pytest.raises(lb.UpgradeError) as caught:
        _fetch(client, monkeypatch, lambda *a, **k: None)

    assert caught.value.code == 'transfer_failed'
    assert client.cancelled == [('peer', 't1')]


def test_an_ended_transfer_is_left_alone(monkeypatch):
    client = Client(state='Completed, Errored')

    with pytest.raises(lb.UpgradeError):
        _fetch(client, monkeypatch, lambda *a, **k: None)

    assert client.cancelled == []


def test_a_transfer_slskd_would_not_queue_is_cancelled(monkeypatch):
    client = Client(enqueued=False, state='Queued, Remotely')

    with pytest.raises(lb.UpgradeError) as caught:
        _fetch(client, monkeypatch, lambda *a, **k: None)

    assert caught.value.code == 'enqueue_failed'
    assert client.cancelled == [('peer', 't1')]


class Cancelled(Exception):
    pass


def test_a_cancelled_wait_cancels_the_transfer(monkeypatch):
    client = Client()

    def check():
        raise Cancelled

    def wait(*args, cancel_check=None, **kwargs):
        cancel_check()

    with pytest.raises(Cancelled):
        _fetch(client, monkeypatch, wait, cancel_check=check)

    assert client.cancelled == [('peer', 't1')]
