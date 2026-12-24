"""In which order the events arrive."""

from datetime import timedelta
from random import Random
from typing import Any

from app.demand.choices import CURRENCY
from app.demand.events import SCHEMA_VERSION
from simulation.demand import Draft


def deliver(
    chance: Random, drafts: list[Draft], ids: list[str]
) -> list[dict[str, Any]]:
    """Let each event arrive a few seconds after it happened."""

    arrivals = [
        {
            "arrived_at": (
                draft.occurred_at + timedelta(seconds=chance.randrange(1, 6))
            ).isoformat(),
            "event": {
                "id": event_id,
                "schema_version": SCHEMA_VERSION,
                "town": draft.town,
                "person_code": draft.person,
                "currency": CURRENCY,
                "occurred_at": draft.occurred_at.isoformat(),
                **draft.values,
            },
        }
        for event_id, draft in zip(ids, drafts, strict=True)
    ]

    return sorted(
        arrivals, key=lambda item: (item["arrived_at"], item["event"]["id"])
    )
