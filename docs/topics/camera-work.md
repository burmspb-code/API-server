---
title: Работа с камерой
status: active
created: 2026-12-07
---

## Цель
Исправить баги выдачи видео (HLS, клипы) и создать документацию для мобильного приложения.

## Решено
- Путь к go2rtc теперь `/api/hls/...` вместо `/hls/...` — медиа-плейлисты и сегменты перестали отдавать 503.
- `rewrite_playlist()` перезаписывает реальные строки go2rtc `segment.ts?id=...&n=...` с токеном.
- Таймаут при потоковом запросе задаётся в `build_request()`, а не в `send()` — клипы и сегменты больше не падают с 500 (httpx 0.29).
- `Content-Length` источника не пробрасывается в потоковый ответ — убрана возможность `500` из-за расхождения длин.
- Пустой мастер/медиа-плейлист → `503` вместо `200` с пустым телом.
- Последовательность клиента: токен → инфо → плеер. `GET /live/info` сам бронирует поток у go2rtc и отдаёт параметры с готовым `playlist_url` (с `id` и токеном); без потока — `503` и без параметров. Прямой вызов мастер-плейлиста остаётся для отладки.
- Параметры клипа (длительность, кодек, разрешение) читает клиент из MP4; сервер даёт только наличие и URL.
- Описание для пользователя клиента лежит в обязательном поле манифеста `client_description`; `instructions` осталось документацией разработчика (`README.md`). Один источник для каждого: техдоку — README, пользовательский текст — поле манифеста.

## Сделано
- Исправлены `src/modules/camera/infrastructure/clients.py`, `domain/hls.py`, `api/routes.py`.
- Обновлены тесты под реальный формат плейлистов go2rtc.
- Создан подробный контракт для мобильного приложения `docs/Мобильное-приложение-камера.md`.
- Обновлены `docs/API.md`, `docs/INDEX.md`, `src/modules/camera/README.md`, карточки тем.
- Добавлены `GET /api/mib/camera/live/info`, парсер `parse_master_info()` в `domain/hls.py`, запись в манифесте и тесты; контракт мобильного приложения обновлён до версии 1.2.

## Блокировка
нет

## Следующий шаг
Задеплоить исправления и проверить в мобильном приложении на реальном устройстве: `/live/info` для main/sub, запуск плеера по `playlist_url`, `503` при выключенном потоке, клипы с `Range`, снимки и `/control`; при просмотре длиннее 5 минут проверить обновление HLS-токена и повторный `/live/info`.

## Файлы
- `src/modules/camera/infrastructure/clients.py`
- `src/modules/camera/domain/hls.py`
- `src/modules/camera/api/routes.py`
- `src/modules/camera/manifest.py`
- `src/core/modules.py`, `src/core/init.py`, `src/core/db.py`, `src/core/routes.py`
- `tests/modules/camera/test_live.py`
- `tests/modules/camera/test_hls.py`
- `tests/core/test_core_api.py`, `tests/core/test_init.py`, `tests/core/test_db.py`
- `docs/MODULES.md`
- `tests/modules/camera/test_camera.py`
- `docs/Мобильное-приложение-камера.md`
- `docs/API.md`
- `docs/INDEX.md`
- `src/modules/camera/README.md`
- `docs/topics/camera-work.md`
- `docs/topics/modular-refactoring.md`
- `src/modules/health/manifest.py`

## Затронутые темы
- [Рефакторинг под модульную архитектуру](modular-refactoring.md) — пересечение файлов `src/modules/camera/`, `src/modules/camera/README.md`, `docs/API.md`.

## Связи
- [Рефакторинг под модульную архитектуру](modular-refactoring.md) — 2026-12-07: проверить, что карточка обновлена после исправлений в `src/modules/camera/`.
- [Рефакторинг под модульную архитектуру](modular-refactoring.md) — 2026-12-07: добавлено обязательное поле `client_description`, затронуты `src/core/` и `docs/MODULES.md`.
- [Рефакторинг под модульную архитектуру](modular-refactoring.md) — 2026-12-07: добавлен `GET /api/mib/camera/live/info` и короткое описание модуля для клиента; затронуты `src/modules/camera/manifest.py`, `src/modules/health/manifest.py`.
