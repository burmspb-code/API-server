"""Маршруты модуля камеры: статус, события, live и медиа."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Literal
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from src.core.auth import (
    HLS_TOKEN_TYPE,
    MEDIA_TOKEN_TYPE,
    authenticate_hls,
    authenticate_media,
    core_settings,
    create_token,
    require_user,
)
from src.core.config import CoreSettings
from src.modules.camera.config import CameraSettings
from src.modules.camera.domain.events import is_stale
from src.modules.camera.domain.hls import parse_master_info, rewrite_playlist
from src.modules.camera.infrastructure.clients import FrigateClient, Go2RTCClient
from src.modules.camera.infrastructure.files import (
    QueueCache,
    cached_queue_size,
    read_profile,
)
from src.modules.camera.infrastructure.mqtt import MqttClient, MqttError

router = APIRouter()


class ControlRequest(BaseModel):
    """Команда управления профилем камеры."""

    profile: Literal["armed", "disarmed"]


class ControlResponse(BaseModel):
    """Подтверждённое состояние профиля."""

    profile: str
    ok: bool = True
    changed_at: float


def camera_settings(request: Request) -> CameraSettings:
    """Вернуть настройки модуля камеры из состояния приложения."""
    return request.app.state.settings.camera


def get_frigate(request: Request) -> FrigateClient:
    """Вернуть клиент Frigate, при необходимости с тестовой заглушкой."""
    override = getattr(request.app.state, "frigate", None)
    if override is not None:
        return override
    return FrigateClient(request.app.state.http_client, camera_settings(request))


def get_go2rtc(request: Request) -> Go2RTCClient:
    """Вернуть клиент go2rtc, при необходимости с тестовой заглушкой."""
    override = getattr(request.app.state, "go2rtc", None)
    if override is not None:
        return override
    return Go2RTCClient(request.app.state.http_client, camera_settings(request))


def get_mqtt(request: Request) -> MqttClient:
    """Вернуть MQTT-клиент, при необходимости с тестовой заглушкой."""
    override = getattr(request.app.state, "mqtt", None)
    if override is not None:
        return override
    return MqttClient(camera_settings(request))


@router.get("/status")
async def camera_status(
    request: Request,
    user: str = Depends(require_user),
    settings: CameraSettings = Depends(camera_settings),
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

    cache: QueueCache = request.app.state.camera_queue_cache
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


@router.get("/events")
async def list_events(
    request: Request,
    limit: int = Query(50, ge=1),
    before: float | None = Query(None, ge=0),
    user: str = Depends(require_user),
    core_cfg: CoreSettings = Depends(core_settings),
    settings: CameraSettings = Depends(camera_settings),
) -> list[dict]:
    """Вернуть последние события person с короткоживущими медиа-URL."""
    capped = min(limit, settings.max_events_limit)
    upstream_limit = min(max(capped * 2, capped), settings.max_events_limit)
    try:
        raw_events = await get_frigate(request).get_events(upstream_limit)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Event source unavailable") from exc

    media_token = create_token(
        core_cfg.hls_secret,
        user,
        MEDIA_TOKEN_TYPE,
        core_cfg.hls_ttl,
    )
    events: list[dict] = []
    for item in raw_events:
        if "id" not in item:
            continue
        event_id = str(item["id"])
        started = float(item.get("start_time", 0.0))
        if before is not None and started >= before:
            continue
        data = item.get("data") or {}
        quoted_id = quote(event_id, safe="")
        events.append(
            {
                "id": event_id,
                "time": started,
                "label": str(item.get("label", "person")),
                "score": float(data.get("score", 0.0)),
                "has_clip": bool(item.get("has_clip", False)),
                "has_snapshot": bool(item.get("has_snapshot", False)),
                "snapshot_url": (
                    f"/api/mib/camera/events/{quoted_id}/snapshot.jpg"
                    f"?token={media_token}"
                ),
                "clip_url": (
                    f"/api/mib/camera/events/{quoted_id}/clip.mp4"
                    f"?token={media_token}"
                ),
            }
        )
    events.sort(key=lambda event: event["time"], reverse=True)
    return events[:capped]


@router.get("/events/{event_id}/snapshot.jpg")
async def event_snapshot(
    event_id: str,
    request: Request,
    user: str = Depends(authenticate_media),
    settings: CameraSettings = Depends(camera_settings),
) -> Response:
    """Вернуть снимок события в байтах JPEG без перекодирования."""
    client = get_frigate(request)
    try:
        event = await client.get_event(event_id)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Event source unavailable") from exc
    if not event.get("has_snapshot") or is_stale(event, settings.event_retention_days):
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


@router.get("/events/{event_id}/clip.mp4")
async def event_clip(
    event_id: str,
    request: Request,
    user: str = Depends(authenticate_media),
    settings: CameraSettings = Depends(camera_settings),
) -> StreamingResponse:
    """Передавать клип события потоком с поддержкой запросов Range."""
    client = get_frigate(request)
    try:
        event = await client.get_event(event_id)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Event source unavailable") from exc
    if not event.get("has_clip") or is_stale(event, settings.event_retention_days):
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
    headers.pop("content-length", None)
    return StreamingResponse(
        body,
        status_code=upstream_status,
        headers=headers,
        media_type=headers.get("content-type", "video/mp4"),
    )


@router.get("/live/token")
def live_token(
    request: Request,
    user: str = Depends(require_user),
    core_cfg: CoreSettings = Depends(core_settings),
) -> dict[str, object]:
    """Выдать короткоживущий HLS-токен и URL основного потока."""
    token = create_token(
        core_cfg.hls_secret,
        user,
        HLS_TOKEN_TYPE,
        core_cfg.hls_ttl,
    )
    return {
        "token": token,
        "expires_in": core_cfg.hls_ttl,
        "url": f"/api/mib/camera/live/main.m3u8?token={token}",
    }


@router.get("/live/info")
async def live_info(
    request: Request,
    quality: Literal["main", "sub"] = Query("main"),
    user: str = Depends(authenticate_hls),
    core_cfg: CoreSettings = Depends(core_settings),
    settings: CameraSettings = Depends(camera_settings),
) -> dict[str, object]:
    """Забронировать поток и вернуть его параметры с готовой ссылкой на плейлист."""
    src = f"{settings.camera_name}_{quality}"
    try:
        playlist = await get_go2rtc(request).get_master_playlist(src)
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Live stream unavailable") from exc
    if not playlist.strip():
        raise HTTPException(503, "Live stream unavailable")

    token = request.query_params.get("token")
    if token is None:
        token = create_token(core_cfg.hls_secret, user, HLS_TOKEN_TYPE, core_cfg.hls_ttl)
    content = rewrite_playlist(playlist, "/api/mib/camera/live/hls/playlist.m3u8", token)
    info = parse_master_info(content)
    if info is None:
        raise HTTPException(503, "Live stream unavailable")
    return {
        "quality": quality,
        "source": src,
        "codec": info["codec"],
        "bitrate_bps": info["bitrate_bps"],
        "width": info.get("width"),
        "height": info.get("height"),
        "playlist_url": info["playlist_url"],
        "expires_in": core_cfg.hls_ttl,
        "server_time": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


@router.get("/live/main.m3u8")
@router.get("/live/sub.m3u8")
async def live_master(
    request: Request,
    user: str = Depends(authenticate_hls),
    core_cfg: CoreSettings = Depends(core_settings),
    settings: CameraSettings = Depends(camera_settings),
) -> Response:
    """Проксировать мастер-плейлист go2rtc и переписать его URI."""
    quality = "main" if request.url.path.endswith("main.m3u8") else "sub"
    src = f"{settings.camera_name}_{quality}"
    try:
        playlist = await get_go2rtc(request).get_master_playlist(src)
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Live stream unavailable") from exc
    if not playlist.strip():
        raise HTTPException(503, "Live stream unavailable")
    token = request.query_params.get("token")
    if token is None:
        token = create_token(core_cfg.hls_secret, user, HLS_TOKEN_TYPE, core_cfg.hls_ttl)
    content = rewrite_playlist(
        playlist,
        "/api/mib/camera/live/hls/playlist.m3u8",
        token,
    )
    return Response(
        content=content,
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/live/hls/playlist.m3u8")
async def live_playlist(
    request: Request,
    playlist_id: str = Query(..., alias="id"),
    user: str = Depends(authenticate_hls),
    core_cfg: CoreSettings = Depends(core_settings),
) -> Response:
    """Проксировать медиа-плейлист go2rtc и переписать URI сегментов."""
    try:
        playlist = await get_go2rtc(request).get_media_playlist({"id": playlist_id})
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Live stream unavailable") from exc
    if not playlist.strip():
        raise HTTPException(503, "Live stream unavailable")
    token = request.query_params.get("token")
    if token is None:
        token = create_token(core_cfg.hls_secret, user, HLS_TOKEN_TYPE, core_cfg.hls_ttl)
    content = rewrite_playlist(
        playlist,
        "/api/mib/camera/live/hls/segment.ts",
        token,
    )
    return Response(
        content=content,
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/live/hls/segment.ts")
async def live_segment(
    request: Request,
    playlist_id: str = Query(..., alias="id"),
    n: int = Query(..., ge=0),
    user: str = Depends(authenticate_hls),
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
    headers.pop("content-length", None)
    return StreamingResponse(
        body,
        status_code=upstream_status,
        headers=headers,
        media_type=headers.get("content-type", "video/mp2t"),
    )


@router.post("/control", response_model=ControlResponse)
async def control_profile(
    payload: ControlRequest,
    request: Request,
    user: str = Depends(require_user),
    settings: CameraSettings = Depends(camera_settings),
) -> ControlResponse:
    """Отправить команду профиля и подтвердить её через файл состояния."""
    try:
        await asyncio.to_thread(get_mqtt(request).publish, payload.profile)
    except MqttError as exc:
        raise HTTPException(503, "Control unavailable") from exc

    await asyncio.sleep(settings.profile_settle_seconds)
    try:
        profile, changed_at = read_profile(settings.profiles_path)
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(503, "Profile state unavailable") from exc
    if profile != payload.profile:
        raise HTTPException(503, "Profile confirmation failed")
    return ControlResponse(profile=profile, ok=True, changed_at=changed_at)


def register_camera_state(app: FastAPI, _prefix: str) -> None:
    """Подготовить собственное состояние модуля камеры."""
    app.state.camera_queue_cache = {}
