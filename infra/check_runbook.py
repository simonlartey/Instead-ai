"""Break a copy of the demo, and repair it with the runbook.

    python3 infra/check_runbook.py [--keep] [--save results.json]

It takes the commands out of docs/runbook and runs them as they are
written, so a page can't be wrong for long. Like crash_demo.py, it uses
its own containers and volumes, starts from nothing and deletes them at
the end. Backups go into a temporary folder.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from crash_demo import (
    INFRA,
    check,
    compose,
    number,
    say,
    sql,
    title,
    wait_until,
)
from crash_offers import count_messages, publish


ROOT = INFRA.parent
PAGES = ROOT / "docs/runbook"
WEB = "http://127.0.0.1:8002"
TOKEN = "local-demo-only-metrics-token-0123456789"
BLOCK = re.compile(r"^```(bash(?: demo)?|sql)\n(.*?)^```$", re.M | re.S)

numbers = {}


def follow(page, home):
    """Run the commands of one page, and stop at the first that fails."""

    blocks = [
        text
        for kind, text in BLOCK.findall((PAGES / page).read_text())
        if kind != "sql"
    ]
    [setup] = re.findall(
        r"^```bash demo\n(.*?)^```$", (PAGES / "README.md").read_text(),
        re.M | re.S,
    )
    # The same demo, with the names of the copy.
    files = "infra/compose.demo.yaml"
    assert files in setup
    setup = setup.replace(files, f"{files}:infra/compose.crash.yaml")
    script = "\n".join(["set -euo pipefail", setup, *blocks])
    started = time.monotonic()
    result = subprocess.run(
        # Not as input, because "docker compose exec" reads that too and
        # would take the rest of the commands.
        ["bash", "-c", script],
        stdin=subprocess.DEVNULL,
        text=True,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={
            **os.environ,
            "HOME": str(home),
            # Docker keeps its settings in the real home.
            "DOCKER_CONFIG": os.environ.get(
                "DOCKER_CONFIG", str(Path.home() / ".docker")
            ),
        },
    )
    seconds = round(time.monotonic() - started, 1)

    if result.returncode:
        print(result.stdout)

    check(
        f"{len(blocks)} blocks of {page} ran in {seconds} s",
        blocks and result.returncode == 0,
    )
    numbers[page.removesuffix(".md")] = seconds

    return result.stdout


def load(path, token=None):
    request = urllib.request.Request(
        WEB + path,
        headers={"Authorization": f"Bearer {token}"} if token else {},
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode()
    except urllib.error.HTTPError as error:
        return error.read().decode()
    except OSError:
        return ""


def waiting(work):
    """What /metrics says, as an operator sees it."""

    found = re.search(
        rf'^instead_work_waiting{{work="{work}"}} (\S+)$',
        load("/metrics", TOKEN), re.M,
    )

    return float(found[1]) if found else None


def add_demand(people):
    compose(
        "exec", "-T", "web", "flask", "--app", "run.py", "demo", "demand",
        "--people", str(people), "--days", "28",
    )


def run(home):
    title("1. Start from nothing")
    compose("down", "--volumes", "--remove-orphans")
    compose("up", "--build", "--detach", "--wait")
    add_demand(15)
    compose("exec", "-T", "web", "flask", "--app", "run.py", "daily")
    world = json.loads(
        compose(
            "exec", "-T", "web", "python", "-",
            given=(INFRA / "crash_offers_setup.py").read_text(),
        ).splitlines()[-1]
    )
    wait_until("all is counted", lambda: waiting("totals") == 0, 240)
    follow("README.md", home)

    title("2. Make a backup, delete an account, and lose the disk")
    follow("backup.md", home)
    accounts = number("SELECT count(*) FROM users")
    events = number("SELECT count(*) FROM demand_events")
    compose(
        "exec", "-T", "web", "python", "-",
        given="from app import create_app\n"
        "from app.services.account_service import delete_account\n"
        "with create_app().app_context():\n"
        f"    delete_account({world['leaving']})\n",
    )
    compose("rm", "--stop", "--force", "postgres")
    subprocess.run(
        ["docker", "volume", "rm", "instead-crash-postgres"],
        check=True, stdout=subprocess.DEVNULL,
    )
    lost = time.monotonic()
    output = follow("restore.md", home)
    check(
        "the app works again",
        json.loads(load("/health/ready")) == {"status": "ready"},
    )
    numbers["restore_until_ready_seconds"] = round(
        time.monotonic() - lost, 1
    )
    check(
        "the deleted account came back with the backup, and is gone again",
        "1 accounts were deleted again." in output
        and number("SELECT count(*) FROM users") == accounts - 1
        and number("SELECT count(*) FROM demand_events")
        == events - len(world["leaving_events"]),
    )
    check(
        "a new account gets a number that nobody had",
        number("SELECT nextval('users_id_seq')") > 100_000,
    )
    check(
        "the old database is still there",
        number(
            "SELECT count(*) FROM pg_database "
            "WHERE datname LIKE 'instead_before_%'"
        )
        == 1,
    )

    title("3. Stop the messenger")
    compose("stop", "messenger")
    publish(world, world["offers"][0])
    check("one job waits", waiting("messages") == 1)
    follow("messages-wait.md", home)
    wait_until("nothing waits", lambda: waiting("messages") == 0)
    check(
        "everybody was told",
        count_messages(world["offers"][0]) == len(world["guests"]),
    )

    title("4. Stop the worker")
    compose("stop", "worker")
    # The first 15 are there already.
    add_demand(20)
    wait_until("the relay sent them", lambda: waiting("stream") == 0)
    rose = waiting("totals")
    check(f"{rose:.0f} events wait", rose > 0)
    follow("events-wait.md", home)
    wait_until("they are counted", lambda: waiting("totals") == 0, 240)
    say("and then none.")

    title("5. Kill Redis")
    compose("kill", "redis")
    check(
        "the app goes on, and says so",
        json.loads(load("/health/ready")).get("without") == "redis",
    )
    follow("redis-down.md", home)
    check(
        "it has Redis again",
        json.loads(load("/health/ready")) == {"status": "ready"},
    )

    title("6. Kill PostgreSQL")
    compose("kill", "postgres")
    check(
        "the app says that it can't work",
        json.loads(load("/health/ready"))["status"] == "not ready",
    )
    follow("database-down.md", home)
    check(
        "it works again",
        json.loads(load("/health/ready")) == {"status": "ready"},
    )

    title("7. The other pages")
    follow("daily-work-late.md", home)
    follow("web-app-fails.md", home)
    [(_, statement)] = BLOCK.findall(
        (PAGES / "secret-leaked.md").read_text()
    )
    sql(statement)
    check(
        "no record is left before the key changes",
        number("SELECT count(*) FROM demand_events") == 0,
    )


def main():
    # Show each line at once, also in a log.
    sys.stdout.reconfigure(line_buffering=True)
    started = time.monotonic()

    with tempfile.TemporaryDirectory() as home:
        run(Path(home))

    title(f"All good, in {time.monotonic() - started:.0f} seconds.")

    if "--save" in sys.argv:
        path = Path(sys.argv[sys.argv.index("--save") + 1])
        path.write_text(json.dumps(numbers, indent=2) + "\n")

    if "--keep" not in sys.argv:
        compose("down", "--volumes")


if __name__ == "__main__":
    main()
