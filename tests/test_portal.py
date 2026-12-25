"""The page of the portal, and who can open it."""

import pytest

from app.extensions import db
from app.models import Business
from tests.test_business_access import sign_in
from tests.test_business_members import places  # noqa: F401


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
        ("owner", 200), ("manager", 200), ("staff", 404), ("nobody", 404)
    ):
        response = sign_in(app, name).get(path)
        assert response.status_code == status, name

    response = sign_in(app, "owner").get(path)
    assert response.text == "the portal"
    assert response.headers["Cache-Control"] == "private, no-cache"


def test_a_closed_business_opens_nothing(app, places, built):  # noqa: F811
    client = sign_in(app, "owner")
    db.session.get(Business, places["one"]).status = "closed"
    db.session.commit()

    assert client.get("/business").status_code == 404


def test_the_app_runs_without_a_built_portal(
    app, places, tmp_path, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(app, "static_folder", str(tmp_path))
    response = sign_in(app, "owner").get("/business")

    assert response.status_code == 503
    assert "not built yet" in response.text
