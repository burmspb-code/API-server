"""Реестр подключаемых модулей приложения."""

from src.core.modules import ModuleSpec
from src.modules import camera, health

MODULES: tuple[ModuleSpec, ...] = (
    health.MODULE,
    camera.MODULE,
)
