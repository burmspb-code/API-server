"""Проверка свободного места на диске с кэшированием результата."""

from __future__ import annotations

import shutil
import time

from src.modules.health.domain.checks.base import CheckResult, measure


class DiskCheck:
    """Проверка порога свободного места для указанного пути."""

    kind = "disk"

    def __init__(
        self,
        name: str,
        path: str,
        min_free_bytes: int,
        cache_ttl: float = 300.0,
    ) -> None:
        """Сохранить путь, порог и время жизни кэша."""
        self.name = name
        self.path = path
        self.min_free_bytes = min_free_bytes
        self.cache_ttl = cache_ttl
        self._cached: tuple[float, CheckResult] | None = None

    def run(self) -> CheckResult:
        """Вернуть кэшированный результат или измерить место заново."""
        now = time.monotonic()
        if self._cached is not None and now - self._cached[0] < self.cache_ttl:
            return self._cached[1]
        started = now
        try:
            usage = shutil.disk_usage(self.path)
            ok = usage.free >= self.min_free_bytes
            detail = f"free={usage.free}, min={self.min_free_bytes}"
        except OSError as exc:
            ok = False
            detail = str(exc)
        result = CheckResult(self.name, ok, detail, measure(started))
        self._cached = (now, result)
        return result
