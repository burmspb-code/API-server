"""Агрегатор настроек ядра и всех подключённых модулей."""

from __future__ import annotations

from dataclasses import dataclass

from dotenv import load_dotenv

from src.core.config import CoreSettings
from src.modules.camera.settings import CameraSettings
from src.modules.health.settings import HealthSettings


@dataclass(frozen=True)
class AppSettings:
    """Настройки ядра и модулей, доступные точке сборки приложения."""

    core: CoreSettings
    health: HealthSettings
    camera: CameraSettings

    @classmethod
    def from_env(cls) -> AppSettings:
        """Собрать все настройки из окружения процесса и локального .env."""
        load_dotenv()
        return cls(
            core=CoreSettings.from_env(),
            health=HealthSettings.from_env(),
            camera=CameraSettings.from_env(),
        )
