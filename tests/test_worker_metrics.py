"""What waits for the workers, and what they have done."""

import threading
import urllib.request

import pytest
from sqlalchemy import event as sql_event
from sqlalchemy.exc import OperationalError

from app import waiting
from app.demand.handling import give_up, handle_event
from app.demand.worker import Worker
from app.extensions import db
from app.models import MessageJob, NeedPhrase
from app.offers import messenger
from app.offers.messages import deliver_next
from app.worker_metrics import WorkerMetrics
from tests.demand_helpers import add_demand
from tests.need_helpers import point
from tests.test_demand_api import add_community
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import add, body, owner, path  # noqa: F401
from tests.test_metrics import counted, find, read  # noqa: F401
from tests.test_need_reading import add_sentences, read_all
from tests.test_offer_interest import interest, offer, people  # noqa: F401
from tests.test_offer_messages import listeners  # noqa: F401
from tests.test_opportunity_api import load, shop  # noqa: F401


def look(app, work):
    """Return what waits, the age of the oldest, and what was given up."""

    text = read(app)

    return tuple(
        find(text, f"instead_work_{name}", work=work)
        for name in ("waiting", "oldest_seconds", "failed")
    )


def test_nothing_waits_at_first(counted):  # noqa: F811
    assert look(counted, "stream") == (0, 0, None)
    assert look(counted, "totals") == (0, 0, 0)
    assert look(counted, "messages") == (0, 0, 0)
    assert look(counted, "sentences") == (0, 0, None)


def test_events_wait_until_the_worker_is_back(counted):  # noqa: F811
    """The worker is stopped, so only the web app can tell."""

    with counted.app_context():
        town = add_community()
        add_demand(town, 1, 2, sent=False)
        [first, second, third] = add_demand(town, 3, 4, 5)

        number, age, _ = look(counted, "stream")
        assert (number, age < 60) == (2, True)
        number, age, failed = look(counted, "totals")
        # Sent an hour ago by add_demand.
        assert (number, 3590 < age < 3700, failed) == (3, True, 0)

        handle_event(first, "one")
        assert look(counted, "totals")[0] == 2

        handle_event(second, "one")
        give_up(third, "unknown schema version")
        assert look(counted, "totals") == (0, 0, 1)


def test_messages_wait_until_the_messenger_is_back(
    counted, listeners, offer, monkeypatch  # noqa: F811
):
    assert look(counted, "messages")[0] == 1

    deliver_next()
    assert look(counted, "messages") == (0, 0, 0)

    db.session.execute(
        db.update(MessageJob).values(done_at=None, failed_at=db.func.now())
    )
    db.session.commit()
    assert look(counted, "messages") == (0, 0, 1)


def test_sentences_wait_until_they_are_read(counted, tmp_path):  # noqa: F811
    with counted.app_context():
        add_sentences("dinner under $12", "a quiet place")
        assert look(counted, "sentences")[0] == 2

        read_all(tmp_path)
        assert look(counted, "sentences")[0] == 0
        assert db.session.query(NeedPhrase).count() == 2


def test_what_cannot_be_counted_is_left_out(
    counted, monkeypatch, caplog  # noqa: F811
):
    monkeypatch.setattr(
        waiting,
        "WAITING",
        db.text("SELECT pg_sleep(30), :method, :vector_method"),
    )
    monkeypatch.setattr(waiting, "LONGEST_COUNT_MS", 20)
    text = read(counted)

    assert "instead_work_waiting" not in text
    assert "instead_http_requests_open" in text
    assert "can't be counted" in caplog.text


def test_the_limit_for_counting_ends_with_it(counted):  # noqa: F811
    limits = []

    with counted.app_context():
        @sql_event.listens_for(db.engine, "checkin")
        def note(connection, _record):
            with connection.cursor() as cursor:
                cursor.execute("SHOW statement_timeout")
                limits.append(cursor.fetchone()[0])
            connection.rollback()

    read(counted)

    assert limits == ["0"]


# What the workers say


def test_work_is_counted():
    metrics = WorkerMetrics()
    metrics.record("event", 0.2)
    metrics.record("event", 0.3, done=0, failed=1)
    metrics.record("event", 0.4, done=5, failed=2)
    metrics.record_outage()
    text = metrics.show()

    def count(result):
        return find(
            text, "instead_worker_jobs_total", kind="event", result=result
        )

    assert (count("done"), count("failed")) == (6, 3)
    assert find(
        text, "instead_worker_job_seconds_count", kind="event"
    ) == 3
    assert find(text, "instead_worker_outages_total") == 1
    assert find(
        text, "instead_worker_last_success_timestamp_seconds"
    ) > 1_700_000_000


def test_work_that_failed_is_no_success():
    metrics = WorkerMetrics()
    metrics.record("event", 0.1, done=0, failed=1)

    assert find(
        metrics.show(), "instead_worker_last_success_timestamp_seconds"
    ) == 0


def test_the_numbers_have_an_address():
    metrics = WorkerMetrics()
    metrics.record("asked", 0.1)
    port = metrics.serve(0, "127.0.0.1")

    with urllib.request.urlopen(
        f"http://127.0.0.1:{port}/metrics", timeout=5
    ) as answer:
        assert 'kind="asked",result="done"} 1.0' in answer.read().decode()


def test_the_messenger_counts(
    app, listeners, offer, tmp_path, monkeypatch  # noqa: F811
):
    metrics = WorkerMetrics()
    stop = threading.Event()
    real = messenger.deliver_next
    answers = iter([OperationalError("", {}, Exception()), None])

    def deliver():
        error = next(answers, None)
        if error:
            raise error
        delivery = real()
        if delivery is None:
            stop.set()
        return delivery

    monkeypatch.setattr(messenger, "deliver_next", deliver)
    monkeypatch.setattr(stop, "wait", lambda _: None)
    messenger.work(stop, alive=tmp_path / "alive", metrics=metrics)
    text = metrics.show()

    assert find(text, "instead_worker_outages_total") == 1
    assert find(
        text, "instead_worker_jobs_total", kind="asked", result="done"
    ) == 1


@pytest.mark.parametrize("breaks", (False, True))
def test_the_worker_for_events_counts(app, monkeypatch, breaks):
    class Client:
        def xack(self, *_):
            pass

        def xpending_range(self, *_, **__):
            return []

    def fail(*_):
        raise ValueError

    if breaks:
        monkeypatch.setattr("app.demand.worker.handle_event", fail)

    with app.app_context():
        [event] = add_demand(add_community(), 1)
        worker = Worker(Client(), "none", "one")
        worker._handle("1-0", {"event_id": str(event)}, False)

    assert find(
        worker.metrics.show(), "instead_worker_jobs_total",
        kind="event", result="failed" if breaks else "done",
    ) == 1


def test_the_reader_counts_each_sentence(app, tmp_path, monkeypatch):
    from app.needs import worker as reader
    from app.needs.rules import read_by_rules

    def read_one(text):
        if text == "strange":
            raise ValueError
        return read_by_rules(text)

    metrics = WorkerMetrics()

    with app.app_context():
        add_sentences("dinner", "strange", "lunch")
        reader.work(
            read_one, lambda _: point(0), threading.Event(), once=True,
            alive=tmp_path / "alive", metrics=metrics,
        )

    text = metrics.show()
    assert [
        find(
            text, "instead_worker_jobs_total", kind="sentences", result=result
        )
        for result in ("done", "failed")
    ] == [2, 1]
