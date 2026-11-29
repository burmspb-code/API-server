"""Фабрика приложения с маршрутами health, аутентификации и камеры."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

import httpx
import jwt
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src import __version__
from src.clients import FrigateClient, Go2RTCClient
from src.config import Settings
from src.files import QueueCache, cached_queue_size, read_profile
from src.rate_limit import RateLimiter
from src.security import (
    ACCESS_TOKEN_TYPE,
    HLS_TOKEN_TYPE,
    MEDIA_TOKEN_TYPE,
    create_token,
    decode_token,
    verify_password,
)

router = APIRouter()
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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Создать общие HTTP-ресурсы и закрыть их при завершении работы."""
    settings: Settings = app.state.settings
    client = httpx.AsyncClient()
    app.state.http_client = client
    app.state.frigate = FrigateClient(client, settings)
    app.state.go2rtc = Go2RTCClient(client, settings)
    app.state.queue_cache = {}
    yield
    await client.aclose()


def current_settings(request: Request) -> Settings:
    """Вернуть настройки, прикреплённые к работающему приложению."""
    return request.app.state.settings


def get_frigate(request: Request) -> FrigateClient:
    """Вернуть клиент вышестоящего API, прикреплённый к приложению."""
    return request.app.state.frigate


def get_go2rtc(request: Request) -> Go2RTCClient:
    """Вернуть клиент go2rtc, прикреплённый к приложению."""
    return request.app.state.go2rtc


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    """Сформировать ответ 401 с вызовом Bearer."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _is_stale(event: dict, retention_days: int) -> bool:
    """Вернуть True, если событие старше окна хранения."""
    start = float(event.get("start_time", 0.0))
    cutoff = datetime.now().astimezone().timestamp() - retention_days * 86400
    return start < cutoff


def _rewrite_playlist(text: str, target: str, token: str) -> str:
    """Переписать относительные URI плейлиста на маршруты нашего сервиса."""
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            lines.append(line)
            continue
        parts = urlsplit(stripped)
        if not parts.path.lstrip("/").startswith("hls/"):
            lines.append(line)
            continue
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["token"] = token
        lines.append(f"{target}?{urlencode(query)}")
    return "\n".join(lines) + "\n"


def require_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(current_settings),
) -> str:
    """Проверить Bearer-токен и применить лимит запросов на токен."""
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
    """Проверить медиа-токен из query или токен доступа Bearer."""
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


def authenticate_hls(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(current_settings),
) -> str:
    """Проверить HLS-токен из query или Bearer-токен доступа."""
    query_token = request.query_params.get("token")
    if query_token:
        try:
            subject = decode_token(query_token, settings.hls_secret, HLS_TOKEN_TYPE)
        except jwt.PyJWTError as exc:
            raise _unauthorized("Invalid HLS token") from exc
        key = f"hls:{query_token}"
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
    """Сообщить о состоянии сервиса без аутентификации."""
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


@router.get("/api/cam/status")
async def camera_status(
    request: Request,
    user: str = Depends(require_user),
    settings: Settings = Depends(current_settings),
) -> dict:
    """Вернуть суммарный статус камеры, профиля и очереди."""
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
    """Вернуть последние события person с короткоживущими медиа-URL."""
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
    """Вернуть снимок события в байтах JPEG без перекодирования."""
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
    """Передавать клип события потоком с поддержкой запросов Range."""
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


@router.get("/api/cam/live/token")
def live_token(
    settings: Settings = Depends(current_settings),
    user: str = Depends(require_user),
) -> dict[str, object]:
    """Выдать короткоживущий токен и URL основного потока."""
    token = create_token(
        settings.hls_secret,
        user,
        HLS_TOKEN_TYPE,
        settings.hls_ttl,
    )
    return {
        "token": token,
        "expires_in": settings.hls_ttl,
        "url": f"/api/cam/live/main.m3u8?token={token}",
    }


@router.get("/api/cam/live/main.m3u8")
@router.get("/api/cam/live/sub.m3u8")
async def live_master(
    request: Request,
    user: str = Depends(authenticate_hls),
    settings: Settings = Depends(current_settings),
) -> Response:
    """Проксировать мастер-плейлист go2rtc и переписать его URI."""
    quality = "main" if request.url.path.endswith("main.m3u8") else "sub"
    src = f"{settings.camera_name}_{quality}"
    try:
        playlist = await get_go2rtc(request).get_master_playlist(src)
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Live stream unavailable") from exc
    token = request.query_params.get("token")
    if token is None:
        token = create_token(settings.hls_secret, user, HLS_TOKEN_TYPE, settings.hls_ttl)
    content = _rewrite_playlist(
        playlist,
        "/api/cam/live/hls/playlist.m3u8",
        token,
    )
    return Response(
        content=content,
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/api/cam/live/hls/playlist.m3u8")
async def live_playlist(
    request: Request,
    playlist_id: str = Query(..., alias="id"),
    user: str = Depends(authenticate_hls),
    settings: Settings = Depends(current_settings),
) -> Response:
    """Проксировать медиа-плейлист go2rtc и переписать URI сегментов."""
    try:
        playlist = await get_go2rtc(request).get_media_playlist({"id": playlist_id})
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Live stream unavailable") from exc
    token = request.query_params.get("token")
    if token is None:
        token = create_token(settings.hls_secret, user, HLS_TOKEN_TYPE, settings.hls_ttl)
    content = _rewrite_playlist(
        playlist,
        "/api/cam/live/hls/segment.ts",
        token,
    )
    return Response(
        content=content,
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/api/cam/live/hls/segment.ts")
async def live_segment(
    request: Request,
    playlist_id: str = Query(..., alias="id"),
    n: int = Query(..., ge=0),
    user: str = Depends(authenticate_hls),
    settings: Settings = Depends(current_settings),
) -> StreamingResponse:
    """Передать сегмент HLS потоком без перекодирования."""
    try:
        upstream_status, headers, body = await get_go2rtc(request).stream_segment(
            {"id": playlist_id, "n": n},
        )
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Live stream unavailable") from exc
    if upstream_status == 404:
        raise HTTPException(404, "Segment not available")
    if upstream_status != 200:
        raise HTTPException(503, "Live stream unavailable")
    headers["Cache-Control"] = "no-store"
    return StreamingResponse(
        body,
        status_code=upstream_status,
        headers=headers,
        media_type=headers.get("content-type", "video/mp2t"),
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Собрать приложение FastAPI с маршрутами и изолированными ограничителями."""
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
