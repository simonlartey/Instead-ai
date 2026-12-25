"""Scoring the decisions about gaps."""

import json

import pytest
from sqlalchemy import func, select

from app.catalog.facts import Answer
from app.demand.choices import Category, TimeWindow
from app.extensions import db
from app.gaps.decisions import DecidedNeed
from app.gaps.evidence import Evidence, GroupedNeed, WeekPart
from app.gaps.models import Decision
from app.gaps.supply import Cover, Supply
from app.models import CatalogOffering, Community
from evaluation import gaps as command
from simulation.generate import generate
from simulation.load import load_towns
from simulation.stories import Split, Truth


CASE = {
    "id": "one",
    "truth": "gap",
    "category": "meals",
    "time_window": "evening",
    "max_price_cents": 2000,
    "needs": [],
    "days": [0, 1, 2, 3, 4],
}


def make(week_part=WeekPart.WEEKDAYS, evidence=None, **values):
    need = GroupedNeed(
        Category.MEALS, TimeWindow.EVENING, week_part, 2000, ()
    )._replace(**values)

    return DecidedNeed(
        need,
        evidence or Evidence(asked=set("abcde")),
        Supply(Cover.NONE, (), (), ()),
        Decision.LIKELY_GAP,
    )


def test_only_the_same_need_answers_a_case():
    assert command.judge(CASE, [make()]).is_called_gap

    for other in (
        make(WeekPart.WEEKEND),
        make(max_price_cents=3500),
        make(time_window=None),
        make(category=Category.COFFEE),
        make(evidence=Evidence(wrote=set("abcde"))),
    ):
        assert not command.judge(CASE, [other]).decisions


def judged(truth, *decisions):
    return command.Judged(
        "one", truth, frozenset(decisions), frozenset(), False
    )


def test_precision_and_recall():
    result = command.score(
        [
            judged(Truth.GAP, Decision.LIKELY_GAP),
            # Too few people, so nothing was decided.
            judged(Truth.GAP),
            judged(Truth.PARTIAL, Decision.LIKELY_GAP),
            judged(Truth.UNKNOWN, Decision.SUPPLY_UNKNOWN),
        ],
        lambda item: item.is_called_gap,
    )

    assert result == (1, 2, 2)
    assert (result.precision, result.recall) == (0.5, 0.5)
    assert command.Score(0, 0, 0).precision is None
    assert command.Score(0, 0, 0).recall is None


@pytest.mark.parametrize(
    ("searched", "found", "not_found", "expected"),
    [(5, 2, 3, True), (4, 2, 3, False), (5, 3, 2, False), (9, 0, 4, False)],
)
def test_the_simple_way_uses_only_searches(
    searched, found, not_found, expected
):
    evidence = Evidence(
        searched=set(range(searched)),
        found=set(range(found)),
        not_found=set(range(10, 10 + not_found)),
    )

    assert command.is_gap_by_searches(evidence) is expected


def test_damaged_data_never_makes_a_false_gap(app, monkeypatch):
    monkeypatch.setattr(command, "SHARES", (0.5,))

    with app.app_context():
        result = command.run("tiny", 1, Split.TUNING, 2)

        # The towns are gone again.
        assert db.session.scalar(select(func.count(Community.id))) == 0

    assert {item.case for item in result.judged} >= {"enough-1"}
    assert result.leaked == []
    assert len(result.damaged) == 5

    for name, items in result.damaged.items():
        if "missing" not in name:
            assert not any(
                item.is_called_gap and item.truth != Truth.GAP
                for item in items
            ), name


def test_damage_is_put_back(app):
    with app.app_context():
        load_towns(generate("tiny", 1)[0])
        community = db.session.scalars(select(Community)).first()
        offers = command._list_offers(community)
        prices = select(CatalogOffering.id, CatalogOffering.price_cents)
        before = set(db.session.execute(prices).tuples())

        for damage in command.DAMAGES.values():
            again = command.decide_with_damage(
                community, [make()], damage, offers
            )
            assert all(
                Answer.YES not in offer.fits.values()
                for offer in again[0].supply.offers
            )
            assert set(db.session.execute(prices).tuples()) == before


def test_final_scores_need_a_reason_and_are_noted(
    app, monkeypatch, tmp_path, capsys
):
    uses = tmp_path / "final.json"
    uses.write_text('{"uses": []}', "utf-8")
    monkeypatch.setattr(command, "FINAL_USES", uses)
    splits = []

    def run(profile, seed, split, rounds):
        splits.append(split)

        return command.Run([judged(Truth.GAP, Decision.LIKELY_GAP)], {}, [])

    monkeypatch.setattr(command, "run", run)
    monkeypatch.setattr(command, "create_app", lambda: app)

    with pytest.raises(SystemExit):
        command.main(["--final", " "])

    assert command.main(["--seeds", "1"]) == 0
    assert json.loads(uses.read_text("utf-8"))["uses"] == []
    assert command.main(["--final", "all chosen", "--seeds", "1"]) == 0
    assert splits == [Split.CHOOSING, Split.FINAL]
    assert "all chosen" in uses.read_text("utf-8")
    assert "recall 1.00 (1 of 1)" in capsys.readouterr().out
