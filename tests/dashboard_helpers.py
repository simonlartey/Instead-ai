import re
from pathlib import Path

DASHBOARD_MODULES = (
    Path(__file__).parents[1] / "app" / "static" / "js" / "dashboard"
)
IMPORTS = re.compile(r'^(?:import|\}) .*?from "\./([\w-]+\.js)";$', re.M)


def read_dashboard_modules(client) -> dict[str, str]:
    """Load main.js and every module it needs, as a browser does."""

    modules: dict[str, str] = {}
    waiting = ["main.js"]

    while waiting:
        name = waiting.pop()

        if name in modules:
            continue

        response = client.get(f"/static/js/dashboard/{name}")
        assert response.status_code == 200, name

        modules[name] = response.get_data(as_text=True)
        waiting += IMPORTS.findall(modules[name])

    return modules


def read_dashboard_script(client) -> str:
    return "\n".join(read_dashboard_modules(client).values())
