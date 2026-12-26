"""The worker that does the work of each day, once.

    python -m app.daily_worker
    python -m app.daily_worker --once

First it deletes what is too old. Then it finds what is missing in each
area, as "flask daily" does. See docs/adr/0026-daily-work.md.
"""

import argparse
import logging
import os
import signal
import threading
import time
from collections.abc import Callable
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from redis import Redis, RedisError, ResponseError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.demand.totals import close_old_days
from app.demand.worker import create_worker_app
from app.extensions import db
from app.models import DailyRun
from app.observability import set_up_logging
from app.opportunities.daily import run_daily_steps
from app.services.usage_service import UsageService
from app.worker_metrics import WorkerMetrics
from config import Config


# Not __name__, which is "__main__" when this file is started.
logger = logging.getLogger("app.daily_worker")

# At night, when the day before is over in the areas nearby too.
FIRST_HOUR = 3
PAUSE = 60
LONGEST_PAUSE = 1800
# Any number that no other code uses for a lock.
_LOCK = 5_201_306
# The health check looks at how old this file is.
ALIVE = Path("/tmp/daily-alive")


def clean_up() -> None:
    """Delete everything that is older than we promise to keep it."""

    UsageService.delete_everything_expired()
    # The worker for events does it too, but it may be stopped.
    close_old_days()


# Each one can run again at any time. A later one runs also if an earlier
# one failed, so that data is deleted in any case.
PARTS: dict[str, Callable[[], object]] = {
    "clean_up": clean_up,
    "opportunities": run_daily_steps,
}


def find_day(now: datetime, zone: str) -> date:
    """Return the day whose work should be done by now."""

    local = now.astimezone(ZoneInfo(zone))

    return (local - timedelta(hours=FIRST_HOUR)).date()


def do_due_work(day: date, metrics: WorkerMetrics) -> bool:
    """
    Do what is not done for this day. Return whether nothing is left.

    A copy that comes at the same time finds the lock taken, and looks
    again later. The lock ends with its connection, so a worker that is
    killed never keeps it.
    """

    with closing(db.engine.connect()) as connection:
        if not connection.scalar(select(func.pg_try_advisory_lock(_LOCK))):
            return False

        # Held while idle, and without an open transaction.
        connection.commit()

        try:
            results = [_do(part, day, metrics) for part in _find_due(day)]

            return all(results)
        finally:
            connection.execute(select(func.pg_advisory_unlock(_LOCK)))
            connection.commit()


def _find_due(day: date) -> list[str]:
    done = set(
        db.session.scalars(select(DailyRun.part).where(DailyRun.day >= day))
    )
    db.session.rollback()

    return [part for part in PARTS if part not in done]


def _do(part: str, day: date, metrics: WorkerMetrics) -> bool:
    started = time.monotonic()

    try:
        PARTS[part]()
        db.session.execute(
            insert(DailyRun)
            .values(part=part, day=day)
            .on_conflict_do_update(
                index_elements=[DailyRun.part],
                set_={"day": day, "finished_at": func.now()},
            )
        )
        db.session.commit()
    except Exception as error:
        db.session.rollback()
        logger.error(
            "Daily work failed and will be tried again.",
            extra={"fields": {"part": part, "error": type(error).__name__}},
        )
        metrics.record(part, time.monotonic() - started, done=0, failed=1)

        return False

    seconds = time.monotonic() - started
    logger.info(
        "Daily work is done.",
        extra={"fields": {"part": part, "seconds": round(seconds, 1)}},
    )
    metrics.record(part, seconds)

    return True


def forget_in_redis(client: Redis | None) -> None:
    """
    Let Redis write its file anew.

    Until then the file still has chats and counts that were deleted.
    """

    if client is None:
        return

    try:
        client.bgrewriteaof()
    except ResponseError:
        # It is writing already.
        pass
    except RedisError as error:
        logger.warning(
            "Redis could not write its file anew.",
            extra={"fields": {"error": type(error).__name__}},
        )


def work(
    stop: threading.Event,
    zone: str,
    metrics: WorkerMetrics,
    client: Redis | None = None,
    *,
    once: bool = False,
    alive: Path = ALIVE,
) -> bool:
    """
    Look every minute if there is work, or once. Return if all is done.

    A day that was missed is made up for as soon as this runs again,
    because it asks what is done and not what time it is.
    """

    failures = 0
    finished: date | None = None

    while not stop.is_set():
        alive.touch()
        day = find_day(datetime.now(timezone.utc), zone)

        if day != finished:
            try:
                is_done = do_due_work(day, metrics)
            except SQLAlchemyError as error:
                is_done = False
                metrics.record_outage()
                logger.error(
                    "The daily worker waits and tries again.",
                    extra={"fields": {"error": type(error).__name__}},
                )
            finally:
                db.session.remove()

            if is_done:
                forget_in_redis(client)
                finished = day
                failures = 0
            else:
                failures += 1

        if once:
            return day == finished

        _wait(stop, failures, alive)

    return True


def _wait(stop: threading.Event, failures: int, alive: Path) -> None:
    """Wait a minute, or longer after each failure, and stay alive."""

    pause = min(PAUSE * 2 ** max(failures - 1, 0), LONGEST_PAUSE)
    end = time.monotonic() + pause

    while time.monotonic() < end and not stop.wait(PAUSE):
        alive.touch()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.daily_worker")
    parser.add_argument(
        "--once", action="store_true", help="do what is due and stop"
    )
    options = parser.parse_args()
    set_up_logging()

    if not Config.SQLALCHEMY_DATABASE_URI:
        raise SystemExit("Set DATABASE_URL.")

    stop = threading.Event()

    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())

    metrics = WorkerMetrics()

    if port := os.environ.get("WORKER_METRICS_PORT"):
        metrics.serve(int(port))

    client = (
        Redis.from_url(
            Config.REDIS_URL, socket_connect_timeout=3, socket_timeout=10
        )
        if Config.REDIS_URL
        else None
    )
    app = create_worker_app()
    app.config["USAGE_TIME_ZONE"] = Config.USAGE_TIME_ZONE

    with app.app_context():
        is_done = work(
            stop, Config.USAGE_TIME_ZONE, metrics, client, once=options.once
        )

    if not is_done:
        raise SystemExit("Some work is not done. The log says why.")


if __name__ == "__main__":
    main()
