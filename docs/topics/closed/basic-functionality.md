---
title: Базовый функционал
status: closed
created: 2026-11-29
closed: 2026-12-02
---

## Цель
Создать универсальный модульный API-сервис для любого сервера владельца: ядро одинаково, задачи добавляются отдельными модулями. Сейчас реализованы модули `health` и `camera`; базовые требования взяты из ТЗ `docs/api-server-тз.txt` проекта MIB_server.

## Решено
- Python `>=3.13,<4.0` (сервер: 3.13.5), FastAPI + uvicorn, httpx, paho-mqtt, PyJWT, python-dotenv; dev-зависимости pytest и ruff.
- Сервис слушает только `127.0.0.1:8000`, наружу — через nginx; `/api/server/ping` остаётся за Immich.
- Секреты только в `.env` (600, в git не попадает); детальные личные инструкции — в `docs/private/` (игнорируется git).
- Без транскода видео; клипы отдаются потоком с поддержкой Range.
- Работа по шагам: после каждого шага — `poetry run ruff check .` и `poetry run pytest -q`, затем ждём команды пользователя. Если инструментов нет — спрашиваем разрешения и ставим их в группу `dev` только с согласия.
- Все пути сервиса — под `/api/mib/<module>/<endpoint>`; self-check — `/api/mib/health`. Отдельный точный маршрут `/api/health` в nginx не нужен.
- Контракт модуля — `Protocol` + `ModuleSpec`, без абстрактного наследования; модули импортируют только `src.core` и не знают друг о друге.
- Docstrings новых функций, методов, properties и классов — на русском языке; правило добавлено в глобальный `C:\My_projects\_agent-kit\AGENTS.md` и локальный `AGENTS.md`.
- Публичным остаётся только дешёвый `/api/mib/health` и логин; дорогие `/api/mib/health/checks/...` требуют токен. От flood'а защищает `limit_req` в nginx плюс app-level rate limits.
- CORS настраивается `CORS_ORIGINS`: по умолчанию пусто и middleware не подключается (нативный клиент, один origin); при необходимости — список origin через запятую.

## Сделано
- Шаг 0 (подготовка): исправлен `pyproject.toml`, добавлены зависимости и dev-инструменты, созданы `README.md`, `.env.example`, сгенерирован локальный `.env`, личные заметки в `docs/private/`.
- Шаг 1 (каркас): FastAPI, self-check, логин с PBKDF2 + JWT HS256, разграничение типов токенов, in-memory лимиты 5 логинов/мин/IP и 60 запросов/мин/токен.
- Шаг 2 (статус и события): сводка, `/events` с фильтром `before` и лимитом ≤200, snapshot и clip с Range, короткий медиа-токен в query.
- Шаг 3 (live): короткий HLS-токен, main/sub, перезапись относительных URI, прокси сегментов с `no-store`, 503 при недоступности источника.
- Docstrings переведены на русский; AST-аудит — 0 пропусков.
- ТЗ: `docs/ТЗ-проекта.md` (целевая архитектура) и `docs/ТЗ-nginx.md` (ожидаемые ответы nginx). Проверка перенастроенного nginx выполнена: `/api/mib/*` даёт 502 до деплоя сервиса, Immich отвечает по обоим адресам.
- Refactoring: выделен `src/core`, модули `health` и `camera` перенесены в `src/modules/`, добавлены реестр, агрегатор настроек, `docs/MODULES.md`, инструкции модулей и пример конфигурации проверок. Health получил отдельные эндпоинты для каждой проверки.
- Шаг 4 (управление): MQTT publish в `frigate/profile/set` (`qos=1`, `retain=false`), пауза, подтверждение через `.profiles`, `changed_at` из `last_activated[active]`, 503 при недоступности брокера или неподтверждённой смене.
- Проверки health закрыты токеном; добавлены зоны `limit_req` в ТЗ nginx. Реализована маскировка `token` в логах: фильтр `uvicorn.access`; nginx логирует `$uri` без query. 44 теста зелёные.
- Деплой на `mib-server` выполнен: `mib-api-server.service` активен, `/api/mib/health` → 200, камера без токена → 401, Immich ping → pong, live-плейлист переписан, raw-токенов в логах нет.
- Документация приведена в порядок: `docs/API.md` (публичный справочник), `docs/private/API-эндпоинты.md` (подробная локальная), обновлены ТЗ и документы MIB_server под новые пути.
- Итоговые правки: статус `docs/ТЗ-проекта.md` обновлён на «реализовано», приватный README переведён на ветку `main` (проверено на сервере: `950d31b`), в `MIB_server/docs/immich.txt` текущие адреса заменены на `entry.mibdev.crazedns.ru` при сохранении исторических упоминаний. Все коммиты запушены в `develop`; в `MIB_server` коммит локальный (удалённого репозитория нет).

## Блокировка
Нет. Команды на сервере (перенос кода, systemd, проверки) выполняет пользователь по нашим инструкциям.

## Итог
Тема закрыта 2026-12-02 по указанию пользователя. Базовый функционал реализован, задеплоен на `mib-server` и задокументирован. Финальная проверка мобильного приложения на реальном телефоне (логин, live `camera1_main`, снимки/клипы, `/api/mib/camera/control`) остаётся за пользователем; при необходимости тему можно возобновить из архива.

## Следующий шаг
Нет — тема закрыта.

## Файлы
- `pyproject.toml`, `README.md`, `.env.example`, `.gitignore`
- `src/__init__.py`, `src/main.py`, `src/app.py`, `src/settings.py`
- `src/core/__init__.py`, `src/core/config.py`, `src/core/auth.py`, `src/core/errors.py`, `src/core/http.py`, `src/core/modules.py`, `src/core/rate_limit.py`
- `src/modules/__init__.py`
- `src/modules/health/__init__.py`, `settings.py`, `routes.py`, `README.md`, `checks/`
- `src/modules/camera/__init__.py`, `settings.py`, `routes.py`, `clients.py`, `files.py`, `hls.py`, `mqtt.py`, `README.md`
- `config/health-checks.example.json`
- `tests/conftest.py`, `tests/core/`, `tests/modules/health/`, `tests/modules/camera/` (включая `test_control.py`)
- `docs/API.md`, `docs/MODULES.md`, `docs/ТЗ-проекта.md`, `docs/ТЗ-nginx.md`
- `docs/private/API-эндпоинты.md` (локально, не в git)

## Затронутые темы
- _нет пересечений по файлам_

## Связи
- 2026-11-29 · `MIB_server/docs/topics/camera.md` — источник ТЗ и данных; после деплоя проверить публичные адреса и `/api/server/ping`.
