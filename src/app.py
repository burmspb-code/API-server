"""Точка сборки приложения из ядра и подключённых модулей."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src import __version__
from src.core.auth import router as auth_router
from src.core.http import lifespan
from src.core.logging import configure_logging
from src.core.rate_limit import RateLimiter
from src.modules import MODULES
from src.settings import AppSettings


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """Собрать приложение, подключив все модули из реестра."""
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
    app.state.queue_cache = {}
    app.state.health_checks = {}
    if current.core.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(current.core.cors_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
        )
    app.include_router(auth_router)
    for module in MODULES:
        app.include_router(module.router)
        if module.register is not None:
            module.register(app)
    return app
