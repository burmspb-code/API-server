"""Контракт подключаемого модуля и его спецификация."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from fastapi import FastAPI
from fastapi.routing import APIRouter


@dataclass(frozen=True)
class ModuleSpec:
    """Описание модуля, которым пользуется точка сборки приложения."""

    name: str
    prefix: str
    router: APIRouter
    settings_type: type[Any]
    instructions: str
    register: Callable[[FastAPI], None] | None = None


@runtime_checkable
class Module(Protocol):
    """Контракт: каждый модуль экспортирует спецификацию MODULE."""

    MODULE: ModuleSpec
