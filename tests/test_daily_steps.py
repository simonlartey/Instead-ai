"""The daily steps together, and what groups may add to an opportunity."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.extensions import db
from app.gaps.decisions import make_decisions
from app.models import GapDecision, NeedGroup, Opportunity
from app.opportunities import daily
from app.opportunities.daily import run_daily_steps
from app.opportunities.finding import (
    list_opportunities,
    list_related_groups,
    make_opportunities,
)
from tests.test_gap_decisions import (  # noqa: F401
    NOW,
    add_diner,
    area,
    request,
)
from tests.test_need_groups import write


RAMEN = ("ramen for dinner", 0)


@pytest.fixture()
def gap(area):  # noqa: F811
    add_diner(area)
    request(area, range(6))

    return area


def write_about_ramen(gap, people):
    # The demand helpers use the real clock, so the day may differ.
    write(gap.id, RAMEN, people)


def test_the_steps_run_in_order(gap):
    write_about_ramen(gap, range(100, 107))
    result = run_daily_steps(NOW)

    assert result.grouped_sentences == 7
    assert result.opportunities == 1
    [item] = list_opportunities(gap)
    [group] = list_related_groups(item.decision)
    assert (group.words, group.people_at_least) == (["dinner", "ramen"], 5)


def test_a_repeated_run_changes_nothing(gap):
    write_about_ramen(gap, range(100, 107))
    run_daily_steps(NOW)

    def read():
        db.session.expire_all()
        return [
            (item.need_id, item.score, item.doubts)
            for item in list_opportunities(gap)
        ], db.session.scalars(select(NeedGroup.id)).all()

    before = read()
    assert run_daily_steps(NOW).grouped_sentences == 0
    assert read() == before
    assert db.session.scalar(select(func.count(GapDecision.id))) == (
        db.session.scalar(select(func.count(Opportunity.decision_id)))
    )


def test_groups_never_change_a_score(gap):
    make_decisions(NOW)
    make_opportunities(NOW)
    [before] = [
        (item.score, item.demand, item.unmet, item.sureness, item.doubts)
        for item in list_opportunities(gap)
    ]
    write_about_ramen(gap, range(100, 150))
    run_daily_steps(NOW)
    [item] = list_opportunities(gap)

    assert list_related_groups(item.decision)
    assert before == (
        item.score, item.demand, item.unmet, item.sureness, item.doubts
    )


def test_only_groups_that_fit_and_are_large_are_related(gap):
    run_daily_steps(NOW)
    [item] = list_opportunities(gap)

    def add(people=10, category="meals", needs=()):
        db.session.add(
            NeedGroup(
                community_id=gap.id,
                method="x",
                category=category,
                needs=list(needs),
                people_at_least=people,
                words=[],
            )
        )

    add(people=0)
    add(category="coffee")
    add(needs=["delivery"])
    db.session.commit()
    assert list_related_groups(item.decision) == []

    for people in (5, 20, 10, 15):
        add(people)

    db.session.commit()
    shown = [
        group.people_at_least for group in list_related_groups(item.decision)
    ]
    assert shown == [20, 15, 10]


def test_a_failed_step_stops_the_rest(gap, monkeypatch):
    run_daily_steps(NOW)

    def fail(now):
        raise RuntimeError

    monkeypatch.setattr(daily, "make_decisions", fail)

    with pytest.raises(RuntimeError):
        run_daily_steps(NOW + timedelta(days=1))

    db.session.rollback()
    assert len(list_opportunities(gap)) == 1


def test_the_command(gap, app):
    result = app.test_cli_runner().invoke(args=["daily"])

    assert result.exit_code == 0
    assert "New sentences in groups: 0." in result.output
    assert "Opportunities saved: " in result.output
