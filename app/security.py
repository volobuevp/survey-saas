"""Пароли и токены: scrypt из стандартной библиотеки, ничего стороннего.

Причина выбора: на Windows бинарные сборки bcrypt/argon2 периодически ломаются,
а hashlib.scrypt есть в Python из коробки и даёт нормальную стойкость.
Формат хеша версионирован, чтобы потом можно было поднять параметры без миграции паролей.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

_PREFIX = "scrypt"
_SALT_BYTES = 16
_KEY_BYTES = 64
_MAXMEM = 64 * 1024 * 1024


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def hash_password(password: str, *, n: int = 2**14, r: int = 8, p: int = 1) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=_KEY_BYTES, maxmem=_MAXMEM
    )
    return f"{_PREFIX}${n}${r}${p}${_b64e(salt)}${_b64e(derived)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n_raw, r_raw, p_raw, salt_raw, hash_raw = stored.split("$")
        if algo != _PREFIX:
            return False
        n, r, p = int(n_raw), int(r_raw), int(p_raw)
        salt, expected = _b64d(salt_raw), _b64d(hash_raw)
    except (ValueError, TypeError):
        return False

    derived = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=len(expected), maxmem=_MAXMEM
    )
    return hmac.compare_digest(derived, expected)


def dummy_verify(password: str, *, n: int = 2**14, r: int = 8, p: int = 1) -> None:
    """Сжигает столько же времени, сколько реальная проверка: не даём угадывать email по времени ответа."""
    hashlib.scrypt(b"dummy", salt=b"0" * _SALT_BYTES, n=n, r=r, p=p, dklen=_KEY_BYTES, maxmem=_MAXMEM)


def new_public_token() -> str:
    """128 бит энтропии — публичная ссылка не должна угадываться перебором."""
    return secrets.token_urlsafe(16)


def new_respondent_token() -> str:
    return secrets.token_urlsafe(24)
