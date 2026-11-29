"""Настройки модуля health."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.core.config import env_str


@dataclass(frozen=True)
class HealthSettings:
    """Настройки self-check и списка проверок сервера."""

    checks_file: Path

    @classmethod
    def from_env(cls) -> HealthSettings:
        """Вернуть путь к файлу описания проверок из окружения."""
        return cls(
            checks_file=Path(
                env_str("HEALTH_CHECKS_FILE", "config/health-checks.json"),
            ),
        )
