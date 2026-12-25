"""The worker that tells people about offers.

    python -m app.offers.messenger
    python -m app.offers.messenger --once

It reads its jobs from PostgreSQL and needs nothing else. It is apart
from the worker that counts events, because that one must never learn
who a person is, and this one has to know whom to tell.
"""

import argparse
import logging
import os
import signal
import threading
import time
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.demand.worker import create_worker_app
from app.extensions import db
from app.observability import set_up_logging
from app.offers.messages import deliver_next
from app.worker_metrics import WorkerMetrics
from config import Config


# Not __name__, which is "__main__" when this file is started.
logger = logging.getLogger("app.offers.messenger")

PAUSE = 2
LONGEST_PAUSE = 30
# The health check looks at how old this file is.
ALIVE = Path("/tmp/messenger-alive")


def work(
    stop: threading.Event,
    *,
    once: bool = False,
    alive: Path = ALIVE,
    metrics: WorkerMetrics | None = None,
) -> int:
    """Do jobs until told to stop, or once until none is left."""

    metrics = metrics or WorkerMetrics()
    total = 0
    failures = 0

    while not stop.is_set():
        alive.touch()
        started = time.monotonic()

        try:
            delivery = deliver_next()
            failures = 0
        except SQLAlchemyError as error:
            db.session.rollback()

            if once:
                raise

            failures += 1
            metrics.record_outage()
            logger.error(
                "The messenger waits and tries again.",
                extra={"fields": {"error": type(error).__name__}},
            )
            stop.wait(min(2 ** (failures - 1), LONGEST_PAUSE))
            continue
        finally:
            db.session.remove()

        if delivery is None:
            if once:
                break

            stop.wait(PAUSE)
            continue

        is_done = delivery.messages is not None
        metrics.record(
            delivery.kind,
            time.monotonic() - started,
            done=int(is_done),
            failed=int(not is_done),
        )

        if delivery.messages is None:
            logger.warning(
                "A job failed.", extra={"fields": {"kind": delivery.kind}}
            )
        else:
            total += delivery.messages
            # Without a number, which could be a small one.
            logger.info(
                "A job is done.", extra={"fields": {"kind": delivery.kind}}
            )

    return total


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.offers.messenger")
    parser.add_argument(
        "--once", action="store_true", help="stop when no job is left"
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

    logger.info("Waiting for jobs.")

    with create_worker_app().app_context():
        work(stop, once=options.once, metrics=metrics)

    logger.info("Stopped.")


if __name__ == "__main__":
    main()
