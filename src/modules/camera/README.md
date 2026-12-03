# Модуль `camera`

## Назначение

Предоставляет статус камеры, список тревожных событий, снимки и клипы, live HLS и управление профилем. Не зависит от модуля `health`.

## Эндпоинты

| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/mib/camera/status` | сводка по камере, профилю и очереди |
| GET | `/api/mib/camera/events` | события с фильтром `before` и лимитом ≤200 |
| GET | `/api/mib/camera/events/{id}/snapshot.jpg` | снимок события |
| GET | `/api/mib/camera/events/{id}/clip.mp4` | клип с поддержкой `Range` |
| GET | `/api/mib/camera/live/token` | короткий HLS-токен |
| GET | `/api/mib/camera/live/{main\|sub}.m3u8` | мастер-плейлист с переписанными URI |
| GET | `/api/mib/camera/live/hls/playlist.m3u8` | медиа-плейлист |
| GET | `/api/mib/camera/live/hls/segment.ts` | сегмент HLS |
| POST | `/api/mib/camera/control` | смена профиля `armed` / `disarmed` |

Все эндпоинты, кроме публичных служебных, требуют токен. Для медиа используется отдельный короткоживущий токен в query.

## Конфигурация

Настройки читаются из переменных окружения: адреса и таймауты источников, имя камеры, пути к файлу профиля и очереди, ретеншен и лимит событий. Видео не перекодируется, клип передаётся потоком.

## Структура

Модуль построен слоями: `manifest.py` — описание для каталога, `api/` — маршруты, `domain/` — логика событий и HLS, `infrastructure/` — HTTP-клиенты, файлы и MQTT, `config.py` — настройки. Общие правила подключения модулей — в [docs/MODULES.md](../../../docs/MODULES.md).

## Тесты

```bash
poetry run pytest -q tests/modules/camera
```
