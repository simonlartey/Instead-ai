import pytest
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.extensions import db
from app.models import DeploymentMark, User
from app.services.auth_service import create_or_link_google_user
from app.services.demo_service import DEMO_PEOPLE
from tests.conftest import TestConfig


def build(environment, turned_on=True, marked=False):
    class DemoConfig(TestConfig):
        ENVIRONMENT = environment
        DEMO_SIGN_IN = turned_on
        SECRET_KEY = "a-long-random-value"
        DEMAND_CODE_KEY = "another-long-random-value"

    app = create_app(DemoConfig)

    if marked:
        with app.app_context():
            db.session.add(DeploymentMark())
            db.session.commit()

    return app


@pytest.fixture()
def demo_app(database):
    app = build("development")
    result = app.test_cli_runner().invoke(args=["demo", "seed"])
    assert result.output.startswith("Demo people added: 4.\n")

    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def find_id(app, email):
    with app.app_context():
        return db.session.scalar(db.select(User.id).filter_by(email=email))


def add_real_user(app, **values):
    with app.app_context():
        user = User(
            email="real@example.com",
            display_name="Real Person",
            **values,
        )
        db.session.add(user)
        db.session.commit()

        return user.id


@pytest.mark.parametrize(
    ("environment", "turned_on"),
    (
        (None, True),
        ("test", True),
        ("production", True),
        ("development", False),
        ("demo", False),
    ),
)
def test_demo_sign_in_does_not_exist_elsewhere(
    database,
    environment,
    turned_on,
):
    app = build(environment, turned_on, marked=environment == "demo")
    client = app.test_client()

    assert client.post("/demo/sign-in").status_code == 404
    assert b"invented person" not in client.get("/login").data


def test_someone_can_sign_in_as_an_invented_person(demo_app):
    client = demo_app.test_client()
    page = client.get("/login").get_data(as_text=True)

    for _, name in DEMO_PEOPLE:
        assert f"Continue as {name}" in page

    assert "Continue with Google" in page

    with client.session_transaction() as session:
        session["left_over"] = "from before"

    person_id = find_id(demo_app, DEMO_PEOPLE[0][0])
    response = client.post("/demo/sign-in", data={"person": person_id})

    # Where people of a business start is in test_workspaces.py.
    assert response.headers["Location"] in ("/dashboard", "/business")
    assert DEMO_PEOPLE[0][1] in client.get("/dashboard").text

    with client.session_transaction() as session:
        assert dict(session) == {"user_id": person_id}


def test_a_real_account_can_not_be_opened(demo_app):
    real_id = add_real_user(demo_app)
    client = demo_app.test_client()

    for person in (real_id, f" {real_id}", "real@example.com", "", "-1", "9" * 40):
        response = client.post("/demo/sign-in", data={"person": person})

        assert response.status_code == 404

    with client.session_transaction() as session:
        assert "user_id" not in session

    assert "Real Person" not in client.get("/login").text


def test_demo_sign_in_needs_a_post_and_is_limited(demo_app):
    client = demo_app.test_client()

    assert client.get("/demo/sign-in").status_code == 405

    codes = [client.post("/demo/sign-in").status_code for _ in range(11)]

    assert codes == [404] * 10 + [429]


def test_seeding_again_adds_nobody(demo_app):
    result = demo_app.test_cli_runner().invoke(args=["demo", "seed"])

    assert result.output == (
        "Demo people added: 0.\nDemo businesses added: 0.\n"
        "Demo members added: 0.\n"
    )


@pytest.mark.parametrize("environment", (None, "test", "production"))
def test_seeding_is_refused_elsewhere(database, environment):
    app = build(environment)
    result = app.test_cli_runner().invoke(args=["demo", "seed"])

    assert result.exit_code != 0
    assert "Set APP_ENV" in result.output


def test_seeding_never_takes_over_a_real_account(database):
    app = build("development")
    with app.app_context():
        db.session.add(
            User(email=DEMO_PEOPLE[0][0], display_name="Real Person")
        )
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["demo", "seed"])

    assert result.exit_code != 0
    with app.app_context():
        assert not db.session.scalar(db.select(User.is_synthetic))


def test_google_can_not_be_linked_to_an_invented_person(demo_app):
    with demo_app.app_context():
        with pytest.raises(ValueError, match="not available"):
            create_or_link_google_user(
                google_sub="google-1",
                email=DEMO_PEOPLE[0][0],
                email_verified=True,
                display_name="Someone",
                avatar_url=None,
            )

        db.session.add(
            User(
                email="other@demo.invalid",
                display_name="Other",
                google_sub="google-2",
                is_synthetic=True,
            )
        )
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_google_sign_in_is_off_in_the_demo(database):
    app = build("demo", marked=True)
    runner = app.test_cli_runner()
    assert runner.invoke(args=["demo", "seed"]).exit_code == 0

    client = app.test_client()
    page = client.get("/login").text

    assert "Continue as Ada Example" in page
    assert "Google" not in page
    assert client.get("/login/google").status_code == 404
