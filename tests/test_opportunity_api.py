"""What a business can read about opportunities, and what stays hidden."""

import json
from datetime import date, timedelta

import pytest

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.gaps.decisions import make_decisions
from app.models import Business, CatalogOffering, NeedGroup
from app.opportunities.finding import make_opportunities
from app.opportunities.reading import Filters, describe_state, read_page
from tests.test_business_access import sign_in
from tests.test_business_members import add_business, add_user
from tests.test_demand_api import add_community
from tests.test_gap_decisions import (  # noqa: F401
    NOW,
    add_diner,
    answer,
    area,
    ask,
    request,
)
from tests.test_trends import save


@pytest.fixture()
def shop(area):  # noqa: F811
    """A diner that costs too much, with its owner."""

    add_diner(area)
    business = db.session.scalars(db.select(Business)).one()
    add_user("owner")
    add_member(business.id, "owner@demo.invalid", Role.OWNER)

    return business.id


@pytest.fixture()
def load(app, shop):
    client = sign_in(app, "owner")

    def load(path="", **values):
        response = client.get(
            f"/api/v1/businesses/{shop}/opportunities{path}",
            query_string=values,
        )

        return response.json

    return load


def rank():
    make_decisions(NOW)
    make_opportunities(NOW)


def test_the_list(area, load):  # noqa: F811
    request(area, range(12))
    ask(area, range(21), "search_completed")
    answer(area, range(10), "not_found")
    rank()
    page = load()

    assert page["status"] == "ok"
    assert page["last_day"] == "2026-12-22"
    assert page["community"] == {
        "name": "Testville", "is_synthetic": True, "minimum_group_size": 5
    }
    assert (page["total"], page["next_cursor"]) == (1, None)
    [item] = page["opportunities"]
    assert (item["kind"], item["cover"]) == ("likely_gap", "none")
    assert item["need"]["price_label"] == "Up to $20"
    assert item["people_at_least"] == {
        "asked": 10,
        # Too few people and nobody look the same.
        "wrote": None,
        "searched": 20,
        "found": None,
        "not_found": 10,
    }
    assert item["trend"]["direction"] == "not_enough_data"


def test_the_evidence(area, load, shop):  # noqa: F811
    request(area, range(6))
    db.session.add(
        NeedGroup(
            community_id=area.id,
            method="x",
            category="meals",
            needs=[],
            people_at_least=5,
            words=["ramen"],
        )
    )
    rank()
    [item] = load()["opportunities"]
    detail = load(f"/{item['id']}")["opportunity"]

    assert item.items() <= detail.items()
    assert detail["weights"] == {"demand": 35, "unmet": 30, "trend": 10}
    supply = detail["supply"]
    assert (supply["offers"], supply["known_offers"]) == (1, 1)
    [offer] = supply["checked"]
    assert offer["business"] == "Diner"
    assert offer["is_yours"] is True
    assert offer["problems"] == {
        "price": {"answer": "no", "reason": "over_budget"}
    }
    assert "offering_id" not in offer
    assert detail["weeks"] == []
    assert detail["related_groups"] == [
        {"text": "Food and meals: ramen", "people_at_least": 5}
    ]


def test_an_offer_that_is_gone_has_no_name(area, load):  # noqa: F811
    request(area, range(6))
    rank()
    db.session.execute(db.delete(CatalogOffering))
    db.session.commit()
    [item] = load()["opportunities"]
    [offer] = load(f"/{item['id']}")["opportunity"]["supply"]["checked"]

    assert (offer["business"], offer["is_yours"]) == (None, False)


def test_an_opportunity_of_another_area_does_not_exist(
    app, area, load  # noqa: F811
):
    request(area, range(6))
    rank()
    [item] = load()["opportunities"]

    far = add_business(add_community("Far", is_synthetic=True), "Far diner")
    add_user("stranger")
    add_member(far, "stranger@demo.invalid", Role.OWNER)
    client = sign_in(app, "stranger")
    path = f"/api/v1/businesses/{far}/opportunities"

    assert client.get(path).json["opportunities"] == []
    assert client.get(f"{path}/{item['id']}").status_code == 404


def add_needs(area):  # noqa: F811
    for number, price in enumerate((1000, 2000, 3500, 5000)):
        request(area, range(6 + 5 * number), budget_cents=price)

    request(area, range(6), budget_cents=1000, time_window="late_night")
    request(area, range(6), budget_cents=1000, time_window=None)
    db.session.execute(
        db.update(CatalogOffering).values(availability="unavailable")
    )
    db.session.commit()
    rank()


def test_pages_have_a_stable_order(area, load):  # noqa: F811
    add_needs(area)
    everything = [item["id"] for item in load()["opportunities"]]
    assert len(set(everything)) == 6

    pages, cursor = [], None

    while True:
        page = load(limit=4, **({"cursor": cursor} if cursor else {}))
        assert page["total"] == 6
        pages += [item["id"] for item in page["opportunities"]]
        cursor = page["next_cursor"]

        if cursor is None:
            break

    assert pages == everything

    # The same needs keep their IDs and their order after another run.
    rank()
    assert [item["id"] for item in load()["opportunities"]] == everything


def test_filters(area, load):  # noqa: F811
    add_needs(area)

    assert load(category="meals")["total"] == 6
    assert load(category="coffee")["total"] == 0
    assert load(time_window="evening")["total"] == 4
    assert load(time_window="late_night")["total"] == 1
    assert load(time_window="any")["total"] == 1

    # Each choice that a page can offer works.
    choices = load()["choices"]
    assert choices["time_windows"][0] == {
        "value": "any", "label": "No time named"
    }

    for choice in choices["categories"]:
        assert "error" not in load(category=choice["value"])

    for choice in choices["time_windows"]:
        assert "error" not in load(time_window=choice["value"])


@pytest.mark.parametrize(
    "values",
    [
        {"category": "x"},
        {"time_window": "x"},
        {"limit": "0"},
        {"limit": "51"},
        {"limit": "x"},
        {"cursor": "x"},
    ],
)
def test_unknown_choices_are_refused(load, values):
    assert load(**values)["error"]["code"] == "invalid_choice"


def test_a_cursor_that_is_gone_starts_again(load):
    cursor = "00000000-0000-4000-8000-000000000000"

    assert load(cursor=cursor)["error"]["code"] == "list_changed"


def test_the_state_is_honest(area, load):  # noqa: F811
    assert load()["status"] == "not_enough_data"
    assert load()["last_day"] is None

    request(area, range(6))
    rank()
    assert describe_state(area, NOW)["is_old"] is False
    assert describe_state(area, NOW + timedelta(days=1))["is_old"] is True
    assert read_page(area, Filters(), now=NOW)["is_old"] is False


# Hidden numbers


def read_everything(load):
    page = load(limit=50)
    details = [
        load(f"/{item['id']}")["opportunity"]
        for item in page["opportunities"]
    ]

    return json.dumps([page, details], sort_keys=True)


def test_small_changes_can_not_be_seen(area, load):  # noqa: F811
    """Compare all answers before and after, as an owner could."""

    request(area, range(10))
    ask(area, range(10), "search_completed")
    answer(area, range(5), "not_found")
    rank()
    before = read_everything(load)

    # A new need of four people, and one to four more of each kind.
    request(area, range(20, 24), category="coffee")
    request(area, range(20, 24), budget_cents=1000)
    request(area, range(10, 14))
    ask(area, range(10, 14), "search_completed")
    answer(area, range(5, 9), "not_found")
    answer(area, range(20, 24), "found")
    rank()

    assert read_everything(load) == before


def test_no_number_of_people_is_exact(area, load):  # noqa: F811
    request(area, range(13))
    request(area, range(7), budget_cents=1000)
    ask(area, range(18), "search_completed")
    answer(area, range(9), "not_found")
    rank()

    counts = [
        count
        for item in load()["opportunities"]
        for count in item["people_at_least"].values()
        if count is not None
    ]

    assert counts
    assert all(count % 5 == 0 and count > 0 for count in counts)
    # The parts of the score come only from these numbers.
    for item in load()["opportunities"]:
        people = item["people_at_least"]
        assert item["parts"]["unmet"] == 100
        assert people["searched"] == 15


def test_whole_weeks_are_shown_with_their_monday(area, load):  # noqa: F811
    request(area, range(6))
    rank()
    # NOW is Wednesday, December 23. Coffee fills the week in which too
    # few people looked for meals.
    first, second = date(2026, 12, 7), date(2026, 12, 14)
    save(area, first, people=13)
    save(area, second, people=4)
    save(area, second, category="coffee")
    [item] = load()["opportunities"]

    assert load(f"/{item['id']}")["opportunity"]["weeks"] == [
        {"monday": "2026-12-07", "signs_at_least": 70},
        {"monday": "2026-12-14", "signs_at_least": None},
    ]
