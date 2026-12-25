"""Counts requests in Redis, so that all processes share one limit.

If Redis stops, each process counts alone and allows only its share.
See docs/adr/0024-shared-limits.md.
"""

import hmac
import logging
import time
from threading import Lock

from flask import Flask
from limits.storage import MemoryStorage, Storage, storage_from_string
from prometheus_client import Counter
from redis import RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry


logger = logging.getLogger(__name__)

# A person should not wait for a counter.
TIMEOUT = 0.25
# How long Redis is left alone after it did not answer.
PAUSE = 5


class SharedStorage(Storage):
    """
    Redis, with a stricter count in memory behind it.

    Every process also notes its own requests, and what Redis said last.
    Without Redis it counts each request once for every process, so
    together they allow at most the limit.
    """

    STORAGE_SCHEME = ["shared"]

    def __init__(
        self,
        uri: str | None = None,
        wrap_exceptions: bool = False,
        *,
        redis_url: str,
        processes: int,
        secret: str,
        outages: Counter | None = None,
        **_,
    ) -> None:
        super().__init__(uri, wrap_exceptions)
        self._redis = storage_from_string(
            redis_url,
            socket_timeout=TIMEOUT,
            socket_connect_timeout=TIMEOUT,
            # The library would try for seconds.
            retry=Retry(NoBackoff(), 0),
        )
        self._processes = processes
        self._secret = secret.encode()
        self._outages = outages
        # What this process has let count.
        self._own = MemoryStorage()
        # The part of it that Redis does not know yet.
        self._owed = MemoryStorage()
        # What Redis said last.
        self._seen = MemoryStorage()
        self._lock = Lock()
        self._try_again_at = 0.0

    @property
    def base_exceptions(self) -> type[Exception]:
        return RedisError

    def incr(self, key: str, expiry: int, amount: int = 1) -> int:
        key = self._hide(key)

        if self._is_open():
            with self._lock:
                earlier = self._own.get(key)
                owed = self._owed.get(key)
                self._owed.clear(key)

            try:
                count = self._redis.incr(key, expiry, amount + owed)
            except RedisError as error:
                self._close(error)

                if owed:
                    with self._lock:
                        self._owed.incr(key, expiry, owed)
            else:
                with self._lock:
                    self._own.incr(key, expiry, amount)
                    self._seen.clear(key)
                    self._seen.incr(key, expiry, count)

                # Redis may have been wiped, so it never counts less.
                return max(count, earlier + amount)

        with self._lock:
            self._own.incr(key, expiry, amount)
            self._owed.incr(key, expiry, amount)

            return self._count_alone(key)

    def get(self, key: str) -> int:
        key = self._hide(key)

        if self._is_open():
            try:
                count = self._redis.get(key) + self._owed.get(key)
                return max(count, self._own.get(key))
            except RedisError as error:
                self._close(error)

        return self._count_alone(key)

    def get_expiry(self, key: str) -> float:
        key = self._hide(key)

        if self._is_open():
            try:
                return self._redis.get_expiry(key)
            except RedisError as error:
                self._close(error)

        return self._own.get_expiry(key)

    def check(self) -> bool:
        return self._redis.check()

    def reset(self) -> int | None:
        for memory in (self._own, self._owed, self._seen):
            memory.reset()

        return self._redis.reset()

    def clear(self, key: str) -> None:
        key = self._hide(key)

        for storage in (self._own, self._owed, self._seen, self._redis):
            storage.clear(key)

    def _count_alone(self, key: str) -> int:
        """Assume that every process got as many requests as this one."""

        return max(
            self._own.get(key) * self._processes,
            self._seen.get(key) + self._owed.get(key) * self._processes,
        )

    def _hide(self, key: str) -> str:
        """The key has the IP address of a guest, which nobody needs."""

        return hmac.new(self._secret, key.encode(), "sha256").hexdigest()

    def _is_open(self) -> bool:
        return time.monotonic() >= self._try_again_at

    def _close(self, error: RedisError) -> None:
        self._try_again_at = time.monotonic() + PAUSE
        logger.error(
            "Redis can't count requests. This process counts alone.",
            extra={"fields": {"error": type(error).__name__}},
        )

        if self._outages is not None:
            self._outages.inc()


def set_up_limits(app: Flask) -> None:
    """Choose where requests are counted, before the limiter starts."""

    if not app.config.get("REDIS_URL"):
        app.config["RATELIMIT_STORAGE_URI"] = "memory://"
        return

    outages = Counter(
        "instead_rate_limit_outages",
        "Times this process had to count requests without Redis.",
        registry=app.extensions["metrics"].registry,
    )
    app.config["RATELIMIT_STORAGE_URI"] = "shared://"
    app.config["RATELIMIT_STORAGE_OPTIONS"] = {
        "redis_url": app.config["REDIS_URL"],
        "processes": app.config.get("WEB_CONCURRENCY", 1),
        "secret": app.config["SECRET_KEY"],
        "outages": outages,
    }
