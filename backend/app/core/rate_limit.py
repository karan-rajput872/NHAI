"""Lightweight in-memory sliding-window rate limiter for sensitive endpoints (Phase K)."""

from __future__ import annotations

from collections import defaultdict, deque
import threading
import time

from fastapi import Request

from app.core.config import Settings


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by client IP and route bucket."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, *, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


auth_rate_limiter = SlidingWindowRateLimiter()


def resolve_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP safely; only trust X-Forwarded-For when explicitly enabled."""
    if settings.trust_proxy_headers:
        xff = request.headers.get("x-forwarded-for", "").strip()
        if xff:
            return xff.split(",")[0].strip() or "unknown"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"
