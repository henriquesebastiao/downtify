"""Song problem reports: ``/api/v1/reports`` and ``/api/reports``."""

from __future__ import annotations

import asyncio
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.requests import Request as StarletteRequest

from downtify.auth.core import (
    Principal,
    RateLimiter,
    client_ip,
    trusted_proxies_from_env,
)
from downtify.services import access
from downtify.services import state as app_state
from downtify.web import deps
from downtify.web.admin_access import admin_user
from downtify.web.routes import mobile as mobile_routes

router = APIRouter(prefix='/api/v1')
admin_router = APIRouter(prefix='/api/reports', dependencies=[Depends(admin_user)])

_REPORT_REASONS = Literal['wrong_song', 'wrong_lyrics', 'wrong_cover', 'other']
_REPORT_STATES = Literal['open', 'resolved', 'dismissed']

MAX_OPEN_REPORTS_PER_USER = 200
RATE_LIMIT_PER_HOUR = 30
_REPORT_RATE_WINDOW = 3600.0

_report_limiter = RateLimiter(
    limit=RATE_LIMIT_PER_HOUR, window=_REPORT_RATE_WINDOW
)
_TRUSTED_PROXIES = trusted_proxies_from_env()


class ReportCreate(BaseModel):
    track_id: str = Field(min_length=1, max_length=200)
    reason: _REPORT_REASONS
    note: str = Field(default='', max_length=2000)


class ReportListParams:
    def __init__(
        self,
        limit: int = Query(50, ge=1, le=200),
        before: Optional[int] = Query(None),
        state: Optional[str] = Query(None),
    ) -> None:
        self.limit = limit
        self.before = before
        if state is not None:
            state = str(state).strip().lower()
            if state not in {'open', 'resolved', 'dismissed'}:
                raise HTTPException(
                    status_code=422,
                    detail={'code': 'invalid_state'},
                )
        self.state = state


def _client_ip(request: Request) -> str:
    return client_ip(request.scope, _TRUSTED_PROXIES)


def _track_row(
    track_id: str, request: Request
) -> dict[str, Any]:
    """Validate *track_id* exists and is visible to the caller; no file check."""

    sync = mobile_routes._sync()
    row = sync.row_for(track_id)
    if row is None:
        mobile_routes._refresh()
        row = sync.row_for(track_id)
    if row is None:
        raise HTTPException(
            status_code=404, detail={'code': 'track_not_found'}
        )
    principal = deps.principal_of(request)
    visibility_request = request
    if (
        principal is not None
        and principal.kind == 'signed'
        and app_state.state.auth
    ):
        device = app_state.state.auth.get_device(principal.device_id)
        if device is None or device.get('revoked_at'):
            raise HTTPException(
                status_code=404, detail={'code': 'track_not_found'}
            )
        user_id = int(device.get('user_id') or 0)
        user = app_state.state.auth.users.get(user_id)
        if user is None:
            raise HTTPException(
                status_code=404, detail={'code': 'track_not_found'}
            )
        state = dict(request.scope.get('state') or {})
        state['principal'] = Principal(
            'signed',
            principal.scope,
            principal.device_id,
            user_id,
            device.get('username') or user.get('username') or '',
            user.get('role') or '',
        )
        visibility_request = StarletteRequest({**request.scope, 'state': state})
    if not access.filter_paths_for_request([row['file']], visibility_request):
        raise HTTPException(
            status_code=404, detail={'code': 'track_not_found'}
        )
    return row


def _reports_store():
    store = app_state.state.reports
    if store is None:
        raise HTTPException(status_code=503, detail='Reports store not ready')
    return store


@router.post('/reports', status_code=201)
async def create_report(
    request: Request, body: ReportCreate
) -> dict[str, Any]:
    principal = deps.principal_of(request)
    if principal is None or not principal.user_id:
        raise HTTPException(status_code=401, detail='Unauthorized')

    ip = _client_ip(request)
    retry_after = _report_limiter.retry_after(ip)
    if retry_after > 0:
        raise HTTPException(
            status_code=429,
            detail={'code': 'too_many_reports'},
            headers={'Retry-After': str(retry_after)},
        )

    store = _reports_store()
    open_count = await asyncio.to_thread(
        store.open_count_for_user, principal.user_id
    )
    if open_count >= MAX_OPEN_REPORTS_PER_USER:
        raise HTTPException(
            status_code=429,
            detail={'code': 'too_many_open_reports'},
        )

    try:
        row = _track_row(body.track_id, request)
    except HTTPException:
        # Rate-limit failed lookups too, so enumeration costs something.
        _report_limiter.fail(ip)
        raise

    result = await asyncio.to_thread(
        store.create,
        track_id=body.track_id,
        file=str(row.get('file') or ''),
        title=str(row.get('title') or ''),
        artist=str(row.get('artist') or ''),
        album=str(row.get('album') or ''),
        reason=body.reason,
        note=body.note,
        user_id=principal.user_id,
        username=principal.username,
        device_id=principal.device_id,
        device_name='',
    )

    if result.get('duplicate'):
        return JSONResponse(
            status_code=200, content={'id': result['id'], 'state': result['state']}
        )
    _report_limiter.fail(ip)
    return {'id': result['id'], 'state': result['state']}


@admin_router.get('')
async def list_reports(
    params: ReportListParams = Depends(),
) -> dict[str, Any]:
    store = _reports_store()
    result = await asyncio.to_thread(
        store.entries,
        limit=params.limit,
        before=params.before,
        state=params.state,
    )
    return {
        'entries': [
            {
                'id': row['id'],
                'track_id': row['track_id'],
                'title': row['title'],
                'artist': row['artist'],
                'album': row['album'],
                'reason': row['reason'],
                'note': row['note'],
                'state': row['state'],
                'username': row['username'],
                'device_name': row['device_name'],
                'created_at': row['created_at'],
                'resolved_at': row.get('resolved_at'),
                'resolved_by_name': row.get('resolved_by_name') or '',
            }
            for row in result['entries']
        ],
        'next': result['next'],
    }


async def _close_report(
    report_id: int, state: str, request: Request
) -> dict[str, Any]:
    principal = deps.principal_of(request)
    resolver_id = int(getattr(principal, 'user_id', 0) or 0)
    resolver_name = str(getattr(principal, 'username', '') or '')
    store = _reports_store()
    result = await asyncio.to_thread(
        store.close, report_id, state, resolver_id, resolver_name
    )
    if result is None:
        raise HTTPException(status_code=404, detail={'code': 'report_not_found'})
    if result.get('already_closed'):
        raise HTTPException(
            status_code=409, detail={'code': 'already_closed'}
        )
    row = result
    return {
        'id': row['id'],
        'track_id': row['track_id'],
        'title': row['title'],
        'artist': row['artist'],
        'album': row['album'],
        'reason': row['reason'],
        'note': row['note'],
        'state': state,
        'username': row['username'],
        'device_name': row['device_name'],
        'created_at': row['created_at'],
        'resolved_at': row.get('resolved_at'),
        'resolved_by_name': row.get('resolved_by_name') or '',
    }


@admin_router.post('/{report_id}/resolve')
async def resolve_report(
    report_id: int, request: Request
) -> dict[str, Any]:
    return await _close_report(report_id, 'resolved', request)


@admin_router.post('/{report_id}/dismiss')
async def dismiss_report(
    report_id: int, request: Request
) -> dict[str, Any]:
    return await _close_report(report_id, 'dismissed', request)
