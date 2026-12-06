"""Загрузка переменных окружения и настроек ядра."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def env_str(name: str, default: str | None = None) -> str:
    """Вернуть переменную окружения, отказав при пустом или отсутствующем значении."""
    value = os.getenv(name, default)
    if value is None or value == "":
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def env_int(name: str, default: int) -> int:
    """Вернуть целочисленную переменную окружения со значением по умолчанию."""
    return int(env_str(name, str(default)))


def env_float(name: str, default: float) -> float:
    """Вернуть переменную окружения с плавающей точкой и fallback-значением."""
    return float(env_str(name, str(default)))


@dataclass(frozen=True)
class CoreSettings:
    """Настройки ядра: аутентификация и общие параметры сервиса."""

    username: str
    password_hash: str
    password_salt: str
    jwt_secret: str
    jwt_expires_in: int
    hls_secret: str
    hls_ttl: int
    log_level: str
    cors_origins: tuple[str, ...]
    db_path: Path

    @classmethod
    def from_env(cls) -> CoreSettings:
        """Собрать настройки ядра из окружения процесса и локального .env."""
        load_dotenv()
        return cls(
            username=env_str("API_USERNAME"),
            password_hash=env_str("API_PASSWORD_HASH"),
            password_salt=env_str("API_PASSWORD_SALT"),
            jwt_secret=env_str("JWT_SECRET"),
            jwt_expires_in=env_int("JWT_EXPIRES_IN", 2592000),
            hls_secret=env_str("HLS_TOKEN_SECRET"),
            hls_ttl=env_int("HLS_TOKEN_TTL", 600),
            log_level=env_str("LOG_LEVEL", "INFO"),
            cors_origins=tuple(
                origin.strip()
                for origin in os.getenv("CORS_ORIGINS", "").split(",")
                if origin.strip()
            ),
            db_path=Path(env_str("API_DB_PATH", "data/modules.db")),
        )
