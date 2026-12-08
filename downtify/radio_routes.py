"""Optional SUB/WAVE connector for authenticated Downtify administrators."""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from starlette.background import BackgroundTask

from .services.state import state
from .web import deps

router = APIRouter(prefix='/api/v1/radio', tags=['radio'])
TRACK_ID = re.compile(r'[A-Za-z0-9_-]{1,100}')
PROFILES = {'short': (4, False), 'steady': (10, True), 'long': (16, True)}
NO_CACHE = {'Cache-Control': 'private, no-store', 'X-Accel-Buffering': 'no'}
settings_lock = asyncio.Lock()


class RadioChange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled: bool | None = None
    transition: Literal['short', 'steady', 'long'] | None = None


def _station() -> str:
    value = os.getenv('DOWNTIFY_SUBWAVE_URL', '').rstrip('/')
    try:
        parts = urlsplit(value)
        if (
            parts.scheme in {'http', 'https'}
            and parts.hostname
            and parts.username is None
            and parts.password is None
            and not (parts.path or parts.query or parts.fragment)
        ):
            return value
    except ValueError:
        pass
    return ''


def _settings_path() -> Path:
    return Path(state.settings_path or 'data/settings.json').with_name(
        'subwave-radio-settings.json'
    )


def _read() -> dict[str, Any]:
    try:
        result = json.loads(_settings_path().read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {'enabled': True}
    except (OSError, ValueError):
        raise HTTPException(503, 'Radio settings unavailable') from None
    if not isinstance(result, dict):
        raise HTTPException(503, 'Radio settings unavailable')
    return result


def _write(settings: dict[str, Any]) -> None:
    target = _settings_path()
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as file:
        staging = Path(file.name)
    try:
        staging.write_text(json.dumps(settings), encoding='utf-8')
        os.replace(staging, target)
    finally:
        staging.unlink(missing_ok=True)


def _require_admin(request: Request, *, write: bool = False) -> None:
    principal = deps.principal_of(request)
    if (
        principal is None
        or principal.kind not in {'session', 'device', 'bearer'}
        or not deps.request_is_admin(request)
    ):
        raise HTTPException(403, 'Radio requires an administrator')
    if write and request.headers.get('X-Downtify-Radio') != '1':
        raise HTTPException(403, 'Radio request rejected')


def _connection(*, require_enabled: bool = True) -> httpx.AsyncClient:
    station = _station()
    if not station or (require_enabled and not _read().get('enabled', True)):
        raise HTTPException(404, 'Radio unavailable')
    return httpx.AsyncClient(
        base_url=station, timeout=httpx.Timeout(8, connect=3), trust_env=False
    )


def _credentials() -> httpx.BasicAuth:
    try:
        path = Path(os.environ['DOWNTIFY_SUBWAVE_CREDENTIALS'])
        data = dict(
            line.split('=', 1)
            for line in path.read_text(encoding='utf-8').splitlines()
            if '=' in line
        )
        return httpx.BasicAuth(data['ADMIN_USER'], data['ADMIN_PASS'])
    except (OSError, KeyError, ValueError):
        raise HTTPException(
            503, 'SUB/WAVE admin credentials unavailable'
        ) from None


async def _json(
    client: httpx.AsyncClient,
    path: str,
    *,
    auth: httpx.BasicAuth | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        response = await client.request(
            'GET' if payload is None else 'POST', path, auth=auth, json=payload
        )
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, 'SUB/WAVE API unavailable') from None
    if not isinstance(data, dict):
        raise HTTPException(503, 'Invalid SUB/WAVE response')
    return data


def _settings_view() -> dict[str, Any]:
    data = _read()
    endpoint = _station()
    return {
        'endpoint': endpoint or None,
        'enabled': bool(endpoint and data.get('enabled', True)),
        'transition': data.get('transition'),
        'pending': data.get('transition') != data.get('applied'),
    }


@router.get('/settings')
async def radio_settings(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return _settings_view()


@router.post('/settings')
async def save_radio_settings(
    request: Request, change: RadioChange
) -> dict[str, Any]:
    _require_admin(request, write=True)
    if not _station():
        raise HTTPException(409, 'Set DOWNTIFY_SUBWAVE_URL first')
    async with settings_lock:
        settings = _read()
        settings.update(change.model_dump(exclude_none=True))
        _write(settings)
        return _settings_view()


@router.post('/settings/check')
async def check_connection(request: Request) -> dict[str, str]:
    _require_admin(request, write=True)
    async with _connection(require_enabled=False) as client:
        value = await _json(client, '/api/settings', auth=_credentials())
        if not isinstance(value.get('values'), dict):
            raise HTTPException(503, 'Unsupported SUB/WAVE settings')
    return {'state': 'connected'}


async def _apply_pending() -> None:
    async with settings_lock:
        settings = _read()
        profile = settings.get('transition')
        if profile not in PROFILES or profile == settings.get('applied'):
            return
        duration, equal_power = PROFILES[profile]
        try:
            async with _connection() as client:
                auth = _credentials()
                listeners = await _json(
                    client, '/api/listeners/connections', auth=auth
                )
                if (
                    type(listeners.get('count')) is not int
                    or listeners['count'] != 0
                ):
                    return
                result = await _json(
                    client,
                    '/api/settings',
                    auth=auth,
                    payload={
                        'crossfadeDuration': duration,
                        'transitions': {'equalPowerCrossfade': equal_power},
                    },
                )
                saved = result.get('saved')
                transitions = (
                    saved.get('transitions')
                    if isinstance(saved, dict)
                    else None
                )
                if (
                    not isinstance(transitions, dict)
                    or saved.get('crossfadeDuration') != duration
                    or transitions.get('equalPowerCrossfade')
                    is not equal_power
                ):
                    return
                outcome = await _json(
                    client, '/api/restart-mixer', auth=auth, payload={}
                )
                if outcome.get('ok') is not True:
                    return
        except HTTPException:
            return  # Keep the requested profile pending, and do not prevent listening.
        settings['applied'] = profile
        _write(settings)


def transition_wait_ms(data: dict[str, Any], now: float) -> int | None:
    stream = data.get('stream')
    song = data.get('nowPlaying')
    buffer = stream.get('bufferSeconds') if isinstance(stream, dict) else None
    started = song.get('timestamp') if isinstance(song, dict) else None
    if type(buffer) not in {int, float} or not 0 <= buffer <= 60:
        return None
    if type(started) not in {int, float} or not 0 <= now - started <= 86400:
        return None
    return max(0, round((buffer - (now - started)) * 1000))


@router.get('')
async def radio_status(request: Request) -> dict[str, Any]:
    _require_admin(request)
    async with _connection() as client:
        data = await _json(client, '/api/now-playing')
    song = data.get('nowPlaying')
    if not isinstance(song, dict):
        song = {}
    key = str(song.get('subsonic_id') or '')
    cover = key if TRACK_ID.fullmatch(key) else None
    show = data.get('activeShow')
    return {
        'online': bool(data.get('streamOnline')),
        'title': song.get('title'),
        'artist': song.get('artist'),
        'theme': show.get('name') if isinstance(show, dict) else None,
        'cover_id': cover,
        'track_id': cover,
        'track_started_at': song.get('timestamp')
        if type(song.get('timestamp')) is int
        else None,
        'transition_wait_ms': transition_wait_ms(data, time.time()),
    }


@router.post('/wake')
async def prepare_radio(request: Request) -> dict[str, str]:
    _require_admin(request, write=True)
    if not _station() or not _read().get('enabled', True):
        raise HTTPException(404, 'Radio unavailable')
    await _apply_pending()
    return {'state': 'on'}


@router.get('/cover/{track_id}')
async def radio_cover(request: Request, track_id: str) -> Response:
    _require_admin(request)
    if not TRACK_ID.fullmatch(track_id):
        raise HTTPException(404, 'Cover unavailable')
    async with _connection() as client:
        try:
            response = await client.get(f'/api/cover/{track_id}')
            response.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(404, 'Cover unavailable') from None
    media_type = response.headers.get('Content-Type', '').split(';', 1)[0]
    if media_type not in {
        'image/jpeg',
        'image/png',
        'image/webp',
        'image/avif',
    }:
        raise HTTPException(404, 'Cover unavailable')
    return Response(response.content, media_type=media_type, headers=NO_CACHE)


@router.get('/stream')
async def radio_stream(request: Request) -> StreamingResponse:
    _require_admin(request)
    client = _connection()
    try:
        upstream = await client.send(
            client.build_request('GET', '/stream.mp3'), stream=True
        )
        upstream.raise_for_status()
        if (
            upstream.headers.get('Content-Type', '').split(';', 1)[0]
            != 'audio/mpeg'
        ):
            raise HTTPException(503, 'Radio stream unavailable')
    except (httpx.HTTPError, HTTPException):
        await client.aclose()
        raise HTTPException(503, 'Radio stream unavailable') from None
    return StreamingResponse(
        upstream.aiter_raw(),
        media_type='audio/mpeg',
        headers=NO_CACHE,
        background=BackgroundTask(client.aclose),
    )
