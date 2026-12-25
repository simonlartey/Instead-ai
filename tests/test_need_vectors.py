"""Saving the meaning of sentences, with simple vectors and no model."""

import pytest
from sqlalchemy import func, select

from app.demand.events import delete_event
from app.extensions import db
from app.models import NeedPhrase, NeedVector
from app.needs import saving
from app.needs.rules import read_by_rules
from app.needs.similar import find_similar
from tests.demand_helpers import add_demand
from tests.need_helpers import point
from tests.test_demand_api import add_community


# The angle stands for the meaning.
SENTENCES = {
    "ramen at midnight": 0,
    "noodles after midnight": 10,
    "late soup": 25,
    "fix my bike": 90,
}


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


def encode(text):
    return point(SENTENCES[text])


def add_sentences(*texts, area="Town"):
    community = add_community(area, is_synthetic=True)
    ids = add_demand(community, *range(1, len(texts) + 1), is_synthetic=True)
    db.session.add_all(
        NeedPhrase(event_id=event_id, text=text)
        for event_id, text in zip(ids, texts, strict=True)
    )
    db.session.commit()

    return ids


def read_all():
    return saving.read_batch(read_by_rules, encode, 50, set())


def test_a_vector_is_saved_with_the_reading(context):
    [event] = add_sentences("noodles after midnight")

    assert read_all() == 1
    assert read_all() == 0

    saved = db.session.get(NeedVector, event)
    assert saved.method == saving.VECTOR_METHOD
    assert saved.vector == pytest.approx(point(10), abs=1e-6)


def test_another_model_makes_the_vectors_again(context, monkeypatch):
    add_sentences("late soup", "fix my bike")
    read_all()
    monkeypatch.setattr(saving, "VECTOR_METHOD", "other-model")

    assert read_all() == 2
    assert set(db.session.scalars(select(NeedVector.method))) == {
        "other-model"
    }


def test_a_vector_goes_with_its_sentence(context):
    [event, other] = add_sentences("late soup", "fix my bike")
    read_all()

    delete_event(event)
    db.session.commit()

    assert db.session.scalars(select(NeedVector.event_id)).all() == [other]


def test_a_vector_that_does_not_fit_leaves_no_reading(context):
    add_sentences("late soup")

    with pytest.raises(Exception, match="expected 384 dimensions"):
        saving.read_batch(read_by_rules, lambda _: [1.0], 50, set())
    db.session.rollback()

    assert db.session.scalar(select(func.count(NeedVector.event_id))) == 0
    assert len(saving.find_unread(10)) == 1


def test_similar_sentences_come_first(context):
    ids = dict(zip(SENTENCES, add_sentences(*SENTENCES), strict=True))
    # The same sentence in another area is not mixed in.
    add_sentences("ramen at midnight", area="Other town")
    read_all()

    found = find_similar(ids["ramen at midnight"], limit=2)

    assert [item.event_id for item in found] == [
        ids["noodles after midnight"],
        ids["late soup"],
    ]
    assert found[0].similarity == pytest.approx(0.985, abs=0.001)
    assert len(find_similar(ids["fix my bike"])) == 3


def test_vectors_of_two_models_are_not_compared(context, monkeypatch):
    [old, new] = add_sentences("ramen at midnight", "late soup")
    read_all()
    db.session.get(NeedVector, old).method = "older-model"
    db.session.commit()

    assert find_similar(new) == []
