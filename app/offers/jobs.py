"""Notes that people should be told something about an offer."""

from app.extensions import db
from app.offers.models import LimitedOffer, MessageJob, MessageKind, OfferState


_KINDS = {
    OfferState.COLLECTING: MessageKind.ASKED,
    OfferState.PUBLISHED: MessageKind.PUBLISHED,
}


def add_job(offer: LimitedOffer, kind: MessageKind) -> None:
    """
    Add it in the transaction that changes the offer.

    So there is a job exactly if the offer changed, and the request does
    not wait until everybody is told.
    """

    db.session.add(MessageJob(offer_id=offer.id, kind=kind))


def add_job_for(offer: LimitedOffer, state: OfferState) -> None:
    if state in _KINDS:
        add_job(offer, _KINDS[state])
