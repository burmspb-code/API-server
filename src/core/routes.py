"""Центральные API каталога модулей и дерева маршрутов."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from src.core.auth import require_user
from src.core.db import ModuleStore

router = APIRouter(prefix="/api/mib/core")


def _store(request: Request) -> ModuleStore:
    """Вернуть хранилище каталога из состояния приложения."""
    return request.app.state.module_store


def _set_enabled(request: Request, name: str, enabled: bool) -> dict[str, object]:
    """Изменить флаг модуля или сообщить, что он не найден."""
    if not _store(request).set_enabled(name, enabled):
        raise HTTPException(404, "Module not found")
    return {"name": name, "enabled": enabled, "applies_after_restart": True}


@router.get("/modules")
def list_modules(
    request: Request,
    user: str = Depends(require_user),
) -> list[dict[str, object]]:
    """Вернуть каталог всех известных приложению модулей."""
    return [
        {
            "name": item.name,
            "prefix": item.prefix,
            "version": item.version,
            "title": item.title,
            "description": item.description,
            "instructions": item.instructions,
            "enabled": item.enabled,
            "present": item.present,
        }
        for item in _store(request).list_modules()
    ]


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
                "instructions": module.instructions,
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
