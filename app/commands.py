import click
from flask import current_app
from flask.cli import AppGroup

from app.services.demo_service import (
    DemoError,
    add_demo_people,
    mark_database_as_demo,
)
from app.startup import DEMO_ENVIRONMENTS, StartupError, check_database


demo_commands = AppGroup("demo", help="Set up a demo.")


@demo_commands.command("mark")
def mark() -> None:
    """Mark this empty database as a demo, for good."""

    if current_app.config.get("ENVIRONMENT") != "demo":
        raise click.ClickException("Set APP_ENV=demo first.")

    try:
        is_new = mark_database_as_demo()
    except DemoError as error:
        raise click.ClickException(str(error)) from error

    click.echo(
        "This database is now a demo."
        if is_new
        else "This database is already a demo."
    )


@demo_commands.command("seed")
def seed() -> None:
    """Add a few invented people. Safe to repeat."""

    if current_app.config.get("ENVIRONMENT") not in DEMO_ENVIRONMENTS:
        raise click.ClickException(
            "Set APP_ENV to development or demo first."
        )

    try:
        check_database(current_app._get_current_object())
        added = add_demo_people()
    except (DemoError, StartupError) as error:
        raise click.ClickException(str(error)) from error

    click.echo(f"Demo people added: {added}.")
