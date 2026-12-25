"""Who may open the routes of a business."""

import pytest

from app.businesses.access import permission_of, requires
from app.businesses.members import add_member, remove_member
from app.businesses.permissions import Permission, Role, list_permissions
from app.extensions import db
from app.models import Business, User
from tests.test_business_members import places  # noqa: F401


ROUTES = "/api/v1/businesses/"
GUESS = "00000000-0000-4000-8000-000000000000"
NOT_FOUND = {"error": {"code": "not_found", "message": "This does not exist."}}


def sign_in(app, name):
    client = app.test_client()
    user = db.session.scalar(
        db.select(User).filter_by(email=f"{name}@demo.invalid")
    )

    with client.session_transaction() as session:
        session["user_id"] = user.id

    return client


def list_routes(app):
    return [
        rule
        for rule in app.url_map.iter_rules()
        if rule.rule.startswith(ROUTES)
    ]


def open_route(app, client, rule, business_id):
    values = {
        "business_id": business_id,
        "location_id": 999,
        "need_id": GUESS,
        "offer_id": 999,
        "user_id": 999,
    }
    path = app.url_map.bind("localhost").build(
        rule.endpoint, {key: values[key] for key in rule.arguments}
    )

    return client.open(path, method=(rule.methods - {"HEAD", "OPTIONS"}).pop())


def test_every_business_route_names_a_permission(app):
    routes = list_routes(app)

    assert len(routes) >= 2

    for rule in routes:
        view = app.view_functions[rule.endpoint]
        assert isinstance(permission_of(view), Permission), rule
        assert "business_id" in rule.arguments, rule


@pytest.mark.parametrize("name", ["rival", "nobody"])
def test_others_get_the_same_answer_as_for_no_business(app, places, name):  # noqa: F811
    client = sign_in(app, name)

    for rule in list_routes(app):
        for business_id in (places["one"], 999, 2**31, 2**80):
            response = open_route(app, client, rule, business_id)
            assert response.status_code == 404, rule
            assert response.json == NOT_FOUND


@pytest.mark.parametrize("name", ["owner", "manager"])
def test_owners_and_managers_see_opportunities(app, places, name):  # noqa: F811
    client = sign_in(app, name)
    path = f"{ROUTES}{places['one']}/opportunities"
    response = client.get(path)

    assert response.status_code == 200
    assert response.json["business"]["role"] == name
    assert response.headers["Cache-Control"] == "private, no-store"
    # An opportunity that does not exist looks like a wrong business.
    assert client.get(f"{path}/{GUESS}").json == NOT_FOUND


def test_every_role_against_every_business_route(app, places):  # noqa: F811
    for name, business, role in (
        ("owner", "one", "owner"),
        ("manager", "one", "manager"),
        ("staff", "one", "staff"),
    ):
        client = sign_in(app, name)

        for rule in list_routes(app):
            permission = permission_of(app.view_functions[rule.endpoint])
            is_allowed = permission in list_permissions(role)
            response = open_route(app, client, rule, places[business])

            if not is_allowed:
                assert response.json == NOT_FOUND, rule
            elif "GET" in rule.methods and not (
                {"need_id", "offer_id"} & rule.arguments
            ):
                assert response.status_code == 200, rule
            elif "GET" not in rule.methods:
                # It gets as far as the missing body.
                assert response.status_code == 400, rule


def test_signed_out(app, places):  # noqa: F811
    for rule in list_routes(app):
        response = open_route(app, app.test_client(), rule, places["one"])
        assert response.status_code == 401

    assert app.test_client().get("/api/v1/me/businesses").status_code == 401


def test_a_member_of_two_businesses_has_a_role_in_each(app, places):  # noqa: F811
    client = sign_in(app, "both")
    shown = client.get("/api/v1/me/businesses").json["businesses"]

    assert [(item["name"], item["role"]) for item in shown] == [
        ("Far", "staff"), ("One", "owner")
    ]
    assert [item["permissions"] for item in shown] == [
        ["redeem_offers"],
        [
            "edit_catalog",
            "manage_offers",
            "manage_team",
            "redeem_offers",
            "see_opportunities",
        ],
    ]
    paths = {
        name: f"{ROUTES}{places[name]}/opportunities" for name in places
    }
    assert client.get(paths["one"]).status_code == 200
    # Owner of one business is nothing in the others.
    assert client.get(paths["far"]).status_code == 404
    assert client.get(paths["two"]).status_code == 404


def test_a_removed_member_loses_access_at_once(app, places):  # noqa: F811
    client = sign_in(app, "owner")
    path = f"{ROUTES}{places['one']}/opportunities"
    assert client.get(path).status_code == 200

    remove_member(places["one"], "owner@demo.invalid")
    assert client.get(path).status_code == 404
    assert client.get("/api/v1/me/businesses").json == {"businesses": []}


def test_a_new_role_counts_at_once(app, places):  # noqa: F811
    client = sign_in(app, "owner")
    assert not add_member(places["one"], "OWNER@demo.invalid ", Role.STAFF)

    path = f"{ROUTES}{places['one']}/opportunities"
    assert client.get(path).status_code == 404


def test_the_browser_can_not_choose_a_role_or_a_business(app, places):  # noqa: F811
    client = sign_in(app, "staff")
    path = f"{ROUTES}{places['one']}/opportunities"

    assert client.get(
        f"{path}?role=owner&business_id={places['two']}",
        json={"role": "owner"},
        headers={"X-Role": "owner", "X-User-Id": "1"},
    ).status_code == 404

    client = sign_in(app, "owner")
    response = client.get(f"{path}?business_id={places['two']}")
    assert response.json["business"]["id"] == places["one"]


def test_a_closed_business_can_not_be_opened(app, places):  # noqa: F811
    db.session.get(Business, places["one"]).status = "closed"
    db.session.commit()
    client = sign_in(app, "owner")

    path = f"{ROUTES}{places['one']}/opportunities"
    assert client.get(path).status_code == 404
    assert client.get("/api/v1/me/businesses").json == {"businesses": []}


def test_a_route_without_a_permission_is_denied(app, places, monkeypatch):  # noqa: F811
    endpoint = "businesses_api.show_opportunities"
    monkeypatch.setitem(
        app.view_functions, endpoint, lambda business_id: "open"
    )
    client = sign_in(app, "owner")

    path = f"{ROUTES}{places['one']}/opportunities"
    assert client.get(path).status_code == 404


def test_a_mark_does_not_change_the_view():
    def view():
        return "seen"

    assert requires(Permission.SEE_OPPORTUNITIES)(view)() == "seen"
