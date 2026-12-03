"""Per-user storage quotas, as a request sees them."""

from __future__ import annotations

import asyncio
from typing import (
    Any,
    Collection,
    Optional,
)

from fastapi import (
    HTTPException,
    Request,
)
from loguru import logger

from downtify.auth.storage_quota import (
    QUOTA_STATUS_CODE,
    effective_quota,
    exceeded_message,
    quota_status,
    used_bytes,
)
from downtify.library.catalog import (
    entry_content_key,
    listing_for_request,
)
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.web import deps


def library_live_sizes() -> dict[str, int]:
    """Content key -> size in bytes of every file the Library lists
    (the cached snapshot; empty when it can't be read)."""

    try:
        entries = listing_for_request(app_state.library_context())
    except Exception:
        logger.opt(exception=True).debug('Could not read the library')
        return {}
    sizes: dict[str, int] = {}
    for entry in entries:
        try:
            sizes[entry_content_key(entry)] = int(entry.get('size') or 0)
        except (TypeError, ValueError):
            continue
    sizes.pop('', None)
    return sizes


def _account_is_admin(user_id: int) -> bool:
    auth = state.auth
    if auth is None or getattr(auth, 'auth_disabled', False):
        return True
    try:
        user = auth.users.get(user_id)
    except Exception:
        logger.opt(exception=True).debug('Could not read user {}', user_id)
        return False
    return bool(user and user.get('role') == 'admin')


def storage_status(
    user_id: int,
    *,
    is_admin: Optional[bool] = None,
    sizes: Optional[dict[str, int]] = None,
) -> dict[str, Any]:
    """*user_id*'s storage: what they downloaded, their quota and the
    space left (see :func:`downtify.auth.storage_quota.quota_status`)."""

    admin = _account_is_admin(user_id) if is_admin is None else is_admin
    quotas = state.storage_quotas
    own = quotas.get(user_id) if quotas is not None else None
    default = quotas.default() if quotas is not None else None
    limit, source = effective_quota(admin, own, default)
    owned: set[str] = set()
    if state.track_owners is not None and user_id:
        owned = state.track_owners.owned_keys(user_id)
    live = library_live_sizes() if sizes is None else sizes
    return quota_status(used_bytes(owned, live), limit, source, own)


def storage_quota_refusal(user_ids: Collection[int]) -> Optional[str]:
    """Why a download for *user_ids* is refused - every one of them is
    out of space - or ``None`` when it may go ahead (no quotas set, no
    account behind it, or someone still has room)."""

    users = {int(uid) for uid in user_ids if uid}
    quotas = state.storage_quotas
    if not users or quotas is None:
        return None
    try:
        if not quotas.any_set():
            return None
        sizes: Optional[dict[str, int]] = None
        message = None
        for uid in sorted(users):
            if _account_is_admin(uid):
                return None
            if quotas.get(uid) is None and quotas.default() is None:
                return None
            if sizes is None:
                sizes = library_live_sizes()
            status = storage_status(uid, is_admin=False, sizes=sizes)
            if not status['exceeded']:
                return None
            message = message or exceeded_message(status)
        return message
    except Exception:
        # A quota hiccup never blocks downloads.
        logger.opt(exception=True).warning('Could not check storage quota')
        return None


async def ensure_storage_quota(request: Optional[Request]) -> None:
    """507 with the space used and left when the account behind
    *request* has no space left for another download."""

    quotas = state.storage_quotas
    if request is None or quotas is None:
        return
    # Nothing to enforce: no request-side work at all.
    if not await asyncio.to_thread(quotas.any_set):
        return
    if deps.request_is_admin(request):
        return
    message = await asyncio.to_thread(
        storage_quota_refusal, [deps.request_user_id(request)]
    )
    if message:
        raise HTTPException(status_code=QUOTA_STATUS_CODE, detail=message)
