"""Тесты настраиваемого CORS."""

from dataclasses import replace

from fastapi.testclient import TestClient

from src.app import create_app
from src.settings import AppSettings

PREFLIGHT_HEADERS = {
    "Origin": "https://app.example",
    "Access-Control-Request-Method": "GET",
}


def enabled_client(settings: AppSettings) -> TestClient:
    """Собрать клиент с разрешённым origin."""
    local = replace(
        settings,
        core=replace(settings.core, cors_origins=("https://app.example",)),
    )
    return TestClient(create_app(local))


def test_preflight_allowed_for_configured_origin(settings: AppSettings) -> None:
    """Разрешённый origin получает CORS-заголовок."""
    response = enabled_client(settings).options(
        "/api/mib/camera/status",
        headers=PREFLIGHT_HEADERS,
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://app.example"


def test_preflight_not_handled_when_disabled(settings: AppSettings) -> None:
    """Без CORS_ORIGINS middleware не подключается."""
    response = TestClient(create_app(settings)).options(
        "/api/mib/camera/status",
        headers=PREFLIGHT_HEADERS,
    )

    assert "access-control-allow-origin" not in response.headers


def test_preflight_rejects_unknown_origin(settings: AppSettings) -> None:
    """Origin вне списка не получает разрешения."""
    response = enabled_client(settings).options(
        "/api/mib/camera/status",
        headers={
            "Origin": "https://other.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert "access-control-allow-origin" not in response.headers
