"""Settings of gunicorn, which reads this file by itself.

WEB_CONCURRENCY says how many processes it starts, or 1.
"""

import os
import tempfile


if int(os.environ.get("WEB_CONCURRENCY", "1")) > 1:
    # Each process writes its numbers here, so that /metrics can add them
    # up. The library looks for this name when it is imported.
    os.environ["PROMETHEUS_MULTIPROC_DIR"] = tempfile.mkdtemp(
        prefix="instead-metrics-"
    )


def child_exit(server, worker):
    """A process that ended has no open requests or connections."""

    if "PROMETHEUS_MULTIPROC_DIR" in os.environ:
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
