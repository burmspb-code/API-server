"""Загрузка настраиваемых проверок из JSON-файла."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.modules.health.domain.checks.base import Check
from src.modules.health.domain.checks.disk import DiskCheck
from src.modules.health.domain.checks.docker import DockerCheck
from src.modules.health.domain.checks.http import HttpCheck
from src.modules.health.domain.checks.systemd import SystemdCheck

_FACTORIES: dict[str, Callable[[dict[str, Any]], Check]] = {
    "http": lambda spec: HttpCheck(
        name=str(spec["name"]),
        url=str(spec["url"]),
        expect_status=int(spec.get("expect_status", 200)),
        timeout=float(spec.get("timeout", 5.0)),
    ),
    "systemd": lambda spec: SystemdCheck(
        name=str(spec["name"]),
        unit=str(spec["unit"]),
        timeout=float(spec.get("timeout", 5.0)),
    ),
    "docker": lambda spec: DockerCheck(
        name=str(spec["name"]),
        container=str(spec["container"]),
        timeout=float(spec.get("timeout", 5.0)),
    ),
    "disk": lambda spec: DiskCheck(
        name=str(spec["name"]),
        path=str(spec["path"]),
        min_free_bytes=int(spec["min_free_bytes"]),
        cache_ttl=float(spec.get("cache_ttl", 300.0)),
    ),
}


def load_checks(path: Path) -> dict[str, Check]:
    """Загрузить проверки из файла; отсутствующий файл означает пустой список."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    checks: dict[str, Check] = {}
    for spec in data.get("checks", []):
        kind = str(spec["type"])
        if kind not in _FACTORIES:
            raise ValueError(f"Unknown health check type: {kind}")
        check = _FACTORIES[kind](spec)
        if check.name in checks:
            raise ValueError(f"Duplicate health check name: {check.name}")
        checks[check.name] = check
    return checks
