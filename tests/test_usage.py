from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (
    DailyUsage,
    SearchSample,
    UsageAction,
    User,
    WeeklyPlaceUsage,
)
from app.services.usage_service import (
    UsageService,
    clean_search_text,
    local_today,
    week_of,
)


SEARCH = {"query": "Quiet cafe near campus"}


def daily_counts(app):
    with app.app_context():
        return {
            row.action: row.count
            for row in db.session.scalars(db.select(DailyUsage))
        }


def set_sharing(client, enabled):
    return client.put(
        "/api/v1/usage/search-text-sharing",
        json={"enabled": enabled},
    )


def test_search_is_counted_without_saving_text(
    app,
    signed_in_client,
):
    signed_in_client.post("/api/v1/search", json=SEARCH)
    signed_in_client.post("/api/v1/search", json=SEARCH)

    assert daily_counts(app) == {UsageAction.SEARCH: 2}

    with app.app_context():
        assert db.session.scalars(db.select(SearchSample)).all() == []


def test_shared_text_has_no_link_to_the_account(
    app,
    signed_in_client,
):
    assert set_sharing(signed_in_client, True).status_code == 200

    search = signed_in_client.post("/api/v1/search", json=SEARCH)
    signed_in_client.post(
        f"/api/v1/search/{search.get_json()['search_id']}/continue",
        json={"message": "Which is closest?"},
    )
    set_sharing(signed_in_client, False)
    signed_in_client.post(
        "/api/v1/search",
        json={"query": "Not shared"},
    )

    with app.app_context():
        samples = db.session.scalars(db.select(SearchSample)).all()

        assert {sample.text for sample in samples} == {
            "Quiet cafe near campus",
            "Which is closest?",
        }
        assert {column.name for column in SearchSample.__table__.c} == {
            "id",
            "week",
            "text",
            "is_follow_up",
        }
        assert all(sample.week.weekday() == 0 for sample in samples)


def test_sharing_rejects_values_that_are_not_boolean(
    signed_in_client,
):
    assert set_sharing(signed_in_client, "yes").status_code == 400


def test_contact_details_are_removed_from_shared_text():
    assert (
        clean_search_text("mail me@example.com or 207-555-0100  now")
        == "mail [removed] or [removed] now"
    )
    assert clean_search_text("cafe open 24 7 under $15") == (
        "cafe open 24 7 under $15"
    )


def test_place_action_is_counted_without_linking_place_to_account(
    app,
    signed_in_client,
):
    for _ in range(2):
        response = signed_in_client.post(
            "/api/v1/usage/place-actions",
            json={"action": "directions", "place_id": "place-1"},
        )

    assert response.status_code == 204
    assert daily_counts(app) == {UsageAction.DIRECTIONS: 2}

    with app.app_context():
        place = db.session.scalars(
            db.select(WeeklyPlaceUsage)
        ).one()

        assert (place.place_id, place.count) == ("place-1", 2)

    assert "user_id" not in WeeklyPlaceUsage.__table__.c
    assert "place_id" not in DailyUsage.__table__.c


@pytest.mark.parametrize(
    "payload",
    (
        None,
        {"action": "search", "place_id": "place-1"},
        {"action": "unknown", "place_id": "place-1"},
        {"action": "directions"},
        {"action": "directions", "place_id": "x" * 256},
    ),
)
def test_invalid_place_actions_are_rejected(
    signed_in_client,
    payload,
):
    response = signed_in_client.post(
        "/api/v1/usage/place-actions",
        json=payload,
    )

    assert response.status_code == 400


def test_counting_failure_does_not_break_search(
    app,
    signed_in_client,
):
    with app.app_context():
        DailyUsage.__table__.drop(db.engine)

    response = signed_in_client.post("/api/v1/search", json=SEARCH)

    assert response.status_code == 200

    with app.app_context():
        DailyUsage.__table__.create(db.engine)


def test_expired_data_is_deleted(app, signed_in_client):
    today = date(2027, 3, 31)

    with app.app_context():
        user_id = db.session.scalar(db.select(User.id))

        for week in (today - timedelta(days=30), today - timedelta(days=29)):
            db.session.add(
                SearchSample(
                    week=week,
                    text=str(week),
                    is_follow_up=False,
                )
            )

        for day in (today - timedelta(days=365), today):
            db.session.add(
                DailyUsage(
                    user_id=user_id,
                    day=day,
                    action=UsageAction.SEARCH,
                    count=1,
                )
            )

        db.session.commit()
        UsageService.delete_expired(today)

        assert db.session.scalars(
            db.select(SearchSample.week)
        ).all() == [today - timedelta(days=29)]
        assert db.session.scalars(
            db.select(DailyUsage.day)
        ).all() == [today]


def test_dashboard_is_hidden_from_other_users(
    client,
    signed_in_client,
):
    assert client.get("/admin/usage").status_code == 302
    assert signed_in_client.get("/admin/usage").status_code == 404


def test_owner_sees_totals_and_is_not_counted(
    app,
    signed_in_client,
):
    app.config["USAGE_VIEWER_EMAILS"] = {"student@example.com"}
    signed_in_client.post("/api/v1/search", json=SEARCH)

    assert daily_counts(app) == {}

    with app.app_context():
        today = local_today()
        other = User(email="other@example.com", display_name="Other")
        db.session.add(other)
        db.session.flush()

        for day in (today, week_of(today) - timedelta(days=7)):
            db.session.add(
                DailyUsage(
                    user_id=other.id,
                    day=day,
                    action=UsageAction.SEARCH,
                    count=3,
                )
            )

        db.session.commit()
        report = app.extensions["usage_service"].build_report()

    assert report["people"] == 1
    assert report["came_back"] == 1
    assert report["weeks"][0]["people"] == 1
    assert report["weeks"][0]["returning"] == 1
    assert report["weeks"][0]["searches"] == 3
    assert report["weeks"][1]["returning"] == 0

    page = signed_in_client.get("/admin/usage")

    assert page.status_code == 200
    assert b"other@example.com" not in page.data
