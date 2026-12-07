"""Тесты инициализации каталога модулей из описаний на диске."""

import shutil
import sys
from pathlib import Path

import pytest

from src.core.db import ModuleStore
from src.core.init import ModuleInitializer


@pytest.fixture
def packages(tmp_path, monkeypatch):
    """Создать временный пакет с тестовыми модулями и добавить его в sys.path."""
    root = tmp_path / "pkgs"
    root.mkdir()
    (root / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    yield root
    _clear_cache()


def _clear_cache() -> None:
    """Сбросить кэш импорта временных тестовых пакетов."""
    for key in list(sys.modules):
        if key == "pkgs" or key.startswith("pkgs."):
            sys.modules.pop(key)


def _write_module(
    root: Path,
    name: str,
    *,
    prefix: str | None = None,
    title: str | None = None,
    endpoints: str | None = None,
    client_description: str | None = None,
) -> Path:
    """Создать каталог тестового модуля с manifest и спецификацией."""
    base_prefix = prefix or f"/api/mib/{name}"
    client_text = (
        client_description if client_description is not None else f"Описание {name} для клиента"
    )
    endpoint = endpoints or (
        f"EndpointSpec(key='status', path='{base_prefix}/status', title='Status')"
    )
    directory = root / name
    directory.mkdir(exist_ok=True)
    (directory / "manifest.py").write_text(
        "from src.core.modules import EndpointSpec, ModuleManifest\n"
        "MANIFEST = ModuleManifest(\n"
        f"    name={name!r},\n"
        f"    prefix={base_prefix!r},\n"
        "    version='1.0.0',\n"
        f"    title={(title or f'Title {name}')!r},\n"
        f"    description={f'Desc {name}'!r},\n"
        f"    instructions='pkgs/{name}/README.md',\n"
        f"    client_description={client_text!r},\n"
        f"    endpoints=({endpoint},),\n"
        ")\n",
        encoding="utf-8",
    )
    (directory / "__init__.py").write_text(
        "from fastapi import APIRouter\n"
        "from src.core.modules import ModuleSpec\n"
        "from .manifest import MANIFEST\n"
        "MODULE = ModuleSpec(\n"
        f"    name={name!r},\n"
        f"    prefix={base_prefix!r},\n"
        "    router=APIRouter(),\n"
        "    settings_type=dict,\n"
        f"    instructions='pkgs/{name}/README.md',\n"
        "    manifest=MANIFEST,\n"
        ")\n",
        encoding="utf-8",
    )
    return directory


def _make_initializer(root: Path, tmp_path: Path) -> tuple[ModuleInitializer, ModuleStore]:
    """Создать хранилище и инициализатор для временных модулей."""
    store = ModuleStore(tmp_path / "catalog" / "modules.db")
    return ModuleInitializer(store, root, package_root="pkgs"), store


def test_initialize_fills_catalog(packages: Path, tmp_path: Path) -> None:
    """При старте каталог заполняется описаниями всех найденных модулей."""
    _write_module(packages, "alpha")
    _write_module(packages, "beta")
    initializer, store = _make_initializer(packages, tmp_path)

    loaded = initializer.initialize()

    assert {item.name for item in loaded} == {"alpha", "beta"}
    assert [item.name for item in store.list_modules()] == ["alpha", "beta"]
    assert [item.key for item in store.list_endpoints("alpha")] == ["status"]
    record = store.get_module("alpha")
    assert record is not None
    assert record.prefix == "/api/mib/alpha"
    assert record.present is True


def test_initialize_preserves_disabled_flag(packages: Path, tmp_path: Path) -> None:
    """Повторная инициализация сохраняет отключённое состояние модуля."""
    _write_module(packages, "alpha")
    _write_module(packages, "beta")
    initializer, store = _make_initializer(packages, tmp_path)
    initializer.initialize()

    assert store.set_enabled("beta", False) is True
    _clear_cache()
    loaded = initializer.initialize()

    assert [item.name for item in loaded] == ["alpha"]
    beta = store.get_module("beta")
    assert beta is not None
    assert beta.enabled is False


def test_initialize_marks_missing_module(packages: Path, tmp_path: Path) -> None:
    """Исчезнувший с диска модуль помечается недоступным."""
    _write_module(packages, "alpha")
    _write_module(packages, "beta")
    initializer, store = _make_initializer(packages, tmp_path)
    initializer.initialize()

    shutil.rmtree(packages / "beta")
    _clear_cache()
    loaded = initializer.initialize()

    assert [item.name for item in loaded] == ["alpha"]
    beta = store.get_module("beta")
    assert beta is not None
    assert beta.present is False


def test_initialize_skips_invalid_module(
    packages: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Модуль с некорректным описанием пропускается с предупреждением."""
    _write_module(packages, "alpha")
    _write_module(packages, "broken", prefix="bad-prefix")
    initializer, store = _make_initializer(packages, tmp_path)

    loaded = initializer.initialize()

    assert [item.name for item in loaded] == ["alpha"]
    assert store.get_module("broken") is None
    assert "broken" in caplog.text


def test_initialize_skips_module_without_client_description(
    packages: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Модуль без описания для клиента пропускается с предупреждением."""
    _write_module(packages, "alpha")
    _write_module(packages, "nodefault", client_description="")
    initializer, store = _make_initializer(packages, tmp_path)

    loaded = initializer.initialize()

    assert [item.name for item in loaded] == ["alpha"]
    assert store.get_module("nodefault") is None
    assert "описание для клиента" in caplog.text


def test_initialize_updates_manifest(packages: Path, tmp_path: Path) -> None:
    """Изменённый manifest обновляет описание и эндпоинты модуля."""
    _write_module(packages, "alpha")
    initializer, store = _make_initializer(packages, tmp_path)
    initializer.initialize()
    original = store.get_module("alpha")
    assert original is not None

    _clear_cache()
    _write_module(
        packages,
        "alpha",
        title="Другая камера",
        endpoints="EndpointSpec(key='events', path='/api/mib/alpha/events', title='Events')",
    )
    initializer.initialize()

    updated = store.get_module("alpha")
    assert updated is not None
    assert updated.title == "Другая камера"
    assert updated.manifest_hash != original.manifest_hash
    assert [item.key for item in store.list_endpoints("alpha")] == ["events"]
