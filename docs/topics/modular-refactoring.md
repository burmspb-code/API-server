---
title: Рефакторинг под модульную архитектуру
status: active
created: 2026-12-02
---

## Цель
Сделать модули независимыми ячейками, подключаемыми добавлением каталога и перезапуском: центральный модуль строит единое дерево маршрутов, каталог модулей хранится в SQLite, клиент получает панели через API.

## Решено
- `init`-модуль единственный пишет каталог в SQLite при старте; центральный модуль только читает его и строит маршруты.
- `manifest.py` — описательный слой и источник сведений о модуле; при инициализации они зеркалятся в БД с сохранением флага `enabled`.
- Включение/отключение через API применяется после рестарта; исчезнувший модуль помечается `present: 0`.
- Структура модуля: `manifest.py`, `__init__.py`, `README.md`, `config.py`, `api/`, `domain/`, `infrastructure/`; зависимости только внутрь и только от `src.core`.
- Агрегатор настроек собирает их по контракту `settings_type`, не перечисляя имена модулей.
- Поле `instructions` в публичных ответах — текст `README.md` модуля; путь из манифеста используется только для чтения файла и наружу не отдаётся.
- Обязательное поле `client_description` в манифесте — единственный источник пользовательского описания для клиента; техдокументация разработчика остаётся в `README.md`.

## Сделано
- Шаг 1: слой SQLite (`src/core/db.py`), таблицы `modules` и `module_endpoints`, `API_DB_PATH`.
- Шаг 2: `ModuleManifest`/`EndpointSpec`, валидация и хэш описания, `ModuleInitializer`.
- Шаг 3: `health` и `camera` переведены на слоистую структуру и получили `manifest.py`.
- Шаг 4: дерево маршрутов строится из каталога БД, статический реестр убран, модульное состояние перенесено в модули.
- Шаг 5: центральные API `modules`/`capabilities`/`routes`/`enable|disable`, агрегатор настроек без захардкоженных имён.
- Шаг 6: инструкция `docs/MODULES.md`, обновлены `README.md`, `docs/API.md`, `docs/ТЗ-проекта.md` (версия 2.0), README модулей.
- Шаг 7: публичный self-check и `/core/status` перенесены в центральный модуль; `/core/modules` возвращает объект со счётчиками; `health` остался только на проверках сервера; тест self-check перенесён в `tests/core/`.
- Шаг 8: в модуле `health` добавлен отчёт `/health/security` (порты, ufw, sshd, journald, findings) с политикой в отдельном JSON и панелью в capabilities; 503 только при `critical`.
- Шаг 9: `instructions` в `/core/modules` и `/core/capabilities` заменён с пути на содержимое `README.md`; чтение ограничено markdown внутри `src/modules/`, документировано в `docs/API.md`.
- 2026-12-06 после деплоя проверен живой API: `/api/mib/health`, `/core/status`, `/core/modules`, `/core/capabilities`, `/core/routes`, `/health/checks`, `/health/security`, `/camera/status`, `/camera/events` — все 200; `instructions` содержит текст README.
- 2026-12-07: в каталог добавлено поле `client_description` с миграцией схемы, валидация требует его наличия; `/core/modules` и `/capabilities` отдают его клиенту.
- Проверки после каждого шага: `ruff check .` чисто, `pytest -q` — 70 зелёных тестов, AST-аудит docstrings — 0 пропусков.

## Блокировка
Нет. Деплой и проверки на сервере выполняет пользователь по инструкции.

## Следующий шаг
Задеплоить версию 2.0 на `mib-server`, проверить `/api/mib/core/modules`, `/capabilities`, `/routes` и отключение модуля; после этого тему можно закрывать.

## Файлы
- `src/app.py`, `src/settings.py`, `src/main.py`
- `src/core/` (`db.py`, `init.py`, `router.py`, `routes.py`, `modules.py`, `config.py`, `auth.py`, `http.py`, `errors.py`, `rate_limit.py`, `logging.py`)
- `src/modules/__init__.py`, `src/modules/health/`, `src/modules/camera/`
- `tests/core/`, `tests/modules/`
- `.env.example`, `README.md`
- `docs/MODULES.md`, `docs/API.md`, `docs/ТЗ-проекта.md`

## Затронутые темы
- `closed/basic-functionality.md` — предыдущая архитектура описана там; при правках сверять контракт, ТЗ и деплой.

## Связи
- [MobileGateway / Фиксы подключения модулей](../../MobileGateway/docs/topics/closed/module_connection_fixes.md) — 2026-12-05 `instructions` теперь текст README; клиент показывает его раскрывающимся блоком, проверить после деплоя.
- [MobileGateway / Фиксы подключения модулей](../../MobileGateway/docs/topics/closed/module_connection_fixes.md) — 2026-12-06 закрыта.
- [Деплой](closed/deployment.md) — 2026-12-06 `README.md` затронут при локальных переключениях слабой модели (сначала Nemotron, затем `zai/glm-4.5-flash`); тема закрыта, сверить при деплое версии 2.0.
- [Работа с камерой](../camera-work.md) — 2026-12-07 создана; исправлены HLS-пути, перезапись сегментов, httpx-таймаут и пустой плейлист; затронуты `src/modules/camera/`, `docs/API.md`, `docs/Мобильное-приложение-камера.md`.
- [Работа с камерой](../camera-work.md) — 2026-12-07: обязательное поле `client_description` добавлено по инициативе темы камеры; затронуты `src/core/`, `docs/MODULES.md`, `docs/API.md`.
- [Работа с камерой](../camera-work.md) — 2026-12-07: добавлен `GET /api/mib/camera/live/info` и короткое описание модуля для клиента; затронуты `src/modules/camera/manifest.py`, `src/modules/health/manifest.py`.
