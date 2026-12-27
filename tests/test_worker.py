import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest
import redis
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from app.demand import worker as worker_module
from app.demand.worker import (
    GROUP,
    HealthServer,
    Worker,
    create_worker_app,
)
from app.extensions import db
from app.models import (
    DemandTotal,
    FailedEvent,
    OutboxEntry,
    ProcessingReceipt,
)
from config import Config
from tests.conftest import TEST_DATABASE_URL
from tests.demand_helpers import add_demand
from tests.test_demand_api import add_community


# Each test deletes only its own stream.
TEST_REDIS_URL = os.environ.get(
    "TEST_REDIS_URL", "redis://127.0.0.1:56379/1"
)
STREAM = "worker-tests"


@pytest.fixture()
def client():
    client = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    client.delete(STREAM)
    yield client
    client.delete(STREAM)
    client.close()


@pytest.fixture()
def riverton(app):
    with app.app_context():
        yield add_community()


def new_worker(client, name="one", **options):
    return Worker(
        client,
        STREAM,
        name,
        **{
            "retry_seconds": 0,
            "repair_seconds": 60,
            "block_seconds": 0.01,
            **options,
        },
    )


def send(client, ids):
    """Do what the Go relay does."""

    for event_id in ids:
        client.xadd(STREAM, {"event_id": str(event_id), "schema_version": 1})


def count_people():
    db.session.expire_all()

    return sum(db.session.scalars(select(DemandTotal.people)))


def count_waiting(client):
    return client.xpending(STREAM, GROUP)["pending"]


def test_delivered_events_are_counted_and_confirmed(client, riverton):
    # The group starts at 0, so it also gets what was there before.
    send(client, add_demand(riverton, 1, 2, 3))
    worker = new_worker(client)

    assert worker.step() == 3
    assert worker.step() == 0
    assert count_people() == 3
    assert count_waiting(client) == 0
    assert worker.counts == {"handled": 3}


def test_a_worker_that_stops_before_confirming(client, riverton, monkeypatch):
    send(client, add_demand(riverton, 1, 2))
    first = new_worker(client)

    def stop(*_):
        raise SystemExit

    monkeypatch.setattr(first, "_confirm", stop)

    with pytest.raises(SystemExit):
        first.step()

    # One is saved, but Redis does not know.
    assert len(db.session.scalars(select(ProcessingReceipt)).all()) == 1
    assert count_waiting(client) == 2

    second = new_worker(client, "two")
    second.step()

    assert second.counts == {"repeated": 1, "handled": 1}
    assert count_people() == 2
    assert count_waiting(client) == 0


def test_repeats_and_missing_events_are_confirmed(client, riverton):
    ids = add_demand(riverton, 1)
    send(client, ids * 3)
    send(client, ["00000000-0000-4000-8000-000000000000", "not an id"])
    client.xadd(STREAM, {"something": "else"})
    worker = new_worker(client)
    worker.step()

    assert worker.counts == {
        "handled": 1,
        "repeated": 2,
        "gone": 1,
        "malformed": 2,
    }
    assert count_waiting(client) == 0


def test_a_broken_event_does_not_block_others(
    client, riverton, monkeypatch, caplog
):
    [good, broken, unknown] = [
        *add_demand(riverton, 1, 2),
        *add_demand(riverton, 3, schema_version=2),
    ]
    send(client, [broken, unknown, good])
    handle = worker_module.handle_event

    def fail_for_one(event_id, name):
        if event_id == broken:
            raise ValueError("private words")
        return handle(event_id, name)

    monkeypatch.setattr(worker_module, "handle_event", fail_for_one)
    worker = new_worker(client)

    with caplog.at_level(logging.DEBUG):
        worker.step()

        # The good one is done while the broken one still has tries.
        assert worker.counts == {"retried": 1, "failed": 1, "handled": 1}

        for _ in range(6):
            worker.step()

    assert worker.counts == {"retried": 4, "failed": 2, "handled": 1}
    assert dict(
        db.session.execute(
            select(FailedEvent.event_id, FailedEvent.reason)
        ).all()
    ) == {broken: "ValueError", unknown: "unknown schema version"}
    assert count_waiting(client) == 0
    assert "private words" not in caplog.text
    assert str(broken) not in caplog.text


def test_a_failed_event_waits_before_it_is_tried_again(
    client, riverton, monkeypatch
):
    send(client, add_demand(riverton, 1))
    calls = []

    def fail(event_id, _):
        calls.append(event_id)
        raise ValueError

    monkeypatch.setattr(worker_module, "handle_event", fail)
    patient = new_worker(client, retry_seconds=60)

    for _ in range(3):
        patient.step()

    assert len(calls) == 1

    # Another worker takes it over, but only after the pause.
    started = time.monotonic()
    worker = new_worker(client, "two", retry_seconds=0.3)

    while len(calls) == 1 and time.monotonic() < started + 30:
        worker.step()

    assert len(calls) == 2


def test_an_event_that_stops_every_worker_is_given_up(client, riverton):
    ids = add_demand(riverton, 1)
    send(client, ids)
    worker = new_worker(client)
    worker._create_group()

    # Delivered again and again, but nobody lives to answer.
    worker._read()
    for _ in range(19):
        worker._take_over()

    worker.step()

    assert db.session.scalars(select(FailedEvent.reason)).all() == [
        "no answer from the worker"
    ]
    assert count_waiting(client) == 0


def test_a_wiped_redis_is_repaired(client, riverton):
    ids = add_demand(riverton, 1, 2, 3)
    send(client, ids[:1])
    worker = new_worker(client)
    worker.step()
    client.delete(STREAM)

    with pytest.raises(redis.ResponseError, match="NOGROUP"):
        worker.step()

    # The loop does this after any error.
    worker._has_group = False
    worker._next_repair = 0
    worker.step()

    waiting = db.session.scalars(
        select(OutboxEntry.event_id).where(OutboxEntry.sent_at.is_(None))
    ).all()
    assert set(waiting) == set(ids[1:])
    assert worker.counts == {"handled": 1, "sent_again": 2}


def test_nothing_is_sent_again_while_others_wait(client, riverton):
    send(client, add_demand(riverton, *range(30)))
    worker = new_worker(client)
    worker.step()

    assert worker.counts == {"handled": 20}
    worker.step()
    worker.step()
    assert worker.counts == {"handled": 30}


def test_an_outage_is_not_the_fault_of_an_event(
    client, riverton, monkeypatch
):
    send(client, add_demand(riverton, 1))
    worker = new_worker(client)
    stop = threading.Event()
    handle = worker_module.handle_event
    calls = []

    def fail_a_while(event_id, name):
        calls.append(event_id)
        if len(calls) <= 6:
            raise OperationalError("SELECT", {}, Exception())
        stop.set()
        return handle(event_id, name)

    monkeypatch.setattr(worker_module, "handle_event", fail_a_while)
    monkeypatch.setattr(worker_module, "LONGEST_PAUSE", 0.01)
    worker.run(stop)

    # More tries than an event has, and it was still not given up.
    assert worker.counts == {"handled": 1}


def test_a_clean_stop_leaves_no_name_behind(client, riverton):
    send(client, add_demand(riverton, 1))
    worker = new_worker(client)
    worker.step()
    stop = threading.Event()
    stop.set()
    worker.run(stop)

    assert client.xinfo_consumers(STREAM, GROUP) == []


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def test_health_and_counts(app, client):
    worker = new_worker(client)
    worker.counts["handled"] = 3
    server = HealthServer(("127.0.0.1", 0), app, worker, client)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"

    try:
        assert get(f"{address}/health/live")[0] == 200
        assert get(f"{address}/health/ready") == (200, '{"status": "ready"}')
        assert 'result="handled"} 3' in get(f"{address}/metrics")[1]
        assert get(f"{address}/other")[0] == 404

        worker.last_beat -= 120
        assert get(f"{address}/health/live")[0] == 503

        worker.last_beat += 120
        # Trying again would take about as long as this test waits.
        server.client = redis.Redis(port=1, retry=None)
        assert get(f"{address}/health/ready")[0] == 503
    finally:
        server.shutdown()
        server.server_close()


def test_the_worker_holds_no_keys(monkeypatch):
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", TEST_DATABASE_URL)
    config = create_worker_app().config

    assert not config["SECRET_KEY"]
    assert "DEMAND_CODE_KEY" not in config


def test_the_real_process_stops_cleanly(client, riverton):
    """Start it as the container does."""

    send(client, add_demand(riverton, 1, 2))
    process = subprocess.Popen(
        [sys.executable, "-m", "app.demand.worker"],
        env={
            **os.environ,
            "DATABASE_URL": TEST_DATABASE_URL,
            "REDIS_URL": TEST_REDIS_URL,
            "EVENTS_STREAM": STREAM,
            "WORKER_HEALTH_PORT": "0",
        },
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        for _ in range(200):
            db.session.rollback()
            if len(db.session.scalars(select(ProcessingReceipt)).all()) == 2:
                break
            time.sleep(0.05)
    finally:
        process.send_signal(signal.SIGTERM)
        _, log = process.communicate(timeout=20)

    assert process.returncode == 0
    assert count_people() == 2
    assert [json.loads(line)["message"] for line in log.splitlines()] == [
        "Counting events.",
        "Stopped.",
    ]
    assert db.session.execute(text("SELECT 1")).scalar() == 1
