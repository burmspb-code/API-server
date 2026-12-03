"""Проверка запущенного Docker-контейнера."""

from __future__ import annotations

import subprocess
import time

from src.modules.health.domain.checks.base import CheckResult, measure


class DockerCheck:
    """Проверка наличия контейнера в списке запущенных."""

    kind = "docker"

    def __init__(self, name: str, container: str, timeout: float = 5.0) -> None:
        """Сохранить имя проверки и имя контейнера."""
        self.name = name
        self.container = container
        self.timeout = timeout

    def run(self) -> CheckResult:
        """Получить список запущенных контейнеров и найти нужный."""
        started = time.monotonic()
        try:
            result = subprocess.run(
                ["docker", "ps", "--format", "{{.Names}}"],
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
            names = result.stdout.splitlines()
            ok = self.container in names
            detail = "running" if ok else "not running"
        except (OSError, subprocess.SubprocessError) as exc:
            detail = str(exc)
            ok = False
        return CheckResult(self.name, ok, detail, measure(started))
