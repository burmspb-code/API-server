"""Логика отбора событий камеры по времени хранения."""

from __future__ import annotations

from datetime import datetime


def is_stale(event: dict, retention_days: int) -> bool:
    """Вернуть True, если событие старше окна хранения."""
    started = float(event.get("start_time", 0.0))
    cutoff = datetime.now().astimezone().timestamp() - retention_days * 86400
    return started < cutoff
