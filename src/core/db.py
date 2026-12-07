"""Слой SQLite: каталог подключаемых модулей и их эндпоинтов."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class ModuleRecord:
    """Сведения о модуле, хранящиеся в каталоге."""

    name: str
    package: str
    prefix: str
    version: str
    title: str
    description: str
    instructions: str
    client_description: str
    manifest_hash: str
    enabled: bool
    present: bool
    installed_at: str
    updated_at: str


@dataclass(frozen=True)
class EndpointRecord:
    """Описание одного эндпоинта модуля."""

    key: str
    path: str
    method: str
    title: str
    description: str
    is_panel: bool
    panel_group: str
    sort_order: int


def _utc_now() -> str:
    """Вернуть текущее время в UTC в формате ISO 8601."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _module_from_row(row: sqlite3.Row) -> ModuleRecord:
    """Преобразовать строку таблицы modules в запись каталога."""
    return ModuleRecord(
        name=str(row["name"]),
        package=str(row["package"]),
        prefix=str(row["prefix"]),
        version=str(row["version"]),
        title=str(row["title"]),
        description=str(row["description"]),
        instructions=str(row["instructions"]),
        client_description=str(row["client_description"]),
        manifest_hash=str(row["manifest_hash"]),
        enabled=bool(row["enabled"]),
        present=bool(row["present"]),
        installed_at=str(row["installed_at"]),
        updated_at=str(row["updated_at"]),
    )


def _endpoint_from_row(row: sqlite3.Row) -> EndpointRecord:
    """Преобразовать строку таблицы module_endpoints в описание эндпоинта."""
    return EndpointRecord(
        key=str(row["key"]),
        path=str(row["path"]),
        method=str(row["method"]),
        title=str(row["title"]),
        description=str(row["description"]),
        is_panel=bool(row["is_panel"]),
        panel_group=str(row["panel_group"]),
        sort_order=int(row["sort_order"]),
    )


class ModuleStore:
    """Хранилище каталога модулей в локальном файле SQLite."""

    def __init__(self, path: Path) -> None:
        """Сохранить путь к БД и подготовить родительский каталог."""
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Открыть соединение с внешними ключами и журналом WAL."""
        connection = sqlite3.connect(self._path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
        finally:
            connection.close()

    def init_schema(self) -> None:
        """Создать таблицы каталога, если их ещё нет."""
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS modules (
                    name TEXT PRIMARY KEY,
                    package TEXT NOT NULL,
                    prefix TEXT NOT NULL,
                    version TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    instructions TEXT NOT NULL,
                    manifest_hash TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    present INTEGER NOT NULL DEFAULT 1,
                    installed_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS module_endpoints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    module_name TEXT NOT NULL
                        REFERENCES modules(name) ON DELETE CASCADE,
                    key TEXT NOT NULL,
                    path TEXT NOT NULL,
                    method TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    is_panel INTEGER NOT NULL DEFAULT 0,
                    panel_group TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(module_name, key)
                );
                CREATE INDEX IF NOT EXISTS idx_module_endpoints
                    ON module_endpoints(module_name);
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(modules)").fetchall()
            }
            if "client_description" not in columns:
                connection.execute(
                    "ALTER TABLE modules ADD COLUMN "
                    "client_description TEXT NOT NULL DEFAULT ''"
                )
            connection.commit()

    def upsert_module(
        self,
        *,
        name: str,
        package: str,
        prefix: str,
        version: str,
        title: str,
        description: str,
        instructions: str,
        client_description: str,
        manifest_hash: str,
        present: bool = True,
    ) -> None:
        """Добавить модуль или обновить его описание, сохранив флаг включения."""
        now = _utc_now()
        with self.connect() as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO modules (
                        name, package, prefix, version, title, description,
                        instructions, client_description, manifest_hash,
                        present, installed_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        package = excluded.package,
                        prefix = excluded.prefix,
                        version = excluded.version,
                        title = excluded.title,
                        description = excluded.description,
                        instructions = excluded.instructions,
                        client_description = excluded.client_description,
                        manifest_hash = excluded.manifest_hash,
                        present = excluded.present,
                        updated_at = excluded.updated_at
                    """,
                    (
                        name,
                        package,
                        prefix,
                        version,
                        title,
                        description,
                        instructions,
                        client_description,
                        manifest_hash,
                        int(present),
                        now,
                        now,
                    ),
                )

    def replace_endpoints(
        self,
        module_name: str,
        endpoints: Iterable[EndpointRecord],
    ) -> None:
        """Заменить все описания эндпоинтов указанного модуля."""
        rows = [
            (
                module_name,
                item.key,
                item.path,
                item.method,
                item.title,
                item.description,
                int(item.is_panel),
                item.panel_group,
                item.sort_order,
            )
            for item in endpoints
        ]
        with self.connect() as connection:
            with connection:
                connection.execute(
                    "DELETE FROM module_endpoints WHERE module_name = ?",
                    (module_name,),
                )
                connection.executemany(
                    """
                    INSERT INTO module_endpoints (
                        module_name, key, path, method, title, description,
                        is_panel, panel_group, sort_order
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )

    def get_module(self, name: str) -> ModuleRecord | None:
        """Вернуть запись о модуле по имени или None, если её нет."""
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM modules WHERE name = ?",
                (name,),
            ).fetchone()
        return None if row is None else _module_from_row(row)

    def list_modules(
        self,
        *,
        enabled_only: bool = False,
        present_only: bool = False,
    ) -> list[ModuleRecord]:
        """Вернуть модули каталога в алфавитном порядке с фильтрами по флагам."""
        conditions: list[str] = []
        if enabled_only:
            conditions.append("enabled = 1")
        if present_only:
            conditions.append("present = 1")
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        with self.connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM modules{where} ORDER BY name",
            ).fetchall()
        return [_module_from_row(row) for row in rows]

    def list_endpoints(self, module_name: str) -> list[EndpointRecord]:
        """Вернуть эндпоинты модуля в порядке следования и по ключу."""
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM module_endpoints
                WHERE module_name = ?
                ORDER BY sort_order, key
                """,
                (module_name,),
            ).fetchall()
        return [_endpoint_from_row(row) for row in rows]

    def set_enabled(self, name: str, enabled: bool) -> bool:
        """Изменить флаг включения модуля; вернуть False, если он не найден."""
        return self._set_flag(name, "enabled", enabled)

    def set_present(self, name: str, present: bool) -> bool:
        """Отметить наличие модуля на диске; вернуть False, если он не найден."""
        return self._set_flag(name, "present", present)

    def _set_flag(self, name: str, column: str, value: bool) -> bool:
        """Изменить один булевый столбец модуля."""
        with self.connect() as connection:
            with connection:
                cursor = connection.execute(
                    f"UPDATE modules SET {column} = ? WHERE name = ?",
                    (int(value), name),
                )
        return cursor.rowcount > 0
