"""Маршруты модуля здоровья сервиса и сервера."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from src import __version__
from src.core.auth import require_user
from src.modules.health.domain.checks import Check, load_checks
from src.modules.health.domain.checks.base import CheckResult

router = APIRouter(prefix="/api/mib")


@router.get("/health")
def health() -> dict[str, str]:
    """Сообщить о состоянии самого сервиса без аутентификации."""
    return {
        "status": "ok",
        "version": __version__,
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


@router.get("/health/checks")
def list_checks(
    request: Request,
    user: str = Depends(require_user),
) -> list[dict[str, str]]:
    """Вернуть список настроенных проверок без их выполнения."""
    checks: dict[str, Check] = request.app.state.health_checks
    return [{"name": check.name, "type": check.kind} for check in checks.values()]


async def _run_check(check: Check) -> JSONResponse:
    """Выполнить одну проверку и вернуть её результат в нужном формате."""
    result: CheckResult = await asyncio.to_thread(check.run)
    content = result.as_dict()
    if result.ok:
        return JSONResponse(content=content)
    return JSONResponse(status_code=503, content=content)


def _make_check_handler(check: Check) -> Callable[..., Awaitable[JSONResponse]]:
    """Создать защищённый обработчик для одной проверки."""

    async def handler(user: str = Depends(require_user)) -> JSONResponse:
        """Выполнить только одну проверку."""
        return await _run_check(check)

    return handler


def register_check_routes(app: FastAPI) -> None:
    """Зарегистрировать отдельный маршрут для каждой настроенной проверки."""
    checks: dict[str, Check] = getattr(app.state, "health_checks", {})
    if not checks:
        settings = app.state.settings.health
        checks = load_checks(settings.checks_file)
        app.state.health_checks = checks
    for name, check in checks.items():
        app.add_api_route(
            f"/api/mib/health/checks/{name}",
            _make_check_handler(check),
            methods=["GET"],
            name=f"health_check_{name}",
        )
