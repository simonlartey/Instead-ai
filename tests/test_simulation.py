"""The invented towns as files. No database is needed."""

import ast
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest

from app.demand.choices import Category
from simulation.files import count, make_files
from simulation.generate import generate
from simulation.stories import CASES


ROOT = Path(__file__).parents[1]

# If this changes on purpose, raise VERSION in simulation/profiles.py.
TINY_CHECKSUM = (
    "443b1d31d34809742175b2db22cc334a"
    "d9cf394ff97ded3c341725d90260b1d4"
)


@pytest.fixture(scope="module")
def demo():
    return generate("demo", 1)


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


def test_the_sizes(demo):
    assert 100 <= count(generate("tiny", 1))["events"] <= 500
    assert 5_000 <= count(demo)["events"] <= 20_000
    assert count(demo)["towns"] == 2


def test_the_towns_hold_only_known_fields(demo):
    for item in demo.arrivals:
        assert item.keys() == {"arrived_at", "event"}
        assert item["event"].keys() == {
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


def test_the_order_and_the_names_do_not_say_where_events_belong(demo):
    times = [item["arrived_at"] for item in demo.arrivals]
    assert times == sorted(times)

    text = str(demo)
    assert not [case.id for case in CASES if case.id in text]


def test_each_offer_in_a_story_becomes_a_shop(demo):
    for town in demo.towns:
        offers = Counter(
            shop["offer"]["category"] for shop in town["businesses"]
        )
        assert offers == Counter(
            case.category
            for case in CASES
            if case.town == town["key"]
            for _ in case.shops * 4
        )
        assert all(
            shop["name"].endswith("(invented)") for shop in town["businesses"]
        )


def test_more_people_want_late_meals_on_two_days(demo):
    days = Counter(
        datetime.fromisoformat(item["event"]["occurred_at"]).weekday()
        for item in demo.arrivals
        if item["event"]["category"] == Category.MEALS
    )

    assert min(days[4], days[5]) > 2 * max(days[day] for day in range(4))


def test_the_app_never_uses_the_towns():
    for file in (ROOT / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue

            assert not [
                name for name in names if name.startswith("simulation")
            ], file
