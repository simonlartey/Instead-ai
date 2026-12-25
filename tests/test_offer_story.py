"""The whole way from a need to the counter, as in the demo."""

import subprocess
import sys
import threading
from pathlib import Path

from werkzeug.serving import make_server

from app.offers import messenger
from tests.test_demo_sign_in import demo_app  # noqa: F401


STORY = Path(__file__).parents[1] / "infra/offer_story.py"


def test_a_need_becomes_a_meal(demo_app, tmp_path):  # noqa: F811
    for arguments in (
        ["demo", "demand", "--people", "30", "--days", "28"], ["daily"]
    ):
        result = demo_app.test_cli_runner().invoke(args=arguments)
        assert result.exit_code == 0, result.output

    server = make_server("127.0.0.1", 0, demo_app, threaded=True)
    stop = threading.Event()

    def deliver():
        with demo_app.app_context():
            messenger.work(stop, alive=tmp_path / "alive")

    threads = [
        threading.Thread(target=run)
        for run in (server.serve_forever, deliver)
    ]

    for thread in threads:
        thread.start()

    try:
        # Twice, because it says that this is safe.
        for _ in range(2):
            result = subprocess.run(
                [sys.executable, STORY, f"http://127.0.0.1:{server.port}"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            assert result.returncode == 0, result.stdout + result.stderr
            assert result.stdout.count("ok:") == 15
    finally:
        stop.set()
        server.shutdown()

        for thread in threads:
            thread.join()
