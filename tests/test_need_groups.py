"""Groups in the database, with simple vectors and no model."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.demand.events import delete_event
from app.extensions import db
from app.gaps.decisions import make_decisions
from app.models import GapDecision, NeedGroup, NeedGroupMember, NeedPhrase
from app.needs import groups as module
from app.needs import saving
from app.needs.groups import choose_words, group_sentences, list_groups
from app.needs.rules import list_wanted_words, read_by_rules
from tests.demand_helpers import add_demand
from tests.need_helpers import point
from tests.test_demand_api import add_community


# The angle stands for the meaning.
RAMEN = ("ramen for dinner", 0)
SOUP = ("hot soup for dinner", 10)
BURGER = ("a burger for lunch", 90)


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


@pytest.fixture()
def town(context):
    return add_community("Town", is_synthetic=True)


def write(area, sentence, people, days_ago=1):
    text, degrees = sentence
    ids = add_demand(
        area,
        *people,
        is_synthetic=True,
        occurred_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
    )
    db.session.add_all(
        NeedPhrase(event_id=event_id, text=text) for event_id in ids
    )
    db.session.commit()
    saving.read_batch(read_by_rules, lambda _: point(degrees), 50, set())

    return ids


def group_of(event_id):
    return db.session.scalar(
        select(NeedGroupMember.group_id).where(
            NeedGroupMember.event_id == event_id
        )
    )


def test_similar_sentences_share_a_group(town):
    [ramen, *_] = write(town, RAMEN, range(1, 6))
    [soup] = write(town, SOUP, [6])
    [burger] = write(town, BURGER, [7])

    assert group_sentences() == 7
    assert group_of(ramen) == group_of(soup) != group_of(burger)

    # One person is too few to show.
    [(name, group)] = list_groups()
    assert (name, group.id) == ("Town", group_of(ramen))
    assert group.people_at_least == 5
    assert group.words == ["dinner", "ramen"]
    assert db.session.get(NeedGroup, group_of(burger)).words == []


def test_a_group_keeps_its_number(town):
    [first, *_] = write(town, RAMEN, range(1, 4), days_ago=9)
    [burger] = write(town, BURGER, [4], days_ago=8)
    group_sentences()
    numbers = (group_of(first), group_of(burger))
    assert group_sentences() == 0

    # The new ones come first in time, and the oldest is gone.
    [soup, *_] = write(town, SOUP, range(5, 9), days_ago=20)
    delete_event(first)
    db.session.commit()

    assert group_sentences() == 4
    assert (group_of(soup), group_of(burger)) == numbers
    assert db.session.get(NeedGroup, numbers[0]).people_at_least == 5


def test_a_group_goes_with_its_last_sentence(town):
    [event] = write(town, RAMEN, [1])
    group_sentences()
    old = group_of(event)
    delete_event(event)
    db.session.commit()
    group_sentences()
    assert db.session.scalar(select(func.count(NeedGroup.id))) == 0

    # Its number is not used again.
    [event] = write(town, RAMEN, [1])
    group_sentences()
    assert group_of(event) > old


def test_a_name_goes_when_too_few_people_are_left(town):
    events = write(town, RAMEN, range(1, 6))
    group_sentences()
    delete_event(events[0])
    db.session.commit()
    group_sentences()

    assert list_groups() == []
    assert db.session.scalars(select(NeedGroup.words)).all() == [[]]


def test_one_person_is_not_many(town):
    write(town, RAMEN, [1, 1, 1, 1, 1, 1])
    group_sentences()

    assert list_groups() == []


def test_areas_are_apart(town):
    other = add_community("Other town", is_synthetic=True)
    [here] = write(town, RAMEN, [1])
    [there] = write(other, RAMEN, [2])
    group_sentences()

    assert group_of(here) != group_of(there)


def test_a_sentence_that_asks_for_nothing_has_no_group(town):
    write(town, ("thanks, that worked", 0), [1])

    assert group_sentences() == 0


def test_another_method_starts_new_groups(town, monkeypatch):
    [event] = write(town, RAMEN, [1])
    group_sentences()
    old = group_of(event)
    monkeypatch.setattr(module, "GROUP_METHOD", "other-2")

    assert group_sentences() == 1
    assert group_of(event) != old


def test_groups_exist_only_for_invented_areas(context):
    values = {"method": "x", "category": "meals", "needs": []}
    real = add_community()

    for is_synthetic in (True, False):
        db.session.add(
            NeedGroup(community_id=real, is_synthetic=is_synthetic, **values)
        )
        with pytest.raises(IntegrityError):
            db.session.flush()
        db.session.rollback()


def test_groups_do_not_change_a_decision_about_gaps(town):
    write(town, RAMEN, range(1, 8))

    def decide():
        make_decisions()
        return db.session.execute(
            select(GapDecision.decision, GapDecision.wrote_at_least)
        ).all()

    before = decide()
    group_sentences()

    assert list_groups()
    assert decide() == before == [("unclear", 5)]


def test_the_command_shows_only_large_groups(town, app):
    write(town, RAMEN, range(1, 6))
    write(town, BURGER, [6])
    output = app.test_cli_runner().invoke(args=["needs", "group"]).output

    assert "New sentences in groups: 6." in output
    assert "Food and meals: dinner, ramen, at least 5 people" in output
    assert "burger" not in output


def test_words_of_a_name():
    people = [{"ramen", "dinner"}] * 5 + [{"dinner"}, {"Oak Street"}]

    assert choose_words(people, 5) == ["dinner", "ramen"]
    assert choose_words(people, 6) == ["dinner"]


def test_words_say_what_is_wanted():
    assert list_wanted_words(
        "looking for vegan ramen under $12 tonight, not pizza"
    ) == {"vegan", "ramen"}
