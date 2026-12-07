"""Инициализация каталога модулей из описаний, найденных на диске."""

from __future__ import annotations

import importlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from src.core.db import EndpointRecord, ModuleStore
from src.core.modules import (
    EndpointSpec,
    ModuleManifest,
    ModuleSpec,
    manifest_digest,
    validate_manifest,
)

_LOGGER = logging.getLogger(__name__)
_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass(frozen=True)
class LoadedModule:
    """Модуль, который разрешено подключать после инициализации."""

    name: str
    spec: ModuleSpec
    package: str


def _to_record(endpoint: EndpointSpec) -> EndpointRecord:
    """Преобразовать описание эндпоинта в запись для БД."""
    return EndpointRecord(
        key=endpoint.key,
        path=endpoint.path,
        method=endpoint.method,
        title=endpoint.title,
        description=endpoint.description,
        is_panel=endpoint.is_panel,
        panel_group=endpoint.panel_group,
        sort_order=endpoint.sort_order,
    )


class ModuleInitializer:
    """Собирает описания модулей с диска и обновляет каталог в SQLite."""

    def __init__(
        self,
        store: ModuleStore,
        modules_root: Path,
        package_root: str = "src.modules",
    ) -> None:
        """Задать хранилище, каталог модулей и корневой пакет импорта."""
        self._store = store
        self._root = modules_root
        self._package_root = package_root

    def initialize(self) -> tuple[LoadedModule, ...]:
        """Обновить каталог и вернуть включённые модули, готовые к подключению."""
        self._store.init_schema()
        specs: dict[str, ModuleSpec] = {}
        seen: set[str] = set()
        for directory in sorted(self._root.iterdir()):
            if not self._is_candidate(directory):
                continue
            loaded = self._load(directory.name)
            if loaded is None:
                continue
            spec, manifest = loaded
            seen.add(directory.name)
            specs[directory.name] = spec
            self._save(directory.name, spec, manifest)

        for record in self._store.list_modules():
            if record.name not in seen:
                self._store.set_present(record.name, False)

        return tuple(
            LoadedModule(
                name=record.name,
                spec=specs[record.name],
                package=f"{self._package_root}.{record.name}",
            )
            for record in self._store.list_modules(enabled_only=True, present_only=True)
            if record.name in specs
        )

    def _is_candidate(self, directory: Path) -> bool:
        """Проверить, что каталог похож на подключаемый модуль."""
        return (
            directory.is_dir()
            and bool(_NAME_PATTERN.fullmatch(directory.name))
            and (directory / "__init__.py").is_file()
            and (directory / "manifest.py").is_file()
        )

    def _load(self, name: str) -> tuple[ModuleSpec, ModuleManifest] | None:
        """Импортировать модуль и проверить его описание."""
        package = f"{self._package_root}.{name}"
        try:
            imported = importlib.import_module(package)
            spec = imported.MODULE
            if not isinstance(spec, ModuleSpec):
                raise ValueError("MODULE должен быть ModuleSpec")
            manifest = spec.manifest
            if manifest is None:
                raise ValueError("отсутствует manifest")
            validate_manifest(manifest, expected_name=name)
        except Exception as exc:
            _LOGGER.warning("Модуль %s пропущен: %s", package, exc)
            return None
        return spec, manifest

    def _save(self, name: str, spec: ModuleSpec, manifest: ModuleManifest) -> None:
        """Записать описание модуля и его эндпоинты в каталог."""
        self._store.upsert_module(
            name=name,
            package=f"{self._package_root}.{name}",
            prefix=spec.prefix,
            version=manifest.version,
            title=manifest.title,
            description=manifest.description,
            instructions=manifest.instructions or spec.instructions,
            client_description=manifest.client_description,
            manifest_hash=manifest_digest(manifest),
            present=True,
        )
        self._store.replace_endpoints(
            name,
            tuple(_to_record(endpoint) for endpoint in manifest.endpoints),
        )
