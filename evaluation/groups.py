"""Compare ways to group sentences about the same thing.

The first step needs the model, so it runs in the image of infra/needs.
The second one needs requirements-evaluation.txt:

    python -m evaluation.groups read --split choosing > sentences.json
    python -m evaluation.groups compare sentences.json

What the numbers mean is in docs/evaluation.md.
"""

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from random import Random
from statistics import fmean
from typing import Any, NamedTuple

from app.demand.choices import BUDGET_LABELS, Category, Need
from app.needs.grouping import CLOSE_ENOUGH, Kind, Meaning, join_nearest
from app.needs.reading import Asks
from evaluation.group_scores import adjusted_rand, count_shown
from evaluation.reading import note_final_use
from simulation.generate import generate
from simulation.profiles import LAST_DAY
from simulation.stories import Split


FINAL_USES = Path(__file__).parent / "data" / "final_groups.json"

SEEDS = (1, 2, 3, 4, 5)
# The app looks at four weeks.
WEEKS = 4
# Tried on the tuning sentences.
LIMITS = (0.25, 0.3, 0.35, 0.4, 0.45, 0.5)
SMALLEST = (2, 3, 4, 5, 8)
# The one that was best there.
SMALLEST_CLUSTER = 3


class Sentence(NamedTuple):
    text: str
    # Different for each sentence that asks for nothing.
    subject: str
    person: str
    # From 0, the oldest, to 3.
    week: int
    # What was read.
    category: str
    needs: str
    price_and_time: str
    vector: list[float]


# A number for each sentence. Those that are alone have their own.
Method = Callable[[Sequence[Sentence]], list[int]]


# Reading the sentences, with the model


def read_towns(profile: str, seeds: Sequence[int], split: Split) -> list[Any]:
    from app.needs.meaning import MeaningReader
    from app.needs.vectors import SentenceVectors

    encode = lru_cache(maxsize=None)(SentenceVectors())
    read = lru_cache(maxsize=None)(MeaningReader(encode))

    return [
        read_town(*generate(profile, seed), split, read, encode)
        for seed in seeds
    ]


def read_town(
    world: Any, answers: Any, split: Split, read: Any, encode: Any
) -> list[Sentence]:
    """Return the sentences of the last weeks, the oldest first."""

    start = datetime.combine(
        LAST_DAY + timedelta(days=1 - 7 * WEEKS), time()
    )
    events = {
        arrival["event"]["id"]: arrival["event"]
        for arrival in world.arrivals
        if "occurred_at" in arrival.get("event", ())
    }
    found = []

    for answer in answers.events:
        event = events.get(answer["event_id"])

        if not answer["phrase"] or answer["split"] != split or not event:
            continue

        moment = datetime.fromisoformat(event["occurred_at"])
        phrase = answer["phrase"]
        reading = read(phrase["text"])

        if moment < start or reading.asks != Asks.SOMETHING:
            continue

        found.append(
            (
                moment,
                Sentence(
                    text=phrase["text"],
                    subject=(
                        phrase["group"]
                        if phrase["category"]
                        else f"nothing: {phrase['text']}"
                    ),
                    person=event["person_code"],
                    week=(moment - start).days // 7,
                    category=reading.category.value,
                    needs=" ".join(sorted(n.value for n in reading.needs)),
                    price_and_time=_describe_price_and_time(reading),
                    vector=encode(phrase["text"]),
                ),
            )
        )

    found.sort(key=lambda item: (item[0], item[1].text))

    return [sentence for _, sentence in found]


def _describe_price_and_time(reading: Any) -> str:
    price = reading.max_price_cents and min(
        (
            cents
            for cents in BUDGET_LABELS
            if cents >= reading.max_price_cents.value
        ),
        default="more",
    )
    window = reading.time_window and reading.time_window.value

    return f"{price} {window}"


# The methods


def by_category(sentences: Sequence[Sentence]) -> list[int]:
    return _number([item.category for item in sentences])


def by_values(sentences: Sequence[Sentence]) -> list[int]:
    return _number(
        [
            (item.category, item.needs, item.price_and_time)
            for item in sentences
        ]
    )


def by_center(
    close_enough: float = CLOSE_ENOUGH, *, with_needs: bool = True
) -> Method:
    return lambda sentences: join_nearest(
        [
            Meaning(_kind_of(item, with_needs), item.vector)
            for item in sentences
        ],
        [],
        close_enough,
    )


def by_density(
    smallest: int = SMALLEST_CLUSTER, *, with_needs: bool = True
) -> Method:
    """
    HDBSCAN on the different sentences of each kind.

    With each copy of a sentence, or with all categories together, it
    was much worse on the tuning sentences.
    """

    # Only here, because the app does not need it.
    from sklearn.cluster import HDBSCAN

    def group(sentences: Sequence[Sentence]) -> list[int]:
        names: dict[str, tuple[Kind, object]] = {}

        for kind in sorted({_kind_of(item, with_needs) for item in sentences}):
            vectors = {
                item.text: item.vector
                for item in sentences
                if _kind_of(item, with_needs) == kind
            }
            labels = (
                HDBSCAN(
                    min_cluster_size=smallest,
                    allow_single_cluster=True,
                    copy=True,
                ).fit_predict(list(vectors.values()))
                if len(vectors) >= smallest
                else [-1] * len(vectors)
            )

            for text, label in zip(vectors, labels, strict=True):
                # -1 is a sentence that belongs nowhere.
                names[text] = (kind, text if label < 0 else int(label))

        return _number([names[item.text] for item in sentences])

    return group


def _kind_of(item: Sentence, with_needs: bool) -> Kind:
    needs = item.needs.split() if with_needs else ()

    return Kind(Category(item.category), tuple(Need(need) for need in needs))


def _number(names: Sequence[object]) -> list[int]:
    places: dict[object, int] = {}

    return [places.setdefault(name, len(places)) for name in names]


# Scoring them


def compare(towns: Sequence[Sequence[Sentence]], method: Method) -> str:
    """Return one line with the means of all versions of the towns."""

    everything = [_score(town, method) for town in towns]
    means = {
        name: fmean(scores[name] for scores in everything)
        for name in everything[0]
    }
    lowest = min(scores["all"] for scores in everything)
    highest = max(scores["all"] for scores in everything)

    return (
        f"ARI {means['all']:.2f} ({lowest:.2f} to {highest:.2f}), "
        f"each sentence once {means['once']:.2f} | "
        f"alone {means['alone']:.0%} | "
        f"shown {means['shown']:.1f} groups, {means['pure']:.0%} about one "
        f"subject, {means['found']:.1f} of {means['large']:.1f} subjects | "
        f"a week more {means['more']:.2f}, a week less {means['less']:.2f}, "
        f"another order {means['order']:.2f}"
    )


def _score(town: Sequence[Sentence], method: Method) -> dict[str, float]:
    groups = method(town)
    subjects = _number([item.subject for item in town])
    once = {item.text: number for number, item in enumerate(town)}.values()
    shown = count_shown(groups, subjects, [item.person for item in town])

    return {
        "all": adjusted_rand(groups, subjects),
        # The groups stay the same. Only the counting is different.
        "once": adjusted_rand(
            [groups[number] for number in once],
            [subjects[number] for number in once],
        ),
        "alone": shown.alone / len(town),
        "shown": shown.groups,
        "pure": shown.purity,
        "found": shown.found,
        "large": shown.large,
        "more": _agree(town, groups, method, lambda week: week < WEEKS - 1),
        "less": _agree(town, groups, method, lambda week: week > 0),
        "order": _agree_in_another_order(town, groups, method),
    }


def _agree(
    town: Sequence[Sentence],
    groups: Sequence[int],
    method: Method,
    is_kept: Callable[[int], bool],
) -> float:
    """Group a part of the weeks alone, and compare."""

    kept = [
        number for number, item in enumerate(town) if is_kept(item.week)
    ]

    return adjusted_rand(
        method([town[number] for number in kept]),
        [groups[number] for number in kept],
    )


def _agree_in_another_order(
    town: Sequence[Sentence], groups: Sequence[int], method: Method
) -> float:
    order = list(range(len(town)))
    results = []

    for number in range(3):
        Random(number).shuffle(order)
        results.append(
            adjusted_rand(
                method([town[place] for place in order]),
                [groups[place] for place in order],
            )
        )

    return fmean(results)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    reading = commands.add_parser("read")
    reading.add_argument("--split", choices=list(Split), required=True)
    reading.add_argument("--profile", default="demo")
    reading.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    comparing = commands.add_parser("compare")
    comparing.add_argument("file", type=Path)
    comparing.add_argument(
        "--final",
        metavar="REASON",
        help="needed for the final stories, when everything is chosen",
    )
    options = parser.parse_args(arguments)

    if options.command == "read":
        towns = read_towns(options.profile, options.seeds, options.split)
        json.dump({"split": options.split, "towns": towns}, sys.stdout)

        return 0

    data = json.loads(options.file.read_text("utf-8"))
    towns = [[Sentence(*item) for item in town] for town in data["towns"]]
    is_final = data["split"] == Split.FINAL

    if is_final != bool((options.final or "").strip()):
        parser.error("--final and a reason belong to the final stories.")

    methods: dict[str, Method] = {
        "category": by_category,
        "category and values": by_values,
    }

    is_tuning = data["split"] == Split.TUNING

    # Within one category, and then also with the same needs.
    for with_needs, name in ((False, ""), (True, ", needs")):
        for limit in LIMITS if is_tuning else (CLOSE_ENOUGH,):
            methods[f"nearest center{name}, {limit}"] = by_center(
                limit, with_needs=with_needs
            )

        for smallest in SMALLEST if is_tuning else (SMALLEST_CLUSTER,):
            methods[f"HDBSCAN{name}, {smallest}"] = by_density(
                smallest, with_needs=with_needs
            )

    lines = [
        f"{name:28} {compare(towns, method)}"
        for name, method in methods.items()
    ]

    if is_final:
        times = note_final_use(options.final, FINAL_USES)
        print(f"Times that the final stories were scored: {times}")

    print(
        f"{len(towns)} versions of the towns, with "
        f"{', '.join(str(len(town)) for town in towns)} sentences"
    )
    print("\n".join(lines))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
