"""Sentences are for invented areas, and the database enforces it."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.demand.events import delete_event
from app.demand.totals import close_old_days
from app.extensions import db
from app.models import NeedPhrase
from tests.demand_helpers import add_demand
from tests.test_demand_api import add_community


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


def test_the_database_refuses_a_sentence_for_a_real_area(context):
    [real] = add_demand(add_community(), 1)
    [invented] = add_demand(
        add_community("Town", is_synthetic=True), 2, is_synthetic=True
    )

    for values, rule in (
        ({"event_id": real, "is_synthetic": True}, "fk_need_phrases_event"),
        (
            {"event_id": real, "is_synthetic": False},
            "ck_need_phrases_invented",
        ),
        ({"event_id": uuid4()}, "fk_need_phrases_event"),
        ({"event_id": invented, "text": "  "}, "ck_need_phrases_text"),
    ):
        db.session.add(NeedPhrase(**{"text": "soup", **values}))
        with pytest.raises(IntegrityError, match=rule):
            db.session.commit()
        db.session.rollback()

    db.session.add(NeedPhrase(event_id=invented, text="soup"))
    db.session.commit()


def test_a_sentence_goes_with_its_event(context):
    area = add_community("Town", is_synthetic=True)
    long_ago = datetime.now(timezone.utc) - timedelta(days=31)
    [event] = add_demand(area, 1, is_synthetic=True)
    [old] = add_demand(area, 2, is_synthetic=True, occurred_at=long_ago)
    db.session.add_all(
        NeedPhrase(event_id=event_id, text="soup") for event_id in (event, old)
    )
    db.session.commit()

    close_old_days()
    assert db.session.scalars(select(NeedPhrase.event_id)).all() == [event]

    delete_event(event)
    db.session.commit()
    assert db.session.scalar(select(func.count(NeedPhrase.event_id))) == 0


def test_sentences_have_one_table():
    # Requests and events of real people have no place for a sentence.
    for table in ("consumer_requests", "demand_events", "event_outbox"):
        assert "text" not in db.metadata.tables[table].columns
