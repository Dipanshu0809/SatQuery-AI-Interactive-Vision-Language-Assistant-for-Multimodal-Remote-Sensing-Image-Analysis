"""
Minimal in-memory TTL cache for external API responses (fires, weather,
imagery metadata). Not distributed/persistent — fine for a single-process
demo/portfolio deployment. Swap for Redis if this ever needs to scale
across workers.
"""

import logging
import time
from dataclasses import dataclass
from typing import Any, Callable

logger = logging.getLogger("satquery.cache")


@dataclass
class _Entry:
    value: Any
    expires_at: float
    fetched_at: float


class TTLCache:
    def __init__(self):
        self._store: dict[str, _Entry] = {}

    def get(self, key: str) -> tuple[Any, float] | None:
        entry = self._store.get(key)
        if not entry:
            return None
        if time.time() > entry.expires_at:
            return None
        return entry.value, entry.fetched_at

    def set(self, key: str, value: Any, ttl_seconds: int):
        now = time.time()
        self._store[key] = _Entry(value=value, expires_at=now + ttl_seconds, fetched_at=now)

    async def get_or_fetch(self, key: str, ttl_seconds: int, fetch_fn: Callable):
        cached = self.get(key)
        if cached is not None:
            value, fetched_at = cached
            return value, fetched_at, True
        try:
            value = await fetch_fn()
            self.set(key, value, ttl_seconds)
            return value, time.time(), False
        except Exception as exc:
            # If the upstream API briefly fails, serve the last-known-good real response if we have one.
            stale = self._store.get(key)
            if stale is not None:
                logger.warning("Upstream fetch failed for %s (%s); serving stale cached response", key, exc)
                return stale.value, stale.fetched_at, True
            raise


cache = TTLCache()
