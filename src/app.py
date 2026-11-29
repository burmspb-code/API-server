"""Application factory with health, authentication and camera routes."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import quote

import httpx
import jwt
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src import __version__
from src.clients import FrigateClient
from src.config import Settings
from src.files import QueueCache, cached_queue_size, read_profile
from src.rate_limit import RateLimiter
from src.security import (
    ACCESS_TOKEN_TYPE,
    MEDIA_TOKEN_TYPE,
    create_token,
    decode_token,
    verify_password,
)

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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared HTTP resources and close them on shutdown."""
    settings: Settings = app.state.settings
    client = httpx.AsyncClient()
    app.state.http_client = client
    app.state.frigate = FrigateClient(client, settings)
    app.state.queue_cache = {}
    yield
    await client.aclose()


def current_settings(request: Request) -> Settings:
    """Return settings attached to the running application."""
    return request.app.state.settings


def get_frigate(request: Request) -> FrigateClient:
    """Return the upstream client attached to the running application."""
    return request.app.state.frigate


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    """Build a 401 response with the Bearer challenge."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _is_stale(event: dict, retention_days: int) -> bool:
    """Return True when an event is older than the retention window."""
    start = float(event.get("start_time", 0.0))
    cutoff = datetime.now().astimezone().timestamp() - retention_days * 86400
    return start < cutoff


def require_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(current_settings),
) -> str:
    """Authenticate a bearer token and apply the per-token request limit."""
    if credentials is None:
        raise _unauthorized()
    try:
        subject = decode_token(
            credentials.credentials,
            settings.jwt_secret,
            ACCESS_TOKEN_TYPE,
        )
    except jwt.PyJWTError as exc:
        raise _unauthorized("Invalid or expired token") from exc

    limiter: RateLimiter = request.app.state.request_limiter
    if not limiter.check(f"token:{subject}", 60, 60.0):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
        )
    return subject


def authenticate_media(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(current_settings),
) -> str:
    """Authenticate a query media token or a bearer access token."""
    query_token = request.query_params.get("token")
    if query_token:
        try:
            subject = decode_token(query_token, settings.hls_secret, MEDIA_TOKEN_TYPE)
        except jwt.PyJWTError as exc:
            raise _unauthorized("Invalid media token") from exc
        key = f"media:{query_token}"
    else:
        if credentials is None:
            raise _unauthorized()
        try:
            subject = decode_token(
                credentials.credentials,
                settings.jwt_secret,
                ACCESS_TOKEN_TYPE,
            )
        except jwt.PyJWTError as exc:
            raise _unauthorized("Invalid or expired token") from exc
        key = f"token:{credentials.credentials}"

    limiter: RateLimiter = request.app.state.request_limiter
    if not limiter.check(key, 60, 60.0):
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


@router.get("/api/cam/status")
async def camera_status(
    request: Request,
    user: str = Depends(require_user),
    settings: Settings = Depends(current_settings),
) -> dict:
    """Return the combined camera, profile and queue status."""
    try:
        profile, _changed = read_profile(settings.profiles_path)
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(503, "Profile state unavailable") from exc

    camera: dict = {}
    fps = 0.0
    try:
        stats = await get_frigate(request).get_stats()
        camera = stats.get("cameras", {}).get(settings.camera_name, {})
        fps = float(camera.get("camera_fps", 0.0))
    except (httpx.HTTPError, AttributeError, TypeError, ValueError):
        camera = {}
        fps = 0.0

    cache: QueueCache = request.app.state.queue_cache
    queue_bytes = cached_queue_size(
        settings.outbox_path,
        cache,
        settings.queue_cache_ttl,
    )
    return {
        "profile": profile,
        "camera_online": fps > 0,
        "camera_fps": fps,
        "detection_enabled": bool(camera.get("detection_enabled", False)),
        "connection_quality": camera.get("connection_quality", "unknown"),
        "reconnects_last_hour": int(camera.get("reconnects_last_hour", 0)),
        "review_queue_bytes": queue_bytes,
        "server_time": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


@router.get("/api/cam/events")
async def list_events(
    request: Request,
    limit: int = Query(50, ge=1),
    before: float | None = Query(None, ge=0),
    user: str = Depends(require_user),
    settings: Settings = Depends(current_settings),
) -> list[dict]:
    """Return recent person events with short-lived media URLs."""
    capped = min(limit, settings.max_events_limit)
    upstream_limit = min(max(capped * 2, capped), settings.max_events_limit)
    try:
        raw_events = await get_frigate(request).get_events(upstream_limit)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Event source unavailable") from exc

    media_token = create_token(
        settings.hls_secret,
        user,
        MEDIA_TOKEN_TYPE,
        settings.hls_ttl,
    )
    events: list[dict] = []
    for item in raw_events:
        if "id" not in item:
            continue
        event_id = str(item["id"])
        start = float(item.get("start_time", 0.0))
        if before is not None and start >= before:
            continue
        data = item.get("data") or {}
        quoted_id = quote(event_id, safe="")
        events.append(
            {
                "id": event_id,
                "time": start,
                "label": str(item.get("label", "person")),
                "score": float(data.get("score", 0.0)),
                "has_clip": bool(item.get("has_clip", False)),
                "has_snapshot": bool(item.get("has_snapshot", False)),
                "snapshot_url": f"/api/cam/events/{quoted_id}/snapshot.jpg?token={media_token}",
                "clip_url": f"/api/cam/events/{quoted_id}/clip.mp4?token={media_token}",
            }
        )
    events.sort(key=lambda event: event["time"], reverse=True)
    return events[:capped]


@router.get("/api/cam/events/{event_id}/snapshot.jpg")
async def event_snapshot(
    event_id: str,
    request: Request,
    user: str = Depends(authenticate_media),
    settings: Settings = Depends(current_settings),
) -> Response:
    """Return an event snapshot as JPEG bytes without re-encoding."""
    client = get_frigate(request)
    try:
        event = await client.get_event(event_id)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Event source unavailable") from exc
    if not event.get("has_snapshot") or _is_stale(event, settings.event_retention_days):
        raise HTTPException(404, "Snapshot not available")
    try:
        image = await client.get_snapshot(event_id)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(404, "Snapshot not available") from exc
        raise HTTPException(502, "Snapshot source unavailable") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Snapshot source unavailable") from exc
    return Response(content=image, media_type="image/jpeg")


@router.get("/api/cam/events/{event_id}/clip.mp4")
async def event_clip(
    event_id: str,
    request: Request,
    user: str = Depends(authenticate_media),
    settings: Settings = Depends(current_settings),
) -> StreamingResponse:
    """Stream an event clip with support for Range requests."""
    client = get_frigate(request)
    try:
        event = await client.get_event(event_id)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Event source unavailable") from exc
    if not event.get("has_clip") or _is_stale(event, settings.event_retention_days):
        raise HTTPException(404, "Clip not available")

    try:
        upstream_status, headers, body = await client.stream_clip(
            event_id,
            request.headers.get("range"),
        )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Clip source unavailable") from exc
    if upstream_status == 404:
        raise HTTPException(404, "Clip not available")
    if upstream_status not in (200, 206):
        raise HTTPException(502, "Clip source unavailable")
    return StreamingResponse(
        body,
        status_code=upstream_status,
        headers=headers,
        media_type=headers.get("content-type", "video/mp4"),
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application with routes and isolated limiters."""
    app = FastAPI(
        title="API Server",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings if settings is not None else Settings.from_env()
    app.state.login_limiter = RateLimiter()
    app.state.request_limiter = RateLimiter()
    app.state.queue_cache = {}
    app.include_router(router)
    return app
