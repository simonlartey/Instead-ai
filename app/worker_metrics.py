"""Numbers about the work of one worker, for whoever looks after it.

Labels hold only fixed words, never who or what a piece of work is about.
"""

import time

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    start_http_server,
)


JOB_SECONDS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)


class WorkerMetrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self._jobs = Counter(
            "instead_worker_jobs",
            "Pieces of work that ended, by kind and result.",
            ("kind", "result"),
            registry=self.registry,
        )
        self._seconds = Histogram(
            "instead_worker_job_seconds",
            "Time of one piece of work.",
            ("kind",),
            buckets=JOB_SECONDS,
            registry=self.registry,
        )
        self._last = Gauge(
            "instead_worker_last_success_timestamp_seconds",
            "When a piece of work last went well.",
            registry=self.registry,
        )
        self._outages = Counter(
            "instead_worker_outages",
            "Times the worker had to wait for the database or Redis.",
            registry=self.registry,
        )

    def record(
        self, kind: str, seconds: float, done: int = 1, failed: int = 0
    ) -> None:
        """Count work that took this long together."""

        self._seconds.labels(kind).observe(seconds)

        if done:
            self._jobs.labels(kind, "done").inc(done)
            self._last.set(time.time())

        if failed:
            self._jobs.labels(kind, "failed").inc(failed)

    def record_outage(self) -> None:
        self._outages.inc()

    def show(self) -> str:
        return generate_latest(self.registry).decode()

    def serve(self, port: int, address: str = "0.0.0.0") -> int:
        """Answer /metrics beside the work, and return the port."""

        server, _ = start_http_server(
            port, addr=address, registry=self.registry
        )

        return server.server_port
