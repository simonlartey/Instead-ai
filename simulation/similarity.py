"""How much the sentences of one split look like those of another."""

from itertools import combinations
from typing import NamedTuple

from simulation.phrases import list_examples
from simulation.stories import Split


class Pair(NamedTuple):
    # 1 for the same letters in the same order, 0 for nothing in common.
    similarity: float
    first_split: str
    first: str
    second_split: str
    second: str


def _pieces(text: str) -> frozenset[str]:
    """Cut a sentence into overlapping pieces of three letters."""

    text = f" {' '.join(text.lower().split())} "

    return frozenset(text[at : at + 3] for at in range(len(text) - 2))


def compare(first: str, second: str) -> float:
    """Return the share of pieces that both sentences have."""

    one, other = _pieces(first), _pieces(second)

    return len(one & other) / len(one | other)


def closest_pairs(count: int = 10) -> list[Pair]:
    """Return the most similar sentences that are in different splits."""

    pairs = [
        Pair(compare(one, other), first, one, second, other)
        for first, second in combinations(Split, 2)
        for one in list_examples(first)
        for other in list_examples(second)
    ]

    return sorted(pairs, reverse=True)[:count]
