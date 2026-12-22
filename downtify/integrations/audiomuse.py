"""AudioMuse-AI: which songs of the library sound alike.

`AudioMuse-AI <https://github.com/NeptuneHub/AudioMuse-AI>`_ is a server of
the user's own that listens to every song of their Navidrome, Jellyfin or
other media server and can then name the ones closest to a given song. With
its address (and API token) in Settings > Apps, Downtify asks it for the songs
like one of the library's (:func:`similar_songs`); which files those are is
worked out by :mod:`downtify.library.sounds_like`.

Only ``GET`` requests are made: nothing is changed or started there.

* ``/api/similar_tracks`` - the closest songs to one, by title and artist
  (AudioMuse-AI finds it by exact name, then by names containing them).
* ``/api/search_tracks`` and ``/api/version`` - the connection test.
"""

from __future__ import annotations

from typing import Any, Optional

import httpx
from loguru import logger

DEFAULT_SETTINGS: dict[str, Any] = {'enabled': False, 'url': '', 'token': ''}

#: AudioMuse-AI's own error number for "The search index is empty": it can
#: compare songs only once an analysis has finished.
_INDEX_EMPTY = 3002

#: Seconds a search may take. The first one after AudioMuse-AI started reads
#: its index from the database.
TIMEOUT = 30.0
#: Seconds each request of the connection test may take.
TEST_TIMEOUT = 8.0


class AudioMuseError(RuntimeError):
    """AudioMuse-AI gave no answer to use. ``code`` says why:
    ``unreachable``, ``timeout``, ``bad_url``, ``bad_token``,
    ``not_audiomuse``, ``setup_required`` (its own first setup isn't done),
    ``not_ready`` (its first analysis isn't), ``not_analysed`` (it doesn't
    know the song, or not how it sounds yet) or ``failed``."""

    def __init__(self, code: str, detail: str = '') -> None:
        super().__init__(code)
        self.code = code
        #: A short fact for the settings test (an HTTP status).
        self.detail = detail


def normalize_settings(raw: Any) -> dict[str, Any]:
    """The ``audiomuse`` setting as stored: ``{enabled, url, token}``."""

    data = raw if isinstance(raw, dict) else {}
    return {
        'enabled': data.get('enabled') is True,
        'url': str(data.get('url') or '').strip().rstrip('/'),
        'token': str(data.get('token') or '').strip(),
    }


def ready(cfg: dict[str, Any]) -> bool:
    return bool(cfg['enabled'] and cfg['url'])


def _send(url: str, **kwargs: Any) -> httpx.Response:
    """The one place that touches the network (tests replace it)."""

    return httpx.get(url, **kwargs)


def _get(
    cfg: dict[str, Any],
    path: str,
    params: Optional[dict[str, Any]] = None,
    timeout: float = TIMEOUT,
) -> Any:
    """The JSON answer to a request, else :class:`AudioMuseError`."""

    headers = {'Accept': 'application/json'}
    if cfg['token']:
        headers['Authorization'] = f'Bearer {cfg["token"]}'
    try:
        resp = _send(
            cfg['url'] + path, params=params, headers=headers, timeout=timeout
        )
    except httpx.TimeoutException as exc:
        raise AudioMuseError('timeout') from exc
    except (httpx.InvalidURL, httpx.UnsupportedProtocol) as exc:
        raise AudioMuseError('bad_url') from exc
    except httpx.HTTPError as exc:
        raise AudioMuseError('unreachable') from exc
    status = str(resp.status_code)
    if resp.status_code == 401:
        raise AudioMuseError('bad_token', status)
    if resp.status_code == 403:
        # A token may do everything there: only a server nobody has set up
        # yet answers this.
        raise AudioMuseError('setup_required', status)
    try:
        body = resp.json()
    except ValueError as exc:
        # A web page: a proxy whose AudioMuse-AI is down, else the address
        # is some other server's.
        down = resp.status_code in {502, 503, 504}
        raise AudioMuseError(
            'unreachable' if down else 'not_audiomuse', status
        ) from exc
    if resp.status_code == 404:
        # Its own "not found" names an error; anything else has no such
        # address, so it isn't AudioMuse-AI.
        known = isinstance(body, dict) and 'error' in body
        raise AudioMuseError(
            'not_analysed' if known else 'not_audiomuse', status
        )
    if resp.status_code != 200:
        empty = (
            isinstance(body, dict) and body.get('error_code') == _INDEX_EMPTY
        )
        raise AudioMuseError('not_ready' if empty else 'failed', status)
    return body


def similar_songs(
    cfg: dict[str, Any], title: str, artists: list[str], count: int
) -> list[dict[str, str]]:
    """The *count* songs closest to *title*, closest first, as ``{title,
    artist, album}``. *artists* are the names to try, in order: media
    servers write several artists each their own way."""

    rows: Any = None
    for position, artist in enumerate(artists, start=1):
        try:
            rows = _get(
                cfg,
                '/api/similar_tracks',
                {'title': title, 'artist': artist, 'n': count},
            )
            break
        except AudioMuseError as exc:
            if exc.code != 'not_analysed' or position == len(artists):
                raise
    if not isinstance(rows, list):
        raise AudioMuseError('not_analysed' if not artists else 'failed')
    return [
        {
            'title': str(row.get('title') or ''),
            'artist': str(row.get('author') or ''),
            'album': str(row.get('album') or ''),
        }
        for row in rows
        if isinstance(row, dict)
    ]


def check_audiomuse(cfg: dict[str, Any]) -> dict[str, Any]:
    """Test the settings as they stand in the form; the answer has the
    shape of :mod:`downtify.integrations.check`'s."""

    def answer(ok: bool, server: str, *checks: dict[str, str]):
        return {'ok': ok, 'server': server, 'checks': list(checks)}

    def fail(check_id: str, code: str, detail: str = '') -> dict[str, str]:
        return {
            'id': check_id,
            'status': 'fail',
            'code': code,
            'detail': detail,
        }

    fine = [
        {'id': check_id, 'status': 'ok', 'code': '', 'detail': ''}
        for check_id in ('connection', 'auth')
    ]
    if not cfg['url']:
        return answer(False, '', fail('config', 'missing'))
    try:
        # Every version has this one; it needs the token like the rest.
        songs = _get(
            cfg,
            '/api/search_tracks',
            {'search_query': 'a', 'end': 1},
            TEST_TIMEOUT,
        )
        if not isinstance(songs, list):
            raise AudioMuseError('not_audiomuse')
    except AudioMuseError as exc:
        logger.info('AudioMuse-AI check failed: {}', exc.code)
        if exc.code == 'bad_token':
            return answer(False, '', fine[0], fail('auth', 'bad_token'))
        code = {'failed': 'http_error', 'not_analysed': 'not_audiomuse'}.get(
            exc.code, exc.code
        )
        return answer(False, '', fail('connection', code, exc.detail))
    try:
        # Since 3.6.
        version = _get(cfg, '/api/version', timeout=TEST_TIMEOUT)
        name = str(version.get('app_version') or '')
    except (AudioMuseError, AttributeError):
        name = ''
    return answer(True, f'AudioMuse-AI {name}'.strip(), *fine)
