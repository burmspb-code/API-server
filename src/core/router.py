"""Центральный маршрутизатор: сборка дерева маршрутов из подключённых модулей."""

from __future__ import annotations

from fastapi import FastAPI

from src.core.init import LoadedModule


def build_route_tree(app: FastAPI, modules: tuple[LoadedModule, ...]) -> tuple[str, ...]:
    """Подключить маршруты модулей и вернуть имена зарегистрированных модулей."""
    connected: list[str] = []
    for module in modules:
        app.include_router(module.spec.router, prefix=module.spec.prefix)
        if module.spec.register is not None:
            module.spec.register(app, module.spec.prefix)
        connected.append(module.name)
    return tuple(connected)
