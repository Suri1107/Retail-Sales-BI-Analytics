"""In-memory rolling API latency and error telemetry for System Health monitoring."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import threading
from typing import Any, Deque, Dict, List


class RuntimeMetricsCollector:
    """Thread-safe bounded ring buffer tracking real FastAPI request latency and status codes."""

    def __init__(self, max_samples: int = 500, max_errors: int = 50) -> None:
        self._lock = threading.Lock()
        self._latencies: Deque[float] = deque(maxlen=max_samples)
        self._recent_errors: Deque[Dict[str, Any]] = deque(maxlen=max_errors)
        self._total_requests: int = 0
        self._status_4xx: int = 0
        self._status_5xx: int = 0
        self._started_at: str = datetime.now(timezone.utc).isoformat()

    def record(self, method: str, path: str, status_code: int, latency_ms: float, request_id: str) -> None:
        with self._lock:
            self._total_requests += 1
            self._latencies.append(float(latency_ms))
            if 400 <= status_code < 500:
                self._status_4xx += 1
            elif status_code >= 500:
                self._status_5xx += 1

            if status_code >= 400:
                self._recent_errors.appendleft(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "method": method,
                        "path": path,
                        "status_code": status_code,
                        "latency_ms": round(float(latency_ms), 2),
                        "request_id": request_id,
                    }
                )

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            lats = sorted(self._latencies)
            count = len(lats)
            avg_ms = round(sum(lats) / count, 2) if count else 0.0
            p95_idx = min(count - 1, max(0, int(round(0.95 * (count - 1))))) if count else 0
            p95_ms = round(lats[p95_idx], 2) if count else 0.0
            max_ms = round(lats[-1], 2) if count else 0.0
            return {
                "started_at": self._started_at,
                "total_requests": self._total_requests,
                "sampled_requests": count,
                "avg_latency_ms": avg_ms,
                "p95_latency_ms": p95_ms,
                "max_latency_ms": max_ms,
                "error_4xx_count": self._status_4xx,
                "error_5xx_count": self._status_5xx,
                "recent_errors": list(self._recent_errors)[:20],
            }


runtime_metrics = RuntimeMetricsCollector()
