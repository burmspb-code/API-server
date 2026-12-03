"""Тесты настраиваемых проверок модуля здоровья."""

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.modules.health.domain.checks import load_checks
from src.settings import AppSettings
from tests.conftest import TEST_PASSWORD


def access_headers(client: TestClient) -> dict[str, str]:
    """Выполнить вход и вернуть заголовок Authorization."""
    response = client.post(
        "/api/mib/auth/login",
        json={"username": "tester", "password": TEST_PASSWORD},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def configured_client(settings: AppSettings, tmp_path) -> TestClient:
    """Собрать клиент с файлом проверок во временном каталоге."""
    config = tmp_path / "checks.json"
    config.write_text(
        json.dumps(
            {
                "checks": [
                    {
                        "name": "disk-ok",
                        "type": "disk",
                        "path": str(tmp_path),
                        "min_free_bytes": 0,
                        "cache_ttl": 300.0,
                    },
                    {
                        "name": "http-fail",
                        "type": "http",
                        "url": "http://127.0.0.1:9/ping",
                        "expect_status": 200,
                        "timeout": 0.5,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    local_settings = replace(
        settings,
        modules={
            **settings.modules,
            "health": replace(settings.modules["health"], checks_file=config),
        },
    )
    return TestClient(create_app(local_settings))


def test_checks_are_listed_without_running(configured_client: TestClient) -> None:
    """Список проверок доступен без их выполнения."""
    response = configured_client.get(
        "/api/mib/health/checks",
        headers=access_headers(configured_client),
    )

    assert response.status_code == 200
    assert {item["name"] for item in response.json()} == {"disk-ok", "http-fail"}


def test_successful_check_returns_ok(configured_client: TestClient) -> None:
    """Успешная проверка отдаёт 200 и статус ok."""
    response = configured_client.get(
        "/api/mib/health/checks/disk-ok",
        headers=access_headers(configured_client),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["status"] == "ok"
    assert body["name"] == "disk-ok"


def test_failed_check_returns_503(configured_client: TestClient) -> None:
    """Провалившаяся проверка отдаёт 503 и статус degraded."""
    response = configured_client.get(
        "/api/mib/health/checks/http-fail",
        headers=access_headers(configured_client),
    )

    assert response.status_code == 503
    body = response.json()
    assert body["ok"] is False
    assert body["status"] == "degraded"


def test_checks_require_token(configured_client: TestClient) -> None:
    """Проверки недоступны без токена."""
    assert configured_client.get("/api/mib/health/checks").status_code == 401


def test_unknown_check_type_is_rejected(tmp_path) -> None:
    """Неизвестный тип проверки отклоняется при загрузке."""
    config = tmp_path / "bad.json"
    config.write_text(
        json.dumps({"checks": [{"name": "bad", "type": "unknown"}]}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        load_checks(config)


def test_missing_config_means_no_checks(tmp_path) -> None:
    """Отсутствующий файл проверок означает пустой список."""
    assert load_checks(tmp_path / "absent.json") == {}
