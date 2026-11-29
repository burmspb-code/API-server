"""In-memory sliding-window rate limiter."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """Thread-safe sliding-window limiter keyed by an arbitrary string."""

    def __init__(self) -> None:
        """Create an empty limiter."""
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float) -> bool:
        """Allow a request when its key has fewer than ``limit`` recent hits."""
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
        """Forget all recorded hits, mainly useful in tests."""
        with self._lock:
            self._hits.clear()
