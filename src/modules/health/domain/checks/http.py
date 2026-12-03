"""Проверка доступности HTTP-эндпоинта."""

from __future__ import annotations

import time

import httpx

from src.modules.health.domain.checks.base import CheckResult, measure


class HttpCheck:
    """Проверка кода ответа указанного URL."""

    kind = "http"

    def __init__(
        self,
        name: str,
        url: str,
        expect_status: int = 200,
        timeout: float = 5.0,
    ) -> None:
        """Сохранить параметры HTTP-проверки."""
        self.name = name
        self.url = url
        self.expect_status = expect_status
        self.timeout = timeout

    def run(self) -> CheckResult:
        """Выполнить GET-запрос и сравнить код ответа с ожидаемым."""
        started = time.monotonic()
        try:
            response = httpx.get(self.url, timeout=self.timeout)
            ok = response.status_code == self.expect_status
            detail = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            ok = False
            detail = str(exc)
        return CheckResult(self.name, ok, detail, measure(started))
