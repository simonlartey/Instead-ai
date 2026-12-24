"""Turns the stories into the data of two towns."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from simulation.chance import digest, make_chance
from simulation.delivery import deliver
from simulation.demand import Draft, draft_case
from simulation.profiles import PROFILES, VERSION
from simulation.stories import CASES, TOWNS
from simulation.supply import make_towns


@dataclass
class World:
    """The shops and the events of the towns."""

    towns: list[dict[str, Any]]
    # In the order in which they arrive.
    arrivals: list[dict[str, Any]]


def generate(profile_name: str, seed: int) -> World:
    """Return two towns. The same input, the same output."""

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

    return World(
        towns=make_towns(base, profile),
        arrivals=deliver(make_chance(*base, "delivery"), drafts, ids),
    )
