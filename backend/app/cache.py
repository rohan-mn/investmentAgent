import asyncio
import time
from dataclasses import dataclass
from typing import Generic, TypeVar


T = TypeVar("T")


@dataclass
class _CacheEntry(Generic[T]):
    expires_at: float
    value: T


class AsyncTTLCache(Generic[T]):
    """Small dependency-free in-process TTL cache.

    Replace with Redis when running multiple API workers or replicas.
    """

    def __init__(self, ttl_seconds: int = 900, max_items: int = 512) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: dict[str, _CacheEntry[T]] = {}
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> T | None:
        if self.ttl_seconds <= 0:
            return None
        now = time.monotonic()
        async with self._lock:
            entry = self._items.get(key)
            if entry is None:
                return None
            if entry.expires_at <= now:
                self._items.pop(key, None)
                return None
            return entry.value

    async def set(self, key: str, value: T) -> None:
        if self.ttl_seconds <= 0:
            return
        async with self._lock:
            if len(self._items) >= self.max_items:
                oldest_key = min(
                    self._items,
                    key=lambda item_key: self._items[item_key].expires_at,
                )
                self._items.pop(oldest_key, None)
            self._items[key] = _CacheEntry(
                expires_at=time.monotonic() + self.ttl_seconds,
                value=value,
            )

    async def clear(self) -> None:
        async with self._lock:
            self._items.clear()
