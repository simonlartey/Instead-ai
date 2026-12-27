"""The demand of an area says what the other pages say, summed up."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.gaps.decisions import make_decisions
from app.offers.agreement import set_messages
from app.offers.messages import deliver_next
from app.opportunities.demand import read_demand
from app.opportunities.reading import list_mondays
from tests.test_business_access import sign_in
from tests.test_business_members import add_business, add_user
from tests.test_gap_decisions import (  # noqa: F401
    NOW,
    add_diner,
    answer,
    area,
    ask,
    request,
)
from tests.test_limited_offers import add, body, owner, path  # noqa: F401
from tests.test_offer_claims import cancel, claim, find_user, publish
from tests.test_offer_interest import people  # noqa: F401
from tests.test_offer_redemption import show, use
from tests.test_opportunity_api import load, rank, shop  # noqa: F401
from tests.test_portal import EXAMPLES, describe, differ
from tests.test_trends import save


NOTHING = {
    "full": 0, "some_days": 0, "far_away": 0, "none": 0, "unknown": 0
}


@pytest.fixture()
def demand(app, shop):  # noqa: F811
    client = sign_in(app, "owner")

    return lambda: client.get(f"/api/v1/businesses/{shop}/demand").json


def save_weeks(area, counts, now=None):  # noqa: F811
    """Save the last whole weeks, up to today if nothing else is said."""

    now = now or datetime.now(timezone.utc)
    mondays = list_mondays(area, now, len(counts))

    for monday, count in zip(mondays, counts, strict=True):
        save(area, monday, people=count)

    return mondays


def test_weeks_and_trends(area):  # noqa: F811
    # NOW is Wednesday, December 23.
    mondays = save_weeks(area, (7, 7, 7, 13), NOW)
    # Shown in one of the weeks, and too few in the others.
    save(area, mondays[0], people=4, category="coffee")
    save(area, mondays[1], people=5, category="coffee")
    # Never enough, so it is missing as if nobody had asked.
    save(area, mondays[2], people=4, category="groceries")
    # This week is not over.
    save(area, date(2026, 12, 21), days=2, people=50)

    found = read_demand(area, NOW)
    items = {item["category"]: item for item in found["categories"]}

    assert found["mondays"] == [str(monday) for monday in mondays]
    assert set(items) == {"meals", "coffee"}
    assert items["meals"]["signs_at_least"] == [35, 35, 35, 70]
    assert items["meals"]["trend"] == {
        "direction": "up", "change_percent": 100
    }
    assert items["coffee"]["signs_at_least"] == [None, 35, None, None]
    assert items["coffee"]["trend"]["direction"] == "not_enough_data"


def test_the_weeks_are_those_of_the_evidence(area, load, demand):  # noqa: F811
    request(area, range(12))
    rank()
    save_weeks(area, (7, 7, 7, 13))
    page = load(f"/{load()['opportunities'][0]['id']}")
    [meals] = demand()["categories"]

    assert page["opportunity"]["weeks"] == [
        {"monday": monday, "signs_at_least": signs}
        for monday, signs in zip(
            demand()["mondays"], meals["signs_at_least"], strict=True
        )
    ]


def test_covers_count_the_needs_of_each_part(area, load, demand):  # noqa: F811
    save_weeks(area, (7,))
    request(area, range(6))
    # Enough for the diner that costs $30.
    request(area, range(6), budget_cents=None)
    # Too few people, so nobody may know of it.
    request(area, range(4), time_window="morning")
    rank()

    assert load()["total"] == 1
    [meals] = demand()["categories"]
    assert meals["covers"] == {
        "weekdays": {**NOTHING, "full": 1, "none": 1},
        "weekend": NOTHING,
    }


def test_only_the_newest_decisions_count(area):  # noqa: F811
    save_weeks(area, (7,), NOW)
    request(area, range(6))
    make_decisions(NOW)
    make_decisions(NOW + timedelta(days=1))

    [meals] = read_demand(area, NOW)["categories"]
    assert sum(meals["covers"]["weekdays"].values()) == 1


def test_an_area_without_enough_people(area, demand):  # noqa: F811
    request(area, range(4))
    rank()
    found = demand()

    assert (found["status"], found["last_day"]) == ("not_enough_data", None)
    assert (found["mondays"], found["categories"]) == ([], [])


def test_the_list_of_offers_has_the_numbers_of_the_results(
    app, owner, path, add, shop, people  # noqa: F811
):
    for name in people[:8]:
        set_messages(find_user(name), True)

    offer = publish(owner, path, add)
    quiet = publish(owner, path, add)
    draft = add().json["offer"]

    while deliver_next() is not None:
        pass

    clients = [sign_in(app, name) for name in people]
    held = [claim(client, offer) for client in clients[:7]]
    use(owner, shop, show(clients[0], held[0]).json["code"])
    # One gives a place back, and still claimed it.
    cancel(clients[6], held[6])

    found = {
        item["id"]: item["people"] for item in owner.get(path).json["offers"]
    }

    assert found[draft["id"]] is None

    for one, claimed, came in ((offer, 7, 1), (quiet, 0, 0)):
        page = owner.get(f"{path}/{one['id']}/results").json
        assert found[one["id"]] == {
            "told_at_least": page["told_at_least"],
            "claimed": claimed,
            "came": came,
        }

    # A draft has no people, so the other test of this example misses them.
    example = json.loads((EXAMPLES / "offers.json").read_text())
    assert example["offers"][1]["people"].keys() == found[offer["id"]].keys()


def test_another_business_sees_the_area_and_no_offers(
    app, owner, path, add, area, demand  # noqa: F811
):
    save_weeks(area, (7,))
    publish(owner, path, add)
    rival = add_business(area.id, "Rival")
    add_user("rival")
    add_member(rival, "rival@demo.invalid", Role.OWNER)
    client = sign_in(app, "rival")
    mine = f"/api/v1/businesses/{rival}"

    assert client.get(f"{mine}/offers").json["offers"] == []
    assert (
        client.get(f"{mine}/demand").json["categories"]
        == demand()["categories"]
    )


def test_the_portal_is_tested_with_a_real_answer(area, demand):  # noqa: F811
    """If this fails, change the example and portal/src/api.ts too."""

    save_weeks(area, (7, 7, 7, 13))
    request(area, range(6))
    rank()
    example = json.loads((EXAMPLES / "demand.json").read_text())

    assert differ(describe(example), describe(demand())) == []
