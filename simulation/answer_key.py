"""Writes down what is true about the towns. Only an evaluation reads it."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from simulation.demand import LOST_DAYS, SPIKE_DAY, Draft
from simulation.profiles import LAST_DAY, MINIMUM_GROUP, RECENT_DAYS
from simulation.stories import CASES


@dataclass
class Answers:
    """What only the evaluation may read."""

    cases: list[dict[str, Any]]
    events: list[dict[str, Any]]
    notes: dict


def make_answers(
    drafts: list[Draft], ids: list[str], stopped: dict[str, datetime]
) -> Answers:
    first_recent = LAST_DAY - timedelta(days=RECENT_DAYS - 1)
    people: dict[str | None, set[str]] = defaultdict(set)
    counts = Counter(draft.case for draft in drafts)

    for draft in drafts:
        if (
            draft.person not in stopped
            and draft.occurred_at.date() >= first_recent
        ):
            people[draft.case].add(draft.person)

    return Answers(
        cases=_rank(
            [
                {
                    "id": case.id,
                    "story": case.story,
                    "split": case.split,
                    "town": case.town,
                    "group": case.subject,
                    "category": case.category,
                    "time_window": case.time_window,
                    "days": list(case.days),
                    "max_price_cents": case.budget_cents,
                    "needs": sorted(case.needs),
                    "truth": case.truth,
                    "unmet_percent": case.unmet_percent,
                    "events": counts[case.id],
                    "recent_people": len(people[case.id]),
                }
                for case in CASES
            ]
        ),
        events=sorted(
            (
                {
                    "event_id": event_id,
                    "case": draft.case,
                    "split": draft.split,
                    "phrase": draft.phrase
                    and {
                        **draft.phrase._asdict(),
                        "text": draft.text,
                    },
                }
                for event_id, draft in zip(ids, drafts, strict=True)
            ),
            key=lambda event: event["event_id"],
        ),
        notes={
            "last_day": LAST_DAY.isoformat(),
            "lost_days": sorted(
                (LAST_DAY - timedelta(days=back)).isoformat()
                for back in LOST_DAYS
            ),
            "spike_day": (LAST_DAY - timedelta(days=SPIKE_DAY)).isoformat(),
            "stopped_sharing": sorted(stopped),
        },
    )


def _rank(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Order the needs that nobody covers by how much is missing.

    That is the number of people, times the part that is not covered. A
    group that is too small to show has no place in the order.
    """

    missing = sorted(
        (
            case
            for case in cases
            if case["unmet_percent"] and case["recent_people"] >= MINIMUM_GROUP
        ),
        key=lambda case: (
            -case["unmet_percent"] * case["recent_people"],
            case["id"],
        ),
    )
    places = {case["id"]: place for place, case in enumerate(missing, 1)}

    return [
        {
            **case,
            "can_be_shown": case["recent_people"] >= MINIMUM_GROUP,
            "importance": places.get(case["id"]),
        }
        for case in cases
    ]
