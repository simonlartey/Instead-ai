import threading
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text, update

from app.demand import consent as consent_module
from app.demand.events import person_code
from app.demand.handling import (
    Result,
    UnknownVersionError,
    give_up,
    handle_event,
    replay_failed,
    send_again,
)
from app.demand.requests import delete_expired_demand
from app.demand.totals import close_old_days, find_wrong_totals
from app.extensions import db
from app.models import (
    Community,
    ConsentRecord,
    DemandEvent,
    DemandTotal,
    FailedEvent,
    OutboxEntry,
    PersonCode,
    ProcessingReceipt,
)
from tests.demand_helpers import add_demand, code_of
from tests.test_demand_api import (  # noqa: F401
    add_community,
    area,
    ask,
    share,
)


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


@pytest.fixture()
def riverton(context):
    return add_community()


def handle(ids):
    return [handle_event(event_id, "test") for event_id in ids]


def totals(**filters):
    db.session.expire_all()

    return {
        (item.category, item.time_window, item.signal): item.people
        for item in db.session.scalars(
            select(DemandTotal).filter_by(**filters)
        )
    }


def expect_no_difference():
    assert find_wrong_totals()[1] == set()


def test_people_are_counted_and_not_events(riverton):
    ids = add_demand(riverton, 1, 1, 1, 2)

    assert handle(ids) == [Result.HANDLED] * 4
    assert totals() == {("meals", "any", "requested"): 2}
    expect_no_difference()


def test_signals_times_and_categories_stay_apart(riverton):
    handle(
        [
            *add_demand(riverton, 1, 2, event_type="search_completed"),
            *add_demand(riverton, 1, time_window="evening"),
            *add_demand(
                riverton, 1, event_type="result_feedback", outcome="not_found"
            ),
            *add_demand(
                riverton, 1, event_type="result_feedback", outcome="found"
            ),
            *add_demand(riverton, 3, category="coffee"),
        ]
    )

    assert totals() == {
        ("meals", "any", "searched"): 2,
        ("meals", "evening", "requested"): 1,
        ("meals", "any", "not_found"): 1,
        ("coffee", "any", "requested"): 1,
    }
    assert db.session.scalar(select(func.count(ProcessingReceipt.event_id))) == 6


def test_a_repeated_event_has_no_effect(riverton):
    ids = add_demand(riverton, 1)

    assert handle(ids * 3) == [
        Result.HANDLED,
        Result.REPEATED,
        Result.REPEATED,
    ]
    assert totals() == {("meals", "any", "requested"): 1}


def test_a_day_is_the_day_of_the_area(riverton):
    late = datetime.now(timezone.utc).replace(
        hour=2, minute=0, second=0, microsecond=0
    ) - timedelta(days=3)
    # In New York, 2:00 UTC is still the evening before.
    handle(add_demand(riverton, 1, occurred_at=late))
    handle(add_demand(riverton, 2, occurred_at=late + timedelta(hours=6)))

    assert set(db.session.scalars(select(DemandTotal.day))) == {
        late.date() - timedelta(days=1),
        late.date(),
    }
    expect_no_difference()


@pytest.mark.parametrize("day", (date(2026, 11, 1), date(2026, 3, 8)))
def test_the_day_of_a_clock_change_is_whole(riverton, day):
    # From midnight to midnight these days have 25 and 23 hours.
    start = datetime(day.year, day.month, day.day, 5, tzinfo=timezone.utc)
    start -= timedelta(hours=1 if day.month == 11 else 0)
    hours = 25 if day.month == 11 else 23

    for person, moment in enumerate(
        (
            start - timedelta(minutes=1),
            start,
            start + timedelta(hours=hours, minutes=-1),
            start + timedelta(hours=hours),
        )
    ):
        handle(add_demand(riverton, person, occurred_at=moment))

    assert totals(day=day) == {("meals", "any", "requested"): 2}


def test_late_and_unordered_events_give_the_same_totals(riverton):
    now = datetime.now(timezone.utc)
    ids = [
        add_demand(riverton, person, occurred_at=now - timedelta(days=back))[0]
        for back in (5, 0, 3)
        for person in (1, 2)
    ]
    handle(reversed(ids))

    assert set(totals().values()) == {2}
    assert db.session.scalar(select(func.count()).select_from(DemandTotal)) == 3
    expect_no_difference()


def test_an_event_that_is_gone_is_normal(riverton):
    [event_id] = add_demand(riverton, 1)
    db.session.execute(text("DELETE FROM demand_person_codes"))
    db.session.commit()

    assert handle([event_id]) == [Result.GONE]
    give_up(event_id, "late")
    assert totals() == {}


def test_two_workers_do_not_lose_a_change(app, riverton):
    ids = add_demand(riverton, *range(40))

    def work(part):
        with app.app_context():
            handle(part)
            db.session.remove()

    threads = [
        threading.Thread(target=work, args=(ids[start::4] + ids[:5],))
        for start in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)

    assert totals() == {("meals", "any", "requested"): 40}


def test_withdrawals_and_workers_together(app, riverton):
    """Nobody waits forever, and the totals fit what is left."""

    ids = add_demand(riverton, *range(30), *range(30))
    errors = []

    def run(action):
        try:
            with app.app_context():
                action()
                db.session.remove()
        except Exception as error:
            errors.append(error)

    def leave(people):
        from app.demand.totals import delete_events

        for person in people:
            delete_events(DemandEvent.person_code == code_of(person))
            db.session.commit()

    threads = [
        threading.Thread(target=run, args=(action,))
        for action in (
            lambda: handle(ids[::2]),
            lambda: handle(ids[1::2]),
            lambda: leave(range(0, 20, 2)),
            lambda: leave(range(1, 20, 2)),
            close_old_days,
        )
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)

    assert errors == []
    assert totals() == {("meals", "any", "requested"): 10}
    expect_no_difference()


def test_cancelling_and_stopping_update_the_totals(
    app, signed_in_client, area, share  # noqa: F811
):
    share(True)
    first = ask(signed_in_client, area).get_json()["request"]
    ask(signed_in_client, area, category="coffee")

    with app.app_context():
        handle(db.session.scalars(select(DemandEvent.id)).all())
        handle(add_demand(area, 7, time_window="late_night"))
        assert totals() == {
            ("meals", "late_night", "requested"): 2,
            ("coffee", "late_night", "requested"): 1,
        }

    signed_in_client.post(f"/api/v1/me/needs/{first['id']}/cancel")

    with app.app_context():
        assert totals()["meals", "late_night", "requested"] == 1

    share(False)

    with app.app_context():
        assert totals() == {("meals", "late_night", "requested"): 1}
        expect_no_difference()


def test_a_new_agreement_does_not_count_a_person_twice(
    app, signed_in_client, area, share, monkeypatch  # noqa: F811
):
    share(True)
    ask(signed_in_client, area)
    monkeypatch.setattr(consent_module, "CONSENT_VERSION", 99)
    share(True)
    ask(signed_in_client, area, budget_cents=None)

    with app.app_context():
        handle(db.session.scalars(select(DemandEvent.id)).all())
        active = db.session.scalar(
            select(ConsentRecord.id).where(
                ConsentRecord.withdrawn_at.is_(None)
            )
        )

        assert totals() == {("meals", "late_night", "requested"): 1}
        assert db.session.scalars(select(PersonCode.code)).all() == [
            person_code(active)
        ]

    share(False)

    with app.app_context():
        assert db.session.scalar(select(DemandEvent.id)) is None
        assert totals() == {}


def local_noon(days_ago):
    """Return noon in New York, so that the day is certain."""

    from zoneinfo import ZoneInfo

    now = datetime.now(ZoneInfo("America/New_York"))

    return now.replace(hour=12) - timedelta(days=days_ago)


def test_old_days_are_closed_with_their_totals(riverton):
    """Events go before they are 30 days old. Large totals stay."""

    handle(add_demand(riverton, *range(11), occurred_at=local_noon(29)))
    handle(add_demand(riverton, *range(11), occurred_at=local_noon(30)))
    handle(
        add_demand(
            riverton,
            *range(10),
            occurred_at=local_noon(30),
            category="coffee",
        )
    )
    handle(add_demand(riverton, *range(11), occurred_at=local_noon(181)))
    close_old_days()

    assert db.session.scalar(
        select(func.min(DemandEvent.occurred_at))
    ) > datetime.now(timezone.utc) - timedelta(days=30)
    assert dict(
        db.session.execute(select(DemandTotal.day, DemandTotal.people)).all()
    ) == {
        local_noon(29).date(): 11,
        local_noon(30).date(): 11,
    }
    expect_no_difference()

    # A late event must not replace a final total with 1.
    late = add_demand(riverton, 50, occurred_at=local_noon(30))
    assert handle(late) == [Result.HANDLED]
    assert totals(day=local_noon(30).date()) == {
        ("meals", "any", "requested"): 11
    }

    # Neither can someone who leaves after the day was closed.
    close_old_days()
    assert db.session.scalar(select(func.count(DemandEvent.id))) == 11


def test_the_daily_cleanup_closes_days(riverton):
    add_demand(riverton, 1, occurred_at=local_noon(30))
    delete_expired_demand()

    assert db.session.scalar(select(DemandEvent.id)) is None
    assert db.session.get(Community, riverton).counted_from is not None


def test_only_lost_events_are_sent_again(riverton):
    handled, failed, lost = add_demand(riverton, 1, 2, 3)
    [fresh] = add_demand(riverton, 4, sent=False)
    handle([handled])
    give_up(failed, "ValueError")

    assert send_again(timedelta(hours=2)) == 0
    assert send_again(timedelta(minutes=5)) == 1
    assert send_again(timedelta(minutes=5)) == 0
    assert set(
        db.session.scalars(
            select(OutboxEntry.event_id).where(OutboxEntry.sent_at.is_(None))
        )
    ) == {lost, fresh}


def test_a_failed_event_can_be_replayed(riverton):
    [event_id] = add_demand(riverton, 1, schema_version=2)

    with pytest.raises(UnknownVersionError):
        handle_event(event_id, "test")

    give_up(event_id, "unknown schema version")
    give_up(event_id, "unknown schema version")
    assert replay_failed() == 1
    assert replay_failed() == 0
    assert db.session.get(OutboxEntry, event_id).sent_at is None

    give_up(event_id, "again")
    db.session.execute(update(DemandEvent).values(schema_version=1))
    db.session.commit()
    assert handle([event_id]) == [Result.HANDLED]
    assert db.session.scalar(select(FailedEvent.event_id)) is None


def test_the_check_finds_and_fixes_wrong_totals(app, riverton):
    handle(add_demand(riverton, 1, 2))
    add_demand(riverton, 3, category="coffee")
    db.session.execute(update(DemandTotal).values(people=9))
    db.session.commit()
    run = app.test_cli_runner().invoke

    assert "2 totals differ" in run(args=["demand", "check"]).output
    result = run(args=["demand", "check", "--fix"])
    assert result.exit_code == 0
    assert "All 2 totals equal" in result.output
