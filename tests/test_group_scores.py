import json
from types import SimpleNamespace

import pytest

from app.needs.rules import read_by_rules
from evaluation import groups as command
from evaluation.group_scores import adjusted_rand, count_shown
from simulation.generate import generate
from simulation.stories import Split
from tests.need_helpers import point


def test_adjusted_rand():
    assert adjusted_rand([1, 1, 2, 2], ["b", "b", "a", "a"]) == 1
    assert adjusted_rand([1, 2, 3], [1, 2, 3]) == 1
    # The example of scikit-learn's documentation.
    assert adjusted_rand([0, 0, 1, 1], [0, 0, 1, 2]) == pytest.approx(
        0.571, abs=0.001
    )
    # Everything in one group is no better than chance.
    assert adjusted_rand([1, 1, 1, 1], [1, 1, 2, 2]) == 0


def test_only_groups_of_enough_people_are_shown():
    people = [f"person {number}" for number in range(6)]
    shown = count_shown(
        groups=[1] * 6 + [2] * 6 + [3],
        # The first group is mostly about 7. One person fills the second.
        subjects=[7, 7, 7, 7, 7, 8] + [9] * 6 + [8],
        people=people + ["the same person"] * 6 + ["person 1"],
    )

    assert (shown.groups, shown.large, shown.found) == (1, 1, 1)
    assert shown.purity == pytest.approx(5 / 6)
    assert shown.alone == 7


def make_file(tmp_path, split):
    """Read the smallest town with rules and simple vectors."""

    town = command.read_town(
        *generate("tiny", 1),
        split,
        read_by_rules,
        lambda text: point(len(text)),
    )
    path = tmp_path / f"{split}.json"
    path.write_text(json.dumps({"split": split, "towns": [town]}), "utf-8")

    return path, town


@pytest.fixture()
def without_density(monkeypatch):
    # The tests don't need scikit-learn.
    monkeypatch.setattr(
        command, "by_density", lambda *_, **__: command.by_category
    )


def test_the_methods_are_compared(tmp_path, capsys, without_density):
    path, town = make_file(tmp_path, Split.TUNING)

    assert town
    assert [item.week for item in town] == sorted(item.week for item in town)
    assert command.main(["compare", str(path)]) == 0
    output = capsys.readouterr().out
    assert "nearest center, needs, 0.35" in output
    # A category does not depend on the other sentences.
    lines = [row for row in output.splitlines() if row.startswith("category ")]
    assert all("another order 1.00" in line for line in lines[:2])


def test_a_sentence_that_asks_for_nothing_is_its_own_subject():
    phrase = {
        "text": "noodles everywhere",
        "group": "unrelated",
        "category": None,
    }
    event = {
        "id": "1",
        "occurred_at": "2027-02-20T10:00:00",
        "person_code": "x",
    }
    [sentence] = command.read_town(
        SimpleNamespace(arrivals=[{"event": event}, {"stop": "x"}]),
        SimpleNamespace(
            events=[{"event_id": "1", "split": "tuning", "phrase": phrase}]
        ),
        Split.TUNING,
        read_by_rules,
        lambda _: point(0),
    )

    assert sentence.subject == "nothing: noodles everywhere"


def test_the_final_stories_need_a_reason(
    tmp_path, monkeypatch, capsys, without_density
):
    uses = tmp_path / "uses.json"
    uses.write_text('{"note": "x", "uses": []}', "utf-8")
    monkeypatch.setattr(command, "FINAL_USES", uses)
    final, _ = make_file(tmp_path, Split.FINAL)
    choosing, _ = make_file(tmp_path, Split.CHOOSING)

    for arguments in (
        [str(final)],
        [str(final), "--final", " "],
        [str(choosing), "--final", "x"],
    ):
        with pytest.raises(SystemExit):
            command.main(["compare", *arguments])

    assert json.loads(uses.read_text("utf-8"))["uses"] == []
    assert "ARI" not in capsys.readouterr().out

    assert command.main(["compare", str(final), "--final", "chosen"]) == 0
    assert "chosen" in uses.read_text("utf-8")
    assert "scored: 1" in capsys.readouterr().out
