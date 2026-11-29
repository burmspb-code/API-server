# ТЗ: ожидаемые ответы nginx для работы проекта

Версия: 1.0
Дата: 2026-11-29

## 1. Назначение

nginx — единственная публичная точка входа. Документ описывает, **что именно должен выдавать nginx клиенту** (мобильное приложение, мониторинг, браузер) для корректной работы сервиса. Таблица ответов ниже — основной способ убедиться, что маршрутизация и сервис работают.

Схема: клиент → `https://entry.mibdev.crazedns.ru` (TLS на роутере) → `192.168.1.81:2283` (nginx) → наш сервис `127.0.0.1:8000` либо Immich `127.0.0.1:2284`.

Публичный адрес и локальный `http://127.0.0.1:2283` должны давать одинаковые ответы.

## 2. Ожидаемые ответы по путям

| Запрос | Условие | Upstream | Статус | Что выдаёт nginx |
|---|---|---|---|---|
| `GET /api/mib/health` | без токена | `:8000` | 200 | `application/json`: `{"status":"ok","version":"1.0.0","time":"..."}` |
| `GET /api/mib/health/` | без токена | `:8000` | 307/404 | ответ нашего сервиса (лишняя косая не используется) |
| `POST /api/mib/auth/login` | верные данные | `:8000` | 200 | `{"access_token":"...","token_type":"bearer","expires_in":2592000}` |
| `POST /api/mib/auth/login` | неверный пароль | `:8000` | 401 | `{"detail":"Invalid credentials"}` |
| `POST /api/mib/auth/login` | 6-я попытка с IP за минуту | `:8000` | 429 | `{"detail":"Too many login attempts"}` |
| `GET /api/mib/health/checks` | с токеном | `:8000` | 200 | JSON-список проверок, без их выполнения |
| `GET /api/mib/health/checks` или `<name>` | без токена | `:8000` | 401 | `{"detail":"Not authenticated"}` + `WWW-Authenticate: Bearer` |
| `GET /api/mib/health/checks/<name>` | с токеном, проверка прошла | `:8000` | 200 | `{"name":"...","ok":true,"status":"ok","detail":"...","duration_ms":...}` |
| `GET /api/mib/health/checks/<name>` | с токеном, проверка провалилась | `:8000` | **503** | тот же JSON с `"ok":false,"status":"degraded"` |
| `GET /api/mib/camera/status` | без токена | `:8000` | 401 | `{"detail":"Not authenticated"}` + `WWW-Authenticate: Bearer` |
| `GET /api/mib/camera/status` | с токеном | `:8000` | 200 | JSON: profile, camera_online, camera_fps, detection_enabled, connection_quality, reconnects_last_hour, review_queue_bytes, server_time |
| `GET /api/mib/camera/events?limit=50&before=<epoch>` | с токеном | `:8000` | 200 | JSON-массив событий с `snapshot_url` и `clip_url` (с query-токеном) |
| `GET /api/mib/camera/events/{id}/snapshot.jpg?token=<hls>` | валидный токен | `:8000` | 200 | `image/jpeg`, байты без перекодирования |
| `GET /api/mib/camera/events/{id}/snapshot.jpg?token=<hls>` | нет снимка / старше 7 дней | `:8000` | 404 | `{"detail":"Snapshot not available"}` |
| `GET /api/mib/camera/events/{id}/clip.mp4?token=<hls>` | валидный токен | `:8000` | 200 | `video/mp4`, поток без загрузки в память |
| `GET /api/mib/camera/events/{id}/clip.mp4?token=<hls>` | с заголовком `Range` | `:8000` | **206** | `Content-Range`, `Accept-Ranges`, часть файла HEVC |
| `GET /api/mib/camera/live/token` | с токеном | `:8000` | 200 | `{"token":"...","expires_in":300,"url":"/api/mib/camera/live/main.m3u8?token=..."}` |
| `GET /api/mib/camera/live/main.m3u8?token=<hls>` | валидный HLS-токен | `:8000` | 200 | `application/vnd.apple.mpegurl`, плейлист с переписанными URI, `Cache-Control: no-store` |
| `GET /api/mib/camera/live/sub.m3u8?token=<hls>` | валидный HLS-токен | `:8000` | 200 | то же, экономный поток |
| `GET /api/mib/camera/live/hls/playlist.m3u8?id=...&token=<hls>` | валидный HLS-токен | `:8000` | 200 | медиа-плейлист с URI сегментов на наш сервис, `no-store` |
| `GET /api/mib/camera/live/hls/segment.ts?id=...&n=...&token=<hls>` | валидный HLS-токен | `:8000` | 200 | `video/mp2t`, байты сегмента, `no-store` |
| любой live-запрос | go2rtc недоступен | `:8000` | **503** | `{"detail":"Live stream unavailable"}` |
| `POST /api/mib/camera/control` | `{"profile":"armed"\|"disarmed"}` + токен | `:8000` | 200 | `{"profile":"...","ok":true,"changed_at":<epoch>}` |
| `POST /api/mib/camera/control` | MQTT/Frigate недоступны | `:8000` | **503** | профиль не изменён |
| `GET /api/immich/server/ping` | без токена | `:2284` | 200 | `{"res":"pong"}` (Immich жив) |
| `GET /api/server/ping` | без токена | `:2284` | 200 | `{"res":"pong"}` — старый путь приложения, должен сохраниться |
| `GET /api/server/version` | без токена | `:2284` | 200 | версия Immich |
| `GET /` | браузер | `:2284` | 200 | `text/html`, веб-интерфейс Immich |
| `GET /api/<другое>` | без токена | `:2284` | как у Immich | API Immich без изменений |
| `GET /api/cam/status` (старый путь) | без токена | `:2284` | 404 | ожидаемо: старый префикс больше не наш |
| любой `/api/mib/health` или `/api/mib/*` | сервис `:8000` не поднят | — | **502** | nginx сообщает о недоступном upstream |

Ключевой признак правильной маршрутизации: `/api/mib/camera/status` без токена отдаёт **401** (запрос дошёл до нашего сервиса), а не 404/502 от Immich.

## 3. Что nginx обязан делать с заголовками

- Для всех проксируемых запросов передавать `Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto: https` (TLS заканчивается на роутере).
- Для Immich сохранить существующие настройки: `client_max_body_size 50000M`, `proxy_request_buffering off`, таймауты 600 с, WebSocket через `map`, `proxy_http_version 1.1`.
- Health и все модули живут под префиксом `/api/mib/`, поэтому отдельный точный маршрут `location = /api/health` больше не нужен: достаточно `location /api/mib/ { proxy_pass http://127.0.0.1:8000; }`.
- Для зоны `/api/mib/` не буферизовать ответ: `proxy_buffering off`, `proxy_read_timeout 60s`.
- Не переопределять `Content-Type` бинарных ответов (`image/jpeg`, `video/mp4`, `video/mp2t`) и не трогать `Content-Range`.
- Не подменять `Cache-Control: no-store`, который отдаёт сервис для live.
- Пробрасывать `WWW-Authenticate: Bearer` вместе с ответом 401.

## 3.1. Ограничение частоты запросов

Авторизация не защищает от flood'а: бот может слать запросы без токена и получать 401. Поэтому nginx обязан ограничивать частоту по IP ещё до проксирования в `:8000`.

```nginx
limit_req_zone $binary_remote_addr zone=mib_common:10m rate=120r/m;
limit_req_zone $binary_remote_addr zone=mib_login:10m rate=10r/m;

location /api/mib/auth/login {
    limit_req zone=mib_login burst=5 nodelay;
    proxy_pass http://127.0.0.1:8000;
}

location /api/mib/ {
    limit_req zone=mib_common burst=20 nodelay;
    proxy_pass http://127.0.0.1:8000;
}
```

Ожидаемый ответ при превышении — **429** от nginx. App-level лимиты (5 логинов/мин/IP и 60 запросов/мин/токен) остаются вторым контуром. Дешёвый `/api/mib/health` остаётся публичным; дорогие `/api/mib/health/checks/...` требуют токен.

## 3.2. Маскировка token в логах nginx

Приложение маскирует `token` в journald через фильтр `uvicorn.access`. На сервере применён простой и более строгий вариант для nginx: в `log_format` используется `$uri` вместо `$request`, поэтому query-строка (а значит и `token`) в логи вообще не попадает. Логи наших маршрутов пишутся отдельно:

```nginx
log_format mib_api '$remote_addr - $remote_user [$time_local] "$request_method $uri $server_protocol" ...';
access_log /var/log/nginx/mib-api-access.log mib_api;
```

Альтернатива, если нужно сохранить остальные query-параметры, — `map` с заменой значения:

```nginx
map $request_uri $safe_request_uri {
    ~*([?&]token=)[^&]+  $1***;
    default              $request_uri;
}
```

Проверка на сервере:

```bash
journalctl -u mib-api-server | grep -i token | tail -5
grep -Eio 'token=[A-Za-z0-9._-]{20,}' /var/log/nginx/mib-api-access.log | wc -l
```

Ожидаемо: в journald `token=***`, в nginx-логе **0** вхождений токена (query не логируется вовсе).

## 4. Чего nginx НЕ должен выдавать

- Прямой доступ к `127.0.0.1:8000`, `127.0.0.1:2284`, `8971` (Frigate UI), `554` (RTSP), `1883` (MQTT), `5000`, `1984`.
- RTSP-строки, пароли камер, токены Telegram, JWT-секреты — ни в теле ответов, ни в логах доступа.
- Старый адрес `immich.mibdev.crazedns.ru` (запись удалена, отдаёт 403).

## 5. Проверки: что должно быть видно

Локально на сервере:

```bash
curl -s -w '\n%{http_code}\n' http://127.0.0.1:2283/api/mib/health
# JSON со status/version/time, код 200

curl -s -w '\n%{http_code}\n' http://127.0.0.1:2283/api/mib/camera/status
# {"detail":"Not authenticated"}, код 401

curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:2283/api/mib/health/checks
# 401: проверки требуют токен

curl -s -w '\n%{http_code}\n' http://127.0.0.1:2283/api/immich/server/ping
# {"res":"pong"}, код 200

curl -s -w '\n%{http_code}\n' http://127.0.0.1:2283/api/server/ping
# {"res":"pong"}, код 200

curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:2283/
# 200
```

Через публичный адрес:

```bash
curl -s -w '\n%{http_code}\n' https://entry.mibdev.crazedns.ru/api/mib/health
curl -s -w '\n%{http_code}\n' https://entry.mibdev.crazedns.ru/api/mib/camera/status
curl -s -w '\n%{http_code}\n' https://entry.mibdev.crazedns.ru/api/immich/server/ping
curl -s -w '\n%{http_code}\n' https://entry.mibdev.crazedns.ru/api/server/ping
curl -s -o /dev/null -w '%{http_code}\n' https://entry.mibdev.crazedns.ru/
```

Ожидаемо: `200`, `401`, `200`, `200`, `200` — в том же порядке. Любая другая комбинация означает ошибку маршрутизации.

## 6. Критерий готовности

nginx считается настроенным правильно, когда одновременно выполняются три условия:

1. `/api/mib/health` и `/api/mib/*` доходят до нашего сервиса.
2. `/api/immich/*` и `/api/*` доходят до Immich, при этом старый `/api/server/ping` продолжает отвечать `{"res":"pong"}`.
3. Ни один внутренний порт и ни один секрет не доступен снаружи через 2283.

## 7. Откат

Восстановить бэкап `mib-proxy.bak-<timestamp>`, затем:

```bash
sudo nginx -t && sudo systemctl reload nginx
```
