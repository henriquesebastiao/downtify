"""AcoustID settings API (admins): the feature's state, the keys, a test.

``acoustid_enabled`` itself is an ordinary setting (``POST
/api/settings/update``). The application and user API keys are not: they
are kept in ``<data>/.acoustid_key`` and ``<data>/.acoustid_user_key``
(:class:`downtify.metadata.acoustid.KeyStore`) and these routes never
send them back, only each key's last four characters.

* ``GET /api/acoustid`` - ``{enabled, key_set, key_hint, user_key_set,
  user_key_hint, fingerprinter, ready}`` (``fingerprinter``: ``fpcalc``,
  ``ffmpeg`` or ``''``).
* ``PUT /api/acoustid/key`` ``{key}`` - save the application key (``''``
  removes it).
* ``PUT /api/acoustid/user-key`` ``{key}`` - save the user API key
  (``''`` removes it).
* ``POST /api/acoustid/test`` - ask AcoustID whether the saved keys work:
  ``{ok, detail}``.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from downtify.metadata import acoustid
from downtify.services import state as app_state
from downtify.web.admin_access import admin_user

router = APIRouter(prefix='/api/acoustid', dependencies=[Depends(admin_user)])

KEY_FILE = '.acoustid_key'
USER_KEY_FILE = '.acoustid_user_key'


class KeyRequest(BaseModel):
    key: str = ''


def _data_dir() -> Path:
    path = app_state.state.settings_path
    return Path(path).parent if path else Path('/data')


def key_store() -> acoustid.KeyStore:
    return acoustid.KeyStore(_data_dir() / KEY_FILE)


def user_key_store() -> acoustid.KeyStore:
    return acoustid.KeyStore(_data_dir() / USER_KEY_FILE)


def current_key() -> str:
    """The saved application key, ``''`` without one (for the library
    upgrade)."""

    return key_store().get()


def current_user_key() -> str:
    """The saved user API key, ``''`` without one (for the library
    upgrade)."""

    return user_key_store().get()


def _status() -> dict[str, Any]:
    return acoustid.status(
        bool((app_state.state.settings or {}).get('acoustid_enabled')),
        key_store(),
        user_key_store(),
    )


async def _save_key(
    store: acoustid.KeyStore, body: KeyRequest
) -> dict[str, Any]:
    raw = body.key.strip()
    key = acoustid.clean_key(raw)
    if raw and not key:
        raise HTTPException(
            status_code=400, detail='That does not look like an API key'
        )
    try:
        await asyncio.to_thread(store.set, key)
    except OSError as exc:
        raise HTTPException(
            status_code=500, detail='Could not save the key'
        ) from exc
    return await asyncio.to_thread(_status)


@router.get('')
async def acoustid_status() -> dict[str, Any]:
    return await asyncio.to_thread(_status)


@router.put('/key')
async def acoustid_set_key(body: KeyRequest) -> dict[str, Any]:
    return await _save_key(key_store(), body)


@router.put('/user-key')
async def acoustid_set_user_key(body: KeyRequest) -> dict[str, Any]:
    return await _save_key(user_key_store(), body)


@router.post('/test')
async def acoustid_test() -> dict[str, Any]:
    key = await asyncio.to_thread(current_key)
    if not key:
        return {'ok': False, 'detail': 'No API key is saved'}
    user_key = await asyncio.to_thread(current_user_key)
    if not user_key:
        return {
            'ok': False,
            'reason': 'missing_user_key',
            'detail': 'No user API key is saved',
        }
    try:
        await asyncio.to_thread(acoustid.check_key, key, user_key)
    except acoustid.InvalidUserKey:
        return {
            'ok': False,
            'reason': 'invalid_user_key',
            'detail': 'AcoustID refused the user API key',
        }
    except acoustid.InvalidKey:
        return {
            'ok': False,
            'reason': 'invalid_key',
            'detail': 'AcoustID refused the API key',
        }
    except acoustid.AcoustIDError as exc:
        return {'ok': False, 'detail': str(exc)}
    return {'ok': True, 'detail': 'AcoustID accepted the keys'}
