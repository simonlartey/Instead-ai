"""The work of each day: once, also with two copies or after a break."""

import os
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from redis import ConnectionError as RedisConnectionError
from redis import ResponseError
from sqlalchemy.exc import OperationalError

from app import daily_worker
from app.daily_worker import do_due_work, find_day, forget_in_redis, work
from app.extensions import db
from app.models import DailyRun, DailyUsage, DemandEvent, User
from app.worker_metrics import WorkerMetrics
from tests.conftest import TEST_DATABASE_URL
from tests.demand_helpers import add_demand
from tests.test_demand_api import add_community
from tests.test_metrics import counted, find, read  # noqa: F401


TODAY = date(2027, 3, 10)
ZONE = "America/New_York"


@pytest.fixture()
def context(app):
    with app.app_context():
        yield app


@pytest.fixture()
def calls(monkeypatch):
    """Parts that only note that they ran."""

    done = []
    monkeypatch.setattr(
        daily_worker,
        "PARTS",
        {name: lambda name=name: done.append(name) for name in ("a", "b")},
    )

    return done


def do(day=TODAY):
    return do_due_work(day, WorkerMetrics())


@pytest.mark.parametrize(
    ("utc", "day"),
    (
        # 2:59 and 3:00 in New York.
        (datetime(2027, 1, 10, 7, 59, tzinfo=timezone.utc), 9),
        (datetime(2027, 1, 10, 8, 0, tzinfo=timezone.utc), 10),
    ),
)
def test_a_day_starts_at_night(utc, day):
    assert find_day(utc, ZONE).day == day


def test_each_day_is_done_once(context, calls):
    assert do() is True
    assert do() is True
    assert calls == ["a", "b"]

    # Also after a break of a few days.
    assert do(TODAY + timedelta(days=4)) is True
    assert calls == ["a", "b"] * 2
    assert {run.day for run in db.session.query(DailyRun)} == {
        TODAY + timedelta(days=4)
    }


def test_two_copies_do_it_once(context, monkeypatch):
    started, may_end = threading.Event(), threading.Event()
    done = []

    def slow():
        started.set()
        may_end.wait(10)
        done.append("slow")

    monkeypatch.setattr(daily_worker, "PARTS", {"slow": slow})
    results = []

    def first():
        with context.app_context():
            results.append(do())
            db.session.remove()

    thread = threading.Thread(target=first)
    thread.start()
    assert started.wait(10)
    assert do() is False

    may_end.set()
    thread.join()
    assert do() is True
    assert (done, results) == (["slow"], [True])


def test_a_killed_worker_does_not_keep_the_lock(context, calls):
    connection = db.engine.connect()
    connection.scalar(
        db.select(db.func.pg_try_advisory_lock(daily_worker._LOCK))
    )
    assert do() is False

    connection.invalidate()
    connection.close()
    # The database notices a moment later.
    assert any(do() or time.sleep(0.05) for _ in range(100))


def test_one_part_does_not_stop_the_other(context, calls, caplog):
    def fail():
        raise ValueError("a private value")

    parts = daily_worker.PARTS
    works = parts["a"]
    parts["a"] = fail
    assert do() is False
    assert calls == ["b"]
    assert "private" not in caplog.text

    # Only what is missing runs again.
    parts["a"] = works
    assert do() is True
    assert calls == ["b", "a"]


def test_old_data_is_deleted(context):
    now = datetime.now(timezone.utc)
    town = add_community()
    add_demand(town, 1, occurred_at=now - timedelta(days=40))
    add_demand(town, 2, occurred_at=now - timedelta(days=2))
    user = User(email="student@example.com", display_name="Student")
    db.session.add(user)
    db.session.flush()
    db.session.add_all(
        DailyUsage(
            user_id=user.id, action="search", count=1,
            day=now.date() - timedelta(days=days),
        )
        for days in (400, 1)
    )
    db.session.commit()

    assert do(now.date()) is True
    assert db.session.query(DemandEvent).count() == 1
    assert db.session.query(DailyUsage).count() == 1


# The loop


def test_it_waits_longer_after_each_failure(
    context, calls, monkeypatch, tmp_path
):
    stop = threading.Event()
    failures = []

    def wait(_, number, __):
        failures.append(number)
        if number == 0:
            stop.set()

    def fail(*_):
        raise OperationalError("", {}, Exception())

    monkeypatch.setattr(daily_worker, "_wait", wait)
    real = daily_worker.do_due_work
    answers = iter([fail, fail, real])
    monkeypatch.setattr(
        daily_worker, "do_due_work", lambda *values: next(answers)(*values)
    )
    metrics = WorkerMetrics()
    work(stop, ZONE, metrics, alive=tmp_path / "alive")

    assert failures == [1, 2, 0]
    assert calls == ["a", "b"]
    assert find(metrics.show(), "instead_worker_outages_total") == 2


def test_waiting_stays_alive_and_can_be_stopped(monkeypatch, tmp_path):
    monkeypatch.setattr(daily_worker, "PAUSE", 0.01)
    alive = tmp_path / "alive"
    daily_worker._wait(threading.Event(), 2, alive)
    assert alive.exists()

    stop = threading.Event()
    stop.set()
    monkeypatch.setattr(daily_worker, "PAUSE", 60)
    daily_worker._wait(stop, 5, alive)


def test_redis_forgets_what_ended(caplog):
    client = Mock()
    forget_in_redis(client)
    client.bgrewriteaof.assert_called_once_with()

    client.bgrewriteaof.side_effect = ResponseError("in progress")
    forget_in_redis(client)
    assert not caplog.records

    client.bgrewriteaof.side_effect = RedisConnectionError("secret")
    forget_in_redis(client)
    assert "secret" not in caplog.text
    assert len(caplog.records) == 1
    forget_in_redis(None)


def test_the_web_app_says_when_it_was_done(counted, calls):  # noqa: F811
    with counted.app_context():
        assert do() is True

    done = find(
        read(counted), "instead_daily_last_done_timestamp_seconds", work="a"
    )
    assert done > 1_700_000_000


def test_the_real_process(context):
    result = subprocess.run(
        [sys.executable, "-m", "app.daily_worker", "--once"],
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert {run.part for run in db.session.query(DailyRun)} == {
        "clean_up",
        "opportunities",
    }
