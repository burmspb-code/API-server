"""Password verification and JWT signing helpers."""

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
    """Compare a password with a stored PBKDF2 hash in constant time."""
    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(password_salt),
        PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(candidate.hex(), password_hash)


def create_token(secret: str, subject: str, token_type: str, expires_in: int) -> str:
    """Sign a JWT carrying a subject and an explicit token type."""
    issued_at = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "type": token_type,
        "iat": issued_at,
        "exp": issued_at + timedelta(seconds=expires_in),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token: str, secret: str, expected_type: str) -> str:
    """Validate a JWT and return its subject when the token type matches."""
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("unexpected token type")
    return str(payload["sub"])
