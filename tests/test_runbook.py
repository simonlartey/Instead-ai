"""The runbook: its links work, and no page names a command that is gone."""

import re
from pathlib import Path

import pytest


PAGES = sorted((Path(__file__).parents[1] / "docs/runbook").glob("*.md"))


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_links_lead_somewhere(page):
    links = re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", page.read_text())

    for link in links:
        assert (page.parent / link).exists(), link


def test_the_first_page_names_all_others():
    [first] = [page for page in PAGES if page.name == "README.md"]
    text = first.read_text()

    assert len(PAGES) > 8
    assert all(
        f"]({page.name})" in text for page in PAGES if page != first
    )


def test_all_commands_of_the_app_exist(app):
    commands = {
        tuple(match.split())
        for page in PAGES
        for match in re.findall(
            r"\bflask ([a-z][a-z-]*(?: [a-z][a-z-]*)?)", page.read_text()
        )
    }
    assert ("accounts", "delete-again") in commands

    for name, *rest in commands:
        command = app.cli.commands[name]
        assert not rest or rest[0] in command.commands, (name, rest)


def test_nothing_deletes_the_database():
    for page in PAGES:
        for block in re.findall(
            r"^```bash.*?\n(.*?)^```$", page.read_text(), re.M | re.S
        ):
            assert "--volumes" not in block
            assert "dropdb" not in block
            assert "DROP" not in block
