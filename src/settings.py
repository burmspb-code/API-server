"""Агрегатор настроек ядра и подключённых модулей."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from src.core.config import CoreSettings
from src.core.modules import ModuleSpec

_LOGGER = logging.getLogger(__name__)


def _collect_module_settings() -> dict[str, Any]:
    """Собрать настройки модулей по их контракту, не зная их имён заранее."""
    package = import_module("src.modules")
    root = Path(package.__path__[0])
    collected: dict[str, Any] = {}
    for directory in sorted(root.iterdir()):
        if not directory.is_dir() or not (directory / "manifest.py").is_file():
            continue
        try:
            imported = import_module(f"{package.__name__}.{directory.name}")
        except ImportError as exc:
            _LOGGER.warning("Настройки модуля %s недоступны: %s", directory.name, exc)
            continue
        spec = getattr(imported, "MODULE", None)
        if not isinstance(spec, ModuleSpec):
            continue
        collected[spec.name] = spec.settings_type.from_env()
    return collected


@dataclass(frozen=True)
class AppSettings:
    """Настройки ядра и модулей, доступные точке сборки приложения."""

    core: CoreSettings
    modules: dict[str, Any]

    def __getattr__(self, name: str) -> Any:
        """Открыть настройки модуля как атрибут по его имени."""
        if name in self.modules:
            return self.modules[name]
        raise AttributeError(name)

    @classmethod
    def from_env(cls) -> AppSettings:
        """Собрать настройки из окружения и описаний найденных модулей."""
        load_dotenv()
        return cls(core=CoreSettings.from_env(), modules=_collect_module_settings())
