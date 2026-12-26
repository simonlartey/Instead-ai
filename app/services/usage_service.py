import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from threading import Lock
from typing import Any
from zoneinfo import ZoneInfo

from flask import current_app, g
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.businesses.requests import delete_old_requests
from app.demand.requests import delete_expired_demand
from app.offers.claims import delete_old_claims
from app.offers.interest import delete_old_interest
from app.offers.messages import delete_old_messages
from app.extensions import db
from app.models.usage import (
    DailyUsage,
    SearchSample,
    UsageAction,
    WeeklyPlaceUsage,
)
from app.models.user import User
from app.services.account_service import repeat_deletions


SEARCH_TEXT_RETENTION = timedelta(days=30)
COUNT_RETENTION = timedelta(days=365)
MAX_TEXT_LENGTH = 200
REPORT_WEEKS = 8

PLACE_ACTIONS = frozenset(
    {
        UsageAction.PLACE_OPEN,
        UsageAction.PLACE_SAVE,
        UsageAction.DIRECTIONS,
        UsageAction.WEBSITE,
        UsageAction.CALL,
    }
)

EMAIL_PATTERN = re.compile(r"\S+@\S+\.\S+")
LONG_NUMBER_PATTERN = re.compile(r"\+?\d[\d\s().-]{5,}\d")


def clean_search_text(text: str) -> str:
    """Remove obvious contact details and shorten search text."""

    text = EMAIL_PATTERN.sub("[removed]", text)
    text = LONG_NUMBER_PATTERN.sub("[removed]", text)

    return " ".join(text.split())[:MAX_TEXT_LENGTH]


def can_view_usage(user: User | None) -> bool:
    """Return whether this user may open the usage dashboard."""

    return (
        user is not None
        and user.email.lower()
        in current_app.config.get("USAGE_VIEWER_EMAILS", ())
    )


def local_today() -> date:
    zone = ZoneInfo(
        current_app.config.get(
            "USAGE_TIME_ZONE",
            "America/New_York",
        )
    )

    return datetime.now(zone).date()


def week_of(day: date) -> date:
    """Return the Monday that starts the week."""

    return day - timedelta(days=day.weekday())


class UsageService:
    """Count product usage and summarize it for the owner."""

    def __init__(self) -> None:
        self._last_cleanup: date | None = None
        self._cleanup_lock = Lock()

    def record_search(
        self,
        text: str,
        *,
        has_exact_match: bool = True,
        is_follow_up: bool = False,
    ) -> None:
        """Count a search, and keep its text only with permission."""

        actions = [
            UsageAction.FOLLOW_UP
            if is_follow_up
            else UsageAction.SEARCH
        ]

        if not has_exact_match:
            actions.append(UsageAction.SEARCH_WITHOUT_MATCH)

        self._record(
            actions,
            shared_text=text,
            is_follow_up=is_follow_up,
        )

    def record_place_action(
        self,
        action: UsageAction,
        place_id: str,
    ) -> None:
        self._record([action], place_id=place_id)

    def _record(
        self,
        actions: list[UsageAction],
        *,
        place_id: str | None = None,
        shared_text: str | None = None,
        is_follow_up: bool = False,
    ) -> None:
        """
        Save counts for the current user.

        Counting must never break the feature being counted, so
        database errors are logged and swallowed. The owner's own
        activity is skipped so it does not inflate the numbers.
        """

        user = g.get("current_user")

        if user is None or can_view_usage(user):
            return

        today = local_today()

        try:
            for action in actions:
                _add_one(
                    DailyUsage,
                    user_id=user.id,
                    day=today,
                    action=action,
                )

            if place_id is not None:
                _add_one(
                    WeeklyPlaceUsage,
                    place_id=place_id,
                    week=week_of(today),
                    action=actions[0],
                )

            if shared_text and user.shares_search_text:
                db.session.add(
                    SearchSample(
                        week=week_of(today),
                        text=clean_search_text(shared_text),
                        is_follow_up=is_follow_up,
                    )
                )

            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception(
                "Usage could not be recorded."
            )

    def clean_up_if_due(self) -> None:
        """Delete expired data once a day, on the first request."""

        today = local_today()

        with self._cleanup_lock:
            if self._last_cleanup == today:
                return

            self._last_cleanup = today

        try:
            # Soon after a restore, as the app has to start again for it.
            repeat_deletions()
            self.delete_everything_expired()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception(
                "Expired data could not be deleted."
            )

    @classmethod
    def delete_everything_expired(cls) -> None:
        """Delete what belongs to people and is old enough."""

        cls.delete_expired(local_today())
        delete_expired_demand()
        delete_old_interest()
        delete_old_claims()
        delete_old_messages()
        delete_old_requests()

    @staticmethod
    def delete_expired(today: date) -> None:
        # Samples only store their week's Monday, so counting from
        # Monday deletes text at 30 days or slightly sooner.
        db.session.execute(
            delete(SearchSample).where(
                SearchSample.week <= today - SEARCH_TEXT_RETENTION
            )
        )
        db.session.execute(
            delete(DailyUsage).where(
                DailyUsage.day <= today - COUNT_RETENTION
            )
        )
        db.session.execute(
            delete(WeeklyPlaceUsage).where(
                WeeklyPlaceUsage.week <= today - COUNT_RETENTION
            )
        )
        db.session.commit()

    def build_report(self) -> dict[str, Any]:
        """Summarize usage without showing who did what."""

        this_week = week_of(local_today())
        weeks = [
            this_week - timedelta(weeks=offset)
            for offset in range(REPORT_WEEKS)
        ]
        rows = db.session.scalars(
            select(DailyUsage).where(DailyUsage.day >= weeks[-1])
        ).all()
        first_used = dict(
            db.session.execute(
                select(
                    DailyUsage.user_id,
                    func.min(DailyUsage.day),
                ).group_by(DailyUsage.user_id)
            ).all()
        )

        days_used: dict[int, set[date]] = defaultdict(set)
        people: dict[date, set[int]] = defaultdict(set)
        totals: dict[date, Counter] = defaultdict(Counter)

        for row in rows:
            week = week_of(row.day)
            days_used[row.user_id].add(row.day)
            people[week].add(row.user_id)
            totals[week][row.action] += row.count

        return {
            "account_count": db.session.scalar(
                select(func.count()).select_from(User)
            ),
            "people": len(days_used),
            "came_back": sum(
                len(days) > 1 for days in days_used.values()
            ),
            "weeks": [
                {
                    "start": week,
                    "people": len(people[week]),
                    "returning": sum(
                        first_used[user_id] < week
                        for user_id in people[week]
                    ),
                    "searches": totals[week][UsageAction.SEARCH],
                    "without_match": totals[week][
                        UsageAction.SEARCH_WITHOUT_MATCH
                    ],
                    "follow_ups": totals[week][
                        UsageAction.FOLLOW_UP
                    ],
                    "place_actions": sum(
                        totals[week][action]
                        for action in PLACE_ACTIONS
                    ),
                }
                for week in weeks
            ],
            "places": self._top_places(weeks[-1]),
            "samples": db.session.execute(
                select(
                    func.lower(SearchSample.text).label("text"),
                    func.count().label("times"),
                )
                .group_by(func.lower(SearchSample.text))
                .order_by(
                    func.count().desc(),
                    func.lower(SearchSample.text),
                )
                .limit(100)
            ).all(),
        }

    @staticmethod
    def _top_places(since: date) -> list[dict[str, Any]]:
        places: dict[str, Counter] = defaultdict(Counter)

        for row in db.session.scalars(
            select(WeeklyPlaceUsage).where(
                WeeklyPlaceUsage.week >= since
            )
        ):
            places[row.place_id][row.action.value] += row.count

        return [
            {"place_id": place_id, "actions": actions}
            for place_id, actions in sorted(
                places.items(),
                key=lambda item: (-item[1].total(), item[0]),
            )[:20]
        ]


def _add_one(model, **key: Any) -> None:
    """Add one to a counter, creating it if needed."""

    # One atomic statement, so simultaneous requests cannot lose counts.
    db.session.execute(
        insert(model)
        .values(**key, count=1)
        .on_conflict_do_update(
            index_elements=list(key),
            set_={"count": model.count + 1},
        )
    )
