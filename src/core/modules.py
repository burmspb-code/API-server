"""Контракт подключаемого модуля, его описание и проверка описания."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, Protocol, runtime_checkable

from fastapi import FastAPI
from fastapi.routing import APIRouter

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
PREFIX_PATTERN = re.compile(r"^/api/mib/[a-z][a-z0-9_-]*$")
ALLOWED_METHODS = frozenset({"GET", "POST"})


@dataclass(frozen=True)
class EndpointSpec:
    """Описание эндпоинта, которое модуль объявляет в своём manifest."""

    key: str
    path: str
    method: str = "GET"
    title: str = ""
    description: str = ""
    is_panel: bool = True
    panel_group: str = ""
    sort_order: int = 0


@dataclass(frozen=True)
class ModuleManifest:
    """Описательное представление модуля: кто он и что наружу открывает."""

    name: str
    prefix: str
    version: str
    title: str
    description: str = ""
    instructions: str = ""
    client_description: str = ""
    endpoints: tuple[EndpointSpec, ...] = ()


@dataclass(frozen=True)
class ModuleSpec:
    """Описание модуля, которым пользуется точка сборки приложения."""

    name: str
    prefix: str
    router: APIRouter
    settings_type: type[Any]
    instructions: str
    register: Callable[[FastAPI, str], None] | None = None
    manifest: ModuleManifest | None = None


@runtime_checkable
class Module(Protocol):
    """Контракт: каждый модуль экспортирует спецификацию MODULE."""

    MODULE: ModuleSpec


def validate_manifest(manifest: ModuleManifest, *, expected_name: str) -> None:
    """Проверить описание модуля и его эндпоинты перед записью в каталог."""
    if manifest.name != expected_name:
        raise ValueError(f"имя модуля {manifest.name!r} не совпадает с каталогом {expected_name!r}")
    if not NAME_PATTERN.fullmatch(manifest.name):
        raise ValueError(f"недопустимое имя модуля: {manifest.name!r}")
    if not PREFIX_PATTERN.fullmatch(manifest.prefix):
        raise ValueError(f"недопустимый префикс: {manifest.prefix!r}")
    if not manifest.title:
        raise ValueError("отсутствует заголовок модуля")
    if not manifest.client_description:
        raise ValueError("отсутствует описание для клиента")
    keys: set[str] = set()
    for endpoint in manifest.endpoints:
        if endpoint.key in keys:
            raise ValueError(f"повторяющийся ключ эндпоинта: {endpoint.key!r}")
        keys.add(endpoint.key)
        if not NAME_PATTERN.fullmatch(endpoint.key):
            raise ValueError(f"недопустимый ключ эндпоинта: {endpoint.key!r}")
        if endpoint.method not in ALLOWED_METHODS:
            raise ValueError(f"недопустимый метод: {endpoint.method!r}")
        if not endpoint.path.startswith(manifest.prefix):
            raise ValueError(f"путь {endpoint.path!r} вне префикса модуля")
        suffix = endpoint.path[len(manifest.prefix) :]
        if suffix and not suffix.startswith("/"):
            raise ValueError(f"некорректный путь эндпоинта: {endpoint.path!r}")


def manifest_digest(manifest: ModuleManifest) -> str:
    """Вернуть стабильный SHA-256 хэш описания модуля."""
    payload = json.dumps(asdict(manifest), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
