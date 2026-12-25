"""Invented demand, so that the totals have something to count."""

import hashlib
import random
from datetime import datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import insert as plain_insert, select
from sqlalchemy.dialects.postgresql import insert

from app.demand.choices import CURRENCY, Category, TimeWindow
from app.demand.events import SCHEMA_VERSION
from app.demand.models import (
    Community,
    DemandEvent,
    EventSource,
    EventType,
    OutboxEntry,
    Outcome,
    PersonCode,
)
from app.extensions import db
from app.services.demo_service import DEMO_COMMUNITY, DemoError


# What, when, for how much, and the share of people who search for it,
# do not find it, and ask for it on a day. One story for a category.
STORIES = (
    (Category.MEALS, TimeWindow.LATE_NIGHT, 1000, 0.7, 0.45, 0.3),
    (Category.STUDY_SPACE, TimeWindow.EVENING, None, 0.5, 0.2, 0.15),
    (Category.COFFEE, None, None, 0.6, 0.05, 0.03),
    (Category.REPAIRS, None, None, 0.1, 0.08, 0.05),
    (Category.ENTERTAINMENT, TimeWindow.EVENING, 2000, 0.3, 0.15, 0.1),
    (Category.PERSONAL_CARE, None, 3500, 0.2, 0.1, 0.06),
)


def add_demo_demand(*, people: int, days: int) -> int:
    """
    Add invented events for finished days and return how many are new.

    The same numbers always make the same events, so this is safe to
    repeat.
    """

    community = db.session.scalar(
        select(Community).filter_by(
            name=DEMO_COMMUNITY["name"], is_synthetic=True
        )
    )

    if community is None:
        raise DemoError("Run this first: flask --app run.py demo seed")

    zone = ZoneInfo(community.time_zone)
    today = datetime.now(zone).date()
    codes = [_digest("person", person).hex() for person in range(people)]
    events = [
        event
        for back in range(1, days + 1)
        for event in _events_of(today - timedelta(days=back), zone, codes)
    ]

    db.session.execute(
        insert(PersonCode)
        .values([{"code": code} for code in codes])
        .on_conflict_do_nothing()
    )
    added = db.session.scalars(
        insert(DemandEvent)
        .on_conflict_do_nothing(index_elements=[DemandEvent.id])
        .returning(DemandEvent.id),
        [{**event, "community_id": community.id} for event in events],
    ).all()

    if added:
        db.session.execute(
            plain_insert(OutboxEntry),
            [{"event_id": event_id} for event_id in added],
        )

    db.session.commit()

    return len(added)


def _events_of(day, zone, codes):
    chance = random.Random(day.toordinal())

    for person, code in enumerate(codes):
        for category, time_window, budget, *shares in STORIES:
            for event_type, share in zip(
                (
                    EventType.SEARCH_COMPLETED,
                    EventType.RESULT_FEEDBACK,
                    EventType.NEED_REQUESTED,
                ),
                shares,
                strict=True,
            ):
                if chance.random() >= share:
                    continue

                # Some people search for the same thing again.
                times = (
                    chance.choice((1, 1, 2, 3))
                    if event_type == EventType.SEARCH_COMPLETED
                    else 1
                )

                for number in range(times):
                    minutes = chance.randrange(24 * 60)
                    yield {
                        "id": UUID(
                            bytes=_digest(
                                day, person, category, event_type, number
                            )[:16]
                        ),
                        "schema_version": SCHEMA_VERSION,
                        "event_type": event_type,
                        "source": EventSource.SIMULATOR,
                        "is_synthetic": True,
                        "person_code": code,
                        "category": category,
                        "budget_cents": budget,
                        "currency": CURRENCY,
                        "time_window": time_window,
                        "needs": [],
                        "outcome": (
                            Outcome.NOT_FOUND
                            if event_type == EventType.RESULT_FEEDBACK
                            else None
                        ),
                        "occurred_at": datetime.combine(
                            day, time(minutes // 60, minutes % 60), zone
                        ),
                    }


def _digest(*parts) -> bytes:
    text = ":".join(str(part) for part in ("invented", *parts))

    return hashlib.sha256(text.encode()).digest()
