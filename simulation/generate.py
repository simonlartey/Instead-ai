"""Turns the stories into the data of two towns, and into answers."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from simulation.answer_key import Answers, make_answers
from simulation.chance import digest, make_chance
from simulation.delivery import choose_who_stops, deliver
from simulation.demand import Draft, draft_case, draft_noise
from simulation.profiles import PROFILES, VERSION
from simulation.stories import CASES, NOISE, TOWNS
from simulation.supply import make_towns


@dataclass
class World:
    """What the system may read."""

    towns: list[dict[str, Any]]
    # In the order in which they arrive.
    arrivals: list[dict[str, Any]]
    phrases: list[dict[str, Any]]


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

    for split, town in NOISE:
        drafts += draft_noise(
            make_chance(*base, "noise", split),
            split,
            town,
            profile,
            people[town],
        )

    # The IDs follow the time and not the story.
    drafts.sort(
        key=lambda draft: (draft.occurred_at, draft.person, draft.text or "")
    )
    ids = [
        str(UUID(digest(*base, "event", number)[:32]))
        for number in range(len(drafts))
    ]
    stopped = choose_who_stops(make_chance(*base, "stop"), drafts)
    arrivals = deliver(make_chance(*base, "delivery"), drafts, ids, stopped)
    world = World(
        towns=make_towns(base, profile),
        arrivals=arrivals,
        phrases=sorted(
            (
                {"event_id": event_id, "text": draft.text}
                for event_id, draft in zip(ids, drafts, strict=True)
                if draft.text is not None
            ),
            key=lambda phrase: phrase["event_id"],
        ),
    )

    return world, make_answers(drafts, ids, stopped)
