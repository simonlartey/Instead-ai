"""Kill the messenger and PostgreSQL in the middle of offers.

    python3 infra/crash_offers.py [--keep] [--save results.json]

It needs only Docker. Like crash_demo.py, it uses its own containers and
volumes, starts from nothing and deletes them at the end.

People here do what the pages do: if an answer does not come, they send
the same request again, with the same ID. The script writes down what
they were told, and then looks if the database agrees.
"""

import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from crash_demo import (
    COMPOSE,
    INFRA,
    STREAM,
    WRONG_TOTALS,
    check,
    compose,
    hold,
    is_held,
    let_go,
    number,
    redis,
    say,
    sql,
    start,
    title,
    wait_until,
)


ADDRESS = "http://127.0.0.1:8002/api/v1"
MESSENGER = "instead_messenger"
# Long enough to be in the middle of one, whenever the crash comes.
SLOW = 0.5
GIVE_UP = 120

numbers = {}


def ask(cookie, path, data):
    """Send one request. Return the status, or 0 without an answer."""

    request = urllib.request.Request(
        ADDRESS + path,
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json", "Cookie": cookie},
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        # An error page of the server is no JSON.
        body = error.read()
        return error.code, json.loads(body) if error.code < 500 else None
    except OSError:
        return 0, None


class Crowd:
    """People who do the same at once, and what each of them was told."""

    def __init__(self):
        self.told = []
        self.failed = 0
        self._lock = threading.Lock()

    def insist(self, who, cookie, path, data):
        """Send the same request until there is a real answer."""

        end = time.monotonic() + GIVE_UP

        while time.monotonic() < end:
            status, answer = ask(cookie, path, data)

            # 429 means too fast, which also has to be tried again.
            if status and status < 500 and status != 429:
                with self._lock:
                    self.told.append((time.monotonic(), who, status, answer))
                return status, answer

            with self._lock:
                self.failed += 1

            time.sleep(2 if status == 429 else 0.5)

        raise SystemExit(f"FAILED: {path} got no answer in {GIVE_UP} s")

    def yes(self):
        with self._lock:
            return [item for item in self.told if item[2] < 300]


def crash_postgres(crowd, jobs, after):
    """Kill it after some people were told yes, and measure the way back."""

    wait_until(
        f"{after} people are told yes", lambda: len(crowd.yes()) >= after
    )
    compose("kill", "postgres")
    killed = time.monotonic()
    before = crowd.yes()
    start("postgres")
    # The trigger that made it slow is still there.
    wait_until("PostgreSQL is back", can_ask)
    back = time.monotonic() - killed
    sql("DROP FUNCTION hold CASCADE")

    for job in jobs:
        job.result()

    answered = min(
        when for when, *_ in crowd.told if when > killed + 0.1
    )
    say(
        f"PostgreSQL was back after {back:.1f} s, and the first person had "
        f"an answer after {answered - killed:.1f} s."
    )
    say(f"{crowd.failed} requests failed and were sent again.")

    return before, {
        "database_back_seconds": round(back, 1),
        "first_answer_seconds": round(answered - killed, 1),
        "failed_requests": crowd.failed,
    }


def can_ask():
    # Not sql(), which prints and stops when it fails.
    return not subprocess.run(
        [
            *COMPOSE, "exec", "-T", "postgres",
            "pg_isready", "-h", "127.0.0.1", "-U", "instead",
        ],
        capture_output=True,
    ).returncode


def publish(world, offer):
    status, _ = ask(
        world["owner"],
        f"/businesses/{world['shop']}/offers/{offer['id']}/actions",
        {"action": "publish", "version": offer["version"]},
    )
    check(f"offer {offer['id']} is published", status == 200)


def count_messages(offer):
    return number(
        f"SELECT count(*) FROM offer_messages WHERE offer_id = {offer['id']}"
        " AND kind = 'published'"
    )


def run():
    title("1. Start from nothing")
    compose("down", "--volumes", "--remove-orphans")
    compose("up", "--build", "--detach", "--wait")
    compose(
        "exec", "-T", "web", "flask", "--app", "run.py", "demo", "demand",
        "--people", "15", "--days", "28",
    )
    compose("exec", "-T", "web", "flask", "--app", "run.py", "daily")
    world = json.loads(
        compose(
            "exec", "-T", "web", "python", "-",
            given=(INFRA / "crash_offers_setup.py").read_text(),
        ).splitlines()[-1]
    )
    guests, places = world["guests"], world["places"]
    first, second = world["offers"]
    say(f"{len(guests)} invented people want one of {places} places.")

    title("2. Kill the messenger while it writes the messages")
    hold("offer_messages", "INSERT", seconds=3)
    publish(world, first)
    wait_until(
        "the messenger writes", lambda: is_held(MESSENGER),
        of=["messenger"],
    )
    compose("kill", "messenger")
    let_go(MESSENGER)
    check(
        "no message is half done, and the job waits",
        count_messages(first) == 0
        and number(
            "SELECT count(*) FROM message_jobs WHERE done_at IS NULL "
            f"AND offer_id = {first['id']}"
        )
        == 1,
    )
    started = time.monotonic()
    start("messenger")
    wait_until(
        "the messages are there", lambda: count_messages(first),
        of=["messenger"],
    )
    numbers["messenger_back_seconds"] = round(time.monotonic() - started, 1)
    # The database allows no second message, so the number says it all.
    check(
        f"each of the {len(guests)} people has one message, after "
        f"{numbers['messenger_back_seconds']} s",
        count_messages(first) == len(guests),
    )

    title("3. Kill PostgreSQL while everybody claims at once")
    hold("offer_claims", "INSERT", seconds=SLOW)
    crowd = Crowd()

    with ThreadPoolExecutor(len(guests)) as pool:
        jobs = [
            pool.submit(
                crowd.insist, who, cookie,
                f"/me/offers/{first['id']}/claims",
                {"request_id": str(uuid.uuid4())},
            )
            for who, cookie in enumerate(guests)
        ]
        before, numbers["claims"] = crash_postgres(crowd, jobs, after=4)

    saved = {
        int(claim)
        for claim in sql(
            f"SELECT id FROM offer_claims WHERE offer_id = {first['id']} "
            "AND state = 'held'"
        ).split()
    }
    claims = {who: answer["claim"]["id"] for _, who, _, answer in crowd.yes()}
    check(
        f"{len(before)} people were told yes before the crash, and all of "
        "them still have their place",
        {answer["claim"]["id"] for *_, answer in before} <= saved,
    )
    check(
        f"exactly {places} places are taken, each by one person who knows",
        len(saved) == places and set(claims.values()) == saved,
    )
    check(
        f"the other {len(guests) - places} were told no",
        sum(status == 409 for *_, status, _ in crowd.told)
        == len(guests) - places,
    )

    title("4. Kill PostgreSQL while the codes are taken at the counter")
    codes = [
        ask(guests[who], f"/me/claims/{claim}/code", {})[1]["code"]
        for who, claim in claims.items()
    ]
    hold("offer_redemptions", "INSERT", seconds=SLOW)
    crowd = Crowd()

    with ThreadPoolExecutor(3) as pool:
        jobs = [
            pool.submit(
                crowd.insist, code, world["staff"],
                f"/businesses/{world['shop']}/redemptions",
                {"code": code, "request_id": str(uuid.uuid4())},
            )
            for code in codes
        ]
        before, numbers["redemptions"] = crash_postgres(crowd, jobs, after=3)

    used = number(
        "SELECT count(*) FROM offer_redemptions JOIN offer_claims "
        f"ON id = claim_id WHERE offer_id = {first['id']} "
        "AND state = 'redeemed'"
    )
    check(
        f"each of the {places} codes worked once, also the {len(before)} "
        "from before the crash",
        len(crowd.yes()) == used == places,
    )

    title("5. Nobody restarted the messenger")
    publish(world, second)
    wait_until(
        "the second offer is told", lambda: count_messages(second),
        of=["messenger"],
    )
    check(
        "it went on by itself after both crashes",
        count_messages(first) == count_messages(second) == len(guests),
    )

    title("6. Delete a person, and then send old events again")
    delete_and_replay(world)


def delete_and_replay(world):
    ids = ", ".join(f"'{item}'" for item in world["leaving_events"])
    theirs = f"SELECT count(*) FROM %s WHERE %s IN ({ids})"
    wait_until(
        "their events are counted",
        lambda: number(theirs % ("processing_receipts", "event_id"))
        == len(world["leaving_events"]),
        seconds=240,
    )
    # Those of the person are the newest, so they are among them.
    old = sql(
        "SELECT id FROM demand_events ORDER BY received_at DESC LIMIT 500"
    ).split()
    check(
        "the worker counted them",
        set(world["leaving_events"]) <= set(old),
    )
    compose(
        "exec", "-T", "web", "python", "-",
        given="from app import create_app\n"
        "from app.services.account_service import delete_account\n"
        "with create_app().app_context():\n"
        f"    delete_account({world['leaving']})\n",
    )
    redis(
        "EVAL",
        "for _, id in ipairs(ARGV) do redis.call('XADD', KEYS[1], '*', "
        "'event_id', id, 'schema_version', '1') end",
        "1", STREAM, *old,
    )
    wait_until("the worker has seen all of them", has_seen_all)
    check(
        f"{len(old)} events were sent again, and nothing of the person "
        "came back",
        number(theirs % ("demand_events", "id")) == 0
        and number(theirs % ("processing_receipts", "event_id")) == 0
        and number(theirs % ("failed_events", "event_id")) == 0
        and number(
            f"SELECT count(*) FROM users WHERE id = {world['leaving']}"
        )
        == 0,
    )
    check("no total differs from the events", number(WRONG_TOTALS) == 0)


def has_seen_all():
    fields = redis("XINFO", "GROUPS", STREAM).split()
    group = dict(zip(fields[::2], fields[1::2], strict=True))

    return group["pending"] == "0" and group["lag"] == "0"


def main():
    # Show each line at once, also in a log.
    sys.stdout.reconfigure(line_buffering=True)
    started = time.monotonic()
    run()
    title(f"All good, in {time.monotonic() - started:.0f} seconds.")

    if "--save" in sys.argv:
        path = Path(sys.argv[sys.argv.index("--save") + 1])
        path.write_text(json.dumps(numbers, indent=2) + "\n")

    if "--keep" not in sys.argv:
        compose("down", "--volumes")


if __name__ == "__main__":
    main()
