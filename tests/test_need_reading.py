"""Saving what was read, with a simple reader and not the model."""

import json
import logging
import threading

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.demand.events import delete_event
from app.extensions import db
from app.models import NeedPhrase, NeedReading
from app.needs import saving
from app.needs.rules import read_by_rules
from app.needs.worker import work
from tests.demand_helpers import add_demand
from tests.need_helpers import point
from tests.test_demand_api import add_community


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


def add_sentences(*texts):
    area = add_community("Town", is_synthetic=True)
    ids = add_demand(area, *range(1, len(texts) + 1), is_synthetic=True)
    db.session.add_all(
        NeedPhrase(event_id=event_id, text=text)
        for event_id, text in zip(ids, texts, strict=True)
    )
    db.session.commit()

    return ids


def read_all(tmp_path, read=read_by_rules):
    return work(
        read,
        lambda _: point(0),
        threading.Event(),
        once=True,
        alive=tmp_path / "alive",
    )


def test_each_sentence_is_read_once(context, tmp_path):
    [dinner, thanks, strange] = add_sentences(
        "vegetarian dinner under $12 tonight, not pizza",
        "thanks, that worked",
        "zzz for $99999999999",
    )
    seen = []

    def read(text):
        seen.append(text)
        return read_by_rules(text)

    assert read_all(tmp_path, read) == 3
    assert read_all(tmp_path, read) == 0
    assert len(seen) == 3

    saved = db.session.get(NeedReading, dinner)
    assert saved.method == saving.METHOD
    assert (saved.asks, saved.category) == ("something", "meals")
    assert saved.category_sureness > 0
    assert saved.max_price_cents == 1200
    assert (saved.time_window, saved.days) == ("evening", "today")
    assert (saved.needs, saved.excluded) == (["vegetarian"], ["pizza"])
    assert db.session.get(NeedReading, thanks).asks == "nothing"
    # Nobody means such a price, and it does not fit the column.
    assert db.session.get(NeedReading, strange).max_price_cents is None


def test_another_method_reads_again(context, tmp_path, monkeypatch):
    [event] = add_sentences("dinner")
    read_all(tmp_path)
    monkeypatch.setattr(saving, "METHOD", "other-2")

    assert read_all(tmp_path, lambda _: read_by_rules("a gym")) == 1

    saved = db.session.scalars(select(NeedReading)).one()
    assert (saved.event_id, saved.method) == (event, "other-2")
    assert saved.category == "sports"


def test_a_reading_goes_with_its_event(context, tmp_path):
    [event, _] = add_sentences("dinner", "lunch")
    read_all(tmp_path)

    delete_event(event)
    db.session.commit()

    assert db.session.scalar(select(func.count(NeedReading.event_id))) == 1


def test_a_sentence_deleted_while_it_is_read(context):
    [event, other] = add_sentences("dinner", "lunch")

    def read(text):
        if db.session.get(NeedPhrase, event):
            delete_event(event)
            db.session.commit()
        return read_by_rules(text)

    with pytest.raises(IntegrityError):
        saving.read_batch(read, lambda _: point(0), 10, set())
    db.session.rollback()

    assert saving.read_batch(read, lambda _: point(0), 10, set()) == 1
    assert db.session.scalars(select(NeedReading.event_id)).all() == [other]


def test_one_strange_sentence_does_not_stop_the_others(
    context, tmp_path, caplog
):
    add_sentences("dinner", "secret words", "lunch")

    def read(text):
        if text.startswith("secret"):
            raise ValueError(text)
        return read_by_rules(text)

    with caplog.at_level(logging.INFO):
        assert read_all(tmp_path, read) == 2

    records = [vars(record) for record in caplog.records]
    logged = json.dumps(records, default=str)
    assert '"failed": 1' in logged
    assert "secret" not in logged


def test_the_reader_waits_for_the_database(context, tmp_path, monkeypatch):
    add_sentences("dinner")
    stop = threading.Event()
    waits = []
    monkeypatch.setattr(stop, "wait", lambda s: waits.append(s) or stop.set())
    monkeypatch.setattr(
        "app.needs.worker.read_batch",
        lambda *_: db.session.execute(text("SELECT * FROM missing")),
    )

    assert (
        work(
            read_by_rules,
            lambda _: point(0),
            stop,
            alive=tmp_path / "alive",
        )
        == 0
    )
    assert waits == [1]


def test_the_database_refuses_a_reading_without_a_sentence(context):
    [real] = add_demand(add_community(), 1)
    db.session.commit()

    with pytest.raises(IntegrityError, match="need_readings"):
        saving.save_readings(
            [saving.ReadSentence(real, read_by_rules("dinner"), point(0))]
        )
    db.session.rollback()
