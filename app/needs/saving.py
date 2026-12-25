"""Finds sentences that are not read yet, and saves what was read.

The meaning as a vector is saved too, so that similar sentences can be
found without the model.
"""

from collections.abc import Callable, Collection, Sequence
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.demand.models import NeedPhrase
from app.extensions import db
from app.needs.models import NeedReading, NeedVector
from app.needs.reading import Found, Reading


# Change this whenever the reader can give other answers. Everything is
# then read again.
METHOD = "classifier-1"
# Change this with the file of the model.
VECTOR_METHOD = "all-MiniLM-L6-v2-quint8"

# A higher number is not a price that anyone means.
HIGHEST_PRICE_CENTS = 10_000_000


def find_unread(
    limit: int, skip: Collection[UUID] = ()
) -> Sequence[tuple[UUID, str]]:
    """Return sentences without a reading or vector of today's method."""

    rows = db.session.execute(
        select(NeedPhrase.event_id, NeedPhrase.text)
        .outerjoin(NeedReading, NeedReading.event_id == NeedPhrase.event_id)
        .outerjoin(NeedVector, NeedVector.event_id == NeedPhrase.event_id)
        .where(
            or_(
                NeedReading.method.is_distinct_from(METHOD),
                NeedVector.method.is_distinct_from(VECTOR_METHOD),
            ),
            NeedPhrase.event_id.not_in(skip),
        )
        .order_by(NeedPhrase.event_id)
        .limit(limit)
    )

    return [(row.event_id, row.text) for row in rows]


class ReadSentence(NamedTuple):
    event_id: UUID
    reading: Reading
    vector: list[float]


def save_readings(sentences: Sequence[ReadSentence]) -> None:
    """
    Save the readings and vectors, also over older ones.

    If a sentence was deleted in the meantime, the database refuses all
    of them, and the next round reads those that are left.
    """

    _save(
        NeedReading,
        [_to_row(item.event_id, item.reading) for item in sentences],
        "read_at",
    )
    _save(
        NeedVector,
        [
            {
                "event_id": item.event_id,
                "method": VECTOR_METHOD,
                "vector": item.vector,
            }
            for item in sentences
        ],
        "made_at",
    )
    db.session.commit()


def _save(
    table: type[NeedReading] | type[NeedVector],
    rows: list[dict[str, Any]],
    saved_at: str,
) -> None:
    statement = insert(table).values(rows)
    values = {
        name: statement.excluded[name]
        for name in rows[0]
        if name != "event_id"
    }
    db.session.execute(
        statement.on_conflict_do_update(
            index_elements=[table.event_id],
            set_={**values, saved_at: func.now()},
        )
    )


def read_batch(
    read: Callable[[str], Reading],
    encode: Callable[[str], list[float]],
    limit: int,
    failed: set[UUID],
) -> int:
    """Read and save some sentences, and return how many were found."""

    found = find_unread(limit, failed)
    # Reading takes a while, and needs no open transaction.
    db.session.rollback()
    sentences = []

    for event_id, text in found:
        try:
            sentences.append(
                ReadSentence(event_id, read(text), encode(text))
            )
        except Exception:
            # One strange sentence must not stop the others.
            failed.add(event_id)

    if sentences:
        save_readings(sentences)

    return len(found)


def _to_row(event_id: UUID, reading: Reading) -> dict[str, Any]:
    price = _value(reading.max_price_cents)

    return {
        "event_id": event_id,
        "method": METHOD,
        "asks": reading.asks,
        "category": _value(reading.category),
        "category_sureness": (
            reading.category.sureness if reading.category else None
        ),
        "max_price_cents": (
            price if price and price <= HIGHEST_PRICE_CENTS else None
        ),
        "time_window": _value(reading.time_window),
        "days": _value(reading.days),
        "needs": [found.value for found in reading.needs],
        "excluded": [found.value for found in reading.excluded],
    }


def _value(found: Found | None) -> Any:
    return None if found is None else found.value
