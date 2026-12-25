"""One limit for all processes, also when Redis stops."""

import os
import threading
import time
from uuid import uuid4

import pytest
import redis
from limits import parse
from limits.strategies import FixedWindowRateLimiter

from app import create_app, rate_limits
from app.extensions import db, limiter
from app.rate_limits import SharedStorage
from app.startup import StartupError
from tests.conftest import TestConfig
from tests.test_metrics import TOKEN, find


REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:56379/1")
# Nothing listens there.
STOPPED = "redis://127.0.0.1:1/0"
LIMIT = parse("10 per minute")


class Process:
    """What one process of the web app counts."""

    def __init__(self, processes, secret="one secret"):
        self.storage = SharedStorage(
            redis_url=REDIS_URL, processes=processes, secret=secret
        )
        self.strategy = FixedWindowRateLimiter(self.storage)

    def ask(self, who, times):
        """Return how many of these requests are allowed."""

        return sum(self.strategy.hit(LIMIT, who) for _ in range(times))

    def lose_redis(self):
        self.working = self.storage._redis
        self.storage._redis = SharedStorage(
            redis_url=STOPPED, processes=1, secret="x"
        )._redis

    def find_redis(self):
        self.storage._redis = self.working
        self.storage._try_again_at = 0


@pytest.fixture()
def who():
    # Never the same twice, so nothing has to be deleted.
    return f"person {uuid4()}"


def test_processes_share_a_limit(who):
    one, two = Process(2), Process(2)

    assert one.ask(who, 6) == 6
    assert two.ask(who, 6) == 4
    assert one.ask(who, 1) == 0
    assert two.ask(f"{who} else", 1) == 1


def test_many_requests_at_once(who):
    processes = [Process(4) for _ in range(4)]
    allowed = []
    threads = [
        threading.Thread(
            target=lambda process=process: allowed.append(process.ask(who, 5))
        )
        for process in processes
        for _ in range(4)
    ]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sum(allowed) == 10


def test_without_redis_they_never_allow_more(who):
    processes = [Process(3) for _ in range(3)]

    for process in processes:
        process.lose_redis()

    # Each one may use a third of the limit.
    assert [process.ask(who, 10) for process in processes] == [3, 3, 3]


@pytest.mark.parametrize("before", ((4, 3, 2), (3, 3, 3), (3, 4, 3)))
def test_what_was_used_before_the_outage_counts(who, before):
    processes = [Process(3) for _ in range(3)]
    allowed = sum(
        process.ask(who, times)
        for process, times in zip(processes, before, strict=True)
    )

    for process in processes:
        process.lose_redis()

    allowed += sum(process.ask(who, 10) for process in processes)

    assert allowed <= 10


def test_a_process_that_never_saw_somebody_allows_its_share(who):
    """The one case that lets more through, once and less than double."""

    processes = [Process(3) for _ in range(3)]
    assert processes[0].ask(who, 10) == 10

    for process in processes:
        process.lose_redis()

    assert [process.ask(who, 10) for process in processes] == [0, 3, 3]


def test_what_was_used_in_the_outage_counts_later(who):
    one, two = Process(2), Process(2)
    one.lose_redis()
    assert one.ask(who, 4) == 4

    one.find_redis()
    assert one.ask(who, 1) == 1
    # Redis knows about all 5 now.
    assert two.ask(who, 10) == 5


def test_a_wiped_redis_does_not_start_again(who):
    process = Process(1)
    assert process.ask(who, 10) == 10

    client = redis.Redis.from_url(REDIS_URL)
    keys = list(client.scan_iter("LIMITS*"))
    client.delete(*keys)
    client.close()

    assert process.ask(who, 1) == 0


def test_redis_never_sees_who_asked(who):
    Process(1).ask(who, 1)
    client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    keys = "\n".join(client.scan_iter("*"))
    client.close()

    assert who not in keys
    assert who.split()[1] not in keys


def test_an_outage_is_short_for_a_person(who, monkeypatch, caplog):
    """A Redis that hangs is asked once, and then left alone."""

    process = Process(1)
    client = redis.Redis.from_url(REDIS_URL)
    process.ask(who, 1)
    client.client_pause(1500, all=True)
    started = time.monotonic()

    try:
        assert process.ask(who, 5) == 5
        assert time.monotonic() - started < 1
        assert caplog.text.count("can't count requests") == 1
    finally:
        client.client_unpause()
        client.close()


# In the app


class RedisConfig(TestConfig):
    METRICS_TOKEN = TOKEN
    DEMO_SIGN_IN = True
    ENVIRONMENT = "development"
    WEB_CONCURRENCY = 2


@pytest.fixture()
def make_app(database):
    apps = []

    def make(url):
        class Settings(RedisConfig):
            REDIS_URL = url
            # Nobody else has these counts.
            SECRET_KEY = f"secret {uuid4()}"

        apps.append(create_app(Settings))

        return apps[-1]

    yield make

    for app in apps:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()

    # The limiter belongs to all apps, and other tests count in memory.
    create_app(TestConfig)


def sign_in_often(app):
    browser = app.test_client()

    return [
        browser.post("/demo/sign-in", data={"person": "0"}).status_code
        for _ in range(12)
    ]


def test_signing_in_is_limited_without_redis(make_app):
    app = make_app(STOPPED)
    codes = sign_in_often(app)
    text = app.test_client().get(
        "/metrics", headers={"Authorization": f"Bearer {TOKEN}"}
    ).text

    # 10 a minute for two processes, so 5 for this one.
    assert [code == 429 for code in codes] == [False] * 5 + [True] * 7
    assert find(text, "instead_rate_limit_outages_total") >= 1


def test_signing_in_is_limited_with_redis(make_app):
    codes = sign_in_often(make_app(REDIS_URL))

    assert [code == 429 for code in codes] == [False] * 10 + [True] * 2


def test_one_process_may_count_alone(app):
    assert app.config["RATELIMIT_STORAGE_URI"] == "memory://"
    assert limiter.storage.__class__.__name__ == "MemoryStorage"


def test_more_processes_need_redis():
    class NoRedis(TestConfig):
        WEB_CONCURRENCY = 2

    with pytest.raises(StartupError, match="REDIS_URL"):
        create_app(NoRedis)


def test_the_pause_is_longer_than_the_timeout():
    assert rate_limits.PAUSE > rate_limits.TIMEOUT * 4
