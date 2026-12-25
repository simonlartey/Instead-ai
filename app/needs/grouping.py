"""Puts sentences about the same thing into one group.

A sentence joins the group with the closest center, or starts a new one
if none is close enough. Only sentences of the same kind are compared.
See docs/evaluation.md for the other ways that were tried.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from math import sqrt
from operator import mul
from typing import NamedTuple, Self

from app.demand.choices import Category, Need


# Chosen on the tuning sentences. See docs/evaluation.md.
CLOSE_ENOUGH = 0.35

Vector = list[float]


class Kind(NamedTuple):
    """What was read. A gap is about one kind too, so groups fit in it."""

    category: Category
    needs: tuple[Need, ...]


class Meaning(NamedTuple):
    kind: Kind
    # Of length 1.
    vector: Vector


@dataclass
class Group:
    kind: Kind
    # The sum of the vectors. It points to the center.
    total: Vector

    @classmethod
    def start(cls, meaning: Meaning) -> Self:
        return cls(meaning.kind, list(meaning.vector))

    def add(self, vector: Vector) -> None:
        self.total = [a + b for a, b in zip(self.total, vector, strict=True)]

    def similarity(self, vector: Vector) -> float:
        """Return 1 for the same direction as the center."""

        length = sqrt(sum(map(mul, self.total, self.total)))

        return sum(map(mul, self.total, vector)) / length if length else 0.0


def join_nearest(
    meanings: Iterable[Meaning],
    groups: list[Group],
    close_enough: float = CLOSE_ENOUGH,
) -> list[int]:
    """
    Return the place of its group in the list for each sentence.

    New groups are added at the end of the list, and the centers move.
    The oldest sentences come first, so that groups don't depend on
    chance.
    """

    places = []

    for meaning in meanings:
        best, highest = None, close_enough

        for place, group in enumerate(groups):
            if group.kind == meaning.kind:
                similarity = group.similarity(meaning.vector)

                if similarity >= highest:
                    best, highest = place, similarity

        if best is None:
            best = len(groups)
            groups.append(Group.start(meaning))
        else:
            groups[best].add(meaning.vector)

        places.append(best)

    return places
