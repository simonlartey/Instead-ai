import click
from flask import current_app
from flask.cli import AppGroup

from app.services.demo_service import DemoError, mark_database_as_demo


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
