"""Deleting an account: nothing is left, and nothing comes back."""

import os
import threading
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import redis
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.demand.consent import find_consent, set_consent
from app.demand.events import add_event, person_code
from app.demand.handling import handle_event
from app.demand.models import EventType, Outcome
from app.extensions import db
from app.models import (
    AccountDeletion,
    BusinessChange,
    BusinessRequest,
    WorkspaceChoice,
    Community,
    ConsentRecord,
    ConsumerRequest,
    DailyUsage,
    DemandEvent,
    DemandTotal,
    LimitedOffer,
    MessageAgreement,
    OfferClaim,
    OfferInterest,
    OfferMessage,
    OfferRedemption,
    OutboxEntry,
    PersonCode,
    PlaceTip,
    SavedList,
    SavedListPlace,
    SavedPlace,
    User,
)
from app.offers import messages
from app.offers.claims import count_taken
from app.offers.results import count_claims
from app.services import account_service
from app.services.account_service import (
    DELETIONS,
    AccountDeletionError,
    delete_account,
    repeat_deletions,
)
from tests.conftest import TestConfig
from tests.test_business_access import sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_user
from tests.test_demand_api import add_search
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import owner, path, real  # noqa: F401
from tests.test_opportunity_api import load, shop  # noqa: F401


ACCOUNT = "/api/v1/account"
REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:56379/1")
WISH = {
    "category": "meals",
    "budget_cents": 2000,
    "time_window": "evening",
    "needs": [],
}


@pytest.fixture()
def person(real):  # noqa: F811
    """A real person with a row in each table that is about people."""

    offer = db.session.get(LimitedOffer, real[1]["id"])
    now = datetime.now(timezone.utc)
    offer.state = "published"
    offer.capacity = 2
    offer.published_at = offer.reviewed_at = now
    offer.ends_at = now + timedelta(days=5)
    db.session.commit()

    for name in ("leaving", "staying"):
        add_user(name, is_synthetic=False)
        add_member(offer.business_id, f"{name}@demo.invalid", Role.STAFF)
        add_rows(find(name), offer, now)

    return find("leaving").id


def find(name):
    return db.session.scalar(
        select(User).filter_by(email=f"{name}@demo.invalid")
    )


def add_rows(user, offer, now):
    town = db.session.scalar(
        select(Community).where(~Community.is_synthetic)
    )
    host = find("host")
    consent = set_consent(user.id, True)
    add_event(
        uuid4(),
        EventType.RESULT_FEEDBACK,
        consent=consent,
        community=town,
        wish=WISH,
        outcome=Outcome.NOT_FOUND,
    )
    saved_list = SavedList(user_id=user.id, name="Date night")
    claim, used = (
        OfferClaim(
            offer_id=offer.id,
            business_id=offer.business_id,
            user_id=user.id,
            is_synthetic=False,
            request_id=uuid4(),
            code_hash=os.urandom(32),
            state=state,
            created_at=now,
            expires_at=now + timedelta(days=1),
            closed_at=now,
        )
        for state in ("cancelled", "redeemed")
    )
    # One that this person sent, and one that they looked at as an admin.
    asked, checked = (
        BusinessRequest(
            user_id=user_id,
            reviewer_id=reviewer_id,
            is_synthetic=False,
            community_id=town.id,
            is_new=True,
            name="New Diner",
            address="1 Main Street",
            request_id=uuid4(),
        )
        for user_id, reviewer_id in ((user.id, None), (host.id, user.id))
    )
    db.session.add_all(
        [
            asked,
            checked,
            WorkspaceChoice(
                user_id=user.id,
                is_personal=False,
                business_id=offer.business_id,
            ),
            ConsumerRequest(
                user_id=user.id, community_id=town.id, created_at=now, **WISH
            ),
            DailyUsage(
                user_id=user.id, day=now.date(), action="search", count=1
            ),
            PlaceTip(author_id=user.id, place_id="a", text="Quiet upstairs"),
            SavedPlace(user_id=user.id, place_id="a"),
            saved_list,
            claim,
            used,
            OfferInterest(
                offer_id=offer.id, user_id=user.id, is_synthetic=False
            ),
            MessageAgreement(user_id=user.id, version=1),
            BusinessChange(
                business_id=offer.business_id,
                user_id=host.id,
                action="member_added",
                subject_id=user.id,
                after={"role": "staff"},
            ),
            BusinessChange(
                business_id=offer.business_id,
                user_id=user.id,
                action="offer_added",
                subject_id=user.id,
            ),
        ]
    )
    db.session.flush()
    db.session.add_all(
        [
            SavedListPlace(
                list_id=saved_list.id, user_id=user.id, place_id="a"
            ),
            OfferRedemption(
                claim_id=used.id,
                business_id=offer.business_id,
                user_id=user.id,
                request_id=uuid4(),
                redeemed_at=now,
            ),
            OfferMessage(
                user_id=user.id,
                agreement_id=user.id,
                offer_id=offer.id,
                is_synthetic=False,
                kind="published",
            ),
        ]
    )
    db.session.commit()


def columns_about_people():
    """Every column in the database that says who somebody is."""

    return [
        column
        for table in db.metadata.sorted_tables
        for column in table.columns
        if table.name not in ("users", "account_deletions")
        and (
            column.name in ("user_id", "author_id", "agreement_id")
            or any(
                key.column.table.name == "users" and key.column.name == "id"
                for key in column.foreign_keys
            )
        )
    ]


def count_rows(user_id):
    return {
        str(column): db.session.scalar(
            select(func.count())
            .select_from(column.table)
            .where(column == user_id)
        )
        for column in columns_about_people()
    }


def read_everything():
    """All values of all tables, as one text."""

    return "\n".join(
        f"{table.name} {tuple(row)}"
        for table in db.metadata.sorted_tables
        for row in db.session.execute(select(table))
    )


def test_nothing_is_left(app, person):
    other = find("staying").id
    code = person_code(find_consent(person).id)
    before = count_rows(person)
    others = count_rows(other)
    secrets = [
        "leaving",
        code,
        *map(
            repr,
            db.session.scalars(
                select(OfferClaim.code_hash).where(
                    OfferClaim.user_id == person
                )
            ),
        ),
    ]
    text = read_everything()
    # A new table about people fails here, until it is in add_rows too.
    assert all(before.values()), before
    assert all(secret in text for secret in secrets)
    db.session.rollback()

    client = sign_in(app, "leaving")
    assert client.delete(ACCOUNT).status_code == 204
    # Signed out, and another try changes nothing.
    assert client.get("/dashboard").status_code == 302
    assert client.delete(ACCOUNT).status_code == 401

    db.session.expire_all()
    text = read_everything()
    assert not any(count_rows(person).values())
    assert not any(secret in text for secret in secrets)
    assert count_rows(other) == others

    # Only the number and two times.
    [deletion] = db.session.scalars(select(AccountDeletion))
    assert deletion.user_id == person
    assert set(db.metadata.tables["account_deletions"].columns.keys()) == {
        "user_id", "account_created_at", "deleted_at",
    }


def test_totals_are_counted_again(person):
    people = select(DemandTotal.people)

    for event_id in db.session.scalars(select(DemandEvent.id)).all():
        handle_event(event_id, "test")

    assert db.session.scalars(people).all() == [2]

    delete_account(person)
    assert db.session.scalars(people).all() == [1]
    assert db.session.scalar(select(func.count(DemandEvent.id))) == 1
    assert db.session.scalar(select(func.count(OutboxEntry.event_id))) == 1


def test_a_used_place_stays_used(person):
    offer = db.session.scalar(select(LimitedOffer))
    assert count_taken([offer.id]) == {offer.id: 2}
    assert count_claims([offer.id]) == {offer.id: (2, 2)}

    delete_account(person)
    assert count_taken([offer.id]) == {offer.id: 2}
    assert count_claims([offer.id]) == {offer.id: (2, 2)}


def test_a_place_that_was_only_kept_is_free_again(person):
    db.session.execute(
        update(OfferClaim)
        .where(OfferClaim.user_id == person, OfferClaim.state == "cancelled")
        .values(user_id=find("host").id, state="held", closed_at=None)
    )
    db.session.commit()
    offer_id = db.session.scalar(select(LimitedOffer.id))
    assert count_taken([offer_id]) == {offer_id: 3}

    business = db.session.scalar(select(LimitedOffer.business_id))
    add_member(business, "staying@demo.invalid", Role.OWNER)
    delete_account(find("host").id)
    assert count_taken([offer_id]) == {offer_id: 2}


def test_history_says_no_longer_who(person):
    delete_account(person)
    changes = {
        (change.action, change.user_id is None, change.subject_id == 0)
        for change in db.session.scalars(
            select(BusinessChange).order_by(BusinessChange.id)
        )
    }

    assert ("member_added", False, True) in changes
    # A number of something else stays, also if it is the same.
    assert ("offer_added", True, False) in changes


# Who may not


def test_the_only_owner_stays(app, person):
    client = sign_in(app, "host")
    answer = client.delete(ACCOUNT)

    assert answer.status_code == 409
    assert "only owner of Real Diner" in answer.json["error"]["message"]
    assert find("host") is not None
    # Still signed in.
    assert client.get("/dashboard").status_code == 200


def test_two_owners_can_not_both_leave(app, person):
    business = db.session.scalar(select(LimitedOffer.business_id))
    add_member(business, "leaving@demo.invalid", Role.OWNER)
    answers = at_once(
        app, 2, lambda client, _: client.delete(ACCOUNT), ["host", "leaving"]
    )

    assert sorted(answer.status_code for answer in answers) == [204, 409]


def test_invented_people_stay(app, area):  # noqa: F811
    add_user("invented")
    client = sign_in(app, "invented")

    assert client.delete(ACCOUNT).status_code == 409
    assert "data-delete-account" not in client.get("/dashboard").text


def test_sign_in_is_needed(client):
    assert client.delete(ACCOUNT).status_code == 401


def test_the_menu_asks_again(signed_in_client):
    page = signed_in_client.get("/dashboard").text

    assert page.count("Delete my account") == 1
    assert "It can’t be undone." in page
    assert "Deleting your account" in signed_in_client.get("/privacy").text


# Nothing comes back


def test_late_work_is_refused(app, person):
    """What was on its way when the account was deleted."""

    consent = db.session.scalar(
        select(ConsentRecord).where(ConsentRecord.user_id == person)
    )
    offer = db.session.scalar(select(LimitedOffer))
    event = db.session.scalar(
        select(DemandEvent).where(
            DemandEvent.person_code == person_code(consent.id)
        )
    )
    late_event = {
        column.name: getattr(event, column.name)
        for column in DemandEvent.__table__.columns
    } | {"id": uuid4()}
    offer_id = offer.id
    db.session.expunge_all()
    delete_account(person)

    for row in (
        DemandEvent(**late_event),
        SavedPlace(user_id=person, place_id="b"),
        OfferMessage(
            user_id=person, agreement_id=person, offer_id=offer_id,
            is_synthetic=False, kind="published",
        ),
    ):
        db.session.add(row)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

    # A worker that delivers again finds nobody to tell.
    messages.deliver_next()
    assert not any(count_rows(person).values())


def test_all_or_nothing(person, monkeypatch):
    before = count_rows(person)
    monkeypatch.setattr(
        account_service, "delete", lambda _: (_ for _ in ()).throw(OSError)
    )

    with pytest.raises(OSError):
        delete_account(person)

    db.session.rollback()
    assert count_rows(person) == before


def test_saving_while_it_is_deleted(app, person):
    """Either the account is gone first, or the row goes with it."""

    errors = []
    start = threading.Barrier(2)

    def run(work):
        with app.app_context():
            start.wait()
            try:
                work()
            except IntegrityError:
                db.session.rollback()
            except Exception as error:  # noqa: BLE001
                errors.append(error)
            db.session.remove()

    def save():
        for number in range(20):
            db.session.add(SavedPlace(user_id=person, place_id=str(number)))
            db.session.commit()

    db.session.rollback()
    threads = [
        threading.Thread(target=run, args=[work])
        for work in (save, lambda: delete_account(person))
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    db.session.expire_all()
    assert not any(count_rows(person).values())


def copy_account(user_id):
    """What a backup would bring back of the account itself."""

    return {
        column.name: getattr(db.session.get(User, user_id), column.name)
        for column in User.__table__.columns
    }


def restore(row, *, with_list=False):
    """Put the account back, with a consent and an event, as a backup."""

    if not with_list:
        db.session.execute(AccountDeletion.__table__.delete())

    db.session.add(User(**row))
    db.session.commit()
    consent = set_consent(row["id"], True)
    add_event(
        uuid4(),
        EventType.RESULT_FEEDBACK,
        consent=consent,
        community=db.session.scalar(
            select(Community).where(~Community.is_synthetic)
        ),
        wish=WISH,
        outcome=Outcome.FOUND,
    )
    db.session.commit()


@pytest.fixture()
def shared(app):
    client = redis.Redis.from_url(REDIS_URL)
    client.delete(DELETIONS)
    app.extensions["redis"] = client
    yield client
    client.delete(DELETIONS)
    client.close()


def test_an_older_backup_does_not_bring_it_back(app, person, shared):
    row = copy_account(person)
    db.session.rollback()
    delete_account(person)
    # The backup is from before, so it does not have the list.
    restore(row)
    assert count_rows(person)["consent_records.user_id"]

    result = app.test_cli_runner().invoke(args=["accounts", "delete-again"])
    assert result.output.endswith("1 accounts were deleted again.\n")
    db.session.expire_all()
    assert not any(count_rows(person).values())
    assert find("leaving") is None
    assert db.session.scalar(select(func.count(PersonCode.code))) == 1
    assert repeat_deletions() == 0


def test_the_first_request_after_a_restore_cleans_up(app, person, shared):
    row = copy_account(person)
    client = sign_in(app, "leaving")
    db.session.rollback()
    delete_account(person)
    restore(row)
    app.extensions["usage_service"]._last_cleanup = None

    # Even if it comes from the person, with an old cookie.
    assert client.get("/dashboard").status_code == 302
    db.session.expire_all()
    assert find("leaving") is None


def test_a_new_person_with_the_same_number_stays(person, shared):
    """After a restore, the database gives numbers again."""

    row = copy_account(person)
    delete_account(person)
    restore(row | {"created_at": datetime.now(timezone.utc)}, with_list=True)

    assert repeat_deletions() == 0
    assert find("leaving") is not None


def test_a_lost_redis_gets_the_list_again(person, shared):
    row = copy_account(person)
    delete_account(person)
    shared.delete(DELETIONS)
    assert repeat_deletions() == 0
    assert shared.scard(DELETIONS) == 1

    restore(row)
    assert repeat_deletions() == 1


def test_it_works_without_redis(app, person, caplog):
    gone = redis.Redis.from_url(
        "redis://127.0.0.1:1/0", socket_connect_timeout=0.2
    )
    app.extensions["redis"] = gone
    delete_account(person)

    assert find("leaving") is None
    assert "could not be told" in caplog.text
    # Nothing about whom.
    assert str(person) not in caplog.records[-1].getMessage()


def test_chats_are_deleted(database):
    from app import create_app

    class Config(TestConfig):
        REDIS_URL = REDIS_URL

    app = create_app(Config)

    with app.app_context():
        add_user("leaving", is_synthetic=False)
        user_id = find("leaving").id
        store = app.extensions["redis"]
        session_id = add_search(app)
        assert list(store.scan_iter(f"instead:chat:{user_id}:*"))

        delete_account(user_id)
        assert not list(store.scan_iter(f"instead:chat:{user_id}:*"))
        assert app.extensions["search_session_repository"].get(
            session_id, user_id
        ) is None
        store.delete(DELETIONS)
        db.session.remove()
        db.engine.dispose()


def test_somebody_who_is_gone_already(person):
    delete_account(person)
    delete_account(person)

    with pytest.raises(AccountDeletionError):
        delete_account(find("host").id)
