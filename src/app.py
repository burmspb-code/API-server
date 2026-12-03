"""Точка сборки приложения из ядра и подключённых модулей."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src import __version__
from src.core.auth import router as auth_router
from src.core.db import ModuleStore
from src.core.http import lifespan
from src.core.init import ModuleInitializer
from src.core.logging import configure_logging
from src.core.rate_limit import RateLimiter
from src.core.router import build_route_tree
from src.core.routes import public_router
from src.core.routes import router as core_router
from src.settings import AppSettings


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """Собрать приложение, подключив модули из каталога в БД."""
    configure_logging()
    current = settings if settings is not None else AppSettings.from_env()
    app = FastAPI(
        title="API Server",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = current
    app.state.login_limiter = RateLimiter()
    app.state.request_limiter = RateLimiter()
    if current.core.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(current.core.cors_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
        )
    app.include_router(auth_router)
    app.include_router(public_router)
    app.include_router(core_router)

    modules_package = import_module("src.modules")
    modules_root = Path(modules_package.__path__[0])
    store = ModuleStore(current.core.db_path)
    loaded = ModuleInitializer(store, modules_root).initialize()
    app.state.module_store = store
    app.state.loaded_modules = loaded
    app.state.connected_modules = build_route_tree(app, loaded)
    return app
