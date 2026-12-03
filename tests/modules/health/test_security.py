"""Тесты отчёта о безопасности сервера."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.modules.health.domain import security
from tests.conftest import TEST_PASSWORD


@pytest.fixture
def settings_policy() -> security.SecurityPolicy:
    """Вернуть политику с ожидаемым публичным портом и порогами."""
    return security.SecurityPolicy((2283,), 20, 5, 24)

SS_OUTPUT = (
    "State Recv-Q Send-Q Local Address:Port Peer Address:Port\n"
    "LISTEN 0 4096 0.0.0.0:2283 0.0.0.0:*\n"
    "LISTEN 0 4096 127.0.0.1:2284 0.0.0.0:*\n"
)
UFW_OUTPUT = (
    "Status: active\nDefault: deny (incoming), allow (outgoing)\n"
    "2283/tcp ALLOW IN Anywhere\n"
)
SSHD_OUTPUT = (
    "port 22\npasswordauthentication no\nkbdinteractiveauthentication no\n"
    "permitrootlogin without-password\nx11forwarding yes\nallowtcpforwarding yes\n"
)
JOURNAL_OUTPUT = "journal without suspicious events\n"


def _install_fake_commands(
    monkeypatch: pytest.MonkeyPatch,
    *,
    ss: str = SS_OUTPUT,
    ufw: str = UFW_OUTPUT,
    sshd: str = SSHD_OUTPUT,
    journal: str = JOURNAL_OUTPUT,
) -> list[str]:
    """Подменить системные команды детерминированными ответами."""
    outputs = {"ss": ss, "ufw": ufw, "sshd": sshd, "journalctl": journal}
    calls: list[str] = []

    def fake_run(argv: list[str], **_kwargs: object) -> SimpleNamespace:
        """Вернуть подготовленный вывод для известной команды."""
        calls.append(argv[0])
        return SimpleNamespace(returncode=0, stdout=outputs[argv[0]], stderr="")

    monkeypatch.setattr(security.subprocess, "run", fake_run)
    monkeypatch.setattr(security.shutil, "which", lambda _name: "fail2ban-client")
    return calls


def test_clean_report(settings_policy: security.SecurityPolicy, monkeypatch) -> None:
    """Безопасная конфигурация даёт ok без критичных находок."""
    _install_fake_commands(monkeypatch)

    report = security.build_report(settings_policy)

    assert report["ok"] is True
    assert report["status"] == "ok"
    assert report["ports"]["public_count"] == 1
    assert report["ports"]["unexpected"] == []
    assert report["firewall"]["active"] is True
    assert report["ssh"]["password_auth"] is False
    assert {item["severity"] for item in report["findings"]} <= {"info"}


def test_critical_findings(settings_policy: security.SecurityPolicy, monkeypatch) -> None:
    """Опасные параметры дают статус degraded и список критичных находок."""
    journal_lines = "\n".join(
        ["Failed password for root from 1.2.3.4 port 22 ssh2" for _ in range(25)]
        + ["Did not receive identification string from 5.6.7.8"] * 6
        + ["possible SYN flooding on port 2283"]
    )
    _install_fake_commands(
        monkeypatch,
        ss=SS_OUTPUT + "LISTEN 0 4096 0.0.0.0:9999 0.0.0.0:*\n",
        ufw="Status: inactive\nDefault: allow (incoming), allow (outgoing)\n",
        sshd=SSHD_OUTPUT.replace("passwordauthentication no", "passwordauthentication yes"),
        journal=journal_lines,
    )

    report = security.build_report(settings_policy)

    assert report["ok"] is False
    assert report["status"] == "degraded"
    assert report["ports"]["unexpected"] == [9999]
    codes = {item["code"] for item in report["findings"]}
    assert {
        "UNEXPECTED_PUBLIC_PORT",
        "FIREWALL_INACTIVE",
        "FIREWALL_DEFAULT_ALLOW",
        "SSH_PASSWORD_AUTH",
        "AUTH_BRUTE_FORCE",
        "SYN_FLOOD",
    } <= codes
    assert report["activity"]["top_sources"][0]["ip"] == "1.2.3.4"


def test_report_is_cached(settings_policy: security.SecurityPolicy, monkeypatch, tmp_path) -> None:
    """Повторный запрос в пределах TTL не перезапускает сбор данных."""
    calls = _install_fake_commands(monkeypatch)
    cache: dict[str, tuple[float, dict[str, object]]] = {}

    security.cached_report(tmp_path / "policy.json", cache)
    security.cached_report(tmp_path / "policy.json", cache)

    assert calls.count("ss") == 1


def test_security_endpoint_requires_token(client: TestClient) -> None:
    """Отчёт доступен только под токеном."""
    assert client.get("/api/mib/health/security").status_code == 401


def test_security_endpoint_returns_structure(client: TestClient) -> None:
    """Эндпоинт отдаёт структуру даже при недоступных системных командах."""
    login = client.post(
        "/api/mib/auth/login",
        json={"username": "tester", "password": TEST_PASSWORD},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.get("/api/mib/health/security", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert {"ports", "firewall", "ssh", "activity", "findings"} <= set(body)
    assert body["status"] in {"ok", "degraded"}


def test_policy_defaults(tmp_path: Path) -> None:
    """Отсутствующий файл политики даёт разумные значения по умолчанию."""
    policy = security.load_policy(tmp_path / "absent.json")

    assert policy.expected_public_ports == (2283,)
    assert policy.failed_auth_threshold == 20
    assert policy.window_hours == 24
