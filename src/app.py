"""Application factory with health and authentication routes."""

from __future__ import annotations

from datetime import datetime

import jwt
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src import __version__
from src.config import Settings
from src.rate_limit import RateLimiter
from src.security import ACCESS_TOKEN_TYPE, create_token, decode_token, verify_password

router = APIRouter()
bearer_scheme = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    """Credentials submitted to the login endpoint."""

    username: str
    password: str


class LoginResponse(BaseModel):
    """Access token returned by the login endpoint."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


def current_settings(request: Request) -> Settings:
    """Return settings attached to the running application."""
    return request.app.state.settings


def require_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(current_settings),
) -> str:
    """Authenticate a bearer token and apply the per-token request limit."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        subject = decode_token(
            credentials.credentials,
            settings.jwt_secret,
            ACCESS_TOKEN_TYPE,
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    limiter: RateLimiter = request.app.state.request_limiter
    if not limiter.check(f"token:{subject}", 60, 60.0):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
        )
    return subject


@router.get("/api/health")
def health() -> dict[str, str]:
    """Report service health without requiring authentication."""
    return {
        "status": "ok",
        "version": __version__,
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


@router.post("/api/mib/auth/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    settings: Settings = Depends(current_settings),
) -> LoginResponse:
    """Exchange valid credentials for a long-lived access token."""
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


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application with routes and isolated limiters."""
    app = FastAPI(
        title="API Server",
        version=__version__,
        docs_url=None,
        redoc_url=None,
    )
    app.state.settings = settings if settings is not None else Settings.from_env()
    app.state.login_limiter = RateLimiter()
    app.state.request_limiter = RateLimiter()
    app.include_router(router)
    return app
