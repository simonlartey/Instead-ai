"""How the order of opportunities is scored."""

import pytest

from app.models import GapDecision
from app.opportunities.scoring import Kind
from evaluation.opportunities import (
    ORDERS,
    Item,
    find_case,
    grade,
    score_order,
    sort_found,
)


def item(grade, score, *, asked=10, searched=10, kind="likely_gap"):
    return Item(
        case="x",
        grade=grade,
        asked=asked,
        searched=searched,
        found=0,
        not_found=10,
        known=1.0,
        score=score,
        kind=score and Kind(kind),
    )


@pytest.mark.parametrize(
    ("people", "unmet", "expected"),
    [(40, 100, 3), (80, 50, 3), (39, 100, 2), (20, 50, 1), (90, 0, 0)],
)
def test_a_grade_is_people_times_what_is_missing(people, unmet, expected):
    assert (
        grade({"recent_people": people, "unmet_percent": unmet}) == expected
    )


def test_the_best_order_scores_one():
    items = [item(1, 50), item(3, 90), item(0, 20)]

    assert score_order(items, ORDERS["version 2"]) == 1
    assert score_order(items, sort_found(lambda one: -one.score)) < 1


def test_what_is_not_found_costs_points():
    items = [item(3, 90), item(3, None)]

    assert score_order(items, ORDERS["version 2"]) < 1
    assert score_order(items, ORDERS["all needs, by people"]) == 1


def test_the_kinds_have_an_order():
    items = [
        item(1, 99, kind="said_no"),
        item(2, 80, kind="partly_covered"),
        item(3, 60),
    ]

    assert score_order(items, ORDERS["version 2"]) == 1
    assert score_order(items, ORDERS["version 2, mixed"]) < 1
    assert [one.grade for one in ORDERS["version 1"](items)] == [3, 1]
    assert [one.grade for one in ORDERS["version 2, mixed"](items)] == [
        2, 3, 1
    ]


def test_a_need_finds_its_story():
    case = {
        "category": "meals",
        "time_window": "evening",
        "max_price_cents": 2000,
        "needs": [],
        "days": [5, 6],
    }

    def need(**values):
        return GapDecision(
            **{
                "category": "meals",
                "time_window": "evening",
                "max_price_cents": 2000,
                "needs": [],
                "week_part": "weekend",
                "asked_at_least": 5,
                **values,
            }
        )

    assert find_case(need(), [case]) is case
    assert find_case(need(week_part="weekdays"), [case]) is None
    assert find_case(need(max_price_cents=1000), [case]) is None
    # Only sentences ask for it.
    assert find_case(need(asked_at_least=0), [case]) is None
