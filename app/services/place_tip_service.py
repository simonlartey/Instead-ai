from flask import current_app
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.place_tip import PlaceTip
from app.models.user import User
from app.schemas.place_tip import PlaceTipSubmission


class DuplicateTipError(ValueError):
    """Raised when someone already has an open tip for a place."""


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
