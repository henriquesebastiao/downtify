"""Tests for the Deezer-chart discovery endpoint and the download-request
bypass its tracks rely on (a Deezer track link isn't a URL this app can
resolve, so a ``source: 'deezer'`` row is taken from the request body
as-is - the same escape hatch a slskd text-search stub uses)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from downtify.metadata import deezer
from downtify.services import downloads as download_service
from downtify.web.routes import discover as discover_routes

# ── discover_chart_endpoint ─────────────────────────────────────────────


def test_discover_chart_endpoint_returns_deezer_data(monkeypatch):
    chart = {'tracks': [{'song_id': 'deezer-1'}], 'albums': [], 'artists': []}
    monkeypatch.setattr(deezer, 'fetch_chart', lambda limit: chart)
    assert discover_routes.discover_chart_endpoint(limit=25) == chart


def test_discover_chart_endpoint_translates_value_error(monkeypatch):
    def boom(limit):
        raise ValueError('Could not reach Deezer')

    monkeypatch.setattr(deezer, 'fetch_chart', boom)
    with pytest.raises(HTTPException) as exc_info:
        discover_routes.discover_chart_endpoint(limit=25)
    assert exc_info.value.status_code == 502


# ── _song_from_download_request ─────────────────────────────────────────


def test_song_from_download_request_uses_deezer_hints_as_is(monkeypatch):
    def unexpected_resolve(url):
        raise AssertionError('a Deezer row must not go through URL parsing')

    monkeypatch.setattr(
        download_service, '_song_for_download', unexpected_resolve
    )

    hints = {
        'song_id': 'deezer-111',
        'name': 'Chart Track',
        'artists': ['Main Artist'],
        'url': 'https://www.deezer.com/track/111',
        'source': 'deezer',
    }
    assert (
        download_service.song_from_download_request(hints['url'], hints)
        == hints
    )


def test_song_from_download_request_still_resolves_other_sources(
    monkeypatch,
):
    resolved = {'song_id': 'abc', 'name': 'Resolved'}
    monkeypatch.setattr(
        download_service, '_song_for_download', lambda url: dict(resolved)
    )

    result = download_service.song_from_download_request(
        'https://open.spotify.com/track/abc', None
    )
    assert result == resolved
