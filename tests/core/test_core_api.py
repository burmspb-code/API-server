"""Тесты центральных API каталога модулей и маршрутов."""

from fastapi.testclient import TestClient

from src.app import create_app
from src.core.routes import _instructions_text
from src.settings import AppSettings
from tests.conftest import TEST_PASSWORD


def _access_headers(client: TestClient) -> dict[str, str]:
    """Выполнить вход и вернуть заголовок с токеном доступа."""
    response = client.post(
        "/api/mib/auth/login",
        json={"username": "tester", "password": TEST_PASSWORD},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_catalog_requires_token(client: TestClient) -> None:
    """Каталог и дерево маршрутов доступны только с токеном."""
    for path in (
        "/api/mib/core/modules",
        "/api/mib/core/capabilities",
        "/api/mib/core/routes",
        "/api/mib/core/status",
    ):
        assert client.get(path).status_code == 401


def test_modules_and_capabilities(settings: AppSettings) -> None:
    """Каталог перечисляет модули, capabilities — только их панели."""
    client = TestClient(create_app(settings))
    headers = _access_headers(client)

    modules = client.get("/api/mib/core/modules", headers=headers)
    assert modules.status_code == 200
    catalog = modules.json()
    assert catalog["total"] == 2
    assert catalog["present"] == 2
    assert catalog["enabled"] == 2
    assert {item["name"] for item in catalog["modules"]} == {"camera", "health"}
    assert catalog["modules"][0]["description"]
    for item in catalog["modules"]:
        assert item["instructions"].startswith("#")
        assert len(item["instructions"]) > 100
        assert item["client_description"]

    status = client.get("/api/mib/core/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["status"] == "ok"
    assert status.json()["modules"] == {"total": 2, "present": 2, "enabled": 2}

    response = client.get("/api/mib/core/capabilities", headers=headers)
    assert response.status_code == 200
    capabilities = {item["name"]: item for item in response.json()}
    assert {panel["key"] for panel in capabilities["camera"]["panels"]} == {
        "status",
        "events",
        "live_token",
        "live_info",
        "control",
    }
    camera_client_info = capabilities["camera"]["client_description"]
    assert not camera_client_info.startswith("#")
    assert "|" not in camera_client_info
    assert capabilities["camera"]["instructions"].startswith("#")
    assert capabilities["health"]["client_description"]
    assert {panel["key"] for panel in capabilities["health"]["panels"]} == {
        "checks",
        "security",
    }


def test_instructions_text_rejects_paths_outside_modules() -> None:
    """Чтение разрешено только для markdown внутри каталога модулей."""
    assert _instructions_text("src/modules/camera/README.md").startswith("#")
    assert _instructions_text("../../.env") == "../../.env"
    assert _instructions_text("src/modules/camera/manifest.py") == "src/modules/camera/manifest.py"
    assert _instructions_text("src/modules/missing/README.md") == "src/modules/missing/README.md"


def test_enable_disable_applies_after_restart(settings: AppSettings) -> None:
    """API меняет флаг в БД, маршруты пересобираются только при новой сборке."""
    first = create_app(settings)
    client = TestClient(first)
    headers = _access_headers(client)

    response = client.post("/api/mib/core/modules/camera/disable", headers=headers)
    assert response.status_code == 200
    assert response.json()["applies_after_restart"] is True
    assert first.state.connected_modules == ("camera", "health")

    capabilities = client.get("/api/mib/core/capabilities", headers=headers)
    assert {item["name"] for item in capabilities.json()} == {"health"}

    second = create_app(settings)
    assert second.state.connected_modules == ("health",)

    second_client = TestClient(second)
    enabled = second_client.post(
        "/api/mib/core/modules/camera/enable",
        headers=_access_headers(second_client),
    )
    assert enabled.status_code == 200
    third = create_app(settings)
    assert third.state.connected_modules == ("camera", "health")


def test_unknown_module_is_rejected(settings: AppSettings) -> None:
    """Запрос к неизвестному модулю возвращает 404."""
    client = TestClient(create_app(settings))

    response = client.post(
        "/api/mib/core/modules/missing/enable",
        headers=_access_headers(client),
    )
    assert response.status_code == 404


def test_route_tree_contains_module_endpoints(settings: AppSettings) -> None:
    """Дерево маршрутов перечисляет подключённые модули и их эндпоинты."""
    client = TestClient(create_app(settings))
    headers = _access_headers(client)

    response = client.get("/api/mib/core/routes", headers=headers)
    assert response.status_code == 200
    modules = {item["name"]: item for item in response.json()["modules"]}
    assert {"camera", "health"} <= set(modules)
    assert "/api/mib/camera/status" in {
        endpoint["path"] for endpoint in modules["camera"]["endpoints"]
    }
