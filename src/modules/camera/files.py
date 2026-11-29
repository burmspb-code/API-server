"""Чтение локальных файлов состояния профиля и размера очереди."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

QueueCache = dict[str, tuple[float, int]]


def read_profile(path: Path) -> tuple[str, float]:
    """Вернуть активный профиль и момент его активации."""
    data = json.loads(path.read_text(encoding="utf-8"))
    active = str(data["active"])
    changed_at = float(data["last_activated"][active])
    return active, changed_at


def directory_size(path: Path) -> int:
    """Суммировать размеры обычных файлов в каталоге."""
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return total


def cached_queue_size(path: Path, cache: QueueCache, ttl: float) -> int:
    """Вернуть размер outbox, обновляя его не чаще раза в TTL секунд."""
    now = time.monotonic()
    cached = cache.get("queue")
    if cached is not None and now - cached[0] < ttl:
        return cached[1]
    size = directory_size(path)
    cache["queue"] = (now, size)
    return size
