---
title: Базовый функционал
status: active
created: 2026-11-29
---

## Цель
Реализовать API-сервис по ТЗ `docs/api-server-тз.txt` из проекта MIB_server: health, авторизация, статус и события камеры, live HLS, управление профилем и тесты.

## Решено
- Python `^3.13` (сервер: 3.13.5), FastAPI + uvicorn, httpx, paho-mqtt, PyJWT, python-dotenv; dev-зависимости pytest и ruff.
- Сервис слушает только `127.0.0.1:8000`, наружу — через уже настроенный nginx; `/api/server/ping` остаётся за Immich.
- Секреты только в `.env` (600, в git не попадает); детальные личные инструкции — в `docs/private/` (игнорируется git).
- Без транскода видео; клипы отдаются потоком с поддержкой Range.
- Работа по шагам: после каждого шага — `poetry run ruff check .` и `poetry run pytest -q`, затем ждём команды пользователя. Если инструментов нет — спрашиваем разрешения и ставим их в группу `dev` только с согласия.
- Финальный путь self-check — `/api/mib/health` (модуль `health`), а не `/api/health`; исторический путь из шага 1 переносится при refactoring. Nginx ведёт все эти пути через префикс `/api/mib/`.
- Docstrings новых функций, методов, properties и классов — на русском языке; правило добавлено в глобальный `C:\My_projects\_agent-kit\AGENTS.md` и локальный `AGENTS.md`.

## Сделано
- Шаг 0 (подготовка): исправлен `pyproject.toml`, добавлены зависимости и dev-инструменты, созданы `README.md`, `.env.example`, сгенерирован локальный `.env`, скелет `src/config.py`, тест конфигурации, личные заметки в `docs/private/`.
- Шаг 1 (каркас): приложение FastAPI, self-check (тогда `/api/health`, финальный путь — `/api/mib/health`), логин с PBKDF2 + JWT HS256, разграничение типов токенов (access/hls), in-memory лимиты 5 логинов/мин/IP и 60 запросов/мин/токен; 9 тестов зелёные.
- Шаг 2 (статус и события): `/api/cam/status` (профиль, статистика, кэш размера очереди), `/api/cam/events` с фильтром `before` и лимитом ≤200, snapshot и clip с Range; короткий медиа-токен в query для URL событий; 18 тестов зелёные.
- Все docstrings в коде и тестах переведены на русский; AST-аудит показывает 0 пропусков, ruff и pytest зелёные.
- Шаг 3 (live): `/api/cam/live/token`, main/sub HLS, перезапись относительных URI плейлиста и сегментов, прокси сегментов с `no-store`, 503 при недоступности go2rtc; 26 тестов зелёные.
- Составлено ТЗ целевой архитектуры: `docs/ТЗ-проекта.md` (модули core/health/camera, единые пути, критерии готовности).
- Составлено ТЗ ожидаемых ответов nginx: `docs/ТЗ-nginx.md` (таблица статусов и тел ответов, проверки через локальный адрес и `entry`).

## Блокировка
Нет. Команды на сервере (перенос кода, systemd, проверки) выполняет пользователь по нашим инструкциям.

## Следующий шаг
Шаг 4: MQTT publish в `frigate/profile/set`, пауза 0,7 с, чтение `.profiles`, ответ с `changed_at`, 503 при недоступности.

## Файлы
- `pyproject.toml`
- `README.md`
- `.env.example`
- `.gitignore`
- `src/__init__.py`
- `src/config.py`
- `src/app.py`
- `src/main.py`
- `src/security.py`
- `src/rate_limit.py`
- `src/clients.py`
- `src/files.py`
- `tests/__init__.py`
- `tests/conftest.py`
- `tests/test_config.py`
- `tests/test_health.py`
- `tests/test_auth.py`
- `tests/test_cam.py`
- `tests/test_live.py`
- `docs/ТЗ-проекта.md`
- `docs/ТЗ-nginx.md`

## Затронутые темы
- _нет пересечений по файлам_

## Связи
- 2026-11-29 · `MIB_server/docs/topics/camera.md` — источник ТЗ и данных; после деплоя проверить публичные адреса и `/api/server/ping`.
