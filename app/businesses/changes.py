"""What each change to a business does: wait its turn, and leave a record."""

from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.businesses.members import BusinessNotFoundError
from app.businesses.models import BusinessChange, ChangeAction
from app.catalog.models import Business, BusinessStatus
from app.extensions import db


def lock_business(business: Business) -> None:
    """Wait for other changes to this business. It must still be open."""

    if (
        db.session.scalar(
            select(Business.id)
            .where(
                Business.id == business.id,
                Business.status == BusinessStatus.ACTIVE,
            )
            # Others may still add rows that only point at it.
            .with_for_update(key_share=True)
        )
        is None
    ):
        raise BusinessNotFoundError


def record_change(
    business: Business,
    user_id: int | None,
    action: ChangeAction,
    subject_id: int,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    request_id: UUID | None = None,
) -> None:
    """Write down who changed what, in the same transaction."""

    db.session.add(
        BusinessChange(
            business_id=business.id,
            user_id=user_id,
            action=action,
            subject_id=subject_id,
            request_id=request_id,
            before=before,
            after=after,
        )
    )
