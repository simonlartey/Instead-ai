import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.demand import consent as consent_module
from app.demand.choices import Category, describe_search
from app.demand.requests import MAX_OPEN_REQUESTS, delete_expired_demand
from app.extensions import db
from app.models import (
    Community,
    ConsentRecord,
    ConsumerRequest,
    DemandEvent,
    OutboxEntry,
    User,
)
from app.models.search_intent import SearchIntent
from app.services.time_reader import read_time


MEAL = {
    "category": "meals",
    "budget_cents": 2000,
    "time_window": "late_night",
    "needs": ["wifi", "quiet"],
}


def add_community(name="Riverton", is_synthetic=False, **values):
    values = {
        "latitude": 44.5,
        "longitude": -69.6,
        "radius_km": 15,
        "time_zone": "America/New_York",
        "minimum_group_size": 5 if is_synthetic else 11,
        **values,
    }
    community = Community(name=name, is_synthetic=is_synthetic, **values)
    db.session.add(community)
    db.session.commit()

    return community.id


@pytest.fixture()
def area(app):
    with app.app_context():
        return add_community()


@pytest.fixture()
def share(signed_in_client):
    def set_sharing(granted=True):
        response = signed_in_client.put(
            "/api/v1/me/consents",
            json={"demand_sharing": granted},
        )
        assert response.status_code == 200

        return response.get_json()["demand_sharing"]

    return set_sharing


def ask(client, area, **values):
    return client.post(
        "/api/v1/needs",
        json={"community_id": area, **MEAL, **values},
    )


def count(app, model):
    with app.app_context():
        return db.session.scalar(select(func.count()).select_from(model))


def add_search(app, query="somewhere to eat", **intent):
    with app.app_context():
        session = app.extensions["conversation_manager"].start_session(
            original_query=query,
            intent=SearchIntent(
                original_query=query, search_query=query, **intent
            ),
            places=[],
            ranked_places=[],
            owner_id=db.session.scalar(
                select(User.id).order_by(User.id)
            ),
        )

        return session.session_id


@pytest.mark.parametrize(
    ("method", "path"),
    (
        ("get", "/api/v1/me/consents"),
        ("put", "/api/v1/me/consents"),
        ("get", "/api/v1/communities"),
        ("post", "/api/v1/needs"),
        ("get", "/api/v1/me/needs"),
        ("post", f"/api/v1/me/needs/{uuid4()}/cancel"),
        ("post", "/api/v1/search-feedback"),
    ),
)
def test_sign_in_is_required(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_sharing_is_off_until_someone_agrees(signed_in_client, share):
    shown = signed_in_client.get("/api/v1/me/consents").get_json()

    assert shown["demand_sharing"]["granted"] is False
    assert share(True)["granted"] is True
    assert share(True)["granted"] is True
    assert share(False)["granted"] is False


def test_search_text_sharing_is_not_demand_sharing(app, signed_in_client):
    with app.app_context():
        db.session.execute(update(User).values(shares_search_text=True))
        db.session.commit()

    shown = signed_in_client.get("/api/v1/me/consents").get_json()

    assert shown["demand_sharing"]["granted"] is False


def test_an_older_agreement_stops_counting(
    app, signed_in_client, area, share, monkeypatch
):
    share(True)
    monkeypatch.setattr(consent_module, "CONSENT_VERSION", 99)

    assert ask(signed_in_client, area).get_json()["request"][
        "is_shared"
    ] is False
    assert count(app, DemandEvent) == 0
    assert share(True)["granted"] is True


def test_a_request_without_consent_makes_no_event(
    app, signed_in_client, area
):
    response = ask(signed_in_client, area)
    item = response.get_json()["request"]

    assert response.status_code == 201
    assert item["community"] == "Riverton"
    assert item["needs"] == ["quiet", "wifi"]
    assert item["status"] == "open"
    assert item["is_shared"] is False
    assert count(app, DemandEvent) == 0
    assert signed_in_client.get("/api/v1/me/needs").get_json() == {
        "requests": [item]
    }


def test_agreeing_later_does_not_share_older_requests(
    app, signed_in_client, area, share
):
    ask(signed_in_client, area)
    share(True)
    ask(signed_in_client, area)

    assert count(app, DemandEvent) == 0


def test_an_event_holds_only_fixed_values(
    app, signed_in_client, area, share
):
    share(True)
    request_id = ask(signed_in_client, area).get_json()["request"]["id"]

    with app.app_context():
        event = db.session.scalars(select(DemandEvent)).one()
        entry = db.session.scalars(select(OutboxEntry)).one()
        consent = db.session.scalars(select(ConsentRecord)).one()
        values = {
            column.name: getattr(event, column.name)
            for column in DemandEvent.__table__.columns
        }

        assert entry.event_id == event.id
        assert entry.sent_at is None
        assert len(values.pop("person_code")) == 64
        assert str(values.pop("id")) != request_id
        assert values.pop("occurred_at") and values.pop("received_at")
        assert values == {
            "schema_version": 1,
            "event_type": "need_requested",
            "source": "app",
            "community_id": area,
            "is_synthetic": False,
            "currency": "USD",
            "outcome": None,
            "category": "meals",
            "budget_cents": 2000,
            "time_window": "late_night",
            "needs": ["quiet", "wifi"],
        }
        assert str(consent.id) not in event.person_code


def test_the_same_request_counts_once(app, signed_in_client, area, share):
    share(True)
    first = ask(signed_in_client, area)
    second = ask(signed_in_client, area, needs=["quiet", "wifi", "quiet"])

    assert (first.status_code, second.status_code) == (201, 200)
    assert first.get_json() == second.get_json()
    assert count(app, ConsumerRequest) == 1
    assert count(app, DemandEvent) == 1

    # No preference is also a choice that can repeat.
    for expected in (201, 200):
        response = ask(
            signed_in_client,
            area,
            budget_cents=None,
            time_window=None,
            needs=[],
        )
        assert response.status_code == expected


def test_the_database_refuses_a_second_open_copy(
    app, signed_in_client, area
):
    ask(signed_in_client, area, time_window=None)

    with app.app_context():
        first = db.session.scalars(select(ConsumerRequest)).one()
        db.session.add(
            ConsumerRequest(
                user_id=first.user_id,
                community_id=area,
                category="meals",
                budget_cents=2000,
                needs=["quiet", "wifi"],
                created_at=first.created_at,
            )
        )

        with pytest.raises(IntegrityError, match="consumer_requests_open"):
            db.session.commit()


def test_cancelling_deletes_the_event(app, signed_in_client, area, share):
    share(True)
    request_id = ask(signed_in_client, area).get_json()["request"]["id"]
    kept = ask(signed_in_client, area, category="coffee")

    for _ in range(2):
        response = signed_in_client.post(
            f"/api/v1/me/needs/{request_id}/cancel"
        )
        item = response.get_json()["request"]

        assert response.status_code == 200
        assert item["status"] == "cancelled"
        assert item["is_shared"] is False

    with app.app_context():
        assert db.session.scalars(
            select(DemandEvent.category)
        ).all() == ["coffee"]

    assert count(app, OutboxEntry) == 1
    assert kept.status_code == 201
    # It can be asked again.
    assert ask(signed_in_client, area).status_code == 201


def test_another_person_can_not_cancel(app, signed_in_client, area):
    request_id = ask(signed_in_client, area).get_json()["request"]["id"]

    with app.app_context():
        other = User(email="other@example.com", display_name="Other")
        db.session.add(other)
        db.session.commit()
        other_id = other.id

    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = other_id

    assert client.get("/api/v1/me/needs").get_json() == {"requests": []}
    assert (
        client.post(f"/api/v1/me/needs/{request_id}/cancel").status_code
        == 404
    )


def test_stopping_deletes_all_events_and_changes_the_code(
    app, signed_in_client, area, share
):
    share(True)
    ask(signed_in_client, area)
    signed_in_client.post(
        "/api/v1/search-feedback",
        json={
            "community_id": area,
            "session_id": add_search(app),
            "found": False,
        },
    )

    with app.app_context():
        codes = set(db.session.scalars(select(DemandEvent.person_code)))
        assert len(codes) == 1

    assert count(app, DemandEvent) == 2
    share(False)
    assert count(app, DemandEvent) == 0
    assert count(app, OutboxEntry) == 0

    shown = signed_in_client.get("/api/v1/me/needs").get_json()
    assert [item["is_shared"] for item in shown["requests"]] == [False]

    share(True)
    ask(signed_in_client, area, category="coffee")

    with app.app_context():
        code = db.session.scalars(select(DemandEvent.person_code)).one()
        assert code not in codes


def test_stopping_keeps_the_events_of_others(
    app, signed_in_client, area, share
):
    share(True)
    ask(signed_in_client, area)

    with app.app_context():
        other = User(email="other@example.com", display_name="Other")
        db.session.add(other)
        db.session.commit()
        other_id = other.id

    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = other_id
    client.put("/api/v1/me/consents", json={"demand_sharing": True})
    ask(client, area)

    assert count(app, DemandEvent) == 2
    share(False)
    assert count(app, DemandEvent) == 1


@pytest.mark.parametrize(
    "values",
    (
        {"category": "my secret wish"},
        {"category": None},
        {"category": ["meals"]},
        {"budget_cents": 1234},
        {"budget_cents": True},
        {"budget_cents": "2000"},
        {"time_window": "at 8:15"},
        {"needs": ["halal"]},
        {"needs": "wifi"},
        {"needs": [["wifi"]]},
        {"community_id": True},
        {"community_id": "1"},
        {"community_id": 2**31},
    ),
)
def test_only_listed_choices_are_accepted(
    app, signed_in_client, area, values
):
    response = ask(signed_in_client, area, **values)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_demand_request"
    assert count(app, ConsumerRequest) == 0


@pytest.mark.parametrize("body", (None, [], "text", 5))
def test_a_body_of_another_kind_is_refused(signed_in_client, area, body):
    for method, path in (
        ("put", "/api/v1/me/consents"),
        ("post", "/api/v1/needs"),
        ("post", "/api/v1/search-feedback"),
    ):
        response = getattr(signed_in_client, method)(path, json=body)

        assert response.status_code == 400


def test_open_requests_are_limited(app, signed_in_client, area):
    with app.app_context():
        user_id = db.session.scalar(select(User.id))
        db.session.add_all(
            ConsumerRequest(
                user_id=user_id,
                community_id=add_community(f"Area {number}"),
                category="other",
                needs=[],
                created_at=datetime.now(timezone.utc),
            )
            for number in range(MAX_OPEN_REQUESTS)
        )
        db.session.commit()

    response = ask(signed_in_client, area)

    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "too_many_open_requests"


def test_invented_and_real_people_have_separate_areas(
    app, signed_in_client, area
):
    with app.app_context():
        invented = add_community("Sampleton", is_synthetic=True)

    def names():
        body = signed_in_client.get("/api/v1/communities").get_json()

        return [item["name"] for item in body["communities"]]

    assert names() == ["Riverton"]
    assert ask(signed_in_client, invented).status_code == 404

    with app.app_context():
        db.session.execute(update(User).values(is_synthetic=True))
        db.session.commit()

    assert names() == ["Sampleton"]
    assert ask(signed_in_client, area).status_code == 404
    assert ask(signed_in_client, invented).status_code == 201


@pytest.mark.parametrize(
    ("is_synthetic", "size"), ((False, 10), (True, 4))
)
def test_small_groups_are_refused(app, is_synthetic, size):
    with app.app_context():
        with pytest.raises(IntegrityError, match="group_size"):
            add_community(
                is_synthetic=is_synthetic, minimum_group_size=size
            )


def test_an_event_has_the_kind_of_its_area(
    app, signed_in_client, area, share
):
    share(True)
    ask(signed_in_client, area)

    with app.app_context():
        with pytest.raises(IntegrityError, match="fk_demand_events"):
            db.session.execute(
                update(DemandEvent).values(is_synthetic=True)
            )


def test_feedback_is_saved_once_and_only_with_consent(
    app, signed_in_client, area, share
):
    session_id = add_search(
        app,
        query="my private words",
        category="late-night pizza restaurants",
        soft_needs=["late_night", "wifi", "halal"],
    )

    def answer(found):
        return signed_in_client.post(
            "/api/v1/search-feedback",
            json={
                "community_id": area,
                "session_id": session_id,
                "found": found,
            },
        ).get_json()

    suggestion = {
        "category": "meals",
        "time_window": "late_night",
        "needs": ["wifi"],
    }

    assert answer(False) == {"saved": False, "suggestion": suggestion}
    assert count(app, DemandEvent) == 0

    share(True)
    assert answer(False) == {"saved": True, "suggestion": suggestion}
    assert answer(True)["saved"] is True

    with app.app_context():
        event = db.session.scalars(select(DemandEvent)).one()

        assert event.event_type == "result_feedback"
        assert event.outcome == "not_found"
        assert event.category == "meals"
        assert event.needs == ["wifi"]
        assert event.budget_cents is None


def test_feedback_needs_a_search_of_the_same_person(
    app, signed_in_client, area
):
    with app.app_context():
        other = User(email="other@example.com", display_name="Other")
        db.session.add(other)
        db.session.commit()
        session = app.extensions["conversation_manager"].start_session(
            original_query="x",
            intent=SearchIntent(original_query="x", search_query="x"),
            places=[],
            ranked_places=[],
            owner_id=other.id,
        )

    for session_id in (session.session_id, "unknown"):
        response = signed_in_client.post(
            "/api/v1/search-feedback",
            json={
                "community_id": area,
                "session_id": session_id,
                "found": True,
            },
        )

        assert response.status_code == 404


@pytest.mark.parametrize(
    ("words", "category"),
    (
        ("coffee shops", Category.COFFEE),
        ("Barbershop", Category.PERSONAL_CARE),
        ("barber", Category.PERSONAL_CARE),
        ("bike repair", Category.REPAIRS),
        ("Italian restaurant", Category.MEALS),
        ("book stores", Category.SHOPPING),
        ("steakhouse", Category.OTHER),
        (None, Category.OTHER),
    ),
)
def test_a_search_becomes_a_fixed_category(words, category):
    intent = SearchIntent(
        original_query="x", search_query="x", category=words
    )

    assert describe_search(intent)["category"] == category


def test_old_requests_end_and_old_data_is_deleted(
    app, signed_in_client, area, share
):
    share(True)
    ask(signed_in_client, area)
    now = datetime.now(timezone.utc)

    with app.app_context():
        for model, column in (
            (ConsumerRequest, "created_at"),
            (DemandEvent, "occurred_at"),
        ):
            db.session.execute(
                update(model).values({column: now - timedelta(days=31)})
            )
        db.session.commit()

    shown = signed_in_client.get("/api/v1/me/needs").get_json()
    assert shown["requests"][0]["status"] == "ended"

    with app.app_context():
        delete_expired_demand()

    assert count(app, DemandEvent) == 0
    assert count(app, OutboxEntry) == 0
    assert count(app, ConsumerRequest) == 1

    with app.app_context():
        db.session.execute(
            update(ConsumerRequest).values(
                created_at=now - timedelta(days=181)
            )
        )
        db.session.commit()
        delete_expired_demand()

    assert count(app, ConsumerRequest) == 0


def test_logs_do_not_say_who_or_what(
    app, signed_in_client, area, share, caplog
):
    with caplog.at_level(logging.DEBUG):
        share(True)
        ask(signed_in_client, area)

    with app.app_context():
        code = db.session.scalars(select(DemandEvent.person_code)).one()

    for value in ("student@example.com", "late_night", code):
        assert value not in caplog.text


def test_changes_are_limited(app, signed_in_client, area):
    codes = {
        ask(signed_in_client, area).status_code for _ in range(31)
    }

    assert codes == {201, 200, 429}


@pytest.mark.parametrize(
    ("words", "window"),
    (("open past midnight", "late_night"), ("tomorrow at 9 am", None)),
)
def test_a_late_time_in_a_search_is_counted_as_late(words, window):
    intent = SearchIntent("study", "study", open_at=read_time(words))

    assert describe_search(intent)["time_window"] == window
