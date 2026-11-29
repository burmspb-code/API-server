"""Общий HTTP-клиент и жизненный цикл приложения."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Создать общий HTTP-клиент и закрыть его при завершении работы."""
    client = httpx.AsyncClient()
    app.state.http_client = client
    yield
    await client.aclose()
