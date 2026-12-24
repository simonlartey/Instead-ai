"""Turns the stories into the data of two towns, and into answers."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from simulation.answer_key import Answers, make_answers
from simulation.chance import digest, make_chance
from simulation.delivery import choose_who_stops, deliver
from simulation.demand import Draft, draft_case
from simulation.profiles import PROFILES, VERSION
from simulation.stories import CASES, TOWNS
from simulation.supply import make_towns


@dataclass
class World:
    """What the system may read."""

    towns: list[dict[str, Any]]
    # In the order in which they arrive.
    arrivals: list[dict[str, Any]]


def generate(profile_name: str, seed: int) -> tuple[World, Answers]:
    """Return two towns and the answers. The same input, the same output."""

    profile = PROFILES[profile_name]
    base = (VERSION, profile_name, seed)
    people = {
        town: [
            f"invented-{town}-{digest(*base, 'person', town, number)[:32]}"
            for number in range(max(40, profile.events // 12))
        ]
        for town in TOWNS
    }
    drafts: list[Draft] = []

    for case in CASES:
        drafts += draft_case(
            make_chance(*base, "case", case.id), case, profile, people
        )

    # The IDs follow the time and not the story.
    drafts.sort(key=lambda draft: (draft.occurred_at, draft.person))
    ids = [
        str(UUID(digest(*base, "event", number)[:32]))
        for number in range(len(drafts))
    ]
    stopped = choose_who_stops(make_chance(*base, "stop"), drafts)
    world = World(
        towns=make_towns(base, profile),
        arrivals=deliver(
            make_chance(*base, "delivery"), drafts, ids, stopped
        ),
    )

    return world, make_answers(drafts, ids, stopped)
