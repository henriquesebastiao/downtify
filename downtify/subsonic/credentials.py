"""Subsonic app passwords: how a Subsonic app signs in.

The Subsonic API sends the password itself (``p``, plain or ``enc:`` hex)
or ``t = md5(password + s)`` with a random salt ``s``; the OpenSubsonic
``apiKey`` sends a key alone. A Downtify account's own password can't be
used for any of them: it is stored as a scrypt hash, which can't answer
the md5 challenge, and it would end up in every app's URLs and logs.

So each Subsonic app gets an **app password** made by the server
(Settings > Apps > Subsonic): random, shown once, sent by the app as its
password (any of the three ways). Each one is a paired device of its
account (platform ``Subsonic``, in ``auth_devices``), so it is listed and
revoked with the other apps under Paired apps, signing an account out
everywhere revokes it, and its last use shows there.

Stored in ``subsonic_passwords`` (``downtify_auth.db``): a SHA-256 of the
password (for ``p`` and ``apiKey``) and, for the md5 challenge, the
password sealed with a key in ``<data>/.subsonic_secret`` (an HMAC-SHA256
keystream plus an HMAC tag, standard library only). The database alone
doesn't give the passwords away.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from downtify.auth.core import AuthStore

#: The platform of a Subsonic app's device row.
PLATFORM = 'Subsonic'
#: App password length and alphabet (no look-alike letters): ~143 bits.
PASSWORD_LENGTH = 24
_ALPHABET = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
_NONCE_BYTES = 16
_TAG_BYTES = 16
#: Longest password, salt, token or key looked at.
_MAX_INPUT = 256


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def new_password() -> str:
    return ''.join(secrets.choice(_ALPHABET) for _ in range(PASSWORD_LENGTH))


def decode_password(value: str) -> str:
    """A ``p`` parameter as sent: plain, or ``enc:`` and its hex."""

    if value.startswith('enc:'):
        try:
            return bytes.fromhex(value[4:]).decode('utf-8')
        except (ValueError, UnicodeDecodeError):
            return ''
    return value


class _Sealer:
    """Seals short secrets with a key kept in its own file."""

    def __init__(self, key_path: Path) -> None:
        self._path = Path(key_path)
        self._key = self._load()

    def _load(self) -> bytes:
        try:
            data = self._path.read_bytes()
            if len(data) >= 32:
                return data
        except OSError:
            pass
        key = secrets.token_bytes(32)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(
            str(self._path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
        )
        with os.fdopen(fd, 'wb') as handle:
            handle.write(key)
        return key

    def _part(self, label: bytes, data: bytes) -> bytes:
        return hmac.new(self._key, label + data, hashlib.sha256).digest()

    def _stream(self, nonce: bytes, length: int) -> bytes:
        out = b''
        counter = 0
        while len(out) < length:
            out += self._part(b'enc', nonce + counter.to_bytes(4, 'big'))
            counter += 1
        return out[:length]

    def seal(self, secret: str) -> str:
        data = secret.encode()
        nonce = secrets.token_bytes(_NONCE_BYTES)
        body = bytes(
            a ^ b for a, b in zip(data, self._stream(nonce, len(data)))
        )
        tag = self._part(b'tag', nonce + body)[:_TAG_BYTES]
        return base64.urlsafe_b64encode(nonce + tag + body).decode()

    def open(self, box: str) -> Optional[str]:
        try:
            raw = base64.urlsafe_b64decode(box.encode())
        except (ValueError, TypeError):
            return None
        if len(raw) < _NONCE_BYTES + _TAG_BYTES:
            return None
        nonce = raw[:_NONCE_BYTES]
        tag = raw[_NONCE_BYTES : _NONCE_BYTES + _TAG_BYTES]
        body = raw[_NONCE_BYTES + _TAG_BYTES :]
        expected = self._part(b'tag', nonce + body)[:_TAG_BYTES]
        if not hmac.compare_digest(tag, expected):
            return None
        data = bytes(
            a ^ b for a, b in zip(body, self._stream(nonce, len(body)))
        )
        try:
            return data.decode()
        except UnicodeDecodeError:
            return None


class SubsonicCredentials:
    """App passwords of Subsonic apps, on top of :class:`AuthStore`."""

    def __init__(self, store: AuthStore, key_path: Path) -> None:
        self.store = store
        self._sealer = _Sealer(key_path)

    def create(
        self, user_id: int, name: str, ip: str = ''
    ) -> tuple[dict[str, Any], str]:
        """A new app password for *user_id*: ``(device, password)``. The
        password is shown once and never handed out again."""

        device, _token = self.store.create_device(
            name or 'Subsonic app', PLATFORM, ip, user_id
        )
        password = new_password()
        with self.store.db.connect() as conn:
            conn.execute(
                'INSERT INTO subsonic_passwords (device_id, user_id, '
                'secret_hash, secret_box, created_at) VALUES (?, ?, ?, ?, ?)',
                (
                    device['id'],
                    int(user_id),
                    _sha256(password),
                    self._sealer.seal(password),
                    _now(),
                ),
            )
        return device, password

    # Checking

    _COLUMNS = (
        'p.device_id, p.user_id, p.secret_hash, p.secret_box, '
        'd.last_seen_at, u.username, u.role'
    )
    _JOIN = (
        'FROM subsonic_passwords p '
        'JOIN auth_devices d ON d.id = p.device_id '
        'JOIN users u ON u.id = p.user_id '
        'WHERE d.revoked_at IS NULL'
    )

    def _signed_in(self, row: Any, ip: str) -> dict[str, Any]:
        self._touch(str(row['device_id']), row['last_seen_at'], ip)
        return {
            'device_id': str(row['device_id']),
            'user_id': int(row['user_id']),
            'username': str(row['username']),
            'role': str(row['role']),
        }

    def _touch(self, device_id: str, seen: Any, ip: str) -> None:
        """Note the app was used (at most once a minute, like a device)."""

        try:
            last = datetime.fromisoformat(str(seen)) if seen else None
        except ValueError:
            last = None
        now = datetime.now(timezone.utc)
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if last is not None and (now - last).total_seconds() < 60:
            return
        with self.store.db.connect() as conn:
            conn.execute(
                'UPDATE auth_devices SET last_seen_at = ?, last_ip = ? '
                'WHERE id = ?',
                (now.isoformat(), ip[:64], device_id),
            )

    def _cached(self, key: str) -> Optional[dict[str, Any]]:
        return self.store._signed_in.get(key)

    def _remember(self, key: str, value: dict[str, Any], gen: int) -> None:
        self.store._signed_in.put(key, value, generation=gen)

    def check_api_key(self, key: str, ip: str = '') -> Optional[dict]:
        """Who an ``apiKey`` belongs to, or ``None``."""

        if not key or len(key) > _MAX_INPUT:
            return None
        digest = _sha256(key)
        cache_key = 'ss:k:' + digest
        cached = self._cached(cache_key)
        if cached is not None:
            return cached
        gen = self.store._signed_in.generation()
        with self.store.db.connect() as conn:
            row = conn.execute(
                f'SELECT {self._COLUMNS} {self._JOIN} AND p.secret_hash = ?',
                (digest,),
            ).fetchone()
        if row is None:
            return None
        found = self._signed_in(row, ip)
        self._remember(cache_key, found, gen)
        return found

    def _rows_of(self, username: str) -> list[Any]:
        with self.store.db.connect() as conn:
            return conn.execute(
                f'SELECT {self._COLUMNS} {self._JOIN} '
                'AND lower(u.username) = lower(?)',
                (username,),
            ).fetchall()

    def check_password(
        self, username: str, password: str, ip: str = ''
    ) -> Optional[dict[str, Any]]:
        """Who signs in with *username* and an app *password*."""

        if not username or not password or len(password) > _MAX_INPUT:
            return None
        digest = _sha256(password)
        cache_key = f'ss:p:{username.lower()}:{digest}'
        cached = self._cached(cache_key)
        if cached is not None:
            return cached
        gen = self.store._signed_in.generation()
        match = None
        for row in self._rows_of(username):
            if hmac.compare_digest(str(row['secret_hash']), digest):
                match = row
        if match is None:
            return None
        found = self._signed_in(match, ip)
        self._remember(cache_key, found, gen)
        return found

    def check_token(
        self, username: str, token: str, salt: str, ip: str = ''
    ) -> Optional[dict[str, Any]]:
        """Who signs in with *username* and ``t = md5(password + s)``."""

        if (
            not username
            or not token
            or not salt
            or len(token) > _MAX_INPUT
            or len(salt) > _MAX_INPUT
        ):
            return None
        token = token.lower()
        cache_key = f'ss:t:{username.lower()}:{token}:{_sha256(salt)}'
        cached = self._cached(cache_key)
        if cached is not None:
            return cached
        gen = self.store._signed_in.generation()
        match = None
        for row in self._rows_of(username):
            secret = self._sealer.open(str(row['secret_box']))
            if secret is None:
                continue
            # MD5 is what the Subsonic protocol asks for.
            expected = hashlib.md5((secret + salt).encode()).hexdigest()
            if hmac.compare_digest(expected, token):
                match = row
        if match is None:
            return None
        found = self._signed_in(match, ip)
        self._remember(cache_key, found, gen)
        return found
