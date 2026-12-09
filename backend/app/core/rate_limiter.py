"""Lightweight in-memory sliding-window rate limiter for authentication & sensitive endpoints."""

from collections import deque
import time
from typing import Deque, Dict, Tuple


class SlidingWindowRateLimiter:
    """Tracks timestamps per key over a sliding window to block brute-force bursts."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: Dict[str, Deque[float]] = {}

    def _prune(self, dq: Deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while dq and dq[0] <= cutoff:
            dq.popleft()

    def check_allowed(self, key: str) -> Tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        dq = self._attempts.get(key)
        if not dq:
            return True, 0
        self._prune(dq, now)
        if len(dq) >= self.max_attempts:
            retry_after = max(1, int(dq[0] + self.window_seconds - now))
            return False, retry_after
        return True, 0

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        dq = self._attempts.setdefault(key, deque())
        self._prune(dq, now)
        dq.append(now)

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)

    def clear_all(self) -> None:
        self._attempts.clear()
