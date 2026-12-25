"""Runs in the web container of crash_offers.py, and prints who takes part.

It adds invented guests, who all asked for the same thing, two offers for
it that are ready to publish, and one person who will be deleted.
"""

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from flask.sessions import SecureCookieSessionInterface
from sqlalchemy import select

from app import create_app
from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.demand.consent import set_consent
from app.demand.events import add_event
from app.demand.models import EventType
from app.extensions import db
from app.models import (
    Business,
    BusinessLocation,
    Community,
    ConsumerRequest,
    User,
)
from app.offers.agreement import set_messages
from app.offers.service import create_offer, take_step
from app.offers.steps import Action
from app.opportunities.finding import list_opportunities


GUESTS = 60
PLACES = 10


def main():
    shop = db.session.scalar(
        select(Business).filter_by(name="Invented Noodle Bar")
    )
    town = db.session.get(Community, shop.community_id)
    opportunity = next(
        item
        for item in list_opportunities(town)
        if item.decision.category == "meals"
    )
    need = opportunity.decision
    wish = {
        "category": need.category,
        "time_window": need.time_window,
        "budget_cents": None,
        "needs": [],
    }
    owner = add_user("crash-owner")
    staff = add_user("crash-staff")
    add_member(shop.id, owner.email, Role.OWNER)
    add_member(shop.id, staff.email, Role.STAFF)
    guests = [add_user(f"crash-guest-{n}") for n in range(GUESTS)]
    long_ago = datetime.now(timezone.utc) - timedelta(hours=1)

    for guest in guests:
        db.session.add(
            ConsumerRequest(
                user_id=guest.id, community_id=town.id, created_at=long_ago,
                **wish,
            )
        )
        db.session.commit()
        set_messages(guest.id, True)

    # Only a real account can be deleted. Nobody can sign in with it here.
    leaving = add_user("crash-leaving", is_synthetic=False)
    events = [uuid4() for _ in range(5)]
    consent = set_consent(leaving.id, True)

    for event_id in events:
        add_event(
            event_id, EventType.NEED_REQUESTED, consent=consent,
            community=town, wish=wish,
        )

    db.session.commit()

    print(
        json.dumps(
            {
                "shop": shop.id,
                "offers": [
                    add_offer(shop, owner, opportunity, n) for n in (1, 2)
                ],
                "places": PLACES,
                "owner": sign_in(owner),
                "staff": sign_in(staff),
                "guests": [sign_in(guest) for guest in guests],
                "leaving": leaving.id,
                "leaving_events": [str(event_id) for event_id in events],
            }
        )
    )


def add_user(name, is_synthetic=True):
    user = User(
        email=f"{name}@demo.invalid", display_name=name,
        is_synthetic=is_synthetic,
    )
    db.session.add(user)
    db.session.commit()

    return user


def add_offer(shop, owner, opportunity, number):
    offer, _ = create_offer(
        shop,
        owner.id,
        opportunity.need_id,
        uuid4(),
        {
            "location_id": db.session.scalar(
                select(BusinessLocation.id).filter_by(business_id=shop.id)
            ),
            "title": f"Invented noodles {number}",
            "details": "Made up for the crash demo.",
            "price_cents": 900,
            "capacity": PLACES,
            "interest_goal": None,
            "runs_days": 14,
        },
    )
    offer = take_step(
        shop, owner.id, offer.id, offer.version, Action.SUBMIT
    )

    return {"id": offer.id, "version": offer.version}


def sign_in(user):
    """The demo lets one address sign in only 10 times a minute."""

    signer = SecureCookieSessionInterface().get_signing_serializer(app)
    value = signer.dumps({"user_id": user.id})

    return f"{app.config['SESSION_COOKIE_NAME']}={value}"


app = create_app()

with app.app_context():
    main()
