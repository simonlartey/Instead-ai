"""Reads the category from the meaning of a sentence.

Each category has examples, and the closest group of examples wins.
What the rules read gets a small vote. The other values come from the
rules alone, because there are few ways to write a price or a time.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable
from csv import DictReader
from dataclasses import replace
from math import hypot
from pathlib import Path

from app.demand.choices import CATEGORY_LABELS, Category
from app.needs.reading import Asks, Found, Reading
from app.needs.rules import only_tells, read_details


EXAMPLES = Path(__file__).parent / "examples.txt"

# Both were chosen on the choosing sentences. See docs/evaluation.md.
RULES_VOTE = 0.1
# With a smaller lead than this, the answer is "not sure".
SMALLEST_LEAD = 0.01

# None stands for a sentence that asks for nothing.
Example = tuple[Category | None, str]
Vector = list[float]
Encoder = Callable[[str], Vector]


def load_examples() -> list[Example]:
    """Return the tuning sentences and the label of each category."""

    with EXAMPLES.open(encoding="utf-8", newline="") as file:
        examples: list[Example] = [
            (
                None
                if row["category"] == "nothing"
                else Category(row["category"]),
                row["text"],
            )
            for row in DictReader(file, delimiter="|")
        ]

    return examples + list(CATEGORY_LABELS.items())


class MeaningReader:
    def __init__(
        self, encode: Encoder, examples: Iterable[Example] | None = None
    ) -> None:
        groups: dict[Category | None, list[Vector]] = defaultdict(list)

        for category, text in examples or load_examples():
            groups[category].append(encode(text))

        self._encode = encode
        self._centers = {
            category: _center(vectors) for category, vectors in groups.items()
        }

    def __call__(self, text: str) -> Reading:
        details = read_details(text)

        if not text.strip():
            return details

        vector = self._encode(text)
        points = {
            category: _product(vector, center)
            for category, center in self._centers.items()
        }

        if only_tells(text):
            points[None] = points.get(None, 0) + RULES_VOTE
        elif details.category:
            category = details.category.value
            points[category] = (
                points.get(category, 0)
                + RULES_VOTE * details.category.sureness
            )

        best, second = sorted(points, key=points.__getitem__)[-1:-3:-1]
        lead = points[best] - points[second]

        if lead < SMALLEST_LEAD:
            return replace(details, asks=Asks.NOT_SURE, category=None)

        if best is None:
            return Reading(Asks.NOTHING)

        return replace(
            details,
            asks=Asks.SOMETHING,
            category=Found(best, "meaning of the sentence", min(lead, 1.0)),
        )


def _center(vectors: list[Vector]) -> Vector:
    """Return the mean, with length 1 like each sentence."""

    total = [sum(values) for values in zip(*vectors, strict=True)]
    length = hypot(*total)

    return [value / length for value in total]


def _product(one: Vector, other: Vector) -> float:
    return sum(a * b for a, b in zip(one, other, strict=True))
