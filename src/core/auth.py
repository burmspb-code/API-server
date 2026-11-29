"""Аутентификация, токены и лимиты общего уровня."""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src.core.config import CoreSettings
from src.core.errors import unauthorized
from src.core.rate_limit import RateLimiter

PBKDF2_ITERATIONS = 200_000
ACCESS_TOKEN_TYPE = "access"
HLS_TOKEN_TYPE = "hls"
MEDIA_TOKEN_TYPE = "media"

router = APIRouter(prefix="/api/mib")
bearer_scheme = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    """Учётные данные, отправляемые в эндпоинт входа."""

    username: str
    password: str


class LoginResponse(BaseModel):
    """Токен доступа, возвращаемый эндпоинтом входа."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


def core_settings(request: Request) -> CoreSettings:
    """Вернуть настройки ядра из состояния приложения."""
    return request.app.state.settings.core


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


def _limit_request(request: Request, key: str) -> None:
    """Применить лимит 60 запросов в минуту к заданному ключу."""
    limiter: RateLimiter = request.app.state.request_limiter
    if not limiter.check(key, 60, 60.0):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
        )


def require_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: CoreSettings = Depends(core_settings),
) -> str:
    """Проверить Bearer-токен и применить лимит запросов на токен."""
    if credentials is None:
        raise unauthorized()
    try:
        subject = decode_token(
            credentials.credentials,
            settings.jwt_secret,
            ACCESS_TOKEN_TYPE,
        )
    except jwt.PyJWTError as exc:
        raise unauthorized("Invalid or expired token") from exc
    _limit_request(request, f"token:{subject}")
    return subject


def authenticate_media(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: CoreSettings = Depends(core_settings),
) -> str:
    """Проверить медиа-токен из query или токен доступа Bearer."""
    query_token = request.query_params.get("token")
    if query_token:
        try:
            subject = decode_token(query_token, settings.hls_secret, MEDIA_TOKEN_TYPE)
        except jwt.PyJWTError as exc:
            raise unauthorized("Invalid media token") from exc
        key = f"media:{query_token}"
    else:
        if credentials is None:
            raise unauthorized()
        try:
            subject = decode_token(
                credentials.credentials,
                settings.jwt_secret,
                ACCESS_TOKEN_TYPE,
            )
        except jwt.PyJWTError as exc:
            raise unauthorized("Invalid or expired token") from exc
        key = f"token:{credentials.credentials}"
    _limit_request(request, key)
    return subject


def authenticate_hls(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: CoreSettings = Depends(core_settings),
) -> str:
    """Проверить HLS-токен из query или Bearer-токен доступа."""
    query_token = request.query_params.get("token")
    if query_token:
        try:
            subject = decode_token(query_token, settings.hls_secret, HLS_TOKEN_TYPE)
        except jwt.PyJWTError as exc:
            raise unauthorized("Invalid HLS token") from exc
        key = f"hls:{query_token}"
    else:
        if credentials is None:
            raise unauthorized()
        try:
            subject = decode_token(
                credentials.credentials,
                settings.jwt_secret,
                ACCESS_TOKEN_TYPE,
            )
        except jwt.PyJWTError as exc:
            raise unauthorized("Invalid or expired token") from exc
        key = f"token:{credentials.credentials}"
    _limit_request(request, key)
    return subject


@router.post("/auth/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    settings: CoreSettings = Depends(core_settings),
) -> LoginResponse:
    """Обменять корректные учётные данные на долгоживущий токен доступа."""
    limiter: RateLimiter = request.app.state.login_limiter
    client_ip = request.client.host if request.client else "unknown"
    if not limiter.check(f"login:{client_ip}", 5, 60.0):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts",
        )
    if payload.username != settings.username or not verify_password(
        payload.password,
        settings.password_hash,
        settings.password_salt,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    token = create_token(
        settings.jwt_secret,
        settings.username,
        ACCESS_TOKEN_TYPE,
        settings.jwt_expires_in,
    )
    return LoginResponse(access_token=token, expires_in=settings.jwt_expires_in)
