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

## Сделано
- Исправлены `src/modules/camera/infrastructure/clients.py`, `domain/hls.py`, `api/routes.py`.
- Обновлены тесты под реальный формат плейлистов go2rtc.
- Создан подробный контракт для мобильного приложения `docs/Мобильное-приложение-камера.md`.
- Обновлены `docs/API.md`, `docs/INDEX.md`, `src/modules/camera/README.md`, карточки тем.

## Блокировка
нет

## Следующий шаг
Задеплоить исправления и проверить в мобильном приложении на реальном устройстве: live main/sub, клипы с `Range`, снимки и `/control`; при просмотре длиннее 5 минут проверить обновление HLS-токена по `expires_in`.

## Файлы
- `src/modules/camera/infrastructure/clients.py`
- `src/modules/camera/domain/hls.py`
- `src/modules/camera/api/routes.py`
- `tests/modules/camera/test_live.py`
- `tests/modules/camera/test_camera.py`
- `docs/Мобильное-приложение-камера.md`
- `docs/API.md`
- `docs/INDEX.md`
- `src/modules/camera/README.md`
- `docs/topics/camera-work.md`
- `docs/topics/modular-refactoring.md`

## Затронутые темы
- [Рефакторинг под модульную архитектуру](modular-refactoring.md) — пересечение файлов `src/modules/camera/`, `src/modules/camera/README.md`, `docs/API.md`.

## Связи
- [Рефакторинг под модульную архитектуру](modular-refactoring.md) — 2026-12-07: проверить, что карточка обновлена после исправлений в `src/modules/camera/`.
