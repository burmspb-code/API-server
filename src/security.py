"""Вспомогательные функции проверки пароля и подписи JWT."""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import jwt

PBKDF2_ITERATIONS = 200_000
ACCESS_TOKEN_TYPE = "access"
HLS_TOKEN_TYPE = "hls"
MEDIA_TOKEN_TYPE = "media"


def verify_password(password: str, password_hash: str, password_salt: str) -> bool:
    """Сравнить пароль с сохранённым PBKDF2-хэшем за постоянное время."""
    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(password_salt),
        PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(candidate.hex(), password_hash)


def create_token(secret: str, subject: str, token_type: str, expires_in: int) -> str:
    """Подписать JWT с субъектом и явно указанным типом токена."""
    issued_at = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "type": token_type,
        "iat": issued_at,
        "exp": issued_at + timedelta(seconds=expires_in),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token: str, secret: str, expected_type: str) -> str:
    """Проверить JWT и вернуть его субъект, если тип токена совпадает."""
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("unexpected token type")
    return str(payload["sub"])
