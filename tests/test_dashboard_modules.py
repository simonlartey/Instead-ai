from graphlib import TopologicalSorter

from tests.dashboard_helpers import (
    DASHBOARD_MODULES,
    IMPORTS,
    read_dashboard_modules,
)


def test_every_module_is_used(client):
    files = {path.name for path in DASHBOARD_MODULES.glob("*.js")}

    assert set(read_dashboard_modules(client)) == files


def test_no_module_needs_itself_through_others(client):
    modules = read_dashboard_modules(client)

    # Raises CycleError and names the circle.
    TopologicalSorter(
        {name: IMPORTS.findall(text) for name, text in modules.items()}
    ).prepare()


def test_only_the_start_knows_every_part(client):
    modules = read_dashboard_modules(client)

    for name, text in modules.items():
        assert "main.js" not in IMPORTS.findall(text), name


def test_every_module_says_what_it_does(client):
    for name, text in read_dashboard_modules(client).items():
        assert text.startswith("// "), name
