"""Ограничитель частоты запросов со скользящим окном в памяти."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """Потокобезопасный ограничитель со скользящим окном и произвольным ключом."""

    def __init__(self) -> None:
        """Создать пустой ограничитель."""
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float) -> bool:
        """Разрешить запрос, если у ключа меньше ``limit`` недавних попаданий."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        """Забыть все учтённые попадания; в основном нужно в тестах."""
        with self._lock:
            self._hits.clear()
