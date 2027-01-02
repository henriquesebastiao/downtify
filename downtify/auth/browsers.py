"""The browsers a user is signed in to (Settings > Apps).

One per web session of :class:`downtify.auth.core.AuthStore`, which makes
and checks them. Here they are listed, renewed, told to stay signed in
and signed out one by one.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional

from downtify.auth.core import (
    SESSION_KEPT,
    SESSION_KEPT_COOKIE,
    SESSION_TTL,
    AuthStore,
    _iso,
    _now,
    _parse,
    _sha256,
)

#: What a web session is called outside the store: the start of its hash,
#: which says nothing about the token.
_SESSION_ID_LENGTH = 16
_SESSION_IS = f'user_id = ? AND substr(id_hash, 1, {_SESSION_ID_LENGTH}) = ?'


def _session_id(token: str) -> str:
    return _sha256(token)[:_SESSION_ID_LENGTH]


def renew(store: AuthStore, token: str, ip: str = '') -> Optional[timedelta]:
    """Note that the browser with session *token* is here, at *ip*,
    and how long its cookie should last from now; ``None`` when the
    session is gone."""

    key = _sha256(token or '')
    now = _now()
    with store._connect() as conn:
        row = conn.execute(
            'SELECT expires_at FROM auth_sessions WHERE id_hash = ?',
            (key,),
        ).fetchone()
        expires = _parse(row['expires_at']) if row else None
        if expires is None or expires <= now:
            return None
        kept = expires >= SESSION_KEPT
        conn.execute(
            'UPDATE auth_sessions SET expires_at = ?, touched_at = ?, '
            'ip = ? WHERE id_hash = ?',
            (
                _iso(SESSION_KEPT if kept else now + SESSION_TTL),
                _iso(now),
                ip[:64],
                key,
            ),
        )
    return SESSION_KEPT_COOKIE if kept else SESSION_TTL


def listing(
    store: AuthStore, user_id: int, current: str = ''
) -> list[dict[str, Any]]:
    """The browsers *user_id* is signed in to, last used first.
    *current* is the token of the one asking."""

    mine = _session_id(current) if current else ''
    with store._connect() as conn:
        rows = conn.execute(
            'SELECT id_hash, created_at, expires_at, touched_at, ip, '
            'user_agent FROM auth_sessions WHERE user_id = ? '
            'ORDER BY touched_at DESC',
            (user_id,),
        ).fetchall()
    now = _now()
    sessions = []
    for row in rows:
        expires = _parse(row['expires_at'])
        if expires is None or expires <= now:
            continue
        session_id = row['id_hash'][:_SESSION_ID_LENGTH]
        sessions.append({
            'id': session_id,
            'current': session_id == mine,
            'created_at': row['created_at'],
            'last_seen_at': row['touched_at'],
            'last_ip': row['ip'],
            'user_agent': row['user_agent'],
            'keep_signed_in': expires >= SESSION_KEPT,
        })
    return sessions


def keep(store: AuthStore, user_id: int, session_id: str, kept: bool) -> bool:
    """Whether *user_id*'s session *session_id* stays signed in until
    it's signed out, or for :data:`SESSION_TTL` without use."""

    expires = SESSION_KEPT if kept else _now() + SESSION_TTL
    with store._connect() as conn:
        changed = conn.execute(
            'UPDATE auth_sessions SET expires_at = ? '
            f'WHERE {_SESSION_IS} AND expires_at > ?',
            (_iso(expires), user_id, session_id, _iso(_now())),
        ).rowcount
    return changed > 0


def end(store: AuthStore, user_id: int, session_id: str) -> bool:
    """Sign *user_id* out of the browser with session *session_id*."""

    with store._connect() as conn:
        ended = conn.execute(
            f'DELETE FROM auth_sessions WHERE {_SESSION_IS}',
            (user_id, session_id),
        ).rowcount
    store.forget_checked()
    return ended > 0
