from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.demand.handling import give_up, handle_event
from app.extensions import db
from app.models import User
from tests.demand_helpers import add_demand
from tests.test_demand_api import add_community, area  # noqa: F401


NEW_YORK = ZoneInfo("America/New_York")
NOT_ENOUGH = {"status": "not_enough_data"}


@pytest.fixture()
def viewer(app, signed_in_client):
    app.config["USAGE_VIEWER_EMAILS"] = {"student@example.com"}

    return signed_in_client


def noon(days_ago=1):
    return datetime.now(NEW_YORK).replace(hour=12) - timedelta(days=days_ago)


def add_people(app, area, count, days_ago=1, **values):
    with app.app_context():
        for event_id in add_demand(
            area, *range(count), occurred_at=noon(days_ago), **values
        ):
            handle_event(event_id, "test")


def show(client, **choice):
    response = client.get("/api/v1/admin/demand", query_string=choice)
    assert response.status_code == 200

    return response.get_json()


def total(report, category="meals", time_window="any", signal="requested"):
    [found] = [
        item[signal]
        for item in report["totals"]
        if (item["category"], item["time_window"]) == (category, time_window)
    ]

    return found


@pytest.mark.parametrize(
    "path", ("/api/v1/admin/demand", "/api/v1/admin/jobs", "/admin/demand")
)
def test_only_usage_viewers_may_look(app, client, path):
    is_api = path.startswith("/api")
    assert client.get(path).status_code == (401 if is_api else 302)

    with app.app_context():
        user = User(email="other@example.com", display_name="Other")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    with client.session_transaction() as session:
        session["user_id"] = user_id

    assert client.get(path).status_code == 404
    app.config["USAGE_VIEWER_EMAILS"] = {"other@example.com"}
    assert client.get(path).status_code == 200


def test_a_small_group_looks_like_nobody(app, viewer, area):  # noqa: F811
    nobody = show(viewer)
    add_people(app, area, 10)
    small = show(viewer)

    assert total(small) == NOT_ENOUGH
    assert small == nobody
    assert "10" not in viewer.get("/admin/demand").get_data(as_text=True).split(
        "<tbody>"
    )[1].split("</tbody>")[0]


@pytest.mark.parametrize(
    ("people", "at_least"), ((11, 11), (21, 11), (22, 22), (40, 33))
)
def test_other_totals_are_rounded_down(
    app, viewer, area, people, at_least  # noqa: F811
):
    add_people(app, area, people)
    report = show(viewer)

    assert total(report) == {
        "status": "ok",
        "at_least": at_least,
        "formula_version": 1,
    }
    assert total(report, signal="searched") == NOT_ENOUGH
    page = viewer.get("/admin/demand").get_data(as_text=True)
    assert f"<td>{at_least} or more</td>" in page
    assert "Not enough data" in page


def test_one_person_leaving_is_not_visible_inside_a_step(
    app, viewer, area  # noqa: F811
):
    from app.demand.totals import delete_events
    from app.models import DemandEvent
    from tests.demand_helpers import code_of

    add_people(app, area, 14)
    before = show(viewer)

    with app.app_context():
        delete_events(DemandEvent.person_code == code_of(3))
        db.session.commit()

    assert show(viewer) == before


def test_nothing_can_be_added_up_or_taken_apart(
    app, viewer, area  # noqa: F811
):
    """The report has one flat list of separate totals for one day."""

    add_people(app, area, 12)
    add_people(app, area, 5, time_window="evening")
    report = show(viewer)

    assert set(report) == {
        "communities",
        "community",
        "day",
        "earliest_day",
        "latest_day",
        "totals",
    }
    assert len(report["totals"]) == 11 * 5
    # The 5 people of the evening are not in the other number.
    assert total(report)["at_least"] == 11
    assert total(report, time_window="evening") == NOT_ENOUGH


def test_today_is_not_shown_yet(app, viewer, area):  # noqa: F811
    today = noon(0).date()

    for day in (today, today - timedelta(days=181), "not-a-day"):
        response = viewer.get(f"/api/v1/admin/demand?day={day}")
        assert response.status_code == 400
        assert viewer.get(f"/admin/demand?day={day}").status_code == 404

    assert show(viewer)["day"] == str(today - timedelta(days=1))
    assert show(viewer, day=today - timedelta(days=180))


@pytest.mark.parametrize("community_id", ("99", "x"))
def test_an_unknown_area_is_refused(viewer, area, community_id):  # noqa: F811
    response = viewer.get(f"/api/v1/admin/demand?community_id={community_id}")

    assert response.status_code == 400


def test_invented_areas_are_labelled(app, viewer, area):  # noqa: F811
    assert "Invented data." not in viewer.get("/admin/demand").text

    with app.app_context():
        invented = add_community("Sampleton", is_synthetic=True)

    add_people(app, invented, 7, is_synthetic=True)
    page = viewer.get(f"/admin/demand?community_id={invented}").text

    assert "Invented data." in page
    assert "Sampleton (invented data)" in page
    assert "<td>5 or more</td>" in page
    assert show(viewer, community_id=invented)["community"]["is_synthetic"]


def test_a_page_without_areas(viewer):
    assert "There are no areas yet." in viewer.get("/admin/demand").text


def test_jobs_show_each_stage(app, viewer, area):  # noqa: F811
    assert viewer.get("/api/v1/admin/jobs").get_json()["lag_seconds"] == 0

    with app.app_context():
        handled, failed, _ = add_demand(area, 1, 2, 3)
        add_demand(area, 4, sent=False)
        handle_event(handled, "test")
        give_up(failed, "ValueError")

    jobs = viewer.get("/api/v1/admin/jobs").get_json()
    assert jobs.pop("lag_seconds") < 60
    assert jobs == {
        "waiting": 1,
        "sent": 3,
        "handled": 1,
        "failed": 1,
        "failed_reasons": [{"reason": "ValueError", "count": 1}],
    }
    assert "ValueError" in viewer.get("/admin/demand").text


def test_invented_demand_is_the_same_each_time(app, viewer):
    app.config["ENVIRONMENT"] = "development"
    run = app.test_cli_runner().invoke

    assert "demo seed" in run(args=["demo", "demand"]).output
    run(args=["demo", "seed"])
    first = run(args=["demo", "demand", "--people", "30", "--days", "2"])
    assert first.exit_code == 0, first.output
    assert "added: 0" not in first.output
    again = run(args=["demo", "demand", "--people", "30", "--days", "2"])
    assert "added: 0" in again.output

    assert run(args=["demand", "check", "--fix"]).exit_code == 0
    assert total(show(viewer), time_window="late_night", signal="searched")[
        "at_least"
    ] >= 15

    app.config["ENVIRONMENT"] = "production"
    assert run(args=["demo", "demand"]).exit_code == 1
