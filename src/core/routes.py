"""Центральные API состояния сервиса, каталога модулей и маршрутов."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request

from src import __version__
from src.core.auth import require_user
from src.core.db import ModuleStore

router = APIRouter(prefix="/api/mib/core")
public_router = APIRouter()
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _instructions_text(path: str) -> str:
    """Прочитать текст README модуля по пути из манифеста, не отдавая путь наружу."""
    if not path or not path.endswith(".md"):
        return path
    candidate = (PROJECT_ROOT / path).resolve()
    modules_root = (PROJECT_ROOT / "src" / "modules").resolve()
    if modules_root not in candidate.parents or not candidate.is_file():
        return path
    try:
        return candidate.read_text(encoding="utf-8").strip()
    except OSError:
        return path


def _store(request: Request) -> ModuleStore:
    """Вернуть хранилище каталога из состояния приложения."""
    return request.app.state.module_store


def _service_state() -> dict[str, str]:
    """Сформировать базовый ответ о состоянии сервиса."""
    return {
        "status": "ok",
        "version": __version__,
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _module_counts(store: ModuleStore) -> dict[str, int]:
    """Посчитать всего, доступных и включённых модулей в каталоге."""
    modules = store.list_modules()
    return {
        "total": len(modules),
        "present": sum(1 for item in modules if item.present),
        "enabled": sum(1 for item in modules if item.enabled and item.present),
    }


@public_router.get("/api/mib/health")
def public_health() -> dict[str, str]:
    """Сообщить о состоянии сервиса без аутентификации."""
    return _service_state()


@router.get("/status")
def service_status(
    request: Request,
    user: str = Depends(require_user),
) -> dict[str, object]:
    """Вернуть состояние сервиса и сводку по модулям после авторизации."""
    state: dict[str, object] = dict(_service_state())
    state["modules"] = _module_counts(_store(request))
    return state


def _set_enabled(request: Request, name: str, enabled: bool) -> dict[str, object]:
    """Изменить флаг модуля или сообщить, что он не найден."""
    if not _store(request).set_enabled(name, enabled):
        raise HTTPException(404, "Module not found")
    return {"name": name, "enabled": enabled, "applies_after_restart": True}


@router.get("/modules")
def list_modules(
    request: Request,
    user: str = Depends(require_user),
) -> dict[str, object]:
    """Вернуть счётчики и описания всех известных приложению модулей."""
    store = _store(request)
    records = store.list_modules()
    modules: list[dict[str, object]] = []
    for item in records:
        endpoints = store.list_endpoints(item.name)
        modules.append(
            {
                "name": item.name,
                "prefix": item.prefix,
                "version": item.version,
                "title": item.title,
                "description": item.description,
                "instructions": _instructions_text(item.instructions),
                "client_description": item.client_description,
                "enabled": item.enabled,
                "present": item.present,
                "endpoints": len(endpoints),
                "panels": sum(1 for endpoint in endpoints if endpoint.is_panel),
            }
        )
    return {**_module_counts(store), "modules": modules}


@router.get("/capabilities")
def capabilities(
    request: Request,
    user: str = Depends(require_user),
) -> list[dict[str, object]]:
    """Вернуть включённые модули и их панели для клиентского приложения."""
    store = _store(request)
    result: list[dict[str, object]] = []
    for module in store.list_modules(enabled_only=True, present_only=True):
        panels = [
            {
                "key": endpoint.key,
                "path": endpoint.path,
                "method": endpoint.method,
                "title": endpoint.title,
                "description": endpoint.description,
                "group": endpoint.panel_group,
                "order": endpoint.sort_order,
            }
            for endpoint in store.list_endpoints(module.name)
            if endpoint.is_panel
        ]
        result.append(
            {
                "name": module.name,
                "prefix": module.prefix,
                "version": module.version,
                "title": module.title,
                "description": module.description,
                "instructions": _instructions_text(module.instructions),
                "client_description": module.client_description,
                "panels": panels,
            }
        )
    return result


@router.get("/routes")
def route_tree(
    request: Request,
    user: str = Depends(require_user),
) -> dict[str, object]:
    """Вернуть дерево маршрутов подключённых модулей."""
    store = _store(request)
    connected = set(request.app.state.connected_modules)
    modules = [
        {
            "name": module.name,
            "prefix": module.prefix,
            "endpoints": [
                {
                    "key": endpoint.key,
                    "path": endpoint.path,
                    "method": endpoint.method,
                }
                for endpoint in store.list_endpoints(module.name)
            ],
        }
        for module in store.list_modules(enabled_only=True, present_only=True)
        if module.name in connected
    ]
    return {"modules": modules}


@router.post("/modules/{name}/enable")
def enable_module(
    name: str,
    request: Request,
    user: str = Depends(require_user),
) -> dict[str, object]:
    """Включить модуль; маршруты появятся после перезапуска."""
    return _set_enabled(request, name, True)


@router.post("/modules/{name}/disable")
def disable_module(
    name: str,
    request: Request,
    user: str = Depends(require_user),
) -> dict[str, object]:
    """Отключить модуль; маршруты исчезнут после перезапуска."""
    return _set_enabled(request, name, False)
