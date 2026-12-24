"""The right answers about the invented towns.

Only an evaluation may read them. Nothing in app/ or in the part of
simulation/ that loads a town knows this file.
"""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Case:
    """One need of a group of people, and whether it is covered."""

    id: str
    story: str
    split: str
    town: str
    group: str
    category: str
    time_window: str | None
    days: list[int]
    max_price_cents: int | None
    needs: list[str]
    # no_gap, partial, gap or unknown. See simulation/stories.py.
    truth: str
    unmet_percent: int
    events: int
    # Different people in the last three weeks who still share.
    recent_people: int
    can_be_shown: bool
    # 1 is the most important. Empty if nothing is missing.
    importance: int | None


@dataclass(frozen=True)
class EventAnswer:
    event_id: str
    # Empty for a sentence that belongs to no larger group.
    case: str | None
    split: str
    # What the sentence says, if the event has one.
    phrase: dict | None


@dataclass(frozen=True)
class AnswerKey:
    cases: list[Case]
    events: dict[str, EventAnswer]
    notes: dict
    # The checksum of the towns that these answers belong to.
    world: str


def load_answers(folder: Path) -> AnswerKey:
    def read(name: str) -> list[dict]:
        text = (folder / f"{name}.jsonl").read_text("utf-8")

        return [json.loads(line) for line in text.splitlines()]

    [notes] = read("notes")
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))

    return AnswerKey(
        cases=[Case(**case) for case in read("cases")],
        events={
            event["event_id"]: EventAnswer(**event)
            for event in read("events")
        },
        notes=notes,
        world=manifest["world"],
    )
