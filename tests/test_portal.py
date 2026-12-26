"""The page of the portal, who can open it, and what it is told."""

import json
from pathlib import Path

import pytest

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.catalog.demo import add_demo_catalog
from app.extensions import db
from app.models import Business, Community
from tests.test_business_access import GUESS, sign_in
from tests.test_business_members import add_user, places  # noqa: F401
from tests.test_demand_api import add_community
from tests.test_gap_decisions import area, request  # noqa: F401
from tests.test_limited_offers import FACTS
from tests.test_opportunity_api import load, rank, shop  # noqa: F401


EXAMPLES = Path(__file__).parent.parent / "portal/src/testing"
PAGES = ("/business", "/business/", "/business/1/opportunities")


@pytest.fixture()
def built(app, tmp_path, monkeypatch):
    """A portal that is built, in place of the real one."""

    (tmp_path / "portal").mkdir()
    (tmp_path / "portal/index.html").write_text("the portal")
    monkeypatch.setattr(app, "static_folder", str(tmp_path))


@pytest.mark.parametrize("path", PAGES)
def test_who_can_open_it(app, places, built, path):  # noqa: F811
    signed_out = app.test_client().get(path)
    assert (signed_out.status_code, signed_out.location) == (302, "/login")

    for name, status in (
        ("owner", 200), ("manager", 200), ("staff", 200), ("nobody", 404)
    ):
        response = sign_in(app, name).get(path)
        assert response.status_code == status, name

    response = sign_in(app, "owner").get(path)
    assert response.text == "the portal"
    assert response.headers["Cache-Control"] == "private, no-cache"


def test_the_link_is_only_for_those_who_can_open_it(app, places):  # noqa: F811
    for name, is_shown in (
        ("owner", True), ("manager", True), ("staff", True), ("nobody", False)
    ):
        page = sign_in(app, name).get("/dashboard").text
        assert ('aria-label="Workspace"' in page) == is_shown, name
        assert ('href="/business"' in page) == is_shown, name
        assert ("css/workspaces.css" in page) == is_shown, name
        # The way in, for those who have no business or want one more.
        assert "Add your business" in page, name


def test_a_closed_business_opens_nothing(app, places, built):  # noqa: F811
    client = sign_in(app, "owner")
    db.session.get(Business, places["one"]).status = "closed"
    db.session.commit()

    assert client.get("/business").status_code == 404
    assert "data-workspaces" not in client.get("/dashboard").text


def test_the_app_runs_without_a_built_portal(
    app, places, tmp_path, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(app, "static_folder", str(tmp_path))
    response = sign_in(app, "owner").get("/business")

    assert response.status_code == 503
    assert "not built yet" in response.text


def describe(value):
    """Return the names and types in an answer. Empty fits anything."""

    if isinstance(value, dict):
        return {name: describe(item) for name, item in value.items()}

    if isinstance(value, list):
        return [describe(item) for item in value[:1]]

    return type(value).__name__


def differ(example, real, path=""):
    if "NoneType" in (example, real) or [] in (example, real):
        return []

    if isinstance(example, dict) and isinstance(real, dict):
        return [path + name for name in example.keys() ^ real.keys()] + [
            problem
            for name in example.keys() & real.keys()
            for problem in differ(
                example[name], real[name], f"{path}{name}."
            )
        ]

    if isinstance(example, list) and isinstance(real, list):
        return differ(example[0], real[0], path)

    return [] if example == real else [f"{path} {example} {real}"]


def test_the_catalog_example_is_like_a_real_answer(app):
    with app.app_context():
        area = db.session.get(Community, add_community(is_synthetic=True))
        add_demo_catalog(area)
        add_user("owner")
        business = db.session.scalar(
            db.select(Business).filter_by(name="Invented Noodle Bar")
        )
        add_member(business.id, "owner@demo.invalid", Role.OWNER)
        real = sign_in(app, "owner").get(
            f"/api/v1/businesses/{business.id}/catalog"
        ).json

    example = json.loads((EXAMPLES / "catalog.json").read_text())
    assert differ(describe(example), describe(real)) == []


def test_the_team_example_is_like_a_real_answer(app, places):  # noqa: F811
    real = sign_in(app, "owner").get(
        f"/api/v1/businesses/{places['one']}/members"
    ).json

    example = json.loads((EXAMPLES / "team.json").read_text())
    assert differ(describe(example), describe(real)) == []


def test_the_offers_example_is_like_a_real_answer(area, app, load):  # noqa: F811
    request(area, range(12))
    rank()
    client = sign_in(app, "owner")
    path = f"/api/v1/businesses/{load()['business']['id']}/offers"
    client.post(
        path,
        json={
            **FACTS,
            "location_id": client.get(path).json["location_ids"][0],
            "opportunity_id": load()["opportunities"][0]["id"],
            "request_id": GUESS,
        },
    )

    example = json.loads((EXAMPLES / "offers.json").read_text())
    assert differ(describe(example), describe(client.get(path).json)) == []


def test_the_portal_is_tested_with_real_answers(area, load):  # noqa: F811
    """If this fails, change the example and portal/src/api.ts too."""

    request(area, range(6))
    rank()
    page = load()
    evidence = load(f"/{page['opportunities'][0]['id']}")

    for name, real in (("page", page), ("evidence", evidence)):
        example = json.loads((EXAMPLES / f"{name}.json").read_text())

        # Which conditions an offer misses is different each time.
        for answer in (example, real):
            for offer in (
                answer.get("opportunity", {})
                .get("supply", {})
                .get("checked", [])
            ):
                offer["fits"] = list(offer["fits"].values())
                offer["problems"] = list(offer["problems"].values())

        assert differ(describe(example), describe(real)) == [], name
