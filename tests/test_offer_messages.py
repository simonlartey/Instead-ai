"""Messages about offers: once, only if wanted, and only while true."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
from flask import Flask
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from app.businesses.members import add_member, remove_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import (
    LimitedOffer,
    MessageAgreement,
    MessageJob,
    OfferMessage,
    User,
)
from app.offers import messages, messenger
from app.offers.agreement import set_messages
from app.offers.messages import (
    MAX_TRIES,
    MESSAGE_RETENTION,
    delete_old_messages,
    deliver_next,
    list_messages,
)
from tests.conftest import TEST_DATABASE_URL
from tests.test_business_access import sign_in
from tests.test_business_members import add_user
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import add, body, owner, path  # noqa: F401
from tests.test_offer_interest import (  # noqa: F401
    ask_for,
    interest,
    offer,
    people,
    read,
)
from tests.test_offer_steps import step
from tests.test_opportunity_api import load, shop  # noqa: F401


MESSAGES = "/api/v1/me/messages"
AGREEMENT = f"{MESSAGES}/agreement"
# Not the usual name, because roles belong to the whole server.
ROLE = "instead_messenger_for_tests"


def user_id(name):
    return db.session.scalar(
        db.select(User.id).filter_by(email=f"{name}@demo.invalid")
    )


@pytest.fixture()
def listeners(people):  # noqa: F811
    """12 people who asked for it and want messages."""

    for name in people:
        set_messages(user_id(name), True)

    return people


def count(**values):
    return db.session.scalar(
        db.select(db.func.count(OfferMessage.id)).filter_by(**values)
    )


def deliver_all():
    results = []

    while (result := deliver_next()) is not None:
        results.append(tuple(result))

    return results


def kinds(client):
    return [item["kind"] for item in client.get(MESSAGES).json["messages"]]


# From the first question to the offer


def test_the_whole_way(app, owner, path, listeners, offer):  # noqa: F811
    guest = sign_in(app, listeners[0])
    assert kinds(guest) == []
    assert deliver_all() == [("asked", 12)]

    [message] = guest.get(MESSAGES).json["messages"]
    assert (message["kind"], message["title"], message["is_read"]) == (
        "asked", "Late $10 menu", False
    )

    for name in listeners[:10]:
        sign_in(app, name).put(interest(offer))

    assert deliver_all() == [("ready", 1)]
    # The owner hears it without an agreement, and nobody else does.
    assert kinds(owner) == ["ready"]
    assert kinds(guest) == ["asked"]

    step(owner, path, read(owner, path), "publish")
    assert deliver_all() == [("published", 12)]
    assert kinds(owner) == []
    # The question is over, so only the news is shown.
    assert kinds(guest) == ["published"]

    step(owner, path, read(owner, path), "end")
    assert kinds(guest) == []


def test_a_yes_is_enough_to_hear_about_it(app, owner, path, area, offer, people):  # noqa: F811, E501
    for name in people[:10]:
        sign_in(app, name).put(interest(offer))

    # They said yes, and then their request ended.
    set_messages(user_id(people[0]), True)
    db.session.execute(text("UPDATE consumer_requests SET status = 'ended'"))
    db.session.commit()
    step(owner, path, read(owner, path), "publish")

    assert deliver_all()[-1] == ("published", 1)


def test_reading_messages(app, listeners, offer):
    deliver_all()
    guest, other = (sign_in(app, name) for name in listeners[:2])
    [message] = guest.get(MESSAGES).json["messages"]

    # A newer one that was not shown stays new.
    guest.post(f"{MESSAGES}/read", json={"up_to": message["id"] - 1})
    assert not guest.get(MESSAGES).json["messages"][0]["is_read"]

    for _ in range(2):
        response = guest.post(
            f"{MESSAGES}/read", json={"up_to": 2**31 - 1}
        )
        assert response.json == {"read_up_to": 2**31 - 1}

    assert guest.get(MESSAGES).json["messages"][0]["is_read"]
    assert not other.get(MESSAGES).json["messages"][0]["is_read"]
    assert guest.post(f"{MESSAGES}/read", json={}).status_code == 400
    assert app.test_client().get(MESSAGES).status_code == 401
    assert app.test_client().post(
        f"{MESSAGES}/read", json={"up_to": 1}
    ).status_code == 401


# Who is told


def test_only_people_who_agreed(app, area, offer, people):  # noqa: F811
    assert deliver_all() == [("asked", 0)]


def test_people_who_asked_for_something_else(app, area, add, owner, path):  # noqa: F811
    ask_for("reader", area.id, category="study_space")
    set_messages(user_id("reader"), True)
    draft = add(interest_goal=10).json["offer"]
    step(owner, path, draft, "submit")

    assert deliver_all() == [("asked", 0)]


def test_only_who_may_publish_hears_that_it_is_ready(app, shop, offer, people):  # noqa: F811, E501
    for name, role in (("boss", Role.MANAGER), ("helper", Role.STAFF)):
        add_user(name)
        add_member(shop, f"{name}@demo.invalid", role)

    for name in people[:10]:
        sign_in(app, name).put(interest(offer))

    deliver_all()
    boss = sign_in(app, "boss")
    assert kinds(boss) == ["ready"]
    assert kinds(sign_in(app, "helper")) == []

    remove_member(shop, "boss@demo.invalid")
    assert kinds(boss) == []


def test_nothing_about_an_offer_that_was_cancelled(owner, path, listeners, offer):  # noqa: F811, E501
    step(owner, path, offer, "cancel")

    assert deliver_all() == [("asked", 0)]
    assert count() == 0


# Turning messages off


def test_stopping_deletes_them_and_stops_what_waits(app, owner, path, listeners, offer):  # noqa: F811, E501
    guest = sign_in(app, listeners[0])
    guest.put(AGREEMENT, json={"allowed": False})
    assert deliver_all() == [("asked", 11)]
    assert kinds(guest) == []

    other = sign_in(app, listeners[1])
    assert kinds(other) == ["asked"]
    other.put(AGREEMENT, json={"allowed": False})
    assert count() == 10
    # Old messages don't come back with a new agreement.
    other.put(AGREEMENT, json={"allowed": True})
    assert kinds(other) == []


def test_stopping_while_the_message_is_made(app, listeners, offer):
    """The job has found the person, and their row is just being deleted."""

    leaving = user_id(listeners[0])
    is_deleted = threading.Event()

    def stop():
        with app.app_context():
            db.session.execute(
                db.delete(MessageAgreement).where(
                    MessageAgreement.user_id == leaving
                )
            )
            is_deleted.set()
            # The job waits for this transaction.
            db.session.execute(text("SELECT pg_sleep(0.5)"))
            db.session.commit()

    with ThreadPoolExecutor(1) as pool:
        stopping = pool.submit(stop)
        is_deleted.wait()
        assert deliver_next() == ("asked", None)
        stopping.result()

    assert db.session.scalars(db.select(MessageJob.reason)).one() == (
        "IntegrityError"
    )
    assert count() == 0

    db.session.execute(
        db.update(MessageJob).values(next_attempt_at=db.func.now())
    )
    db.session.commit()
    assert deliver_all() == [("asked", 11)]
    assert count(user_id=leaving) == 0


def test_the_database_refuses_a_late_message(listeners, offer):
    leaving = user_id(listeners[0])
    set_messages(leaving, False)
    db.session.add(
        OfferMessage(
            user_id=leaving, agreement_id=leaving, offer_id=offer["id"],
            is_synthetic=True, kind="asked",
        )
    )

    with pytest.raises(IntegrityError, match="fk_offer_messages_agreement"):
        db.session.commit()

    db.session.rollback()


@pytest.mark.parametrize("kind", ["asked", "published"])
def test_no_message_without_an_agreement(listeners, offer, kind):
    db.session.add(
        OfferMessage(
            user_id=user_id(listeners[0]), offer_id=offer["id"],
            is_synthetic=True, kind=kind,
        )
    )

    with pytest.raises(IntegrityError, match="ck_offer_messages_agreement"):
        db.session.commit()

    db.session.rollback()


# Workers that stop, repeat or meet


def test_a_worker_that_stops_leaves_nothing_behind(listeners, offer, monkeypatch):  # noqa: E501
    commit = db.session.commit

    def stop():
        raise KeyboardInterrupt

    monkeypatch.setattr(db.session, "commit", stop)

    with pytest.raises(KeyboardInterrupt):
        deliver_next()

    # What the database does when the connection is gone.
    db.session.rollback()
    monkeypatch.setattr(db.session, "commit", commit)
    assert count() == 0
    assert deliver_all() == [("asked", 12)]


def test_a_repeated_job_tells_nobody_twice(listeners, offer):
    deliver_all()
    db.session.execute(db.update(MessageJob).values(done_at=None))
    db.session.commit()

    assert deliver_all() == [("asked", 0)]
    assert count() == 12


def test_workers_at_the_same_time(app, listeners, offer):
    barrier = Barrier(4)

    def run(_):
        with app.app_context():
            barrier.wait()

            return deliver_next()

    with ThreadPoolExecutor(4) as pool:
        results = [item for item in pool.map(run, range(4)) if item]

    assert [tuple(item) for item in results] == [("asked", 12)]
    assert count() == 12


def test_a_job_that_fails_is_given_up_and_tried_again(app, listeners, offer, monkeypatch):  # noqa: E501
    create = messages._create_messages

    def fail(*_):
        raise RuntimeError("with private words")

    monkeypatch.setattr(messages, "_create_messages", fail)

    for _ in range(MAX_TRIES):
        assert deliver_next() == ("asked", None)
        # It waits before the next try.
        assert deliver_next() is None
        db.session.execute(
            db.update(MessageJob).values(next_attempt_at=db.func.now())
        )
        db.session.commit()

    job = db.session.scalars(db.select(MessageJob)).one()
    assert job.failed_at is not None
    assert job.reason == "RuntimeError"
    assert deliver_next() is None

    monkeypatch.setattr(messages, "_create_messages", create)
    result = app.test_cli_runner().invoke(args=["messages", "retry"])
    assert "tried again: 1." in result.output
    assert deliver_all() == [("asked", 12)]


def test_an_outage_counts_as_no_try(listeners, offer, monkeypatch):
    def fail(*_):
        raise OperationalError("", {}, Exception())

    monkeypatch.setattr(messages, "_create_messages", fail)

    with pytest.raises(OperationalError):
        deliver_next()

    job = db.session.scalars(db.select(MessageJob)).one()
    assert (job.attempts, job.failed_at) == (0, None)


def test_the_loop(app, listeners, offer, tmp_path):
    alive = tmp_path / "alive"

    assert messenger.work(threading.Event(), once=True, alive=alive) == 12
    assert alive.exists()


def test_the_loop_waits_for_the_database(app, monkeypatch, tmp_path):
    stop = threading.Event()
    answers = iter([OperationalError("", {}, Exception()), None])
    waits = []

    def answer():
        item = next(answers)

        if item is not None:
            raise item

        stop.set()

    monkeypatch.setattr(messenger, "deliver_next", answer)
    monkeypatch.setattr(stop, "wait", waits.append)

    with app.app_context():
        messenger.work(stop, alive=tmp_path / "alive")

    assert waits == [1, messenger.PAUSE]


# Privacy


def test_old_messages_and_jobs_are_deleted(listeners, offer):
    deliver_all()
    now = datetime.now(timezone.utc)
    delete_old_messages(now + MESSAGE_RETENTION - timedelta(days=1))
    assert count() == 12
    assert db.session.scalar(db.select(MessageJob)) is None

    delete_old_messages(now + MESSAGE_RETENTION + timedelta(days=1))
    assert count() == 0


def test_a_message_is_not_shown_after_the_end(owner, path, add, listeners):  # noqa: F811, E501
    offer = add().json["offer"]  # noqa: F811
    offer = step(owner, path, offer, "submit").json["offer"]
    step(owner, path, offer, "publish")
    deliver_all()
    end = db.session.get_one(LimitedOffer, offer["id"]).ends_at
    guest = user_id(listeners[0])

    assert len(list_messages(guest, end - timedelta(seconds=1))) == 1
    assert list_messages(guest, end) == []


def test_the_messenger_gets_only_the_rights_it_needs(app, listeners, offer):
    for _ in range(2):
        result = app.test_cli_runner().invoke(
            args=["messages", "set-up-role", "--name", ROLE],
            env={"MESSENGER_DATABASE_PASSWORD": "local"},
        )
        assert result.exit_code == 0, result.output

    url = make_url(TEST_DATABASE_URL).set(username=ROLE, password="local")
    engine = create_engine(url)

    try:
        # All it does, with nothing but these rights.
        worker = Flask("messenger")
        worker.config["SQLALCHEMY_DATABASE_URI"] = url
        db.init_app(worker)

        with worker.app_context():
            assert deliver_next() == ("asked", 12)
            assert deliver_next() is None
            db.engine.dispose()

        with engine.connect() as connection:
            for statement in (
                "SELECT email FROM users",
                "SELECT id FROM demand_events",
                "SELECT code FROM demand_person_codes",
                "UPDATE limited_offers SET state = 'ended'",
                "DELETE FROM message_agreements",
                "DELETE FROM offer_messages",
            ):
                with pytest.raises(
                    ProgrammingError, match="permission denied"
                ):
                    connection.execute(text(statement))

                connection.rollback()
    finally:
        engine.dispose()

        for statement in (f"DROP OWNED BY {ROLE}", f"DROP ROLE {ROLE}"):
            db.session.execute(text(statement))

        db.session.commit()
