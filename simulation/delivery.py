"""In which order the events arrive, and who stops sharing."""

from datetime import datetime, time, timedelta
from random import Random
from typing import Any

from app.demand.choices import CURRENCY
from app.demand.events import SCHEMA_VERSION
from simulation.demand import Draft
from simulation.profiles import END, LAST_DAY


# Counted back from the last day.
STOP_DAY = 5


def choose_who_stops(
    chance: Random, drafts: list[Draft]
) -> dict[str, datetime]:
    """Return when some of the people with mixed-up events stop sharing."""

    # Not the one who repeats a search, or that would be gone too.
    people = sorted(
        {draft.person for draft in drafts if draft.can_mix_up}
        - {draft.person for draft in drafts if draft.is_repeat}
    )
    moment = datetime.combine(LAST_DAY - timedelta(days=STOP_DAY), time(12))

    return {
        person: moment + timedelta(minutes=chance.randrange(600))
        for person in chance.sample(people, max(1, len(people) // 10))
    }


def deliver(
    chance: Random,
    drafts: list[Draft],
    ids: list[str],
    stopped: dict[str, datetime],
) -> list[dict[str, Any]]:
    """
    Put everything in the order in which it arrives.

    Some events come days late, twice, or after their person stopped
    sharing. Those of a person who stopped must not count.
    """

    arrivals = []

    for event_id, draft in zip(ids, drafts, strict=True):
        event = {
            "id": event_id,
            "schema_version": SCHEMA_VERSION,
            "town": draft.town,
            "person_code": draft.person,
            "currency": CURRENCY,
            "occurred_at": draft.occurred_at.isoformat(),
            **draft.values,
        }
        delays = [chance.randrange(1, 6)]

        if draft.can_mix_up:
            if chance.randrange(100) < 30:
                delays = [chance.randrange(3_600, 3 * 86_400)]

            if chance.randrange(100) < 20:
                delays.append(delays[0] + chance.randrange(1, 86_400))

        for delay in delays:
            arrived = min(
                draft.occurred_at + timedelta(seconds=delay),
                END - timedelta(seconds=1),
            )
            arrivals.append(
                {"arrived_at": arrived.isoformat(), "event": event}
            )

    arrivals += [
        {"arrived_at": moment.isoformat(), "stops_sharing": person}
        for person, moment in stopped.items()
    ]

    return sorted(
        arrivals,
        key=lambda item: (
            item["arrived_at"],
            item["event"]["id"] if "event" in item else "",
        ),
    )
