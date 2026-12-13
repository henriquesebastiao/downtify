"""A slskd download waiting for one of slskd's parallel slots."""

from __future__ import annotations

import threading

import pytest

from downtify.sources import slskd

SONG = {'name': 'Light', 'artists': ['Tom Jung'], 'duration': 200}
SETTINGS = {
    'enabled': True,
    'base_url': 'https://slskd.example',
    'max_parallel_downloads': 1,
    'download_timeout_seconds': 600,
}


class _Client:
    """slskd that answers every search with nothing."""

    base_url = 'https://slskd.example'

    def __init__(self) -> None:
        self.searches: list[str] = []

    @staticmethod
    def configured() -> bool:
        return True

    @staticmethod
    def can_connect() -> bool:
        return True

    @staticmethod
    def server_state() -> None:
        return None

    def start_search(self, query: str) -> str:
        self.searches.append(query)
        return 'search-1'

    @staticmethod
    def wait_search_complete(*args, **kwargs) -> bool:
        return True

    @staticmethod
    def search_responses(search_id: str) -> list:
        return []

    @staticmethod
    def delete_search(search_id: str) -> None:
        pass


@pytest.fixture
def client(monkeypatch):
    fake = _Client()
    monkeypatch.setattr(slskd, 'SlskdClient', lambda settings: fake)
    monkeypatch.setattr(slskd, '_SLSKD_SEM', None)
    return fake


def _start(**kwargs) -> tuple[threading.Thread, list[BaseException]]:
    """Start a download in a thread; returns once it waits for its slot."""

    reported = threading.Event()
    raised: list[BaseException] = []

    def run() -> None:
        try:
            slskd.download_from_slskd(
                SONG, SETTINGS, lambda *a: reported.set(), **kwargs
            )
        except RuntimeError as exc:
            raised.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert reported.wait(5)
    return thread, raised


def test_waiting_for_a_slot_does_not_use_up_the_time_limit(
    client, monkeypatch
):
    clock = {'now': 1000.0}
    monkeypatch.setattr(slskd.time, 'monotonic', lambda: clock['now'])
    slots = slskd._slskd_semaphore(SETTINGS)
    with slots:
        thread, _ = _start()
        assert client.searches == []
        # The download holding the slot takes longer than the limit.
        clock['now'] += 3600
    thread.join(5)

    assert not thread.is_alive()
    assert client.searches
    assert slots.acquire(blocking=False), 'the slot was not given back'


def test_a_download_waiting_for_a_slot_can_be_cancelled(client):
    cancelled = threading.Event()

    def cancel_check() -> None:
        if cancelled.is_set():
            raise RuntimeError('cancelled')

    slots = slskd._slskd_semaphore(SETTINGS)
    with slots:
        thread, raised = _start(cancel_check=cancel_check)
        cancelled.set()
        thread.join(5)

        assert not thread.is_alive()
        assert [str(exc) for exc in raised] == ['cancelled']
        assert client.searches == []
        # It never had the slot, so it gave none back.
        assert not slots.acquire(blocking=False)
