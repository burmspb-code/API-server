---
title: Деплой
status: closed
created: 2026-12-06
closed: 2026-12-06
---

## Цель
Задеплоить проект на сервер mib-server и настроить systemd сервис.

## Решено
- После каждого шага выполнять `ruff check .` и `pytest -q` перед коммитом.
- Все изменения коммитить с сообщением вида `[deployment] кратко`.
- Деплой на `mib-server` выполнять по инструкциям в `docs/ТЗ-проекта.md`.

## Сделано
- Шаг 0: проверка `pyproject.toml`, добавлены зависимости и dev-инструменты.
- Шаг 1: создан `README.md`, `.env.example`, сгенерирован локальный `.env`.
- Шаг 2: настроен FastAPI, self-check, логин с PBKDF2 + JWT HS256.
- Шаг 3: реализован статус и события, `/events` с фильтром `before`.
- Шаг 4: реализован live HLS с short token, main/sub, Range, прокси сегментов.
- Шаг 5: добавлены модули `health` и `camera` со слоями.
- Шаг 6: настроен MQTT для управления камерами, пауза, подтверждение.
- Шаг 7: добавлены проверки health с токеном, CORS, rate limits.
- Шаг 8: деплой на `mib-server` выполнен, сервис активен.
- Шаг 9: документация обновлена (`docs/API.md`, `docs/MODULES.md`).
- 2026-12-06: наработки синхронизированы из `_agent-kit`; слабая модель переключена на `neuralgate/nvidia/nemotron-3.5-lightning:free` (ID `zai/glm-4.7-flash` недоступен, `NEURALGATE_API_KEY` задан), обновлены `.opencode/commands/o/`, `opencode.json` и документация.
- 2026-12-06: `/o/update` — универсальные файлы заново синхронизированы из `_agent-kit` (добавлена команда `/o/reset`), локальный выбор моделей сохранён в `opencode.json` и frontmatter команд.
- 2026-12-06: `/o/model-weak` — слабая модель локально переключена на `zai/glm-4.5-flash`; обновлены `opencode.json`, `model:` в 7 командах, `README.md`, `AGENTS.md`, `КОМАНДЫ.md`, `docs/agent-settings.md`.

## Блокировка
Нет.

## Итог
Тема закрыта 2026-12-06 по указанию пользователя. Деплой на `mib-server` выполнен, systemd-сервис активен, документация (`docs/API.md`, `docs/MODULES.md`) обновлена. В сессии синхронизированы наработки `_agent-kit` и зафиксирован локальный выбор слабой модели `zai/glm-4.5-flash`. Финальную проверку работы API на сервере выполняет пользователь; при необходимости тему можно возобновить из архива.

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
- `tests/conftest.py`, `tests/core/`, `tests/modules/health/`, `tests/modules/camera/`
- `docs/API.md`, `docs/MODULES.md`, `docs/ТЗ-проекта.md`, `docs/ТЗ-nginx.md`
- `.opencode/`, `opencode.json`, `docs/private/`

## Затронутые темы
- [Рефакторинг под модульную архитектуру](../modular-refactoring.md) — 2026-12-06 затронут `README.md` при переключении слабой модели; сверить при деплое версии 2.0.

## Связи
- [Работа с камерой](../camera-work.md) — 2026-12-06 создана тема; проверку камеры на `mib-server` продолжить в ней.
