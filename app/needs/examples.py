"""The examples that the classifier learns from."""

import hashlib
from csv import DictReader
from pathlib import Path

from app.demand.choices import CATEGORY_LABELS


# The tuning sentences, and more that were written from what each category
# means in the app.
FILES = ("examples.txt", "more_examples.txt")
# Stands for a sentence that asks for nothing.
NOTHING = "nothing"


def load_examples() -> list[tuple[str, str]]:
    """Return a category and a text for each, also the category labels."""

    examples = []

    for name in FILES:
        path = Path(__file__).parent / name

        with path.open(encoding="utf-8", newline="") as file:
            examples += [
                (row["category"], row["text"])
                for row in DictReader(file, delimiter="|")
            ]

    return examples + [
        (str(category), label) for category, label in CATEGORY_LABELS.items()
    ]


def digest_examples() -> str:
    """Return a short code that changes with any example."""

    lines = "\n".join("|".join(example) for example in load_examples())

    return hashlib.sha256(lines.encode()).hexdigest()[:16]
