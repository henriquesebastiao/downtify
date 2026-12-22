"""AcoustID settings API (admins): the feature's state, the key, a test.

``acoustid_enabled`` itself is an ordinary setting (``POST
/api/settings/update``). The two keys are not: the application key is
kept in ``<data>/.acoustid_key`` and the account's user key in
``<data>/.acoustid_user_key`` (:class:`downtify.metadata.acoustid.KeyStore`),
and these routes never send them back, only their last four characters.

* ``GET /api/acoustid`` - ``{enabled, key_set, key_hint, user_key_set,
  user_key_hint, user_key_required, fingerprinter, ready}``
  (``fingerprinter``: ``fpcalc``, ``ffmpeg`` or ``''``).
* ``PUT /api/acoustid/key`` ``{key}`` - save the application key (``''``
  removes it).
* ``PUT /api/acoustid/user-key`` ``{key}`` - the same for the user key.
* ``POST /api/acoustid/test`` - ask AcoustID whether the saved keys work:
  ``{ok, detail}``, and a ``reason`` when it refuses one.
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


def _store(name: str) -> acoustid.KeyStore:
    path = app_state.state.settings_path
    data = Path(path).parent if path else Path('/data')
    return acoustid.KeyStore(data / name)


def key_store() -> acoustid.KeyStore:
    return _store(KEY_FILE)


def user_key_store() -> acoustid.KeyStore:
    return _store(USER_KEY_FILE)


def current_key() -> str:
    """The saved key, ``''`` without one (for the library upgrade)."""

    return key_store().get()


def current_user_key() -> str:
    """The saved user key, ``''`` without one."""

    return user_key_store().get()


def _status() -> dict[str, Any]:
    return acoustid.status(
        bool((app_state.state.settings or {}).get('acoustid_enabled')),
        key_store(),
        user_key_store(),
    )


@router.get('')
async def acoustid_status() -> dict[str, Any]:
    return await asyncio.to_thread(_status)


async def _save(store: acoustid.KeyStore, value: str) -> dict[str, Any]:
    raw = value.strip()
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


@router.put('/key')
async def acoustid_set_key(body: KeyRequest) -> dict[str, Any]:
    return await _save(key_store(), body.key)


@router.put('/user-key')
async def acoustid_set_user_key(body: KeyRequest) -> dict[str, Any]:
    return await _save(user_key_store(), body.key)


@router.post('/test')
async def acoustid_test() -> dict[str, Any]:
    key = await asyncio.to_thread(current_key)
    if not key:
        return {'ok': False, 'detail': 'No API key is saved'}
    try:
        user_key = await asyncio.to_thread(current_user_key)
        await asyncio.to_thread(acoustid.check_key, key, user_key)
    except acoustid.InvalidUserKey as exc:
        return {'ok': False, 'reason': 'invalid_user_key', 'detail': str(exc)}
    except acoustid.UserKeyRequired as exc:
        return {'ok': False, 'reason': 'user_key_required', 'detail': str(exc)}
    except acoustid.InvalidKey:
        # Most often the account's own "user API key" pasted in place of
        # an application's.
        return {
            'ok': False,
            'reason': 'invalid_key',
            'detail': 'AcoustID refused the API key',
        }
    except acoustid.AcoustIDError as exc:
        return {'ok': False, 'detail': str(exc)}
    return {'ok': True, 'detail': 'AcoustID accepted the key'}
