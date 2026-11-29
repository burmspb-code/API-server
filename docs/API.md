# HTTP API

All paths are served by this application. Public deployment normally puts it
behind a reverse proxy; the service itself listens on loopback only.

## Authentication

- `POST /api/mib/auth/login` accepts `{"username","password"}` and returns a
  long-lived JWT (`token_type: bearer`, `expires_in` in seconds).
- Protected endpoints expect `Authorization: Bearer <access_token>`.
- Media endpoints cannot receive headers from video/image widgets, so they
  also accept a short-lived token in the `token` query parameter. A media/HLS
  token cannot be used for regular API calls.
- Rate limits: 5 logins per minute per IP, 60 requests per minute per token.

## Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/api/mib/health` | no | Service self-check: `status`, `version`, `time` |
| GET | `/api/mib/health/checks` | token | List configured server checks |
| GET | `/api/mib/health/checks/<name>` | token | Run exactly one check; 503 when degraded |
| POST | `/api/mib/auth/login` | no | Issue an access token |
| GET | `/api/mib/camera/status` | token | Camera, profile and queue summary |
| GET | `/api/mib/camera/events` | token | Alarm event list |
| GET | `/api/mib/camera/events/{id}/snapshot.jpg` | query token | Event snapshot (JPEG) |
| GET | `/api/mib/camera/events/{id}/clip.mp4` | query token | Event clip with `Range` support |
| GET | `/api/mib/camera/live/token` | token | Issue a short-lived HLS token |
| GET | `/api/mib/camera/live/main.m3u8` | query token | Main stream master playlist |
| GET | `/api/mib/camera/live/sub.m3u8` | query token | Economical stream master playlist |
| GET | `/api/mib/camera/live/hls/playlist.m3u8` | query token | Media playlist proxy |
| GET | `/api/mib/camera/live/hls/segment.ts` | query token | Media segment proxy |
| POST | `/api/mib/camera/control` | token | Set profile: `armed` or `disarmed` |

## Conventions

- All responses are JSON except binary media; errors use `{"detail": "..."}`.
- `limit` on `/events` is hard-capped at `MAX_EVENTS_LIMIT`; events are sorted by
  time descending and can be filtered with `before`.
- Media is streamed without transcoding. Clips support `Range` requests and
  return `206 Partial Content` when applicable.
- HLS playlists are rewritten so relative upstream URIs point back to this
  service and carry the short-lived token.
- Live responses use `Cache-Control: no-store`.
- Server checks are configured in a JSON file; each entry creates its own
  endpoint. Supported types: `http`, `systemd`, `docker`, `disk`.
- CORS is optional: `CORS_ORIGINS` is empty by default, so no browser policy is
  added. Set a comma-separated origin list to enable `CORSMiddleware`.

## Status codes

| Code | Meaning |
|---|---|
| 200 | Success |
| 206 | Partial content for a ranged clip |
| 401 | Missing, invalid, expired or wrong-type token |
| 404 | Missing media, expired event or unknown segment |
| 422 | Invalid request body |
| 429 | Rate limit exceeded |
| 502 | Upstream service unavailable |
| 503 | Live/check/control dependency unavailable |

## Adding endpoints

New public sections belong under `/api/mib/<module>/...`. See
[MODULES.md](MODULES.md) for the module contract and registration rule.
