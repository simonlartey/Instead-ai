"""How owners and managers change their own catalog."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.businesses import catalog
from app.businesses.members import remove_member
from app.extensions import db
from app.models import (
    Business,
    BusinessChange,
    BusinessLocation,
    CatalogOffering,
    User,
)
from tests.catalog_helpers import CENTER, make_offer
from tests.test_business_access import NOT_FOUND, ROUTES, sign_in
from tests.test_business_members import places  # noqa: F401


MEAL = {
    "category": "meals",
    "price_cents": 900,
    "needs_met": ["wifi"],
    "needs_not_met": ["delivery"],
    "availability": "available",
}


@pytest.fixture()
def shops(places):  # noqa: F811
    """Give each business a location. Return their IDs by name."""

    ids = {}

    for name, business_id in places.items():
        location = BusinessLocation(
            business_id=business_id, is_synthetic=True, **CENTER
        )
        db.session.add(location)
        db.session.flush()
        ids[name] = location.id

    db.session.commit()

    return ids


@pytest.fixture()
def owner(app, shops):
    return sign_in(app, "owner")


@pytest.fixture()
def path(places):  # noqa: F811
    return f"{ROUTES}{places['one']}/catalog"


@pytest.fixture()
def add(owner, path, shops):
    def add_offer(**values):
        return owner.post(
            f"{path}/offers",
            json={
                **MEAL,
                "location_id": shops["one"],
                "request_id": str(uuid4()),
                **values,
            },
        )

    return add_offer


def read_changes():
    return list(
        db.session.scalars(
            db.select(BusinessChange).order_by(BusinessChange.id)
        )
    )


def count_offers():
    return db.session.scalar(
        db.select(db.func.count()).select_from(CatalogOffering)
    )


def test_an_offer_from_start_to_end(owner, path, add, shops):
    response = add()
    offer = response.json["offer"]

    assert response.status_code == 201
    assert offer.items() >= {**MEAL, "version": 1, "is_known": True}.items()
    assert response.headers["Cache-Control"] == "private, no-store"

    changed = {**MEAL, "price_cents": None, "version": 1}
    offer_path = f"{path}/offers/{offer['id']}"
    response = owner.put(offer_path, json=changed)
    assert response.status_code == 200
    assert response.json["offer"]["price_cents"] is None
    assert response.json["offer"]["version"] == 2

    shown = owner.get(path).json
    assert [item["id"] for item in shown["locations"]] == [shops["one"]]
    assert shown["locations"][0]["offers"] == [response.json["offer"]]

    assert owner.delete(f"{offer_path}?version=2").status_code == 204
    assert owner.get(path).json["locations"][0]["offers"] == []

    # Each change is written down, with the person.
    changes = read_changes()
    user_id = db.session.scalar(
        db.select(User.id).filter_by(email="owner@demo.invalid")
    )
    assert [item.action for item in changes] == [
        "offer_added", "offer_changed", "offer_deleted"
    ]
    assert {item.user_id for item in changes} == {user_id}
    assert changes[1].before["price_cents"] == 900
    assert changes[1].after["price_cents"] is None
    assert changes[2].after is None


def test_saving_the_same_values_confirms_them(owner, path, shops):
    offer = make_offer(
        shops["one"], is_synthetic=True, source="simulator", age=200
    )
    db.session.add(offer)
    db.session.commit()
    [shown] = owner.get(path).json["locations"][0]["offers"]
    assert not shown["is_known"]

    response = owner.put(f"{path}/offers/{shown['id']}", json=shown)
    assert response.json["offer"]["is_known"]
    db.session.refresh(offer)
    assert offer.source == "owner"


def test_the_same_request_adds_one_offer(add):
    request_id = str(uuid4())
    first = add(request_id=request_id)
    again = add(request_id=request_id)

    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json == again.json
    assert count_offers() == len(read_changes()) == 1

    # The same ID for something else is a mistake.
    assert add(request_id=request_id, price_cents=5).status_code == 409
    assert count_offers() == 1


def test_a_request_id_belongs_to_one_business(app, add, places, shops):  # noqa: F811
    request_id = str(uuid4())
    assert add(request_id=request_id).status_code == 201

    response = sign_in(app, "rival").post(
        f"{ROUTES}{places['two']}/catalog/offers",
        json={**MEAL, "location_id": shops["two"], "request_id": request_id},
    )
    assert response.status_code == 201
    assert response.json["offer"]["location_id"] == shops["two"]


def test_a_repeat_after_deleting_adds_nothing(owner, path, add):
    request_id = str(uuid4())
    offer = add(request_id=request_id).json["offer"]
    owner.delete(f"{path}/offers/{offer['id']}?version=1")

    assert add(request_id=request_id).status_code == 409
    assert count_offers() == 0


def test_an_old_version_changes_nothing(owner, path, add):
    offer_path = f"{path}/offers/{add().json['offer']['id']}"
    owner.put(offer_path, json={**MEAL, "price_cents": 1, "version": 1})

    for response in (
        owner.put(offer_path, json={**MEAL, "price_cents": 2, "version": 1}),
        owner.delete(f"{offer_path}?version=1"),
    ):
        assert response.status_code == 409
        assert response.json["error"]["code"] == "conflict"

    [offer] = owner.get(path).json["locations"][0]["offers"]
    assert offer["price_cents"] == 1
    assert len(read_changes()) == 2


@pytest.mark.parametrize(
    "values",
    [
        {"category": "yachts"},
        {"category": None},
        {"price_cents": -1},
        {"price_cents": 10_000_001},
        {"price_cents": 9.5},
        {"price_cents": True},
        {"needs_met": "wifi"},
        {"needs_met": ["sauna"]},
        {"needs_met": [["wifi"]]},
        {"needs_met": ["delivery"]},
        {"availability": "maybe"},
        {"location_id": "1"},
        {"location_id": 2**31},
        {"request_id": "1"},
        {"request_id": None},
    ],
)
def test_what_is_not_a_valid_offer(add, values):
    response = add(**values)

    assert response.status_code == 400
    assert response.json["error"]["code"] == "invalid_catalog"
    assert count_offers() == 0


@pytest.mark.parametrize("name", [*MEAL, "version"])
def test_a_forgotten_field_is_not_unknown(owner, path, add, name):
    offer = add().json["offer"]
    data = {**MEAL, "version": 1}
    del data[name]

    response = owner.put(f"{path}/offers/{offer['id']}", json=data)
    assert response.status_code == 400
    assert owner.get(path).json["locations"][0]["offers"] == [offer]


@pytest.mark.parametrize("data", [b"", b"[]", b"null", b"{", b'"x"'])
def test_a_body_that_is_no_object(owner, path, shops, data):
    response = owner.post(
        f"{path}/offers", data=data, content_type="application/json"
    )
    assert response.status_code == 400


def test_a_form_of_another_site_changes_nothing(owner, path, shops):
    """A form can't send JSON without asking first."""

    response = owner.post(
        f"{path}/offers",
        data=json.dumps(
            {
                **MEAL,
                "location_id": shops["one"],
                "request_id": str(uuid4()),
            }
        ),
        content_type="text/plain",
    )
    assert response.status_code == 400
    assert count_offers() == 0


def test_a_location_has_a_largest_number_of_offers(add, monkeypatch):
    monkeypatch.setattr(catalog, "MAX_OFFERS", 1)

    assert add().status_code == 201
    assert add().status_code == 409
    assert count_offers() == 1


def test_ids_of_another_business_find_nothing(app, owner, path, add, places, shops):  # noqa: F811, E501
    """Not in the own business, and not with the own path."""

    offer = add().json["offer"]
    rival = sign_in(app, "rival")

    for business in ("one", "two"):
        base = f"{ROUTES}{places[business]}/catalog"

        for response in (
            rival.put(
                f"{base}/offers/{offer['id']}", json={**MEAL, "version": 1}
            ),
            rival.delete(f"{base}/offers/{offer['id']}?version=1"),
            rival.post(
                f"{base}/offers",
                json={
                    **MEAL,
                    "location_id": shops["one"],
                    "request_id": str(uuid4()),
                },
            ),
        ):
            assert response.status_code == 404
            assert response.json == NOT_FOUND

    assert owner.get(path).json["locations"][0]["offers"] == [offer]
    assert len(read_changes()) == 1
    shown = rival.get(f"{ROUTES}{places['two']}/catalog").json["locations"]
    assert [item["id"] for item in shown] == [shops["two"]]
    assert shown[0]["offers"] == []


@pytest.mark.parametrize("name", ["staff", "nobody"])
def test_others_change_nothing(app, path, shops, name):
    client = sign_in(app, name)
    body = {
        **MEAL, "location_id": shops["one"], "request_id": str(uuid4())
    }

    assert client.get(path).json == NOT_FOUND
    assert client.post(f"{path}/offers", json=body).json == NOT_FOUND
    assert app.test_client().post(
        f"{path}/offers", json=body
    ).status_code == 401
    assert count_offers() == 0


def test_a_removed_owner_changes_nothing(add, places):  # noqa: F811
    remove_member(places["one"], "owner@demo.invalid")

    assert add().status_code == 404
    assert count_offers() == 0


def test_a_business_that_closes_during_a_change(add, monkeypatch):
    """The access check has passed, and then it closes."""

    lock = catalog._lock

    def close_first(business):
        with db.engine.begin() as connection:
            connection.execute(
                db.update(Business)
                .where(Business.id == business.id)
                .values(status="closed")
            )

        lock(business)

    monkeypatch.setattr(catalog, "_lock", close_first)
    assert add().status_code == 404
    assert count_offers() == 0


def test_a_failure_leaves_nothing_behind(add, monkeypatch):
    """The offer and its record are saved together or not at all."""

    def fail(*args, **values):
        raise RuntimeError

    monkeypatch.setattr(catalog, "_record", fail)

    with pytest.raises(RuntimeError):
        add()

    # The app does this at the end of a request.
    db.session.rollback()
    assert count_offers() == 0


def test_the_database_refuses_a_request_twice(places):  # noqa: F811
    request_id = uuid4()

    for _ in range(2):
        db.session.add(
            BusinessChange(
                business_id=places["one"],
                action="offer_added",
                subject_id=1,
                request_id=request_id,
            )
        )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def at_once(app, count, send):
    """Let several signed-in clients send at the same moment."""

    clients = [sign_in(app, "owner") for _ in range(count)]
    barrier = Barrier(count)

    def run(index):
        barrier.wait()

        return send(clients[index], index)

    with ThreadPoolExecutor(count) as pool:
        return list(pool.map(run, range(count)))


def test_the_same_request_at_the_same_time(app, path, shops):
    body = {**MEAL, "location_id": shops["one"], "request_id": str(uuid4())}
    responses = at_once(
        app, 8, lambda client, _: client.post(f"{path}/offers", json=body)
    )

    assert sorted(item.status_code for item in responses) == [200] * 7 + [201]
    assert len({item.json["offer"]["id"] for item in responses}) == 1
    assert count_offers() == len(read_changes()) == 1


def test_changes_at_the_same_time_do_not_replace_each_other(app, path, add):
    offer_path = f"{path}/offers/{add().json['offer']['id']}"
    responses = at_once(
        app,
        8,
        lambda client, index: client.put(
            offer_path, json={**MEAL, "price_cents": index, "version": 1}
        ),
    )

    assert sorted(item.status_code for item in responses) == [200] + [409] * 7
    [won] = [item.json for item in responses if item.status_code == 200]
    [offer] = db.session.scalars(db.select(CatalogOffering)).all()
    assert (offer.version, offer.price_cents) == (
        2, won["offer"]["price_cents"]
    )
    assert len(read_changes()) == 2


def test_the_largest_number_holds_at_the_same_time(
    app, path, shops, monkeypatch
):
    monkeypatch.setattr(catalog, "MAX_OFFERS", 3)
    responses = at_once(
        app,
        8,
        lambda client, _: client.post(
            f"{path}/offers",
            json={
                **MEAL,
                "location_id": shops["one"],
                "request_id": str(uuid4()),
            },
        ),
    )

    assert sorted(item.status_code for item in responses) == (
        [201] * 3 + [409] * 5
    )
    assert count_offers() == 3
