"""Тесты эндпоинтов статуса камеры, событий и медиа."""

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import datetime

import httpx
from fastapi.testclient import TestClient

from src.app import create_app
from src.core.auth import MEDIA_TOKEN_TYPE, create_token
from src.settings import AppSettings
from tests.conftest import TEST_PASSWORD

NOW = datetime.now().astimezone().timestamp()
PROFILE_JSON = (
    '{"active": "disarmed", '
    '"last_activated": {"disarmed": 1795885642.140483, "armed": 1795423787.905332}}'
)


class FakeFrigate:
    """Детерминированная заглушка вышестоящего API камеры."""

    def __init__(self, stats_error: bool = False) -> None:
        """Подготовить фиктивные события и записывать запросы сервиса."""
        self.stats_error = stats_error
        self.events = [
            {
                "id": f"event-{i}",
                "start_time": NOW - i * 10,
                "label": "person",
                "has_clip": True,
                "has_snapshot": True,
                "data": {"score": 0.84},
            }
            for i in range(1, 30)
        ]
        self.requested_limits: list[int] = []
        self.clip_ranges: list[str | None] = []

    async def get_stats(self) -> dict:
        """Вернуть фиктивную статистику или смоделировать недоступную камеру."""
        if self.stats_error:
            raise httpx.ConnectError("camera offline")
        return {
            "cameras": {
                "camera1": {
                    "camera_fps": 5.1,
                    "detection_enabled": False,
                    "connection_quality": "excellent",
                    "reconnects_last_hour": 0,
                }
            }
        }

    async def get_events(self, limit: int) -> list[dict]:
        """Вернуть ограниченную выборку фиктивных событий."""
        self.requested_limits.append(limit)
        return self.events[:limit]

    async def get_event(self, event_id: str) -> dict:
        """Вернуть метаданные одного фиктивного события."""
        for item in self.events:
            if item["id"] == event_id:
                return item
        return {
            "id": event_id,
            "start_time": NOW,
            "has_clip": False,
            "has_snapshot": False,
            "data": {},
        }

    async def get_snapshot(self, event_id: str) -> bytes:
        """Вернуть фиктивные байты JPEG."""
        return b"jpeg-bytes"

    async def stream_clip(
        self,
        event_id: str,
        range_header: str | None,
    ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        """Вернуть фиктивный поток клипа с поддержкой Range."""
        self.clip_ranges.append(range_header)

        async def body() -> AsyncIterator[bytes]:
            """Отдавать фиктивные байты клипа."""
            yield b"mp4-bytes"

        headers = {
            "content-type": "video/mp4",
            "content-length": "9",
            "content-range": "bytes 0-8/9",
            "accept-ranges": "bytes",
        }
        return (206 if range_header else 200, headers, body())


def make_client(
    settings: AppSettings,
    tmp_path,
    fake: FakeFrigate,
) -> TestClient:
    """Собрать тестовый клиент с фиктивным вышестоящим сервисом."""
    local_settings = replace(
        settings,
        modules={
            **settings.modules,
            "camera": replace(
                settings.modules["camera"],
                profiles_path=tmp_path / ".profiles",
                outbox_path=tmp_path / "outbox",
            ),
        },
    )
    local_settings.modules["camera"].profiles_path.write_text(PROFILE_JSON, encoding="utf-8")
    local_settings.modules["camera"].outbox_path.mkdir()
    (local_settings.modules["camera"].outbox_path / "one.bin").write_bytes(b"x" * 100)

    app = create_app(local_settings)
    app.state.frigate = fake
    return TestClient(app)


def access_headers(client: TestClient) -> dict[str, str]:
    """Выполнить вход и вернуть заголовок Authorization."""
    response = client.post(
        "/api/mib/auth/login",
        json={"username": "tester", "password": TEST_PASSWORD},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_status_reports_all_sources(
    settings: AppSettings,
    tmp_path,
) -> None:
    """Статус объединяет профиль, статистику и кэшированный размер очереди."""
    client = make_client(settings, tmp_path, FakeFrigate())
    response = client.get("/api/mib/camera/status", headers=access_headers(client))

    assert response.status_code == 200
    body = response.json()
    assert body["profile"] == "disarmed"
    assert body["camera_online"] is True
    assert body["camera_fps"] == 5.1
    assert body["detection_enabled"] is False
    assert body["connection_quality"] == "excellent"
    assert body["reconnects_last_hour"] == 0
    assert body["review_queue_bytes"] == 100
    assert "server_time" in body


def test_status_marks_camera_offline(
    settings: AppSettings,
    tmp_path,
) -> None:
    """Недоступный вышестоящий сервис обозначает офлайн-камеру."""
    client = make_client(settings, tmp_path, FakeFrigate(stats_error=True))
    response = client.get("/api/mib/camera/status", headers=access_headers(client))

    assert response.status_code == 200
    assert response.json()["camera_online"] is False
    assert response.json()["camera_fps"] == 0.0


def test_events_are_sorted_filtered_and_signed(
    settings: AppSettings,
    tmp_path,
) -> None:
    """События отсортированы по времени, отфильтрованы по before и содержат медиа-токены."""
    fake = FakeFrigate()
    client = make_client(settings, tmp_path, fake)
    response = client.get(
        "/api/mib/camera/events",
        params={"limit": 10, "before": NOW - 50},
        headers=access_headers(client),
    )

    assert response.status_code == 200
    events = response.json()
    assert 0 < len(events) <= 10
    assert [event["time"] for event in events] == sorted(
        (event["time"] for event in events),
        reverse=True,
    )
    assert all(event["time"] < NOW - 50 for event in events)
    assert all("?token=" in event["snapshot_url"] for event in events)
    assert fake.requested_limits[0] <= settings.modules["camera"].max_events_limit


def test_event_limit_is_capped(settings: AppSettings, tmp_path) -> None:
    """Большой запрошенный limit ограничивается настроенным максимумом."""
    fake = FakeFrigate()
    fake.events = [
        {
            "id": f"event-{i}",
            "start_time": NOW - i,
            "label": "person",
            "has_clip": True,
            "has_snapshot": True,
            "data": {"score": 0.8},
        }
        for i in range(250)
    ]
    client = make_client(settings, tmp_path, fake)
    response = client.get(
        "/api/mib/camera/events",
        params={"limit": 500},
        headers=access_headers(client),
    )

    assert response.status_code == 200
    assert len(response.json()) == settings.modules["camera"].max_events_limit
    assert fake.requested_limits[0] == settings.modules["camera"].max_events_limit


def test_snapshot_accepts_media_token(settings: AppSettings, tmp_path) -> None:
    """Короткоживущий медиа-токен позволяет получить снимок."""
    client = make_client(settings, tmp_path, FakeFrigate())
    token = create_token(
        settings.core.hls_secret,
        "tester",
        MEDIA_TOKEN_TYPE,
        settings.core.hls_ttl,
    )

    response = client.get(f"/api/mib/camera/events/event-1/snapshot.jpg?token={token}")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == b"jpeg-bytes"


def test_snapshot_without_flag_is_missing(settings: AppSettings, tmp_path) -> None:
    """Событие без снимка возвращает 404."""
    client = make_client(settings, tmp_path, FakeFrigate())
    response = client.get(
        "/api/mib/camera/events/unknown/snapshot.jpg",
        headers=access_headers(client),
    )

    assert response.status_code == 404


def test_snapshot_older_than_retention_is_missing(
    settings: AppSettings,
    tmp_path,
) -> None:
    """Событие вне окна хранения возвращает 404."""
    fake = FakeFrigate()
    fake.events.append(
        {
            "id": "old-event",
            "start_time": NOW - 8 * 86400,
            "label": "person",
            "has_clip": True,
            "has_snapshot": True,
            "data": {"score": 0.8},
        }
    )
    client = make_client(settings, tmp_path, fake)
    response = client.get(
        "/api/mib/camera/events/old-event/snapshot.jpg",
        headers=access_headers(client),
    )

    assert response.status_code == 404


def test_clip_streams_with_range(settings: AppSettings, tmp_path) -> None:
    """Запрос Range передаётся выше и возвращается ответ 206."""
    fake = FakeFrigate()
    client = make_client(settings, tmp_path, fake)
    token = create_token(
        settings.core.hls_secret,
        "tester",
        MEDIA_TOKEN_TYPE,
        settings.core.hls_ttl,
    )

    response = client.get(
        f"/api/mib/camera/events/event-1/clip.mp4?token={token}",
        headers={"Range": "bytes=0-99"},
    )

    assert response.status_code == 206
    assert response.content == b"mp4-bytes"
    assert response.headers["content-range"] == "bytes 0-8/9"
    assert "content-length" not in response.headers
    assert fake.clip_ranges == ["bytes=0-99"]


def test_events_require_authentication(settings: AppSettings, tmp_path) -> None:
    """Эндпоинт событий отклоняет анонимные запросы."""
    client = make_client(settings, tmp_path, FakeFrigate())

    assert client.get("/api/mib/camera/events").status_code == 401
