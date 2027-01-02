"""The limit on wrong passwords: what sets it, and that it outlives a
restart (``RateLimiter``, ``login_limiter_from_env``)."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from downtify.auth import core
from downtify.auth.core import AuthStore, RateLimiter, login_limiter_from_env


@pytest.fixture
def store(tmp_path: Path) -> AuthStore:
    return AuthStore(tmp_path / 'auth.db', tmp_path / '.secret')


@pytest.fixture
def clock(monkeypatch):
    now = [1_800_000_000.0]
    monkeypatch.setattr(core.time, 'time', lambda: now[0])
    return now


def _tries_left(limiter: RateLimiter, key: str = 'ip') -> int:
    tries = 0
    while not limiter.retry_after(key):
        limiter.fail(key)
        tries += 1
    return tries


def test_ten_tries_in_five_minutes_unless_told_otherwise(monkeypatch, clock):
    monkeypatch.delenv('DOWNTIFY_LOGIN_ATTEMPTS', raising=False)
    monkeypatch.delenv('DOWNTIFY_LOGIN_WINDOW_MINUTES', raising=False)
    limiter = login_limiter_from_env()

    assert _tries_left(limiter) == 10
    clock[0] += 299
    assert limiter.retry_after('ip') > 0
    clock[0] += 2
    assert limiter.retry_after('ip') == 0


def test_the_environment_sets_five_tries_an_hour(monkeypatch, clock):
    monkeypatch.setenv('DOWNTIFY_LOGIN_ATTEMPTS', '5')
    monkeypatch.setenv('DOWNTIFY_LOGIN_WINDOW_MINUTES', ' 60 ')
    limiter = login_limiter_from_env()

    assert _tries_left(limiter) == 5
    clock[0] += 3500
    assert 0 < limiter.retry_after('ip') <= 101
    clock[0] += 101
    assert limiter.retry_after('ip') == 0


@pytest.mark.parametrize('value', ['0', '-3', 'five', '1.5', '100000'])
def test_a_useless_number_falls_back_to_the_default(monkeypatch, value):
    monkeypatch.setenv('DOWNTIFY_LOGIN_ATTEMPTS', value)
    assert _tries_left(login_limiter_from_env()) == 10


def test_failures_survive_a_restart(monkeypatch, store):
    monkeypatch.setenv('DOWNTIFY_LOGIN_ATTEMPTS', '3')
    before = login_limiter_from_env(store)
    before.fail('a')
    before.fail('a')
    assert _tries_left(before, 'b') == 3

    after = login_limiter_from_env(store)

    assert after.retry_after('b') > 0
    assert _tries_left(after, 'a') == 1


def test_signing_in_clears_the_saved_failures_too(monkeypatch, store):
    monkeypatch.setenv('DOWNTIFY_LOGIN_ATTEMPTS', '2')
    limiter = login_limiter_from_env(store)
    assert _tries_left(limiter) == 2
    limiter.reset('ip')

    assert store.login_failures() == {}
    assert login_limiter_from_env(store).retry_after('ip') == 0


def test_failures_that_ran_out_are_not_kept(store, clock):
    limiter = login_limiter_from_env(store)
    limiter.fail('old')
    clock[0] += 301
    limiter.fail('new')

    assert set(store.login_failures()) == {'new'}


def test_a_lower_limit_after_a_restart_counts_from_the_latest_tries(clock):
    saved = {'ip': [clock[0] - 200, clock[0] - 100, clock[0] - 10]}
    limiter = RateLimiter(2, 300, load=lambda: saved)

    # Free again once the last but one runs out.
    assert limiter.retry_after('ip') == 201


def test_a_clock_set_back_does_not_lock_anyone_out_for_longer(clock):
    saved = {'ip': [clock[0] + 90_000]}
    limiter = RateLimiter(1, 300, load=lambda: saved)

    assert limiter.retry_after('ip') <= 301
    clock[0] -= 90_000
    assert limiter.retry_after('ip') <= 301


def test_only_the_most_recent_addresses_are_saved(monkeypatch, store, clock):
    monkeypatch.setattr(RateLimiter, '_MAX_SAVED', 2)
    limiter = login_limiter_from_env(store)
    for address in ('a', 'b', 'c'):
        clock[0] += 1
        limiter.fail(address)

    assert set(store.login_failures()) == {'b', 'c'}


def test_it_still_counts_when_saving_fails():
    def broken(_failures):
        raise OSError('disk full')

    limiter = RateLimiter(2, 300, save=broken)
    assert _tries_left(limiter) == 2


@pytest.mark.parametrize('saved', ['nonsense', '[]', '{"ip": 3}', 'null'])
def test_unreadable_saved_failures_are_ignored(store, saved):
    with store._connect() as conn:
        conn.execute(
            'INSERT INTO auth_config (key, value) '
            "VALUES ('login_failures', ?)",
            (saved,),
        )
    assert store.login_failures() == {}


def test_the_clock_is_the_wall_clock(store):
    limiter = login_limiter_from_env(store)
    limiter.fail('ip')
    assert abs(store.login_failures()['ip'][0] - time.time()) < 5
