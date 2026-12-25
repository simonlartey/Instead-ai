"""Starts the app with invented towns and measures it.

    python3 -m loadtest [--rounds 3] [--seconds 30] [--label name] [--keep]

It needs only Docker. The results go to docs/results/load-<label>.json.
"""

import argparse
import io
import json
import os
import statistics
import subprocess
import tarfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


HERE = Path(__file__).parent
ROOT = HERE.parent
COMPOSE = (
    "docker",
    "compose",
    "-f",
    str(ROOT / "infra/compose.demo.yaml"),
    "-f",
    str(HERE / "compose.yaml"),
)
ADDRESS = "http://127.0.0.1:8003"
# From infra/compose.demo.yaml. It opens nothing but this measurement.
TOKEN = "local-demo-only-metrics-token-0123456789"
LEVELS = (20, 50, 100)
GOAL_PEOPLE, GOAL_MS = 20, 500
MEASURED = "phase:measured"
SLOWEST = """
SELECT json_agg(s) FROM (
    SELECT calls, round(total_exec_time::numeric) AS total_ms,
        round(mean_exec_time::numeric, 2) AS mean_ms, rows,
        left(regexp_replace(query, '\\s+', ' ', 'g'), 300) AS query
    FROM pg_stat_statements
    WHERE query !~* '^(begin|commit|rollback|set )'
    ORDER BY total_exec_time DESC LIMIT 15
) AS s
"""


def run(*command: str, quiet: bool = True, send: bytes = b"") -> str:
    result = subprocess.run(
        command, input=send, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    answer, notes = result.stdout.decode(), result.stderr.decode()

    if result.returncode:
        print(answer[-2000:], notes[-4000:], sep="\n")
        raise SystemExit(f"This failed: {' '.join(command[-6:])}")

    if not quiet:
        print(notes, end="")

    return answer.strip()


def compose(*arguments: str, quiet: bool = True, send: bytes = b"") -> str:
    return run(*COMPOSE, *arguments, quiet=quiet, send=send)


def pack(*folders: str) -> bytes:
    """Pack folders for a container, as it may not see this computer's."""

    packed = io.BytesIO()

    with tarfile.open(fileobj=packed, mode="w") as archive:
        for folder in folders:
            archive.add(
                ROOT / folder,
                folder,
                filter=lambda file: (
                    None if "__pycache__" in file.name else file
                ),
            )

    return packed.getvalue()


def sql(statement: str) -> str:
    return compose(
        "exec", "-T", "postgres",
        "psql", "-U", "instead", "-v", "ON_ERROR_STOP=1", "-qAtc", statement,
    )


class Watcher(threading.Thread):
    """Notes how much of the computer each container uses."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self._over = threading.Event()
        self._seen: dict[str, list[tuple[float, float]]] = {}

    def run(self) -> None:
        while not self._over.is_set():
            lines = run(
                "docker", "stats", "--no-stream", "--format", "{{json .}}"
            )

            for line in lines.splitlines():
                name, cpu, memory = read_stats(json.loads(line))

                if name:
                    self._seen.setdefault(name, []).append((cpu, memory))

    def finish(self) -> dict[str, dict[str, float]]:
        self._over.set()
        self.join()

        return {
            name: {
                "cpu_percent": round(
                    statistics.median(cpu for cpu, _ in seen), 1
                ),
                "largest_memory_mb": round(max(size for _, size in seen)),
            }
            for name, seen in sorted(self._seen.items())
        }


def read_stats(line: dict[str, str]) -> tuple[str | None, float, float]:
    """Return the service, the share of one CPU and the memory in MB."""

    name = line["Name"]

    if not name.startswith("instead-load-"):
        return None, 0, 0

    size = line["MemUsage"].split("/")[0].strip()
    units = {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "B": 1 / 1024**2}
    unit = next(unit for unit in units if size.endswith(unit))

    return (
        # A number follows the service, or more for "compose run".
        name.removeprefix("instead-load-").split("-")[0],
        float(line["CPUPerc"].rstrip("%")),
        float(size.removesuffix(unit)) * units[unit],
    )


def read_summary(metrics: dict[str, Any], seconds: int) -> dict[str, Any]:
    """Return the numbers of k6 for all, for each part and each page."""

    found = {}

    for name, metric in metrics.items():
        if not name.startswith("http_req_duration{" + MEASURED):
            continue

        tags = name[len("http_req_duration{") : -1]
        group = tags.removeprefix(MEASURED).lstrip(",") or "all"
        values = metric["values"]
        failed = metrics[f"http_req_failed{{{tags}}}"]["values"]["rate"]
        found[group.split(":")[-1]] = {
            "requests": values["count"],
            "per_second": round(values["count"] / seconds, 1),
            "p50_ms": round(values["p(50)"], 1),
            "p95_ms": round(values["p(95)"], 1),
            "p99_ms": round(values["p(99)"], 1),
            "max_ms": round(values["max"], 1),
            "failed_percent": round(failed * 100, 3),
        }

    return found


def read_database_use() -> tuple[float, float]:
    """Return how many statements ran since the start, and their seconds."""

    request = urllib.request.Request(
        f"{ADDRESS}/metrics", headers={"Authorization": f"Bearer {TOKEN}"}
    )

    with urllib.request.urlopen(request, timeout=10) as answer:
        lines = answer.read().decode().splitlines()

    numbers = dict(line.rsplit(" ", 1) for line in lines if line[0] != "#")
    name = "instead_database_query_seconds"

    return float(numbers[f"{name}_count"]), float(numbers[f"{name}_sum"])


def measure(people: int, seconds: int, who: str) -> dict[str, Any]:
    script = (HERE / "people.js").read_text()
    before = read_database_use()
    watcher = Watcher()
    watcher.start()

    try:
        output = compose(
            "run", "--rm", "--no-deps", "-T", "k6", "run", "--quiet",
            "--no-usage-report", "-e", "APP_URL=http://web:8000",
            "-e", f"PEOPLE={people}", "-e", f"SECONDS={seconds}",
            "-",
            send=f"const WHO = {who};\n{script}".encode(),
        )
    finally:
        use = watcher.finish()

    after = read_database_use()
    pages = read_summary(json.loads(output), seconds)

    return {
        "people": people,
        "pages": pages,
        "containers": use,
        "database_ms_per_statement": round(
            (after[1] - before[1]) / (after[0] - before[0]) * 1000, 2
        ),
    }


def summarize(rounds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Take the round in the middle for each number, never the best one."""

    rows = []

    for people in sorted({item["people"] for item in rounds}):
        same = [item for item in rounds if item["people"] == people]

        for part in ("all", "portal", "people"):
            pages = [item["pages"][part] for item in same]
            row = {
                name: statistics.median(page[name] for page in pages)
                for name in ("per_second", "p50_ms", "p95_ms", "p99_ms")
            }
            rows.append(
                {
                    "people": people,
                    "part": part,
                    **row,
                    "worst_p95_ms": max(page["p95_ms"] for page in pages),
                    "failed_percent": max(
                        page["failed_percent"] for page in pages
                    ),
                }
            )

    return rows


def describe_place() -> dict[str, Any]:
    info = json.loads(run("docker", "info", "--format", "{{json .}}"))

    return {
        "commit": run("git", "-C", str(ROOT), "rev-parse", "HEAD"),
        "has_changes": bool(
            run("git", "-C", str(ROOT), "status", "--porcelain")
        ),
        "measured_at": datetime.now(timezone.utc).isoformat("T", "seconds"),
        "docker": info["ServerVersion"],
        "docker_cpus": info["NCPU"],
        "docker_memory_mb": info["MemTotal"] // 1024**2,
        "docker_system": f"{info['OperatingSystem']} {info['Architecture']}",
    }


def show(rows: list[dict[str, Any]]) -> None:
    print(
        f"\n{'people':>6} {'part':<8} {'a second':>8} {'p50':>7} {'p95':>7} "
        f"{'p99':>7} {'worst p95':>10} {'failed %':>9}"
    )

    for row in rows:
        print(
            f"{row['people']:>6} {row['part']:<8} {row['per_second']:>8} "
            f"{row['p50_ms']:>7} {row['p95_ms']:>7} {row['p99_ms']:>7} "
            f"{row['worst_p95_ms']:>10} {row['failed_percent']:>9}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m loadtest")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument(
        "--processes", type=int, default=2, help="of the web app"
    )
    parser.add_argument("--label", default="latest")
    parser.add_argument(
        "--keep", action="store_true", help="leave the containers running"
    )
    options = parser.parse_args()
    # Read by infra/compose.demo.yaml.
    os.environ["WEB_CONCURRENCY"] = str(options.processes)
    place = describe_place()
    rounds = []

    print("Starting from nothing.", flush=True)
    compose("--profile", "load", "down", "--volumes", "--remove-orphans")
    compose("build", "--quiet", "postgres", "web")
    compose("up", "--detach", "--wait", "web")
    who = compose(
        "run", "--rm", "--no-deps", "-T", "prepare",
        quiet=False,
        send=pack("simulation", "loadtest"),
    )
    sql("CREATE EXTENSION pg_stat_statements")
    sql("SELECT pg_stat_statements_reset()")

    for number in range(options.rounds):
        # Another order each time, so that no level always comes first.
        for people in LEVELS[number % 3 :] + LEVELS[: number % 3]:
            print(
                f"Round {number + 1} of {options.rounds}: "
                f"{people} people for {options.seconds} seconds.",
                flush=True,
            )
            rounds.append(measure(people, options.seconds, who))
            time.sleep(2)

    summary = summarize(rounds)
    [portal] = [
        row
        for row in summary
        if (row["people"], row["part"]) == (GOAL_PEOPLE, "portal")
    ]
    result = {
        **place,
        "seconds": options.seconds,
        "web_processes": options.processes,
        "goal": {
            "text": f"p95 of the portal below {GOAL_MS} ms "
            f"with {GOAL_PEOPLE} people",
            "is_met": portal["worst_p95_ms"] < GOAL_MS,
        },
        "summary": summary,
        "rounds": rounds,
        "slowest_statements": json.loads(sql(SLOWEST)),
    }
    path = ROOT / f"docs/results/load-{options.label}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=1) + "\n")
    show(summary)
    print(
        f"\nGoal, {result['goal']['text']}: "
        f"{'met' if result['goal']['is_met'] else 'MISSED'}."
        f"\nSaved in {path.relative_to(ROOT)}."
    )

    if not options.keep:
        compose("--profile", "load", "down", "--volumes")


if __name__ == "__main__":
    main()
