"""Асинхронный HTTP-клиент данных камеры."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx

from src.config import Settings

CLIP_HEADERS = ("content-type", "content-range", "content-length", "accept-ranges")


class FrigateClient:
    """Небольшая асинхронная обёртка над вышестоящим HTTP API."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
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
        )
        response = await self._client.send(
            request,
            stream=True,
            timeout=self._settings.frigate_timeout,
        )
        response_headers = {
            name: response.headers[name]
            for name in CLIP_HEADERS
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
