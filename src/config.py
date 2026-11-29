"""Конфигурация сервиса на основе переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _env(name: str, default: str | None = None) -> str:
    """Вернуть переменную окружения или завершиться с ошибкой, если она пуста или отсутствует."""
    value = os.getenv(name, default)
    if value is None or value == "":
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _env_int(name: str, default: int) -> int:
    """Вернуть целочисленную переменную окружения со значением по умолчанию."""
    return int(_env(name, str(default)))


def _env_float(name: str, default: float) -> float:
    """Вернуть переменную окружения с плавающей точкой и значением по умолчанию."""
    return float(_env(name, str(default)))


@dataclass(frozen=True)
class Settings:
    """Настройки времени выполнения, загруженные из переменных окружения."""

    username: str
    password_hash: str
    password_salt: str
    jwt_secret: str
    jwt_expires_in: int
    hls_secret: str
    hls_ttl: int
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
    log_level: str

    @classmethod
    def from_env(cls) -> Settings:
        """Сформировать настройки из окружения процесса и локального файла .env."""
        load_dotenv()
        return cls(
            username=_env("API_USERNAME"),
            password_hash=_env("API_PASSWORD_HASH"),
            password_salt=_env("API_PASSWORD_SALT"),
            jwt_secret=_env("JWT_SECRET"),
            jwt_expires_in=_env_int("JWT_EXPIRES_IN", 2592000),
            hls_secret=_env("HLS_TOKEN_SECRET"),
            hls_ttl=_env_int("HLS_TOKEN_TTL", 300),
            frigate_base_url=_env("FRIGATE_BASE_URL").rstrip("/"),
            go2rtc_base_url=_env("GO2RTC_BASE_URL").rstrip("/"),
            frigate_timeout=_env_float("FRIGATE_TIMEOUT", 5.0),
            go2rtc_timeout=_env_float("GO2RTC_TIMEOUT", 10.0),
            hls_read_timeout=_env_float("HLS_READ_TIMEOUT", 30.0),
            mqtt_host=_env("MQTT_HOST"),
            mqtt_port=_env_int("MQTT_PORT", 1883),
            mqtt_topic=_env("MQTT_TOPIC", "frigate/profile/set"),
            mqtt_timeout=_env_float("MQTT_TIMEOUT", 5.0),
            profile_settle_seconds=_env_float("PROFILE_SETTLE_SECONDS", 0.7),
            camera_name=_env("CAMERA_NAME", "camera1"),
            profiles_path=Path(_env("PROFILES_PATH")),
            state_path=Path(_env("STATE_PATH")),
            pending_path=Path(_env("PENDING_PATH")),
            outbox_path=Path(_env("OUTBOX_PATH")),
            queue_cache_ttl=_env_int("QUEUE_CACHE_TTL", 300),
            event_retention_days=_env_int("EVENT_RETENTION_DAYS", 7),
            max_events_limit=_env_int("MAX_EVENTS_LIMIT", 200),
            log_level=_env("LOG_LEVEL", "INFO"),
        )
