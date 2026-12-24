"""Python's side of the contract that the Go service also checks."""

import json
from datetime import datetime
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy import CheckConstraint, select

from app.demand.choices import (
    BUDGET_LABELS,
    CURRENCY,
    Category,
    Need,
    TimeWindow,
)
from app.demand.events import SCHEMA_VERSION
from app.demand.models import EventSource, EventType, Outcome
from app.extensions import db
from app.models import DemandEvent
from tests.test_demand_api import area, ask, share  # noqa: F401


CONTRACT = Path(__file__).parents[1] / "services/events/contract"
SCHEMA = json.loads((CONTRACT / "demand-event.schema.json").read_text())
EXAMPLES = json.loads((CONTRACT / "examples.json").read_text())

formats = FormatChecker(formats=())


@formats.checks("date-time", raises=ValueError)
def is_date_time(value):
    return not isinstance(value, str) or bool(datetime.fromisoformat(value))


VALIDATOR = Draft202012Validator(SCHEMA, format_checker=formats)


def fits(event):
    return VALIDATOR.is_valid(event)


def change(changes):
    event = {**EXAMPLES["valid_event"], **changes}

    return {
        name: value for name, value in event.items() if value != "(missing)"
    }


def test_the_contract_is_a_valid_schema():
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("name", EXAMPLES["valid"])
def test_valid_examples_fit(name):
    assert fits(change(EXAMPLES["valid"][name]))


@pytest.mark.parametrize("name", EXAMPLES["invalid"])
def test_invalid_examples_do_not_fit(name):
    assert not fits(change(EXAMPLES["invalid"][name]))


def test_the_contract_has_the_values_of_the_app():
    fields = SCHEMA["properties"]

    assert fields["schema_version"]["const"] == SCHEMA_VERSION
    assert fields["currency"]["const"] == CURRENCY

    for field, values in (
        ("event_type", EventType),
        ("source", EventSource),
        ("category", Category),
        ("budget_cents", (None, *BUDGET_LABELS)),
        ("time_window", (None, *TimeWindow)),
        ("outcome", (None, *Outcome)),
    ):
        assert fields[field]["enum"] == list(values), field

    assert fields["needs"]["items"]["enum"] == list(Need)


def test_the_contract_has_the_columns_of_the_table():
    # The database sets these itself.
    own = {"is_synthetic", "received_at"}

    assert set(SCHEMA["required"]) == set(SCHEMA["properties"])
    assert set(SCHEMA["properties"]) == (
        set(DemandEvent.__table__.columns.keys()) - own
    )
    assert any(
        "search_completed" in str(check.sqltext)
        for check in DemandEvent.__table__.constraints
        if isinstance(check, CheckConstraint)
    )


def test_an_event_that_flask_saves_fits(
    app, signed_in_client, area, share  # noqa: F811
):
    share(True)
    ask(signed_in_client, area)

    with app.app_context():
        event = db.session.scalars(select(DemandEvent)).one()
        sent = {
            name: getattr(event, name) for name in SCHEMA["properties"]
        }

    sent["id"] = str(sent["id"])
    sent["occurred_at"] = "2026-12-24T18:30:00Z"

    assert fits(sent)
