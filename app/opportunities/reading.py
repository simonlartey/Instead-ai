"""What a member of a business may read about opportunities.

They are about the whole area and hold nothing private of a business.
Numbers of people are rounded down already. A number that is too small
is empty, and looks the same as nobody.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.catalog.models import Business, BusinessLocation, CatalogOffering
from app.demand.choices import (
    BUDGET_LABELS,
    CATEGORY_LABELS,
    NEED_LABELS,
    TIME_WINDOW_LABELS,
    Category,
    Need,
    TimeWindow,
)
from app.demand.models import ANY_TIME, Community
from app.demand.trends import WEEK, read_weeks
from app.extensions import db
from app.gaps.evidence import last_finished_day
from app.gaps.models import GapDecision
from app.needs.groups import describe_group
from app.opportunities.finding import list_opportunities, list_related_groups
from app.opportunities.models import Opportunity
from app.opportunities.scoring import WEIGHTS

if TYPE_CHECKING:
    from app.offers.models import LimitedOffer


PAGE_SIZE = 20
LARGEST_PAGE = 50
SHOWN_WEEKS = 12


class OpportunityNotFoundError(LookupError):
    """Raised if the area of the business has no such opportunity."""


class CursorError(ValueError):
    """Raised if the list changed, or the cursor was never given."""


@dataclass(frozen=True)
class Filters:
    category: Category | None = None
    # A time, or "any" for needs that name none.
    time_window: str | None = None

    def fit(self, decision: GapDecision) -> bool:
        return self.category in (None, decision.category) and (
            self.time_window in (None, decision.time_window or ANY_TIME)
        )


def read_page(
    community: Community,
    filters: Filters,
    after: UUID | None = None,
    limit: int = PAGE_SIZE,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return one page, in the order of list_opportunities."""

    found = [
        item
        for item in list_opportunities(community)
        if filters.fit(item.decision)
    ]
    start = 0

    if after is not None:
        ids = [item.need_id for item in found]

        if after not in ids:
            raise CursorError("The list has changed. Start again.")

        start = ids.index(after) + 1

    page = found[start : start + limit]

    return {
        **describe_state(community, now),
        "total": len(found),
        "opportunities": [describe_opportunity(item) for item in page],
        "next_cursor": (
            str(page[-1].need_id) if start + limit < len(found) else None
        ),
    }


def find_opportunity(business: Business, need_id: UUID) -> Opportunity:
    """Return it if the area of this business has it now."""

    community = db.session.get_one(Community, business.community_id)

    for item in list_opportunities(community):
        if item.need_id == need_id:
            return item

    raise OpportunityNotFoundError


def read_opportunity(
    business: Business, need_id: UUID, now: datetime | None = None
) -> dict[str, Any]:
    """Return one opportunity with everything that it rests on."""

    community = db.session.get_one(Community, business.community_id)
    item = find_opportunity(business, need_id)
    decision = item.decision
    return {
        **describe_state(community, now),
        "opportunity": {
            **describe_opportunity(item),
            "score_version": item.score_version,
            "weights": WEIGHTS,
            "supply": {
                "cover": decision.cover,
                "covered_weekdays": decision.covered_weekdays,
                "unknown_weekdays": decision.unknown_weekdays,
                "offers": decision.offers,
                "known_offers": decision.known_offers,
                "checked": _describe_offers(decision, business.id),
            },
            "weeks": _describe_weeks(community, item),
            "related_groups": [
                {
                    "text": describe_group(group),
                    "people_at_least": group.people_at_least,
                }
                for group in list_related_groups(decision)
            ],
        },
    }


def describe_state(
    community: Community, now: datetime | None = None
) -> dict[str, Any]:
    """Say what the answer is about, and how new it is."""

    day = db.session.scalar(
        select(func.max(GapDecision.day)).where(
            GapDecision.community_id == community.id
        )
    )
    yesterday = last_finished_day(community, now or datetime.now(timezone.utc))

    return {
        "community": {
            "name": community.name,
            "is_synthetic": community.is_synthetic,
            "minimum_group_size": community.minimum_group_size,
        },
        # Without a need of enough people there is nothing to decide.
        "status": "not_enough_data" if day is None else "ok",
        "last_day": day and day.isoformat(),
        "is_old": day is not None and day < yesterday,
    }


def describe_opportunity(item: Opportunity) -> dict[str, Any]:
    decision = item.decision

    return {
        "id": str(item.need_id),
        "kind": item.kind,
        "cover": decision.cover,
        "need": describe_need(decision),
        "score": item.score,
        "parts": {
            "demand": item.demand,
            "unmet": item.unmet,
            "trend": item.trend,
        },
        "sureness": item.sureness,
        "doubts": item.doubts,
        "people_at_least": {
            name: getattr(decision, f"{name}_at_least") or None
            for name in ("asked", "wrote", "searched", "found", "not_found")
        },
        "trend": {
            "direction": item.direction,
            "change_percent": item.change_percent,
        },
    }


def describe_need(decision: "GapDecision | LimitedOffer") -> dict[str, Any]:
    window, price = decision.time_window, decision.max_price_cents

    return {
        "category": decision.category,
        "category_label": CATEGORY_LABELS[Category(decision.category)],
        "time_window": window,
        "time_window_label": window and TIME_WINDOW_LABELS[TimeWindow(window)],
        "week_part": decision.week_part,
        "max_price_cents": price,
        "price_label": None if price is None else BUDGET_LABELS[price],
        "needs": decision.needs,
        "need_labels": [NEED_LABELS[Need(need)] for need in decision.needs],
    }


def _describe_weeks(
    community: Community, item: Opportunity
) -> list[dict[str, Any]]:
    """Return the weeks that the saved trend compares, and some before."""

    weeks = read_weeks(community, item.made_at)[
        Category(item.decision.category)
    ][-SHOWN_WEEKS:]

    return [
        {
            "monday": monday.isoformat(),
            # Signs of demand, and not people.
            "signs_at_least": signs or None,
        }
        for monday, signs in zip(
            list_mondays(community, item.made_at, len(weeks)),
            weeks,
            strict=True,
        )
    ]


def list_mondays(
    community: Community, now: datetime, count: int
) -> list[date]:
    """Return the Mondays of the last whole weeks, the newest last."""

    day = now.astimezone(ZoneInfo(community.time_zone)).date()
    this_monday = day - timedelta(days=day.weekday())

    return [this_monday - back * WEEK for back in range(count, 0, -1)]


def _describe_offers(
    decision: GapDecision, business_id: int
) -> list[dict[str, Any]]:
    """Name each offer that was compared, the closest first."""

    checked = decision.checked_offers
    offers = {
        row.id: row
        for row in db.session.execute(
            select(
                CatalogOffering.id,
                CatalogOffering.confirmed_at,
                Business.id.label("business_id"),
                Business.name,
            )
            .join(
                BusinessLocation,
                BusinessLocation.id == CatalogOffering.location_id,
            )
            .join(Business, Business.id == BusinessLocation.business_id)
            .where(
                CatalogOffering.id.in_(
                    [offer["offering_id"] for offer in checked]
                ),
                Business.community_id == decision.community_id,
            )
        )
    }

    return [
        {
            # Empty if the offer is gone since then.
            "business": row and row.name,
            "is_yours": row is not None and row.business_id == business_id,
            "confirmed_on": (
                row.confirmed_at.date().isoformat()
                if row and row.confirmed_at
                else None
            ),
            "distance_meters": offer["distance_meters"],
            "fits": offer["fits"],
            "problems": offer["problems"],
        }
        for offer in sorted(checked, key=lambda one: one["distance_meters"])
        for row in [offers.get(offer["offering_id"])]
    ]
