from pathlib import Path
from zoneinfo import ZoneInfo

import click
from flask import current_app
from flask.cli import AppGroup, with_appcontext
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.businesses.catalog import add_business
from app.businesses.catalog_schemas import CatalogValidationError
from app.businesses.members import (
    MemberError,
    add_member,
    list_members,
    remove_member,
)
from app.businesses.permissions import Role
from app.catalog.coverage import measure_coverage
from app.demand.choices import CATEGORY_LABELS
from app.demand.handling import replay_failed
from app.demand.service_role import (
    EVENTS_SERVICE_GRANTS,
    MESSENGER_GRANTS,
    READER_GRANTS,
    WORKER_GRANTS,
    set_up_service_role,
)
from app.demand.totals import find_wrong_totals, recount
from app.demand.trends import describe_trend, read_weeks
from app.extensions import db
from app.gaps.decisions import count_decisions, make_decisions
from app.models import Community, Opportunity
from app.needs.groups import describe_group, group_sentences, list_groups
from app.offers.messages import retry_failed
from app.opportunities.daily import run_daily_steps
from app.opportunities.finding import (
    describe_need,
    list_opportunities,
    list_related_groups,
    make_opportunities,
)
from app.opportunities.scoring import Kind
from app.services.account_service import repeat_deletions
from app.services.demo_demand import add_demo_demand
from app.services.demo_service import (
    DemoError,
    add_demo_community,
    add_demo_members,
    add_demo_people,
    mark_database_as_demo,
)
from app.services.sqlite_import import ImportRefused, import_sqlite
from app.startup import DEMO_ENVIRONMENTS, StartupError, check_database


account_commands = AppGroup("accounts", help="Look after accounts.")


@account_commands.command("delete-again")
def delete_again() -> None:
    """Delete accounts again that came back with a backup."""

    click.echo(f"{repeat_deletions()} accounts were deleted again.")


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
    """Add invented people, their community and shops. Safe to repeat."""

    if current_app.config.get("ENVIRONMENT") not in DEMO_ENVIRONMENTS:
        raise click.ClickException(
            "Set APP_ENV to development or demo first."
        )

    try:
        check_database(current_app._get_current_object())
        added = add_demo_people()
        businesses = add_demo_community()
        members = add_demo_members()
    except (DemoError, StartupError) as error:
        raise click.ClickException(str(error)) from error

    click.echo(f"Demo people added: {added}.")
    click.echo(f"Demo businesses added: {businesses}.")
    click.echo(f"Demo members added: {members}.")


@demo_commands.command("demand")
@click.option("--people", type=click.IntRange(1, 1000), default=40)
@click.option("--days", type=click.IntRange(1, 28), default=7)
def add_demand(people: int, days: int) -> None:
    """Add invented searches and requests. Safe to repeat."""

    if current_app.config.get("ENVIRONMENT") not in DEMO_ENVIRONMENTS:
        raise click.ClickException(
            "Set APP_ENV to development or demo first."
        )

    try:
        check_database(current_app._get_current_object())
        added = add_demo_demand(people=people, days=days)
    except (DemoError, StartupError) as error:
        raise click.ClickException(str(error)) from error

    click.echo(f"Invented events added: {added}.")


community_commands = AppGroup(
    "community", help="Set up areas where people can ask for things."
)


@community_commands.command("add")
@click.argument("name")
@click.option("--latitude", type=click.FloatRange(-90, 90), required=True)
@click.option("--longitude", type=click.FloatRange(-180, 180), required=True)
@click.option("--radius-km", type=click.IntRange(1, 100), default=15)
@click.option("--time-zone", default="America/New_York")
@click.option(
    "--minimum-group",
    type=click.IntRange(11, 1000),
    default=11,
    help="Totals about fewer people are never shown.",
)
def add_community(
    name: str,
    latitude: float,
    longitude: float,
    radius_km: int,
    time_zone: str,
    minimum_group: int,
) -> None:
    """Add an area for real people, such as "Waterville, ME"."""

    if current_app.config.get("ENVIRONMENT") == "demo":
        raise click.ClickException("A demo holds only invented areas.")

    name = " ".join(name.split())

    if not 0 < len(name) <= 80:
        raise click.ClickException("Give a name of 1 to 80 characters.")

    try:
        ZoneInfo(time_zone)
    except (KeyError, ValueError, OSError) as error:
        raise click.ClickException("The time zone is not known.") from error

    try:
        check_database(current_app._get_current_object())
        db.session.add(
            Community(
                name=name,
                latitude=latitude,
                longitude=longitude,
                radius_km=radius_km,
                time_zone=time_zone,
                minimum_group_size=minimum_group,
                is_synthetic=False,
            )
        )
        db.session.commit()
    except IntegrityError as error:
        raise click.ClickException(
            "An area with this name already exists."
        ) from error
    except StartupError as error:
        raise click.ClickException(str(error)) from error

    click.echo(f"Area added: {name}.")


catalog_commands = AppGroup("catalog", help="Look at what is on offer.")


@catalog_commands.command("check")
def check_catalog() -> None:
    """Show how much is known about the offers. This changes nothing."""

    days = current_app.config.get("CATALOG_FRESH_DAYS", 90)

    for name, categories in measure_coverage():
        click.echo(f"{name}:")

        if not categories:
            click.echo("  No offers, so what exists there is not known.")
            continue

        click.echo(
            f"  {'':15}{'offers':>8}{'price':>8}{'hours':>8}"
            f"{'fresh offer':>13}{'fresh hours':>13}"
        )

        for item in categories:
            click.echo(
                f"  {item.category:15}{item.offers:>8}{item.with_price:>8}"
                f"{item.with_hours:>8}{item.fresh_offers:>13}"
                f"{item.fresh_hours:>13}"
            )

    click.echo(f"Fresh means confirmed in the last {days} days.")


business_commands = AppGroup(
    "business", help="Add businesses, and say who works for them."
)


@business_commands.command("list")
def show_businesses() -> None:
    """Show each business with its ID and its people."""

    for business, members in list_members():
        click.echo(f"{business.id}: {business.name}")

        for email, role in members:
            click.echo(f"  {role}: {email}")


@business_commands.command("add")
@click.argument("community_id", type=int)
@click.argument("name")
@click.option("--latitude", type=float, required=True)
@click.option("--longitude", type=float, required=True)
def add_new_business(
    community_id: int, name: str, latitude: float, longitude: float
) -> None:
    """Add a business with one location. Its people say what it offers."""

    try:
        business = add_business(community_id, name, latitude, longitude)
    except (CatalogValidationError, IntegrityError) as error:
        raise click.ClickException(
            "This invented area already has a business with this name."
            if isinstance(error, IntegrityError)
            else str(error)
        ) from error

    click.echo(f"Added: {business.id}.")


@business_commands.command("add-member")
@click.argument("business_id", type=int)
@click.argument("email")
@click.option(
    "--role",
    type=click.Choice([str(role) for role in Role]),
    required=True,
)
def add_business_member(business_id: int, email: str, role: str) -> None:
    """Add a person who has signed in before, or change the role."""

    try:
        is_new = add_member(business_id, email, Role(role))
    except MemberError as error:
        raise click.ClickException(str(error)) from error

    click.echo(f"{'Added' if is_new else 'Changed'}: {role}.")


@business_commands.command("remove-member")
@click.argument("business_id", type=int)
@click.argument("email")
def remove_business_member(business_id: int, email: str) -> None:
    """Take the access away, from the next request on."""

    try:
        remove_member(business_id, email)
    except MemberError as error:
        raise click.ClickException(str(error)) from error

    click.echo("Removed.")


events_commands = AppGroup("events", help="Set up the events service.")


@events_commands.command("set-up-role")
@click.option("--name", default="instead_events", show_default=True)
@click.option(
    "--password",
    envvar="EVENTS_DATABASE_PASSWORD",
    prompt=True,
    hide_input=True,
    help="Read from EVENTS_DATABASE_PASSWORD if it is set.",
)
def set_up_role(name: str, password: str) -> None:
    """Give the Go service its own database role. Safe to repeat."""

    _set_up_role(name, password, EVENTS_SERVICE_GRANTS)


def _set_up_role(name: str, password: str, grants: tuple[str, ...]) -> None:
    if not password.strip():
        raise click.ClickException("The password is empty.")

    try:
        check_database(current_app._get_current_object())
        set_up_service_role(name, password, grants)
    except (StartupError, ValueError) as error:
        raise click.ClickException(str(error)) from error

    click.echo(f"The role {name} is ready.")


needs_commands = AppGroup("needs", help="Set up the reader of sentences.")


@needs_commands.command("set-up-role")
@click.option("--name", default="instead_reader", show_default=True)
@click.option(
    "--password",
    envvar="READER_DATABASE_PASSWORD",
    prompt=True,
    hide_input=True,
    help="Read from READER_DATABASE_PASSWORD if it is set.",
)
def set_up_reader_role(name: str, password: str) -> None:
    """Give the reader its own database role. Safe to repeat."""

    _set_up_role(name, password, READER_GRANTS)


@needs_commands.command("group")
def group_needs() -> None:
    """Put new sentences into groups. Safe to repeat."""

    click.echo(f"New sentences in groups: {group_sentences()}.")

    for name, group in list_groups():
        click.echo(
            f"  {name}: {group.id} {describe_group(group)}, "
            f"at least {group.people_at_least} people"
        )


gaps_commands = AppGroup("gaps", help="Look for what is missing.")


@gaps_commands.command("find")
def find_gaps() -> None:
    """Decide again for each need, up to yesterday. Safe to repeat."""

    click.echo(f"Decisions saved: {make_decisions()}.")

    for name, decision, count in count_decisions():
        click.echo(f"  {name}: {decision} {count}")


opportunities_commands = AppGroup(
    "opportunities", help="Rank what is missing."
)


@opportunities_commands.command("find")
def find_opportunities() -> None:
    """Score the newest decisions about gaps. Safe to repeat."""

    click.echo(f"Opportunities saved: {make_opportunities()}.")

    for community in db.session.scalars(
        select(Community).order_by(Community.name)
    ):
        click.echo(f"{community.name}:")
        found = list_opportunities(community)

        if not found:
            click.echo("  Nothing is known to be missing.")

        for item in found:
            decision = item.decision
            doubts = f" ({', '.join(item.doubts)})" if item.doubts else ""
            click.echo(
                f"  {item.score:3} {describe_need(decision)}\n"
                f"      {_describe_kind(item)}, sureness {item.sureness}"
                f"{doubts}\n"
                f"      demand {item.demand}, unmet {_show(item.unmet)}, "
                f"trend {_show(item.trend)}; "
                f"at least {decision.asked_at_least} people asked"
            )

            for group in list_related_groups(decision):
                click.echo(f"      they write about {describe_group(group)}")


def _describe_kind(item: Opportunity) -> str:
    if item.kind != Kind.PARTLY_COVERED:
        return str(item.kind)

    return f"{item.kind} ({item.decision.cover})"


def _show(part: int | None) -> str:
    return "not known" if part is None else str(part)


@click.command("daily")
@with_appcontext
def daily_command() -> None:
    """Group sentences, find gaps and rank them. Safe to repeat."""

    result = run_daily_steps()
    click.echo(f"New sentences in groups: {result.grouped_sentences}.")
    click.echo(f"Decisions saved: {result.decisions}.")
    click.echo(f"Opportunities saved: {result.opportunities}.")


message_commands = AppGroup("messages", help="Look after the messages.")


@message_commands.command("set-up-role")
@click.option("--name", default="instead_messenger", show_default=True)
@click.option(
    "--password",
    envvar="MESSENGER_DATABASE_PASSWORD",
    prompt=True,
    hide_input=True,
    help="Read from MESSENGER_DATABASE_PASSWORD if it is set.",
)
def set_up_messenger_role(name: str, password: str) -> None:
    """Give the messenger its own database role. Safe to repeat."""

    _set_up_role(name, password, MESSENGER_GRANTS)


@message_commands.command("retry")
@with_appcontext
def retry_messages() -> None:
    """Try the jobs again that were given up."""

    click.echo(f"Jobs that will be tried again: {retry_failed()}.")


demand_commands = AppGroup("demand", help="Look after the totals.")


@demand_commands.command("set-up-role")
@click.option("--name", default="instead_worker", show_default=True)
@click.option(
    "--password",
    envvar="WORKER_DATABASE_PASSWORD",
    prompt=True,
    hide_input=True,
    help="Read from WORKER_DATABASE_PASSWORD if it is set.",
)
def set_up_worker_role(name: str, password: str) -> None:
    """Give the worker its own database role. Safe to repeat."""

    _set_up_role(name, password, WORKER_GRANTS)


@demand_commands.command("trends")
def show_trends() -> None:
    """Show how demand changes from week to week. This changes nothing."""

    for community in db.session.scalars(
        select(Community).order_by(Community.name)
    ):
        click.echo(f"{community.name}:")

        for category, weeks in read_weeks(community).items():
            click.echo(
                f"  {CATEGORY_LABELS[category]}: {describe_trend(weeks)}"
            )


@demand_commands.command("check")
@click.option("--fix", is_flag=True, help="Count the wrong ones again.")
def check_totals(fix: bool) -> None:
    """Compare the totals with a direct count of the events."""

    expected, wrong = find_wrong_totals()

    if wrong and fix:
        recount(wrong)
        db.session.commit()
        click.echo(f"Counted again: {len(wrong)}.")
        expected, wrong = find_wrong_totals()

    if wrong:
        raise click.ClickException(
            f"{len(wrong)} totals differ from the events. If events are "
            "still waiting, try again later."
        )

    click.echo(f"All {expected} totals equal a direct count of the events.")


@demand_commands.command("replay")
def replay() -> None:
    """Send every event on the failed list again."""

    click.echo(f"Events that will be tried again: {replay_failed()}.")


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
