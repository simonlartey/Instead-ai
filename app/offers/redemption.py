"""Makes the code for a place, and takes it at the counter once.

The code is in the browser of one person only. Here is just its hash,
made with the secret key and the business. See
docs/adr/0020-redemption.md.
"""

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timezone
from uuid import UUID

from flask import current_app
from sqlalchemy import select

from app.catalog.models import Business
from app.extensions import db
from app.offers.claims import ClaimRefusedError, lock_claim
from app.offers.interest import lock_offer
from app.offers.models import (
    ClaimState,
    LimitedOffer,
    OfferClaim,
    OfferRedemption,
)


# Without letters and digits that look or sound the same.
ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 8


class UnknownCodeError(LookupError):
    """Raised if no place of this business has the code."""


def open_code(
    user_id: int, claim_id: int, now: datetime | None = None
) -> str:
    """
    Return a new code for a place that is held.

    We can't show the old one again, because only its hash is saved. So
    a picture of an old code is worth nothing after a new one is open.
    """

    claim = lock_claim(user_id, claim_id)

    if claim.state_at(now or datetime.now(timezone.utc)) != ClaimState.HELD:
        db.session.rollback()
        raise ClaimRefusedError("You don't have this place any more.")

    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    claim.code_hash = _hash(claim.business_id, code)
    db.session.commit()

    return f"{code[:4]}-{code[4:]}"


def redeem(
    business: Business,
    user_id: int,
    code: str,
    request_id: UUID,
    now: datetime | None = None,
) -> LimitedOffer:
    """
    Use the place of this code. Return what the person gets.

    The same request again gives the same answer. Any other request with
    the same code is refused, also at the same moment.
    """

    code_hash = _hash(business.id, re.sub(r"[\s-]", "", code).upper())
    has_code = (
        OfferClaim.business_id == business.id,
        OfferClaim.code_hash == code_hash,
    )
    offer_id = db.session.scalar(select(OfferClaim.offer_id).where(*has_code))

    if offer_id is None:
        db.session.rollback()
        raise UnknownCodeError

    lock_offer(offer_id)
    now = now or datetime.now(timezone.utc)
    # Read again, because somebody may have used or replaced it.
    claim = db.session.scalar(
        select(OfferClaim)
        .where(*has_code)
        .execution_options(populate_existing=True)
    )

    if claim is None:
        db.session.rollback()
        raise UnknownCodeError

    earlier = db.session.scalar(
        select(OfferRedemption).where(
            OfferRedemption.business_id == business.id,
            OfferRedemption.request_id == request_id,
        )
    )

    if earlier is not None and earlier.claim_id == claim.id:
        return db.session.get_one(LimitedOffer, offer_id)

    _check(claim, user_id, now)

    if earlier is not None:
        db.session.rollback()
        raise ClaimRefusedError(
            "This request was already used for something else."
        )

    claim.state = ClaimState.REDEEMED
    claim.closed_at = now
    db.session.add(
        OfferRedemption(
            claim_id=claim.id,
            business_id=business.id,
            user_id=user_id,
            request_id=request_id,
            redeemed_at=now,
        )
    )
    db.session.commit()

    return db.session.get_one(LimitedOffer, offer_id)


def _check(claim: OfferClaim, user_id: int, now: datetime) -> None:
    """Whoever has the code may know why it does not work."""

    state = claim.state_at(now)
    reasons = {
        ClaimState.REDEEMED: "This code was already used.",
        ClaimState.CANCELLED: "This place was given back.",
        ClaimState.EXPIRED: "The time for this place ran out.",
    }
    reason = reasons.get(state)

    if reason is None and claim.user_id == user_id:
        # They may have started to work here after they claimed it.
        reason = "Somebody else has to take your own code."

    if reason is not None:
        db.session.rollback()
        raise ClaimRefusedError(reason)


def _hash(business_id: int, code: str) -> bytes:
    """
    Without the secret key, a copy of the database gives no codes.

    The business is part of it, so a code of another one is as wrong as
    one that was made up.
    """

    return hmac.digest(
        str(current_app.config["SECRET_KEY"]).encode(),
        f"offer-code:{business_id}:{code}".encode(),
        hashlib.sha256,
    )
