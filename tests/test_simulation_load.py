"""The invented towns in a database."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import delete, func, select

from app.catalog.facts import (
    Answer,
    fits_budget,
    is_available,
    meets_need,
)
from app.catalog.hours import load_hours
from app.catalog.search import find_offers
from app.demand.handling import handle_event
from app.demand.totals import close_old_days, find_wrong_totals
from app.extensions import db
from app.gaps.supply import Cover, Wish, check_supply
from app.models import (
    Community,
    ConsumerRequest,
    DemandEvent,
    DemandTotal,
    NeedPhrase,
    OutboxEntry,
    PersonCode,
    User,
)
from simulation import __main__ as commands, load
from simulation.files import DataError, count, make_files, read_world
from simulation.generate import generate
from simulation.load import TownError, load_towns, remove_towns
from simulation.profiles import PROFILES, Profile
from simulation.stories import CASES, NEARBY_METERS, TOWNS, Truth
from tests.catalog_helpers import add_location, add_offer
from tests.demand_helpers import add_demand
from tests.test_demand_api import add_community


@pytest.fixture(scope="module")
def tiny():
    return generate("tiny", 1)


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


def count_rows():
    return {
        table.name: db.session.scalar(select(func.count()).select_from(table))
        for table in db.metadata.sorted_tables
    }


def handle(world, limit=None):
    """Count the events as they arrive, also twice, as the worker does."""

    for item in world.arrivals[:limit]:
        if "event" in item:
            handle_event(UUID(item["event"]["id"]), "test")


# Is each answer true? This looks only at the catalog.


def judge(case, community):
    """Compare a need with every offer, one weekday at a time."""

    offers = find_offers(
        community.id,
        case.category,
        latitude=community.latitude,
        longitude=community.longitude,
        within_meters=community.radius_km * 1000,
    )
    hours = load_hours({found.location.id for found in offers})
    monday = date(2027, 3, 1)

    def fit(found, weekday):
        facts = [is_available(found.offer)]
        facts += [meets_need(found.offer, need) for need in case.needs]

        if case.budget_cents is not None:
            facts.append(fits_budget(found.offer, case.budget_cents))

        if case.time_window is not None:
            facts.append(
                hours[found.location.id].is_open(
                    monday + timedelta(days=weekday), case.time_window
                )
            )

        answers = {fact.answer for fact in facts}

        for answer in (Answer.NO, Answer.UNKNOWN):
            if answer in answers:
                return answer

        return Answer.YES

    nearby = [
        found for found in offers if found.distance_meters <= NEARBY_METERS
    ]
    covered = [
        any(fit(found, day) == Answer.YES for found in nearby)
        for day in case.days
    ]
    everything = {fit(found, day) for found in offers for day in case.days}

    if all(covered):
        return Truth.NO_GAP

    if any(covered) or Answer.YES in everything:
        return Truth.PARTIAL

    # An empty catalog says nothing.
    if Answer.UNKNOWN in everything or not offers:
        return Truth.UNKNOWN

    return Truth.GAP


COVERS = {
    Truth.NO_GAP: {Cover.FULL},
    Truth.PARTIAL: {Cover.SOME_DAYS, Cover.FAR_AWAY},
    Truth.GAP: {Cover.NONE},
    Truth.UNKNOWN: {Cover.UNKNOWN},
}


def test_the_catalog_agrees_with_every_answer(context, tiny):
    load_towns(tiny[0])

    for case in CASES:
        community = db.session.scalar(
            select(Community).filter_by(name=TOWNS[case.town].name)
        )
        assert judge(case, community) == case.truth, case.id

        # The app has a rule of its own, and has to agree.
        supply = check_supply(
            community,
            Wish(
                case.category,
                case.days,
                case.time_window,
                case.budget_cents,
                case.needs,
            ),
        )
        assert supply.cover in COVERS[case.truth], case.id


def test_loading_does_not_know_the_answers():
    source = Path(load.__file__).read_text("utf-8")

    assert "evaluation" not in source
    assert source.count("answers") == 1
    assert "This never reads the answers." in source


# Loading


def test_changed_files_are_refused(tmp_path):
    make_files("tiny", 1, tmp_path)
    world, manifest = read_world(tmp_path / "world")
    assert count(world) == manifest["counts"]

    phrases = tmp_path / "world" / "phrases.jsonl"
    phrases.write_text(phrases.read_text("utf-8") + "\n", "utf-8")
    with pytest.raises(DataError, match="changed"):
        read_world(tmp_path / "world")

    with pytest.raises(DataError, match="does not hold"):
        read_world(tmp_path / "answers")


def test_events_arrive_like_real_ones(context, tiny):
    world, answers = tiny
    result = load_towns(world)
    stopped = set(answers.notes["stopped_sharing"])

    assert result.events == db.session.scalar(
        select(func.count(OutboxEntry.event_id)).where(
            OutboxEntry.sent_at.is_(None)
        )
    )
    assert result.phrases == db.session.scalar(
        select(func.count(NeedPhrase.event_id))
    )
    assert 0 < result.events < len(answers.events)
    assert stopped
    assert not db.session.scalar(
        select(func.count(PersonCode.code)).where(
            PersonCode.code.in_(stopped)
        )
    )
    assert set(db.session.scalars(select(DemandEvent.source))) == {
        "simulator"
    }

    handle(world)
    expected, wrong = find_wrong_totals()
    assert expected > 50
    assert not wrong

    # One person who repeats a search counts once.
    community = db.session.scalar(
        select(Community).filter_by(name=TOWNS["fennimoor"].name)
    )
    day = func.date(
        func.timezone(community.time_zone, DemandEvent.occurred_at)
    )
    busiest, events, people = db.session.execute(
        select(
            day,
            func.count(),
            func.count(DemandEvent.person_code.distinct()),
        )
        .where(
            DemandEvent.community_id == community.id,
            DemandEvent.category == "shopping",
            DemandEvent.event_type == "search_completed",
        )
        .group_by(day)
        .order_by(func.count().desc())
        .limit(1)
    ).one()

    assert events >= 12 > people
    assert (
        db.session.scalar(
            select(DemandTotal.people).filter_by(
                community_id=community.id,
                day=busiest,
                category="shopping",
                signal="searched",
            )
        )
        == people
    )


@pytest.mark.parametrize(
    "now",
    (
        datetime(2027, 1, 3, 17, tzinfo=timezone.utc),
        # Just after midnight in the towns, and just before.
        datetime(2027, 6, 7, 4, 1, tzinfo=timezone.utc),
        datetime(2027, 6, 7, 3, 59, tzinfo=timezone.utc),
        # The clocks changed in between.
        datetime(2026, 11, 5, 12, tzinfo=timezone.utc),
    ),
)
def test_weekdays_stay_and_nothing_is_in_the_future(context, tiny, now):
    world, _ = tiny
    load_towns(world, now)
    planned = {
        UUID(item["event"]["id"]): datetime.fromisoformat(
            item["event"]["occurred_at"]
        )
        for item in world.arrivals
        if "event" in item
    }
    zone = "America/New_York"
    rows = db.session.execute(
        select(
            DemandEvent.id,
            func.timezone(zone, DemandEvent.occurred_at),
            DemandEvent.occurred_at,
            DemandEvent.received_at,
        )
    ).all()

    assert rows
    for event_id, local, occurred_at, received_at in rows:
        assert local.weekday() == planned[event_id].weekday()
        assert occurred_at <= received_at < now
        # The worker would keep each of them for at least another day.
        assert now - occurred_at < timedelta(days=29)


def test_loading_again_changes_nothing(context, tiny):
    load_towns(tiny[0])
    before = count_rows()

    assert load_towns(tiny[0]) is None
    assert count_rows() == before


def test_older_days_are_loaded_as_totals(context, monkeypatch):
    monkeypatch.setitem(PROFILES, "tiny", Profile(6_000, 6, 1, 1, 5))
    world, _ = generate("tiny", 1)
    result = load_towns(world)
    first_open = db.session.scalar(select(func.max(Community.counted_from)))

    assert result.totals > 20
    assert db.session.scalar(select(func.min(DemandTotal.people))) >= 5
    assert db.session.scalar(select(func.max(DemandTotal.day))) < first_open

    # The clean-up has nothing left to do.
    close_old_days()
    assert db.session.scalar(select(func.count(DemandEvent.id))) == (
        result.events
    )
    assert (
        db.session.scalar(select(func.count()).select_from(DemandTotal))
        == result.totals
    )


def test_a_mistake_loads_nothing(context, tiny, monkeypatch):
    monkeypatch.setattr(
        "simulation.load._add_old_totals", lambda *_: 1 / 0
    )

    with pytest.raises(ZeroDivisionError):
        load_towns(tiny[0])

    assert not any(count_rows().values())


@pytest.mark.parametrize("environment", (None, "production"))
def test_other_databases_are_refused(app, context, tiny, environment):
    app.config["ENVIRONMENT"] = environment

    for change in (lambda: load_towns(tiny[0]), remove_towns):
        with pytest.raises(TownError, match="APP_ENV"):
            change()


def test_a_real_area_is_never_touched(context, tiny):
    name = next(iter(TOWNS.values())).name
    area = add_community(name)
    add_demand(area, 1)

    for change in (lambda: load_towns(tiny[0]), remove_towns):
        with pytest.raises(TownError, match="real area"):
            change()

    assert db.session.scalar(select(func.count(DemandEvent.id))) == 1


# Removing


def test_removing_leaves_everything_else(context, tiny):
    real = add_community("Riverton")
    other = add_community("Another town", is_synthetic=True)
    add_demand(real, 1, 2)
    add_demand(other, 3, is_synthetic=True)
    add_offer(add_location(real))
    user = User(email="a@demo.invalid", display_name="A", is_synthetic=True)
    db.session.add(user)
    db.session.commit()
    before = count_rows()

    load_towns(tiny[0])
    handle(tiny[0], limit=60)
    town = db.session.scalar(
        select(Community.id).filter_by(name=TOWNS["quillbrook"].name)
    )
    db.session.add(
        ConsumerRequest(
            user_id=user.id,
            community_id=town,
            category="meals",
            created_at=datetime.now(timezone.utc),
        )
    )
    # A code can be left after its events were deleted.
    db.session.execute(
        delete(DemandEvent).where(DemandEvent.community_id == town)
    )
    db.session.commit()

    assert remove_towns().requests == 1
    assert count_rows() == before
    assert remove_towns() == (0, 0, 0, 0)


# Commands


def test_the_commands(app, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("app.create_app", lambda: app)

    def run(*arguments):
        status = commands.main([str(argument) for argument in arguments])
        return status, capsys.readouterr().out

    assert run("load", tmp_path)[0] == 1
    make_files("tiny", 1, tmp_path)
    assert "Loaded: 2 towns" in run("load", tmp_path)[1]
    assert "there already" in run("load", tmp_path)[1]
    assert "Removed: 2 towns" in run("remove")[1]

    app.config["ENVIRONMENT"] = "production"
    assert run("remove") == (
        1,
        "Error: Set APP_ENV to development, test or demo first.\n",
    )
