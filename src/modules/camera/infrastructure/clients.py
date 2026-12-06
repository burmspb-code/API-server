"""Асинхронный HTTP-клиент данных камеры."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx

from src.modules.camera.config import CameraSettings

# content-length намеренно не пробрасывается: при потоковой передаче число
# отданных байтов может не совпасть с заголовком источника, и uvicorn ответит 500.
STREAM_HEADERS = ("content-type", "content-range", "accept-ranges")


class FrigateClient:
    """Небольшая асинхронная обёртка над вышестоящим HTTP API."""

    def __init__(self, client: httpx.AsyncClient, settings: CameraSettings) -> None:
        """Сохранить общий HTTP-клиент и настройки сервиса."""
        self._client = client
        self._settings = settings

    async def get_stats(self) -> dict:
        """Вернуть статистику камеры из вышестоящего API."""
        response = await self._client.get(
            f"{self._settings.frigate_base_url}/api/stats",
            timeout=self._settings.frigate_timeout,
        )
        response.raise_for_status()
        return response.json()

    async def get_events(self, limit: int) -> list[dict]:
        """Вернуть последние события person из вышестоящего API."""
        response = await self._client.get(
            f"{self._settings.frigate_base_url}/api/events",
            params={"label": "person", "limit": limit},
            timeout=self._settings.frigate_timeout,
        )
        response.raise_for_status()
        return response.json()

    async def get_event(self, event_id: str) -> dict:
        """Вернуть метаданные одного события."""
        response = await self._client.get(
            f"{self._settings.frigate_base_url}/api/events/{event_id}",
            timeout=self._settings.frigate_timeout,
        )
        response.raise_for_status()
        return response.json()

    async def get_snapshot(self, event_id: str) -> bytes:
        """Вернуть байты снимка без декодирования и перекодирования."""
        response = await self._client.get(
            f"{self._settings.frigate_base_url}/api/events/{event_id}/snapshot.jpg",
            timeout=self._settings.frigate_timeout,
        )
        response.raise_for_status()
        return response.content

    async def stream_clip(
        self,
        event_id: str,
        range_header: str | None,
    ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        """Открыть поток клипа и вернуть статус, заголовки и итератор байтов."""
        headers = {"Range": range_header} if range_header else {}
        request = self._client.build_request(
            "GET",
            f"{self._settings.frigate_base_url}/api/events/{event_id}/clip.mp4",
            headers=headers,
            timeout=self._settings.frigate_timeout,
        )
        response = await self._client.send(request, stream=True)
        response_headers = {
            name: response.headers[name]
            for name in STREAM_HEADERS
            if name in response.headers
        }

        async def body() -> AsyncIterator[bytes]:
            """Отдавать байты вышестоящего ответа и закрыть его по завершении."""
            try:
                async for chunk in response.aiter_bytes():
                    yield chunk
            finally:
                await response.aclose()

        return response.status_code, response_headers, body()


class Go2RTCClient:
    """Асинхронная обёртка над API go2rtc для HLS."""

    def __init__(self, client: httpx.AsyncClient, settings: CameraSettings) -> None:
        """Сохранить общий HTTP-клиент и настройки сервиса."""
        self._client = client
        self._settings = settings

    def _timeout(self) -> httpx.Timeout:
        """Вернуть таймауты go2rtc с увеличенным чтением для HLS."""
        return httpx.Timeout(
            connect=self._settings.go2rtc_timeout,
            read=self._settings.hls_read_timeout,
            write=self._settings.go2rtc_timeout,
            pool=self._settings.go2rtc_timeout,
        )

    async def get_master_playlist(self, src: str) -> str:
        """Вернуть мастер-плейлист указанного потока."""
        response = await self._client.get(
            f"{self._settings.go2rtc_base_url}/api/stream.m3u8",
            params={"src": src},
            timeout=self._timeout(),
        )
        response.raise_for_status()
        return response.text

    async def get_media_playlist(self, params: dict[str, str]) -> str:
        """Вернуть медиа-плейлист по идентификатору потока."""
        response = await self._client.get(
            f"{self._settings.go2rtc_base_url}/api/hls/playlist.m3u8",
            params=params,
            timeout=self._timeout(),
        )
        response.raise_for_status()
        return response.text

    async def stream_segment(
        self,
        params: dict[str, str | int],
    ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        """Открыть поток сегмента и вернуть статус, заголовки и итератор байтов."""
        request = self._client.build_request(
            "GET",
            f"{self._settings.go2rtc_base_url}/api/hls/segment.ts",
            params=params,
            timeout=self._timeout(),
        )
        response = await self._client.send(request, stream=True)
        response_headers = {
            name: response.headers[name]
            for name in STREAM_HEADERS
            if name in response.headers
        }

        async def body() -> AsyncIterator[bytes]:
            """Отдавать байты сегмента и закрыть ответ по завершении."""
            try:
                async for chunk in response.aiter_bytes():
                    yield chunk
            finally:
                await response.aclose()

        return response.status_code, response_headers, body()
