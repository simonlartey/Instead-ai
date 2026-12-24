"""The invented towns as files. No database is needed."""

import ast
import json
import os
import subprocess
import sys
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app.demand.choices import Category
from evaluation.answers import load_answers
from simulation import generate as generator
from simulation.files import count, make_files
from simulation.demand import SPIKE_DAY
from simulation.generate import generate
from simulation.stories import CASES, Split, Truth


ROOT = Path(__file__).parents[1]

# If this changes on purpose, raise VERSION in simulation/profiles.py.
TINY_CHECKSUM = (
    "6181d4bea098be98ca302473f12ffd75"
    "f743c25c80bacfab238a8ff7c9d79472"
)


@pytest.fixture(scope="module")
def demo():
    return generate("demo", 1)


@pytest.fixture(scope="module")
def tiny():
    return generate("tiny", 1)


def events_of(world):
    return {
        item["event"]["id"]: item["event"]
        for item in world.arrivals
        if "event" in item
    }


# The same towns every time


def test_the_same_seed_makes_the_same_files(tmp_path):
    first = make_files("tiny", 1, tmp_path / "first")
    second = make_files("tiny", 1, tmp_path / "second")

    assert first == second
    assert first["checksum"] == TINY_CHECKSUM
    assert make_files("tiny", 2, tmp_path)["checksum"] != TINY_CHECKSUM

    for file in (tmp_path / "first").rglob("*.json*"):
        copy = tmp_path / "second" / file.relative_to(tmp_path / "first")
        assert file.read_bytes() == copy.read_bytes()


@pytest.mark.parametrize("hash_seed", ("0", "123"))
def test_the_order_of_sets_does_not_matter(tmp_path, hash_seed):
    result = subprocess.run(
        [sys.executable, "-m", "simulation", "make", "--folder", tmp_path],
        cwd=ROOT,
        env={**os.environ, "PYTHONHASHSEED": hash_seed},
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert TINY_CHECKSUM in result.stdout


def test_the_sizes(tiny, demo):
    assert 100 <= count(tiny[0])["events"] <= 500
    assert 5_000 <= count(demo[0])["events"] <= 20_000
    assert count(demo[0])["towns"] == 2


# The answers stay apart


def test_the_answers_belong_to_the_towns(tmp_path, tiny):
    manifest = make_files("tiny", 1, tmp_path)
    key = load_answers(tmp_path / "answers")
    world, _ = tiny

    assert key.world == manifest["checksum"]
    assert key.events.keys() == events_of(world).keys()
    assert {case.truth for case in key.cases} == set(Truth)
    places = [case.importance for case in key.cases if case.importance]
    assert sorted(places) == list(range(1, len(places) + 1))


def test_the_towns_hold_only_known_fields(demo):
    world, _ = demo

    assert {key for item in world.arrivals for key in item} == {
        "arrived_at",
        "event",
        "stops_sharing",
    }
    assert {key for event in events_of(world).values() for key in event} == {
        "id",
        "schema_version",
        "town",
        "event_type",
        "person_code",
        "category",
        "budget_cents",
        "currency",
        "time_window",
        "needs",
        "outcome",
        "occurred_at",
    }


def test_no_file_of_the_towns_names_a_story_or_an_answer(
    tmp_path, demo
):
    make_files("demo", 1, tmp_path)
    words = {
        *(case.id for case in CASES),
        *(case.story for case in CASES),
        *Truth,
        *Split,
        "truth",
    }
    world, _ = demo
    outside = json.dumps([world.towns, world.arrivals]).lower()
    values = {
        text
        for part in outside.split('"')
        for text in (part, *part.split(), *part.split("-"))
    }

    # Two stories have the name of a category of the app.
    assert values & words <= set(Category)

    everything = "".join(
        file.read_text("utf-8") for file in (tmp_path / "world").iterdir()
    )
    assert not [
        word
        for word in words
        if ("_" in word or "-" in word) and word in everything
    ]


def test_names_of_stories_and_answers_change_nothing(monkeypatch, tiny):
    monkeypatch.setattr(
        generator,
        "CASES",
        tuple(
            replace(case, story="x", truth=Truth.UNKNOWN, unmet_percent=0)
            for case in CASES
        ),
    )

    assert generate("tiny", 1)[0] == tiny[0]


def test_ids_do_not_group_the_stories(demo):
    _, answers = demo
    # These are sorted by their ID.
    cases = [event["case"] for event in answers.events]
    same = sum(
        one == other for one, other in zip(cases, cases[1:], strict=False)
    ) / len(cases)
    expected = sum(
        (number / len(cases)) ** 2 for number in Counter(cases).values()
    )

    assert same == pytest.approx(expected, abs=0.02)


def imports_of(file):
    for node in ast.walk(ast.parse(file.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield node.module


def test_only_the_evaluation_can_read_the_answers():
    for file in (ROOT / "app").rglob("*.py"):
        packages = {name.split(".")[0] for name in imports_of(file) if name}
        assert packages.isdisjoint({"simulation", "evaluation"}), file

    for file in (ROOT / "simulation").rglob("*.py"):
        assert not [
            name
            for name in imports_of(file)
            if name and name.startswith("evaluation")
        ]


# Stories


def test_each_story_is_in_one_split():
    splits = {}

    for case in CASES:
        splits.setdefault(case.story, set()).add(case.split)

    assert len(splits) == 7
    assert all(len(found) == 1 for found in splits.values())

    # Each split has something that is missing and something that is not.
    for split in Split:
        truths = {case.truth for case in CASES if case.split == split}
        assert {Truth.GAP, Truth.NO_GAP} <= truths


def test_every_group_is_as_large_as_planned(tiny, demo):
    for _, answers in (tiny, demo):
        for case in answers.cases:
            assert case["can_be_shown"] is (case["id"] != "sparse-3")
            assert (case["importance"] is not None) is (
                case["unmet_percent"] > 0 and case["can_be_shown"]
            )


def test_the_pattern_in_time(demo):
    world, answers = demo
    mine = {
        event["event_id"]
        for event in answers.events
        if event["case"] == "pattern-1"
    }
    events = events_of(world)
    days = Counter(
        datetime.fromisoformat(events[event_id]["occurred_at"]).date()
        for event_id in mine
    )
    last = date.fromisoformat(answers.notes["last_day"])

    assert days.most_common(1)[0][0] == last - timedelta(days=SPIKE_DAY)
    assert answers.notes["spike_day"] == str(last - timedelta(days=SPIKE_DAY))
    assert len(answers.notes["lost_days"]) == 2
    assert not any(
        days[date.fromisoformat(day)] for day in answers.notes["lost_days"]
    )

    del days[last - timedelta(days=SPIKE_DAY)]
    weekend = sum(n for day, n in days.items() if day.weekday() >= 4) / 3
    midweek = sum(n for day, n in days.items() if day.weekday() < 4) / 4
    assert weekend > 2 * midweek

    weeks = Counter()
    for day, number in days.items():
        weeks[(last - day).days // 7] += number
    assert weeks[5] + weeks[6] > 1.5 * (weeks[0] + weeks[11])


@pytest.mark.parametrize("profile", ("tiny", "demo"))
def test_delivery_is_mixed_up(profile, request):
    world, answers = request.getfixturevalue(profile)
    arrived = [item["event"] for item in world.arrivals if "event" in item]
    times = [event["occurred_at"] for event in arrived]
    ids = Counter(event["id"] for event in arrived)
    stopped = {
        item["stops_sharing"]: item["arrived_at"]
        for item in world.arrivals
        if "stops_sharing" in item
    }

    assert times != sorted(times)
    assert max(ids.values()) == 2
    assert sorted(stopped) == answers.notes["stopped_sharing"] != []
    # Something arrives after its person stopped.
    assert any(
        item["event"]["person_code"] in stopped
        and item["arrived_at"] > stopped[item["event"]["person_code"]]
        for item in world.arrivals
        if "event" in item
    )
    # One person repeats a search, and does not stop.
    [((person, _), most)] = Counter(
        (event["person_code"], event["occurred_at"][:10])
        for event in events_of(world).values()
    ).most_common(1)
    assert most >= 12
    assert person not in stopped
