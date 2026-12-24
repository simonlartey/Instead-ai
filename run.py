import sys

import click

from app import create_app
from app.startup import StartupError, check_database

try:
    app = create_app()

    # Commands such as "flask db upgrade" must work before the database
    # is ready, so only a server start checks it here.
    if click.get_current_context(silent=True) is None:
        check_database(app)
except StartupError as error:
    print(f"Instead did not start. {error}", file=sys.stderr)
    # Gunicorn stops on code 3. It would retry forever on any other.
    raise SystemExit(3) from None


if __name__ == "__main__":
    app.run(debug=True)
