"""Сбор и анализ сведений о безопасности сервера."""

from __future__ import annotations

import ipaddress
import json
import re
import shutil
import subprocess
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

IP_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
FAILED_PATTERN = re.compile(r"Failed password|authentication failure", re.IGNORECASE)
INVALID_USER_PATTERN = re.compile(r"Invalid user", re.IGNORECASE)
SCANNER_PATTERN = re.compile(
    r"Did not receive identification string|Bad protocol version",
    re.IGNORECASE,
)
SYN_FLOOD_PATTERN = re.compile(r"possible SYN flooding", re.IGNORECASE)
UFW_BLOCK_PATTERN = re.compile(r"UFW BLOCK", re.IGNORECASE)
SSH_KEYS = (
    "password_auth",
    "kbd_interactive",
    "permit_root_login",
    "x11_forwarding",
    "allow_tcp_forwarding",
    "port",
)


@dataclass(frozen=True)
class SecurityPolicy:
    """Пороги и ожидаемые параметры оценки безопасности сервера."""

    expected_public_ports: tuple[int, ...]
    failed_auth_threshold: int
    scanner_threshold: int
    window_hours: int


def load_policy(path: Path) -> SecurityPolicy:
    """Загрузить политику из файла или использовать значения по умолчанию."""
    defaults = SecurityPolicy((2283,), 20, 5, 24)
    if not path.is_file():
        return defaults
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    return SecurityPolicy(
        expected_public_ports=tuple(
            int(port)
            for port in data.get("expected_public_ports", defaults.expected_public_ports)
        ),
        failed_auth_threshold=int(
            data.get("failed_auth_threshold", defaults.failed_auth_threshold),
        ),
        scanner_threshold=int(
            data.get("scanner_threshold", defaults.scanner_threshold),
        ),
        window_hours=int(data.get("window_hours", defaults.window_hours)),
    )


def _run(argv: list[str], timeout: float) -> str | None:
    """Выполнить read-only команду и вернуть stdout или None при отказе."""
    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def _exposure(address: str) -> str:
    """Классифицировать адрес прослушивания по области видимости."""
    if address in {"0.0.0.0", "::", "*"}:
        return "public"
    if address.startswith("127.") or address == "::1":
        return "local"
    return "private"


def collect_ports(timeout: float) -> list[dict[str, object]]:
    """Получить список слушающих TCP-портов через ss."""
    output = _run(["ss", "-lnt"], timeout)
    if output is None:
        return []
    ports: list[dict[str, object]] = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 4 or parts[0] != "LISTEN":
            continue
        try:
            address, port_text = parts[3].rsplit(":", 1)
            port = int(port_text)
        except ValueError:
            continue
        ports.append({"port": port, "address": address, "exposure": _exposure(address)})
    return ports


def collect_firewall(timeout: float) -> dict[str, object]:
    """Получить состояние ufw; при недоступности вернуть unknown."""
    output = _run(["ufw", "status", "verbose"], timeout)
    if output is None:
        return {
            "active": None,
            "default_incoming": None,
            "allowed": [],
            "source": "unknown",
        }
    lines = output.splitlines()
    active = any(line.strip() == "Status: active" for line in lines)
    default_incoming: str | None = None
    allowed: list[dict[str, str]] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("Default:"):
            if "deny (incoming)" in stripped:
                default_incoming = "deny"
            elif "allow (incoming)" in stripped:
                default_incoming = "allow"
        parts = stripped.split()
        if len(parts) >= 4 and parts[1] == "ALLOW" and parts[2] == "IN":
            allowed.append({"port": parts[0], "from": parts[3]})
    return {
        "active": active,
        "default_incoming": default_incoming,
        "allowed": allowed,
        "source": "ufw",
    }


def _unknown_ssh() -> dict[str, object]:
    """Вернуть структуру SSH с неизвестными значениями."""
    return {key: None for key in SSH_KEYS}


def collect_ssh(timeout: float) -> dict[str, object]:
    """Получить эффективные параметры sshd через sshd -T."""
    output = _run(["sshd", "-T"], timeout)
    if output is None:
        return _unknown_ssh()
    values: dict[str, str] = {}
    for line in output.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            values[parts[0]] = parts[1]
    try:
        port = int(values.get("port", "0"))
    except ValueError:
        port = None
    return {
        "password_auth": values.get("passwordauthentication") == "yes",
        "kbd_interactive": values.get("kbdinteractiveauthentication") == "yes",
        "permit_root_login": values.get("permitrootlogin"),
        "x11_forwarding": values.get("x11forwarding") == "yes",
        "allow_tcp_forwarding": values.get("allowtcpforwarding") == "yes",
        "port": port,
    }


def collect_activity(policy: SecurityPolicy, timeout: float) -> dict[str, object]:
    """Посчитать подозрительные события в journald за окно политики."""
    output = _run(
        [
            "journalctl",
            "--since",
            f"-{policy.window_hours}h",
            "--no-pager",
            "-o",
            "cat",
            "-u",
            "ssh",
            "-u",
            "kernel",
        ],
        timeout,
    )
    lines = output.splitlines() if output is not None else []
    failed = sum(1 for line in lines if FAILED_PATTERN.search(line))
    invalid = sum(1 for line in lines if INVALID_USER_PATTERN.search(line))
    scanner = sum(1 for line in lines if SCANNER_PATTERN.search(line))
    syn_flood = sum(1 for line in lines if SYN_FLOOD_PATTERN.search(line))
    blocked = sum(1 for line in lines if UFW_BLOCK_PATTERN.search(line))
    sources: Counter[str] = Counter()
    for line in lines:
        if not (FAILED_PATTERN.search(line) or INVALID_USER_PATTERN.search(line)):
            continue
        for candidate in IP_PATTERN.findall(line):
            try:
                ipaddress.ip_address(candidate)
            except ValueError:
                continue
            sources[candidate] += 1
    return {
        "window_hours": policy.window_hours,
        "failed_auth": failed,
        "invalid_users": invalid,
        "scanner_signatures": scanner,
        "syn_flood": syn_flood,
        "blocked_packets": blocked,
        "top_sources": [
            {"ip": address, "count": count} for address, count in sources.most_common(5)
        ],
        "available": output is not None,
    }


def build_report(policy: SecurityPolicy, timeout: float = 5.0) -> dict[str, object]:
    """Собрать отчёт, оценить находки и вернуть структуру для API."""
    ports = collect_ports(timeout)
    firewall = collect_firewall(timeout)
    ssh = collect_ssh(timeout)
    activity = collect_activity(policy, timeout)
    findings: list[dict[str, str]] = []

    def add_finding(code: str, severity: str, message: str) -> None:
        """Добавить одну находку в итоговый список."""
        findings.append({"code": code, "severity": severity, "message": message})

    expected = set(policy.expected_public_ports)
    unexpected = [
        item
        for item in ports
        if item["exposure"] == "public" and item["port"] not in expected
    ]
    if unexpected:
        add_finding(
            "UNEXPECTED_PUBLIC_PORT",
            "critical",
            "Наружу открыты незапланированные порты",
        )
    if firewall["active"] is False:
        add_finding("FIREWALL_INACTIVE", "critical", "Файервол выключен")
    elif firewall["active"] is None:
        add_finding("FIREWALL_UNKNOWN", "warning", "Не удалось проверить файервол")
    if firewall["default_incoming"] == "allow":
        add_finding(
            "FIREWALL_DEFAULT_ALLOW",
            "critical",
            "Входящие соединения разрешены по умолчанию",
        )
    if ssh["password_auth"] is True or ssh["kbd_interactive"] is True:
        add_finding("SSH_PASSWORD_AUTH", "critical", "Разрешён вход по паролю")
    elif ssh["password_auth"] is None:
        add_finding("SSH_UNKNOWN", "warning", "Не удалось проверить настройки SSH")
    if ssh["permit_root_login"] == "yes":
        add_finding("SSH_ROOT_LOGIN", "warning", "Разрешён вход root")
    if ssh["x11_forwarding"] is True:
        add_finding("X11_FORWARDING", "info", "Включён X11Forwarding")
    if shutil.which("fail2ban-client") is None:
        add_finding("FAIL2BAN_ABSENT", "info", "fail2ban не установлен")
    if activity["available"] is False:
        add_finding("JOURNAL_UNAVAILABLE", "warning", "Журнал событий недоступен")
    else:
        if int(activity["failed_auth"]) >= policy.failed_auth_threshold:
            add_finding("AUTH_BRUTE_FORCE", "critical", "Много неудачных входов")
        if int(activity["scanner_signatures"]) >= policy.scanner_threshold:
            add_finding("PORT_SCANNING", "warning", "Признаки сканирования портов")
        if int(activity["invalid_users"]) > 0:
            add_finding("INVALID_USERS", "warning", "Попытки входа под неизвестными пользователями")
        if int(activity["syn_flood"]) > 0:
            add_finding("SYN_FLOOD", "critical", "Признаки SYN-флуда")
        if int(activity["blocked_packets"]) > 0:
            add_finding("UFW_BLOCKS", "info", "Зафиксированы заблокированные пакеты")

    severities = {item["severity"] for item in findings}
    ok = "critical" not in severities
    status = "ok" if not findings or severities <= {"info"} else "degraded"
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ok": ok,
        "status": status,
        "ports": {
            "listening": ports,
            "public_count": sum(1 for item in ports if item["exposure"] == "public"),
            "unexpected": [item["port"] for item in unexpected],
        },
        "firewall": firewall,
        "ssh": ssh,
        "activity": activity,
        "findings": findings,
    }


def cached_report(
    path: Path,
    cache: dict[str, tuple[float, dict[str, object]]],
    ttl: float = 300.0,
) -> dict[str, object]:
    """Вернуть кэшированный отчёт или собрать новый."""
    key = str(path)
    now = time.monotonic()
    cached = cache.get(key)
    if cached is not None and now - cached[0] < ttl:
        return cached[1]
    report = build_report(load_policy(path))
    cache[key] = (now, report)
    return report
