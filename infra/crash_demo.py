"""Stop parts of the system at the worst moments, then check the totals.

    python3 infra/crash_demo.py [--keep]

It needs only Docker. It uses its own containers and volumes, starts from
nothing and deletes them at the end. With --keep they stay, and the admin
page can be opened.

Nothing in the app helps with the crashes. A temporary database trigger
or a paused Redis holds a process at the chosen moment, and then it is
killed without a warning.
"""

import subprocess
import sys
import time
from pathlib import Path


INFRA = Path(__file__).parent
COMPOSE = (
    "docker",
    "compose",
    "-f",
    str(INFRA / "compose.demo.yaml"),
    "-f",
    str(INFRA / "compose.crash.yaml"),
)
STREAM = "instead:events"
PEOPLE = 40
DAYS = 7

# Written apart from the app, so that it does not repeat its mistakes.
WRONG_TOTALS = """
WITH counted AS (
    SELECT e.community_id,
        (e.occurred_at AT TIME ZONE c.time_zone)::date AS day,
        e.category::text,
        COALESCE(e.time_window, 'any')::text AS time_window,
        CASE e.event_type WHEN 'need_requested' THEN 'requested'
            WHEN 'search_completed' THEN 'searched'
            ELSE e.outcome END::text AS signal,
        count(DISTINCT e.person_code)::int AS people
    FROM demand_events e JOIN communities c ON c.id = e.community_id
    WHERE e.schema_version = 1 AND e.outcome IS DISTINCT FROM 'found'
    GROUP BY 1, 2, 3, 4, 5
), saved AS (
    SELECT community_id, day, category::text, time_window::text,
        signal::text, people
    FROM demand_aggregates
)
SELECT count(*) FROM (
    (TABLE counted EXCEPT TABLE saved) UNION ALL
    (TABLE saved EXCEPT TABLE counted)
) AS different
"""


def compose(*arguments, quiet=True, given=None):
    result = subprocess.run(
        [*COMPOSE, *arguments],
        stdout=subprocess.PIPE if quiet else None,
        stderr=subprocess.PIPE if quiet else None,
        text=True,
        input=given,
    )

    if result.returncode:
        print(result.stdout or "", result.stderr or "", sep="\n")
        raise SystemExit(f"This failed: {' '.join(arguments)}")

    return (result.stdout or "").strip()


def start(service):
    # Not "compose start", which also runs the migrations again.
    compose("up", "--no-deps", "--detach", service)


def sql(statement):
    return compose(
        "exec", "-T", "postgres",
        "psql", "-U", "instead", "-v", "ON_ERROR_STOP=1", "-qAtc", statement,
    )


def number(statement):
    return int(sql(statement))


def redis(*arguments):
    return compose("exec", "-T", "redis", "redis-cli", *arguments)


def wait_until(what, is_true, seconds=90, of=("events-relay", "worker")):
    end = time.monotonic() + seconds

    while time.monotonic() < end:
        if is_true():
            return
        time.sleep(0.2)

    print(compose("logs", "--tail", "20", *of))
    raise SystemExit(f"FAILED: {what}")


def say(text):
    print(f"   {text}")


def title(text):
    print(f"\n{text}")


def check(text, is_true):
    if not is_true:
        raise SystemExit(f"FAILED: {text}")

    say(f"ok: {text}")


def hold(table, event, condition="true", seconds=3):
    """Make the database wait before it accepts one kind of change."""

    sql(
        "CREATE FUNCTION hold() RETURNS trigger LANGUAGE plpgsql AS "
        f"$$ BEGIN PERFORM pg_sleep({seconds}); RETURN NEW; END $$;"
        f"CREATE TRIGGER hold BEFORE {event} ON {table} FOR EACH ROW "
        f"WHEN ({condition}) EXECUTE FUNCTION hold()"
    )


def let_go(role):
    """End what the killed process left in the database."""

    sql(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE usename = '{role}'"
    )
    sql("DROP FUNCTION hold CASCADE")


def is_held(role):
    return number(
        "SELECT count(*) FROM pg_stat_activity "
        f"WHERE usename = '{role}' AND wait_event = 'PgSleep'"
    )


def main():
    # Show each line at once, also in a log.
    sys.stdout.reconfigure(line_buffering=True)
    started = time.monotonic()

    title("1. Start from nothing")
    compose("down", "--volumes", "--remove-orphans")
    compose("up", "--build", "--detach", "--wait")
    compose("stop", "events-relay", "worker")
    compose(
        "exec", "-T", "web", "flask", "--app", "run.py", "demo", "demand",
        "--people", str(PEOPLE), "--days", str(DAYS),
    )
    # From a future version, so this one can't be understood.
    sql(
        "WITH broken AS (INSERT INTO demand_events (id, schema_version, "
        "event_type, source, community_id, is_synthetic, person_code, "
        "category, currency, needs, occurred_at) SELECT gen_random_uuid(), "
        "99, event_type, source, community_id, is_synthetic, person_code, "
        "category, currency, needs, occurred_at FROM demand_events "
        "WHERE event_type = 'search_completed' LIMIT 1 RETURNING id) "
        "INSERT INTO event_outbox (event_id) SELECT id FROM broken"
    )
    total = number("SELECT count(*) FROM demand_events")
    say(f"{total} invented events from {PEOPLE} people wait in PostgreSQL.")
    say("One of them is broken on purpose.")

    title("2. Kill the relay after it sends and before it writes that down")
    hold(
        "event_outbox", "UPDATE",
        "OLD.sent_at IS NULL AND NEW.sent_at IS NOT NULL",
    )
    start("events-relay")
    wait_until("the relay sends", lambda: is_held("instead_events"))
    compose("kill", "events-relay")
    let_go("instead_events")
    in_redis = int(redis("XLEN", STREAM))
    marked = number("SELECT count(sent_at) FROM event_outbox")
    check(
        f"Redis has {in_redis} events, and PostgreSQL knows of {marked}",
        in_redis > 0 and marked == 0,
    )
    start("events-relay")
    wait_until(
        "the relay sends the rest",
        lambda: not number(
            "SELECT count(*) FROM event_outbox WHERE sent_at IS NULL"
        ),
    )
    in_redis = int(redis("XLEN", STREAM))
    check(
        f"none is lost, and {in_redis - total} are in Redis twice",
        in_redis > total,
    )

    title("3. Kill the worker after it saves and before it confirms")
    hold("processing_receipts", "INSERT", "true")
    start("worker")
    wait_until("the worker starts", lambda: is_held("instead_worker"))
    redis("CLIENT", "PAUSE", "60000", "WRITE")
    wait_until(
        "the worker saves an event",
        lambda: number("SELECT count(*) FROM processing_receipts"),
    )
    compose("kill", "worker")
    redis("CLIENT", "UNPAUSE")
    let_go("instead_worker")
    saved = number("SELECT count(*) FROM processing_receipts")
    unconfirmed = int(redis("XPENDING", STREAM, "totals").split()[0])
    check(
        f"{saved} event is counted, and Redis waits for {unconfirmed}",
        saved == 1 and unconfirmed > 1,
    )

    title("4. Wipe Redis while the worker is busy, and kill it too")
    start("worker")
    wait_until(
        "the worker goes on",
        lambda: number("SELECT count(*) FROM processing_receipts") > 50,
    )
    redis("FLUSHALL")
    compose("kill", "redis")
    handled = number("SELECT count(*) FROM processing_receipts")
    check(
        f"{handled} events were handled, and {total - handled} are gone "
        "from Redis",
        handled < total - 1,
    )
    start("redis")

    title("5. Wait, and touch nothing")
    wait_until(
        "every event is handled or on the failed list",
        lambda: number(
            "SELECT (SELECT count(*) FROM processing_receipts) "
            "+ (SELECT count(*) FROM failed_events)"
        )
        == total,
    )
    failed = sql("SELECT reason FROM failed_events")
    check(
        f"{total - 1} events are handled",
        number("SELECT count(*) FROM processing_receipts") == total - 1,
    )
    check(
        f"the broken one is on the failed list: {failed}",
        failed == "unknown schema version",
    )

    title("6. Compare the totals with a direct count of the events")
    cells, people = sql(
        "SELECT count(*), sum(people) FROM demand_aggregates"
    ).split("|")
    different = number(WRONG_TOTALS)
    say(f"{total - 1} events became {cells} totals with {people} people,")
    say("because someone who repeats a search on a day counts once.")
    check(f"{different} totals differ", different == 0 and int(cells) > 0)

    title(f"All good, in {time.monotonic() - started:.0f} seconds.")

    if "--keep" in sys.argv:
        say("Sign in as Ada Example: http://localhost:8002/login")
        say("Then open: http://localhost:8002/admin/demand")
        say("Delete it later: docker compose -f infra/compose.demo.yaml "
            "-f infra/compose.crash.yaml down --volumes")
    else:
        compose("down", "--volumes")


if __name__ == "__main__":
    main()
