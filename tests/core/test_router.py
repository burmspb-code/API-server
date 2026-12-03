"""Тесты сборки дерева маршрутов из каталога модулей."""

from importlib import import_module
from pathlib import Path

from fastapi.testclient import TestClient

from src.app import create_app
from src.core.db import ModuleStore
from src.core.init import ModuleInitializer
from src.settings import AppSettings


def _modules_root() -> Path:
    """Вернуть путь к пакету подключаемых модулей."""
    return Path(import_module("src.modules").__path__[0])


def test_route_tree_built_from_catalog(settings: AppSettings) -> None:
    """Все включённые модули из каталога получают маршруты под своим префиксом."""
    app = create_app(settings)

    assert app.state.connected_modules == ("camera", "health")
    client = TestClient(app)
    assert client.get("/api/mib/health").status_code == 200
    assert client.get("/api/mib/health/checks").status_code == 401
    assert client.get("/api/mib/camera/status").status_code == 401


def test_disabled_module_has_no_routes(settings: AppSettings) -> None:
    """Отключённый в БД модуль не добавляет маршруты при сборке приложения."""
    store = ModuleStore(settings.core.db_path)
    ModuleInitializer(store, _modules_root()).initialize()
    assert store.set_enabled("camera", False) is True

    app = create_app(settings)

    assert app.state.connected_modules == ("health",)
    client = TestClient(app)
    assert client.get("/api/mib/camera/status").status_code == 404
    assert client.get("/api/mib/health").status_code == 200


def test_module_state_created_by_modules(settings: AppSettings) -> None:
    """Модульное состояние создаётся самими модулями, а не ядром."""
    app = create_app(settings)

    assert hasattr(app.state, "camera_queue_cache")
    assert hasattr(app.state, "health_checks")
    assert not hasattr(app.state, "queue_cache")
