"""How much work waits for the workers, read from the database.

The web app shows this and not the workers, because a worker that has
stopped can't tell anybody.
"""

import logging
from collections.abc import Iterator

from flask import Flask
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.needs.saving import METHOD, VECTOR_METHOD


logger = logging.getLogger(__name__)

# Work that takes longer to count than this is left out.
LONGEST_COUNT_MS = 2000

# Each name is a step: an event goes to the stream and then into the
# totals, an offer into messages, and an invented sentence is read.
WAITING = text(
    """
    SELECT 'stream' AS name, count(*) AS waiting,
        extract(epoch FROM now() - min(e.received_at)) AS oldest,
        NULL::bigint AS failed
    FROM event_outbox o JOIN demand_events e ON e.id = o.event_id
    WHERE o.sent_at IS NULL
    UNION ALL
    SELECT 'totals', count(*),
        extract(epoch FROM now() - min(o.sent_at)),
        (SELECT count(*) FROM failed_events)
    FROM event_outbox o
    WHERE o.sent_at IS NOT NULL
        AND NOT EXISTS (
            SELECT FROM processing_receipts r WHERE r.event_id = o.event_id
        )
        AND NOT EXISTS (
            SELECT FROM failed_events f WHERE f.event_id = o.event_id
        )
    UNION ALL
    SELECT 'messages', count(*) FILTER (WHERE failed_at IS NULL),
        extract(epoch FROM now()
            - min(created_at) FILTER (WHERE failed_at IS NULL)),
        count(failed_at)
    FROM message_jobs WHERE done_at IS NULL
    UNION ALL
    SELECT 'sentences', count(*),
        extract(epoch FROM now() - min(e.received_at)), NULL
    FROM need_phrases p
    JOIN demand_events e ON e.id = p.event_id
    LEFT JOIN need_readings r ON r.event_id = p.event_id
    LEFT JOIN need_vectors v ON v.event_id = p.event_id
    WHERE r.method IS DISTINCT FROM :method
        OR v.method IS DISTINCT FROM :vector_method
    """
)


DAILY = text(
    "SELECT part, extract(epoch FROM finished_at) AS finished FROM daily_runs"
)


class WaitingWork(Collector):
    """Counts when somebody asks, and not before."""

    def __init__(self, app: Flask) -> None:
        self._app = app

    def describe(self) -> list[GaugeMetricFamily]:
        return list(_new_gauges())

    def collect(self) -> Iterator[GaugeMetricFamily]:
        try:
            rows, runs = self._read()
        except SQLAlchemyError as error:
            # Left out and not shown as zero, which would look good.
            logger.error(
                "Waiting work can't be counted.",
                extra={"fields": {"error": type(error).__name__}},
            )
            return

        waiting, oldest, failed, daily = _new_gauges()

        for row in rows:
            waiting.add_metric([row.name], row.waiting)
            oldest.add_metric([row.name], max(float(row.oldest or 0), 0))

            if row.failed is not None:
                failed.add_metric([row.name], row.failed)

        for run in runs:
            daily.add_metric([run.part], run.finished)

        yield from (waiting, oldest, failed, daily)

    def _read(self) -> tuple[list, list]:
        with self._app.app_context(), db.engine.begin() as connection:
            connection.execute(
                text("SELECT set_config('statement_timeout', :ms, true)"),
                {"ms": str(LONGEST_COUNT_MS)},
            )

            return (
                connection.execute(
                    WAITING,
                    {"method": METHOD, "vector_method": VECTOR_METHOD},
                ).all(),
                connection.execute(DAILY).all(),
            )


def _new_gauges() -> tuple[GaugeMetricFamily, ...]:
    return tuple(
        GaugeMetricFamily(name, text, labels=["work"])
        for name, text in (
            ("instead_work_waiting", "Pieces of work that wait."),
            (
                "instead_work_oldest_seconds",
                "How long the oldest one has waited.",
            ),
            (
                "instead_work_failed",
                "Pieces that were given up, until somebody tries again.",
            ),
            (
                "instead_daily_last_done_timestamp_seconds",
                "When a part of the daily work was last finished.",
            ),
        )
    )
