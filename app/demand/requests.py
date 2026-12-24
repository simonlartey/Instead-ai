from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import delete, func, select, update

from app.demand.consent import find_consent, lock_user
from app.demand.events import (
    add_event,
    delete_event,
    feedback_event_id,
    request_event_id,
)
from app.demand.models import (
    Community,
    ConsumerRequest,
    DemandEvent,
    EventType,
    Outcome,
    RequestStatus,
)
from app.extensions import db
from app.models.user import User


MAX_OPEN_REQUESTS = 20

# A request ends when its event is deleted, so both say the same.
EVENT_RETENTION = timedelta(days=30)
REQUEST_RETENTION = timedelta(days=180)


class CommunityNotFoundError(LookupError):
    """Raised when a person can't ask in this community."""


class RequestNotFoundError(LookupError):
    """Raised when a person has no such request."""


class TooManyRequestsError(ValueError):
    """Raised when a person has too many open requests."""


def list_communities(user: User) -> list[Community]:
    """Invented people see invented communities, and nobody else does."""

    return list(
        db.session.scalars(
            select(Community)
            .where(Community.is_synthetic == user.is_synthetic)
            .order_by(Community.name)
        )
    )


def _get_community(user: User, community_id: int) -> Community:
    community = db.session.scalar(
        select(Community).where(
            Community.id == community_id,
            Community.is_synthetic == user.is_synthetic,
        )
    )

    if community is None:
        raise CommunityNotFoundError("This area is not available.")

    return community


def list_requests(user_id: int) -> list[ConsumerRequest]:
    """Return a person's requests, newest first."""

    _end_old_requests(user_id)
    db.session.commit()

    return list(
        db.session.scalars(
            select(ConsumerRequest)
            .where(ConsumerRequest.user_id == user_id)
            .order_by(ConsumerRequest.created_at.desc(), ConsumerRequest.id)
            .limit(100)
        )
    )


def save_request(
    user: User,
    community_id: int,
    wish: dict,
) -> tuple[ConsumerRequest, bool]:
    """
    Save a request, with an event if the person agreed to share.

    Return the request, and whether it is new.
    """

    community = _get_community(user, community_id)
    lock_user(user.id)
    _end_old_requests(user.id)

    open_requests = select(ConsumerRequest).where(
        ConsumerRequest.user_id == user.id,
        ConsumerRequest.status == RequestStatus.OPEN,
    )
    same = db.session.scalar(
        open_requests.where(
            ConsumerRequest.community_id == community_id,
            *(
                getattr(ConsumerRequest, name).is_not_distinct_from(value)
                for name, value in wish.items()
            ),
        )
    )

    if same is not None:
        db.session.commit()

        return same, False

    count = db.session.scalar(
        select(func.count()).select_from(open_requests.subquery())
    )

    if count >= MAX_OPEN_REQUESTS:
        db.session.rollback()
        raise TooManyRequestsError(
            f"You can have up to {MAX_OPEN_REQUESTS} open requests. "
            "Cancel one to add another."
        )

    consent = find_consent(user.id)
    request = ConsumerRequest(
        user_id=user.id,
        community_id=community_id,
        is_shared=consent is not None,
        created_at=datetime.now(timezone.utc),
        **wish,
    )
    db.session.add(request)
    db.session.flush()

    if consent is not None:
        add_event(
            request_event_id(request.id),
            EventType.NEED_REQUESTED,
            consent=consent,
            community=community,
            wish=wish,
        )

    db.session.commit()

    return request, True


def cancel_request(user_id: int, request_id: UUID) -> ConsumerRequest:
    """Cancel a request and delete its event. Safe to repeat."""

    lock_user(user_id)
    request = db.session.scalar(
        select(ConsumerRequest).where(
            ConsumerRequest.id == request_id,
            ConsumerRequest.user_id == user_id,
        )
    )

    if request is None:
        db.session.rollback()
        raise RequestNotFoundError("The request does not exist.")

    if request.status == RequestStatus.OPEN:
        request.status = RequestStatus.CANCELLED
        request.is_shared = False
        delete_event(request_event_id(request_id))

    db.session.commit()

    return request


def save_feedback(
    user: User,
    community_id: int,
    session_id: str,
    *,
    was_found: bool,
    wish: dict,
) -> bool:
    """
    Count whether a search helped. Return whether it was saved.

    Without consent nothing is saved. Only the first answer about a
    search counts.
    """

    community = _get_community(user, community_id)
    lock_user(user.id)
    consent = find_consent(user.id)

    if consent is not None:
        add_event(
            feedback_event_id(user.id, session_id),
            EventType.RESULT_FEEDBACK,
            consent=consent,
            community=community,
            wish=wish,
            outcome=Outcome.FOUND if was_found else Outcome.NOT_FOUND,
        )

    db.session.commit()

    return consent is not None


def delete_expired_demand() -> None:
    """Delete old events and requests."""

    now = datetime.now(timezone.utc)
    _end_old_requests()
    db.session.execute(
        delete(DemandEvent).where(
            DemandEvent.occurred_at <= now - EVENT_RETENTION
        )
    )
    db.session.execute(
        delete(ConsumerRequest).where(
            ConsumerRequest.created_at <= now - REQUEST_RETENTION
        )
    )
    db.session.commit()


def _end_old_requests(user_id: int | None = None) -> None:
    ended = update(ConsumerRequest).where(
        ConsumerRequest.status == RequestStatus.OPEN,
        ConsumerRequest.created_at
        <= datetime.now(timezone.utc) - EVENT_RETENTION,
    )

    if user_id is not None:
        ended = ended.where(ConsumerRequest.user_id == user_id)

    db.session.execute(
        ended.values(status=RequestStatus.ENDED, is_shared=False)
    )
