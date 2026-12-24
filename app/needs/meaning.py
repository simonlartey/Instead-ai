"""Reads the category from the meaning of a sentence.

A small classifier learned from the examples which vectors belong to
which category. What the rules read gets a vote. The other values come
from the rules alone, because there are few ways to write a price or a
time. app/needs/training.py makes the weights.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from math import exp
from pathlib import Path
from typing import Self

from app.demand.choices import Category
from app.needs.examples import NOTHING
from app.needs.reading import Asks, Found, Reading
from app.needs.rules import only_tells, read_details


WEIGHTS = Path(__file__).parent / "weights.json"

# Both were chosen on the choosing sentences. See docs/evaluation.md.
RULES_VOTE = 0.2
# With a smaller lead than this, the answer is "not sure".
SMALLEST_LEAD = 0.02

Vector = list[float]
Encoder = Callable[[str], Vector]


@dataclass(frozen=True)
class Classifier:
    # For each category, one number to start with and one for each part of
    # the vector.
    weights: dict[str, tuple[float, Vector]]

    @classmethod
    def load(cls, path: Path = WEIGHTS) -> Self:
        saved = json.loads(path.read_text("utf-8"))["categories"]

        return cls({name: (row[0], row[1:]) for name, row in saved.items()})

    def __call__(self, vector: Vector) -> dict[str, float]:
        """Return a share for each category. Together they are 1."""

        points = {
            name: start
            + sum(a * b for a, b in zip(vector, row, strict=True))
            for name, (start, row) in self.weights.items()
        }
        highest = max(points.values())
        shares = {
            name: exp(value - highest) for name, value in points.items()
        }
        total = sum(shares.values())

        return {name: share / total for name, share in shares.items()}


class MeaningReader:
    def __init__(
        self, encode: Encoder, classify: Classifier | None = None
    ) -> None:
        self._encode = encode
        self._classify = classify or Classifier.load()

    def __call__(self, text: str) -> Reading:
        details = read_details(text)

        if not text.strip():
            return details

        shares = self._classify(self._encode(text))

        if only_tells(text):
            shares[NOTHING] += RULES_VOTE
        elif details.category:
            shares[details.category.value] += (
                RULES_VOTE * details.category.sureness
            )

        best, second = sorted(shares, key=shares.__getitem__)[-1:-3:-1]
        lead = shares[best] - shares[second]

        if lead < SMALLEST_LEAD:
            return replace(details, asks=Asks.NOT_SURE, category=None)

        if best == NOTHING:
            return Reading(Asks.NOTHING)

        return replace(
            details,
            asks=Asks.SOMETHING,
            category=Found(
                Category(best), "meaning of the sentence", min(lead, 1.0)
            ),
        )
