"""Puts the invented towns into a database, and takes them out again.

The events arrive as real ones do: with a person code, in the order of
their arrival, and waiting in the outbox. The relay and the worker do
the rest. This never reads the answers.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, NamedTuple, cast
from uuid import UUID
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import (
    CursorResult,
    Delete,
    Insert,
    delete,
    func,
    insert as plain_insert,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.catalog.models import Availability, CatalogSource
from app.demand.models import (
    ANY_TIME,
    EventSource,
    EventType,
    Outcome,
    Signal,
)
from app.demand.totals import FORMULA_VERSION, delete_events
from app.extensions import db
from app.models import (
    Business,
    BusinessLocation,
    CatalogOffering,
    Community,
    ConsumerRequest,
    DemandEvent,
    DemandTotal,
    NeedPhrase,
    OpeningInterval,
    OutboxEntry,
    PersonCode,
)
from app.startup import check_database
from simulation.generate import World
from simulation.profiles import LAST_DAY, RECENT_DAYS
from simulation.stories import TOWNS


ENVIRONMENTS = ("development", "test", "demo")

# Rows in one statement.
_BATCH = 2_000


class TownError(ValueError):
    """Raised when a town must not be loaded or removed."""


class Loaded(NamedTuple):
    towns: int
    businesses: int
    events: int
    phrases: int
    totals: int


class Removed(NamedTuple):
    towns: int
    businesses: int
    events: int
    requests: int


def check_place() -> None:
    """Allow only a database where invented data belongs."""

    if current_app.config.get("ENVIRONMENT") not in ENVIRONMENTS:
        raise TownError(
            "Set APP_ENV to development, test or demo first."
        )

    check_database(cast(Any, current_app)._get_current_object())


def load_towns(world: World, now: datetime | None = None) -> Loaded | None:
    """
    Load every town at once, or nothing at all.

    Return None if they are there already.
    """

    check_place()
    now = now or datetime.now(timezone.utc)

    if set(_find_towns()) == {town["name"] for town in world.towns}:
        return None

    if _find_towns():
        raise TownError("Only some towns are there. Remove them first.")

    try:
        result = _load(world, now)
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise TownError("The database refused the towns.") from error
    except Exception:
        db.session.rollback()
        raise

    return result


def _find_towns() -> dict[str, Community]:
    towns = {
        town.name: town
        for town in db.session.scalars(
            select(Community).where(
                Community.name.in_([town.name for town in TOWNS.values()])
            )
        )
    }

    if any(not town.is_synthetic for town in towns.values()):
        raise TownError("A real area has the name of an invented town.")

    return towns


def _load(world: World, now: datetime) -> Loaded:
    communities = {}
    clocks = {}
    businesses = 0

    for town in world.towns:
        clock = clocks[town["key"]] = _Clock(town["time_zone"], now)
        community = communities[town["key"]] = Community(
            **{
                name: town[name]
                for name in (
                    "name",
                    "latitude",
                    "longitude",
                    "radius_km",
                    "time_zone",
                    "minimum_group_size",
                )
            },
            is_synthetic=True,
            counted_from=clock.move_day(_FIRST_EVENT_DAY),
        )
        db.session.add(community)
        db.session.flush()

        for business in town["businesses"]:
            _add_business(community, business, now)
            businesses += 1

    recent, old = [], {}

    for item in world.arrivals:
        event = item.get("event")

        if event is None or _day_of(event) >= _FIRST_EVENT_DAY:
            recent.append(item)
        else:
            old[event["id"]] = event

    totals = _add_old_totals(old.values(), communities, clocks)
    events, phrases = _add_events(
        recent,
        {phrase["event_id"]: phrase["text"] for phrase in world.phrases},
        communities,
        clocks,
    )

    return Loaded(len(world.towns), businesses, events, phrases, totals)


# Earlier events would be deleted soon, as they are 30 days old. Their
# days are loaded as finished totals, which is what remains of them.
_FIRST_EVENT_DAY = LAST_DAY - timedelta(days=RECENT_DAYS - 1)


class _Clock:
    """Moves the calendar of the files to the last finished weeks."""

    def __init__(self, time_zone: str, now: datetime) -> None:
        self._zone = ZoneInfo(time_zone)
        yesterday = now.astimezone(self._zone).date() - timedelta(days=1)
        # Whole weeks, so that a Saturday stays a Saturday.
        self._shift = timedelta(weeks=(yesterday - LAST_DAY).days // 7)

    def move_day(self, day: date) -> date:
        return day + self._shift

    def move(self, moment: str) -> datetime:
        return (datetime.fromisoformat(moment) + self._shift).replace(
            tzinfo=self._zone
        )


def _day_of(event: dict) -> date:
    return datetime.fromisoformat(event["occurred_at"]).date()


def _add_business(community: Community, data: dict, now: datetime) -> None:
    business = Business(
        community_id=community.id, is_synthetic=True, name=data["name"]
    )
    db.session.add(business)
    db.session.flush()
    location = BusinessLocation(
        business_id=business.id,
        is_synthetic=True,
        latitude=data["latitude"],
        longitude=data["longitude"],
        hours_confirmed_at=_ago(now, data["hours_days_ago"]),
    )
    db.session.add(location)
    db.session.flush()

    offer = data["offer"]
    db.session.add_all(
        [
            CatalogOffering(
                location_id=location.id,
                is_synthetic=True,
                category=offer["category"],
                price_cents=offer["price_cents"],
                needs_met=offer["needs_met"],
                needs_not_met=offer["needs_not_met"],
                availability=_AVAILABILITY[offer["is_available"]],
                source=CatalogSource.SIMULATOR,
                confirmed_at=_ago(now, offer["confirmed_days_ago"]),
            ),
            *(
                OpeningInterval(
                    location_id=location.id,
                    weekday=hours["weekday"],
                    opens=_read_time(hours["opens"]),
                    closes=_read_time(hours["closes"]),
                )
                for hours in data["hours"]
            ),
        ]
    )


_AVAILABILITY = {
    True: Availability.AVAILABLE,
    False: Availability.UNAVAILABLE,
    None: Availability.UNKNOWN,
}


def _ago(now: datetime, days: int | None) -> datetime | None:
    return None if days is None else now - timedelta(days=days)


def _read_time(value: str | None) -> time | None:
    return None if value is None else time.fromisoformat(value)


def _add_events(
    arrivals: list[dict],
    phrases: dict[str, str],
    communities: dict[str, Community],
    clocks: dict[str, _Clock],
) -> tuple[int, int]:
    """Let everything arrive, and return how much of it stays."""

    codes = sorted(
        {
            item["event"]["person_code"]
            for item in arrivals
            if "event" in item
        }
    )
    _insert(insert(PersonCode), [{"code": code} for code in codes])
    allowed = set(codes)
    events: dict[str, dict[str, Any]] = {}

    for item in arrivals:
        if "event" not in item:
            # Their events go, and what arrives later is refused.
            allowed.discard(item["stops_sharing"])
            events = {
                event_id: event
                for event_id, event in events.items()
                if event["person_code"] in allowed
            }
            continue

        event = item["event"]

        # An event that arrives again changes nothing.
        if event["person_code"] not in allowed or event["id"] in events:
            continue

        clock = clocks[event["town"]]
        events[event["id"]] = {
            "id": UUID(event["id"]),
            "community_id": communities[event["town"]].id,
            "is_synthetic": True,
            "source": EventSource.SIMULATOR,
            "occurred_at": clock.move(event["occurred_at"]),
            "received_at": clock.move(item["arrived_at"]),
            **{
                name: event[name]
                for name in (
                    "schema_version",
                    "event_type",
                    "person_code",
                    "category",
                    "budget_cents",
                    "currency",
                    "time_window",
                    "needs",
                    "outcome",
                )
            },
        }

    db.session.execute(
        delete(PersonCode).where(
            PersonCode.code.in_(set(codes) - allowed)
        )
    )
    texts = [
        {
            "event_id": event["id"],
            "is_synthetic": True,
            "text": phrases[event_id],
        }
        for event_id, event in events.items()
        if event_id in phrases
    ]
    _insert(plain_insert(DemandEvent), list(events.values()))
    _insert(plain_insert(NeedPhrase), texts)
    _insert(
        plain_insert(OutboxEntry),
        [{"event_id": event["id"]} for event in events.values()],
    )

    return len(events), len(texts)


def _add_old_totals(
    events: Iterable[dict],
    communities: dict[str, Community],
    clocks: dict[str, _Clock],
) -> int:
    """Save what would be left of the earlier days."""

    people = defaultdict(set)

    for event in events:
        signal = _signal_of(event)

        if signal is not None:
            people[
                event["town"],
                clocks[event["town"]].move_day(_day_of(event)),
                event["category"],
                event["time_window"] or ANY_TIME,
                signal,
            ].add(event["person_code"])

    rows = [
        {
            "community_id": communities[town].id,
            "day": day,
            "category": category,
            "time_window": time_window,
            "signal": signal,
            "people": len(codes),
            "formula_version": FORMULA_VERSION,
        }
        for (town, day, category, time_window, signal), codes in people.items()
        # Smaller ones are deleted when a day is closed.
        if len(codes) >= communities[town].minimum_group_size
    ]
    _insert(plain_insert(DemandTotal), rows)

    return len(rows)


def _signal_of(event: dict) -> Signal | None:
    if event["event_type"] == EventType.NEED_REQUESTED:
        return Signal.REQUESTED

    if event["event_type"] == EventType.SEARCH_COMPLETED:
        return Signal.SEARCHED

    return (
        Signal.NOT_FOUND if event["outcome"] == Outcome.NOT_FOUND else None
    )


def _insert(statement: Insert, rows: list[dict]) -> None:
    for start in range(0, len(rows), _BATCH):
        db.session.execute(statement, rows[start : start + _BATCH])


def remove_towns() -> Removed:
    """
    Delete the invented towns and everything in them.

    That includes requests that demo people made there by hand.
    """

    check_place()
    towns = _find_towns()
    ids = [town.id for town in towns.values()]

    if not ids:
        return Removed(0, 0, 0, 0)

    events = db.session.scalar(
        select(func.count(DemandEvent.id)).where(
            DemandEvent.community_id.in_(ids)
        )
    )
    delete_events(DemandEvent.community_id.in_(ids))
    db.session.execute(
        delete(DemandTotal).where(DemandTotal.community_id.in_(ids))
    )
    requests = _delete(
        delete(ConsumerRequest).where(ConsumerRequest.community_id.in_(ids))
    )
    # Locations, offers and hours go with their business.
    businesses = _delete(
        delete(Business).where(Business.community_id.in_(ids))
    )

    for key in TOWNS:
        db.session.execute(
            delete(PersonCode).where(
                PersonCode.code.startswith(f"invented-{key}-")
            )
        )

    db.session.execute(delete(Community).where(Community.id.in_(ids)))
    db.session.commit()

    return Removed(len(ids), businesses, events or 0, requests)


def _delete(statement: Delete) -> int:
    return cast(CursorResult[Any], db.session.execute(statement)).rowcount
