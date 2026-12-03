"""Маршруты модуля здоровья сервиса и сервера."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse

from src.core.auth import require_user
from src.modules.health.config import HealthSettings
from src.modules.health.domain.checks import Check, load_checks
from src.modules.health.domain.checks.base import CheckResult
from src.modules.health.domain.security import cached_report

router = APIRouter()


def health_settings(request: Request) -> HealthSettings:
    """Вернуть настройки модуля здоровья из состояния приложения."""
    return request.app.state.settings.health


@router.get("/security")
def security_report(
    request: Request,
    user: str = Depends(require_user),
    settings: HealthSettings = Depends(health_settings),
) -> Response:
    """Вернуть отчёт о безопасности сервера в формате для клиента."""
    cache: dict[str, tuple[float, dict[str, object]]] = request.app.state.security_cache
    report = cached_report(settings.security_policy_file, cache)
    if report["ok"]:
        return JSONResponse(content=report)
    return JSONResponse(status_code=503, content=report)


@router.get("/checks")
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


def register_check_routes(app: FastAPI, prefix: str) -> None:
    """Зарегистрировать маршруты проверок и подготовить кэш отчёта."""
    app.state.security_cache = {}
    checks: dict[str, Check] = getattr(app.state, "health_checks", {})
    if not checks:
        settings = app.state.settings.health
        checks = load_checks(settings.checks_file)
    app.state.health_checks = checks
    for name, check in checks.items():
        app.add_api_route(
            f"{prefix}/checks/{name}",
            _make_check_handler(check),
            methods=["GET"],
            name=f"health_check_{name}",
        )
