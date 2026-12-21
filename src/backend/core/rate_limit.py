"""A small in-memory rate limiter: at most `limit` hits per key in a sliding window.

Kept in the app process, so it resets on restart and is per process. That fits
one server running one uvicorn process (docs/deploy-aws.md). More processes or
more servers would need a shared store such as Redis. See decision 0028.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Request

# Forget idle keys once this many are tracked, so a flood of addresses cannot
# grow memory without bound.
MAX_KEYS = 10_000


class RateLimiter:
    def __init__(self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window_s = window_s
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()  # sync endpoints run in a thread pool

    @property
    def enabled(self) -> bool:
        return self.limit > 0

    def hit(self, key: str) -> float | None:
        """Record one hit. Returns None if allowed, else seconds until the next one is."""
        if not self.enabled:
            return None
        now = self._clock()
        with self._lock:
            if len(self._hits) >= MAX_KEYS and key not in self._hits:
                self._prune(now)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window_s:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(hits[0] + self.window_s - now, 1.0)
            hits.append(now)
            return None

    def _prune(self, now: float) -> None:
        for key in [k for k, h in self._hits.items() if not h or h[-1] <= now - self.window_s]:
            del self._hits[key]
        if len(self._hits) >= MAX_KEYS:  # all busy: drop the oldest half
            for key in list(self._hits)[: MAX_KEYS // 2]:
                del self._hits[key]


def client_key(request: Request) -> str:
    """The caller's address. Behind Caddy this is the visitor's, not Caddy's, because
    uvicorn is told to trust Caddy's X-Forwarded-For (FORWARDED_ALLOW_IPS in
    docker/compose.prod.yml)."""
    return request.client.host if request.client else "unknown"
