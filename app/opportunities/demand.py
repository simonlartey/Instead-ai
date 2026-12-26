"""The weekly demand of an area, and how well the known offers cover it.

Each number is made only from those that the other pages show already:
rounded weeks and saved decisions. So it says nothing new about a small
group. See docs/adr/0032-area-demand.md.
"""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select

from app.demand.choices import CATEGORY_LABELS
from app.demand.models import Community
from app.demand.trends import judge_trend, read_weeks
from app.extensions import db
from app.gaps.evidence import WeekPart
from app.gaps.models import GapDecision
from app.gaps.supply import Cover
from app.opportunities.reading import (
    SHOWN_WEEKS,
    describe_state,
    list_mondays,
)


def read_demand(
    community: Community, now: datetime | None = None
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    weeks = read_weeks(community, now)
    # Each category has the same weeks.
    shown = min(SHOWN_WEEKS, *map(len, weeks.values()))
    covers = _count_covers(community)

    return {
        **describe_state(community, now),
        "mondays": [
            monday.isoformat()
            for monday in list_mondays(community, now, shown)
        ],
        "categories": [
            {
                "category": category,
                "category_label": label,
                # Signs of demand, and not people. Empty is too few to show.
                "signs_at_least": [
                    count or None for count in weeks[category][-shown:]
                ],
                "trend": {
                    "direction": trend.direction,
                    "change_percent": trend.change_percent,
                },
                "covers": {
                    part: {
                        cover: covers[category, part][cover] for cover in Cover
                    }
                    for part in WeekPart
                },
            }
            for category, label in CATEGORY_LABELS.items()
            for trend in [judge_trend(weeks[category])]
            if any(weeks[category][-shown:])
        ],
    }


def _count_covers(
    community: Community,
) -> defaultdict[tuple[str, str], Counter[str]]:
    """
    Count how the catalog covers the needs of a category, by their days.

    These are all needs of enough people, and not only the missing ones.
    """

    newest = (
        select(func.max(GapDecision.day))
        .where(GapDecision.community_id == community.id)
        .scalar_subquery()
    )
    covers: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)

    for category, part, cover, count in db.session.execute(
        select(
            GapDecision.category,
            GapDecision.week_part,
            GapDecision.cover,
            func.count(),
        )
        .where(
            GapDecision.community_id == community.id,
            GapDecision.day == newest,
        )
        .group_by(
            GapDecision.category, GapDecision.week_part, GapDecision.cover
        )
    ):
        covers[category, part][cover] = count

    return covers
