"""Scores how well sentences are read. See docs/evaluation.md.

    python -m evaluation.reading
    python -m evaluation.reading --split choosing
    python -m evaluation.reading --split choosing --reader meaning

The reader by meaning works only in the image of infra/needs.
"""

import argparse
import json
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from app.needs.rules import read_by_rules
from evaluation.reading_scores import (
    Reader,
    Scores,
    label_pair,
    lead_over,
    score,
)
from simulation.chance import make_chance
from simulation.phrases import (
    Phrase,
    list_filled,
    list_sentences,
    load_sentences,
    mistype,
)
from simulation.stories import Split


def load_meaning_reader() -> Reader:
    # The web app and most computers don't have the model.
    from app.needs.meaning import MeaningReader
    from app.needs.vectors import SentenceVectors

    return MeaningReader(SentenceVectors())


READERS: dict[str, Callable[[], Reader]] = {
    "rules": lambda: read_by_rules,
    "meaning": load_meaning_reader,
}

# The first final sentences were scored once, and help to choose now.
CHOOSING = (Split.CHOOSING, Split.FINAL)
# Written separately, without seeing the examples.
FINAL_SENTENCES = Path(__file__).parent / "data" / "final_sentences_2.txt"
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
    parser.add_argument(
        "--minimum",
        type=float,
        default=0,
        help="fail if the macro-F1 of all sentences is lower",
    )
    options = parser.parse_args(arguments)
    split = Split(options.split)
    read = READERS[options.reader]()

    if options.final is not None:
        if not options.final.strip():
            parser.error("Say what was chosen and is confirmed now.")

        if not FINAL_SENTENCES.exists():
            parser.error(f"There is no {FINAL_SENTENCES.name} yet.")

        # Read them first, so that a mistake in the file uses up nothing.
        groups = group_phrases(load_sentences(FINAL_SENTENCES), [])
        times = note_final_use(
            f"{options.reader}: {options.final}", FINAL_USES
        )
        print(f"Times that the final sentences were scored: {times}\n")

    else:
        groups = list_groups(split)

    for name, phrases in groups.items():
        print_scores(name, score(phrases, read))

    if options.reader != "rules":
        lead, low, high = lead_over(groups["all"], read, read_by_rules)
        print(f"Lead over the rules: {lead:.2f} ({low:.2f} to {high:.2f})\n")

    # Mistakes on the choosing sentences would help to tune to them.
    if options.final is not None or split != Split.CHOOSING:
        print_mistakes(groups["all"], read)

    return int(score(groups["all"], read).macro_f1 < options.minimum)


def list_groups(split: Split) -> dict[str, list[Phrase]]:
    """Return different sentences only, however often the towns use them."""

    splits = CHOOSING if split == Split.CHOOSING else (split,)

    return group_phrases(
        [phrase for item in splits for phrase in list_sentences(item)],
        [phrase for item in splits for phrase in list_filled(item)],
    )


def group_phrases(
    written: list[Phrase], filled: list[Phrase]
) -> dict[str, list[Phrase]]:
    chance = make_chance("mistakes")
    groups = {
        "all": written + filled,
        "written by hand": written if filled else [],
        "templates, each filled once": filled,
        "all, with a typing mistake": [
            phrase._replace(text=mistype(chance, phrase.text))
            for phrase in written + filled
        ],
    }

    return {name: phrases for name, phrases in groups.items() if phrases}


def note_final_use(reason: str, path: Path) -> int:
    data = json.loads(path.read_text("utf-8"))
    day = datetime.now(timezone.utc).date().isoformat()
    data["uses"].append({"day": day, "reason": reason})
    path.write_text(json.dumps(data, indent=2) + "\n", "utf-8")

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
