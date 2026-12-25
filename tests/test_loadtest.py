"""The load test: who takes part, and how its numbers are read."""

import json

import pytest

from app import create_app
from app.extensions import db
from app.models import LimitedOffer, OfferClaim
from app.services.demo_service import (
    add_demo_community,
    add_demo_people,
    mark_database_as_demo,
)
from loadtest import prepare
from loadtest.__main__ import read_stats, read_summary, summarize
from tests.conftest import TestConfig


class DemoConfig(TestConfig):
    ENVIRONMENT = "demo"
    DEMO_SIGN_IN = True


@pytest.fixture()
def demo(database):
    app = create_app(DemoConfig)

    with app.app_context():
        mark_database_as_demo()
        yield app
        db.session.remove()
        db.session.execute(db.text("TRUNCATE deployment_mark"))
        db.session.commit()
        db.engine.dispose()


def test_everybody_who_takes_part_can_do_it(demo, capsys, monkeypatch):
    monkeypatch.setattr(prepare, "PEOPLE", 4)
    add_demo_people()
    add_demo_community()
    prepare.main("tiny")
    who = json.loads(capsys.readouterr().out)
    browser = demo.test_client(use_cookies=False)

    def ask(person, path, data=None):
        answer = browser.open(
            f"/api/v1/{path}",
            method="GET" if data is None else "POST",
            headers={"Cookie": person["cookie"]},
            json=data,
        )
        assert answer.status_code < 300, (path, answer.text)

        return answer.json

    assert len(who["owners"]) == len(who["guests"]) == 4

    for owner in who["owners"]:
        shop = f"businesses/{owner['business']}"
        assert ask(owner, f"{shop}/opportunities")["opportunities"]
        ask(owner, f"{shop}/opportunities/{owner['need']}")

        for page in ("offers", "catalog", "members"):
            ask(owner, f"{shop}/{page}")

    for guest in who["guests"]:
        ask(
            guest,
            f"me/offers/{guest['offer']}/claims",
            {"request_id": "5f0c0c8e-6f5b-4a37-9d6c-0f6f0c9a5b11"},
        )
        assert ask(guest, "me/offers")["offers"]
        assert ask(guest, "me/messages")["messages"]

    assert db.session.query(OfferClaim).count() == 4
    assert db.session.query(LimitedOffer).count() > 0


def test_only_a_demo_is_filled(app):
    with app.app_context(), pytest.raises(SystemExit, match="only for"):
        prepare.main("tiny")


@pytest.mark.parametrize(
    ("name", "memory", "expected"),
    (
        ("instead-load-web-1", "101.5MiB / 512MiB", ("web", 12.5, 101.5)),
        ("instead-load-postgres-1", "1GiB / 2GiB", ("postgres", 12.5, 1024)),
        ("instead-load-k6-run-3f", "512KiB / 1GiB", ("k6", 12.5, 0.5)),
        # The person's own containers are nobody's business.
        ("instead-dev-postgres-1", "1GiB / 2GiB", (None, 0, 0)),
    ),
)
def test_the_use_of_a_container(name, memory, expected):
    line = {"Name": name, "CPUPerc": "12.50%", "MemUsage": memory}

    assert read_stats(line) == expected


def summary_of(count, p95, failed=0):
    return {
        "count": count, "avg": 1, "p(50)": 1, "p(95)": p95, "p(99)": 3,
        "max": 4,
    }, {"rate": failed}


def test_only_the_measured_part_counts():
    metrics = {}

    for tags, count in (("phase:measured", 60), ("phase:measured,part:x", 30)):
        times, failed = summary_of(count, 2, 0.5)
        metrics[f"http_req_duration{{{tags}}}"] = {"values": times}
        metrics[f"http_req_failed{{{tags}}}"] = {"values": failed}

    # It has the warm-up in it.
    metrics["http_req_duration"] = {"values": summary_of(99, 9)[0]}
    found = read_summary(metrics, 30)

    assert set(found) == {"all", "x"}
    assert found["all"]["per_second"] == 2
    assert found["x"]["failed_percent"] == 50


def test_the_middle_round_counts_and_the_worst_is_shown():
    def round_of(p95, failed):
        page = {
            "per_second": 10, "p50_ms": 1, "p95_ms": p95, "p99_ms": 9,
            "failed_percent": failed,
        }

        return {
            "people": 20,
            "pages": dict.fromkeys(("all", "portal", "people"), page),
        }

    rows = summarize([round_of(10, 0), round_of(90, 2), round_of(20, 0)])

    assert [row["part"] for row in rows] == ["all", "portal", "people"]
    assert rows[0]["p95_ms"] == 20
    assert rows[0]["worst_p95_ms"] == 90
    assert rows[0]["failed_percent"] == 2
