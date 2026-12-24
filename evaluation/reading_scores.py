"""Compares readings of sentences with the right answers."""

from collections import Counter
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from random import Random

from app.needs.reading import Asks, Found, Reading
from simulation.phrases import Phrase


Reader = Callable[[str], Reading]
Pair = tuple[Phrase, Reading]

NOTHING = "nothing"
NOT_SURE = "not_sure"


@dataclass(frozen=True)
class Exact:
    """Values that are right only if they are the same."""

    right: int
    # Sentences that say such a value.
    stated: int
    # Values that are wrong or that the sentence does not say.
    wrong: int


@dataclass(frozen=True)
class Several:
    """Sentences can hold more than one of these."""

    right: int
    found: int
    stated: int

    @property
    def precision(self) -> float | None:
        return self.right / self.found if self.found else None

    @property
    def recall(self) -> float | None:
        return self.right / self.stated if self.stated else None


@dataclass(frozen=True)
class Scores:
    sentences: int
    macro_f1: float
    # Where 95 of 100 scores are, if other such sentences were picked.
    interval: tuple[float, float]
    f1: dict[str, float]
    right: int
    not_sure: int
    exact: dict[str, Exact]
    several: dict[str, Several]


def score(phrases: Iterable[Phrase], read: Reader) -> Scores:
    pairs = [(phrase, read(phrase.text)) for phrase in phrases]
    labels = [label_pair(*pair) for pair in pairs]
    f1 = f1_of_each(labels)

    return Scores(
        sentences=len(pairs),
        macro_f1=sum(f1.values()) / len(f1),
        interval=_interval(labels),
        f1=f1,
        right=sum(expected == found for expected, found in labels),
        not_sure=sum(found == NOT_SURE for _, found in labels),
        exact={
            "price": _exact(
                (phrase.max_price_cents, _value(reading.max_price_cents))
                for phrase, reading in pairs
            ),
            "time": _exact(
                (phrase.time_window, _value(reading.time_window))
                for phrase, reading in pairs
            ),
            "days": _exact(
                (phrase.days, _value(reading.days))
                for phrase, reading in pairs
            ),
        },
        several={
            "needs": _several(
                (phrase.needs, reading.needs) for phrase, reading in pairs
            ),
            "excluded": _several(
                (phrase.excluded, reading.excluded)
                for phrase, reading in pairs
            ),
        },
    )


def label_pair(phrase: Phrase, reading: Reading) -> tuple[str, str]:
    """Return the right category and the one that was read."""

    if reading.asks == Asks.NOTHING:
        found = NOTHING
    elif reading.asks == Asks.NOT_SURE or reading.category is None:
        found = NOT_SURE
    else:
        found = str(reading.category.value)

    return phrase.category or NOTHING, found


def f1_of_each(labels: list[tuple[str, str]]) -> dict[str, float]:
    """
    Return F1 for each category that a sentence really asks for.

    "Not sure" counts as a miss, and not as a wrong category.
    """

    expected = Counter(right for right, _ in labels)
    found = Counter(read for _, read in labels)
    both = Counter(right for right, read in labels if right == read)

    return {
        category: 2 * both[category] / (expected[category] + found[category])
        for category in sorted(expected)
    }


def _interval(
    labels: list[tuple[str, str]], rounds: int = 1_000
) -> tuple[float, float]:
    """Pick as many sentences again, with repeats, many times."""

    chance = Random(1)
    results = []

    for _ in range(rounds):
        f1 = f1_of_each(chance.choices(labels, k=len(labels)))
        results.append(sum(f1.values()) / len(f1))

    results.sort()

    return results[rounds * 25 // 1000], results[rounds * 975 // 1000 - 1]


def _value(found: Found | None) -> Hashable:
    return None if found is None else found.value


def _exact(values: Iterable[tuple[Hashable, Hashable]]) -> Exact:
    pairs = list(values)

    return Exact(
        right=sum(
            expected is not None and expected == found
            for expected, found in pairs
        ),
        stated=sum(expected is not None for expected, _ in pairs),
        wrong=sum(
            found is not None and expected != found
            for expected, found in pairs
        ),
    )


def _several(
    values: Iterable[tuple[tuple[str, ...], tuple[Found, ...]]],
) -> Several:
    pairs = [
        (
            {_plain(word) for word in expected},
            {_plain(item.value) for item in found},
        )
        for expected, found in values
    ]

    return Several(
        right=sum(len(expected & found) for expected, found in pairs),
        found=sum(len(found) for _, found in pairs),
        stated=sum(len(expected) for expected, _ in pairs),
    )


def _plain(word: str) -> str:
    return word.lower().removesuffix("s")
