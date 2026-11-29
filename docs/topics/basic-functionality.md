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
- Работа по шагам: после каждого шага — `poetry run ruff check .` и `poetry run pytest -q`, затем ждём команды пользователя.

## Сделано
- Шаг 0 (подготовка): исправлен `pyproject.toml`, добавлены зависимости и dev-инструменты, созданы `README.md`, `.env.example`, сгенерирован локальный `.env`, скелет `src/config.py`, тест конфигурации, личные заметки в `docs/private/`.

## Блокировка
Нет. Команды на сервере (перенос кода, systemd, проверки) выполняет пользователь по нашим инструкциям.

## Следующий шаг
Шаг 1: каркас FastAPI — `/api/health`, логин с PBKDF2 + JWT HS256, rate limit; тесты, ruff, pytest.

## Файлы
- `pyproject.toml`
- `README.md`
- `.env.example`
- `.gitignore`
- `src/__init__.py`
- `src/config.py`
- `tests/test_config.py`

## Затронутые темы
- _нет пересечений по файлам_

## Связи
- 2026-11-29 · `MIB_server/docs/topics/camera.md` — источник ТЗ и данных; после деплоя проверить публичные адреса и `/api/server/ping`.
