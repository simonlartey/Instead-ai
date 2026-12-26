"""The page to ask for a business, and the one where an admin checks."""

from tests.test_business_access import sign_in
from tests.test_business_requests import (  # noqa: F401
    ada,
    claim,
    number_of,
    register,
    town,
)
from tests.test_request_review import admin, confirm  # noqa: F401


ASK = "/register-business"
CHECK = "/admin/businesses"


def test_everybody_signed_in_can_ask(app, ada, town):
    page = ada.get(ASK).text

    assert ">Town</option>" in page
    # Ada is an invented person, so real areas are not for them.
    assert "Real town" not in page
    assert ASK in ada.get("/dashboard").text
    assert app.test_client().get(ASK).status_code == 302


def test_only_admins_find_the_other_page(app, ada, admin, town):
    assert ada.get(CHECK).status_code == 404
    assert app.test_client().get(CHECK).status_code == 302
    assert CHECK not in ada.get("/dashboard").text
    assert CHECK in admin.get("/dashboard").text
    assert "Nothing waits for you." in admin.get(CHECK).text


def test_the_admin_sees_what_can_be_done(ada, admin, town):
    number = number_of(
        register(ada, town["area"], message="<b>Call</b> 555 0100")
    )
    response = admin.get(CHECK)

    assert response.headers["Cache-Control"] == "private, no-store"
    assert "ada@demo.invalid" in response.text
    assert "&lt;b&gt;Call&lt;/b&gt; 555 0100" in response.text
    assert "Make a code" in response.text
    assert "Approve as owner" not in response.text

    confirm(ada, admin, number)
    page = admin.get(CHECK).text
    assert "Approve as owner" in page
    assert 'name="latitude"' in page
    assert "Make a code" not in page


def test_an_admin_only_reads_their_own(app, admin, town):
    number_of(claim(admin, town["free"]))

    assert "This is your own request" in admin.get(CHECK).text
    assert "<form" not in admin.get(CHECK).text
    assert "Make a code" in sign_in(app, "second").get(CHECK).text
