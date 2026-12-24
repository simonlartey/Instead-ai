from pathlib import Path

import click
from flask import current_app
from flask.cli import AppGroup, with_appcontext

from app.services.demo_service import (
    DemoError,
    add_demo_people,
    mark_database_as_demo,
)
from app.services.sqlite_import import ImportRefused, import_sqlite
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


@click.command("import-sqlite")
@click.argument(
    "path",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
)
@with_appcontext
def import_sqlite_command(path: Path) -> None:
    """Copy the SQLite file at PATH into an empty PostgreSQL, once."""

    if current_app.config.get("ENVIRONMENT") in ("demo", "production"):
        raise click.ClickException(
            "This command is only for development."
        )

    try:
        check_database(current_app._get_current_object())
        report = import_sqlite(path)
    except (ImportRefused, StartupError) as error:
        raise click.ClickException(str(error)) from error

    for table in report.tables:
        note = (
            f" ({table.skipped} skipped, their account no longer exists)"
            if table.skipped
            else ""
        )
        click.echo(f"{table.name}: {table.copied}{note}")

    if report.left_out:
        click.echo(f"No longer used: {', '.join(report.left_out)}")

    click.echo("Done. The SQLite file was only read.")
