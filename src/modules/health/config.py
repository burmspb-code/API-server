"""Настройки модуля health."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.core.config import env_str


@dataclass(frozen=True)
class HealthSettings:
    """Настройки self-check и списка проверок сервера."""

    checks_file: Path
    security_policy_file: Path

    @classmethod
    def from_env(cls) -> HealthSettings:
        """Вернуть пути к описаниям проверок и политики безопасности."""
        return cls(
            checks_file=Path(
                env_str("HEALTH_CHECKS_FILE", "config/health-checks.json"),
            ),
            security_policy_file=Path(
                env_str("SECURITY_POLICY_FILE", "config/security-policy.json"),
            ),
        )
