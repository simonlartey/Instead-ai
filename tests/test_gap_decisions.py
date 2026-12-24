"""Which needs are called a gap, and what is saved about them."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.demand.choices import Category, TimeWindow
from app.demand.models import EventType
from app.extensions import db
from app.gaps.decisions import decide, make_decisions
from app.gaps.evidence import Evidence, GroupedNeed, WeekPart
from app.gaps.supply import Cover
from app.models import (
    BusinessLocation,
    Community,
    DemandEvent,
    GapDecision,
    NeedPhrase,
    NeedReading,
    PersonCode,
)
from app.needs.saving import METHOD
from tests.catalog_helpers import add_location, add_offer


# A Wednesday, 8 AM in New York.
NOW = datetime(2026, 12, 23, 13, tzinfo=timezone.utc)
FRIDAY = datetime(2026, 12, 18, 23, tzinfo=timezone.utc)
SATURDAY = FRIDAY + timedelta(days=1)

NEED = GroupedNeed(
    Category.MEALS, TimeWindow.EVENING, WeekPart.WEEKDAYS, 2000, ()
)


@pytest.fixture()
def area(app):
    with app.app_context():
        community = Community(
            name="Testville",
            latitude=44.5,
            longitude=-69.6,
            radius_km=10,
            time_zone="America/New_York",
            minimum_group_size=5,
            is_synthetic=True,
        )
        db.session.add(community)
        db.session.commit()
        yield community


def ask(
    area,
    people,
    kind=EventType.NEED_REQUESTED,
    at=FRIDAY,
    reading=None,
    **values,
):
    """Save one event for each of these people."""

    for number in people:
        code = f"{number:064}"

        if db.session.get(PersonCode, code) is None:
            db.session.add(PersonCode(code=code))
            db.session.flush()

        event = DemandEvent(
            **{
                "id": uuid4(),
                "schema_version": 1,
                "event_type": kind,
                "source": "simulator",
                "community_id": area.id,
                "is_synthetic": True,
                "person_code": code,
                "category": "meals",
                "needs": [],
                "currency": "USD",
                "occurred_at": at,
                **values,
            }
        )
        db.session.add(event)
        db.session.flush()

        if reading is not None:
            db.session.add(NeedPhrase(event_id=event.id, text="Food!"))
            db.session.flush()
            db.session.add(
                NeedReading(
                    **{
                        "event_id": event.id,
                        "method": METHOD,
                        "asks": "something",
                        "category": "meals",
                        "category_sureness": 0.5,
                        "needs": [],
                        "excluded": [],
                        **reading,
                    }
                )
            )

    db.session.commit()


def answer(area, people, outcome, **values):
    ask(area, people, EventType.RESULT_FEEDBACK, outcome=outcome, **values)


def request(area, people, **values):
    ask(
        area,
        people,
        **{"budget_cents": 2000, "time_window": "evening", **values},
    )


def add_diner(area, name="Diner", price=3000, age=0, **values):
    place = add_location(
        area.id,
        name=name,
        is_synthetic=True,
        hours=dict.fromkeys(range(7), ["11:00-23:00"]),
    )
    db.session.get(BusinessLocation, place).hours_confirmed_at = NOW

    return add_offer(
        place,
        **{
            "is_synthetic": True,
            "source": "simulator",
            "availability": "available",
            "price_cents": price,
            "confirmed_at": NOW - timedelta(days=age),
            **values,
        },
    )


def decisions():
    make_decisions(NOW)

    return db.session.scalars(
        select(GapDecision).order_by(GapDecision.week_part.desc())
    ).all()


# The rule


@pytest.mark.parametrize(
    ("cover", "found", "not_found", "expected"),
    [
        (Cover.FULL, 0, 9, "matched"),
        (Cover.SOME_DAYS, 0, 9, "matched"),
        (Cover.FAR_AWAY, 0, 9, "matched"),
        (Cover.NONE, 0, 0, "likely_gap"),
        (Cover.NONE, 4, 0, "likely_gap"),
        (Cover.NONE, 6, 6, "likely_gap"),
        (Cover.NONE, 6, 5, "unclear"),
        (Cover.UNKNOWN, 0, 0, "supply_unknown"),
        (Cover.UNKNOWN, 0, 4, "supply_unknown"),
        (Cover.UNKNOWN, 6, 6, "supply_unknown"),
        (Cover.UNKNOWN, 5, 6, "said_no"),
    ],
)
def test_answers_only_make_the_result_more_careful(
    cover, found, not_found, expected
):
    evidence = Evidence(
        asked=set("abcde"),
        found={f"yes {number}" for number in range(found)},
        not_found={f"no {number}" for number in range(not_found)},
    )

    assert decide(NEED, cover, evidence, 5) == expected


@pytest.mark.parametrize("cover", Cover)
def test_sentences_alone_are_always_unclear(cover):
    evidence = Evidence(asked=set("abcd"), wrote=set("abcdefghij"))

    assert decide(NEED, cover, evidence, 5) == "unclear"


def test_something_else_can_not_be_compared():
    need = NEED._replace(category=Category.OTHER)

    assert decide(need, Cover.NONE, Evidence(set("abcde")), 5) == "unclear"


# From events to the table


def test_a_gap_keeps_its_evidence(area):
    offer = add_diner(area)
    request(area, range(7))
    ask(area, range(12), EventType.SEARCH_COMPLETED)
    answer(area, range(6), "not_found")

    [row] = decisions()

    assert row.decision == "likely_gap"
    assert (row.category, row.time_window) == ("meals", "evening")
    assert (row.week_part, row.max_price_cents) == ("weekdays", 2000)
    assert (row.cover, row.offers, row.known_offers) == ("none", 1, 1)
    assert row.checked_offers == [
        {
            "offering_id": offer.id,
            "distance_meters": 0,
            "fits": dict.fromkeys("01234", "no"),
            "problems": {"price": {"answer": "no", "reason": "over_budget"}},
        }
    ]
    # 7, 12 and 6 people, rounded down to a multiple of 5.
    assert row.asked_at_least == 5
    assert row.searched_at_least == 10
    assert row.not_found_at_least == 5
    assert row.found_at_least == row.wrote_at_least == 0
    assert row.day.isoformat() == "2026-12-22"


def test_many_answers_do_not_overrule_the_catalog(area):
    add_diner(area, price=1500)
    request(area, range(6))
    answer(area, range(20), "not_found")

    [row] = decisions()

    assert (row.decision, row.cover) == ("matched", "full")
    assert row.not_found_at_least == 20


def test_missing_and_old_data_make_no_gap(area):
    request(area, range(6))
    assert [row.decision for row in decisions()] == ["supply_unknown"]

    add_diner(area, price=None)
    assert [row.decision for row in decisions()] == ["supply_unknown"]

    add_diner(area, name="Old", age=400)
    answer(area, range(6), "not_found")
    [row] = decisions()
    assert (row.decision, row.known_offers) == ("said_no", 0)


def test_small_groups_are_not_saved(area):
    request(area, range(4))
    ask(area, range(50), EventType.SEARCH_COMPLETED)

    assert decisions() == []

    # The same person again is not one more.
    request(area, [0, 0, 1])
    assert decisions() == []

    request(area, [4])
    assert len(decisions()) == 1


def test_days_and_nights_are_local(area):
    # Friday, 7 PM. Saturday, 7 PM. Monday, 2 AM: still Sunday night.
    request(area, range(5))
    request(area, range(5), at=SATURDAY)
    request(
        area,
        range(5),
        at=datetime(2026, 12, 21, 7, tzinfo=timezone.utc),
        time_window="late_night",
    )

    rows = {(row.time_window, row.week_part) for row in decisions()}

    assert rows == {
        ("evening", "weekdays"),
        ("evening", "weekend"),
        ("late_night", "weekend"),
    }


def test_only_four_finished_weeks_count(area):
    # Midnight in New York is 5 AM here.
    today = datetime(2026, 12, 23, 5, tzinfo=timezone.utc)
    request(area, range(5), at=today)
    request(area, range(5), at=today - timedelta(days=28, seconds=1))
    assert decisions() == []

    request(area, range(3), at=today - timedelta(seconds=1))
    request(area, range(3, 5), at=today - timedelta(days=28))
    assert len(decisions()) == 1


def test_searches_belong_to_needs_like_them(area):
    request(area, range(5), needs=["delivery"])
    ask(area, range(5), EventType.SEARCH_COMPLETED)
    ask(
        area,
        range(5),
        EventType.SEARCH_COMPLETED,
        needs=["delivery"],
        time_window="late_night",
    )
    assert decisions()[0].searched_at_least == 0

    ask(area, range(5), EventType.SEARCH_COMPLETED, needs=["delivery"])
    assert decisions()[0].searched_at_least == 5


def test_the_last_answer_of_a_person_counts(area):
    request(area, range(5))
    answer(area, range(5), "not_found")
    answer(area, range(5), "found", at=FRIDAY + timedelta(minutes=5))

    [row] = decisions()

    assert (row.found_at_least, row.not_found_at_least) == (5, 0)


def test_sentences_are_counted_apart(area):
    add_diner(area)
    reading = {"max_price_cents": 1200, "time_window": "evening"}
    ask(area, range(10), category="other", reading=reading)

    [row] = decisions()
    assert (row.decision, row.cover) == ("unclear", "none")
    assert (row.asked_at_least, row.wrote_at_least) == (0, 10)
    # The choice that includes $12.
    assert row.max_price_cents == 2000

    request(area, range(20, 25))
    [row] = decisions()
    assert row.decision == "likely_gap"
    assert (row.asked_at_least, row.wrote_at_least) == (5, 10)


@pytest.mark.parametrize(
    "reading",
    [
        {"asks": "nothing", "category": None, "category_sureness": None},
        {"asks": "not_sure", "category": None, "category_sureness": None},
        {"method": "older"},
        # No choice includes it.
        {"max_price_cents": 50_000},
    ],
)
def test_some_sentences_do_not_count(area, reading):
    ask(area, range(10), category="other", reading=reading)

    assert decisions() == []


def test_a_sentence_can_name_the_weekend(area):
    ask(area, range(5), category="other", reading={"days": "weekend"})
    ask(area, range(5), category="other", reading={"days": "today"})

    assert [row.week_part for row in decisions()] == ["weekend", "weekdays"]


def test_running_again_replaces_the_day(area):
    request(area, range(5))
    assert make_decisions(NOW) == make_decisions(NOW) == 1
    assert db.session.scalar(select(func.count(GapDecision.id))) == 1

    # The next day is saved beside it, until the older one expires.
    make_decisions(NOW + timedelta(days=1))
    assert db.session.scalar(select(func.count(GapDecision.id))) == 2
    make_decisions(NOW + timedelta(days=182))
    assert db.session.scalar(select(func.count(GapDecision.id))) == 0


def test_the_database_refuses_a_gap_without_a_reason(area):
    request(area, range(5))
    [row] = decisions()
    assert row.cover == "unknown"
    row.decision = "likely_gap"

    with pytest.raises(IntegrityError, match="ck_gap_decisions_gap"):
        db.session.commit()

    db.session.rollback()


def test_decisions_go_with_their_area(area):
    request(area, range(5))
    assert len(decisions()) == 1
    db.session.execute(delete(DemandEvent))
    db.session.execute(delete(Community))

    assert db.session.scalar(select(func.count(GapDecision.id))) == 0
    db.session.rollback()


def test_the_command_says_what_it_saved(app, area):
    request(area, range(5))
    # The events have to be in the last four weeks of the real clock.
    db.session.execute(
        DemandEvent.__table__.update().values(
            occurred_at=datetime.now(timezone.utc) - timedelta(days=3)
        )
    )
    db.session.commit()

    result = app.test_cli_runner().invoke(args=["gaps", "find"])

    assert result.exit_code == 0
    assert "Decisions saved: 1." in result.output
    assert "Testville: supply_unknown 1" in result.output
