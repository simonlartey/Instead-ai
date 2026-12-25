"""Fills an empty demo with towns, and prints who takes part.

    python -m loadtest.prepare

It runs in the container of the load test and only on a database that is
marked as a demo. Each person gets a signed session, because the demo
lets one address sign in only 10 times a minute.
"""

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from flask import current_app
from flask.sessions import SecureCookieSessionInterface
from sqlalchemy import select, text

from app import create_app
from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.demand.totals import find_wrong_totals, recount
from app.demand.models import RequestStatus
from app.extensions import db
from app.models import (
    Business,
    BusinessLocation,
    Community,
    ConsumerRequest,
    LimitedOffer,
    User,
)
from app.offers.agreement import set_messages
from app.offers.messages import deliver_next
from app.offers.service import create_offer, take_step
from app.offers.steps import Action
from app.opportunities.daily import run_daily_steps
from app.opportunities.finding import list_opportunities
from simulation.files import make_files, read_world
from simulation.generate import World
from simulation.load import load_towns


PEOPLE = 100
OFFERS_OF_A_TOWN = 5


def main(profile: str = "bench") -> None:
    if current_app.config["ENVIRONMENT"] != "demo":
        raise SystemExit("This is only for the database of a demo.")

    _say(f"Making the towns of the profile {profile}.")
    result = load_towns(_make_world(profile))

    if result is None:
        raise SystemExit("The towns are there already. Start from nothing.")

    _count_events()
    run_daily_steps()
    towns = [
        town
        for town in db.session.scalars(
            select(Community).order_by(Community.id)
        )
        if list_opportunities(town)
    ]
    _say(f"{result.events:,} events in {result.towns} towns.")
    owners = [_add_owner(towns[n % len(towns)], n) for n in range(PEOPLE)]

    for town in towns:
        _add_offers(town)

    guests = [_add_guest(towns[n % len(towns)], n) for n in range(PEOPLE)]

    while deliver_next() is not None:
        pass

    # So that the first requests don't meet old numbers.
    with db.engine.connect().execution_options(
        isolation_level="AUTOCOMMIT"
    ) as connection:
        connection.execute(text("ANALYZE"))

    json.dump({"owners": owners, "guests": guests}, sys.stdout)


def _make_world(profile: str) -> World:
    with tempfile.TemporaryDirectory() as folder:
        make_files(profile, 1, Path(folder, "towns"))

        return read_world(Path(folder, "towns", "world"))[0]


def _count_events() -> None:
    """Do at once what the relay and the worker would do."""

    db.session.execute(text("UPDATE event_outbox SET sent_at = now()"))
    db.session.execute(
        text(
            "INSERT INTO processing_receipts (event_id, worker) "
            "SELECT event_id, 'load test' FROM event_outbox "
            "ON CONFLICT DO NOTHING"
        )
    )
    recount(find_wrong_totals()[1])
    db.session.commit()


def _add_owner(town: Community, number: int) -> dict:
    """An owner looks at one of the shops, and has it for themselves."""

    shops = db.session.scalars(
        select(Business.id)
        .where(Business.community_id == town.id)
        .order_by(Business.id)
    ).all()
    shop = shops[(number // 10) % len(shops)]
    user = _add_user(f"owner-{number}")
    add_member(shop, user.email, Role.OWNER)
    need = list_opportunities(town)[number % len(list_opportunities(town))]

    return {
        "cookie": _sign_in(user),
        "business": shop,
        "need": str(need.need_id),
    }


def _add_offers(town: Community) -> None:
    """Publish offers of the shops that have an owner."""

    shops = db.session.scalars(
        select(Business)
        .where(Business.community_id == town.id)
        .order_by(Business.id)
        .limit(OFFERS_OF_A_TOWN)
    ).all()
    needs = list_opportunities(town)
    owner = db.session.scalars(select(User.id).order_by(User.id)).first()
    assert owner is not None

    for number, shop in enumerate(shops):
        location = db.session.scalar(
            select(BusinessLocation.id).where(
                BusinessLocation.business_id == shop.id
            )
        )
        offer, _ = create_offer(
            shop,
            owner,
            needs[number % len(needs)].need_id,
            uuid4(),
            {
                "location_id": location,
                "title": f"Invented offer {number + 1}",
                "details": "Made up for the load test.",
                "price_cents": 900,
                "capacity": 500,
                "interest_goal": None,
                "runs_days": 14,
            },
        )

        for action in (Action.SUBMIT, Action.PUBLISH):
            offer = take_step(shop, owner, offer.id, offer.version, action)


def _add_guest(town: Community, number: int) -> dict:
    """A guest asked for what the offers of their town are for."""

    user = _add_user(f"guest-{number}")
    offers = db.session.scalars(
        select(LimitedOffer)
        .join(Business, Business.id == LimitedOffer.business_id)
        .where(Business.community_id == town.id)
        .order_by(LimitedOffer.id)
    ).all()
    wishes = {(offer.category, offer.time_window) for offer in offers}
    db.session.add_all(
        ConsumerRequest(
            user_id=user.id,
            community_id=town.id,
            category=category,
            time_window=window,
            budget_cents=None,
            needs=[],
            status=RequestStatus.OPEN,
            created_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
        for category, window in wishes
    )
    db.session.commit()
    set_messages(user.id, True)

    return {
        "cookie": _sign_in(user),
        "offer": offers[number % len(offers)].id,
    }


def _add_user(name: str) -> User:
    user = User(
        email=f"{name}@demo.invalid",
        display_name=name,
        is_synthetic=True,
    )
    db.session.add(user)
    db.session.commit()

    return user


def _sign_in(user: User) -> str:
    app = current_app
    signer = SecureCookieSessionInterface().get_signing_serializer(app)
    assert signer is not None
    value = signer.dumps({"user_id": user.id})

    return f"{app.config['SESSION_COOKIE_NAME']}={value}"


def _say(line: str) -> None:
    # The other output is only for the machine.
    print(line, file=sys.stderr, flush=True)


if __name__ == "__main__":
    with create_app().app_context():
        main(*sys.argv[1:])
