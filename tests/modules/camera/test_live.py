"""Тесты выдачи HLS-токена и прокси live-потока."""

from collections.abc import AsyncIterator

import httpx
from fastapi.testclient import TestClient

from src.app import create_app
from src.core.auth import HLS_TOKEN_TYPE, create_token, decode_token
from src.settings import AppSettings
from tests.conftest import TEST_PASSWORD

MASTER_PLAYLIST = (
    "#EXTM3U\n"
    '#EXT-X-STREAM-INF:BANDWIDTH=192000,CODECS="hvc1.1.6.L153.B0",RESOLUTION=1280x720\n'
    "hls/playlist.m3u8?id=abc123\n"
)
MEDIA_PLAYLIST = (
    "#EXTM3U\n"
    "#EXT-X-TARGETDURATION:1\n"
    "#EXTINF:0.5,\n"
    "segment.ts?id=abc123&n=1\n"
    "#EXTINF:0.5,\n"
    "segment.ts?id=abc123&n=2\n"
    "#EXT-X-ENDLIST\n"
)


class FakeGo2RTC:
    """Детерминированная заглушка API go2rtc."""

    def __init__(
        self,
        broken: bool = False,
        empty: bool = False,
        no_stream_info: bool = False,
    ) -> None:
        """Подготовить плейлисты и журнал запросов."""
        self.broken = broken
        self.empty = empty
        self.no_stream_info = no_stream_info
        self.sources: list[str] = []
        self.playlist_ids: list[str] = []
        self.segment_params: list[dict[str, str | int]] = []

    async def get_master_playlist(self, src: str) -> str:
        """Вернуть мастер-плейлист с относительным URI."""
        if self.broken:
            raise httpx.ConnectError("go2rtc offline")
        self.sources.append(src)
        if self.empty:
            return ""
        return "#EXTM3U\n" if self.no_stream_info else MASTER_PLAYLIST

    async def get_media_playlist(self, params: dict[str, str]) -> str:
        """Вернуть медиа-плейлист с относительными URI сегментов."""
        if self.broken:
            raise httpx.ConnectError("go2rtc offline")
        self.playlist_ids.append(params["id"])
        return "" if self.empty else MEDIA_PLAYLIST

    async def stream_segment(
        self,
        params: dict[str, str | int],
    ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        """Вернуть фиктивный поток сегмента."""
        if self.broken:
            raise httpx.ConnectError("go2rtc offline")
        self.segment_params.append(params)

        async def body() -> AsyncIterator[bytes]:
            """Отдавать фиктивные байты сегмента."""
            yield b"ts-bytes"

        return 200, {"content-type": "video/mp2t"}, body()


def make_client(settings: AppSettings, fake: FakeGo2RTC) -> TestClient:
    """Собрать тестовый клиент с фиктивным go2rtc."""
    app = create_app(settings)
    app.state.go2rtc = fake
    return TestClient(app)


def access_headers(client: TestClient) -> dict[str, str]:
    """Выполнить вход и вернуть заголовок Authorization."""
    response = client.post(
        "/api/mib/auth/login",
        json={"username": "tester", "password": TEST_PASSWORD},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def hls_query(settings: AppSettings) -> dict[str, str]:
    """Вернуть query-параметры с коротким HLS-токеном."""
    token = create_token(settings.core.hls_secret, "tester", HLS_TOKEN_TYPE, settings.core.hls_ttl)
    return {"token": token}


def test_live_token_returns_short_token(settings: AppSettings) -> None:
    """Эндпоинт выдаёт HLS-токен с коротким сроком жизни."""
    client = make_client(settings, FakeGo2RTC())
    response = client.get("/api/mib/camera/live/token", headers=access_headers(client))

    assert response.status_code == 200
    body = response.json()
    assert body["expires_in"] == settings.core.hls_ttl
    assert decode_token(body["token"], settings.core.hls_secret, HLS_TOKEN_TYPE) == "tester"
    assert body["url"].startswith("/api/mib/camera/live/main.m3u8?token=")


def test_live_info_reserves_stream_and_returns_params(settings: AppSettings) -> None:
    """Информация о потоке бронирует сессию и отдаёт готовый URL плейлиста."""
    fake = FakeGo2RTC()
    client = make_client(settings, fake)
    query = hls_query(settings)
    response = client.get("/api/mib/camera/live/info", params=query)

    assert response.status_code == 200
    body = response.json()
    assert body["quality"] == "main"
    assert body["source"] == "camera1_main"
    assert body["codec"] == "hvc1.1.6.L153.B0"
    assert body["bitrate_bps"] == 192000
    assert body["width"] == 1280
    assert body["height"] == 720
    assert body["playlist_url"] == (
        f"/api/mib/camera/live/hls/playlist.m3u8?id=abc123&token={query['token']}"
    )
    assert body["expires_in"] == settings.core.hls_ttl
    assert fake.sources == ["camera1_main"]


def test_live_info_can_reserve_sub_stream(settings: AppSettings) -> None:
    """Информация поддерживает экономный поток по параметру качества."""
    fake = FakeGo2RTC()
    client = make_client(settings, fake)
    response = client.get(
        "/api/mib/camera/live/info",
        params={"quality": "sub", **hls_query(settings)},
    )

    assert response.status_code == 200
    assert response.json()["source"] == "camera1_sub"
    assert fake.sources == ["camera1_sub"]


def test_live_info_without_stream_returns_503(settings: AppSettings) -> None:
    """Если потока нет, параметров тоже нет."""
    for fake in (FakeGo2RTC(broken=True), FakeGo2RTC(empty=True), FakeGo2RTC(no_stream_info=True)):
        client = make_client(settings, fake)
        response = client.get("/api/mib/camera/live/info", params=hls_query(settings))
        assert response.status_code == 503
        assert response.json() == {"detail": "Live stream unavailable"}


def test_live_info_requires_token(settings: AppSettings) -> None:
    """Информация о потоке не отдаётся без токена."""
    client = make_client(settings, FakeGo2RTC())
    assert client.get("/api/mib/camera/live/info").status_code == 401


def test_master_playlist_is_rewritten(settings: AppSettings) -> None:
    """Относительный URI мастер-плейлиста заменяется на наш маршрут."""
    fake = FakeGo2RTC()
    client = make_client(settings, fake)
    query = hls_query(settings)
    response = client.get("/api/mib/camera/live/main.m3u8", params=query)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert (
        f"/api/mib/camera/live/hls/playlist.m3u8?id=abc123&token={query['token']}"
        in response.text
    )
    assert fake.sources == ["camera1_main"]


def test_sub_playlist_uses_economical_source(settings: AppSettings) -> None:
    """Экономный режим запрашивает субпоток."""
    fake = FakeGo2RTC()
    client = make_client(settings, fake)
    response = client.get("/api/mib/camera/live/sub.m3u8", params=hls_query(settings))

    assert response.status_code == 200
    assert fake.sources == ["camera1_sub"]


def test_media_playlist_segments_are_rewritten(settings: AppSettings) -> None:
    """URI сегментов заменяются на маршрут нашего сервиса."""
    fake = FakeGo2RTC()
    client = make_client(settings, fake)
    query = hls_query(settings)
    response = client.get(
        "/api/mib/camera/live/hls/playlist.m3u8",
        params={"id": "abc123", **query},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert (
        f"/api/mib/camera/live/hls/segment.ts?id=abc123&n=1&token={query['token']}"
        in response.text
    )
    assert (
        f"/api/mib/camera/live/hls/segment.ts?id=abc123&n=2&token={query['token']}"
        in response.text
    )
    assert fake.playlist_ids == ["abc123"]


def test_segment_is_proxied(settings: AppSettings) -> None:
    """Сегмент отдаётся потоком с нужным типом контента."""
    fake = FakeGo2RTC()
    client = make_client(settings, fake)
    response = client.get(
        "/api/mib/camera/live/hls/segment.ts",
        params={"id": "abc123", "n": 1, **hls_query(settings)},
    )

    assert response.status_code == 200
    assert response.content == b"ts-bytes"
    assert response.headers["content-type"] == "video/mp2t"
    assert response.headers["cache-control"] == "no-store"
    assert fake.segment_params == [{"id": "abc123", "n": 1}]


def test_live_requires_token(settings: AppSettings) -> None:
    """Live-плейлист отклоняет запрос без токена."""
    client = make_client(settings, FakeGo2RTC())

    assert client.get("/api/mib/camera/live/main.m3u8").status_code == 401


def test_hls_token_cannot_access_api(settings: AppSettings) -> None:
    """HLS-токен не подходит для защищённых API-маршрутов."""
    client = make_client(settings, FakeGo2RTC())
    token = create_token(settings.core.hls_secret, "tester", HLS_TOKEN_TYPE, settings.core.hls_ttl)

    assert (
        client.get(
            "/api/mib/camera/events",
            headers={"Authorization": f"Bearer {token}"},
        ).status_code
        == 401
    )


def test_unavailable_upstream_returns_503(settings: AppSettings) -> None:
    """Недоступный go2rtc даёт понятный 503 вместо вечного спиннера."""
    client = make_client(settings, FakeGo2RTC(broken=True))
    response = client.get("/api/mib/camera/live/main.m3u8", params=hls_query(settings))

    assert response.status_code == 503
    assert response.json() == {"detail": "Live stream unavailable"}


def test_empty_playlists_return_503(settings: AppSettings) -> None:
    """Пустой плейлист go2rtc означает недоступный поток."""
    client = make_client(settings, FakeGo2RTC(empty=True))
    query = hls_query(settings)

    assert client.get("/api/mib/camera/live/main.m3u8", params=query).status_code == 503
    assert (
        client.get(
            "/api/mib/camera/live/hls/playlist.m3u8",
            params={"id": "abc123", **query},
        ).status_code
        == 503
    )


def test_go2rtc_requests_use_api_paths(settings: AppSettings) -> None:
    """Медиа-плейлист и сегмент запрашиваются по путям /api/hls/."""
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Записать путь и вернуть плейлист или байты сегмента."""
        requested.append(request.url.path)
        if request.url.path.endswith("playlist.m3u8"):
            return httpx.Response(200, text=MEDIA_PLAYLIST)
        return httpx.Response(200, content=b"ts-bytes", headers={"content-type": "video/mp2t"})

    app = create_app(settings)
    app.state.http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = TestClient(app)
    query = {"id": "abc123", **hls_query(settings)}

    assert client.get("/api/mib/camera/live/hls/playlist.m3u8", params=query).status_code == 200
    assert (
        client.get("/api/mib/camera/live/hls/segment.ts", params={**query, "n": 1}).status_code
        == 200
    )
    assert requested == ["/api/hls/playlist.m3u8", "/api/hls/segment.ts"]
