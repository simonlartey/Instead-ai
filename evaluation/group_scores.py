"""Compares groups of sentences with the subjects of the answer key."""

from collections import Counter, defaultdict
from collections.abc import Hashable, Iterable, Sequence
from math import comb
from typing import NamedTuple

from simulation.profiles import MINIMUM_GROUP


def adjusted_rand(one: Sequence[Hashable], other: Sequence[Hashable]) -> float:
    """
    Say how well two ways to group the same things agree.

    1 means the same groups. 0 means no better than chance.
    """

    def count_pairs(sizes: Iterable[int]) -> int:
        return sum(comb(size, 2) for size in sizes)

    both = count_pairs(Counter(zip(one, other, strict=True)).values())
    first = count_pairs(Counter(one).values())
    second = count_pairs(Counter(other).values())
    everything = comb(len(one), 2)
    expected = first * second / everything if everything else 0
    highest = (first + second) / 2

    # Both have one group, or both have only single things.
    if highest == expected:
        return 1.0

    return (both - expected) / (highest - expected)


class Shown(NamedTuple):
    # Groups of enough different people.
    groups: int
    # The part of their sentences that is about the main subject.
    purity: float
    # Subjects of enough people, and those that are the main one of a group.
    large: int
    found: int
    # Sentences in a group that is too small.
    alone: int


def count_shown(
    groups: Sequence[int], subjects: Sequence[int], people: Sequence[str]
) -> Shown:
    large = _list_large(subjects, people)
    shown = _list_large(groups, people)
    inside: dict[int, Counter[int]] = defaultdict(Counter)

    for group, subject in zip(groups, subjects, strict=True):
        if group in shown:
            inside[group][subject] += 1

    main = [counts.most_common(1)[0] for counts in inside.values()]
    total = sum(counts.total() for counts in inside.values())

    return Shown(
        groups=len(shown),
        purity=sum(count for _, count in main) / total if total else 1.0,
        large=len(large),
        found=len({subject for subject, _ in main} & large),
        alone=len(groups) - total,
    )


def _list_large(names: Sequence[int], people: Sequence[str]) -> set[int]:
    inside: dict[int, set[str]] = defaultdict(set)

    for name, person in zip(names, people, strict=True):
        inside[name].add(person)

    return {
        name for name, group in inside.items() if len(group) >= MINIMUM_GROUP
    }
