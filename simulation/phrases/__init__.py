"""Sentences of invented people, with what each one asks for.

The three groups were written one after another, each with its own
subjects and its own words for prices and times. See docs/evaluation.md.
"""

import csv
import json
from functools import cache
from pathlib import Path
from random import Random
from typing import NamedTuple

from app.demand.choices import Category, Need, TimeWindow
from simulation.stories import CASES, Split


FOLDER = Path(__file__).parent


class Phrase(NamedTuple):
    """A sentence and only what it says itself."""

    text: str
    # Empty if it asks for nothing.
    category: str | None
    max_price_cents: int | None
    time_window: str | None
    # "today" or "weekend"
    days: str | None
    needs: tuple[str, ...]
    excluded: tuple[str, ...]
    # Sentences about the same thing belong together.
    group: str


def _read(path: Path) -> tuple[dict[str, str], ...]:
    with path.open(encoding="utf-8", newline="") as file:
        return tuple(csv.DictReader(file, delimiter="|"))


@cache
def _read_templates(split: Split) -> tuple[dict[str, str], ...]:
    return _read(FOLDER / f"{split}_templates.txt")


@cache
def _words() -> dict:
    return json.loads((FOLDER / "words.json").read_text("utf-8"))


def _list(value: str) -> tuple[str, ...]:
    return tuple(value.split(",")) if value else ()


def list_sentences(split: Split) -> list[Phrase]:
    """Return the sentences that were written one by one."""

    return load_sentences(FOLDER / f"{split}_sentences.txt")


def load_sentences(path: Path) -> list[Phrase]:
    """Read a file with one sentence in each line, and check its values."""

    return [_to_phrase(row) for row in _read(path)]


def _to_phrase(row: dict[str, str]) -> Phrase:
    phrase = Phrase(
        text=row["text"],
        category=row["category"] or None,
        max_price_cents=(
            int(row["dollars"]) * 100 if row["dollars"] else None
        ),
        time_window=row["time_window"] or None,
        days=row["days"] or None,
        needs=_list(row["needs"]),
        excluded=_list(row["excluded"]),
        group=row["subject"],
    )
    is_known = (
        phrase.text.strip()
        and phrase.category in {None, *Category}
        and phrase.time_window in {None, *TimeWindow}
        and phrase.days in {None, "today", "weekend"}
        and set(phrase.needs) <= set(Need)
    )

    if not is_known:
        raise ValueError(f"A value is not known in: {'|'.join(row.values())}")

    return phrase


def fill_template(
    chance: Random,
    split: Split,
    subject: str,
    *,
    category: str,
    time_window: str | None,
    dollars: tuple[int, ...],
) -> Phrase:
    """Say something about this subject, in one of several ways."""

    row = chance.choice(
        [
            row
            for row in _read_templates(split)
            if row["subject"] == subject
        ]
    )

    return _fill(
        row,
        category=category,
        time_window=time_window,
        time=time_window and chance.choice(_words()[split][time_window]),
        price=chance.choice(_words()[split]["price"]),
        dollars=chance.choice(dollars),
    )


def _fill(
    row: dict[str, str],
    *,
    category: str,
    time_window: str | None,
    time: str | None,
    price: str,
    dollars: int,
) -> Phrase:
    text = row["text"]
    has_price = "{price}" in text
    has_time = "{time}" in text
    is_today = time is not None and time.startswith(("this ", "tonight"))

    return Phrase(
        text=text.format(price=price.format(dollars), time=time),
        category=category,
        max_price_cents=dollars * 100 if has_price else None,
        time_window=time_window if has_time else None,
        days=row["days"] or ("today" if has_time and is_today else None),
        needs=_list(row["needs"]),
        excluded=_list(row["excluded"]),
        group=row["subject"],
    )


def list_filled(split: Split) -> list[Phrase]:
    """Fill each template once, with what its first group wants."""

    words = _words()[split]
    filled = []

    for number, row in enumerate(_read_templates(split)):
        case = next(
            case for case in CASES if case.subject == row["subject"]
        )
        times = words[case.time_window] if case.time_window else [None]
        filled.append(
            _fill(
                row,
                category=case.category,
                time_window=case.time_window,
                time=times[number % len(times)],
                price=words["price"][number % len(words["price"])],
                dollars=case.dollars[number % len(case.dollars)],
            )
        )

    return filled


def list_examples(split: Split) -> list[str]:
    """Return each sentence, and each template with its first words."""

    words = _words()[split]

    return [phrase.text for phrase in list_sentences(split)] + [
        row["text"].format(
            price=words["price"][number % len(words["price"])].format(12),
            time=words["evening"][number % len(words["evening"])],
        )
        for number, row in enumerate(_read_templates(split))
    ]


def mistype(chance: Random, text: str) -> str:
    """Swap two letters inside one longer word, as people do."""

    words = text.split(" ")
    places = [
        number
        for number, word in enumerate(words)
        if len(word) > 4 and word.isalpha()
    ]

    if not places:
        return text

    number = chance.choice(places)
    word = words[number]
    at = chance.randrange(1, len(word) - 2)
    words[number] = word[:at] + word[at + 1] + word[at] + word[at + 2 :]

    return " ".join(words)
