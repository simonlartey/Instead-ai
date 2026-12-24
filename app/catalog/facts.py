"""Answers about an offer: yes, no or not known, each with a reason.

Missing or old information is never a "no".
"""

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import NamedTuple

from flask import current_app

from app.catalog.models import Availability, CatalogOffering
from app.demand.choices import Need


class Answer(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class Reason(StrEnum):
    # Not known.
    NOT_GIVEN = "not_given"
    OLD = "old"
    IN_THE_FUTURE = "in_the_future"
    # Yes or no.
    CONFIRMED = "confirmed"
    WITHIN_BUDGET = "within_budget"
    OVER_BUDGET = "over_budget"
    OPEN_ALL = "open_all_the_time"
    OPEN_PART = "open_part_of_the_time"
    OPEN_TOO_SHORT = "open_too_short"
    CLOSED = "closed"


class Fact(NamedTuple):
    answer: Answer
    reason: Reason


def freshness_problem(
    confirmed_at: datetime | None, now: datetime | None = None
) -> Fact | None:
    """Return "not known" if this was never confirmed or is too old."""

    if confirmed_at is None:
        return Fact(Answer.UNKNOWN, Reason.NOT_GIVEN)

    since, until = fresh_between(now)

    if confirmed_at < since:
        return Fact(Answer.UNKNOWN, Reason.OLD)

    if confirmed_at > until:
        return Fact(Answer.UNKNOWN, Reason.IN_THE_FUTURE)

    return None


def fresh_between(now: datetime | None = None) -> tuple[datetime, datetime]:
    """
    Return the first and last moment of a confirmation that counts.

    A date in the future is a mistake, and would never get old. A day is
    allowed for clocks that differ.
    """

    now = now or datetime.now(timezone.utc)
    days = current_app.config.get("CATALOG_FRESH_DAYS", 90)

    return now - timedelta(days=days), now + timedelta(days=1)


def is_available(
    offer: CatalogOffering, now: datetime | None = None
) -> Fact:
    problem = freshness_problem(offer.confirmed_at, now)

    if problem:
        return problem

    if offer.availability == Availability.UNKNOWN:
        return Fact(Answer.UNKNOWN, Reason.NOT_GIVEN)

    return _confirm(offer.availability == Availability.AVAILABLE)


def meets_need(
    offer: CatalogOffering, need: Need, now: datetime | None = None
) -> Fact:
    problem = freshness_problem(offer.confirmed_at, now)

    if problem:
        return problem

    if need in offer.needs_met:
        return _confirm(True)

    if need in offer.needs_not_met:
        return _confirm(False)

    return Fact(Answer.UNKNOWN, Reason.NOT_GIVEN)


def fits_budget(
    offer: CatalogOffering, budget_cents: int, now: datetime | None = None
) -> Fact:
    problem = freshness_problem(offer.confirmed_at, now)

    if problem:
        return problem

    if offer.price_cents is None:
        return Fact(Answer.UNKNOWN, Reason.NOT_GIVEN)

    if offer.price_cents <= budget_cents:
        return Fact(Answer.YES, Reason.WITHIN_BUDGET)

    return Fact(Answer.NO, Reason.OVER_BUDGET)


def _confirm(is_true: bool) -> Fact:
    return Fact(Answer.YES if is_true else Answer.NO, Reason.CONFIRMED)
