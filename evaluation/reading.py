"""Scores how well sentences are read. See docs/evaluation.md.

    python -m evaluation.reading
    python -m evaluation.reading --split choosing
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from app.needs.rules import read_by_rules
from evaluation.reading_scores import (
    Reader,
    Scores,
    label_pair,
    score,
)
from simulation.chance import make_chance
from simulation.phrases import (
    Phrase,
    list_filled,
    list_sentences,
    mistype,
)
from simulation.stories import Split


READERS: dict[str, Reader] = {"rules": read_by_rules}

# When and why the final sentences were scored.
FINAL_USES = Path(__file__).parent / "data" / "final_split.json"


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evaluation.reading")
    parser.add_argument("--reader", choices=READERS, default="rules")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--split",
        choices=[Split.TUNING, Split.CHOOSING],
        default=Split.TUNING,
    )
    group.add_argument(
        "--final",
        metavar="REASON",
        help="score the final sentences, and write down why",
    )
    options = parser.parse_args(arguments)
    split = Split(options.split)

    if options.final is not None:
        if not options.final.strip():
            parser.error("Say what was chosen and is confirmed now.")

        split = Split.FINAL
        times = note_final_use(f"{options.reader}: {options.final}")
        print(f"The final sentences were scored {times} times so far.\n")

    read = READERS[options.reader]
    groups = list_groups(split)

    for name, phrases in groups.items():
        print_scores(name, score(phrases, read))

    # Mistakes on the choosing sentences would help to tune to them.
    if split != Split.CHOOSING:
        print_mistakes(groups["all"], read)

    return 0


def list_groups(split: Split) -> dict[str, list[Phrase]]:
    """Return different sentences only, however often the towns use them."""

    written = list_sentences(split)
    filled = list_filled(split)
    chance = make_chance("mistakes", split)

    return {
        "all": written + filled,
        "written by hand": written,
        "templates, each filled once": filled,
        "all, with a typing mistake": [
            phrase._replace(text=mistype(chance, phrase.text))
            for phrase in written + filled
        ],
    }


def note_final_use(reason: str) -> int:
    data = json.loads(FINAL_USES.read_text("utf-8"))
    day = datetime.now(timezone.utc).date().isoformat()
    data["uses"].append({"day": day, "reason": reason})
    FINAL_USES.write_text(json.dumps(data, indent=2) + "\n", "utf-8")

    return len(data["uses"])


def print_scores(name: str, scores: Scores) -> None:
    low, high = scores.interval
    print(f"{name}: {scores.sentences} sentences")
    print(
        f"  category  macro-F1 {scores.macro_f1:.2f} "
        f"({low:.2f} to {high:.2f}), {scores.right} right, "
        f"{scores.not_sure} not sure"
    )
    print(
        "            "
        + ", ".join(f"{key} {value:.2f}" for key, value in scores.f1.items())
    )

    for key, exact in scores.exact.items():
        print(
            f"  {key:<9} {exact.right} of {exact.stated} right, "
            f"{exact.wrong} wrong or made up"
        )

    for key, several in scores.several.items():
        print(
            f"  {key:<9} {several.right} of {several.stated} found, "
            f"{several.found - several.right} wrong or made up"
        )

    print()


def print_mistakes(phrases: list[Phrase], read: Reader) -> None:
    print("Wrong categories:")

    for phrase in phrases:
        expected, found = label_pair(phrase, read(phrase.text))

        if expected != found:
            print(f"  {expected}, read as {found}: {phrase.text}")


if __name__ == "__main__":
    raise SystemExit(main())
