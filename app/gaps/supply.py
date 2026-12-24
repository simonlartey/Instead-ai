"""Says whether the catalog covers one need, and why.

It uses only answers of the catalog. Missing or old information makes
the result "not known", and never "nobody offers this".
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import StrEnum

from app.catalog.facts import (
    Answer,
    Fact,
    fits_budget,
    is_available,
    meets_need,
)
from app.catalog.hours import Hours, load_hours
from app.catalog.search import NearbyOffer, find_offers
from app.demand.choices import Category, Need, TimeWindow
from app.demand.models import Community


NEARBY_METERS = 5_000

WEEKDAYS = (0, 1, 2, 3, 4)
WEEKEND = (5, 6)

# Any Monday. The question is about a usual week.
_MONDAY = date(2026, 6, 1)


class Cover(StrEnum):
    # An offer nearby fits on each of the days.
    FULL = "full"
    # One nearby fits, but only on some of the days.
    SOME_DAYS = "some_days"
    # One fits, but only farther away.
    FAR_AWAY = "far_away"
    # None fits, and that is known.
    NONE = "none"
    # None fits for sure, and something is missing or old. This is also
    # the answer of an empty catalog.
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Wish:
    """What a group of people wants. None means no preference."""

    category: Category
    weekdays: tuple[int, ...]
    time_window: TimeWindow | None = None
    max_price_cents: int | None = None
    needs: tuple[Need, ...] = ()


@dataclass(frozen=True)
class CheckedOffer:
    """One offer, and what speaks for and against it."""

    offering_id: int
    distance_meters: int
    # One answer for each weekday of the wish.
    fits: dict[int, Answer]
    # The conditions that are not met or not known, with the reason.
    problems: dict[str, Fact]

    @property
    def is_nearby(self) -> bool:
        return self.distance_meters <= NEARBY_METERS

    def fits_on(self, weekday: int) -> bool:
        return self.fits[weekday] == Answer.YES

    @property
    def could_fit(self) -> bool:
        return Answer.UNKNOWN in self.fits.values()


@dataclass(frozen=True)
class Supply:
    cover: Cover
    # The weekdays on which an offer nearby fits.
    covered_weekdays: tuple[int, ...]
    # Of the others, those on which an offer nearby might still fit.
    unknown_weekdays: tuple[int, ...]
    offers: tuple[CheckedOffer, ...]

    @property
    def known_offers(self) -> int:
        """Count the offers that have a clear answer for each day."""

        return sum(not offer.could_fit for offer in self.offers)


def check_supply(
    community: Community, wish: Wish, now: datetime | None = None
) -> Supply:
    """Compare the wish with every offer of its category in the area."""

    offers = find_offers(
        community.id,
        wish.category,
        latitude=community.latitude,
        longitude=community.longitude,
        within_meters=community.radius_km * 1000,
    )
    hours = load_hours(found.location.id for found in offers)

    return judge_offers(
        wish, [check_offer(wish, found, hours, now) for found in offers]
    )


def check_offer(
    wish: Wish,
    found: NearbyOffer,
    hours: Mapping[int, Hours],
    now: datetime | None = None,
) -> CheckedOffer:
    offer = found.offer
    facts = {"available": is_available(offer, now)}
    facts |= {need: meets_need(offer, need, now) for need in wish.needs}

    if wish.max_price_cents is not None:
        facts["price"] = fits_budget(offer, wish.max_price_cents, now)

    opening: dict[int, Fact] = {}

    if wish.time_window is not None:
        # A holiday says nothing about a usual week.
        usual = replace(hours[found.location.id], exceptions={})
        opening = {
            weekday: usual.is_open(
                _MONDAY + timedelta(days=weekday), wish.time_window, now
            )
            for weekday in wish.weekdays
        }

    return CheckedOffer(
        offering_id=offer.id,
        distance_meters=round(found.distance_meters),
        fits={
            weekday: _combine(
                [*facts.values(), *_only(opening.get(weekday))]
            )
            for weekday in wish.weekdays
        },
        problems={
            name: fact
            for name, fact in {
                **facts,
                **{f"open_{day}": fact for day, fact in opening.items()},
            }.items()
            if fact.answer != Answer.YES
        },
    )


def judge_offers(wish: Wish, offers: Collection[CheckedOffer]) -> Supply:
    nearby = [offer for offer in offers if offer.is_nearby]
    covered = tuple(
        weekday
        for weekday in wish.weekdays
        if any(offer.fits_on(weekday) for offer in nearby)
    )

    if len(covered) == len(wish.weekdays):
        cover = Cover.FULL
    elif covered:
        cover = Cover.SOME_DAYS
    elif any(offer.fits_on(day) for offer in offers for day in wish.weekdays):
        cover = Cover.FAR_AWAY
    elif not offers or any(offer.could_fit for offer in offers):
        cover = Cover.UNKNOWN
    else:
        cover = Cover.NONE

    unknown = tuple(
        weekday
        for weekday in wish.weekdays
        if weekday not in covered
        and (
            not offers
            or any(offer.fits[weekday] == Answer.UNKNOWN for offer in nearby)
        )
    )

    return Supply(cover, covered, unknown, tuple(offers))


def _combine(facts: Iterable[Fact]) -> Answer:
    """One "no" is enough to say no, whatever else is missing."""

    answers = {fact.answer for fact in facts}

    for answer in (Answer.NO, Answer.UNKNOWN):
        if answer in answers:
            return answer

    return Answer.YES


def _only(fact: Fact | None) -> tuple[Fact, ...]:
    return () if fact is None else (fact,)
