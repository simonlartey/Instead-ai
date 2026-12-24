import pytest
from sqlalchemy import func, select, text

from app.catalog.demo import DEMO_BUSINESSES, add_demo_catalog
from app.catalog.facts import Answer, is_available
from app.catalog.search import find_offers
from app.extensions import db
from app.models import (
    Business,
    BusinessLocation,
    CatalogOffering,
    Community,
    OpeningInterval,
)
from tests.catalog_helpers import CENTER, add_location, add_offer
from tests.test_demand_api import add_community


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


@pytest.fixture()
def area(context):
    return add_community()


def test_the_invented_catalog_can_be_added_again(context):
    community = db.session.get(
        Community, add_community("Town", is_synthetic=True)
    )

    assert add_demo_catalog(community) == len(DEMO_BUSINESSES) + 1
    count = db.session.scalar(select(func.count(OpeningInterval.id)))
    db.session.execute(
        text("UPDATE catalog_offerings SET confirmed_at = '2020-01-01'")
    )

    assert add_demo_catalog(community) == 0
    assert db.session.scalar(select(func.count(OpeningInterval.id))) == count
    offers = {
        item.business_name: item.offer for item in find_offers(
            community.id, "meals", within_meters=5000, **CENTER
        )
    }
    assert is_available(offers["Invented Noodle Bar"]).answer == Answer.YES
    assert "Invented Former Bakery" not in offers
    assert set(
        db.session.scalars(select(CatalogOffering.source))
    ) == {"simulator"}


def test_what_an_owner_entered_is_not_confirmed_by_the_seed(context):
    community = db.session.get(
        Community, add_community("Town", is_synthetic=True)
    )
    add_demo_catalog(community)
    db.session.execute(
        text(
            "UPDATE catalog_offerings SET source = 'owner', "
            "confirmed_at = '2020-01-01'"
        )
    )
    db.session.execute(
        text("UPDATE business_locations SET hours_confirmed_at = '2020-01-01'")
    )
    db.session.commit()
    add_demo_catalog(community)

    assert db.session.scalar(
        select(func.max(CatalogOffering.confirmed_at))
    ).year == 2020
    assert db.session.scalar(
        select(func.max(BusinessLocation.hours_confirmed_at))
    ).year == 2020


def test_a_real_area_gets_no_invented_catalog(area):
    with pytest.raises(ValueError, match="invented area"):
        add_demo_catalog(db.session.get(Community, area))

    assert db.session.scalar(select(func.count(Business.id))) == 0


def test_the_check_shows_what_is_known(app):
    with app.app_context():
        add_community("Empty town")
        area = add_community()
        week = {day: ["09:00-17:00"] for day in range(7)}
        full = add_location(area, hours=week)
        add_offer(full, price_cents=500)
        add_offer(add_location(area, hours={0: ["closed"]}), age=200)
        add_offer(add_location(area, hours=week, hours_age=200))
        add_offer(add_location(area, status="closed"))

    result = app.test_cli_runner().invoke(args=["catalog", "check"])
    lines = [line.split() for line in result.output.splitlines()]

    assert result.exit_code == 0
    assert "Empty town:\n  No offers, so what exists there is not known." in (
        result.output
    )
    # Offers, price, hours, fresh offers and fresh hours.
    assert ["meals", "3", "1", "2", "2", "2"] in lines
