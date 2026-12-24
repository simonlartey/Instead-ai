"""Copy the data of an earlier, SQLite version into PostgreSQL once."""

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timezone
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import (
    Connection,
    DateTime,
    Integer,
    MetaData,
    Table,
    create_engine,
    exists,
    func,
    insert,
    inspect,
    select,
    text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import StaticPool

from app.extensions import db
from app.models import DeploymentMark


class ImportRefused(ValueError):
    """Raised when nothing was copied. Its message holds no values."""


@dataclass(frozen=True)
class TableReport:
    name: str
    copied: int
    # Rows of accounts that no longer exist. SQLite did not check this.
    skipped: int = 0


@dataclass(frozen=True)
class ImportReport:
    tables: tuple[TableReport, ...]
    # Tables and columns that this version no longer has.
    left_out: tuple[str, ...]


def import_sqlite(path: Path) -> ImportReport:
    """Copy every known table in one transaction, or nothing at all."""

    tables = [
        table
        for table in db.metadata.sorted_tables
        if table is not DeploymentMark.__table__
    ]

    with _open_read_only(path) as source, db.engine.begin() as target:
        _require_empty_target(target, tables)
        old = _read_old_schema(source)
        reports = []
        ids: dict[Table, set] = {}

        for table in tables:
            if table.name not in old.tables:
                continue

            try:
                reports.append(
                    _copy_table(source, target, table, old, ids)
                )
            except (SQLAlchemyError, LookupError, ValueError) as error:
                if isinstance(error, ImportRefused):
                    raise

                # The original message can repeat what is in a row.
                raise ImportRefused(
                    f"A row in {table.name} can't be copied "
                    f"({type(error).__name__}). Nothing was copied."
                ) from None

    return ImportReport(tuple(reports), _find_left_out(old))


def _open_read_only(path: Path) -> Connection:
    address = f"file:{quote(str(path.resolve()))}?mode=ro"

    def connect():
        connection = sqlite3.connect(address, uri=True)
        # One snapshot for all tables.
        connection.execute("BEGIN")

        return connection

    return create_engine(
        "sqlite://",
        creator=connect,
        poolclass=StaticPool,
    ).connect()


def _read_old_schema(source: Connection) -> MetaData:
    old = MetaData()

    try:
        old.reflect(source)
    except SQLAlchemyError:
        raise ImportRefused("The file is not an SQLite database.") from None

    if "users" not in old.tables:
        raise ImportRefused("The file has no accounts table.")

    return old


def _require_empty_target(target: Connection, tables: list[Table]) -> None:
    names = set(inspect(target).get_table_names())

    if any(table.name not in names for table in tables):
        raise ImportRefused(
            "The new database is not ready. Run: "
            "python -m flask --app run.py db upgrade"
        )

    # Nobody can sign up between this check and the copy.
    target.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))

    # Accounts first, because they explain a refusal best.
    for table in sorted(tables, key=lambda table: table.name != "users"):
        if target.scalar(select(exists().select_from(table))):
            raise ImportRefused(
                f"The new database already has data in {table.name}. "
                "The copy works only once, into an empty database."
            )


def _copy_table(
    source: Connection,
    target: Connection,
    table: Table,
    old: MetaData,
    ids: dict[Table, set],
) -> TableReport:
    # Newer columns get their default value.
    columns = [
        column
        for column in table.columns
        if column.name in old.tables[table.name].columns
    ]
    rows = []
    skipped = 0

    for row in source.execute(select(*columns)).mappings():
        row = {column.name: row[column] for column in columns}

        if _has_missing_parent(row, columns, ids):
            skipped += 1
            continue

        rows.append(dict(_convert(table, row)))

    if rows:
        target.execute(insert(table), rows)

    if len(table.primary_key) == 1:
        [key] = table.primary_key
        ids[table] = {row[key.name] for row in rows if key.name in row}

        if rows and isinstance(key.type, Integer):
            _move_sequence(target, table, key.name)

    return TableReport(table.name, len(rows), skipped)


def _has_missing_parent(row: dict, columns: list, ids: dict) -> bool:
    return any(
        row[column.name] is not None
        and row[column.name] not in ids.get(key.column.table, ())
        for column in columns
        for key in column.foreign_keys
    )


def _convert(table: Table, row: dict) -> Iterator[tuple]:
    for name, value in row.items():
        kind = table.columns[name].type
        limit = getattr(kind, "length", None)

        # SQLite did not check lengths either.
        if limit and isinstance(value, str) and len(value) > limit:
            raise ImportRefused(
                f"A value in {table.name}.{name} is longer than "
                f"{limit} characters. Nothing was copied."
            )

        # SQLite kept times in UTC without saying so.
        if isinstance(kind, DateTime) and value and not value.tzinfo:
            value = value.replace(tzinfo=timezone.utc)

        yield name, value


def _move_sequence(target: Connection, table: Table, key: str) -> None:
    """Let the next new row take the ID after the copied ones."""

    sequence = target.scalar(
        select(func.pg_get_serial_sequence(table.name, key))
    )

    if sequence:
        highest = select(func.max(table.columns[key])).scalar_subquery()
        target.execute(select(func.setval(sequence, highest)))


def _find_left_out(old: MetaData) -> tuple[str, ...]:
    left_out = []

    for name, table in sorted(old.tables.items()):
        if name == "alembic_version":
            continue

        if name not in db.metadata.tables:
            left_out.append(name)
            continue

        left_out += [
            f"{name}.{column.name}"
            for column in table.columns
            if column.name not in db.metadata.tables[name].columns
        ]

    return tuple(left_out)
