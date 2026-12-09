"""API performance instrumentation: collect real latency, error rates, p95, and endpoint metrics."""
from collections import deque
from datetime import datetime, timezone
import threading
import time


class PerformanceMetrics:
    """Thread-safe in-memory rolling performance metrics collector."""

    def __init__(self, max_samples: int = 2000):
        self.lock = threading.Lock()
        self.max_samples = max_samples
        self.latencies_ms = deque(maxlen=max_samples)
        self.total_requests = 0
        self.total_errors = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.status_codes: dict[int, int] = {}
        self.endpoints: dict[str, dict] = {}
        self.start_time = datetime.now(timezone.utc).isoformat()

    def record_request(self, duration_ms: float, status_code: int, endpoint: str | None = None):
        with self.lock:
            self.total_requests += 1
            self.latencies_ms.append(duration_ms)
            self.status_codes[status_code] = self.status_codes.get(status_code, 0) + 1

            if status_code >= 400:
                self.total_errors += 1
                self.failed_requests += 1
            else:
                self.successful_requests += 1

            if endpoint:
                # Strip query parameters for grouped endpoint path
                clean_path = endpoint.split("?")[0]
                if clean_path not in self.endpoints:
                    self.endpoints[clean_path] = {
                        "count": 0,
                        "errors": 0,
                        "success": 0,
                        "latencies": deque(maxlen=200),
                    }
                ep = self.endpoints[clean_path]
                ep["count"] += 1
                ep["latencies"].append(duration_ms)
                if status_code >= 400:
                    ep["errors"] += 1
                else:
                    ep["success"] += 1

    def get_summary(self) -> dict:
        with self.lock:
            if not self.latencies_ms:
                return {
                    "server_start_time": self.start_time,
                    "total_requests": self.total_requests,
                    "total_errors": self.total_errors,
                    "successful_requests": self.successful_requests,
                    "failed_requests": self.failed_requests,
                    "error_rate": 0.0,
                    "average_response_time_ms": 0.0,
                    "p95_response_time_ms": 0.0,
                    "min_response_time_ms": 0.0,
                    "max_response_time_ms": 0.0,
                    "status_codes": dict(self.status_codes),
                    "endpoints": {},
                }

            sorted_latencies = sorted(self.latencies_ms)
            n = len(sorted_latencies)
            p95_idx = int(n * 0.95)
            if p95_idx >= n:
                p95_idx = n - 1
            p95 = sorted_latencies[p95_idx]

            avg = sum(sorted_latencies) / n
            error_rate = (self.total_errors / self.total_requests * 100.0) if self.total_requests > 0 else 0.0

            endpoint_summary = {}
            for ep_name, ep_data in self.endpoints.items():
                ep_lats = sorted(ep_data["latencies"]) if ep_data["latencies"] else [0.0]
                ep_count = ep_data["count"]
                ep_avg = sum(ep_lats) / len(ep_lats)
                ep_p95_idx = int(len(ep_lats) * 0.95)
                if ep_p95_idx >= len(ep_lats):
                    ep_p95_idx = len(ep_lats) - 1
                ep_p95 = ep_lats[ep_p95_idx]
                ep_err_rate = (ep_data["errors"] / ep_count * 100.0) if ep_count > 0 else 0.0

                endpoint_summary[ep_name] = {
                    "count": ep_count,
                    "success": ep_data["success"],
                    "errors": ep_data["errors"],
                    "error_rate": round(ep_err_rate, 2),
                    "avg_ms": round(ep_avg, 2),
                    "p95_ms": round(ep_p95, 2),
                }

            return {
                "server_start_time": self.start_time,
                "total_requests": self.total_requests,
                "total_errors": self.total_errors,
                "successful_requests": self.successful_requests,
                "failed_requests": self.failed_requests,
                "error_rate": round(error_rate, 2),
                "average_response_time_ms": round(avg, 2),
                "p95_response_time_ms": round(p95, 2),
                "min_response_time_ms": round(min(sorted_latencies), 2),
                "max_response_time_ms": round(max(sorted_latencies), 2),
                "status_codes": dict(self.status_codes),
                "endpoints": endpoint_summary,
            }


metrics_collector = PerformanceMetrics()
