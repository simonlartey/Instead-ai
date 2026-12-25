"""Finds sentences with a similar meaning.

The search is exact: it compares with every sentence of the area. See
docs/adr/0009-sentence-vectors.md for the times.
"""

from typing import NamedTuple
from uuid import UUID

from sqlalchemy import Double, select
from sqlalchemy.orm import aliased

from app.demand.models import DemandEvent
from app.extensions import db
from app.needs.models import NeedVector


class Similar(NamedTuple):
    event_id: UUID
    # 1 for the same meaning. Unrelated sentences are near 0.
    similarity: float


def find_similar(event_id: UUID, limit: int = 10) -> list[Similar]:
    """Return the sentences of the same area that are closest to one."""

    own = aliased(NeedVector)
    own_event = aliased(DemandEvent)
    distance = NeedVector.vector.op("<=>", return_type=Double)(own.vector)

    return [
        Similar(row.event_id, 1 - row.distance)
        for row in db.session.execute(
            select(NeedVector.event_id, distance.label("distance"))
            .join(DemandEvent, DemandEvent.id == NeedVector.event_id)
            # Vectors of two methods can't be compared.
            .join(own, own.method == NeedVector.method)
            .join(own_event, own_event.id == own.event_id)
            .where(
                own.event_id == event_id,
                NeedVector.event_id != event_id,
                DemandEvent.community_id == own_event.community_id,
            )
            .order_by("distance", NeedVector.event_id)
            .limit(limit)
        )
    ]
