# API Server

A small FastAPI service that gives client applications one public HTTP API for
camera data and server status. It talks to an upstream video API, an MQTT
broker and a stream source, and exposes:

- a health endpoint for monitoring;
- token-based login;
- a camera status summary;
- alarm events with snapshots and video clips;
- live HLS streams with short-lived tokens;
- simple profile control commands.

The service never transcodes media: bytes are streamed directly from the
upstream source. It listens only on `127.0.0.1:8000` and is meant to sit behind
a reverse proxy.

## Requirements

- Python 3.13 or newer
- Poetry 2.x

## Install and run

```bash
poetry install
poetry run uvicorn src.main:app --host 127.0.0.1 --port 8000
```

## Configuration

All secrets and deployment-specific values are read from environment
variables. Copy `.env.example` to `.env` and fill in your own values. The
`.env` file is ignored by git and must never be committed.

## Quality checks

```bash
poetry run ruff check .
poetry run pytest -q
```

## API overview

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/mib/health` | no | Service health |
| GET | `/api/mib/health/checks` | token | Configured server checks |
| GET | `/api/mib/health/checks/<name>` | token | Run one check (503 when degraded) |
| POST | `/api/mib/auth/login` | no | Issue an access token |
| GET | `/api/mib/camera/status` | token | Camera status summary |
| GET | `/api/mib/camera/events` | token | Alarm event list |
| GET | `/api/mib/camera/events/{id}/snapshot.jpg` | query token | Event snapshot |
| GET | `/api/mib/camera/events/{id}/clip.mp4` | query token | Event clip with Range support |
| GET | `/api/mib/camera/live/token` | token | Issue a short-lived HLS token |
| GET | `/api/mib/camera/live/{quality}.m3u8` | query token | Live HLS playlist |
| GET | `/api/mib/camera/live/hls/playlist.m3u8` | query token | Media playlist proxy |
| GET | `/api/mib/camera/live/hls/segment.ts` | query token | Media segment proxy |
| POST | `/api/mib/camera/control` | token | Change profile (`armed` / `disarmed`) |

## Notes

New public sections belong under `/api/mib/` so they cannot clash with other
APIs served by the same host. No credentials are stored in this repository.
