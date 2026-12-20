"""In-memory SLI/SLO metrics collector with percentile latency (Week 11)."""

from __future__ import annotations

import math
import threading
from collections import Counter, defaultdict
from dataclasses import dataclass


def _percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 3)
    k = (len(sorted_values) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_values[int(k)], 3)
    d0 = sorted_values[f] * (c - k)
    d1 = sorted_values[c] * (k - f)
    return round(d0 + d1, 3)


@dataclass
class MetricsSnapshot:
    total_requests: int
    successful_requests: int
    server_errors: int
    client_errors: int
    availability_ratio: float
    latency_ms_p50: float
    latency_ms_p95: float
    latency_ms_p99: float
    status_counts: dict[str, int]
    route_counts: dict[str, int]
    conflict_count: int
    idempotent_replay_count: int

    def to_dict(self) -> dict:
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "server_errors": self.server_errors,
            "client_errors": self.client_errors,
            "availability_ratio": round(self.availability_ratio, 5),
            "latency_ms": {
                "p50": self.latency_ms_p50,
                "p95": self.latency_ms_p95,
                "p99": self.latency_ms_p99,
            },
            "status_counts": self.status_counts,
            "route_counts": self.route_counts,
            "domain_events": {
                "reservation_conflicts": self.conflict_count,
                "idempotent_replays": self.idempotent_replay_count,
            },
        }


class MetricsRegistry:
    """Thread-safe metrics store for local observability and benchmarking."""

    def __init__(self, max_samples: int = 5000) -> None:
        self._lock = threading.Lock()
        self._max_samples = max_samples
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._total = 0
            self._success = 0
            self._server_errors = 0
            self._client_errors = 0
            self._latencies: list[float] = []
            self._status_counts: Counter[str] = Counter()
            self._route_counts: Counter[str] = Counter()
            self._domain_events: defaultdict[str, int] = defaultdict(int)

    def record_request(self, route: str, status_code: int, latency_ms: float) -> None:
        with self._lock:
            self._total += 1
            if status_code >= 500:
                self._server_errors += 1
            elif status_code >= 400:
                self._client_errors += 1
                self._success += 1  # Expected domain/client rejections count as healthy service responses
            else:
                self._success += 1

            self._status_counts[str(status_code)] += 1
            self._route_counts[route] += 1
            self._latencies.append(latency_ms)
            if len(self._latencies) > self._max_samples:
                self._latencies.pop(0)

    def record_event(self, name: str) -> None:
        with self._lock:
            self._domain_events[name] += 1

    def snapshot(self) -> MetricsSnapshot:
        with self._lock:
            lat_sorted = sorted(self._latencies)
            availability = (self._success / self._total) if self._total else 1.0
            return MetricsSnapshot(
                total_requests=self._total,
                successful_requests=self._success,
                server_errors=self._server_errors,
                client_errors=self._client_errors,
                availability_ratio=availability,
                latency_ms_p50=_percentile(lat_sorted, 50),
                latency_ms_p95=_percentile(lat_sorted, 95),
                latency_ms_p99=_percentile(lat_sorted, 99),
                status_counts=dict(self._status_counts),
                route_counts=dict(self._route_counts),
                conflict_count=self._domain_events["reservation_conflicts"],
                idempotent_replay_count=self._domain_events["idempotent_replays"],
            )
