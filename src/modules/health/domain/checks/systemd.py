"""Проверка активности systemd-юнита."""

from __future__ import annotations

import subprocess
import time

from src.modules.health.domain.checks.base import CheckResult, measure


class SystemdCheck:
    """Проверка состояния юнита через systemctl is-active."""

    kind = "systemd"

    def __init__(self, name: str, unit: str, timeout: float = 5.0) -> None:
        """Сохранить имя проверки и имя юнита."""
        self.name = name
        self.unit = unit
        self.timeout = timeout

    def run(self) -> CheckResult:
        """Запросить состояние юнита и сравнить его с active."""
        started = time.monotonic()
        try:
            result = subprocess.run(
                ["systemctl", "is-active", self.unit],
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
            state = result.stdout.strip() or result.stderr.strip()
            ok = result.returncode == 0 and state == "active"
        except (OSError, subprocess.SubprocessError) as exc:
            state = str(exc)
            ok = False
        return CheckResult(self.name, ok, state, measure(started))
