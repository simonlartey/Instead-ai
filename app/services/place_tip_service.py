from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.place_tip import PlaceTip, TipStatus
from app.models.user import User
from app.schemas.place_tip import PlaceTipSubmission


class DuplicateTipError(ValueError):
    """Raised when someone already has an open tip for a place."""


class TipNotFoundError(LookupError):
    """Raised when a tip cannot be found."""


class InvalidTipStatusTransitionError(ValueError):
    """Raised when a tip cannot move to the requested status."""


def can_submit_tips(user: User | None) -> bool:
    """
    Return whether this user may write tips.

    Only Google sign-in proves that the email address is real, so an
    account that has never used it cannot write tips.
    """

    domain = current_app.config.get("TIP_EMAIL_DOMAIN", "colby.edu")

    return bool(
        user is not None
        and user.google_sub
        and domain
        and user.email.lower().endswith(f"@{domain}")
    )


class PlaceTipService:
    """Manage student tips about places."""

    def submit_tip(
        self,
        submission: PlaceTipSubmission,
        *,
        author: User,
    ) -> PlaceTip:
        """Save a new tip for moderation."""

        tip = PlaceTip(
            place_id=submission.place_id,
            place_name=submission.place_name,
            text=submission.text,
            author_id=author.id,
        )

        db.session.add(tip)

        # The database allows one open tip per person per place.
        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            raise DuplicateTipError(
                "You already have a tip for this place."
            ) from error

        return tip

    def list_approved_tips(
        self,
        place_ids: list[str],
    ) -> dict[str, list[PlaceTip]]:
        """Return approved tips for each place, newest first."""

        tips_by_place: dict[str, list[PlaceTip]] = {
            place_id: [] for place_id in place_ids
        }

        statement = (
            select(PlaceTip)
            .where(
                PlaceTip.place_id.in_(tips_by_place),
                PlaceTip.status == TipStatus.APPROVED,
            )
            .order_by(
                PlaceTip.created_at.desc(),
                PlaceTip.id.desc(),
            )
        )

        for tip in db.session.scalars(statement):
            tips_by_place[tip.place_id].append(tip)

        return tips_by_place

    def list_pending_tips(self) -> list[PlaceTip]:
        """Return pending tips in review order."""

        statement = (
            select(PlaceTip)
            .where(PlaceTip.status == TipStatus.PENDING)
            .order_by(
                PlaceTip.created_at.asc(),
                PlaceTip.id.asc(),
            )
        )

        return list(db.session.scalars(statement).all())

    def approve_tip(self, tip_id: int) -> PlaceTip:
        """Approve a pending tip."""

        return self._change_status(
            tip_id,
            current=TipStatus.PENDING,
            new=TipStatus.APPROVED,
        )

    def reject_tip(self, tip_id: int) -> PlaceTip:
        """Reject a pending tip."""

        return self._change_status(
            tip_id,
            current=TipStatus.PENDING,
            new=TipStatus.REJECTED,
        )

    def remove_tip(self, tip_id: int) -> PlaceTip:
        """Stop showing an approved tip."""

        return self._change_status(
            tip_id,
            current=TipStatus.APPROVED,
            new=TipStatus.REMOVED,
        )

    @staticmethod
    def _change_status(
        tip_id: int,
        *,
        current: TipStatus,
        new: TipStatus,
    ) -> PlaceTip:
        tip = db.session.get(PlaceTip, tip_id)

        if tip is None:
            raise TipNotFoundError(f"Tip {tip_id} was not found.")

        if tip.status is not current:
            raise InvalidTipStatusTransitionError(
                f"Only {current.value} tips can be {new.value}."
            )

        tip.status = new
        tip.reviewed_at = datetime.now(timezone.utc)

        db.session.commit()

        return tip
