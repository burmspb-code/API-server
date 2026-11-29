"""Настройки модуля камеры."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.core.config import env_float, env_int, env_str


@dataclass(frozen=True)
class CameraSettings:
    """Настройки источников данных и таймаутов камеры."""

    frigate_base_url: str
    go2rtc_base_url: str
    frigate_timeout: float
    go2rtc_timeout: float
    hls_read_timeout: float
    mqtt_host: str
    mqtt_port: int
    mqtt_topic: str
    mqtt_timeout: float
    profile_settle_seconds: float
    camera_name: str
    profiles_path: Path
    state_path: Path
    pending_path: Path
    outbox_path: Path
    queue_cache_ttl: int
    event_retention_days: int
    max_events_limit: int

    @classmethod
    def from_env(cls) -> CameraSettings:
        """Собрать настройки камеры из переменных окружения."""
        return cls(
            frigate_base_url=env_str("FRIGATE_BASE_URL").rstrip("/"),
            go2rtc_base_url=env_str("GO2RTC_BASE_URL").rstrip("/"),
            frigate_timeout=env_float("FRIGATE_TIMEOUT", 5.0),
            go2rtc_timeout=env_float("GO2RTC_TIMEOUT", 10.0),
            hls_read_timeout=env_float("HLS_READ_TIMEOUT", 30.0),
            mqtt_host=env_str("MQTT_HOST"),
            mqtt_port=env_int("MQTT_PORT", 1883),
            mqtt_topic=env_str("MQTT_TOPIC", "frigate/profile/set"),
            mqtt_timeout=env_float("MQTT_TIMEOUT", 5.0),
            profile_settle_seconds=env_float("PROFILE_SETTLE_SECONDS", 0.7),
            camera_name=env_str("CAMERA_NAME", "camera1"),
            profiles_path=Path(env_str("PROFILES_PATH")),
            state_path=Path(env_str("STATE_PATH")),
            pending_path=Path(env_str("PENDING_PATH")),
            outbox_path=Path(env_str("OUTBOX_PATH")),
            queue_cache_ttl=env_int("QUEUE_CACHE_TTL", 300),
            event_retention_days=env_int("EVENT_RETENTION_DAYS", 7),
            max_events_limit=env_int("MAX_EVENTS_LIMIT", 200),
        )
