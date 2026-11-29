"""Базовые типы для одной проверки сервера."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class CheckResult:
    """Результат выполнения одной проверки."""

    name: str
    ok: bool
    detail: str
    duration_ms: float

    @property
    def status(self) -> str:
        """Вернуть строковый статус проверки."""
        return "ok" if self.ok else "degraded"

    def as_dict(self) -> dict[str, object]:
        """Вернуть результат в формате ответа API."""
        return {
            "name": self.name,
            "ok": self.ok,
            "status": self.status,
            "detail": self.detail,
            "duration_ms": self.duration_ms,
        }


@runtime_checkable
class Check(Protocol):
    """Контракт одной проверки: имя, тип и метод выполнения."""

    name: str
    kind: str

    def run(self) -> CheckResult:
        """Выполнить проверку и вернуть её результат."""
        ...


def measure(started: float) -> float:
    """Вернуть прошедшее время в миллисекундах."""
    return round((time.monotonic() - started) * 1000, 2)
