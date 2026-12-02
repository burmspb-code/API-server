"""Тесты слоя SQLite каталога подключаемых модулей."""

import pytest

from src.core.db import EndpointRecord, ModuleStore


@pytest.fixture
def store(tmp_path) -> ModuleStore:
    """Вернуть хранилище с файлом БД во временном каталоге."""
    return ModuleStore(tmp_path / "catalog" / "modules.db")


def _sample_module(**overrides: object) -> dict[str, object]:
    """Сформировать аргументы для добавления тестового модуля."""
    data: dict[str, object] = {
        "name": "camera",
        "package": "src.modules.camera",
        "prefix": "/api/mib/camera",
        "version": "1.0.0",
        "title": "Камера",
        "description": "Статус и события",
        "instructions": "src/modules/camera/README.md",
        "manifest_hash": "abc123",
    }
    data.update(overrides)
    return data


def _endpoint(key: str, *, panel: bool = True, order: int = 0) -> EndpointRecord:
    """Сформировать описание эндпоинта для тестов."""
    return EndpointRecord(
        key=key,
        path=f"/api/mib/camera/{key}",
        method="GET",
        title=key,
        description=f"Описание {key}",
        is_panel=panel,
        panel_group="basic",
        sort_order=order,
    )


def test_init_schema_creates_tables(store: ModuleStore) -> None:
    """Инициализация создаёт обе таблицы и индекс."""
    store.init_schema()

    with store.connect() as connection:
        names = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'",
            ).fetchall()
        }
    assert {"modules", "module_endpoints"} <= names


def test_upsert_module_sets_defaults(store: ModuleStore) -> None:
    """Новый модуль получает флаги включения и наличия по умолчанию."""
    store.init_schema()

    store.upsert_module(**_sample_module())  # type: ignore[arg-type]

    record = store.get_module("camera")
    assert record is not None
    assert record.enabled is True
    assert record.present is True
    assert record.version == "1.0.0"
    assert record.installed_at == record.updated_at


def test_upsert_preserves_state(store: ModuleStore) -> None:
    """Повторная запись обновляет описание, но сохраняет флаги и время установки."""
    store.init_schema()
    store.upsert_module(**_sample_module())  # type: ignore[arg-type]
    store.set_enabled("camera", False)
    original = store.get_module("camera")
    assert original is not None

    store.upsert_module(**_sample_module(title="Новая камера", manifest_hash="def456"))  # type: ignore[arg-type]

    updated = store.get_module("camera")
    assert updated is not None
    assert updated.enabled is False
    assert updated.installed_at == original.installed_at
    assert updated.title == "Новая камера"
    assert updated.manifest_hash == "def456"


def test_replace_endpoints(store: ModuleStore) -> None:
    """Замена эндпоинтов удаляет старые записи и сохраняет новые."""
    store.init_schema()
    store.upsert_module(**_sample_module())  # type: ignore[arg-type]

    store.replace_endpoints(
        "camera",
        [_endpoint("status", order=2), _endpoint("control", panel=False, order=1)],
    )
    first = store.list_endpoints("camera")
    assert [item.key for item in first] == ["control", "status"]
    assert first[1].is_panel is True
    assert first[0].is_panel is False

    store.replace_endpoints("camera", [_endpoint("events")])
    assert [item.key for item in store.list_endpoints("camera")] == ["events"]


def test_flags_and_filters(store: ModuleStore) -> None:
    """Флаги обновляются, фильтры возвращают нужные модули."""
    store.init_schema()
    store.upsert_module(**_sample_module())  # type: ignore[arg-type]
    store.upsert_module(**_sample_module(name="health", package="src.modules.health"))  # type: ignore[arg-type]

    assert store.set_enabled("camera", False) is True
    assert store.set_present("health", False) is True
    assert store.set_enabled("missing", True) is False

    assert [item.name for item in store.list_modules(enabled_only=True)] == ["health"]
    assert [item.name for item in store.list_modules(present_only=True)] == ["camera"]
    assert [item.name for item in store.list_modules()] == ["camera", "health"]


def test_endpoints_removed_with_module(store: ModuleStore) -> None:
    """При удалении модуля его эндпоинты удаляются по внешнему ключу."""
    store.init_schema()
    store.upsert_module(**_sample_module())  # type: ignore[arg-type]
    store.replace_endpoints("camera", [_endpoint("status")])

    with store.connect() as connection:
        with connection:
            connection.execute("DELETE FROM modules WHERE name = ?", ("camera",))

    assert store.list_endpoints("camera") == []
