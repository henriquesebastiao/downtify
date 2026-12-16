"""The AI helper beyond the Doctor: the rest of Downtify, as MCP tools.

:mod:`downtify.doctor.ai` started as the Doctor's helper. This module
lets the same assistant look after the whole library: what is running
and waiting, the download queue and what failed, watches and what they
still miss, scans that find songs to convert, re-download, complete or
upgrade, and the jobs that fix them.

Every tool here calls Downtify's own API, in-process and as the admin
who started the helper (:func:`call_api`), so each one keeps the checks
the web page has: the maintenance turns, "check again first" locks, the
music trash, storage quotas. Nothing is re-implemented.

Tools come in three kinds:

* **read** tools and **checks** (scans that change nothing) run at once;
* **stop** tools pause or stop a running task, also at once;
* **change** tools (downloads, conversions, upgrades, playlist edits,
  restores...) become a suggestion card in Settings > Doctor > AI
  helper that the admin applies, unless the admin switched on "Let the
  assistant make the changes you agree to in the chat" *and* the
  assistant says the user agreed: then they run now.
"""

from __future__ import annotations

import json
from typing import Any, Optional
from urllib.parse import urlencode

from fastapi import HTTPException
from loguru import logger
from starlette.middleware.exceptions import ExceptionMiddleware

from downtify.auth.core import ADMIN, ROLE_ADMIN, Principal
from downtify.doctor import ai as doctor_ai
from downtify.doctor.ai import ToolError, helper
from downtify.services import state as app_state

#: Rows a list shows by default, and at most.
LIST_DEFAULT = 50
LIST_MAX = 500

#: Names a change card lists before "and N more".
DETAILS_MAX = 20

#: Most files, albums or ids one change tool takes.
ITEMS_MAX = 500

# ---------------------------------------------------------------------------
# Calling Downtify's own API
# ---------------------------------------------------------------------------

#: The web app, remembered from the first MCP request.
_app: Any = None


def bind_app(app: Any) -> None:
    """Remember the app the MCP endpoint runs in (each request calls it)."""

    global _app  # noqa: PLW0603
    _app = app


def _inner(app: Any) -> Any:
    """The app below the middleware (sign-in, traffic, ETags...): the
    exception handlers and the routes. The tools act as the admin who
    started the helper, already known, so sign-in is not asked again."""

    layer = app.middleware_stack
    if layer is None:
        layer = app.middleware_stack = app.build_middleware_stack()
    for _ in range(50):
        if isinstance(layer, ExceptionMiddleware):
            return layer
        # Starlette's middleware keep the next layer as ``app``, some of
        # Downtify's own as ``_app``.
        layer = getattr(layer, 'app', None) or getattr(layer, '_app', None)
        if layer is None:
            break
    raise RuntimeError('The app has no exception layer to call')


def _principal() -> Principal:
    user_id = int(helper.user_id or 0)
    auth = app_state.state.auth
    user = auth.users.get(user_id) if auth is not None and user_id else None
    if user is None or user.get('role') != ROLE_ADMIN:
        raise ToolError(
            'The admin who started the AI helper is no longer an admin. '
            'Ask an admin to start it again.'
        )
    return Principal(
        'device',
        ADMIN,
        'ai-helper',
        user_id,
        str(user.get('username') or ''),
        ROLE_ADMIN,
    )


async def call_api(
    method: str,
    path: str,
    *,
    params: Optional[dict[str, Any]] = None,
    body: Any = None,
) -> Any:
    """Call one of Downtify's API routes as the helper's admin and give
    back its JSON answer. A refusal (status 400 and up) is raised as the
    route's own :class:`HTTPException`."""

    if _app is None:
        raise ToolError('Downtify is still starting: try again.')
    app = _inner(_app)
    query = urlencode(
        {k: v for k, v in (params or {}).items() if v is not None},
        doseq=True,
    )
    data = b'' if body is None else json.dumps(body).encode('utf-8')
    scope = {
        'type': 'http',
        'asgi': {'version': '3.0', 'spec_version': '2.3'},
        'http_version': '1.1',
        'method': method.upper(),
        'scheme': 'http',
        'path': path,
        'raw_path': path.encode('utf-8'),
        'root_path': '',
        'query_string': query.encode('ascii'),
        'headers': [
            (b'host', b'downtify-ai-helper'),
            (b'content-type', b'application/json'),
            (b'content-length', str(len(data)).encode('ascii')),
        ],
        'client': ('127.0.0.1', 0),
        'server': ('downtify-ai-helper', 80),
        'app': _app,
        'state': {'principal': _principal()},
    }
    sent = False

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if not sent:
            sent = True
            return {'type': 'http.request', 'body': data, 'more_body': False}
        return {'type': 'http.disconnect'}

    status = 500
    chunks: list[bytes] = []

    async def send(message: dict[str, Any]) -> None:
        nonlocal status
        if message['type'] == 'http.response.start':
            status = int(message['status'])
        elif message['type'] == 'http.response.body':
            chunks.append(message.get('body') or b'')

    await app(scope, receive, send)
    raw = b''.join(chunks)
    try:
        answer = json.loads(raw.decode('utf-8')) if raw else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        answer = raw.decode('utf-8', 'replace')[:2000]
    if status >= 400:
        detail = answer.get('detail') if isinstance(answer, dict) else answer
        raise HTTPException(status, detail=detail)
    return answer


#: Refusals of the library routes the assistant can act on itself.
_HINTS = {
    'formats_none': (
        'No formats given, and none saved under "Avoid formats" in '
        'Settings: pass "formats", for example ["flac", "wav"].'
    ),
    'trash_not_configured': (
        'The music trash is off on this server, so there is nothing to '
        'list or restore.'
    ),
}


def _refusal(exc: HTTPException) -> ToolError:
    """A route's refusal, in words the assistant can pass on."""

    detail = exc.detail
    if isinstance(detail, dict) and detail.get('code') in _HINTS:
        return ToolError(_HINTS[detail['code']])
    if isinstance(detail, dict):
        known = doctor_ai._http_error(exc)
        if not str(known).startswith('Downtify refused:'):
            return known
        text = detail.get('message') or detail.get('code') or detail
        return ToolError(f'Downtify refused ({exc.status_code}): {text}')
    if isinstance(detail, list):
        # A request the route could not read (422): its field errors.
        text = '; '.join(
            str(d.get('msg') if isinstance(d, dict) else d) for d in detail
        )
        return ToolError(f'Downtify refused ({exc.status_code}): {text}')
    return ToolError(f'Downtify refused ({exc.status_code}): {detail}')


async def _api(method: str, path: str, **kwargs: Any) -> Any:
    try:
        return await call_api(method, path, **kwargs)
    except HTTPException as exc:
        raise _refusal(exc) from None


# ---------------------------------------------------------------------------
# Shaping answers
# ---------------------------------------------------------------------------


def _limit(args: dict[str, Any]) -> tuple[int, int]:
    limit = doctor_ai._int_arg(args, 'limit', LIST_DEFAULT, LIST_MAX)
    offset = doctor_ai._int_arg(args, 'offset', 0, 10_000_000)
    return offset, limit or LIST_DEFAULT


def _trim(data: Any, offset: int = 0, limit: int = LIST_DEFAULT) -> Any:
    """*data* with every long list cut to a page: ``offset``/``limit``
    on lists of rows, and a ``<name>_total`` next to each one cut."""

    if isinstance(data, list):
        return [_trim(v, 0, limit) for v in data[offset : offset + limit]]
    if not isinstance(data, dict):
        return data
    out: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, list) and len(value) > limit:
            out[key] = _trim(value, offset, limit)
            out[f'{key}_total'] = len(value)
        else:
            out[key] = _trim(value, 0, limit)
    return out


def _list_arg(args: dict[str, Any], name: str, *, least: int = 1) -> list[str]:
    raw = args.get(name)
    if not isinstance(raw, list):
        raise ToolError(f'"{name}" must be a list.')
    items = list(
        dict.fromkeys(str(v).strip() for v in raw if str(v or '').strip())
    )
    if len(items) < least:
        raise ToolError(f'Give at least {least} item(s) in "{name}".')
    if len(items) > ITEMS_MAX:
        raise ToolError(f'At most {ITEMS_MAX} items in "{name}" at a time.')
    return items


def _text_arg(args: dict[str, Any], name: str, top: int = 1000) -> str:
    value = str(args.get(name) or '').strip()
    if not value:
        raise ToolError(f'Give "{name}".')
    return value[:top]


# ---------------------------------------------------------------------------
# Changes: run now, or wait as a card for the admin's Apply
# ---------------------------------------------------------------------------

#: One API call of a change: ``(method, path, params, body)``.
Call = tuple[str, str, Optional[dict[str, Any]], Any]


#: A pseudo method: download the link in ``path`` (resolved when the
#: change runs, so a card holds the link, not every song of it).
DOWNLOAD = 'DOWNLOAD'


async def _run_calls(calls: list[Call]) -> Any:
    """Make a change's calls in order. When a later one is refused,
    the refusal says the earlier ones were done (a playlist created,
    then a song that couldn't be added): they are not undone."""

    result: Any = None
    for done, (method, path, params, body) in enumerate(calls):
        try:
            if method == DOWNLOAD:
                result = await _download_link(path)
            else:
                result = await call_api(method, path, params=params, body=body)
        except HTTPException as exc:
            if not done:
                raise
            detail = exc.detail
            if isinstance(detail, dict):
                detail = detail.get('message') or detail.get('code')
            raise HTTPException(
                exc.status_code,
                detail=(
                    f'{detail} (step {done + 1} of {len(calls)}; the '
                    'steps before it were done)'
                ),
            ) from None
    return result


def _doctor_job(result: Any) -> Optional[dict[str, Any]]:
    """The Doctor job a change started, when it started one (the card
    then follows it until it ends)."""

    if isinstance(result, dict) and result.get('state') == 'running':
        job = doctor_ai._doctor()._public_job()
        if job and job.get('id') == result.get('id'):
            return job
    return None


async def _change(
    args: dict[str, Any],
    *,
    action: str,
    calls: list[Call],
    count: int = 0,
    details: Optional[list[str]] = None,
    follow: str = '',
) -> dict[str, Any]:
    """Run a change now (allowed, and the user agreed), else add it as a
    card waiting for Apply. *action* names it for the page (its label
    is ``doctor.ai.action.<action>``), *count* and *details* say what
    it touches, *follow* tells the assistant where to watch it."""

    reason = doctor_ai._reason_arg(args)
    details = [str(d) for d in (details or [])]
    if helper.can_apply and args.get('user_agreed') is True:
        try:
            result = await _run_calls(calls)
        except HTTPException as exc:
            raise _refusal(exc) from None
        logger.info('ai helper: assistant ran {} ({})', action, count)
        return {
            'done': True,
            'action': action,
            'result': _trim(result),
            'note': follow or 'Done.',
        }
    try:
        entry = helper.add({
            'kind': 'actions',
            'decision': action,
            'action': action,
            'paths': [],
            'reason': reason,
            'count': count,
            'details': details[:DETAILS_MAX],
            'more': max(0, len(details) - DETAILS_MAX),
            'calls': [list(c) for c in calls],
            'follow': follow,
        })
    except ValueError:
        raise ToolError('Too many waiting suggestions.') from None
    why = (
        'the user has not switched on "Let the assistant make the changes '
        'you agree to in the chat"'
        if not helper.can_apply
        else 'user_agreed was not true'
    )
    return {
        'done': False,
        'suggestion': entry['id'],
        'action': action,
        'note': (
            f'Not run yet ({why}): it waits in Downtify under Settings > '
            'Doctor > AI helper for the user to press Apply.'
        ),
    }


def _action_steps(
    chosen: list[dict[str, Any]], _user_id: int
) -> list[doctor_ai.Step]:
    """Each waiting change as its own step, one after the other."""

    def starter(suggestion: dict[str, Any]):
        calls = [tuple(c) for c in suggestion.get('calls') or []]

        async def start() -> Optional[dict[str, Any]]:
            return _doctor_job(await _run_calls(calls))

        return start

    return [([s['id']], starter(s)) for s in chosen]


doctor_ai.APPLIERS['actions'] = _action_steps


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------


async def tool_get_library_summary(_args: dict[str, Any]) -> dict[str, Any]:
    summary = await _api('GET', '/api/library/summary')
    return _trim(summary, 0, 10)


async def tool_get_storage(args: dict[str, Any]) -> dict[str, Any]:
    days = doctor_ai._int_arg(args, 'days', 30, 3650) or 30
    return _trim(
        await _api('GET', '/api/library/usage', params={'days': days})
    )


async def tool_get_tasks(_args: dict[str, Any]) -> dict[str, Any]:
    maintenance = await _api('GET', '/api/maintenance')
    queue = await _api('GET', '/api/queue/state')
    return {'maintenance': _trim(maintenance, 0, 20), 'download_queue': queue}


async def tool_get_download_queue(args: dict[str, Any]) -> dict[str, Any]:
    offset, limit = _limit(args)
    rows = await _api('GET', '/api/queue')
    rows = rows if isinstance(rows, list) else []
    counts: dict[str, int] = {}
    for row in rows:
        status = str(row.get('status') or 'unknown')
        counts[status] = counts.get(status, 0) + 1
    wanted = str(args.get('status') or '').strip()
    if wanted:
        rows = [r for r in rows if str(r.get('status') or '') == wanted]
    keys = ('song_id', 'status', 'name', 'artist', 'album', 'url', 'message')
    return {
        'state': await _api('GET', '/api/queue/state'),
        'counts': counts,
        'total': len(rows),
        'jobs': [
            {k: r.get(k) for k in keys if r.get(k) not in {None, ''}}
            for r in rows[offset : offset + limit]
        ],
    }


async def tool_get_failed_downloads(args: dict[str, Any]) -> dict[str, Any]:
    offset, limit = _limit(args)
    return _trim(await _api('GET', '/api/queue/missing'), offset, limit)


async def tool_search_online(args: dict[str, Any]) -> dict[str, Any]:
    query = _text_arg(args, 'query', 300)
    found = await _api('GET', '/api/songs/search', params={'query': query})
    return {
        'songs': _trim(found, 0, doctor_ai._int_arg(args, 'limit', 20, 50))
    }


async def tool_look_up_link(args: dict[str, Any]) -> dict[str, Any]:
    url = _text_arg(args, 'url', 2000)
    offset, limit = _limit(args)
    found = await _api('GET', '/api/url/resolve', params={'url': url})
    return _trim(found, offset, limit)


async def tool_list_watches(args: dict[str, Any]) -> dict[str, Any]:
    offset, limit = _limit(args)
    watches = await _api('GET', '/api/monitor/playlists')
    progress = await _api('GET', '/api/monitor/progress')
    keys = (
        'id',
        'name',
        'kind',
        'url',
        'enabled',
        'interval_minutes',
        'last_checked',
        'last_error',
        'track_count',
    )
    rows = watches if isinstance(watches, list) else []
    return {
        'total': len(rows),
        'watches': [
            {k: w.get(k) for k in keys if w.get(k) not in {None, ''}}
            for w in rows[offset : offset + limit]
        ],
        'progress': _trim(progress, 0, LIST_MAX),
    }


async def tool_get_wanted(args: dict[str, Any]) -> dict[str, Any]:
    offset, limit = _limit(args)
    return _trim(await _api('GET', '/api/monitor/wanted'), offset, limit)


async def tool_list_incomplete_playlists(
    args: dict[str, Any],
) -> dict[str, Any]:
    offset, limit = _limit(args)
    found = await _api('GET', '/api/playlists/incomplete')
    return _trim(found, offset, limit)


#: Scans whose findings the Doctor keeps (``GET /api/doctor``'s ``last``).
DOCTOR_RESULTS = ('formats', 'broken', 'albums', 'convert', 'redownload')


async def tool_get_scan_results(args: dict[str, Any]) -> dict[str, Any]:
    section = str(args.get('scan') or '')
    if section not in DOCTOR_RESULTS:
        raise ToolError(f'"scan" must be one of {", ".join(DOCTOR_RESULTS)}.')
    offset, limit = _limit(args)
    doctor = await _api('GET', '/api/doctor')
    job = doctor.get('job') or {}
    last = (doctor.get('last') or {}).get(section) or {}
    running = job.get('kind') == section and job.get('state') == 'running'
    return {
        'running': running,
        'progress': job.get('progress') if running else None,
        'checked_at': last.get('at') or None,
        'out_of_date': section in (doctor.get('stale') or []),
        'result': _trim(last.get('result'), offset, limit),
    }


async def tool_get_low_bitrate(args: dict[str, Any]) -> dict[str, Any]:
    offset, limit = _limit(args)
    params = {}
    if args.get('threshold') is not None:
        params['threshold'] = doctor_ai._int_arg(args, 'threshold', 192, 2000)
    found = await _api('GET', '/api/library/low-bitrate', params=params)
    return _trim(found, offset, limit)


#: Status of each long task, for get_task_status.
_STATUS_PATHS = {
    'library_upgrade': '/api/library/upgrade',
    'youtube_upgrade': '/api/library/youtube-upgrade',
    'loudness': '/api/library/loudness/status',
    'ratings': '/api/navidrome/ratings',
    'wanted': '/api/monitor/wanted/job',
}


async def tool_get_task_status(args: dict[str, Any]) -> dict[str, Any]:
    task = str(args.get('task') or '')
    path = _STATUS_PATHS.get(task)
    if path is None:
        raise ToolError(f'"task" must be one of {", ".join(_STATUS_PATHS)}.')
    offset, limit = _limit(args)
    return _trim(await _api('GET', path), offset, limit)


async def tool_list_trash(args: dict[str, Any]) -> dict[str, Any]:
    offset, limit = _limit(args)
    params = {'offset': offset, 'limit': min(limit, 100)}
    search = str(args.get('search') or '').strip()
    if search:
        params['search'] = search[:200]
    return await _api('GET', '/api/v1/library/trash', params=params)


# ---------------------------------------------------------------------------
# Checks: scans that change nothing, run at once
# ---------------------------------------------------------------------------


def _started(result: Any, follow: str) -> dict[str, Any]:
    if isinstance(result, dict) and result.get('state') == 'waiting':
        note = (
            'Waiting for its turn behind other heavy jobs (see get_tasks); '
            f'it starts by itself. {follow}'
        )
    else:
        note = f'Started. {follow}'
    return {'result': _trim(result, 0, 20), 'note': note}


async def tool_find_formats_to_convert(
    args: dict[str, Any],
) -> dict[str, Any]:
    formats = args.get('formats')
    body = {'formats': [str(f) for f in formats]} if formats else {}
    result = await _api('POST', '/api/doctor/formats/scan', body=body)
    return _started(result, 'Read the list with get_scan_results("formats").')


async def tool_find_broken_songs(args: dict[str, Any]) -> dict[str, Any]:
    body = {'thorough': args.get('thorough') is True}
    result = await _api('POST', '/api/doctor/broken/scan', body=body)
    return _started(result, 'Read the list with get_scan_results("broken").')


async def tool_find_incomplete_albums(args: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {'compilations': args.get('compilations') is True}
    if args.get('min_songs') is not None:
        body['min_songs'] = doctor_ai._int_arg(args, 'min_songs', 1, 100) or 1
    result = await _api('POST', '/api/doctor/albums/scan', body=body)
    return _started(result, 'Read the list with get_scan_results("albums").')


async def tool_scan_library_upgrade(args: dict[str, Any]) -> dict[str, Any]:
    body = {}
    if isinstance(args.get('categories'), list):
        body['categories'] = [str(c) for c in args['categories']]
    result = await _api('POST', '/api/library/upgrade/scan', body=body)
    return _started(
        result,
        'Follow it with get_task_status("library_upgrade"); then '
        'upgrade_library fixes what it found.',
    )


async def tool_find_better_copies(args: dict[str, Any]) -> dict[str, Any]:
    files = _list_arg(args, 'files')
    body = {
        'files': files,
        'include_lossless': args.get('include_lossless') is True,
    }
    result = await _api('POST', '/api/library/low-bitrate/search', body=body)
    return _started(
        result,
        'It searches Soulseek in the background: read the candidates '
        'with get_low_bitrate, then replace_low_bitrate.',
    )


async def tool_check_wanted(_args: dict[str, Any]) -> dict[str, Any]:
    result = await _api('POST', '/api/monitor/wanted/check-all')
    return _started(result, 'Follow it with get_task_status("wanted").')


# ---------------------------------------------------------------------------
# Stop and pause: at once, they never change the library
# ---------------------------------------------------------------------------

_STOPS: dict[str, Call] = {
    'downloads': ('POST', '/api/queue/pause', None, None),
    'library_upgrade': ('POST', '/api/library/upgrade/pause', None, None),
    'youtube_upgrade': (
        'POST',
        '/api/library/youtube-upgrade/stop',
        None,
        None,
    ),
    'loudness': ('POST', '/api/library/loudness/pause', None, None),
    'ratings': ('POST', '/api/navidrome/ratings/cancel', None, None),
    'wanted': ('POST', '/api/monitor/wanted/stop', None, None),
    'doctor': ('POST', '/api/doctor/cancel', None, None),
}


async def tool_stop_task(args: dict[str, Any]) -> dict[str, Any]:
    task = str(args.get('task') or '')
    call = _STOPS.get(task)
    if call is None:
        raise ToolError(f'"task" must be one of {", ".join(_STOPS)}.')
    method, path, params, body = call
    result = await _api(method, path, params=params, body=body)
    return {'stopped': task, 'result': _trim(result, 0, 20)}


async def tool_resume_download_queue(_args: dict[str, Any]) -> dict[str, Any]:
    return {'result': await _api('POST', '/api/queue/resume')}


# ---------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------


def _song_label(song: dict[str, Any]) -> str:
    artists = song.get('artists') or song.get('artist') or ''
    if isinstance(artists, list):
        artists = ', '.join(str(a) for a in artists)
    name = song.get('name') or song.get('title') or song.get('url') or ''
    return f'{artists} - {name}'.strip(' -')


def _is_playlist_link(url: str) -> bool:
    return '/playlist' in url or 'list=' in url


async def _songs_of(url: str) -> list[dict[str, Any]]:
    found = await call_api('GET', '/api/song/url', params={'url': url})
    songs = found if isinstance(found, list) else [found]
    return [s for s in songs if isinstance(s, dict)]


async def _download_link(url: str) -> Any:
    """Queue every song of *url*, as the page's download box does, but
    skipping songs the library already holds."""

    songs = await _songs_of(url)
    if not songs:
        raise HTTPException(404, detail='No songs behind this link')
    playlist = _is_playlist_link(url)
    body = {
        'songs': [
            {**s, 'downtify_playlist_url': url, 'downtify_track_order': i}
            if playlist
            else s
            for i, s in enumerate(songs)
        ],
        'playlist_url': url if playlist else '',
        'generate_m3u': playlist,
        'skip_if_in_library': True,
    }
    return await call_api('POST', '/api/download/batch', body=body)


async def tool_download(args: dict[str, Any]) -> dict[str, Any]:
    url = _text_arg(args, 'url', 2000)
    try:
        songs = await _songs_of(url)
    except HTTPException as exc:
        raise _refusal(exc) from None
    if not songs:
        raise ToolError('Downtify found no songs behind this link.')
    return await _change(
        args,
        action='download',
        calls=[(DOWNLOAD, url, None, None)],
        count=len(songs),
        details=[url, *(_song_label(s) for s in songs)],
        follow=(
            'Songs already in the library are skipped. Follow it with '
            'get_download_queue.'
        ),
    )


async def tool_download_playlist_missing(
    args: dict[str, Any],
) -> dict[str, Any]:
    playlist_id = str(args.get('spotify_playlist_id') or '').strip()
    url = str(args.get('playlist_url') or '').strip()
    if not playlist_id and not url:
        raise ToolError('Give "spotify_playlist_id" or "playlist_url".')
    body = {'spotify_playlist_id': playlist_id, 'playlist_url': url}
    return await _change(
        args,
        action='playlist_missing',
        calls=[
            (
                'POST',
                '/api/playlists/incomplete/download-missing',
                None,
                body,
            )
        ],
        count=1,
        details=[playlist_id or url],
        follow='Follow it with get_download_queue.',
    )


async def tool_download_wanted(args: dict[str, Any]) -> dict[str, Any]:
    return await _change(
        args,
        action='wanted',
        calls=[('POST', '/api/monitor/wanted/download-all', None, None)],
        follow='Follow it with get_task_status("wanted").',
    )


async def tool_watch(args: dict[str, Any]) -> dict[str, Any]:
    url = _text_arg(args, 'url', 2000)
    body: dict[str, Any] = {'url': url}
    hours = args.get('every_hours')
    if hours is not None:
        body['interval_minutes'] = 60 * (
            doctor_ai._int_arg(args, 'every_hours', 24, 24 * 30) or 1
        )
    if args.get('new_only') is True:
        body['new_only'] = True
    return await _change(
        args,
        action='watch',
        calls=[('POST', '/api/monitor/playlists', None, body)],
        count=1,
        details=[url],
        follow=(
            'The first check starts at once and downloads what is '
            'missing; see list_watches.'
        ),
    )


async def tool_check_watch_now(args: dict[str, Any]) -> dict[str, Any]:
    ids = [int(i) for i in _list_arg(args, 'watch_ids') if str(i).isdigit()]
    if not ids:
        raise ToolError('"watch_ids" are numbers from list_watches.')
    return await _change(
        args,
        action='check_watch',
        calls=[
            ('POST', f'/api/monitor/playlists/{i}/check', None, None)
            for i in ids
        ],
        count=len(ids),
        details=[str(i) for i in ids],
        follow='New songs go to the download queue: see get_download_queue.',
    )


async def tool_convert_to_mp3(args: dict[str, Any]) -> dict[str, Any]:
    files = _list_arg(args, 'files')
    return await _change(
        args,
        action='convert',
        calls=[
            ('POST', '/api/doctor/formats/convert', None, {'files': files})
        ],
        count=len(files),
        details=files,
        follow=(
            'A Doctor job; see get_scan_results("convert"). Each MP3 '
            "takes over the old file's playlists, likes and watches; the "
            'old file goes to the music trash when it is on.'
        ),
    )


async def tool_redownload_broken(args: dict[str, Any]) -> dict[str, Any]:
    files = _list_arg(args, 'files')
    return await _change(
        args,
        action='redownload',
        calls=[
            ('POST', '/api/doctor/broken/redownload', None, {'files': files})
        ],
        count=len(files),
        details=files,
        follow='A Doctor job; see get_scan_results("redownload").',
    )


async def tool_complete_albums(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get('albums')
    if not isinstance(raw, list) or not raw:
        raise ToolError(
            '"albums" must list {"artist", "album"} from '
            'get_scan_results("albums").'
        )
    albums = [
        {
            'artist': str(a.get('artist') or ''),
            'album': str(a.get('album') or ''),
        }
        for a in raw[:ITEMS_MAX]
        if isinstance(a, dict) and a.get('artist') and a.get('album')
    ]
    if not albums:
        raise ToolError('Each album needs an "artist" and an "album".')
    return await _change(
        args,
        action='complete_albums',
        calls=[
            ('POST', '/api/doctor/albums/download', None, {'albums': albums})
        ],
        count=len(albums),
        details=[f'{a["artist"]} - {a["album"]}' for a in albums],
        follow='The missing songs go to the download queue.',
    )


async def tool_upgrade_library(args: dict[str, Any]) -> dict[str, Any]:
    body = {}
    if isinstance(args.get('categories'), list):
        body['categories'] = [str(c) for c in args['categories']]
    return await _change(
        args,
        action='library_upgrade',
        calls=[('POST', '/api/library/upgrade/start', None, body)],
        details=body.get('categories') or [],
        follow='Follow it with get_task_status("library_upgrade").',
    )


async def tool_upgrade_youtube_downloads(
    args: dict[str, Any],
) -> dict[str, Any]:
    return await _change(
        args,
        action='youtube_upgrade',
        calls=[('POST', '/api/library/youtube-upgrade/start', None, None)],
        follow='Follow it with get_task_status("youtube_upgrade").',
    )


async def tool_replace_low_bitrate(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get('items')
    if not isinstance(raw, list) or not raw:
        raise ToolError(
            '"items" must list {"file", "candidate"} from get_low_bitrate.'
        )
    items = [
        {'file': str(i.get('file')), 'candidate': str(i.get('candidate'))}
        for i in raw[:ITEMS_MAX]
        if isinstance(i, dict) and i.get('file') and i.get('candidate')
    ]
    if not items:
        raise ToolError('Each item needs a "file" and a "candidate".')
    return await _change(
        args,
        action='low_bitrate',
        calls=[
            (
                'POST',
                '/api/library/low-bitrate/replace',
                None,
                {'items': items},
            )
        ],
        count=len(items),
        details=[i['file'] for i in items],
        follow='Follow it with get_low_bitrate.',
    )


async def tool_analyze_loudness(args: dict[str, Any]) -> dict[str, Any]:
    action = 'resume' if args.get('resume') is True else 'start'
    return await _change(
        args,
        action='loudness',
        calls=[('POST', f'/api/library/loudness/{action}', None, None)],
        follow='Follow it with get_task_status("loudness").',
    )


async def tool_sync_ratings(args: dict[str, Any]) -> dict[str, Any]:
    return await _change(
        args,
        action='ratings',
        calls=[
            ('POST', '/api/navidrome/ratings/run', None, {'preview': False})
        ],
        follow='Follow it with get_task_status("ratings").',
    )


async def tool_restore_from_trash(args: dict[str, Any]) -> dict[str, Any]:
    ids = _list_arg(args, 'ids')
    return await _change(
        args,
        action='restore',
        calls=[('POST', '/api/v1/library/trash/restore', None, {'ids': ids})],
        count=len(ids),
        details=(
            [str(a) for a in args['labels']]
            if isinstance(args.get('labels'), list)
            else ids
        ),
        follow='Follow it with list_trash.',
    )


async def tool_create_playlist(args: dict[str, Any]) -> dict[str, Any]:
    name = _text_arg(args, 'name', 120)
    files = (
        _list_arg(args, 'files') if isinstance(args.get('files'), list) else []
    )
    calls: list[Call] = [
        ('POST', '/api/library/playlists', None, {'name': name})
    ]
    if files:
        calls.append((
            'POST',
            '/api/library/playlists/tracks',
            None,
            {'name': name, 'add': files},
        ))
    return await _change(
        args,
        action='create_playlist',
        calls=calls,
        count=len(files),
        details=[name, *files],
    )


async def tool_edit_playlist(args: dict[str, Any]) -> dict[str, Any]:
    name = _text_arg(args, 'name', 200)
    add = _list_arg(args, 'add', least=0) if args.get('add') else []
    remove = _list_arg(args, 'remove', least=0) if args.get('remove') else []
    if not add and not remove:
        raise ToolError('Give songs to "add" and/or "remove".')
    return await _change(
        args,
        action='edit_playlist',
        calls=[
            (
                'POST',
                '/api/library/playlists/tracks',
                None,
                {'name': name, 'add': add, 'remove': remove},
            )
        ],
        count=len(add) + len(remove),
        details=[name, *(f'+ {f}' for f in add), *(f'- {f}' for f in remove)],
    )


async def tool_rename_playlist(args: dict[str, Any]) -> dict[str, Any]:
    name = _text_arg(args, 'name', 200)
    new_name = _text_arg(args, 'new_name', 120)
    return await _change(
        args,
        action='rename_playlist',
        calls=[
            (
                'POST',
                '/api/library/playlists/rename',
                None,
                {'name': name, 'new_name': new_name},
            )
        ],
        count=1,
        details=[f'{name} → {new_name}'],
    )


# ---------------------------------------------------------------------------
# Tool list
# ---------------------------------------------------------------------------

_READ = {'readOnlyHint': True}
_CHECK = {'readOnlyHint': False, 'destructiveHint': False}
_CHANGE = {'readOnlyHint': False, 'destructiveHint': True}

_PAGE = {
    'offset': {'type': 'integer', 'minimum': 0},
    'limit': {'type': 'integer', 'minimum': 1, 'maximum': LIST_MAX},
}
_STRINGS = {'type': 'array', 'items': {'type': 'string'}}

#: What every change tool takes besides its own arguments.
_AGREE = {
    'reason': {
        'type': 'string',
        'description': 'One or two sentences for the user saying why.',
    },
    'user_agreed': {
        'type': 'boolean',
        'description': (
            'true only when the user agreed in this chat to exactly this '
            'change. Then it runs now if the user allowed changes from '
            'the chat; otherwise it waits for their Apply in Downtify.'
        ),
    },
}

_CHANGE_NOTE = (
    ' A change: it waits as a card in Settings > Doctor > AI helper for '
    'the user to apply, unless they allowed changes from the chat and '
    'user_agreed is true.'
)


def _schema(
    props: dict[str, Any], required: Optional[list[str]] = None
) -> dict[str, Any]:
    schema: dict[str, Any] = {'type': 'object', 'properties': props}
    if required:
        schema['required'] = required
    return schema


def _tool(
    name: str,
    description: str,
    run: Any,
    props: Optional[dict[str, Any]] = None,
    required: Optional[list[str]] = None,
    *,
    kind: str = 'read',
) -> dict[str, Any]:
    props = dict(props or {})
    required = list(required or [])
    if kind == 'change':
        props.update(_AGREE)
        required = [*required, 'reason']
        description += _CHANGE_NOTE
    return {
        'name': name,
        'description': description,
        'inputSchema': _schema(props, required),
        'annotations': {
            'read': _READ,
            'check': _CHECK,
            'change': _CHANGE,
        }[kind],
        'run': run,
    }


TOOLS = [
    # -- read ---------------------------------------------------------------
    _tool(
        'get_library_summary',
        'How many songs, albums, artists and playlists the library holds, '
        'and its newest albums.',
        tool_get_library_summary,
    ),
    _tool(
        'get_storage',
        "The library's size and growth over *days*, download outcomes, "
        'duplicates and what else takes room.',
        tool_get_storage,
        {'days': {'type': 'integer', 'minimum': 1}},
    ),
    _tool(
        'get_tasks',
        'What heavy library jobs are running, waiting for their turn or '
        'were interrupted (health checks, scans, conversions, upgrades, '
        'loudness...), the memory they share, and whether the download '
        'queue is paused.',
        tool_get_tasks,
    ),
    _tool(
        'get_download_queue',
        'The download queue: counts per status, and the jobs (filter with '
        '"status", e.g. "error", "queued", "downloading", "completed").',
        tool_get_download_queue,
        {**_PAGE, 'status': {'type': 'string'}},
    ),
    _tool(
        'get_failed_downloads',
        'Every song that failed to download and has not come in since, '
        'with its source and error.',
        tool_get_failed_downloads,
        _PAGE,
    ),
    _tool(
        'search_online',
        'Search Spotify / YouTube Music for songs to download. Each result '
        'has a "url" to pass to download.',
        tool_search_online,
        {'query': {'type': 'string'}, 'limit': {'type': 'integer'}},
        ['query'],
    ),
    _tool(
        'look_up_link',
        'What a Spotify, YouTube Music or other link points at, with its '
        "songs (or an artist's releases), and which are in the library.",
        tool_look_up_link,
        {**_PAGE, 'url': {'type': 'string'}},
        ['url'],
    ),
    _tool(
        'list_watches',
        'The Monitor: every watched playlist and artist (id, name, how '
        'often it is checked, last check and error) and how far each has '
        'got (songs in the library, failing).',
        tool_list_watches,
        _PAGE,
    ),
    _tool(
        'get_wanted',
        "What the artist watches still miss (the Monitor's Wanted tab), "
        'and the running or last check / download job.',
        tool_get_wanted,
        _PAGE,
    ),
    _tool(
        'list_incomplete_playlists',
        'Spotify playlists downloaded before that still miss songs, with '
        'their spotify_playlist_id for download_playlist_missing.',
        tool_list_incomplete_playlists,
        _PAGE,
    ),
    _tool(
        'get_scan_results',
        'The findings of a scan, a page at a time: "formats" (files to '
        'convert to MP3, from find_formats_to_convert), "broken" (songs '
        'that do not play), "albums" (albums with missing songs), and the '
        'outcome of "convert" / "redownload". Says when it is still '
        'running or out of date.',
        tool_get_scan_results,
        {**_PAGE, 'scan': {'type': 'string', 'enum': list(DOCTOR_RESULTS)}},
        ['scan'],
    ),
    _tool(
        'get_low_bitrate',
        'Library files under "threshold" kbps (lossy only), lowest first, '
        'with better copies found on Soulseek by find_better_copies.',
        tool_get_low_bitrate,
        {**_PAGE, 'threshold': {'type': 'integer'}},
    ),
    _tool(
        'get_task_status',
        'Progress of a long task: library_upgrade (artwork, lyrics, tags), '
        'youtube_upgrade (better copies of YouTube downloads), loudness, '
        'ratings (Navidrome) or wanted.',
        tool_get_task_status,
        {
            **_PAGE,
            'task': {'type': 'string', 'enum': list(_STATUS_PATHS)},
        },
        ['task'],
    ),
    _tool(
        'list_trash',
        'Songs in the music trash (restorable for 30 days), with their '
        'ids for restore_from_trash.',
        tool_list_trash,
        {**_PAGE, 'search': {'type': 'string'}},
    ),
    # -- checks -------------------------------------------------------------
    _tool(
        'find_formats_to_convert',
        'Scan for library files in the "formats" given (e.g. ["flac", '
        '"wav"]; by default those saved under "Avoid formats") and the '
        'room converting them to MP3 would save. Changes nothing.',
        tool_find_formats_to_convert,
        {'formats': _STRINGS},
        kind='check',
    ),
    _tool(
        'find_broken_songs',
        'Scan for songs that do not play (empty, cut short, unreadable). '
        '"thorough" also decodes every song once: slow, hours on a big '
        'library. Changes nothing.',
        tool_find_broken_songs,
        {'thorough': {'type': 'boolean'}},
        kind='check',
    ),
    _tool(
        'find_incomplete_albums',
        'Look every library album up and list the ones missing songs. '
        'Changes nothing.',
        tool_find_incomplete_albums,
        {
            'min_songs': {'type': 'integer', 'minimum': 1},
            'compilations': {'type': 'boolean'},
        },
        kind='check',
    ),
    _tool(
        'scan_library_upgrade',
        'Scan the library for songs whose artwork, lyrics or tags are '
        'behind ("categories": artwork, lyrics, metadata, ...). Changes '
        'nothing; upgrade_library then fixes them.',
        tool_scan_library_upgrade,
        {'categories': _STRINGS},
        kind='check',
    ),
    _tool(
        'find_better_copies',
        'Search Soulseek, in the background, for better copies of '
        '"files" (from get_low_bitrate). Changes nothing.',
        tool_find_better_copies,
        {'files': _STRINGS, 'include_lossless': {'type': 'boolean'}},
        ['files'],
        kind='check',
    ),
    _tool(
        'check_wanted',
        'Read the tracklists of every watched artist with unchecked '
        'releases, so get_wanted is complete. Downloads nothing.',
        tool_check_wanted,
        kind='check',
    ),
    _tool(
        'stop_task',
        'Pause or stop a running task: downloads (the queue: running '
        'songs finish), library_upgrade, youtube_upgrade, loudness, '
        'ratings, wanted or doctor (the running Doctor job).',
        tool_stop_task,
        {'task': {'type': 'string', 'enum': list(_STOPS)}},
        ['task'],
        kind='check',
    ),
    _tool(
        'resume_download_queue',
        'Carry on with the waiting downloads after a pause.',
        tool_resume_download_queue,
        kind='check',
    ),
    # -- changes ------------------------------------------------------------
    _tool(
        'download',
        'Download a Spotify / YouTube Music song, album or playlist link '
        '(songs already in the library are skipped).',
        tool_download,
        {'url': {'type': 'string'}},
        ['url'],
        kind='change',
    ),
    _tool(
        'download_playlist_missing',
        'Download only the songs a Spotify playlist still misses (from '
        'list_incomplete_playlists).',
        tool_download_playlist_missing,
        {
            'spotify_playlist_id': {'type': 'string'},
            'playlist_url': {'type': 'string'},
        },
        kind='change',
    ),
    _tool(
        'download_wanted',
        "Download what every watched artist still misses (the Monitor's "
        'Download all).',
        tool_download_wanted,
        kind='change',
    ),
    _tool(
        'watch',
        'Start watching a Spotify / YouTube Music playlist or artist: new '
        'songs download by themselves, checked every "every_hours" '
        '(default 1). "new_only" for an artist: only new releases.',
        tool_watch,
        {
            'url': {'type': 'string'},
            'every_hours': {'type': 'integer', 'minimum': 1},
            'new_only': {'type': 'boolean'},
        },
        ['url'],
        kind='change',
    ),
    _tool(
        'check_watch_now',
        'Check watches now (ids from list_watches) and download what they '
        'miss.',
        tool_check_watch_now,
        {'watch_ids': {'type': 'array', 'items': {'type': 'integer'}}},
        ['watch_ids'],
        kind='change',
    ),
    _tool(
        'convert_to_mp3',
        'Convert "files" (from get_scan_results("formats")) to MP3 at the '
        'Downloads quality.',
        tool_convert_to_mp3,
        {'files': _STRINGS},
        ['files'],
        kind='change',
    ),
    _tool(
        'redownload_broken',
        'Download broken "files" (from get_scan_results("broken")) again.',
        tool_redownload_broken,
        {'files': _STRINGS},
        ['files'],
        kind='change',
    ),
    _tool(
        'complete_albums',
        'Download the songs albums miss ("albums": {artist, album} from '
        'get_scan_results("albums")).',
        tool_complete_albums,
        {
            'albums': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'artist': {'type': 'string'},
                        'album': {'type': 'string'},
                    },
                    'required': ['artist', 'album'],
                },
            }
        },
        ['albums'],
        kind='change',
    ),
    _tool(
        'upgrade_library',
        'Fix what scan_library_upgrade found: artwork, lyrics and tags '
        'rewritten in place ("categories" to limit it). The audio is '
        'never replaced.',
        tool_upgrade_library,
        {'categories': _STRINGS},
        kind='change',
    ),
    _tool(
        'upgrade_youtube_downloads',
        'Replace songs downloaded from YouTube with better copies when one '
        'is found (in the background, one file at a time).',
        tool_upgrade_youtube_downloads,
        kind='change',
    ),
    _tool(
        'replace_low_bitrate',
        'Replace low-bitrate files with the Soulseek copy chosen for each '
        '("items": {file, candidate} from get_low_bitrate).',
        tool_replace_low_bitrate,
        {
            'items': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'file': {'type': 'string'},
                        'candidate': {'type': 'string'},
                    },
                    'required': ['file', 'candidate'],
                },
            }
        },
        ['items'],
        kind='change',
    ),
    _tool(
        'analyze_loudness',
        "Measure every song's loudness and write ReplayGain tags, so "
        'players play them at one level ("resume" after a pause).',
        tool_analyze_loudness,
        {'resume': {'type': 'boolean'}},
        kind='change',
    ),
    _tool(
        'sync_ratings',
        'Write ratings (from Deezer) to Navidrome now.',
        tool_sync_ratings,
        kind='change',
    ),
    _tool(
        'restore_from_trash',
        'Put songs back from the music trash ("ids" from list_trash; '
        '"labels" optional, for the card).',
        tool_restore_from_trash,
        {'ids': _STRINGS, 'labels': _STRINGS},
        ['ids'],
        kind='change',
    ),
    _tool(
        'create_playlist',
        'Make a Library playlist named "name", with library "files" '
        '(paths from search_library) if given.',
        tool_create_playlist,
        {'name': {'type': 'string'}, 'files': _STRINGS},
        ['name'],
        kind='change',
    ),
    _tool(
        'edit_playlist',
        'Add library files to, or remove them from, a playlist made in the '
        'Library ("name"; "add" / "remove": file paths).',
        tool_edit_playlist,
        {'name': {'type': 'string'}, 'add': _STRINGS, 'remove': _STRINGS},
        ['name'],
        kind='change',
    ),
    _tool(
        'rename_playlist',
        'Rename a playlist made in the Library.',
        tool_rename_playlist,
        {'name': {'type': 'string'}, 'new_name': {'type': 'string'}},
        ['name', 'new_name'],
        kind='change',
    ),
]

doctor_ai.register(TOOLS)
