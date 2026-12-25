"""The steps of an offer. What is not listed here is refused.

    draft -> in_review -> collecting -> ready -> published -> ended

An invented offer skips the review. One without a goal skips asking
people. Each state before "published" can also be cancelled.
"""

from enum import StrEnum

from app.offers.models import LimitedOffer, OfferState


class Action(StrEnum):
    SUBMIT = "submit"
    TAKE_BACK = "take_back"
    PUBLISH = "publish"
    END = "end"
    CANCEL = "cancel"
    # Only for an admin.
    APPROVE = "approve"
    SEND_BACK = "send_back"


REVIEW = frozenset({Action.APPROVE, Action.SEND_BACK})

_FROM = {
    Action.SUBMIT: {OfferState.DRAFT},
    Action.TAKE_BACK: {OfferState.IN_REVIEW},
    Action.APPROVE: {OfferState.IN_REVIEW},
    Action.SEND_BACK: {OfferState.IN_REVIEW},
    Action.PUBLISH: {OfferState.READY},
    Action.END: {OfferState.PUBLISHED},
    Action.CANCEL: {
        OfferState.DRAFT,
        OfferState.IN_REVIEW,
        OfferState.COLLECTING,
        OfferState.READY,
    },
}
_TO = {
    Action.TAKE_BACK: OfferState.DRAFT,
    Action.SEND_BACK: OfferState.DRAFT,
    Action.PUBLISH: OfferState.PUBLISHED,
    Action.END: OfferState.ENDED,
    Action.CANCEL: OfferState.CANCELLED,
}


def find_target(offer: LimitedOffer, action: Action) -> OfferState:
    """Return the state that this action leads to."""

    if action == Action.SUBMIT and not offer.is_synthetic:
        return OfferState.IN_REVIEW

    if action in (Action.SUBMIT, Action.APPROVE):
        return (
            OfferState.READY
            if offer.interest_goal is None
            else OfferState.COLLECTING
        )

    return _TO[action]


def list_actions(state: OfferState) -> list[Action]:
    """Return what the business may do now."""

    return [
        action
        for action in Action
        if action not in REVIEW and state in _FROM[action]
    ]


def is_allowed(state: OfferState, action: Action) -> bool:
    return state in _FROM[action]
