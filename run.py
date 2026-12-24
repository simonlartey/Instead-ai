import sys

from app import create_app
from app.startup import StartupError

try:
    app = create_app()
except StartupError as error:
    print(f"Instead did not start. {error}", file=sys.stderr)
    # Gunicorn stops on code 3. It would retry forever on any other.
    raise SystemExit(3) from None


if __name__ == "__main__":
    app.run(debug=True)
