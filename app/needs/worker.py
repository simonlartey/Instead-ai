"""Reads new sentences and saves what they ask for and their meaning.

    python -m app.needs.worker
    python -m app.needs.worker --once

It runs in the image of infra/needs, apart from the worker that counts
events, so that neither waits for the other.
"""

import argparse
import logging
import os
import signal
import threading
import time
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from app.demand.worker import create_worker_app
from app.extensions import db
from app.needs.reading import Reading
from app.needs.saving import METHOD, read_batch
from app.observability import set_up_logging
from app.worker_metrics import WorkerMetrics
from config import Config


# Not __name__, which is "__main__" when this file is started.
logger = logging.getLogger("app.needs.worker")

BATCH = 50
PAUSE = 5
LONGEST_PAUSE = 30
# The health check looks at how old this file is.
ALIVE = Path("/tmp/needs-alive")


def work(
    read: Callable[[str], Reading],
    encode: Callable[[str], list[float]],
    stop: threading.Event,
    *,
    once: bool = False,
    alive: Path = ALIVE,
    metrics: WorkerMetrics | None = None,
) -> int:
    """Read until told to stop, or once until nothing is left."""

    metrics = metrics or WorkerMetrics()
    total = 0
    failures = 0
    # Tried again only after a restart.
    failed: set[UUID] = set()

    while not stop.is_set():
        alive.touch()

        try:
            started = time.monotonic()
            known = len(failed)
            count = read_batch(read, encode, BATCH, failed)
            failures = 0
        except SQLAlchemyError as error:
            db.session.rollback()

            if once:
                raise

            failures += 1
            metrics.record_outage()
            logger.error(
                "The reader waits and tries again.",
                extra={"fields": {"error": type(error).__name__}},
            )
            stop.wait(min(2 ** (failures - 1), LONGEST_PAUSE))
            continue
        finally:
            db.session.remove()

        total += count

        if count:
            missed = len(failed) - known
            seconds = time.monotonic() - started
            metrics.record(
                "sentences", seconds, done=count - missed, failed=missed
            )
            logger.info(
                "Sentences were read.",
                extra={
                    "fields": {
                        "count": count,
                        "failed": missed,
                        "seconds": round(seconds, 2),
                    }
                },
            )
        elif once:
            break
        else:
            stop.wait(PAUSE)

    return total - len(failed)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.needs.worker")
    parser.add_argument(
        "--once", action="store_true", help="stop when all are read"
    )
    options = parser.parse_args()
    set_up_logging()

    if not Config.SQLALCHEMY_DATABASE_URI:
        raise SystemExit("Set DATABASE_URL.")

    # Only the image of infra/needs has the model.
    from app.needs.meaning import MeaningReader
    from app.needs.vectors import SentenceVectors

    stop = threading.Event()

    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())

    # The reading and the saved vector come from the same numbers.
    encode = lru_cache(maxsize=1)(SentenceVectors())
    read = MeaningReader(encode)
    logger.info("Reading sentences.", extra={"fields": {"method": METHOD}})

    metrics = WorkerMetrics()

    if port := os.environ.get("WORKER_METRICS_PORT"):
        metrics.serve(int(port))

    with create_worker_app().app_context():
        total = work(
            read, encode, stop, once=options.once, metrics=metrics
        )

    logger.info("Stopped.", extra={"fields": {"read": total}})


if __name__ == "__main__":
    main()
