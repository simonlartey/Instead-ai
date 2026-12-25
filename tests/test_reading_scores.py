import json
from collections import Counter
from hashlib import sha256

import pytest

from app.demand.choices import Category
from app.needs.reading import Asks, Found, Reading
from evaluation import reading as command
from evaluation.reading_scores import score
from simulation.phrases import Phrase
from simulation.stories import Split


def phrase(text, category, price=None, needs=(), excluded=()):
    return Phrase(text, category, price, None, None, needs, excluded, "x")


def test_scores_can_be_checked_by_hand():
    readings = {
        "one": Reading(
            Asks.SOMETHING,
            Found("meals", ""),
            max_price_cents=Found(1000, ""),
            needs=(Found("quiet", ""), Found("wifi", "")),
            excluded=(Found("Bars", ""),),
        ),
        "two": Reading(Asks.NOT_SURE, max_price_cents=Found(500, "")),
        "three": Reading(Asks.SOMETHING, Found("meals", "")),
        "four": Reading(Asks.NOTHING),
    }
    scores = score(
        [
            phrase("one", "meals", 1000, ("quiet",), ("bar",)),
            phrase("two", "meals", 900),
            phrase("three", "coffee"),
            phrase("four", None),
        ],
        readings.__getitem__,
    )

    assert scores.f1 == {"coffee": 0, "meals": 0.5, "nothing": 1}
    assert scores.macro_f1 == 0.5
    assert scores.interval[0] <= 0.5 <= scores.interval[1]
    assert (scores.right, scores.not_sure) == (2, 1)

    price = scores.exact["price"]
    assert (price.right, price.stated, price.wrong) == (1, 2, 1)
    needs = scores.several["needs"]
    assert (needs.precision, needs.recall) == (0.5, 1)
    assert scores.several["excluded"].right == 1


@pytest.mark.parametrize("split", (Split.TUNING, Split.CHOOSING))
def test_each_sentence_counts_once(split):
    texts = [phrase.text for phrase in command.list_groups(split)["all"]]

    assert len(texts) == len(set(texts)) >= 70


def test_mistakes_on_the_choosing_sentences_are_not_shown(capsys):
    assert command.main([]) == 0
    assert "Wrong categories" in capsys.readouterr().out

    assert command.main(["--split", "choosing"]) == 0
    output = capsys.readouterr().out
    assert "macro-F1" in output
    assert "Wrong categories" not in output


def test_the_second_final_sentences_stay_the_same():
    digest = sha256(command.FINAL_SENTENCES.read_bytes()).hexdigest()
    counts = Counter(
        phrase.category
        for phrase in command.load_sentences(command.FINAL_SENTENCES)
    )

    assert digest.startswith("4a0f8aee0e0ae0d4")
    assert set(counts.values()) == {8}
    assert counts.keys() == {*Category, None}


def test_each_use_of_the_final_sentences_is_noted(
    monkeypatch, tmp_path, capsys
):
    uses = tmp_path / "final.json"
    uses.write_text('{"note": "x", "uses": []}', "utf-8")
    monkeypatch.setattr(command, "FINAL_USES", uses)

    assert command.note_final_use("one", uses) == 1
    assert command.note_final_use("two", uses) == 2
    assert [
        use["reason"] for use in json.loads(uses.read_text("utf-8"))["uses"]
    ] == ["one", "two"]

    # A missing file or a mistake in it is not a use.
    sentences = tmp_path / "final.txt"
    monkeypatch.setattr(command, "FINAL_SENTENCES", sentences)
    with pytest.raises(SystemExit):
        command.main(["--final", "three"])
    header = "category|dollars|time_window|needs|excluded|subject|days|text\n"
    sentences.write_text(header + "food|||||x||a sandwich\n", "utf-8")
    with pytest.raises(ValueError, match="a sandwich"):
        command.main(["--final", "three"])
    assert "three" not in uses.read_text("utf-8")

    row = "meals|12||quiet|pizza|x||quiet dinner for $12, not pizza\n"
    sentences.write_text(header + row, "utf-8")
    assert command.main(["--final", "three"]) == 0
    assert "Wrong categories" in capsys.readouterr().out
    assert "three" in uses.read_text("utf-8")

    with pytest.raises(SystemExit):
        command.main(["--final", " "])
    with pytest.raises(SystemExit):
        command.main(["--split", "final"])
