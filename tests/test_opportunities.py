"""What is missing in an area, how important it is and how sure we are."""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.demand.trends import Direction, Trend
from app.extensions import db
from app.gaps.decisions import make_decisions
from app.gaps.models import Decision
from app.models import DemandTotal, OpeningInterval, Opportunity
from app.opportunities.finding import (
    describe_need,
    list_opportunities,
    make_opportunities,
)
from app.opportunities.scoring import (
    Doubt,
    Parts,
    judge_sureness,
    score_parts,
)
from tests.test_gap_decisions import (  # noqa: F401
    NOW,
    SATURDAY,
    add_diner,
    answer,
    area,
    ask,
    request,
)


UNKNOWN = Trend(Direction.NOT_ENOUGH_DATA)
STEADY = Trend(Direction.STEADY, 12)


def find(area, now=NOW):  # noqa: F811
    make_decisions(now)
    make_opportunities(now)

    return list_opportunities(area)


def count_rows():
    return db.session.scalar(select(func.count()).select_from(Opportunity))


def score(**values):
    return score_parts(
        **{
            "asked": 20,
            "searched": 30,
            "found": 5,
            "not_found": 15,
            "trend": STEADY,
            **values,
        }
    )


# The formula


def test_the_parts_and_the_score():
    parts = score()

    # log(1 + 3 * 20 + 30) / log(1 + 300)
    assert parts == Parts(demand=79, unmet=75, trend=50)
    # (35 * 79 + 30 * 75 + 10 * 50) / 75
    assert parts.score == 74


def test_what_is_not_known_is_left_out():
    parts = score(found=0, not_found=0, trend=UNKNOWN)

    assert (parts.unmet, parts.trend) == (None, None)
    assert parts.score == parts.demand


def test_more_evidence_never_lowers_the_score():
    usual = score().score

    assert score(asked=40).score > usual
    assert score(searched=90).score > usual
    assert score(not_found=60).score > usual
    assert score(found=15).score < usual


def test_no_part_leaves_its_range():
    assert score(asked=9000).demand == 100

    for change, expected in ((40, 70), (900, 100), (-100, 0)):
        direction = Direction.UP if change > 0 else Direction.DOWN
        assert score(trend=Trend(direction, change)).trend == expected


@pytest.mark.parametrize(
    ("decision", "doubts", "expected"),
    [
        ("likely_gap", [], "high"),
        ("likely_gap", [Doubt.FEW_OFFERS], "medium"),
        ("likely_gap", [Doubt.FEW_OFFERS, Doubt.DAYS_MATTER], "low"),
        ("said_no", [Doubt.SUPPLY_NOT_KNOWN], "low"),
    ],
)
def test_how_sure(decision, doubts, expected):
    assert judge_sureness(Decision(decision), doubts) == expected


# From decisions to the table


def test_a_gap_becomes_an_opportunity(area):  # noqa: F811
    for name in ("One", "Two", "Three"):
        add_diner(area, name=name)

    request(area, range(12))
    ask(area, range(21), "search_completed")
    answer(area, range(10), "not_found")

    [item] = find(area)

    # 10 people asked and 20 searched, after rounding down.
    assert (item.demand, item.unmet, item.trend) == (69, 100, None)
    assert (item.score, item.score_version) == (83, 1)
    assert (item.sureness, item.doubts) == ("high", [])
    assert item.direction == "not_enough_data"
    assert describe_need(item.decision) == (
        "Food and meals, Evening (5 to 10 PM), Up to $20, weekdays"
    )


def test_each_doubt_has_a_name(area):  # noqa: F811
    # It opens only on the weekend, and its data is getting old.
    offer = add_diner(area, price=1500, age=50)
    db.session.execute(
        update(OpeningInterval)
        .where(
            OpeningInterval.location_id == offer.location_id,
            OpeningInterval.weekday < 5,
        )
        .values(opens=None, closes=None)
    )
    db.session.commit()
    request(area, range(6))
    [item] = find(area)

    assert item.decision.decision == "likely_gap"
    assert item.doubts == [
        "few_offers", "aging_data", "days_matter", "few_answers"
    ]
    assert item.sureness == "low"


def test_what_people_say_no_to_comes_last(area):  # noqa: F811
    add_diner(area)
    request(area, range(6))
    request(area, range(20), category="coffee")
    answer(area, range(20), "not_found", category="coffee")

    gap, said_no = find(area)

    assert said_no.score > gap.score
    assert said_no.decision.decision == "said_no"
    assert said_no.sureness == "low"
    assert said_no.doubts[0] == "supply_not_known"


def test_only_what_is_missing_counts(area):  # noqa: F811
    add_diner(area, price=1500)
    request(area, range(9))
    answer(area, range(9), "not_found")

    assert find(area) == []


def test_the_trend_of_the_category_counts(area):  # noqa: F811
    add_diner(area)
    request(area, range(6))

    for day in range(28):
        db.session.add(
            DemandTotal(
                community_id=area.id,
                day=date(2026, 11, 23) + timedelta(days=day),
                category="meals",
                time_window="any",
                signal="searched",
                people=20 if day >= 21 else 10,
                formula_version=1,
            )
        )

    db.session.commit()
    [item] = find(area)

    assert (item.direction, item.change_percent) == ("up", 100)
    assert item.trend == 100


def test_a_second_run_replaces_the_first(area):  # noqa: F811
    add_diner(area)
    request(area, range(6))
    [first] = find(area)
    make_opportunities(NOW)

    assert count_rows() == 1

    # The next day has its own. The old one stays with its decision.
    request(area, range(6), at=SATURDAY)
    later = find(area, NOW + timedelta(days=1))

    assert len({item.need_id for item in later}) == 2
    # The need keeps its ID, although it has a new row.
    assert first.need_id in {item.need_id for item in later}
    assert count_rows() == 3


def test_an_opportunity_goes_with_its_decision(area):  # noqa: F811
    add_diner(area)
    request(area, range(6))
    find(area)
    make_decisions(NOW)

    assert list_opportunities(area) == []


def test_the_database_refuses_a_sure_guess(area):  # noqa: F811
    add_diner(area)
    request(area, range(6))
    [item] = find(area)
    item.sureness = "medium"

    with pytest.raises(IntegrityError):
        db.session.flush()

    db.session.rollback()


def test_the_command(area, app):  # noqa: F811
    run = app.test_cli_runner().invoke
    assert "Nothing is known to be missing." in run(
        args=["opportunities", "find"]
    ).output

    add_diner(area)
    request(area, range(6))
    find(area)
    output = run(args=["opportunities", "find"]).output

    assert "Opportunities saved: 1." in output
    assert "likely_gap, sureness low (few_offers, few_answers)" in output
    assert "unmet not known, trend not known" in output
    assert "at least 5 people asked" in output
