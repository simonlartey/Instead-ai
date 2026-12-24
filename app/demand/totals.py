"""Totals of different people, always counted again from the events.

Nothing is added to or taken from a number. Whoever changes the events
of a day takes the lock of that day, counts again and commits. The one
that comes last sees every change, so no update is lost, and the order
of events does not matter.

To avoid deadlocks, everyone locks events first and days after that.
"""

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Date,
    DateTime,
    case,
    cast,
    delete,
    func,
    literal,
    or_,
    select,
    union_all,
    update,
)
from sqlalchemy.dialects.postgresql import insert

from app.demand.models import (
    ANY_TIME,
    Community,
    DemandEvent,
    DemandTotal,
    EventType,
    Outcome,
    Signal,
)
from app.extensions import db


# Raise this when the same events would give another number.
FORMULA_VERSION = 1

# Versions of an event that these rules understand.
EVENT_VERSIONS = (1,)

# A day is closed when its first event could be 30 days old.
OPEN_DAYS = 30
TOTAL_DAYS = 180

# Any number that no other code uses for a lock.
_CLEANUP_LOCK = 5_201_301


class Cell(NamedTuple):
    community_id: int
    day: date
    category: str
    time_window: str
    signal: str


# Join events with their community to use these.
_DAY = cast(func.timezone(Community.time_zone, DemandEvent.occurred_at), Date)
_TIME_WINDOW = func.coalesce(DemandEvent.time_window, ANY_TIME)
# Empty for the answer "found", which is not a sign of demand.
_SIGNAL = case(
    (DemandEvent.event_type == EventType.NEED_REQUESTED, Signal.REQUESTED),
    (DemandEvent.event_type == EventType.SEARCH_COMPLETED, Signal.SEARCHED),
    (DemandEvent.outcome == Outcome.NOT_FOUND, Signal.NOT_FOUND),
)
_CELL = (
    DemandEvent.community_id,
    _DAY.label("day"),
    DemandEvent.category,
    _TIME_WINDOW.label("time_window"),
    _SIGNAL.label("signal"),
)
_TOTAL_CELL = (
    DemandTotal.community_id,
    DemandTotal.day,
    DemandTotal.category,
    DemandTotal.time_window,
    DemandTotal.signal,
)
_PEOPLE = func.count(DemandEvent.person_code.distinct())
_COUNTS = DemandEvent.schema_version.in_(EVENT_VERSIONS)


def cell_of(event_id: UUID) -> tuple[int, Cell] | None:
    """Return an event's version and cell, or None if it is gone."""

    row = db.session.execute(
        select(DemandEvent.schema_version, *_CELL)
        .join(Community, Community.id == DemandEvent.community_id)
        .where(DemandEvent.id == event_id)
    ).one_or_none()

    return None if row is None else (row[0], Cell(*row[1:]))


def recount(cells: Iterable[Cell]) -> None:
    """Count these cells again. The caller commits."""

    cells = sorted(cell for cell in set(cells) if cell.signal is not None)

    if not cells:
        return

    _lock_days((cell.community_id, cell.day) for cell in cells)

    # Read after the locks, because a day can close while we wait.
    counted_from = _read_counted_from()

    for cell in cells:
        first = counted_from[cell.community_id]

        if first is None or cell.day >= first:
            _recount_cell(cell)


def _lock_days(days: Iterable[tuple[int, date]]) -> None:
    for community_id, day in sorted(set(days)):
        db.session.execute(
            select(func.pg_advisory_xact_lock(community_id, day.toordinal()))
        )


def _read_counted_from() -> dict[int, date | None]:
    return dict(
        db.session.execute(
            select(Community.id, Community.counted_from)
        ).tuples().all()
    )


def _start_of(day: date | ColumnElement[date]) -> ColumnElement[datetime]:
    """Return the moment when a day starts in the area."""

    return func.timezone(Community.time_zone, cast(day, DateTime))


def _recount_cell(cell: Cell) -> None:
    people = db.session.scalar(
        select(_PEOPLE)
        .join(Community, Community.id == DemandEvent.community_id)
        .where(
            _COUNTS,
            DemandEvent.community_id == cell.community_id,
            DemandEvent.occurred_at >= _start_of(cell.day),
            DemandEvent.occurred_at
            < _start_of(cell.day + timedelta(days=1)),
            DemandEvent.category == cell.category,
            _TIME_WINDOW == cell.time_window,
            _SIGNAL == cell.signal,
        )
    )

    if not people:
        db.session.execute(
            delete(DemandTotal).where(
                *(
                    column == value
                    for column, value in zip(_TOTAL_CELL, cell, strict=True)
                )
            )
        )
        return

    values = {
        "people": people,
        "formula_version": FORMULA_VERSION,
        "updated_at": func.now(),
    }
    db.session.execute(
        insert(DemandTotal)
        .values(**cell._asdict(), **values)
        .on_conflict_do_update(index_elements=_TOTAL_CELL, set_=values)
    )


def delete_events(*conditions: ColumnElement[bool]) -> None:
    """Delete events and count their totals again. The caller commits."""

    # Many can delete at once, but not while old days are closed.
    db.session.execute(
        select(func.pg_advisory_xact_lock_shared(_CLEANUP_LOCK))
    )
    rows = db.session.execute(
        delete(DemandEvent)
        .where(Community.id == DemandEvent.community_id, *conditions)
        .returning(*_CELL),
        execution_options={"synchronize_session": False},
    ).all()
    recount(Cell(*row) for row in rows)


def close_old_days() -> None:
    """
    Delete events before they are 30 days old, a whole day at a time.

    The totals of a closed day stay as they are. Those about too few
    people are deleted, and the rest are deleted after 180 days.
    """

    for community_id in db.session.scalars(select(Community.id)).all():
        db.session.execute(
            select(func.pg_advisory_xact_lock(_CLEANUP_LOCK))
        )
        today, minimum = db.session.execute(
            select(
                cast(func.timezone(Community.time_zone, func.now()), Date),
                Community.minimum_group_size,
            ).where(Community.id == community_id)
        ).one()
        first_open = today - timedelta(days=OPEN_DAYS - 1)

        # This waits for workers that are counting one of these events.
        db.session.execute(
            delete(DemandEvent).where(
                Community.id == DemandEvent.community_id,
                Community.id == community_id,
                DemandEvent.occurred_at < _start_of(first_open),
            ),
            execution_options={"synchronize_session": False},
        )
        closed = (
            DemandTotal.community_id == community_id,
            DemandTotal.day < first_open,
        )
        _lock_days(
            (community_id, day)
            for day in db.session.scalars(
                select(DemandTotal.day).where(*closed).distinct()
            )
        )
        db.session.execute(
            update(Community)
            .where(Community.id == community_id)
            .values(
                counted_from=func.greatest(
                    Community.counted_from, first_open
                )
            )
        )
        db.session.execute(
            delete(DemandTotal).where(
                *closed,
                or_(
                    DemandTotal.people < minimum,
                    DemandTotal.day < today - timedelta(days=TOTAL_DAYS),
                ),
            )
        )
        db.session.commit()


def find_wrong_totals() -> tuple[int, set[Cell]]:
    """
    Compare the totals of open days with a direct count of the events.

    Return how many totals there should be, and the cells that differ.
    """

    is_open = or_(
        Community.counted_from.is_(None), _DAY >= Community.counted_from
    )
    total_is_open = or_(
        Community.counted_from.is_(None),
        DemandTotal.day >= Community.counted_from,
    )
    # One statement, so that both sides see the same moment.
    rows = db.session.execute(
        union_all(
            select(literal("event").label("origin"), *_CELL, _PEOPLE)
            .join(Community, Community.id == DemandEvent.community_id)
            .where(_COUNTS, _SIGNAL.is_not(None), is_open)
            .group_by(*_CELL),
            select(literal("total"), *_TOTAL_CELL, DemandTotal.people)
            .join(Community, Community.id == DemandTotal.community_id)
            .where(total_is_open),
        )
    ).all()
    counted = {Cell(*row[1:-1]): row[-1] for row in rows if row[0] == "event"}
    saved = {Cell(*row[1:-1]): row[-1] for row in rows if row[0] == "total"}

    return len(counted), {
        cell
        for cell in counted.keys() | saved.keys()
        if counted.get(cell) != saved.get(cell)
    }
