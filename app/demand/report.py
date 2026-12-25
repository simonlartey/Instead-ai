"""What the owner may see about demand and its delivery.

This is the only way out for the totals. A trend also shows them, but it
only adds up numbers that are shown here. What this protects, and what
it does not, is in docs/adr/0005-consent-and-privacy.md:

- A total about too few people looks the same as no demand at all.
- Other totals are rounded down to a multiple of the smallest group.
- Only finished days, and no sums, weeks or filters. No number can be
  taken from another to find a small group.
"""

from collections.abc import Mapping
from datetime import date, datetime, timedelta
from itertools import product
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, select

from app.demand.choices import CATEGORY_LABELS, TIME_WINDOW_LABELS
from app.demand.models import (
    ANY_TIME,
    Community,
    DemandEvent,
    DemandTotal,
    FailedEvent,
    OutboxEntry,
    ProcessingReceipt,
    Signal,
)
from app.demand.totals import TOTAL_DAYS
from app.extensions import db


TIME_LABELS: dict[str, str] = {
    ANY_TIME: "No time named",
    **{str(window): label for window, label in TIME_WINDOW_LABELS.items()},
}
NOT_ENOUGH = {"status": "not_enough_data"}


class ReportError(ValueError):
    """Raised for an area or a day that has no report."""


def parse_report_choice(values: Mapping[str, str]) -> dict:
    """Read the area and the day from an address."""

    try:
        return {
            "community_id": (
                int(values["community_id"])
                if values.get("community_id")
                else None
            ),
            "day": (
                date.fromisoformat(values["day"])
                if values.get("day")
                else None
            ),
        }
    except ValueError as error:
        raise ReportError("Choose an area and a day.") from error


def build_demand_report(
    community_id: int | None = None,
    day: date | None = None,
) -> dict:
    """Return the safe totals of one area on one finished day."""

    communities = db.session.scalars(
        select(Community).order_by(Community.is_synthetic, Community.name)
    ).all()

    if not communities and community_id is None:
        return {"communities": [], "community": None}

    community = next(
        (
            item
            for item in communities
            if community_id in (None, item.id)
        ),
        None,
    )

    if community is None:
        raise ReportError("This area does not exist.")

    today = datetime.now(ZoneInfo(community.time_zone)).date()
    latest = today - timedelta(days=1)
    earliest = today - timedelta(days=TOTAL_DAYS)
    day = day or latest

    if not earliest <= day <= latest:
        raise ReportError("Choose a finished day from the last 180 days.")

    minimum = community.minimum_group_size
    enough = {
        (total.category, total.time_window, total.signal): {
            "status": "ok",
            "at_least": total.people // minimum * minimum,
            "formula_version": total.formula_version,
        }
        for total in db.session.scalars(
            select(DemandTotal).where(
                DemandTotal.community_id == community.id,
                DemandTotal.day == day,
                DemandTotal.people >= minimum,
            )
        )
    }

    return {
        "communities": [_describe(item) for item in communities],
        "community": _describe(community),
        "day": day.isoformat(),
        "earliest_day": earliest.isoformat(),
        "latest_day": latest.isoformat(),
        # Every possible total, so that a missing one says nothing.
        "totals": [
            {
                "category": str(category),
                "time_window": str(time_window),
                **{
                    str(signal): enough.get(
                        (category, time_window, signal), NOT_ENOUGH
                    )
                    for signal in Signal
                },
            }
            for category, time_window in product(CATEGORY_LABELS, TIME_LABELS)
        ],
    }


def _describe(community: Community) -> dict:
    return {
        "id": community.id,
        "name": community.name,
        "is_synthetic": community.is_synthetic,
        "minimum_group_size": community.minimum_group_size,
    }


def build_jobs_report() -> dict:
    """Return how the delivery of events is doing, over all areas."""

    is_unsent = OutboxEntry.sent_at.is_(None)
    has_receipt = exists().where(
        ProcessingReceipt.event_id == DemandEvent.id
    )
    has_failed = exists().where(FailedEvent.event_id == DemandEvent.id)
    is_open = ~has_receipt & ~has_failed
    oldest = func.min(DemandEvent.received_at).filter(is_open)
    row = db.session.execute(
        select(
            func.count().filter(is_unsent).label("waiting"),
            func.count().filter(~is_unsent).label("sent"),
            func.count().filter(has_receipt).label("handled"),
            func.count().filter(has_failed).label("failed"),
            func.coalesce(
                func.extract("epoch", func.now() - oldest), 0
            ).label("lag"),
        )
        .select_from(DemandEvent)
        .join(OutboxEntry, OutboxEntry.event_id == DemandEvent.id)
    ).one()

    return {
        "waiting": row.waiting,
        "sent": row.sent,
        "handled": row.handled,
        "failed": row.failed,
        "lag_seconds": max(round(float(row.lag)), 0),
        "failed_reasons": [
            {"reason": reason, "count": count}
            for reason, count in db.session.execute(
                select(FailedEvent.reason, func.count())
                .group_by(FailedEvent.reason)
                .order_by(func.count().desc(), FailedEvent.reason)
            )
        ],
    }
